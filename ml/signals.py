"""Feature signals, schema configuration, privacy masking and scam/KYC behavioural features."""
from __future__ import annotations

# --- features/config_loader.py ---
"""AEGIS Centralized Detection Config Loader (YAML + Settings fallback)."""

from functools import lru_cache
import json
import os
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "detection_thresholds.yaml"


def _active_config_path() -> Path:
    """Resolve the YAML path, allowing an explicit ``AEGIS_DETECTION_CONFIG`` override."""
    override = os.environ.get("AEGIS_DETECTION_CONFIG", "").strip()
    return Path(override) if override else DEFAULT_CONFIG_PATH


def _parse_scalar(raw: str) -> Any:
    val = raw.strip()
    if val in ("true", "True"):
        return True
    if val in ("false", "False"):
        return False
    if val == "[]":
        return []
    if val == "{}":
        return {}
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        return val[1:-1]
    if val.startswith("[") and val.endswith("]"):
        try:
            return json.loads(val)
        except Exception:
            return [x.strip().strip("'\"") for x in val[1:-1].split(",") if x.strip()]
    try:
        if "." in val or "e" in val.lower():
            return float(val)
        return int(val)
    except ValueError:
        return val


def _simple_yaml_load(text: str) -> dict[str, Any]:
    """Dependency-free subset YAML loader handling comments, scalars, lists, and 1-level maps."""
    data: dict[str, Any] = {}
    current_map_key: str | None = None
    for raw_line in text.splitlines():
        no_comment = raw_line.split("#", 1)[0].rstrip()
        if not no_comment.strip():
            continue
        indent = len(no_comment) - len(no_comment.lstrip(" "))
        stripped = no_comment.strip()
        if indent > 0 and current_map_key is not None and ":" in stripped:
            sub_k, sub_v = stripped.split(":", 1)
            sub_dict = data.setdefault(current_map_key, {})
            if isinstance(sub_dict, dict):
                sub_dict[sub_k.strip()] = _parse_scalar(sub_v)
            continue
        if ":" in stripped:
            k, v = stripped.split(":", 1)
            k = k.strip()
            v = v.strip()
            if v == "":
                data[k] = {}
                current_map_key = k
            else:
                data[k] = _parse_scalar(v)
                current_map_key = None
    return data


@lru_cache(maxsize=4)
def load_detection_thresholds(path: str | None = None) -> dict[str, Any]:
    """Load detection thresholds cleanly from ``config/detection_thresholds.yaml``."""
    cfg_path = Path(path) if path else _active_config_path()
    if not cfg_path.exists():
        return {}
    raw_text = cfg_path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        loaded = yaml.safe_load(raw_text)
        return loaded if isinstance(loaded, dict) else {}
    except ImportError:
        return _simple_yaml_load(raw_text)

# --- features/privacy.py ---
"""AEGIS Privacy & PII Masking Helpers for Telemetry Logging and Diagnostics.

Ensures raw `ip_address`, `device_id`, and `location` PII never appear verbatim in
structured logs, audit trails, or diagnostic error traces while preserving stable
non-reversible correlation hashes (`ip_<sha12>`, `dev_<sha12>`, `loc_<sha12>`).
"""

import hashlib
import logging
import os
import secrets
from typing import Any

logger = logging.getLogger(__name__)

_PII_FIELDS = frozenset({"ip_address", "device_id", "location", "ja3_hash", "ja3"})
_SALT_ENV_VAR = "AEGIS_PII_MASK_SALT"


def _resolve_salt() -> str:
    """Return the log-pseudonym salt, failing closed in production.

    Precedence: explicit environment secret -> random per-process salt (dev/test).
    A constant fallback is deliberately forbidden so log hashes cannot be
    rainbow-tabled across deployments.
    """
    configured = os.environ.get(_SALT_ENV_VAR, "").strip()
    if configured:
        return configured
    environment = os.environ.get("ENVIRONMENT", "development").strip().lower()
    if environment == "production":
        raise RuntimeError(
            f"{_SALT_ENV_VAR} must be set to an environment-managed secret in production; "
            "refusing to start with a predictable PII log-mask salt."
        )
    generated = secrets.token_hex(16)
    logger.warning(
        "%s is not set; using a random per-process PII log-mask salt. "
        "Cross-process log correlation will not be stable until a secret is configured.",
        _SALT_ENV_VAR,
    )
    return generated


_SALT = _resolve_salt()


def hash_pii_token(value: str, prefix: str = "pii") -> str:
    """Return deterministic truncated salted SHA-256 pseudonym for logs."""
    clean = (value or "").strip()
    if not clean:
        return ""
    digest = hashlib.sha256(f"{_SALT}:{prefix}:{clean}".encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{digest}"


def mask_ip_for_log(ip: str | None) -> str:
    """Mask raw IPv4/IPv6 to non-identifying pseudonymous prefix + hash."""
    if not ip or not str(ip).strip():
        return ""
    return hash_pii_token(str(ip), prefix="ip")


def mask_device_for_log(device_id: str | None) -> str:
    """Mask device fingerprint before emitting to logs or traces."""
    if not device_id or not str(device_id).strip():
        return ""
    return hash_pii_token(str(device_id), prefix="dev")


def mask_location_for_log(location: str | None) -> str:
    """Mask granular user location string before emitting to logs."""
    if not location or not str(location).strip():
        return ""
    return hash_pii_token(str(location), prefix="loc")


def mask_ja3_for_log(ja3_hash: str | None) -> str:
    """Mask raw JA3 TLS fingerprint before emitting to logs or audit trails."""
    if not ja3_hash or not str(ja3_hash).strip():
        return ""
    return hash_pii_token(str(ja3_hash).strip().lower(), prefix="ja3")


def sanitize_log_telemetry(payload: Any) -> Any:
    """Recursively mask `ip_address`, `device_id`, `location`, and `ja3_hash` inside log dictionaries."""
    if isinstance(payload, dict):
        out: dict[str, Any] = {}
        for k, v in payload.items():
            kl = str(k).lower()
            if kl == "ip_address":
                out[k] = mask_ip_for_log(str(v) if v is not None else "")
            elif kl == "device_id":
                out[k] = mask_device_for_log(str(v) if v is not None else "")
            elif kl == "location":
                out[k] = mask_location_for_log(str(v) if v is not None else "")
            elif kl in {"ja3_hash", "ja3", "ja3_raw"}:
                out[k] = mask_ja3_for_log(str(v) if v is not None else "")
            elif kl in _PII_FIELDS:
                out[k] = hash_pii_token(str(v) if v is not None else "", prefix=kl[:3])
            else:
                out[k] = sanitize_log_telemetry(v)
        return out
    if isinstance(payload, list):
        return [sanitize_log_telemetry(item) for item in payload]
    return payload

# --- features/p0_signals.py ---
"""AEGIS — Vectorized, Strictly Causal P0 Detection Signals & Feature Extensions (V2.1).

Covers:
1. F5 Windowed Passthrough (24h, 7d ratios + baseline Z-score using Core fields only)
2. Missing-column safety flags + Cold-start indicators (never coerces missing telemetry blindly)
3. F1 Account Balance Drain Ratio with explicit PRE_TX / POST_TX semantics flag
4. F2 Geo-Impossible Travel via location normalization + Haversine speed (no naive string compare)
5. F16 Time-windowed Shared IP Farm correlation with private/CGNAT skip + NAT allowlist
6. F3 Vectorized / O(N log N) Micro-Probe -> Spike detector (no quadratic nested loops)
"""

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
import ipaddress
import json
import math
from pathlib import Path
import re
from typing import Any, Collection

import numpy as np
import pandas as pd

from ml.signals import load_detection_thresholds
from ml.signals import mask_ja3_for_log

OPTIONAL_TELEMETRY_COLUMNS: tuple[str, ...] = (
    "device_id",
    "ip_address",
    "location",
    "country",
    "channel",
    "merchant_id",
    "beneficiary_id",
    "account_balance",
)

FEATURE_NAMES_V2_1_EXTRA: tuple[str, ...] = (
    # F5 Windowed Passthrough (3)
    "passthrough_ratio_24h",
    "passthrough_ratio_7d",
    "passthrough_baseline_zscore",
    # Cold-start & Telemetry Presence Flags (6)
    "is_cold_start",
    "has_device_telemetry",
    "has_ip_telemetry",
    "has_location_telemetry",
    "has_balance_telemetry",
    "has_channel_telemetry",
    # F1 Account Balance Drain & ATO Context (4)
    "balance_drain_ratio_max",
    "balance_drain_high_count",
    "is_new_device",
    "channel_switch_1h_count",
    # F2 Geo-Impossible Travel (3)
    "geo_max_implied_kmh",
    "geo_impossible_hops",
    "geo_unresolved_location_flag",
    # F16 Shared IP Time-Windowed Farm & Spoofing Turnover (5)
    "shared_ip_accounts_1h",
    "shared_ip_distinct_devices_1h",
    "ip_to_device_cardinality_ratio",
    "ip_turnover_24h",
    "device_turnover_24h",
    # F3 Vectorized Micro-Probe -> Spike (3)
    "probe_then_spike_ratio",
    "micro_probe_spike_count",
    "micro_tx_count_24h",
)

# Curated city/hub coordinate lookup (lat, lon) for deterministic offline geo-velocity checks.
# Unrecognized locations set geo_unresolved_location_flag=1.0 rather than raising false alerts.
_CITY_COORDS: dict[str, tuple[float, float]] = {
    "mumbai": (19.0760, 72.8777),
    "bombay": (19.0760, 72.8777),
    "bom": (19.0760, 72.8777),
    "pune": (18.5204, 73.8567),
    "delhi": (28.6139, 77.2090),
    "new delhi": (28.6139, 77.2090),
    "del": (28.6139, 77.2090),
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "blr": (12.9716, 77.5946),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "kolkata": (22.5726, 88.3639),
    "ahmedabad": (23.0225, 72.5714),
    "jaipur": (26.9124, 75.7873),
    "dubai": (25.2048, 55.2708),
    "dxb": (25.2048, 55.2708),
    "singapore": (1.3521, 103.8198),
    "london": (51.5074, -0.1278),
    "lon": (51.5074, -0.1278),
    "new york": (40.7128, -74.0060),
    "nyc": (40.7128, -74.0060),
    "san francisco": (37.7749, -122.4194),
    "frankfurt": (50.1109, 8.6821),
    "tokyo": (35.6762, 139.6503),
    "sydney": (-33.8688, 151.2093),
    "toronto": (43.6532, -79.3832),
    "hong kong": (22.3193, 114.1694),
}

_LATLON_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*[,; ]\s*(-?\d+(?:\.\d+)?)\s*$")
_COUNTRY_SUFFIX_RE = re.compile(
    r"(?:,|\s|-)+(?:in|india|uk|gb|us|usa|ae|uae|sg|de|jp|au|ca|hk)\s*$",
    re.IGNORECASE,
)


def _cfg_default(key: str, fallback: Any) -> Any:
    return load_detection_thresholds().get(key, fallback)


@dataclass(frozen=True)
class P0Config:
    """Configurable thresholds and semantics for P0 fraud signals loaded from YAML defaults."""

    cold_start_min_tx: int = field(default_factory=lambda: int(_cfg_default("cold_start_min_tx", 3)))
    balance_semantics: str = field(
        default_factory=lambda: "PRE_TX" if bool(_cfg_default("balance_is_pre_tx", True)) else "POST_TX"
    )
    balance_drain_alert_ratio: float = field(
        default_factory=lambda: float(_cfg_default("balance_drain_alert_ratio", 0.85))
    )
    geo_max_speed_kmh: float = field(default_factory=lambda: float(_cfg_default("geo_max_speed_kmh", 900.0)))
    geo_min_distance_km: float = field(default_factory=lambda: float(_cfg_default("geo_min_distance_km", 50.0)))
    shared_ip_window_sec: float = field(default_factory=lambda: float(_cfg_default("shared_ip_window_sec", 3600.0)))
    shared_ip_min_accounts: int = field(default_factory=lambda: int(_cfg_default("shared_ip_min_accounts", 3)))
    shared_ip_allowlist: frozenset[str] = field(
        default_factory=lambda: frozenset(str(x) for x in (_cfg_default("shared_ip_allowlist", []) or []))
    )
    shared_ip_skip_private_and_cgnat: bool = field(
        default_factory=lambda: bool(_cfg_default("shared_ip_skip_private_and_cgnat", True))
    )
    probe_max_amount: float = field(default_factory=lambda: float(_cfg_default("probe_max_amount", 25.0)))
    probe_spike_window_sec: float = field(default_factory=lambda: float(_cfg_default("probe_spike_window_sec", 3600.0)))
    probe_min_ratio: float = field(default_factory=lambda: float(_cfg_default("probe_min_ratio", 20.0)))
    probe_min_spike_amount: float = field(default_factory=lambda: float(_cfg_default("probe_min_spike_amount", 500.0)))
    enable_ja3_signal: bool = False
    ja3_shared_window_sec: float = 3600.0
    ja3_shared_min_accounts: int = 3
    ja3_rotation_window_sec: float = 3600.0
    ja3_rotation_min_distinct: int = 4
    ja3_config_path: str = ""


_JA3_HEX_RE = re.compile(r"^[0-9a-f]{32}$")


def normalize_valid_ja3(raw: Any) -> str:
    """Return strict 32-char lowercase hex JA3 hash, or empty string if invalid/absent."""
    if raw is None or (isinstance(raw, float) and math.isnan(raw)):
        return ""
    val = str(raw).strip()
    return val if _JA3_HEX_RE.fullmatch(val) else ""


@lru_cache(maxsize=4)
def _load_ja3_catalog_cached(resolved_path: str) -> tuple[dict[str, str], frozenset[str]]:
    path = Path(resolved_path)
    if not path.exists():
        return {}, frozenset()
    data = json.loads(path.read_text(encoding="utf-8"))
    auto_raw = data.get("known_automation_ja3") or {}
    allow_raw = data.get("popular_browser_allowlist") or []
    auto_map = {
        k_norm: str(desc)
        for k, desc in auto_raw.items()
        if (k_norm := normalize_valid_ja3(k))
    }
    allow_set = frozenset(h_norm for h in allow_raw if (h_norm := normalize_valid_ja3(h)))
    return auto_map, allow_set


def load_ja3_catalog(config_path: str | None = None) -> tuple[dict[str, str], frozenset[str]]:
    """Load configurable JA3 automation list & popular browser allowlist from JSON."""
    target = (
        Path(config_path).resolve()
        if config_path and str(config_path).strip()
        else Path(__file__).resolve().parents[1] / "config" / "ja3_fingerprints.json"
    )
    return _load_ja3_catalog_cached(str(target))


_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")


def _series_to_epoch_sec(ts_series: pd.Series) -> np.ndarray:
    """Convert any datetime64[ns/us/ms/s, tz] Series reliably into int64 Unix seconds."""
    if ts_series.empty:
        return np.empty(0, dtype=np.int64)
    return ts_series.dt.as_unit("ns").astype("int64").to_numpy(dtype=np.int64) // 10**9


def _clean_nonempty(series: pd.Series) -> pd.Series:
    """Return string values with genuine null/empty/sentinel markers excluded as empty ''."""
    if series.empty:
        return pd.Series("", index=series.index, dtype="object")
    mask = series.notna()
    out = pd.Series("", index=series.index, dtype="object")
    vals = series[mask].astype(str).str.strip()
    invalid = vals.str.lower().isin({"", "nan", "none", "null", "na", "unknown"})
    out.loc[mask] = vals.where(~invalid, "")
    return out


def resolve_location_coords(raw: Any) -> tuple[tuple[float, float] | None, str]:
    """Normalize free-text city labels or coordinate strings to (lat, lon) if resolvable."""
    if raw is None or (isinstance(raw, float) and math.isnan(raw)):
        return None, ""
    text = str(raw).strip()
    if not text or text.lower() in {"nan", "none", "null", "na", "unknown"}:
        return None, ""

    m = _LATLON_RE.match(text)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0:
            return (lat, lon), f"{lat:.4f},{lon:.4f}"

    norm = re.sub(r"\s+", " ", _COUNTRY_SUFFIX_RE.sub("", text.lower())).strip(" ,.-")
    if norm in _CITY_COORDS:
        return _CITY_COORDS[norm], norm
    # Fallback: first comma token e.g. "Mumbai, Maharashtra, India" -> "mumbai"
    first_tok = norm.split(",")[0].strip()
    if first_tok in _CITY_COORDS:
        return _CITY_COORDS[first_tok], first_tok
    return None, norm


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute exact spherical Haversine distance in kilometers."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(max(0.0, a))))


def is_eligible_public_ip(
    raw_ip: str,
    *,
    allowlist: Collection[str] = (),
    skip_private_and_cgnat: bool = True,
) -> bool:
    """Return True if IP is valid and should participate in Shared IP clustering."""
    val = (raw_ip or "").strip()
    if not val or val in allowlist:
        return False
    try:
        ip_obj = ipaddress.ip_address(val)
    except ValueError:
        return False
    if ip_obj.version == 4 and ip_obj in _CGNAT_NET and skip_private_and_cgnat:
        return False
    if skip_private_and_cgnat and (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
    ):
        return False
    return True


def build_shared_ip_context(
    clean_df: pd.DataFrame,
    *,
    cfg: P0Config | None = None,
) -> dict[str, tuple[int, int]]:
    """Precompute time-windowed max peer accounts & distinct devices per account in O(N log N).

    Scans sorted transactions grouped by eligible public IP address via a two-pointer
    sliding window (`cfg.shared_ip_window_sec`). Skips private/CGNAT/allowlisted IPs.
    Returns mapping: account_id -> (max_distinct_accounts_in_win, max_distinct_devices_in_win).
    """
    c = cfg or P0Config()
    if clean_df is None or clean_df.empty or "ip_address" not in clean_df.columns:
        return {}

    ips = _clean_nonempty(clean_df["ip_address"])
    valid_mask = ips != ""
    if not valid_mask.any():
        return {}

    if "ts" in clean_df.columns:
        sub = clean_df.loc[valid_mask, ["sender_account_id", "ts"]].copy()
    elif "timestamp" in clean_df.columns:
        sub = clean_df.loc[valid_mask, ["sender_account_id"]].copy()
        sub["ts"] = pd.to_datetime(clean_df.loc[valid_mask, "timestamp"], errors="coerce", utc=True)
    else:
        return {}
    sub["_ip"] = ips.loc[valid_mask]
    if "device_id" in clean_df.columns:
        sub["_dev"] = _clean_nonempty(clean_df.loc[valid_mask, "device_id"])
    else:
        sub["_dev"] = ""
    sub = sub.dropna(subset=["ts"])
    if sub.empty:
        return {}

    eligible_ips = {
        ip
        for ip in sub["_ip"].unique()
        if is_eligible_public_ip(
            str(ip),
            allowlist=c.shared_ip_allowlist,
            skip_private_and_cgnat=c.shared_ip_skip_private_and_cgnat,
        )
    }
    if not eligible_ips:
        return {}

    sub = sub[sub["_ip"].isin(eligible_ips)].sort_values("ts", kind="mergesort")
    ts_all = _series_to_epoch_sec(sub["ts"])
    sub["_ts_sec"] = ts_all

    result: dict[str, tuple[int, int]] = {}
    win_sec = int(max(1.0, c.shared_ip_window_sec))

    for _ip_val, grp in sub.groupby("_ip", sort=False):
        if grp["sender_account_id"].nunique() < c.shared_ip_min_accounts:
            continue
        t_arr = grp["_ts_sec"].to_numpy(dtype=np.int64)
        a_arr = grp["sender_account_id"].astype(str).tolist()
        d_arr = grp["_dev"].astype(str).tolist()

        acc_counts: dict[str, int] = {}
        dev_counts: dict[str, int] = {}
        left = 0
        for right in range(len(t_arr)):
            ra = a_arr[right]
            acc_counts[ra] = acc_counts.get(ra, 0) + 1
            rd = d_arr[right]
            if rd:
                dev_counts[rd] = dev_counts.get(rd, 0) + 1

            while t_arr[right] - t_arr[left] > win_sec:
                la = a_arr[left]
                acc_counts[la] -= 1
                if acc_counts[la] <= 0:
                    del acc_counts[la]
                ld = d_arr[left]
                if ld:
                    dev_counts[ld] -= 1
                    if dev_counts[ld] <= 0:
                        del dev_counts[ld]
                left += 1

            n_acc = len(acc_counts)
            if n_acc >= c.shared_ip_min_accounts:
                n_dev = len(dev_counts)
                # Cardinality condition: either >= min_accounts spoofed devices OR no device telemetry present
                if n_dev >= c.shared_ip_min_accounts or n_dev == 0:
                    for active_acc in acc_counts:
                        prev_a, prev_d = result.get(active_acc, (0, 0))
                        if n_acc > prev_a or (n_acc == prev_a and n_dev > prev_d):
                            result[active_acc] = (n_acc, n_dev)
    return result


def build_shared_ja3_context(
    clean_df: pd.DataFrame,
    *,
    cfg: P0Config | None = None,
) -> dict[str, tuple[int, str]]:
    """Precompute time-windowed max distinct accounts sharing a non-browser JA3 hash per tenant df.

    Popular browser JA3 hashes from `ja3_fingerprints.json` are excluded to avoid false positives.
    Returns mapping: account_id -> (max_distinct_accounts_in_win, masked_ja3_token).
    """
    c = cfg or P0Config()
    if not c.enable_ja3_signal or clean_df is None or clean_df.empty or "ja3_hash" not in clean_df.columns:
        return {}

    ja3_vals = clean_df["ja3_hash"].map(normalize_valid_ja3)
    valid_mask = ja3_vals != ""
    if not valid_mask.any():
        return {}

    if "ts" in clean_df.columns:
        sub = clean_df.loc[valid_mask, ["sender_account_id", "ts"]].copy()
    elif "timestamp" in clean_df.columns:
        sub = clean_df.loc[valid_mask, ["sender_account_id"]].copy()
        sub["ts"] = pd.to_datetime(clean_df.loc[valid_mask, "timestamp"], errors="coerce", utc=True)
    else:
        return {}

    _, browser_allowlist = load_ja3_catalog(c.ja3_config_path or None)
    sub["_ja3"] = ja3_vals.loc[valid_mask]
    sub = sub[~sub["_ja3"].isin(browser_allowlist)].dropna(subset=["ts"]).sort_values("ts", kind="mergesort")
    if sub.empty:
        return {}

    sub["_ts_sec"] = _series_to_epoch_sec(sub["ts"])
    win_sec = int(max(1.0, c.ja3_shared_window_sec))
    result: dict[str, tuple[int, str]] = {}

    for ja3_hex, grp in sub.groupby("_ja3", sort=False):
        if grp["sender_account_id"].nunique() < c.ja3_shared_min_accounts:
            continue
        t_arr = grp["_ts_sec"].to_numpy(dtype=np.int64)
        a_arr = grp["sender_account_id"].astype(str).tolist()
        acc_counts: dict[str, int] = {}
        left = 0
        masked = mask_ja3_for_log(str(ja3_hex))
        for right in range(len(t_arr)):
            ra = a_arr[right]
            acc_counts[ra] = acc_counts.get(ra, 0) + 1
            while t_arr[right] - t_arr[left] > win_sec:
                la = a_arr[left]
                acc_counts[la] -= 1
                if acc_counts[la] <= 0:
                    del acc_counts[la]
                left += 1
            n_acc = len(acc_counts)
            if n_acc >= c.ja3_shared_min_accounts:
                for active_acc in acc_counts:
                    prev_a, _ = result.get(active_acc, (0, ""))
                    if n_acc > prev_a:
                        result[active_acc] = (n_acc, masked)
    return result


def compute_probe_spike_metrics(
    s_ts_sec: np.ndarray,
    s_amt: np.ndarray,
    *,
    probe_max_amount: float = 25.0,
    spike_window_sec: float = 3600.0,
    min_ratio: float = 20.0,
    min_spike_amount: float = 500.0,
) -> tuple[float, int]:
    """Strictly O(N log N) micro-probe -> large spike detector using np.searchsorted + sparse/deque scan.

    Expects `s_ts_sec` sorted ascending. Finds max (later_amount / max(probe_amount, 1.0))
    within `(ts[i], ts[i] + spike_window_sec]` across all outbound probe rows without O(N^2) loops.
    """
    n = len(s_ts_sec)
    if n < 2:
        return 1.0, 0

    probe_mask = (s_amt > 0.0) & (s_amt <= probe_max_amount)
    if not np.any(probe_mask):
        return 1.0, 0

    # Vectorized window end indices via searchsorted: O(N log N)
    ends = np.searchsorted(s_ts_sec, s_ts_sec + spike_window_sec, side="right")

    # Offline maximum over variable sliding intervals [i+1 .. ends[i]) in O(N) amortized time
    # Using backward pointer + monotonic deque over intervals whose right endpoint is non-decreasing.
    max_later = np.zeros(n, dtype=float)
    dq: deque[int] = deque()
    r_ptr = 0
    for i in range(n):
        target_end = int(ends[i])
        while r_ptr < target_end:
            val = float(s_amt[r_ptr])
            while dq and s_amt[dq[-1]] <= val:
                dq.pop()
            dq.append(r_ptr)
            r_ptr += 1
        while dq and dq[0] <= i:
            dq.popleft()
        if dq:
            max_later[i] = float(s_amt[dq[0]])

    probe_idx = np.flatnonzero(probe_mask)
    later_vals = max_later[probe_idx]
    probe_vals = np.maximum(s_amt[probe_idx], 1.0)
    ratios = later_vals / probe_vals
    best_ratio = float(np.max(ratios)) if ratios.size else 1.0
    spike_hits = int(np.sum((ratios >= min_ratio) & (later_vals >= min_spike_amount)))
    return round(min(best_ratio, 10000.0), 4), spike_hits


def compute_account_p0_signals(
    account_id: str,
    acc_txs: pd.DataFrame,
    send_rows: pd.DataFrame,
    recv_rows: pd.DataFrame,
    *,
    as_of: datetime | None = None,
    shared_ip_stats: tuple[int, int] | None = None,
    shared_ja3_stats: tuple[int, str] | None = None,
    cfg: P0Config | None = None,
) -> dict[str, Any]:
    """Compute all 19 V2.1 P0 features + explainable rule metadata strictly causally."""
    c = cfg or P0Config()
    zero_feats = {name: 0.0 for name in FEATURE_NAMES_V2_1_EXTRA}
    zero_feats["is_cold_start"] = 1.0
    zero_feats["probe_then_spike_ratio"] = 1.0

    if acc_txs is None or acc_txs.empty:
        return {"features": zero_feats, "has_telemetry": {}}

    # Reference time MUST be explicit `as_of` if supplied (prevents future anchor leakage)
    if as_of is not None:
        ref_ts = pd.Timestamp(as_of)
        if ref_ts.tzinfo is None:
            ref_ts = ref_ts.tz_localize("UTC")
    else:
        ref_ts = acc_txs["ts"].max()

    ref_sec = float(ref_ts.timestamp())

    s_ts = _series_to_epoch_sec(send_rows["ts"]).astype(np.float64) if not send_rows.empty else np.empty(0)
    s_amt = send_rows["amount"].to_numpy(dtype=float) if not send_rows.empty else np.empty(0)
    r_ts = _series_to_epoch_sec(recv_rows["ts"]).astype(np.float64) if not recv_rows.empty else np.empty(0)
    r_amt = recv_rows["amount"].to_numpy(dtype=float) if not recv_rows.empty else np.empty(0)

    # 1. F5 Windowed Passthrough (24h, 7d) relative to ref_sec
    def _window_ratio(win_sec: float) -> tuple[float, float, float]:
        cut = ref_sec - win_sec
        sw = float(np.sum(s_amt[s_ts >= cut])) if len(s_amt) else 0.0
        rw = float(np.sum(r_amt[r_ts >= cut])) if len(r_amt) else 0.0
        if sw <= 0.0 or rw <= 0.0:
            return 0.0, sw, rw
        return float(sw / (rw + 1e-6)), sw, rw

    ratio_24h, s24, r24 = _window_ratio(86400.0)
    ratio_7d, s7d, r7d = _window_ratio(7 * 86400.0)

    # Historical daily passthrough ratios strictly prior to the 7d window
    base_cut = ref_sec - 7 * 86400.0
    baseline_zscore = 0.0
    hist_s_mask = s_ts < base_cut
    hist_r_mask = r_ts < base_cut
    if np.any(hist_s_mask) and np.any(hist_r_mask) and r7d > 0.0:
        # Bucket historical flows into 24h bins strictly before ref_sec - 7d
        s_bins = np.floor(s_ts[hist_s_mask] / 86400.0).astype(np.int64)
        r_bins = np.floor(r_ts[hist_r_mask] / 86400.0).astype(np.int64)
        all_days = np.unique(np.concatenate([s_bins, r_bins]))
        daily_ratios = []
        for d_idx in all_days:
            ds = float(np.sum(s_amt[hist_s_mask][s_bins == d_idx]))
            dr = float(np.sum(r_amt[hist_r_mask][r_bins == d_idx]))
            if ds > 0.0 or dr > 0.0:
                daily_ratios.append(ds / (dr + 1.0))
        if len(daily_ratios) >= 3:
            mu = float(np.mean(daily_ratios))
            sd = max(0.05, float(np.std(daily_ratios, ddof=0)))
            baseline_zscore = round(float(np.clip((ratio_7d - mu) / sd, -10.0, 20.0)), 4)

    # 2. Cold start & non-empty telemetry presence flags
    n_total = len(acc_txs)
    is_cold_start = 1.0 if n_total < c.cold_start_min_tx else 0.0

    def _has_col_values(col: str) -> bool:
        if col not in acc_txs.columns:
            return False
        if col == "account_balance":
            vals = pd.to_numeric(acc_txs[col], errors="coerce")
            return bool((vals.notna() & (vals > 0)).any())
        return bool((_clean_nonempty(acc_txs[col]) != "").any())

    has_dev = _has_col_values("device_id")
    has_ip = _has_col_values("ip_address")
    has_loc = _has_col_values("location")
    has_bal = _has_col_values("account_balance")
    has_chan = _has_col_values("channel")

    # 3. F1 Account Balance Drain Ratio (strictly outbound sends)
    drain_max = 0.0
    drain_high_cnt = 0
    if not send_rows.empty and "account_balance" in send_rows.columns:
        bal = pd.to_numeric(send_rows["account_balance"], errors="coerce").to_numpy(dtype=float)
        amt = pd.to_numeric(send_rows["amount"], errors="coerce").to_numpy(dtype=float)
        if str(c.balance_semantics).upper() == "POST_TX":
            denom = bal + amt
        else:
            denom = bal
        valid = np.isfinite(bal) & np.isfinite(amt) & (denom > 0.0) & (amt > 0.0)
        if np.any(valid):
            ratios = np.clip(amt[valid] / denom[valid], 0.0, 1.0)
            drain_max = round(float(np.max(ratios)), 4)
            drain_high_cnt = int(np.sum(ratios >= c.balance_drain_alert_ratio))

    # Channel switches within 1h window (on outbound/account transactions)
    chan_switch_1h = 0
    if has_chan and len(acc_txs) >= 2:
        chans = _clean_nonempty(acc_txs["channel"]).tolist()
        t_secs = _series_to_epoch_sec(acc_txs["ts"])
        for i in range(1, len(chans)):
            if chans[i] and chans[i - 1] and chans[i] != chans[i - 1] and (t_secs[i] - t_secs[i - 1]) <= 3600:
                chan_switch_1h += 1

    # 4. F2 Geo-Impossible Travel (Haversine km / implied km/h + device continuity)
    max_kmh = 0.0
    geo_hops = 0
    geo_unresolved = 0.0
    same_device_travel = False
    if has_loc:
        raw_locs = _clean_nonempty(acc_txs["location"]).tolist()
        t_secs = _series_to_epoch_sec(acc_txs["ts"])
        hop_devs = (
            _clean_nonempty(acc_txs["device_id"]).tolist()
            if "device_id" in acc_txs.columns
            else [""] * len(acc_txs)
        )
        prev_coord: tuple[float, float] | None = None
        prev_ts: int = 0
        prev_hop_dev: str = ""
        for idx_l, raw_l in enumerate(raw_locs):
            if not raw_l:
                continue
            coord, _norm = resolve_location_coords(raw_l)
            if coord is None:
                geo_unresolved = 1.0
                continue
            cur_dev = hop_devs[idx_l] if idx_l < len(hop_devs) else ""
            if prev_coord is not None:
                dist = haversine_km(prev_coord[0], prev_coord[1], coord[0], coord[1])
                dt_hrs = max(1.0 / 3600.0, (int(t_secs[idx_l]) - prev_ts) / 3600.0)
                if dist >= c.geo_min_distance_km:
                    kmh = dist / dt_hrs
                    max_kmh = max(max_kmh, kmh)
                    if kmh > c.geo_max_speed_kmh:
                        geo_hops += 1
                        if cur_dev and prev_hop_dev and cur_dev == prev_hop_dev:
                            same_device_travel = True
            prev_coord = coord
            prev_ts = int(t_secs[idx_l])
            prev_hop_dev = cur_dev

    # 5. F16 Shared IP Time-Windowed Farm & 24h Device/IP Turnover
    shared_ip_accs, shared_ip_devs = shared_ip_stats if shared_ip_stats else (0, 0)
    ip_to_dev_ratio = (
        round(float(shared_ip_accs) / float(max(1, shared_ip_devs)), 4)
        if shared_ip_accs > 0
        else 0.0
    )
    all_tx_ts = _series_to_epoch_sec(acc_txs["ts"]).astype(np.float64)
    win_24h_mask = all_tx_ts >= (ref_sec - 86400.0)
    if has_ip and "ip_address" in acc_txs.columns:
        ip_vals_24h = [v for v in _clean_nonempty(acc_txs.loc[win_24h_mask, "ip_address"]).tolist() if v]
        ip_turn_24h = float(len(set(ip_vals_24h)))
    else:
        ip_turn_24h = 0.0

    is_new_dev = 0.0
    if has_dev and "device_id" in acc_txs.columns:
        dev_vals_all = [v for v in _clean_nonempty(acc_txs["device_id"]).tolist() if v]
        dev_vals_24h = [v for v in _clean_nonempty(acc_txs.loc[win_24h_mask, "device_id"]).tolist() if v]
        dev_turn_24h = float(len(set(dev_vals_24h)))
        if len(dev_vals_all) >= 2 and dev_vals_all[-1] not in set(dev_vals_all[:-1]):
            is_new_dev = 1.0
    else:
        dev_turn_24h = 0.0

    # 6. F3 Vectorized Micro-Probe -> Spike + 24h micro-tx count
    probe_ratio, probe_spikes = compute_probe_spike_metrics(
        s_ts,
        s_amt,
        probe_max_amount=c.probe_max_amount,
        spike_window_sec=c.probe_spike_window_sec,
        min_ratio=c.probe_min_ratio,
        min_spike_amount=c.probe_min_spike_amount,
    )
    micro_24h_mask = (s_ts >= (ref_sec - 86400.0)) & (s_amt > 0.0) & (s_amt <= c.probe_max_amount)
    micro_tx_cnt_24h = float(np.sum(micro_24h_mask)) if len(s_ts) else 0.0

    feats = {
        "passthrough_ratio_24h": round(ratio_24h, 4),
        "passthrough_ratio_7d": round(ratio_7d, 4),
        "passthrough_baseline_zscore": round(baseline_zscore, 4),
        "is_cold_start": is_cold_start,
        "has_device_telemetry": 1.0 if has_dev else 0.0,
        "has_ip_telemetry": 1.0 if has_ip else 0.0,
        "has_location_telemetry": 1.0 if has_loc else 0.0,
        "has_balance_telemetry": 1.0 if has_bal else 0.0,
        "has_channel_telemetry": 1.0 if has_chan else 0.0,
        "balance_drain_ratio_max": round(drain_max, 4),
        "balance_drain_high_count": float(drain_high_cnt),
        "is_new_device": is_new_dev,
        "channel_switch_1h_count": float(chan_switch_1h),
        "geo_max_implied_kmh": round(max_kmh, 2),
        "geo_impossible_hops": float(geo_hops),
        "geo_unresolved_location_flag": float(geo_unresolved),
        "shared_ip_accounts_1h": float(shared_ip_accs),
        "shared_ip_distinct_devices_1h": float(shared_ip_devs),
        "ip_to_device_cardinality_ratio": ip_to_dev_ratio,
        "ip_turnover_24h": ip_turn_24h,
        "device_turnover_24h": dev_turn_24h,
        "probe_then_spike_ratio": probe_ratio,
        "micro_probe_spike_count": float(probe_spikes),
        "micro_tx_count_24h": micro_tx_cnt_24h,
    }

    # 7. Optional JA3 TLS Fingerprint Signals (strictly weak-to-moderate; gated behind enable_ja3_signal)
    ja3_signals: dict[str, Any] = {
        "enabled": bool(c.enable_ja3_signal),
        "shared_ja3_accounts": 0,
        "shared_ja3_token": "",
        "known_automation": False,
        "automation_label": "",
        "automation_ja3_token": "",
        "distinct_ja3_in_window": 0,
        "ja3_rotation": False,
        "flags": [],
    }
    if c.enable_ja3_signal and not acc_txs.empty and "ja3_hash" in acc_txs.columns:
        auto_map, browser_allowlist = load_ja3_catalog(c.ja3_config_path or None)
        s_ja3_cnt, s_ja3_tok = shared_ja3_stats if shared_ja3_stats else (0, "")
        if s_ja3_cnt >= c.ja3_shared_min_accounts:
            ja3_signals["shared_ja3_accounts"] = int(s_ja3_cnt)
            ja3_signals["shared_ja3_token"] = s_ja3_tok
            ja3_signals["flags"].append("SHARED_JA3_ACCOUNTS")

        # Outbound requests carry the account owner's client TLS fingerprint
        out_ja3_rows = send_rows if not send_rows.empty else acc_txs
        out_ja3_vals = [
            v
            for v in out_ja3_rows["ja3_hash"].map(normalize_valid_ja3).tolist()
            if v
        ]
        for h_val in out_ja3_vals:
            if h_val not in browser_allowlist and h_val in auto_map:
                ja3_signals["known_automation"] = True
                ja3_signals["automation_label"] = auto_map[h_val]
                ja3_signals["automation_ja3_token"] = mask_ja3_for_log(h_val)
                if "JA3_KNOWN_AUTOMATION" not in ja3_signals["flags"]:
                    ja3_signals["flags"].append("JA3_KNOWN_AUTOMATION")
                break

        rot_win = float(max(1.0, c.ja3_rotation_window_sec))
        rot_ts = _series_to_epoch_sec(out_ja3_rows["ts"]).astype(np.float64)
        rot_mask = rot_ts >= (ref_sec - rot_win)
        rot_hashes = {
            v
            for v in out_ja3_rows.loc[rot_mask, "ja3_hash"].map(normalize_valid_ja3).tolist()
            if v
        }
        ja3_signals["distinct_ja3_in_window"] = len(rot_hashes)
        if len(rot_hashes) >= c.ja3_rotation_min_distinct:
            ja3_signals["ja3_rotation"] = True
            ja3_signals["flags"].append("JA3_ROTATION")

    # Check if account saw a brand-new device alongside high drain / channel switch
    new_device_with_drain = bool(is_new_dev > 0.0 and drain_high_cnt > 0)

    return {
        "features": feats,
        "window_flows": {"sent_24h": s24, "recv_24h": r24, "sent_7d": s7d, "recv_7d": r7d},
        "new_device_with_drain": new_device_with_drain,
        "same_device_travel": same_device_travel,
        "ja3_signals": ja3_signals,
        "has_telemetry": {
            "device": has_dev,
            "ip": has_ip,
            "location": has_loc,
            "balance": has_bal,
            "channel": has_chan,
        },
    }

# --- features/p1_p2_signals.py ---
"""AEGIS — P1, P2 & Adversarial Causal Signal Engine (V2.2 Extensions).

Implements:
- P1: F4 (SIM-swap night cashout), F6 (Co-beneficiary syndicate), F7 (Sub-2000 micro-smurfing),
      F8 (FX arbitrage layering), F9 (Shell merchant), F10 (Vishing ascending sequence),
      F11 (BIN brute-force), F13 (Split-hop peel chain 6h), 30d/90d slow drip,
      payroll whitelist & festival-burst downgrade.
- P2: F12 (Synchronized /24 batch drop), F14 (Wash-trading turnover/netflow),
      F15 (Refund/chargeback reversal asymmetry).
- Adversarial: Exponentially decayed inter-tx velocity resisting timestamp-jitter evasion.
"""

from collections import defaultdict
from datetime import datetime
import ipaddress
import math
from typing import Any

import numpy as np
import pandas as pd

from ml.signals import load_detection_thresholds
from ml.signals import _clean_nonempty, _series_to_epoch_sec

FEATURE_NAMES_P1_P2: tuple[str, ...] = (
    # F4 SIM-Swap Night Cashout (2)
    "new_device_new_beneficiary_flag",
    "first_seen_beneficiary_amount_ratio",
    # F6 Co-Beneficiary Syndicate (3)
    "shared_beneficiary_accounts",
    "beneficiary_in_degree",
    "sender_community_concentration",
    # F7 Sub-2000 Micro-Smurfing (3)
    "low_cv_cluster_count_24h",
    "exact_amount_repeat_count",
    "median_normalized_amount_dev",
    # F8 Cross-Currency FX Layering (2)
    "currency_diversity_24h",
    "fx_normalized_passthrough_ratio",
    # F9 Shell Merchant Collusion (3)
    "merchant_hhi",
    "merchant_avg_ticket_zscore",
    "merchant_night_tx_ratio",
    # F10 Vishing Ascending Sequence (3)
    "ascending_amount_sequence_1h",
    "novel_counterparty_ratio",
    "amount_vs_user_p95",
    # F11 BIN Brute-Force Enumeration (2)
    "ip_distinct_accounts_10m",
    "sub_10sec_burst_count",
    # F13 Split-Hop Peel Chain (2)
    "peel_chain_depth_6h",
    "hop_decay_consistency",
    # Low-and-Slow + Adversarial Decayed Velocity (3)
    "passthrough_ratio_30d",
    "passthrough_ratio_90d",
    "decayed_velocity_score",
    # P2 F12 / F14 / F15 (4)
    "temporal_cooccurrence_score",
    "ip_prefix_24_cluster_size",
    "turnover_to_netflow_ratio",
    "reversal_to_spend_ratio",
)


def _fx_rate(currency: str, rates: dict[str, Any]) -> float:
    code = (currency or "USD").strip().upper()
    try:
        val = float(rates.get(code, 1.0))
        return val if val > 0.0 else 1.0
    except (TypeError, ValueError):
        return 1.0


def _ipv4_prefix_24(raw_ip: str) -> str:
    val = (raw_ip or "").strip()
    if not val:
        return ""
    try:
        obj = ipaddress.ip_address(val)
        if obj.version == 4 and not (obj.is_private or obj.is_loopback or obj.is_link_local):
            parts = val.split(".")
            if len(parts) == 4:
                return f"{parts[0]}.{parts[1]}.{parts[2]}.0/24"
    except ValueError:
        return ""
    return ""


def build_p1_p2_batch_context(
    df: pd.DataFrame,
    thresholds: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute batch-level P1/P2 correlation structures once in O(N log N) time."""
    if df is None or df.empty:
        return {
            "beneficiary_map": {},
            "peel_chain_map": {},
            "ip_10m_map": {},
            "batch_drop_map": {},
        }

    cfg = thresholds if thresholds is not None else load_detection_thresholds()
    work = df.copy()
    if "ts" not in work.columns:
        if "timestamp" not in work.columns:
            return {"beneficiary_map": {}, "peel_chain_map": {}, "ip_10m_map": {}, "batch_drop_map": {}}
        work["ts"] = pd.to_datetime(work["timestamp"], errors="coerce", utc=True)
    work = work.dropna(subset=["ts", "sender_account_id", "receiver_account_id"]).sort_values("ts", kind="mergesort")
    if work.empty:
        return {"beneficiary_map": {}, "peel_chain_map": {}, "ip_10m_map": {}, "batch_drop_map": {}}

    work["_ts_sec"] = _series_to_epoch_sec(work["ts"])
    work["_amt"] = pd.to_numeric(work["amount"], errors="coerce").fillna(0.0).clip(lower=0.0)
    work["_sender"] = work["sender_account_id"].astype(str)
    work["_receiver"] = work["receiver_account_id"].astype(str)

    # 1. F6 Co-Beneficiary Syndicate: beneficiary_id -> distinct senders & volume stats
    beneficiary_map: dict[str, tuple[int, int, float]] = {}
    if "beneficiary_id" in work.columns:
        bens = _clean_nonempty(work["beneficiary_id"])
        b_mask = bens != ""
        if b_mask.any():
            b_sub = work.loc[b_mask, ["_sender", "_ts_sec"]].copy()
            b_sub["_ben"] = bens.loc[b_mask]
            # Trailing co-beneficiary window (does not mix recipients from older uploads).
            co_ben_window = float(cfg.get("co_beneficiary_window_sec", 86400.0))
            if co_ben_window > 0.0 and not b_sub.empty:
                latest_ts = int(b_sub["_ts_sec"].max())
                b_sub = b_sub[b_sub["_ts_sec"] >= latest_ts - int(co_ben_window)]
            # Per beneficiary distinct senders across batch / trailing window
            ben_senders: dict[str, set[str]] = defaultdict(set)
            ben_tx_cnt: dict[str, int] = defaultdict(int)
            sender_ben_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
            for s_id, b_id in zip(b_sub["_sender"], b_sub["_ben"]):
                ben_senders[b_id].add(s_id)
                ben_tx_cnt[b_id] += 1
                sender_ben_counts[s_id][b_id] += 1
            for s_id, counts_by_ben in sender_ben_counts.items():
                total_s_tx = sum(counts_by_ben.values())
                top_ben = max(counts_by_ben, key=lambda k: counts_by_ben[k])
                ben_indeg = len(ben_senders[top_ben])
                conc = float(counts_by_ben[top_ben] / total_s_tx) if total_s_tx > 0 else 0.0
                max_shared = max(len(ben_senders[b]) for b in counts_by_ben)
                max_other = max(0, max_shared - 1)
                beneficiary_map[s_id] = (max_other, max(ben_indeg, max_shared), round(conc, 4))

    # 2. F11 10-minute distinct accounts per public IP
    ip_10m_map: dict[str, int] = {}
    prefix_accounts: dict[str, list[tuple[int, str]]] = defaultdict(list)
    if "ip_address" in work.columns:
        ips = _clean_nonempty(work["ip_address"])
        ip_mask = ips != ""
        if ip_mask.any():
            ip_sub = work.loc[ip_mask, ["_sender", "_ts_sec"]].copy()
            ip_sub["_ip"] = ips.loc[ip_mask]
            for ip_val, grp in ip_sub.groupby("_ip", sort=False):
                t_arr = grp["_ts_sec"].to_numpy(dtype=np.int64)
                a_arr = grp["_sender"].tolist()
                counts: dict[str, int] = {}
                left = 0
                for right in range(len(t_arr)):
                    ra = a_arr[right]
                    counts[ra] = counts.get(ra, 0) + 1
                    while t_arr[right] - t_arr[left] > 600:
                        la = a_arr[left]
                        counts[la] -= 1
                        if counts[la] <= 0:
                            del counts[la]
                        left += 1
                    n_acc = len(counts)
                    if n_acc >= 2:
                        for active in counts:
                            if n_acc > ip_10m_map.get(active, 0):
                                ip_10m_map[active] = n_acc
                p24 = _ipv4_prefix_24(str(ip_val))
                if p24:
                    for t_val, acc_val in zip(t_arr, a_arr):
                        prefix_accounts[p24].append((int(t_val), acc_val))

    # 3. P2 F12 Synchronized Batch Drop (/24 prefix + tight std(ts) < 120s)
    batch_drop_map: dict[str, tuple[float, int]] = {}
    for p24, events in prefix_accounts.items():
        if len(events) < 4:
            continue
        events_sorted = sorted(events, key=lambda x: x[0])
        uniq_accts = {a for _, a in events_sorted}
        if len(uniq_accts) < 4:
            continue
        times = np.array([t for t, _ in events_sorted], dtype=float)
        # Check trailing/tight sliding cluster within 10m
        for idx_start in range(len(times)):
            win_end = np.searchsorted(times, times[idx_start] + 600.0, side="right")
            if win_end - idx_start >= 4:
                seg_times = times[idx_start:win_end]
                seg_accts = {events_sorted[k][1] for k in range(idx_start, win_end)}
                if len(seg_accts) >= 4:
                    ts_std = float(np.std(seg_times))
                    cooc = round(max(0.0, 1.0 - min(1.0, ts_std / 300.0)), 4)
                    for acc in seg_accts:
                        prev_c, prev_n = batch_drop_map.get(acc, (0.0, 0))
                        if len(seg_accts) > prev_n or (len(seg_accts) == prev_n and cooc > prev_c):
                            batch_drop_map[acc] = (cooc, len(seg_accts))
                    break

    # 4. F13 Split-Hop Peel Chain (A -> B -> C -> D with decay 0.85..0.98 in 6h)
    decay_min = float(cfg.get("peel_chain_decay_min", 0.85))
    decay_max = float(cfg.get("peel_chain_decay_max", 0.98))
    win_peel_sec = int(float(cfg.get("peel_chain_window_sec", 21600.0)))

    # Map sender -> sorted outgoing transactions [(ts, receiver, amt)]
    out_edges_by_acc: dict[str, list[tuple[int, str, float]]] = defaultdict(list)
    for s_id, r_id, t_val, amt_val in zip(work["_sender"], work["_receiver"], work["_ts_sec"], work["_amt"]):
        if s_id != r_id and amt_val > 0.0:
            out_edges_by_acc[s_id].append((int(t_val), r_id, float(amt_val)))

    peel_chain_map: dict[str, tuple[int, float]] = {}
    # Bounded DFS from each node with outgoing edges, tracking monotonic time & peel decay
    max_expansions = min(20000, max(2000, len(work) * 4))
    expansions = 0

    def _trace_chain(curr_node: str, start_ts: int, prev_ts: int, prev_amt: float, path: list[str], ratios: list[float]) -> None:
        nonlocal expansions
        if expansions >= max_expansions or len(path) >= 7:
            depth = len(path) - 1
            if depth >= 3:
                avg_cons = float(sum(ratios) / len(ratios)) if ratios else 0.0
                for node in path:
                    p_d, p_r = peel_chain_map.get(node, (0, 0.0))
                    if depth > p_d:
                        peel_chain_map[node] = (depth, round(avg_cons, 4))
            return

        extended = False
        for nxt_ts, nxt_node, nxt_amt in out_edges_by_acc.get(curr_node, ()):
            if expansions >= max_expansions:
                break
            expansions += 1
            if nxt_ts < prev_ts or (nxt_ts - start_ts) > win_peel_sec:
                continue
            if nxt_node in path:
                continue
            ratio = nxt_amt / prev_amt if prev_amt > 0.0 else 0.0
            if decay_min <= ratio <= decay_max:
                extended = True
                path.append(nxt_node)
                ratios.append(ratio)
                _trace_chain(nxt_node, start_ts, nxt_ts, nxt_amt, path, ratios)
                ratios.pop()
                path.pop()
        if not extended:
            depth = len(path) - 1
            if depth >= 3:
                avg_cons = float(sum(ratios) / len(ratios)) if ratios else 0.0
                for node in path:
                    p_d, p_r = peel_chain_map.get(node, (0, 0.0))
                    if depth > p_d:
                        peel_chain_map[node] = (depth, round(avg_cons, 4))

    for root_acc, txs in out_edges_by_acc.items():
        if expansions >= max_expansions:
            break
        for t0_sec, dst0, amt0 in txs[:10]:
            _trace_chain(dst0, t0_sec, t0_sec, amt0, [root_acc, dst0], [])

    return {
        "beneficiary_map": beneficiary_map,
        "peel_chain_map": peel_chain_map,
        "ip_10m_map": ip_10m_map,
        "batch_drop_map": batch_drop_map,
    }


def compute_account_p1_p2_signals(
    account_id: str,
    acc_txs: pd.DataFrame,
    send_rows: pd.DataFrame,
    recv_rows: pd.DataFrame,
    *,
    as_of: datetime | None = None,
    batch_ctx: dict[str, Any] | None = None,
    thresholds: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute P1 (F4, F6-F11, F13, 30d/90d slow-drip) and P2 (F12, F14, F15) causal features + flags."""
    cfg = thresholds if thresholds is not None else load_detection_thresholds()
    zero_feats = {name: 0.0 for name in FEATURE_NAMES_P1_P2}
    if acc_txs is None or acc_txs.empty:
        return {
            "features": zero_feats,
            "is_payroll_whitelisted": False,
            "is_festival_burst_benign": False,
        }

    if as_of is not None:
        ref_ts = pd.Timestamp(as_of)
        if ref_ts.tzinfo is None:
            ref_ts = ref_ts.tz_localize("UTC")
    else:
        ref_ts = acc_txs["ts"].max()
    ref_sec = float(ref_ts.timestamp())

    s_ts = _series_to_epoch_sec(send_rows["ts"]).astype(np.float64) if not send_rows.empty else np.empty(0)
    s_amt = send_rows["amount"].to_numpy(dtype=float) if not send_rows.empty else np.empty(0)
    r_ts = _series_to_epoch_sec(recv_rows["ts"]).astype(np.float64) if not recv_rows.empty else np.empty(0)
    r_amt = recv_rows["amount"].to_numpy(dtype=float) if not recv_rows.empty else np.empty(0)
    all_ts = _series_to_epoch_sec(acc_txs["ts"]).astype(np.float64)

    # F4 SIM-Swap / Credential Reset -> Night Cashout
    night_start = int(cfg.get("night_hour_start", 0))
    night_end = int(cfg.get("night_hour_end", 5))
    new_dev_new_ben_flag = 0.0
    first_seen_ben_ratio = 0.0
    if not send_rows.empty:
        s_hours = send_rows["ts"].dt.hour.to_numpy(dtype=int)
        is_night = (s_hours >= night_start) & (s_hours < night_end)
        s_devs = _clean_nonempty(send_rows["device_id"]).tolist() if "device_id" in send_rows.columns else [""] * len(send_rows)
        if "beneficiary_id" in send_rows.columns:
            s_bens = _clean_nonempty(send_rows["beneficiary_id"]).tolist()
        else:
            s_bens = send_rows["receiver_account_id"].astype(str).tolist()

        seen_devs: set[str] = set()
        seen_bens: set[str] = set()
        novel_ben_amt = 0.0
        total_out = float(np.sum(s_amt)) if len(s_amt) else 0.0
        for idx_s in range(len(s_amt)):
            d_val = s_devs[idx_s]
            b_val = s_bens[idx_s]
            dev_is_new = bool(d_val and len(seen_devs) > 0 and d_val not in seen_devs)
            ben_is_new = bool(b_val and len(seen_bens) > 0 and b_val not in seen_bens)
            if ben_is_new:
                novel_ben_amt += float(s_amt[idx_s])
            if dev_is_new and ben_is_new and bool(is_night[idx_s]):
                new_dev_new_ben_flag = 1.0
            if d_val:
                seen_devs.add(d_val)
            if b_val:
                seen_bens.add(b_val)
        first_seen_ben_ratio = round(novel_ben_amt / total_out, 4) if total_out > 0.0 else 0.0

    # F6 Co-Beneficiary Syndicate
    b_ctx = (batch_ctx or {}).get("beneficiary_map", {})
    shared_ben_accts, ben_in_deg, sender_conc = b_ctx.get(account_id, (0, 0, 0.0))

    # F7 Sub-2000 Micro-Smurfing
    max_micro_amt = float(cfg.get("micro_structuring_max_amount", 2000.0))
    win_24_s = s_ts >= (ref_sec - 86400.0)
    micro_24 = s_amt[win_24_s & (s_amt > 0.0) & (s_amt < max_micro_amt)]
    low_cv_cnt = 0.0
    if len(micro_24) >= int(cfg.get("micro_structuring_min_count", 5)):
        mu = float(np.mean(micro_24))
        cv = float(np.std(micro_24) / mu) if mu > 0.0 else 1.0
        if cv <= float(cfg.get("micro_structuring_max_cv", 0.08)):
            low_cv_cnt = float(len(micro_24))

    exact_rep_cnt = 0.0
    if len(s_amt):
        rounded = np.round(s_amt[s_amt < max_micro_amt], 2)
        if len(rounded):
            _, counts = np.unique(rounded, return_counts=True)
            exact_rep_cnt = float(np.sum(counts[counts >= 2]))

    all_amt = acc_txs["amount"].to_numpy(dtype=float)
    user_med = float(np.median(all_amt)) if len(all_amt) else 1.0
    med_norm_dev = round(float(np.max(np.abs(all_amt - user_med) / max(user_med, 1.0))), 4) if len(all_amt) else 0.0

    # F8 Cross-Currency FX Layering
    rates = cfg.get("fx_rates_to_usd", {"USD": 1.0, "EUR": 1.085, "GBP": 1.27, "INR": 0.012})
    fx_win = float(cfg.get("fx_layering_window_sec", 7200.0))
    curr_div_24 = 0.0
    fx_pass_ratio = 0.0
    if "currency" in acc_txs.columns:
        win24_df = acc_txs.loc[all_ts >= (ref_sec - 86400.0)]
        currs = [c for c in win24_df["currency"].fillna("").astype(str).str.upper().str.strip().tolist() if c]
        curr_div_24 = float(len(set(currs)))

        fx_cut = ref_sec - fx_win
        s_fx_mask = s_ts >= fx_cut
        r_fx_mask = r_ts >= fx_cut
        # Fallback to trailing 24h if fx_win window empty relative to ref_sec
        if not (np.any(s_fx_mask) and np.any(r_fx_mask)):
            s_fx_mask = s_ts >= (ref_sec - 86400.0)
            r_fx_mask = r_ts >= (ref_sec - 86400.0)
        if np.any(s_fx_mask) and np.any(r_fx_mask):
            s_curs = send_rows.loc[s_fx_mask, "currency"].fillna("USD").astype(str).tolist()
            r_curs = recv_rows.loc[r_fx_mask, "currency"].fillna("USD").astype(str).tolist()
            s_usd = float(sum(float(a) * _fx_rate(c, rates) for a, c in zip(s_amt[s_fx_mask], s_curs)))
            r_usd = float(sum(float(a) * _fx_rate(c, rates) for a, c in zip(r_amt[r_fx_mask], r_curs)))
            if r_usd > 0.0 and len(set(s_curs + r_curs)) >= 2:
                fx_pass_ratio = round(s_usd / r_usd, 4)

    # F9 Shell Merchant Collusion
    merch_hhi = 0.0
    merch_z = 0.0
    merch_night = 0.0
    if not send_rows.empty and "merchant_id" in send_rows.columns:
        mercs = _clean_nonempty(send_rows["merchant_id"])
        m_mask = mercs != ""
        if m_mask.any():
            m_vals = mercs.loc[m_mask].tolist()
            m_amts = s_amt[m_mask.to_numpy()]
            m_hrs = send_rows.loc[m_mask, "ts"].dt.hour.to_numpy(dtype=int)
            tot_m = float(np.sum(m_amts))
            vol_by_m: dict[str, float] = defaultdict(float)
            cnt_by_m: dict[str, int] = defaultdict(int)
            for m_id, a_val in zip(m_vals, m_amts):
                vol_by_m[m_id] += float(a_val)
                cnt_by_m[m_id] += 1
            if tot_m > 0.0:
                merch_hhi = round(float(sum((v / tot_m) ** 2 for v in vol_by_m.values())), 4)
            else:
                n_m = len(m_vals)
                merch_hhi = round(float(sum((c / n_m) ** 2 for c in cnt_by_m.values())), 4) if n_m else 0.0
            if len(m_amts) >= 3 and np.std(m_amts) > 1e-6:
                merch_z = round(float((np.max(m_amts) - np.mean(m_amts)) / np.std(m_amts)), 4)
            merch_night = round(float(np.mean((m_hrs >= night_start) & (m_hrs < night_end))), 4)

    # F10 Vishing Ascending Sequence
    asc_seq_1h = 0.0
    novel_cp_ratio = 0.0
    amt_vs_p95 = 0.0
    if len(s_amt) >= 2:
        p95 = float(np.percentile(s_amt[:-1], 95)) if len(s_amt) >= 3 else float(s_amt[0])
        amt_vs_p95 = round(float(np.max(s_amt) / max(p95, 1.0)), 4)
        # Longest strictly ascending outbound run within 1h intervals
        best_run = 1
        cur_run = 1
        for idx_s in range(1, len(s_amt)):
            if (s_ts[idx_s] - s_ts[idx_s - 1]) <= 3600.0 and s_amt[idx_s] > s_amt[idx_s - 1]:
                cur_run += 1
                best_run = max(best_run, cur_run)
            else:
                cur_run = 1
        asc_seq_1h = float(best_run if best_run >= 2 else 0)
        rcvs = send_rows["receiver_account_id"].astype(str).tolist()
        seen_r: set[str] = set()
        novel_cnt = 0
        for r_id in rcvs:
            if r_id not in seen_r:
                novel_cnt += 1
                seen_r.add(r_id)
        novel_cp_ratio = round(float(novel_cnt / len(rcvs)), 4)

    # F11 BIN Brute-Force & Adversarial Exponentially Decayed Velocity
    ip_10m_cnt = float((batch_ctx or {}).get("ip_10m_map", {}).get(account_id, 0))
    sub_10s = 0.0
    if len(all_ts) >= 2:
        gaps = np.diff(all_ts)
        sub_10s = float(np.sum((gaps >= 0.0) & (gaps <= 10.0)))

    half_life = float(cfg.get("adversarial_decay_half_life_sec", 3600.0))
    decayed_vel = 0.0
    if len(all_ts):
        dt = np.maximum(0.0, ref_sec - all_ts)
        decayed_vel = round(float(np.sum(np.exp(-dt * math.log(2.0) / max(60.0, half_life)))), 4)

    # F13 Peel Chain
    peel_depth, peel_cons = (batch_ctx or {}).get("peel_chain_map", {}).get(account_id, (0, 0.0))

    # 30d & 90d Low-and-Slow Passthrough
    def _long_ratio(days_sec: float) -> float:
        cut = ref_sec - days_sec
        sw = float(np.sum(s_amt[s_ts >= cut])) if len(s_amt) else 0.0
        rw = float(np.sum(r_amt[r_ts >= cut])) if len(r_amt) else 0.0
        if sw <= 0.0 or rw <= 0.0:
            return 0.0
        return round(sw / rw, 4)

    ratio_30d = _long_ratio(float(cfg.get("slow_drip_window_30d_sec", 2592000.0)))
    ratio_90d = _long_ratio(float(cfg.get("slow_drip_window_90d_sec", 7776000.0)))

    # P2 F12 Batch Drop, F14 Wash-Trading Turnover Ratio, F15 Refund Asymmetry
    batch_cooc, prefix24_sz = (batch_ctx or {}).get("batch_drop_map", {}).get(account_id, (0.0, 0))
    tot_sent = float(np.sum(s_amt)) if len(s_amt) else 0.0
    tot_recv = float(np.sum(r_amt)) if len(r_amt) else 0.0
    net_flow = abs(tot_recv - tot_sent)
    turnover_ratio = round((tot_sent + tot_recv) / max(net_flow, 1.0), 4) if (tot_sent > 0 and tot_recv > 0) else 0.0

    rev_to_spend = 0.0
    if "transaction_type" in acc_txs.columns:
        t_types = acc_txs["transaction_type"].fillna("").astype(str).str.upper().str.strip()
        rev_mask = t_types.isin({"REFUND", "REVERSAL", "CHARGEBACK"})
        rev_sum = float(np.sum(all_amt[rev_mask.to_numpy()])) if np.any(rev_mask) else 0.0
        rev_to_spend = round(rev_sum / max(tot_sent, 1.0), 4) if tot_sent > 0 else 0.0

    # Payroll Whitelist & Festival-Burst Downgrade helpers
    payroll_wl = {str(x).strip() for x in (cfg.get("payroll_allowlist", []) or []) if str(x).strip()}
    out_cnt = len(s_amt)
    in_cnt = len(r_amt)
    unique_rcv = send_rows["receiver_account_id"].nunique() if not send_rows.empty else 0
    out_rep_ratio = 1.0 - (unique_rcv / out_cnt) if out_cnt > 0 else 0.0
    is_payroll = bool(
        account_id in payroll_wl
        or (out_cnt >= 6 and in_cnt == 0 and (out_rep_ratio >= 0.40 or unique_rcv >= 4) and tot_recv == 0.0)
    )

    # Festival burst: high velocity across previously seen merchants + same device + 0 inflow/passthrough
    is_festival = False
    if (
        len(s_amt) >= 6
        and tot_recv == 0.0
        and "merchant_id" in send_rows.columns
        and "device_id" in send_rows.columns
    ):
        devs = [d for d in _clean_nonempty(send_rows["device_id"]).tolist() if d]
        mercs = [m for m in _clean_nonempty(send_rows["merchant_id"]).tolist() if m]
        if len(set(devs)) == 1 and len(mercs) >= 4 and len(set(mercs)) < len(mercs):
            is_festival = True

    feats = {
        "new_device_new_beneficiary_flag": new_dev_new_ben_flag,
        "first_seen_beneficiary_amount_ratio": first_seen_ben_ratio,
        "shared_beneficiary_accounts": float(shared_ben_accts),
        "beneficiary_in_degree": float(ben_in_deg),
        "sender_community_concentration": float(sender_conc),
        "low_cv_cluster_count_24h": low_cv_cnt,
        "exact_amount_repeat_count": exact_rep_cnt,
        "median_normalized_amount_dev": med_norm_dev,
        "currency_diversity_24h": curr_div_24,
        "fx_normalized_passthrough_ratio": fx_pass_ratio,
        "merchant_hhi": merch_hhi,
        "merchant_avg_ticket_zscore": merch_z,
        "merchant_night_tx_ratio": merch_night,
        "ascending_amount_sequence_1h": asc_seq_1h,
        "novel_counterparty_ratio": novel_cp_ratio,
        "amount_vs_user_p95": amt_vs_p95,
        "ip_distinct_accounts_10m": ip_10m_cnt,
        "sub_10sec_burst_count": sub_10s,
        "peel_chain_depth_6h": float(peel_depth),
        "hop_decay_consistency": float(peel_cons),
        "passthrough_ratio_30d": ratio_30d,
        "passthrough_ratio_90d": ratio_90d,
        "decayed_velocity_score": decayed_vel,
        "temporal_cooccurrence_score": float(batch_cooc),
        "ip_prefix_24_cluster_size": float(prefix24_sz),
        "turnover_to_netflow_ratio": turnover_ratio,
        "reversal_to_spend_ratio": rev_to_spend,
    }

    return {
        "features": feats,
        "is_payroll_whitelisted": is_payroll,
        "is_festival_burst_benign": is_festival,
    }

# --- features/extractor_v2.py ---
"""
AEGIS — Causal Feature Engineering Pipeline V2

Guarantees:
1. Strict Causality (No Future Leakage):
   When `as_of` is supplied (either globally or per-account), ONLY transactions with
   `timestamp <= as_of` are used for transaction, temporal, account, and graph features.
2. Training-Serving Parity:
   Both batch (`extract_batch`) and single-account (`extract_account`) paths execute
   identical pure-array feature functions.
3. No Forbidden Features:
   Excludes account/tx/device raw identifiers, post-tx simulator balance columns,
   and dataset generation tags.
4. Versioned Schema (`FEATURE_SCHEMA_VERSION = "2.0.0"`).
"""

from collections import Counter
from datetime import datetime
import hashlib
import json
from typing import Any, Mapping, Sequence

import networkx as nx
import numpy as np
import pandas as pd

from ml.signals import (
    FEATURE_NAMES_V2_1_EXTRA,
    OPTIONAL_TELEMETRY_COLUMNS,
    P0Config,
    build_shared_ip_context,
    compute_account_p0_signals,
)
from ml.signals import (
    FEATURE_NAMES_P1_P2,
    build_p1_p2_batch_context,
    compute_account_p1_p2_signals,
)

FEATURE_SCHEMA_VERSION = "2.0.0"
FEATURE_SCHEMA_VERSION_V2_1 = "2.1.0"
FEATURE_SCHEMA_VERSION_V2_2 = "2.2.0"

# Excluded columns that must never enter model feature vectors
FORBIDDEN_FEATURE_COLUMNS = frozenset({
    "transaction_id",
    "sender_account_id",
    "receiver_account_id",
    "device_id",
    "oldbalanceOrg",
    "newbalanceOrig",
    "oldbalanceDest",
    "newbalanceDest",
    "isFraud",
    "is_fraud",
    "is_laundering",
    "isFlaggedFraud",
    "archetype",
    "label",
})

FEATURE_NAMES_V2: tuple[str, ...] = (
    # 1. Transaction & Amount Distribution (14)
    "tx_count",
    "send_count",
    "recv_count",
    "avg_amount",
    "median_amount",
    "amount_std",
    "amount_cv",
    "iqr_amount",
    "max_amount",
    "max_amount_ratio",
    "log_amount_mean",
    "round_amount_ratio",
    "near_threshold_ratio",
    "repeated_amount_ratio",
    # 2. Account-Level & Passthrough Structure (14)
    "total_sent",
    "total_recv",
    "net_flow",
    "send_recv_ratio",
    "passthrough_closeness",
    "rapid_passthrough_1h_count",
    "rapid_passthrough_24h_count",
    "unique_senders",
    "unique_receivers",
    "unique_counterparties",
    "counterparty_hhi",
    "reciprocity_ratio",
    "active_duration_hrs",
    "shared_device_accounts",
    # 3. Temporal Rolling Windows & Burstiness (12)
    "tx_velocity_per_day",
    "tx_velocity_per_hour",
    "inter_tx_min_sec",
    "inter_tx_median_sec",
    "inter_tx_cv",
    "rolling_max_1h_count",
    "rolling_max_24h_count",
    "rolling_max_1h_sum",
    "rolling_max_24h_sum",
    "burst_concentration_1h",
    "weekend_tx_ratio",
    "night_tx_ratio",
    # 4. Graph & Structural Features (12)
    "graph_in_degree",
    "graph_out_degree",
    "degree_asymmetry",
    "weighted_in_degree",
    "weighted_out_degree",
    "in_repeat_ratio",
    "out_repeat_ratio",
    "pagerank",
    "local_clustering",
    "cycle_3plus_count",
    "cycle_2_reciprocal_count",
    "avg_neighbor_degree",
)

FEATURE_NAMES_V2_1: tuple[str, ...] = FEATURE_NAMES_V2 + FEATURE_NAMES_V2_1_EXTRA
FEATURE_NAMES_V2_2: tuple[str, ...] = FEATURE_NAMES_V2_1 + FEATURE_NAMES_P1_P2

# Common internal reporting / review tiers (used strictly as proximity ratio, never binary truth)
_REPORTING_TIERS = np.array(
    [5_000.0, 10_000.0, 20_000.0, 25_000.0, 40_000.0, 50_000.0, 60_000.0, 100_000.0],
    dtype=float,
)


def feature_schema_digest() -> str:
    payload = json.dumps(
        {"version": FEATURE_SCHEMA_VERSION, "features": list(FEATURE_NAMES_V2)},
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def v2_1_feature_schema_digest() -> str:
    payload = json.dumps(
        {"version": FEATURE_SCHEMA_VERSION_V2_1, "features": list(FEATURE_NAMES_V2_1)},
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _rolling_max_window(ts_sec: np.ndarray, values: np.ndarray, window_sec: float) -> tuple[int, float]:
    """O(N) two-pointer sliding window maximum count & amount sum over sorted unix timestamps."""
    n = len(ts_sec)
    if n == 0:
        return 0, 0.0
    best_cnt = 1
    best_sum = float(values[0])
    cur_sum = 0.0
    left = 0
    for right in range(n):
        cur_sum += float(values[right])
        while ts_sec[right] - ts_sec[left] > window_sec:
            cur_sum -= float(values[left])
            left += 1
        cnt = right - left + 1
        if cnt > best_cnt:
            best_cnt = cnt
        if cur_sum > best_sum:
            best_sum = cur_sum
    return best_cnt, best_sum


def _rapid_passthrough_matches(
    recv_ts: np.ndarray,
    recv_amt: np.ndarray,
    send_ts: np.ndarray,
    send_amt: np.ndarray,
    max_gap_sec: float,
) -> int:
    """Count inbound transfers followed within `max_gap_sec` by an outbound transfer of similar magnitude."""
    if len(recv_ts) == 0 or len(send_ts) == 0:
        return 0
    matches = 0
    j = 0
    for i in range(len(recv_ts)):
        r_t = recv_ts[i]
        r_a = max(1e-6, recv_amt[i])
        while j < len(send_ts) and send_ts[j] < r_t:
            j += 1
        k = j
        while k < len(send_ts) and (send_ts[k] - r_t) <= max_gap_sec:
            ratio = send_amt[k] / r_a
            if 0.65 <= ratio <= 1.15:
                matches += 1
                break
            k += 1
    return matches


def _count_cycles_3plus(graph: nx.DiGraph, node: str, max_len: int = 5, budget: int = 200) -> int:
    """Count simple directed cycles of length >= 3 (explicitly ignoring 2-node reciprocal A<->B pairs)."""
    if node not in graph or graph.out_degree(node) == 0 or graph.in_degree(node) == 0:
        return 0
    found = 0
    expansions = 0

    def _dfs(curr: str, depth: int, visited: set[str]) -> None:
        nonlocal found, expansions
        if found >= 3 or expansions >= budget:
            return
        for nbr in graph.successors(curr):
            expansions += 1
            if expansions >= budget or found >= 3:
                return
            if nbr == node and depth >= 3:
                found += 1
            elif nbr not in visited and depth < max_len:
                visited.add(nbr)
                _dfs(nbr, depth + 1, visited)
                visited.remove(nbr)

    _dfs(node, 1, {node})
    return found


def _prepare_causal_frame(
    df: pd.DataFrame,
    as_of: datetime | None = None,
) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(
            columns=[
                "transaction_id",
                "sender_account_id",
                "receiver_account_id",
                "amount",
                "timestamp",
                *OPTIONAL_TELEMETRY_COLUMNS,
            ]
        )
    clean = df.copy()
    clean["ts"] = pd.to_datetime(clean["timestamp"], errors="coerce", utc=True)
    clean = clean.dropna(subset=["ts", "sender_account_id", "receiver_account_id"])
    if as_of is not None:
        cutoff = pd.Timestamp(as_of)
        if cutoff.tzinfo is None:
            cutoff = cutoff.tz_localize("UTC")
        clean = clean[clean["ts"] <= cutoff]
    clean["sender_account_id"] = clean["sender_account_id"].astype(str)
    clean["receiver_account_id"] = clean["receiver_account_id"].astype(str)
    clean["amount"] = pd.to_numeric(clean["amount"], errors="coerce").fillna(0.0).clip(lower=0.0)
    if "device_id" not in clean.columns:
        clean["device_id"] = ""
    else:
        clean["device_id"] = clean["device_id"].where(clean["device_id"].notna(), "").astype(str)
        clean.loc[clean["device_id"].str.lower().isin({"nan", "none", "null", "unknown"}), "device_id"] = ""
    if "transaction_id" not in clean.columns:
        clean["transaction_id"] = [f"ROW_{i}" for i in range(len(clean))]
    else:
        clean["transaction_id"] = clean["transaction_id"].astype(str)
    return clean.sort_values("ts", kind="mergesort").reset_index(drop=True)


def _build_causal_graph_stats(clean: pd.DataFrame) -> dict[str, Any]:
    """Build directed graph and precompute global centrality metrics once per causal snapshot."""
    G = nx.DiGraph()
    account_devices: dict[str, set[str]] = {}
    device_accounts: dict[str, set[str]] = {}

    if clean.empty:
        return {
            "graph": G,
            "pagerank": {},
            "clustering": {},
            "account_devices": account_devices,
            "device_accounts": device_accounts,
        }

    for row in clean.itertuples(index=False):
        u = row.sender_account_id
        v = row.receiver_account_id
        amt = float(row.amount)
        dev = row.device_id
        if G.has_edge(u, v):
            G[u][v]["weight"] += amt
            G[u][v]["count"] += 1
        else:
            G.add_edge(u, v, weight=amt, count=1)
        if dev:
            account_devices.setdefault(u, set()).add(dev)
            device_accounts.setdefault(dev, set()).add(u)

    try:
        pr = nx.pagerank(G, alpha=0.85, max_iter=50) if G.number_of_nodes() > 0 else {}
    except Exception:
        pr = {}
    try:
        clust = nx.clustering(G.to_undirected()) if G.number_of_nodes() > 0 else {}
    except Exception:
        clust = {}

    return {
        "graph": G,
        "pagerank": pr,
        "clustering": clust,
        "account_devices": account_devices,
        "device_accounts": device_accounts,
    }


def _compute_single_account(
    account_id: str,
    send_rows: pd.DataFrame,
    recv_rows: pd.DataFrame,
    graph_stats: dict[str, Any],
) -> dict[str, float]:
    """Pure computation of all 52 causal V2 features for one account."""
    if send_rows.empty and recv_rows.empty:
        return {name: 0.0 for name in FEATURE_NAMES_V2}

    acc_txs = pd.concat([send_rows, recv_rows], ignore_index=True).drop_duplicates(
        subset=["transaction_id"]
    )
    acc_txs = acc_txs.sort_values("ts", kind="mergesort")

    amounts = acc_txs["amount"].to_numpy(dtype=float)
    ts_series = acc_txs["ts"]
    ts_sec = (ts_series.astype("int64") // 10**9).to_numpy(dtype=float)

    n_total = len(acc_txs)
    n_send = len(send_rows)
    n_recv = len(recv_rows)

    avg_amt = float(np.mean(amounts))
    med_amt = float(np.median(amounts))
    std_amt = float(np.std(amounts, ddof=0)) if n_total > 1 else 0.0
    cv_amt = std_amt / avg_amt if avg_amt > 1e-6 else 0.0
    q75, q25 = np.percentile(amounts, [75, 25]) if n_total > 1 else (amounts[0], amounts[0])
    iqr_amt = float(q75 - q25)
    max_amt = float(np.max(amounts))
    max_ratio = max_amt / (avg_amt + 1.0)
    log_amt_mean = float(np.mean(np.log1p(amounts)))

    # Round amounts (divisible by 500 or 1000) and near-threshold proximity ratio
    round_ratio = float(np.mean((amounts >= 100.0) & ((amounts % 500.0) < 1.0)))
    # Proximity within [0.88, 0.999] below any reporting tier
    ratios_to_tiers = amounts[:, None] / _REPORTING_TIERS[None, :]
    near_tier_mask = np.any((ratios_to_tiers >= 0.88) & (ratios_to_tiers < 1.0), axis=1)
    near_threshold_ratio = float(np.mean(near_tier_mask))

    # Repeated exact or near-exact ($10 rounded bucket) amounts
    rounded_buckets = np.round(amounts / 10.0)
    bucket_counts = Counter(rounded_buckets.tolist())
    repeated_txs = sum(c for c in bucket_counts.values() if c >= 2)
    repeated_amount_ratio = float(repeated_txs / max(1, n_total))

    # Account flows
    s_amt = send_rows["amount"].to_numpy(dtype=float) if not send_rows.empty else np.empty(0)
    r_amt = recv_rows["amount"].to_numpy(dtype=float) if not recv_rows.empty else np.empty(0)
    s_ts = (send_rows["ts"].astype("int64") // 10**9).to_numpy(dtype=float) if not send_rows.empty else np.empty(0)
    r_ts = (recv_rows["ts"].astype("int64") // 10**9).to_numpy(dtype=float) if not recv_rows.empty else np.empty(0)

    total_sent = float(np.sum(s_amt))
    total_recv = float(np.sum(r_amt))
    net_flow = total_recv - total_sent
    send_recv_ratio = total_sent / (total_recv + 1.0)
    passthrough_closeness = (
        max(0.0, 1.0 - abs(total_sent - total_recv) / (total_sent + total_recv + 1.0))
        if (total_sent > 0 and total_recv > 0)
        else 0.0
    )

    rapid_1h = _rapid_passthrough_matches(r_ts, r_amt, s_ts, s_amt, 3600.0)
    rapid_24h = _rapid_passthrough_matches(r_ts, r_amt, s_ts, s_amt, 86400.0)

    senders_set = set(recv_rows["sender_account_id"].tolist()) if not recv_rows.empty else set()
    receivers_set = set(send_rows["receiver_account_id"].tolist()) if not send_rows.empty else set()
    senders_set.discard(account_id)
    receivers_set.discard(account_id)
    all_cp = senders_set.union(receivers_set)
    mutual_cp = senders_set.intersection(receivers_set)
    reciprocity_ratio = float(len(mutual_cp) / len(all_cp)) if all_cp else 0.0

    # Counterparty concentration (Herfindahl-Hirschman Index across counterparties)
    cp_list = (
        (recv_rows["sender_account_id"].tolist() if not recv_rows.empty else [])
        + (send_rows["receiver_account_id"].tolist() if not send_rows.empty else [])
    )
    cp_counts = Counter(cp for cp in cp_list if cp != account_id)
    total_cp_edges = sum(cp_counts.values())
    counterparty_hhi = (
        float(sum((c / total_cp_edges) ** 2 for c in cp_counts.values()))
        if total_cp_edges > 0
        else 0.0
    )

    duration_sec = max(60.0, float(ts_sec[-1] - ts_sec[0])) if n_total > 1 else 3600.0
    active_hrs = duration_sec / 3600.0
    vel_day = n_total / max(1.0 / 24.0, duration_sec / 86400.0)
    vel_hr = n_total / max(1.0, active_hrs)

    if n_total > 1:
        diffs = np.diff(ts_sec)
        inter_min = float(np.min(diffs))
        inter_med = float(np.median(diffs))
        inter_mean = float(np.mean(diffs))
        inter_std = float(np.std(diffs))
        inter_cv = inter_std / inter_mean if inter_mean > 1e-6 else 0.0
    else:
        inter_min = inter_med = inter_cv = 0.0

    max_1h_cnt, max_1h_sum = _rolling_max_window(ts_sec, amounts, 3600.0)
    max_24h_cnt, max_24h_sum = _rolling_max_window(ts_sec, amounts, 86400.0)
    burst_conc_1h = float(max_1h_cnt / max(1, n_total))

    weekdays = ts_series.dt.weekday.to_numpy()
    hours = ts_series.dt.hour.to_numpy()
    weekend_ratio = float(np.mean(weekdays >= 5))
    night_ratio = float(np.mean((hours >= 22) | (hours <= 5)))

    # Shared devices
    account_devices = graph_stats["account_devices"]
    device_accounts = graph_stats["device_accounts"]
    shared_accs: set[str] = set()
    for dev in account_devices.get(account_id, set()):
        shared_accs.update(device_accounts.get(dev, set()))
    shared_accs.discard(account_id)

    # Graph structural metrics
    G: nx.DiGraph = graph_stats["graph"]
    if account_id in G:
        in_edges = list(G.in_edges(account_id, data=True))
        out_edges = list(G.out_edges(account_id, data=True))
        g_in_deg = len(in_edges)
        g_out_deg = len(out_edges)
        deg_asym = (g_out_deg - g_in_deg) / (g_out_deg + g_in_deg + 1.0)
        w_in = float(sum(float(d.get("weight", 0.0)) for _, _, d in in_edges))
        w_out = float(sum(float(d.get("weight", 0.0)) for _, _, d in out_edges))
        in_txs = sum(int(d.get("count", 0)) for _, _, d in in_edges)
        out_txs = sum(int(d.get("count", 0)) for _, _, d in out_edges)
        in_rep = 1.0 - (g_in_deg / in_txs) if in_txs > 0 else 0.0
        out_rep = 1.0 - (g_out_deg / out_txs) if out_txs > 0 else 0.0
        pagerank_val = float(graph_stats["pagerank"].get(account_id, 0.0))
        clust_val = float(graph_stats["clustering"].get(account_id, 0.0))
        cycles_3plus = float(_count_cycles_3plus(G, account_id))
        cycle_2_recip = float(len(mutual_cp))
        neighbors = set(G.predecessors(account_id)).union(set(G.successors(account_id)))
        avg_nbr_deg = (
            float(np.mean([G.degree(n) for n in neighbors]))
            if neighbors
            else 0.0
        )
    else:
        g_in_deg = g_out_deg = 0
        deg_asym = w_in = w_out = in_rep = out_rep = 0.0
        pagerank_val = clust_val = cycles_3plus = cycle_2_recip = avg_nbr_deg = 0.0

    return {
        "tx_count": float(n_total),
        "send_count": float(n_send),
        "recv_count": float(n_recv),
        "avg_amount": round(avg_amt, 4),
        "median_amount": round(med_amt, 4),
        "amount_std": round(std_amt, 4),
        "amount_cv": round(cv_amt, 4),
        "iqr_amount": round(iqr_amt, 4),
        "max_amount": round(max_amt, 4),
        "max_amount_ratio": round(max_ratio, 4),
        "log_amount_mean": round(log_amt_mean, 4),
        "round_amount_ratio": round(round_ratio, 4),
        "near_threshold_ratio": round(near_threshold_ratio, 4),
        "repeated_amount_ratio": round(repeated_amount_ratio, 4),
        "total_sent": round(total_sent, 4),
        "total_recv": round(total_recv, 4),
        "net_flow": round(net_flow, 4),
        "send_recv_ratio": round(send_recv_ratio, 4),
        "passthrough_closeness": round(passthrough_closeness, 4),
        "rapid_passthrough_1h_count": float(rapid_1h),
        "rapid_passthrough_24h_count": float(rapid_24h),
        "unique_senders": float(len(senders_set)),
        "unique_receivers": float(len(receivers_set)),
        "unique_counterparties": float(len(all_cp)),
        "counterparty_hhi": round(counterparty_hhi, 4),
        "reciprocity_ratio": round(reciprocity_ratio, 4),
        "active_duration_hrs": round(active_hrs, 4),
        "shared_device_accounts": float(len(shared_accs)),
        "tx_velocity_per_day": round(vel_day, 4),
        "tx_velocity_per_hour": round(vel_hr, 4),
        "inter_tx_min_sec": round(inter_min, 2),
        "inter_tx_median_sec": round(inter_med, 2),
        "inter_tx_cv": round(inter_cv, 4),
        "rolling_max_1h_count": float(max_1h_cnt),
        "rolling_max_24h_count": float(max_24h_cnt),
        "rolling_max_1h_sum": round(max_1h_sum, 4),
        "rolling_max_24h_sum": round(max_24h_sum, 4),
        "burst_concentration_1h": round(burst_conc_1h, 4),
        "weekend_tx_ratio": round(weekend_ratio, 4),
        "night_tx_ratio": round(night_ratio, 4),
        "graph_in_degree": float(g_in_deg),
        "graph_out_degree": float(g_out_deg),
        "degree_asymmetry": round(deg_asym, 4),
        "weighted_in_degree": round(w_in, 4),
        "weighted_out_degree": round(w_out, 4),
        "in_repeat_ratio": round(in_rep, 4),
        "out_repeat_ratio": round(out_rep, 4),
        "pagerank": round(pagerank_val, 6),
        "local_clustering": round(clust_val, 4),
        "cycle_3plus_count": float(cycles_3plus),
        "cycle_2_reciprocal_count": float(cycle_2_recip),
        "avg_neighbor_degree": round(avg_nbr_deg, 4),
    }


class FeatureExtractorV2:
    """Reproducible, strictly causal Feature Engineering V2 pipeline."""

    schema_version = FEATURE_SCHEMA_VERSION
    feature_names = list(FEATURE_NAMES_V2)

    @staticmethod
    def extract_account(
        account_id: str,
        df: pd.DataFrame,
        *,
        as_of: datetime | None = None,
        prepared_df: pd.DataFrame | None = None,
        graph_stats: dict[str, Any] | None = None,
        include_v2_1: bool = False,
        include_p1_p2: bool = False,
        p0_config: P0Config | None = None,
        shared_ip_context: dict[str, tuple[int, int]] | None = None,
        p1_p2_context: dict[str, Any] | None = None,
    ) -> dict[str, float]:
        clean = prepared_df if prepared_df is not None else _prepare_causal_frame(df, as_of=as_of)
        if clean.empty:
            base_names = (
                FEATURE_NAMES_V2_2
                if include_p1_p2
                else (FEATURE_NAMES_V2_1 if include_v2_1 else FEATURE_NAMES_V2)
            )
            empty_feats = {name: 0.0 for name in base_names}
            if include_v2_1 or include_p1_p2:
                empty_feats["is_cold_start"] = 1.0
                empty_feats["probe_then_spike_ratio"] = 1.0
            return empty_feats
        stats = graph_stats if graph_stats is not None else _build_causal_graph_stats(clean)
        send_rows = clean[clean["sender_account_id"] == account_id]
        recv_rows = clean[clean["receiver_account_id"] == account_id]
        feats = _compute_single_account(account_id, send_rows, recv_rows, stats)
        acc_txs = None
        if include_v2_1 or include_p1_p2:
            cfg = p0_config or P0Config()
            ip_ctx = (
                shared_ip_context
                if shared_ip_context is not None
                else build_shared_ip_context(clean, cfg=cfg)
            )
            acc_txs = clean[
                (clean["sender_account_id"] == account_id)
                | (clean["receiver_account_id"] == account_id)
            ]
            p0 = compute_account_p0_signals(
                account_id,
                acc_txs,
                send_rows,
                recv_rows,
                as_of=as_of,
                cfg=cfg,
                shared_ip_stats=ip_ctx.get(account_id),
            )
            feats.update(p0["features"])
        if include_p1_p2:
            if acc_txs is None:
                acc_txs = clean[
                    (clean["sender_account_id"] == account_id)
                    | (clean["receiver_account_id"] == account_id)
                ]
            p1_ctx = (
                p1_p2_context
                if p1_p2_context is not None
                else build_p1_p2_batch_context(clean)
            )
            p1p2 = compute_account_p1_p2_signals(
                account_id,
                acc_txs,
                send_rows,
                recv_rows,
                as_of=as_of,
                batch_ctx=p1_ctx,
            )
            feats.update(p1p2["features"])
        return feats

    @staticmethod
    def extract_batch(
        df: pd.DataFrame,
        accounts: Sequence[str],
        *,
        as_of: datetime | None = None,
        per_account_cutoff: Mapping[str, datetime] | None = None,
        include_v2_1: bool = False,
        include_p1_p2: bool = False,
        p0_config: P0Config | None = None,
    ) -> pd.DataFrame:
        """Compute exact V2 (or V2.1 P0 / V2.2 P1-P2) features for a batch of accounts.

        If `per_account_cutoff` is provided, each account is strictly isolated to transactions
        at or before its own cutoff timestamp (eliminating cross-account future leaks).
        """
        cfg = p0_config or P0Config()
        want_v21 = bool(include_v2_1 or include_p1_p2)
        if per_account_cutoff:
            rows = []
            for acc in accounts:
                cutoff = per_account_cutoff.get(acc, as_of)
                clean_acc = _prepare_causal_frame(df, as_of=cutoff)
                stats_acc = _build_causal_graph_stats(clean_acc)
                s_rows = clean_acc[clean_acc["sender_account_id"] == acc]
                r_rows = clean_acc[clean_acc["receiver_account_id"] == acc]
                feat = _compute_single_account(acc, s_rows, r_rows, stats_acc)
                acc_txs = None
                if want_v21:
                    acc_txs = clean_acc[
                        (clean_acc["sender_account_id"] == acc)
                        | (clean_acc["receiver_account_id"] == acc)
                    ]
                    ip_ctx = build_shared_ip_context(clean_acc, cfg=cfg)
                    p0 = compute_account_p0_signals(
                        acc,
                        acc_txs,
                        s_rows,
                        r_rows,
                        as_of=cutoff,
                        cfg=cfg,
                        shared_ip_stats=ip_ctx.get(acc),
                    )
                    feat.update(p0["features"])
                if include_p1_p2:
                    if acc_txs is None:
                        acc_txs = clean_acc[
                            (clean_acc["sender_account_id"] == acc)
                            | (clean_acc["receiver_account_id"] == acc)
                        ]
                    p1_ctx = build_p1_p2_batch_context(clean_acc)
                    p1p2 = compute_account_p1_p2_signals(
                        acc,
                        acc_txs,
                        s_rows,
                        r_rows,
                        as_of=cutoff,
                        batch_ctx=p1_ctx,
                    )
                    feat.update(p1p2["features"])
                rows.append({"account_id": acc, **feat})
            return pd.DataFrame(rows)

        clean = _prepare_causal_frame(df, as_of=as_of)
        stats = _build_causal_graph_stats(clean)
        ip_ctx = build_shared_ip_context(clean, cfg=cfg) if want_v21 else None
        p1_ctx = build_p1_p2_batch_context(clean) if include_p1_p2 else None
        send_groups = {k: g for k, g in clean.groupby("sender_account_id", sort=False)}
        recv_groups = {k: g for k, g in clean.groupby("receiver_account_id", sort=False)}
        empty = clean.iloc[0:0]

        rows = []
        for acc in accounts:
            s_rows = send_groups.get(acc, empty)
            r_rows = recv_groups.get(acc, empty)
            feat = _compute_single_account(acc, s_rows, r_rows, stats)
            acc_txs = None
            if want_v21:
                if s_rows.empty:
                    acc_txs = r_rows
                elif r_rows.empty:
                    acc_txs = s_rows
                else:
                    acc_txs = clean.loc[s_rows.index.union(r_rows.index)]
                p0 = compute_account_p0_signals(
                    acc,
                    acc_txs,
                    s_rows,
                    r_rows,
                    as_of=as_of,
                    cfg=cfg,
                    shared_ip_stats=ip_ctx.get(acc) if ip_ctx else None,
                )
                feat.update(p0["features"])
            if include_p1_p2:
                if acc_txs is None:
                    acc_txs = clean.loc[s_rows.index.union(r_rows.index)] if not (s_rows.empty and r_rows.empty) else empty
                p1p2 = compute_account_p1_p2_signals(
                    acc,
                    acc_txs,
                    s_rows,
                    r_rows,
                    as_of=as_of,
                    batch_ctx=p1_ctx,
                )
                feat.update(p1p2["features"])
            rows.append({"account_id": acc, **feat})
        return pd.DataFrame(rows)


class FeatureExtractorV22(FeatureExtractorV2):
    """V2.2 Full Causal Extractor (V2 52 + P0 24 + P1/P2/Adversarial 27 = 103 features)."""

    schema_version = FEATURE_SCHEMA_VERSION_V2_2
    feature_names = list(FEATURE_NAMES_V2_2)

    @staticmethod
    def extract_account(
        account_id: str,
        df: pd.DataFrame,
        *,
        as_of: datetime | None = None,
        prepared_df: pd.DataFrame | None = None,
        graph_stats: dict[str, Any] | None = None,
        include_v2_1: bool = True,
        include_p1_p2: bool = True,
        p0_config: P0Config | None = None,
        shared_ip_context: dict[str, tuple[int, int]] | None = None,
        p1_p2_context: dict[str, Any] | None = None,
    ) -> dict[str, float]:
        return FeatureExtractorV2.extract_account(
            account_id,
            df,
            as_of=as_of,
            prepared_df=prepared_df,
            graph_stats=graph_stats,
            include_v2_1=include_v2_1,
            include_p1_p2=include_p1_p2,
            p0_config=p0_config,
            shared_ip_context=shared_ip_context,
            p1_p2_context=p1_p2_context,
        )

    @staticmethod
    def extract_batch(
        df: pd.DataFrame,
        accounts: Sequence[str],
        *,
        as_of: datetime | None = None,
        per_account_cutoff: Mapping[str, datetime] | None = None,
        include_v2_1: bool = True,
        include_p1_p2: bool = True,
        p0_config: P0Config | None = None,
    ) -> pd.DataFrame:
        return FeatureExtractorV2.extract_batch(
            df,
            accounts,
            as_of=as_of,
            per_account_cutoff=per_account_cutoff,
            include_v2_1=include_v2_1,
            include_p1_p2=include_p1_p2,
            p0_config=p0_config,
        )


class FeatureExtractorV21(FeatureExtractorV2):
    """Backward-compatible V2.1 Feature Extractor (52 V2 + 24 P0 signal features = 76)."""

    schema_version = FEATURE_SCHEMA_VERSION_V2_1
    feature_names = list(FEATURE_NAMES_V2_1)

    @staticmethod
    def extract_account(
        account_id: str,
        df: pd.DataFrame,
        *,
        as_of: datetime | None = None,
        prepared_df: pd.DataFrame | None = None,
        graph_stats: dict[str, Any] | None = None,
        include_v2_1: bool = True,
        p0_config: P0Config | None = None,
        shared_ip_context: dict[str, tuple[int, int]] | None = None,
    ) -> dict[str, float]:
        return FeatureExtractorV2.extract_account(
            account_id,
            df,
            as_of=as_of,
            prepared_df=prepared_df,
            graph_stats=graph_stats,
            include_v2_1=include_v2_1,
            p0_config=p0_config,
            shared_ip_context=shared_ip_context,
        )

    @staticmethod
    def extract_batch(
        df: pd.DataFrame,
        accounts: Sequence[str],
        *,
        as_of: datetime | None = None,
        per_account_cutoff: Mapping[str, datetime] | None = None,
        include_v2_1: bool = True,
        p0_config: P0Config | None = None,
    ) -> pd.DataFrame:
        return FeatureExtractorV2.extract_batch(
            df,
            accounts,
            as_of=as_of,
            per_account_cutoff=per_account_cutoff,
            include_v2_1=include_v2_1,
            p0_config=p0_config,
        )

# --- features/scam_signals.py ---
"""Scam / fake-job / KYC behavioural signals.

Point-in-time account-level indicators for:
1. newly opened account rapid cash-out
2. dormant account suddenly becoming high-velocity (KYC burst)
3. salary/job-deposit lure splitting
4. suspicious narration / channel keywords

All thresholds are explicit module constants and every function returns plain
numeric features plus reason codes so callers can explain a firing signal.
"""

import re
from typing import Any, Mapping

import numpy as np
import pandas as pd

NEW_ACCOUNT_DAYS = 30.0
RAPID_CASHOUT_WINDOW_HOURS = 24.0
DORMANT_DAYS = 90.0
VELOCITY_BURST_COUNT = 3
LURE_SPLIT_MIN_INBOUND = 2
LURE_SPLIT_MIN_OUTBOUND = 2
LURE_RETENTION_MAX = 0.25

SUSPICIOUS_NARRATION_KEYWORDS: tuple[str, ...] = (
    "salary",
    "payroll",
    "joining bonus",
    "job deposit",
    "training fee",
    "registration fee",
    "refund",
    "lottery",
    "prize",
    "courier",
    "customs",
    "digital arrest",
    "police",
    "cbi",
    "ed",
    "kyc",
    "loan",
    "investment",
    "task",
    "part time",
    "telegram",
    "whatsapp",
)
SUSPICIOUS_CHANNEL_KEYWORDS: tuple[str, ...] = (
    "telegram",
    "whatsapp",
    "remote_access",
    "screen_share",
    "anydesk",
    "unknown_web",
    "api",
)


def _col(df: pd.DataFrame, name: str) -> pd.Series | None:
    if name in df.columns:
        return df[name]
    return None


def _first_col(df: pd.DataFrame, *names: str) -> pd.Series | None:
    for name in names:
        series = _col(df, name)
        if series is not None:
            return series
    return None


def _bool(series: pd.Series) -> np.ndarray:
    return series.fillna(False).astype(bool).to_numpy()


def keyword_match(values: pd.Series, keywords: tuple[str, ...]) -> np.ndarray:
    """Return boolean mask where any keyword appears (case-insensitive)."""
    pattern = "|".join(re.escape(k) for k in keywords)
    return values.fillna("").astype(str).str.lower().str.contains(pattern, regex=True).to_numpy()


def _normalise_events(
    transactions: pd.DataFrame,
    account_id: str,
    account_opened_at: Any = None,
) -> pd.DataFrame:
    df = transactions.copy()
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
    else:
        df["timestamp"] = pd.NaT

    direction = _col(df, "direction")
    if direction is None and {"sender_account_id", "receiver_account_id"}.issubset(df.columns):
        is_sender = df["sender_account_id"].astype(str) == str(account_id)
        is_receiver = df["receiver_account_id"].astype(str) == str(account_id)
        direction = pd.Series(
            np.where(is_sender, "out", np.where(is_receiver, "in", "other")), index=df.index
        )
    elif direction is None:
        direction = pd.Series("out", index=df.index)
    df["_direction"] = direction.astype(str).str.lower().str[:3].replace(
        {"sen": "out", "rec": "in", "cre": "in", "deb": "out"}
    )
    df = df[df["_direction"].isin(["in", "out"])].copy()
    amount = _col(df, "amount")
    df["amount"] = (
        pd.to_numeric(amount, errors="coerce").fillna(0.0)
        if amount is not None
        else pd.Series(0.0, index=df.index)
    )
    df["_opened_at"] = (
        pd.to_datetime(account_opened_at, errors="coerce", utc=True)
        if account_opened_at is not None
        else pd.NaT
    )
    if df["timestamp"].notna().any():
        df = df.sort_values("timestamp", kind="mergesort")
    return df.reset_index(drop=True)


def compute_scam_kyc_signals(
    transactions: pd.DataFrame,
    account_id: str,
    *,
    account_opened_at: Any = None,
    as_of: Any = None,
) -> dict[str, Any]:
    """Compute account-level scam/KYC signals from transaction rows.

    ``transactions`` may be either an account's rows with a ``direction`` column
    or a transfer table with sender/receiver account columns. Rows after
    ``as_of`` are ignored, preserving strict causality.
    """
    df = _normalise_events(transactions, account_id, account_opened_at)
    if as_of is not None and df["timestamp"].notna().any():
        cutoff = pd.to_datetime(as_of, utc=True)
        df = df[df["timestamp"].isna() | (df["timestamp"] <= cutoff)]

    reasons: list[str] = []
    in_df = df[df["_direction"] == "in"]
    out_df = df[df["_direction"] == "out"]
    in_sum = float(in_df["amount"].sum())
    out_sum = float(out_df["amount"].sum())
    in_count = int(len(in_df))
    out_count = int(len(out_df))

    # 1. Newly opened account rapid cash-out
    new_account_flag = 0.0
    rapid_cashout_flag = 0.0
    opened = pd.to_datetime(account_opened_at, errors="coerce", utc=True) if account_opened_at is not None else pd.NaT
    if pd.notna(opened) and not out_df.empty and out_df["timestamp"].notna().any():
        account_age_days = float((out_df["timestamp"].max() - opened).total_seconds() / 86400.0)
        if 0.0 <= account_age_days <= NEW_ACCOUNT_DAYS:
            new_account_flag = 1.0
            reasons.append("NEW_ACCOUNT")
        recent = out_df[out_df["timestamp"] >= opened]
        if not recent.empty and in_sum > 0:
            first_in = in_df["timestamp"].min() if in_df["timestamp"].notna().any() else pd.NaT
            if pd.notna(first_in):
                window_end = first_in + pd.Timedelta(hours=RAPID_CASHOUT_WINDOW_HOURS)
                rapid = out_df[(out_df["timestamp"] >= first_in) & (out_df["timestamp"] <= window_end)]
                if rapid["amount"].sum() >= 0.7 * in_sum:
                    rapid_cashout_flag = 1.0
                    reasons.append("RAPID_CASHOUT")

    # 2. Dormant-to-high-velocity burst
    dormant_burst_flag = 0.0
    dormancy_days = 0.0
    if len(df) >= 2:
        ts = df["timestamp"].dropna()
        if len(ts) >= 2:
            gaps = ts.diff().dt.total_seconds().dropna() / 86400.0
            dormancy_days = float(gaps.max()) if not gaps.empty else 0.0
            if dormancy_days >= DORMANT_DAYS:
                last_gap_idx = gaps.idxmax()
                pos = df.index.get_loc(last_gap_idx)
                burst = df.iloc[pos:]
                burst_ts = burst["timestamp"].dropna()
                if len(burst) >= VELOCITY_BURST_COUNT and len(burst_ts) >= 2:
                    burst_span = (burst_ts.max() - burst_ts.min()).total_seconds() / 3600.0
                    if burst_span <= 72.0:
                        dormant_burst_flag = 1.0
                        reasons.append("DORMANT_BURST")

    # 3. Salary/job-deposit lure splitting
    lure_split_flag = 0.0
    narration_in = _first_col(in_df, "narration", "description", "channel")
    lure_matches = 0
    if narration_in is not None:
        lure_matches = int(keyword_match(narration_in, SUSPICIOUS_NARRATION_KEYWORDS).sum())
    enough_in = in_count >= LURE_SPLIT_MIN_INBOUND and (lure_matches > 0 or in_count >= 3)
    enough_out = out_count >= LURE_SPLIT_MIN_OUTBOUND
    retention = (in_sum - out_sum) / in_sum if in_sum > 0 else 1.0
    if enough_in and enough_out and retention <= LURE_RETENTION_MAX:
        lure_split_flag = 1.0
        reasons.append("LURE_SPLIT")

    # 4. Suspicious narration / channel keywords
    narration = _first_col(df, "narration", "description")
    channel = _col(df, "channel")
    narration_hits = int(keyword_match(narration, SUSPICIOUS_NARRATION_KEYWORDS).sum()) if narration is not None else 0
    channel_hits = int(keyword_match(channel, SUSPICIOUS_CHANNEL_KEYWORDS).sum()) if channel is not None else 0
    suspicious_narration_flag = 1.0 if narration_hits > 0 else 0.0
    suspicious_channel_flag = 1.0 if channel_hits > 0 else 0.0
    if suspicious_narration_flag:
        reasons.append("SUSPICIOUS_NARRATION")
    if suspicious_channel_flag:
        reasons.append("SUSPICIOUS_CHANNEL")

    # Composite bounded index in [0, 1]
    score = (
        0.20 * new_account_flag
        + 0.25 * rapid_cashout_flag
        + 0.20 * dormant_burst_flag
        + 0.25 * lure_split_flag
        + 0.05 * suspicious_narration_flag
        + 0.05 * suspicious_channel_flag
    )
    return {
        "scam_new_account_flag": new_account_flag,
        "scam_rapid_cashout_flag": rapid_cashout_flag,
        "scam_dormant_burst_flag": dormant_burst_flag,
        "scam_lure_split_flag": lure_split_flag,
        "scam_suspicious_narration_flag": suspicious_narration_flag,
        "scam_suspicious_channel_flag": suspicious_channel_flag,
        "scam_retention_ratio": round(float(np.clip(retention, -10.0, 10.0)), 4),
        "scam_dormancy_days": round(dormancy_days, 2),
        "scam_score": round(float(score), 4),
        "scam_reason_codes": reasons,
    }


SCAM_FEATURE_NAMES: tuple[str, ...] = (
    "scam_new_account_flag",
    "scam_rapid_cashout_flag",
    "scam_dormant_burst_flag",
    "scam_lure_split_flag",
    "scam_suspicious_narration_flag",
    "scam_suspicious_channel_flag",
    "scam_retention_ratio",
    "scam_dormancy_days",
)


def enrich_accounts_with_scam_signals(
    transactions: pd.DataFrame,
    account_ids: list[str],
    *,
    account_opened_at: Mapping[str, Any] | None = None,
    as_of: Any = None,
) -> pd.DataFrame:
    """Return one signal row per account (useful for batch scoring and audits)."""
    opened_map = account_opened_at or {}
    rows: list[dict[str, Any]] = []
    for account_id in account_ids:
        signals = compute_scam_kyc_signals(
            transactions,
            str(account_id),
            account_opened_at=opened_map.get(str(account_id)),
            as_of=as_of,
        )
        rows.append({"account_id": str(account_id), **signals})
    return pd.DataFrame(rows)
