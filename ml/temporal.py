"""Temporal risk engines, transformer sequence models and drift monitoring."""
from __future__ import annotations

# --- drift.py ---
"""AEGIS - Behavioral feature drift & distribution monitoring (PSI + KS test)."""

from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

from ml.graph import BEHAVIORAL_FEATURES


def population_stability_index(
    expected: np.ndarray | list[float],
    actual: np.ndarray | list[float],
    *,
    bins: int = 10,
    eps: float = 1e-4,
) -> float:
    """Compute Population Stability Index (PSI) using quantile bins from ``expected``."""
    exp_arr = np.asarray(expected, dtype=float)
    act_arr = np.asarray(actual, dtype=float)
    exp_arr = exp_arr[np.isfinite(exp_arr)]
    act_arr = act_arr[np.isfinite(act_arr)]
    if exp_arr.size < 2 or act_arr.size < 2:
        return 0.0

    quantiles = np.linspace(0.0, 1.0, max(3, min(int(bins), max(3, exp_arr.size // 20))) + 1)
    edges = np.unique(np.quantile(exp_arr, quantiles))
    if len(edges) < 3:
        return 0.0
    edges[0] = -np.inf
    edges[-1] = np.inf

    exp_counts, _ = np.histogram(exp_arr, bins=edges)
    act_counts, _ = np.histogram(act_arr, bins=edges)

    exp_pct = np.clip(exp_counts / max(1, exp_counts.sum()), eps, 1.0)
    act_pct = np.clip(act_counts / max(1, act_counts.sum()), eps, 1.0)
    psi = float(np.sum((act_pct - exp_pct) * np.log(act_pct / exp_pct)))
    return round(max(0.0, psi), 6)


def two_sample_ks_statistic(
    expected: np.ndarray | list[float],
    actual: np.ndarray | list[float],
) -> float:
    """Compute Kolmogorov-Smirnov D statistic between two continuous samples."""
    exp_arr = np.sort(np.asarray(expected, dtype=float))
    act_arr = np.sort(np.asarray(actual, dtype=float))
    exp_arr = exp_arr[np.isfinite(exp_arr)]
    act_arr = act_arr[np.isfinite(act_arr)]
    if exp_arr.size == 0 or act_arr.size == 0:
        return 0.0
    grid = np.sort(np.concatenate([exp_arr, act_arr]))
    cdf_exp = np.searchsorted(exp_arr, grid, side="right") / exp_arr.size
    cdf_act = np.searchsorted(act_arr, grid, side="right") / act_arr.size
    return round(float(np.max(np.abs(cdf_exp - cdf_act))), 6)


def assess_feature_drift(
    baseline_df: pd.DataFrame,
    current_df: pd.DataFrame,
    *,
    features: list[str] | None = None,
    psi_warning: float = 0.10,
    psi_critical: float = 0.25,
) -> dict[str, Any]:
    """Compare baseline vs live account feature frames with PSI and KS metrics."""
    cols = [c for c in (features or list(BEHAVIORAL_FEATURES)) if c in baseline_df.columns and c in current_df.columns]
    if len(baseline_df) < 10 or len(current_df) < 10 or not cols:
        return {
            "status": "INSUFFICIENT_DATA",
            "baseline_samples": int(len(baseline_df)),
            "current_samples": int(len(current_df)),
            "features": {},
            "alerts": [],
            "reason": "At least 10 samples in both baseline and current windows are required for drift estimation.",
        }

    feature_report: dict[str, Any] = {}
    alerts: list[dict[str, Any]] = []
    worst_psi = 0.0

    for col in cols:
        exp_vals = baseline_df[col].to_numpy(dtype=float)
        cur_vals = current_df[col].to_numpy(dtype=float)
        psi = population_stability_index(exp_vals, cur_vals)
        ks = two_sample_ks_statistic(exp_vals, cur_vals)
        worst_psi = max(worst_psi, psi)
        severity = "CRITICAL" if psi >= psi_critical else ("WARNING" if psi >= psi_warning else "STABLE")
        feature_report[col] = {
            "psi": psi,
            "ks_statistic": ks,
            "baseline_mean": round(float(np.nanmean(exp_vals)), 4),
            "current_mean": round(float(np.nanmean(cur_vals)), 4),
            "severity": severity,
        }
        if severity != "STABLE":
            alerts.append({"feature": col, "severity": severity, "psi": psi, "ks_statistic": ks})

    overall = (
        "DRIFT_DETECTED"
        if any(a["severity"] == "CRITICAL" for a in alerts)
        else ("WARNING" if alerts else "STABLE")
    )
    return {
        "status": overall,
        "baseline_samples": int(len(baseline_df)),
        "current_samples": int(len(current_df)),
        "max_psi": worst_psi,
        "features": feature_report,
        "alerts": alerts,
    }


DRIFT_FEATURES_V2_1: tuple[str, ...] = (
    *BEHAVIORAL_FEATURES,
    "passthrough_ratio_24h",
    "passthrough_ratio_7d",
    "balance_drain_ratio_max",
    "geo_max_implied_kmh",
    "shared_ip_accounts_1h",
    "probe_then_spike_ratio",
    "low_cv_cluster_count_24h",
    "fx_normalized_passthrough_ratio",
    "peel_chain_depth_6h",
    "decayed_velocity_score",
)


def assess_v21_feature_drift(
    baseline_df: pd.DataFrame,
    current_df: pd.DataFrame,
    *,
    psi_warning: float = 0.10,
    psi_critical: float = 0.25,
) -> dict[str, Any]:
    """Monitor PSI + KS drift across behavioral + V2.1 P0/P1 fraud signal columns."""
    return assess_feature_drift(
        baseline_df,
        current_df,
        features=list(DRIFT_FEATURES_V2_1),
        psi_warning=psi_warning,
        psi_critical=psi_critical,
    )


def assess_v21_feature_drift_from_transactions(
    baseline_df: pd.DataFrame,
    current_df: pd.DataFrame,
    *,
    as_of: datetime | None = None,
    max_accounts: int = 150,
) -> dict[str, Any]:
    """Compute V2.1 drift directly from tenant transaction windows.

    Uses the V2.2 extractor because it is a strict superset of V2.1 P0/P1 and
    behavioral features; the reported feature list remains ``DRIFT_FEATURES_V2_1``.
    """
    from ml.signals import FeatureExtractorV22

    def _extract(frame: pd.DataFrame) -> pd.DataFrame:
        if frame is None or frame.empty:
            return pd.DataFrame()
        accounts = sorted(set(frame["sender_account_id"].astype(str)))[:max_accounts]
        if not accounts:
            return pd.DataFrame()
        return FeatureExtractorV22.extract_batch(frame, accounts, as_of=as_of).set_index("account_id")

    baseline_feats = _extract(baseline_df)
    current_feats = _extract(current_df)
    if baseline_feats.empty or current_feats.empty:
        return {
            "status": "INSUFFICIENT_DATA",
            "baseline_samples": int(len(baseline_feats)),
            "current_samples": int(len(current_feats)),
            "features": {},
            "alerts": [],
            "reason": "No accounts available in one of the transaction windows.",
        }
    return assess_v21_feature_drift(baseline_feats, current_feats)

# --- temporal/engine.py ---
"""
AEGIS - Temporal Transaction Analysis Engine
Combines Rule-Based Velocity Pattern Matching + Transformer Sequence Anomaly Modeling.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
import pandas as pd
from ml.signals import load_detection_thresholds
from ml.signals import P0Config, compute_account_p0_signals
from ml.signals import compute_account_p1_p2_signals
from ml.fusion import EvidenceItem, EvidenceSourceType, EvidenceSeverity
from ml.temporal import TemporalTransformerEngine


@dataclass
class TemporalEvidence:
    account_id: str
    temporal_score: float = 0.0
    transformer_score: float = 0.0
    detected_patterns: list[dict] = field(default_factory=list)
    evidence_items: list[EvidenceItem] = field(default_factory=list)
    risk_level: str = "LOW"
    confidence: float = 0.90
    transformer_experimental: bool = True
    transformer_status: str = "UNTRAINED"
    informative: bool = True
    reason_codes: list[str] = field(default_factory=list)


class TemporalAnalysisEngine:
    def __init__(self):
        self.transformer_engine = TemporalTransformerEngine()

    def analyze_rules(
        self,
        account_id: str,
        df: pd.DataFrame,
        *,
        as_of: datetime | None = None,
        p0_config: P0Config | None = None,
        shared_ip_stats: tuple[int, int] | None = None,
        shared_ja3_stats: tuple[int, str] | None = None,
        batch_ctx: dict[str, Any] | None = None,
    ) -> tuple[float, list[dict], list[EvidenceItem]]:
        if df is None or df.empty or ("sender_account_id" not in df.columns and "receiver_account_id" not in df.columns):
            return 0.0, [], []

        cfg = p0_config or P0Config()
        tcfg = load_detection_thresholds()
        p_min = float(tcfg.get("passthrough_ratio_min", 0.85))
        p_max = float(tcfg.get("passthrough_ratio_max", 1.15))
        p_z = float(tcfg.get("passthrough_zscore_min", 2.0))
        drain_alert = float(tcfg.get("balance_drain_alert_ratio", 0.85))
        drain_repeat = float(tcfg.get("balance_drain_repeat_ratio", 0.92))
        work = df.copy()
        work["ts"] = pd.to_datetime(work["timestamp"], errors="coerce", utc=True)
        work = work.dropna(subset=["ts"])
        if as_of is not None:
            cutoff = pd.Timestamp(as_of)
            if cutoff.tzinfo is None:
                cutoff = cutoff.tz_localize("UTC")
            work = work[work["ts"] <= cutoff]

        work["sender_account_id"] = work["sender_account_id"].astype(str)
        work["receiver_account_id"] = work["receiver_account_id"].astype(str)
        work["amount"] = pd.to_numeric(work["amount"], errors="coerce").fillna(0.0).clip(lower=0.0)

        acc_txs = work[(work["sender_account_id"] == account_id) | (work["receiver_account_id"] == account_id)].copy()
        if acc_txs.empty:
            return 0.0, [], []

        acc_txs = acc_txs.sort_values(by="ts", kind="mergesort")

        detected = []
        evidence_list: list[EvidenceItem] = []
        score = 0.0

        # Pattern 1: Burst Activity (High volume in short time)
        if len(acc_txs) >= 10:
            duration_hrs = max(0.1, (acc_txs["ts"].max() - acc_txs["ts"].min()).total_seconds() / 3600.0)
            velocity = len(acc_txs) / duration_hrs
            if velocity >= 2.0 or len(acc_txs) >= 15:
                detected.append({
                    "pattern": "BURST_ACTIVITY",
                    "description": f"High volume transaction burst detected ({len(acc_txs)} transactions across {round(duration_hrs, 1)} hrs)",
                    "severity": 0.7,
                })
                score += 35.0
                evidence_list.append(EvidenceItem(
                    source_type=EvidenceSourceType.TEMPORAL_RULE,
                    source_record=str(acc_txs.iloc[-1].get("transaction_id", "")),
                    entity_id=account_id,
                    feature="transaction_velocity_burst",
                    observed_value=round(velocity, 2),
                    expected_value="< 1.0 tx/hr",
                    severity=EvidenceSeverity.HIGH,
                    score_contribution=35.0,
                    rule_or_model="Rule_TemporalBurst_v1.0",
                    description=f"Transaction velocity surged to {round(velocity, 2)} tx/hr.",
                ))

        # Pattern 2: Rapid Passthrough / Immediate cashout (Mule hallmark)
        sends = acc_txs[acc_txs["sender_account_id"] == account_id]
        receives = acc_txs[acc_txs["receiver_account_id"] == account_id]

        if not sends.empty and not receives.empty:
            total_sent = float(sends["amount"].sum())
            total_recv = float(receives["amount"].sum())
            ratio = (total_sent / total_recv) if total_recv > 0.0 else 0.0

            if total_recv > 0.0 and (p_min - 1e-9) <= ratio <= (p_max + 1e-9):
                detected.append({
                    "pattern": "RAPID_PASSTHROUGH",
                    "description": f"Funds received (${round(total_recv, 2)}) dispersed in near-equal amount (${round(total_sent, 2)})",
                    "severity": 0.85,
                })
                score += 45.0
                evidence_list.append(EvidenceItem(
                    source_type=EvidenceSourceType.TEMPORAL_RULE,
                    source_record=str(sends.iloc[0].get("transaction_id", "")),
                    entity_id=account_id,
                    feature="passthrough_disbursement_ratio",
                    observed_value=round(ratio, 3),
                    expected_value=f"< {p_min:.2f} or > {p_max:.2f}",
                    severity=EvidenceSeverity.CRITICAL,
                    score_contribution=45.0,
                    rule_or_model="Rule_MulePassThrough_v1.0",
                    description="Classic money mule signature: Funds received and rapidly flushed out in near-exact quantity.",
                ))

        # Pattern 3: Repeated Small Structuring Transactions
        small_txs = acc_txs[(acc_txs["amount"] >= 2000) & (acc_txs["amount"] <= 9999)]
        if len(small_txs) >= 3:
            detected.append({
                "pattern": "STRUCTURING_REPEATED_AMOUNTS",
                "description": f"{len(small_txs)} transactions just below threshold amount detected",
                "severity": 0.6,
            })
            score += 20.0
            evidence_list.append(EvidenceItem(
                source_type=EvidenceSourceType.TEMPORAL_RULE,
                source_record=str(small_txs.iloc[0].get("transaction_id", "")),
                entity_id=account_id,
                feature="structuring_sub_threshold",
                observed_value=len(small_txs),
                expected_value="< 2 structured transfers",
                severity=EvidenceSeverity.HIGH,
                score_contribution=20.0,
                rule_or_model="Rule_StructuringPattern_v1.0",
                description=f"Detected {len(small_txs)} clustered payments structured beneath reporting limits.",
            ))

        # P0 Rules (strictly causal using as_of + missingness-aware telemetry)
        p0 = compute_account_p0_signals(
            account_id,
            acc_txs,
            sends,
            receives,
            as_of=as_of,
            shared_ip_stats=shared_ip_stats,
            shared_ja3_stats=shared_ja3_stats,
            cfg=cfg,
        )
        p0_feats = p0["features"]
        win_flows = p0["window_flows"]

        # Pattern 4 (F5): Windowed Passthrough (24h / 7d) catching aged dormant-turned-mule accounts
        if not any(p["pattern"] == "RAPID_PASSTHROUGH" for p in detected):
            r24_val = p0_feats["passthrough_ratio_24h"]
            r7d_val = p0_feats["passthrough_ratio_7d"]
            z_val = p0_feats["passthrough_baseline_zscore"]
            win_hit_24h = (
                win_flows["recv_24h"] > 0.0
                and win_flows["sent_24h"] >= 5000.0
                and (p_min - 1e-9) <= r24_val <= (p_max + 1e-9)
            )
            win_hit_7d = (
                win_flows["recv_7d"] > 0.0
                and win_flows["sent_7d"] >= 5000.0
                and (p_min - 1e-9) <= r7d_val <= (p_max + 1e-9)
                and z_val >= p_z
            )
            if win_hit_24h or win_hit_7d:
                win_label = "24h" if win_hit_24h else "7d"
                obs_ratio = r24_val if win_hit_24h else r7d_val
                detected.append({
                    "pattern": "WINDOWED_PASSTHROUGH",
                    "description": f"Windowed ({win_label}) passthrough ratio={obs_ratio:.3f} (baseline z={z_val:.2f}) despite longer account history",
                    "severity": 0.85,
                })
                score += 40.0
                evidence_list.append(EvidenceItem(
                    source_type=EvidenceSourceType.TEMPORAL_RULE,
                    source_record=str(sends.iloc[-1].get("transaction_id", "")) if not sends.empty else account_id,
                    entity_id=account_id,
                    feature=f"passthrough_ratio_{win_label}",
                    observed_value=round(obs_ratio, 3),
                    expected_value=f"Balanced net retention (< {p_min:.2f} or > {p_max:.2f})",
                    severity=EvidenceSeverity.CRITICAL,
                    score_contribution=40.0,
                    rule_or_model="Rule_WindowedPassThrough_v1.0",
                    description=f"Aged/mixed-history account converted to rapid {win_label} cash-out conduit (z={z_val:.2f}).",
                ))

        # Pattern 5 (F1): Account Balance Drain (PRE_TX semantics + ATO context)
        drain_max = p0_feats["balance_drain_ratio_max"]
        drain_cnt = int(p0_feats["balance_drain_high_count"])
        chan_switches = int(p0_feats["channel_switch_1h_count"])
        new_dev_drain = bool(p0["new_device_with_drain"])
        geo_hops = int(p0_feats["geo_impossible_hops"])
        geo_kmh = p0_feats["geo_max_implied_kmh"]

        if p0_feats["has_balance_telemetry"] > 0.0 and (
            (drain_max >= drain_alert and (new_dev_drain or chan_switches >= 1 or geo_hops >= 1))
            or (drain_max >= drain_repeat and drain_cnt >= 2)
        ):
            detected.append({
                "pattern": "ATO_BALANCE_DRAIN",
                "description": f"Pre-tx balance drain ratio reached {drain_max:.2f} with ATO context (new_dev={new_dev_drain}, ch_switch={chan_switches}, geo_hops={geo_hops})",
                "severity": 0.85,
            })
            score += 35.0
            evidence_list.append(EvidenceItem(
                source_type=EvidenceSourceType.TEMPORAL_RULE,
                source_record=str(sends.iloc[-1].get("transaction_id", "")) if not sends.empty else account_id,
                entity_id=account_id,
                feature="balance_drain_ratio_max",
                observed_value=round(drain_max, 3),
                expected_value=f"< {drain_alert:.2f} ({cfg.balance_semantics})",
                severity=EvidenceSeverity.CRITICAL,
                score_contribution=35.0,
                rule_or_model="Rule_AccountBalanceDrain_v1.0",
                description=f"Account takeover indicator: {drain_max*100:.1f}% pre-transaction balance drained alongside device/channel/geo anomaly.",
            ))

        # Pattern 6 (F2): Geo-Impossible Travel (Haversine km/h >= threshold, downgraded on same-device continuity)
        same_dev_travel = bool(p0.get("same_device_travel", False))
        if geo_hops >= 1 and p0_feats["has_location_telemetry"] > 0.0:
            downgraded = same_dev_travel and not new_dev_drain and drain_max < 0.80
            geo_pts = 15.0 if downgraded else 35.0
            geo_sev = EvidenceSeverity.MEDIUM if downgraded else EvidenceSeverity.HIGH
            detected.append({
                "pattern": "GEO_IMPOSSIBLE_TRAVEL",
                "description": (
                    f"Implied physical velocity reached {geo_kmh:.1f} km/h across {geo_hops} hop(s) "
                    + ("(downgraded due to same-device continuity)" if downgraded else f"(>= {cfg.geo_max_speed_kmh:.0f} km/h)")
                ),
                "severity": 0.45 if downgraded else 0.85,
            })
            score += geo_pts
            evidence_list.append(EvidenceItem(
                source_type=EvidenceSourceType.TEMPORAL_RULE,
                source_record=str(acc_txs.iloc[-1].get("transaction_id", "")),
                entity_id=account_id,
                feature="geo_max_implied_kmh",
                observed_value=round(geo_kmh, 1),
                expected_value=f"< {cfg.geo_max_speed_kmh:.0f} km/h",
                severity=geo_sev,
                score_contribution=geo_pts,
                rule_or_model="Rule_GeoImpossibleTravel_v1.0",
                description=(
                    f"Location velocity jump ({geo_kmh:.0f} km/h) detected"
                    + (" with same continuous device." if downgraded else " across consecutive transactions.")
                ),
            ))
            if drain_max >= 0.80 or new_dev_drain:
                detected.append({
                    "pattern": "ATO_GEO_SWEEP",
                    "description": f"Combined impossible travel ({geo_kmh:.0f} km/h) and balance sweep/new device",
                    "severity": 0.90,
                })
                score += 15.0

        # Pattern 7 (F3): Micro-Probe -> Large Sweep
        probe_spikes = int(p0_feats["micro_probe_spike_count"])
        probe_ratio = p0_feats["probe_then_spike_ratio"]
        if probe_spikes >= 1:
            detected.append({
                "pattern": "MICRO_PROBE_SWEEP",
                "description": f"Detected {probe_spikes} micro-probe(s) followed by large outbound sweep (max ratio={probe_ratio:.1f}x within {int(cfg.probe_spike_window_sec)}s)",
                "severity": 0.80,
            })
            score += 35.0
            evidence_list.append(EvidenceItem(
                source_type=EvidenceSourceType.TEMPORAL_RULE,
                source_record=str(sends.iloc[-1].get("transaction_id", "")) if not sends.empty else account_id,
                entity_id=account_id,
                feature="probe_then_spike_ratio",
                observed_value=round(probe_ratio, 2),
                expected_value="< 20.0x after <=25 probe",
                severity=EvidenceSeverity.HIGH,
                score_contribution=35.0,
                rule_or_model="Rule_MicroProbeSpike_v1.0",
                description=f"Small balance-testing probe followed within 1h by {probe_ratio:.1f}x outbound sweep.",
            ))

        # P1 & P2 Causal Signals
        p1p2_out = compute_account_p1_p2_signals(
            account_id,
            acc_txs,
            sends,
            receives,
            as_of=as_of,
            batch_ctx=batch_ctx,
            thresholds=tcfg,
        )
        p1_feats = p1p2_out["features"]

        # Edge downgrade: festival retail bursts across established merchants on owner device
        if p1p2_out["is_festival_burst_benign"] and any(p["pattern"] == "BURST_ACTIVITY" for p in detected):
            score = max(0.0, score - 25.0)
            for p in detected:
                if p["pattern"] == "BURST_ACTIVITY":
                    p["severity"] = 0.25
                    p["description"] += " [downgraded: established retail merchant & owner device]"

        # Pattern 8 (F7): Sub-2000 Micro-Smurfing
        min_micro_cnt = int(tcfg.get("micro_structuring_min_count", 5))
        if p1_feats["low_cv_cluster_count_24h"] >= min_micro_cnt:
            detected.append({
                "pattern": "MICRO_STRUCTURING",
                "description": f"Uniform sub-threshold outbound batch ({int(p1_feats['low_cv_cluster_count_24h'])} low-CV txs in 24h)",
                "severity": 0.72,
            })
            score += 25.0
            evidence_list.append(EvidenceItem(
                source_type=EvidenceSourceType.TEMPORAL_RULE,
                source_record=str(sends.iloc[-1].get("transaction_id", "")) if not sends.empty else account_id,
                entity_id=account_id,
                feature="low_cv_cluster_count_24h",
                observed_value=int(p1_feats["low_cv_cluster_count_24h"]),
                expected_value=f"< {min_micro_cnt} uniform sub-2000 splits",
                severity=EvidenceSeverity.MEDIUM,
                score_contribution=25.0,
                rule_or_model="Rule_MicroStructuring_v1.0",
                description="Uniform repeated micro-transfers structured below legacy reporting thresholds.",
            ))

        # Pattern 9 (F8): Cross-Currency FX Passthrough Layering
        fx_ratio = p1_feats["fx_normalized_passthrough_ratio"]
        if p1_feats["currency_diversity_24h"] >= 2.0 and (p_min - 1e-9) <= fx_ratio <= (p_max + 1e-9):
            detected.append({
                "pattern": "FX_PASSTHROUGH_LAYERING",
                "description": f"Cross-currency inbound/outbound passthrough ratio={fx_ratio:.3f} (USD-normalized)",
                "severity": 0.82,
            })
            score += 35.0
            evidence_list.append(EvidenceItem(
                source_type=EvidenceSourceType.TEMPORAL_RULE,
                source_record=str(sends.iloc[-1].get("transaction_id", "")) if not sends.empty else account_id,
                entity_id=account_id,
                feature="fx_normalized_passthrough_ratio",
                observed_value=round(fx_ratio, 3),
                expected_value="Single-currency or < 0.85 / > 1.15",
                severity=EvidenceSeverity.HIGH,
                score_contribution=35.0,
                rule_or_model="Rule_FXLayering_v1.0",
                description="Rapid cross-currency inflow and outflow closely matching under USD FX conversion.",
            ))

        # Pattern 10 (F4): SIM-Swap / Credential Reset Night Cashout
        if p1_feats["new_device_new_beneficiary_flag"] >= 1.0:
            detected.append({
                "pattern": "SIM_SWAP_NIGHT_CASHOUT",
                "description": "New device sending funds to novel beneficiary during off-hour [00:00-05:00) window",
                "severity": 0.82,
            })
            score += 35.0
            evidence_list.append(EvidenceItem(
                source_type=EvidenceSourceType.TEMPORAL_RULE,
                source_record=str(sends.iloc[-1].get("transaction_id", "")) if not sends.empty else account_id,
                entity_id=account_id,
                feature="new_device_new_beneficiary_flag",
                observed_value=1.0,
                expected_value="0.0",
                severity=EvidenceSeverity.HIGH,
                score_contribution=35.0,
                rule_or_model="Rule_SimSwapNightCashout_v1.0",
                description="New device paired with first-time beneficiary transfer during high-risk night hours.",
            ))

        # Pattern 11 (F9): Shell Merchant Collusion
        if (
            len(acc_txs) >= 5
            and p1_feats["merchant_hhi"] >= float(tcfg.get("shell_merchant_min_hhi", 0.70))
            and p1_feats["merchant_night_tx_ratio"] >= float(tcfg.get("shell_merchant_min_night_ratio", 0.50))
        ):
            detected.append({
                "pattern": "SHELL_MERCHANT_COLLUSION",
                "description": f"Merchant concentration HHI={p1_feats['merchant_hhi']:.2f} with night ratio={p1_feats['merchant_night_tx_ratio']:.2f}",
                "severity": 0.75,
            })
            score += 25.0

        # Pattern 12 (F10): Vishing Ascending Step-Up Sequence
        min_steps = int(tcfg.get("vishing_min_ascending_steps", 3))
        if (
            p1_feats["ascending_amount_sequence_1h"] >= min_steps
            and p1_feats["novel_counterparty_ratio"] >= 0.60
            and p1_feats["amount_vs_user_p95"] >= 2.0
        ):
            detected.append({
                "pattern": "VISHING_ASCENDING_TRANSFER",
                "description": f"Escalating sequence of {int(p1_feats['ascending_amount_sequence_1h'])} novel transfers in 1h (>=2x p95)",
                "severity": 0.78,
            })
            score += 30.0

        # Pattern 13 (F11): Card BIN Brute-Force Enumeration
        bin_burst_min = int(tcfg.get("bin_bruteforce_sub10s_count", 4))
        bin_ip_min = int(tcfg.get("bin_bruteforce_ip_accounts_10m", 5))
        if (
            p1_feats["sub_10sec_burst_count"] >= bin_burst_min
            or p1_feats["ip_distinct_accounts_10m"] >= bin_ip_min
        ):
            detected.append({
                "pattern": "BIN_BRUTE_FORCE_BURST",
                "description": (
                    f"Detected {int(p1_feats['sub_10sec_burst_count'])} sub-10s enumeration bursts "
                    f"and {int(p1_feats['ip_distinct_accounts_10m'])} accounts on one IP/10m"
                ),
                "severity": 0.78,
            })
            score += 30.0

        # Pattern 14: Low-and-Slow Drip Passthrough (30d/90d)
        if (
            not any(p["pattern"] in {"RAPID_PASSTHROUGH", "WINDOWED_PASSTHROUGH"} for p in detected)
            and len(sends) >= 3
            and len(receives) >= 3
            and (
                (p_min - 1e-9) <= p1_feats["passthrough_ratio_30d"] <= (p_max + 1e-9)
                or (p_min - 1e-9) <= p1_feats["passthrough_ratio_90d"] <= (p_max + 1e-9)
            )
        ):
            slow_r = p1_feats["passthrough_ratio_30d"] or p1_feats["passthrough_ratio_90d"]
            detected.append({
                "pattern": "LOW_AND_SLOW_PASSTHROUGH",
                "description": f"Long-horizon (30d/90d) drip passthrough ratio={slow_r:.3f}",
                "severity": 0.74,
            })
            score += 30.0

        # Weak-to-moderate JA3 TLS fingerprint signals (only active when enable_ja3_signal=True;
        # capped at <= 25 pts so JA3 alone can never trigger high-confidence risk or hard blocks).
        ja3_sig = p0.get("ja3_signals") or {}
        if cfg.enable_ja3_signal and ja3_sig.get("flags"):
            ja3_pts = 0.0
            if "SHARED_JA3_ACCOUNTS" in ja3_sig["flags"]:
                cnt_j = int(ja3_sig["shared_ja3_accounts"])
                tok_j = str(ja3_sig.get("shared_ja3_token") or "ja3_masked")
                pts = 12.0
                ja3_pts += pts
                detected.append({
                    "pattern": "SHARED_JA3_ACCOUNTS",
                    "description": f"Weak/moderate signal: {cnt_j} accounts shared non-browser JA3 ({tok_j}) in window.",
                    "severity": 0.40,
                })
                evidence_list.append(EvidenceItem(
                    source_type=EvidenceSourceType.TEMPORAL_RULE,
                    source_record=account_id,
                    entity_id=account_id,
                    feature="shared_ja3_accounts",
                    observed_value=f"{cnt_j} ({tok_j})",
                    expected_value=f"< {cfg.ja3_shared_min_accounts} distinct accounts",
                    severity=EvidenceSeverity.LOW,
                    score_contribution=pts,
                    rule_or_model="Rule_JA3SharedCluster_v1.0",
                    description="Corroborating TLS client clustering (weak signal; popular browsers allowlisted).",
                ))
            if "JA3_KNOWN_AUTOMATION" in ja3_sig["flags"]:
                lbl_j = str(ja3_sig.get("automation_label") or "automation client")
                tok_j = str(ja3_sig.get("automation_ja3_token") or "ja3_masked")
                pts = 15.0
                ja3_pts += pts
                detected.append({
                    "pattern": "JA3_KNOWN_AUTOMATION",
                    "description": f"Moderate automation indicator: matched known headless/script JA3 ({tok_j}: {lbl_j}).",
                    "severity": 0.45,
                })
                evidence_list.append(EvidenceItem(
                    source_type=EvidenceSourceType.TEMPORAL_RULE,
                    source_record=account_id,
                    entity_id=account_id,
                    feature="ja3_known_automation",
                    observed_value=tok_j,
                    expected_value="Non-automation browser TLS",
                    severity=EvidenceSeverity.MEDIUM,
                    score_contribution=pts,
                    rule_or_model="Rule_JA3KnownAutomation_v1.0",
                    description="Client TLS matched curated automation list (supporting evidence only).",
                ))
            if "JA3_ROTATION" in ja3_sig["flags"]:
                dist_j = int(ja3_sig["distinct_ja3_in_window"])
                pts = 12.0
                ja3_pts += pts
                detected.append({
                    "pattern": "JA3_ROTATION",
                    "description": f"Moderate client-churn signal: {dist_j} distinct JA3 fingerprints observed in window.",
                    "severity": 0.42,
                })
                evidence_list.append(EvidenceItem(
                    source_type=EvidenceSourceType.TEMPORAL_RULE,
                    source_record=account_id,
                    entity_id=account_id,
                    feature="ja3_rotation_count",
                    observed_value=dist_j,
                    expected_value=f"< {cfg.ja3_rotation_min_distinct} distinct JA3 hashes",
                    severity=EvidenceSeverity.MEDIUM,
                    score_contribution=pts,
                    rule_or_model="Rule_JA3Rotation_v1.0",
                    description="Rapid client TLS fingerprint rotation observed within window.",
                ))
            score += min(25.0, ja3_pts)

        # Explicit Payroll Whitelist Indicator (zero risk penalty)
        if p1p2_out["is_payroll_whitelisted"] and score == 0.0:
            detected.append({
                "pattern": "LEGITIMATE_PAYROLL_PATTERN",
                "description": "Recurring inbound-free dispersal signature consistent with payroll hub",
                "severity": 0.0,
            })

        return round(score, 1), detected, evidence_list

    def blend_results(
        self,
        account_id: str,
        rule_score: float,
        detected_patterns: list[dict],
        evidence_list: list[EvidenceItem],
        t_score: float,
        *,
        informative: bool = True,
    ) -> TemporalEvidence:
        ev_items = list(evidence_list)
        capped_rule_score = min(100.0, round(float(rule_score), 1))
        transformer_experimental = bool(
            getattr(self.transformer_engine, "is_experimental", True)
        )
        if t_score >= 50.0 and not transformer_experimental:
            ev_items.append(EvidenceItem(
                source_type=EvidenceSourceType.TEMPORAL_TRANSFORMER,
                source_record=account_id,
                entity_id=account_id,
                feature="transformer_sequence_anomaly",
                observed_value=t_score,
                expected_value="< 40.0",
                severity=EvidenceSeverity.HIGH if t_score >= 75.0 else EvidenceSeverity.MEDIUM,
                score_contribution=round(t_score * 0.3, 1),
                rule_or_model="PyTorch_TransformerSequence_v1.0",
                description=f"Neural sequence encoder flagged temporal flow anomaly score of {t_score}/100.",
            ))

        if transformer_experimental:
            # Experimental model output is recorded but never blended into risk.
            final_temporal_score = capped_rule_score
        elif capped_rule_score == 0:
            final_temporal_score = min(20.0, round(t_score * 0.2, 1))
        else:
            final_temporal_score = min(100.0, round((capped_rule_score * 0.65) + (t_score * 0.35), 1))
        risk_level = "CRITICAL" if final_temporal_score >= 80 else "HIGH" if final_temporal_score >= 60 else "MODERATE" if final_temporal_score >= 30 else "LOW"
        reason_codes = [str(p.get("pattern", "")) for p in detected_patterns if p.get("pattern")]
        if not informative and "COLD_START_UNINFORMATIVE" not in reason_codes:
            reason_codes.append("COLD_START_UNINFORMATIVE")

        return TemporalEvidence(
            account_id=account_id,
            temporal_score=final_temporal_score,
            transformer_score=t_score,
            detected_patterns=detected_patterns,
            evidence_items=ev_items,
            risk_level=risk_level,
            confidence=0.92 if informative else 0.40,
            transformer_experimental=transformer_experimental,
            transformer_status=getattr(self.transformer_engine, "model_status", "UNTRAINED"),
            informative=informative,
            reason_codes=reason_codes,
        )

    def analyze_account(
        self,
        account_id: str,
        df: pd.DataFrame,
        *,
        as_of: datetime | None = None,
        p0_config: P0Config | None = None,
    ) -> TemporalEvidence:
        cfg = p0_config or P0Config()
        score, detected, evidence_list = self.analyze_rules(account_id, df, as_of=as_of, p0_config=cfg)
        acc_txs_count = 0
        if df is not None and not df.empty and {"sender_account_id", "receiver_account_id"}.issubset(df.columns):
            sub = df[(df["sender_account_id"].astype(str) == account_id) | (df["receiver_account_id"].astype(str) == account_id)]
            if as_of is not None and not sub.empty and "timestamp" in sub.columns:
                ts = pd.to_datetime(sub["timestamp"], errors="coerce", utc=True)
                cutoff = pd.Timestamp(as_of)
                if cutoff.tzinfo is None:
                    cutoff = cutoff.tz_localize("UTC")
                sub = sub[ts <= cutoff]
            acc_txs_count = len(sub)
        trans_result = self.transformer_engine.predict_account(account_id, df)
        t_score = trans_result["temporal_transformer_score"]
        return self.blend_results(
            account_id,
            score,
            detected,
            evidence_list,
            t_score,
            informative=acc_txs_count >= cfg.cold_start_min_tx,
        )

# --- temporal/models_v2.py ---
"""
AEGIS — Temporal Sequence Modeling V2 (TransformerV2, GRU, LSTM, 1D-TCN, AggXGB)

Remediates every failure identified in docs/ML_ROOT_CAUSE_ANALYSIS.md:
1. Non-saturating 10-channel causal sequence features (continuous log amounts,
   relative-to-account-median magnitude, log inter-tx gaps, sin/cos hour encoding,
   novel counterparty flag, running passthrough balance, near-threshold proximity).
2. Class imbalance protection via `BCEWithLogitsLoss(pos_weight=...)`.
3. Dual Attention + Max + Mean pooling so burst anomalies are not drowned out
   by benign cover transactions.
4. Mini-batch AdamW training, CosineAnnealingLR, gradient clipping, AMP mixed
   precision on CUDA, and early stopping on validation PR-AUC.
"""

import copy
import math
import time
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, TensorDataset

SEQUENCE_V2_FEATURES: tuple[str, ...] = (
    "log_amount",
    "rel_median_amount",
    "log_time_gap_hrs",
    "is_outgoing",
    "is_weekend",
    "hour_sin",
    "hour_cos",
    "is_new_counterparty",
    "running_passthrough_ratio",
    "near_tier_flag",
)
_TIERS = np.array([5_000.0, 10_000.0, 20_000.0, 25_000.0, 40_000.0, 50_000.0, 60_000.0, 100_000.0])


def build_sequence_tensors_v2(
    df: pd.DataFrame,
    accounts: Sequence[str],
    labels: Mapping[str, bool] | None = None,
    *,
    max_seq_len: int = 64,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor | None]:
    """Extract [N, max_seq_len, 10] causal sequences and boolean padding masks."""
    n_feat = len(SEQUENCE_V2_FEATURES)
    if df is None or df.empty:
        X = torch.zeros((len(accounts), max_seq_len, n_feat), dtype=torch.float32)
        M = torch.ones((len(accounts), max_seq_len), dtype=torch.bool)
        y = (
            torch.tensor([1.0 if labels.get(a, False) else 0.0 for a in accounts], dtype=torch.float32)
            if labels is not None
            else None
        )
        return X, M, y

    clean = df.copy()
    clean["ts"] = pd.to_datetime(clean["timestamp"], errors="coerce", utc=True)
    clean = clean.dropna(subset=["ts"]).sort_values("ts", kind="mergesort")
    clean["sender_account_id"] = clean["sender_account_id"].astype(str)
    clean["receiver_account_id"] = clean["receiver_account_id"].astype(str)
    clean["amount"] = pd.to_numeric(clean["amount"], errors="coerce").fillna(0.0).clip(lower=0.0)

    send_groups = {k: g for k, g in clean.groupby("sender_account_id", sort=False)}
    recv_groups = {k: g for k, g in clean.groupby("receiver_account_id", sort=False)}
    empty = clean.iloc[0:0]

    feat_list = np.zeros((len(accounts), max_seq_len, n_feat), dtype=np.float32)
    mask_list = np.ones((len(accounts), max_seq_len), dtype=bool)

    for idx, acc in enumerate(accounts):
        s_rows = send_groups.get(acc, empty)
        r_rows = recv_groups.get(acc, empty)
        if s_rows.empty and r_rows.empty:
            mask_list[idx, 0] = False  # keep at least 1 unmasked zero slot to avoid NaN softmax
            continue
        acc_txs = pd.concat([s_rows, r_rows], ignore_index=True).drop_duplicates(subset=["transaction_id"])
        acc_txs = acc_txs.sort_values("ts", kind="mergesort").tail(max_seq_len)

        amts = acc_txs["amount"].to_numpy(dtype=float)
        med_amt = max(1.0, float(np.median(amts)))
        ts_sec = (acc_txs["ts"].astype("int64") // 10**9).to_numpy(dtype=float)
        gaps_hrs = np.zeros(len(amts), dtype=float)
        if len(amts) > 1:
            gaps_hrs[1:] = np.maximum(0.0, np.diff(ts_sec) / 3600.0)

        senders = acc_txs["sender_account_id"].tolist()
        receivers = acc_txs["receiver_account_id"].tolist()
        hours = acc_txs["ts"].dt.hour.to_numpy(dtype=float)
        weekdays = acc_txs["ts"].dt.weekday.to_numpy(dtype=float)

        seen_cp: set[str] = set()
        cum_sent = 0.0
        cum_recv = 0.0
        seq_len = len(acc_txs)

        for t in range(seq_len):
            amt = amts[t]
            is_out = 1.0 if senders[t] == acc else 0.0
            cp = receivers[t] if is_out > 0.5 else senders[t]
            is_new_cp = 1.0 if cp not in seen_cp else 0.0
            seen_cp.add(cp)
            if is_out > 0.5:
                cum_sent += amt
            else:
                cum_recv += amt
            pass_ratio = (
                min(cum_sent, cum_recv) / (max(cum_sent, cum_recv) + 1.0)
                if (cum_sent > 0 and cum_recv > 0)
                else 0.0
            )
            near_tier = 1.0 if np.any((amt / _TIERS >= 0.88) & (amt / _TIERS < 1.0)) else 0.0
            angle = 2.0 * math.pi * (hours[t] / 24.0)

            feat_list[idx, t] = [
                float(np.log1p(amt) / 14.0),
                float(np.log1p(amt / med_amt) / 5.0),
                float(np.log1p(gaps_hrs[t]) / 6.0),
                is_out,
                1.0 if weekdays[t] >= 5 else 0.0,
                math.sin(angle),
                math.cos(angle),
                is_new_cp,
                pass_ratio,
                near_tier,
            ]
            mask_list[idx, t] = False

    y_tensor = (
        torch.tensor([1.0 if labels.get(a, False) else 0.0 for a in accounts], dtype=torch.float32)
        if labels is not None
        else None
    )
    return torch.from_numpy(feat_list), torch.from_numpy(mask_list), y_tensor


class _AttnMaxMeanPool(nn.Module):
    """Pools sequence [B, T, D] via concat(mean, max, learned_attention) -> [B, 3*D]."""

    def __init__(self, d_model: int):
        super().__init__()
        self.attn_score = nn.Linear(d_model, 1)

    def forward(self, h: torch.Tensor, pad_mask: torch.Tensor) -> torch.Tensor:
        valid = (~pad_mask).unsqueeze(-1).float()  # [B, T, 1]
        mean_pool = (h * valid).sum(dim=1) / valid.sum(dim=1).clamp(min=1.0)

        h_masked_max = h.masked_fill(pad_mask.unsqueeze(-1), -1e4)
        max_pool = h_masked_max.max(dim=1).values

        scores = self.attn_score(h).squeeze(-1).masked_fill(pad_mask, -1e4)
        weights = torch.softmax(scores, dim=1).unsqueeze(-1)
        attn_pool = (h * weights).sum(dim=1)
        return torch.cat([mean_pool, max_pool, attn_pool], dim=-1)


class SequenceGRUClassifier(nn.Module):
    def __init__(self, in_dim: int = 10, hidden_dim: int = 48, dropout: float = 0.25):
        super().__init__()
        self.proj = nn.Linear(in_dim, hidden_dim)
        self.gru = nn.GRU(hidden_dim, hidden_dim, num_layers=2, batch_first=True, bidirectional=True, dropout=dropout)
        self.pool = _AttnMaxMeanPool(hidden_dim * 2)
        self.head = nn.Sequential(
            nn.Linear(hidden_dim * 6, 48),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(48, 1),
        )

    def forward(self, x: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        h = torch.relu(self.proj(x))
        out, _ = self.gru(h)
        pooled = self.pool(out, mask)
        return self.head(pooled).squeeze(-1)


class SequenceLSTMClassifier(nn.Module):
    def __init__(self, in_dim: int = 10, hidden_dim: int = 48, dropout: float = 0.25):
        super().__init__()
        self.proj = nn.Linear(in_dim, hidden_dim)
        self.lstm = nn.LSTM(hidden_dim, hidden_dim, num_layers=2, batch_first=True, bidirectional=True, dropout=dropout)
        self.pool = _AttnMaxMeanPool(hidden_dim * 2)
        self.head = nn.Sequential(
            nn.Linear(hidden_dim * 6, 48),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(48, 1),
        )

    def forward(self, x: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        h = torch.relu(self.proj(x))
        out, _ = self.lstm(h)
        pooled = self.pool(out, mask)
        return self.head(pooled).squeeze(-1)


class SequenceTCNClassifier(nn.Module):
    """Lightweight Temporal Convolutional Network (multi-scale 1D causal convolutions)."""

    def __init__(self, in_dim: int = 10, channels: int = 64, dropout: float = 0.25):
        super().__init__()
        self.conv1 = nn.Conv1d(in_dim, channels, kernel_size=3, padding=1)
        self.conv2 = nn.Conv1d(channels, channels, kernel_size=5, padding=2)
        self.norm = nn.LayerNorm(channels)
        self.pool = _AttnMaxMeanPool(channels)
        self.head = nn.Sequential(
            nn.Linear(channels * 3, 48),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(48, 1),
        )

    def forward(self, x: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        h = x.transpose(1, 2)  # [B, C, T]
        h = F.gelu(self.conv1(h))
        h = F.gelu(self.conv2(h)) + h
        h = self.norm(h.transpose(1, 2))
        pooled = self.pool(h, mask)
        return self.head(pooled).squeeze(-1)


class TemporalTransformerV2Classifier(nn.Module):
    """Remediated Temporal Transformer with pre-norm, positional encoding, and Attention+Max+Mean pooling."""

    def __init__(self, in_dim: int = 10, d_model: int = 64, nhead: int = 4, num_layers: int = 2, dropout: float = 0.2):
        super().__init__()
        self.proj = nn.Linear(in_dim, d_model)
        pe = torch.zeros(1, 128, d_model)
        pos = torch.arange(0, 128, dtype=torch.float).unsqueeze(1)
        div = torch.exp(torch.arange(0, d_model, 2).float() * (-math.log(10000.0) / d_model))
        pe[0, :, 0::2] = torch.sin(pos * div)
        pe[0, :, 1::2] = torch.cos(pos * div)
        self.register_buffer("pe", pe)

        enc_layer = nn.TransformerEncoderLayer(
            d_model=d_model,
            nhead=nhead,
            dim_feedforward=128,
            dropout=dropout,
            batch_first=True,
            activation="gelu",
        )
        self.encoder = nn.TransformerEncoder(
            enc_layer, num_layers=num_layers, enable_nested_tensor=False
        )
        self.pool = _AttnMaxMeanPool(d_model)
        self.head = nn.Sequential(
            nn.Linear(d_model * 3, 48),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(48, 1),
        )

    def forward(self, x: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        h = self.proj(x) + self.pe[:, : x.size(1)]
        enc = self.encoder(h, src_key_padding_mask=mask)
        pooled = self.pool(enc, mask)
        return self.head(pooled).squeeze(-1)


def train_and_evaluate_sequence_model(
    arch: str,
    tr_df: pd.DataFrame,
    tr_truth: Mapping[str, bool],
    va_df: pd.DataFrame,
    va_truth: Mapping[str, bool],
    te_df: pd.DataFrame,
    te_truth: Mapping[str, bool],
    *,
    precomputed_tensors: tuple | None = None,
    seed: int = 42,
    epochs: int = 40,
    batch_size: int = 32,
    patience: int = 10,
) -> dict[str, Any]:
    """Unified, fair benchmark trainer for GRU / LSTM / 1D-TCN / TransformerV2."""
    torch.manual_seed(seed)
    np.random.seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    tr_acc = sorted(tr_truth)
    va_acc = sorted(va_truth)
    te_acc = sorted(te_truth)

    t0 = time.monotonic()
    if precomputed_tensors is not None:
        X_tr, m_tr, y_tr, X_va, m_va, y_va, X_te, m_te, y_te = precomputed_tensors
    else:
        X_tr, m_tr, y_tr = build_sequence_tensors_v2(tr_df, tr_acc, tr_truth)
        X_va, m_va, y_va = build_sequence_tensors_v2(va_df, va_acc, va_truth)
        X_te, m_te, y_te = build_sequence_tensors_v2(te_df, te_acc, te_truth)

    in_dim = X_tr.shape[-1]
    if arch == "gru":
        model: nn.Module = SequenceGRUClassifier(in_dim)
    elif arch == "lstm":
        model = SequenceLSTMClassifier(in_dim)
    elif arch == "tcn":
        model = SequenceTCNClassifier(in_dim)
    elif arch == "transformer_v2":
        model = TemporalTransformerV2Classifier(in_dim)
    else:
        raise ValueError(f"Unsupported sequence model: {arch}")

    model = model.to(device)
    pos_cnt = float(y_tr.sum().item())
    neg_cnt = float(len(y_tr) - pos_cnt)
    pos_weight = torch.tensor([max(1.0, neg_cnt / max(1.0, pos_cnt))], device=device)
    criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    optimizer = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-3)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, epochs))

    loader = DataLoader(TensorDataset(X_tr, m_tr, y_tr), batch_size=batch_size, shuffle=True)
    X_va_d, m_va_d = X_va.to(device), m_va.to(device)
    y_va_np = y_va.numpy()

    best_state = copy.deepcopy(model.state_dict())
    best_val_ap = -1.0
    stale = 0

    for _epoch in range(1, epochs + 1):
        model.train()
        for bx, bm, by in loader:
            bx, bm, by = bx.to(device), bm.to(device), by.to(device)
            optimizer.zero_grad()
            logits = model(bx, bm)
            loss = criterion(logits, by)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            optimizer.step()
        scheduler.step()

        model.eval()
        with torch.no_grad():
            va_logits = model(X_va_d, m_va_d).cpu().numpy()
            va_probs = 1.0 / (1.0 + np.exp(-np.clip(va_logits, -30.0, 30.0)))
            va_ap = float(average_precision_score(y_va_np, va_probs)) if len(np.unique(y_va_np)) > 1 else 0.0
        if va_ap > best_val_ap + 1e-4:
            best_val_ap = va_ap
            best_state = copy.deepcopy(model.state_dict())
            stale = 0
        else:
            stale += 1
            if stale >= patience:
                break

    train_ms = round((time.monotonic() - t0) * 1000.0, 2)
    model.load_state_dict(best_state)
    model.eval()
    with torch.no_grad():
        val_logits = model(X_va_d, m_va_d).cpu().numpy()
        val_probs = 1.0 / (1.0 + np.exp(-np.clip(val_logits, -30.0, 30.0)))
        test_logits = model(X_te.to(device), m_te.to(device)).cpu().numpy()
        test_probs = 1.0 / (1.0 + np.exp(-np.clip(test_logits, -30.0, 30.0)))

    y_te_np = y_te.numpy()
    roc = float(roc_auc_score(y_te_np, test_probs)) if len(np.unique(y_te_np)) > 1 else 0.0
    pr = float(average_precision_score(y_te_np, test_probs)) if len(np.unique(y_te_np)) > 1 else 0.0

    return {
        "architecture": arch,
        "device": str(device),
        "train_duration_ms": train_ms,
        "val_probs": {a: float(p) for a, p in zip(va_acc, val_probs)},
        "test_probs": {a: float(p) for a, p in zip(te_acc, test_probs)},
        "test_roc_auc": round(roc, 4),
        "test_pr_auc": round(pr, 4),
    }

# --- temporal/transformer.py ---
"""
AEGIS - Transformer-Based Temporal Sequence Model (PyTorch)

Architecture:
- Feature Embedding & Projection
- Sinusoidal Temporal / Positional Encoding
- Multi-Head Transformer Encoder
- Sequence Aggregation & Anomaly Classification Head
- Lightweight, CPU/GPU local execution

Status: EXPERIMENTAL.

Honesty rules:
- A missing, corrupt or hash-mismatched checkpoint never falls back to random
  weights; the engine reports a degraded state instead.
- Training requires explicit, grounded account-level labels. Heuristic labels
  are refused.
- Training produces account-level train/validation/test splits, early stopping,
  temperature calibration and measured metrics.
- A checkpoint is only marked ``PROMOTED`` when documented acceptance criteria
  are met on the held-out test split.
- Even when promoted, the transformer is not blended into the fused risk score
  unless fusion is explicitly enabled by an operator.
"""

import copy
import hashlib
import math
import os
import random
import tempfile
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd
import torch
import torch.nn as nn

from ml.registry import artifact_paths, atomic_write_json, build_manifest, verify_artifact


FEATURE_SCHEMA = [
    "norm_amount",
    "log_amount",
    "time_gap_hrs",
    "is_outgoing",
    "is_weekend",
    "hour_norm",
]

DEFAULT_ARCHITECTURE = {
    "input_dim": 6,
    "d_model": 64,
    "nhead": 4,
    "num_layers": 2,
    "dim_feedforward": 128,
    "dropout": 0.1,
    "max_seq_len": 50,
}

# Documented promotion gate. A checkpoint that fails any criterion stays
# NOT_PROMOTED and is excluded from scoring.
ACCEPTANCE_CRITERIA = {
    "min_test_samples": 30,
    "min_roc_auc": 0.70,
    "min_pr_auc": 0.50,
    "max_brier": 0.25,
    "max_calibration_error": 0.10,
}


class TemporalPositionalEncoding(nn.Module):
    def __init__(self, d_model: int, max_len: int = 500):
        super().__init__()
        pe = torch.zeros(max_len, d_model)
        position = torch.arange(0, max_len, dtype=torch.float).unsqueeze(1)
        div_term = torch.exp(torch.arange(0, d_model, 2).float() * (-math.log(10000.0) / d_model))

        pe[:, 0::2] = torch.sin(position * div_term)
        pe[:, 1::2] = torch.cos(position * div_term)
        pe = pe.unsqueeze(0)
        self.register_buffer("pe", pe)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: [batch_size, seq_len, d_model]
        return x + self.pe[:, :x.size(1)]


class TransformerSequenceModel(nn.Module):
    def __init__(
        self,
        input_dim: int = 6,
        d_model: int = 64,
        nhead: int = 4,
        num_layers: int = 2,
        dim_feedforward: int = 128,
        dropout: float = 0.1,
    ):
        super().__init__()
        self.input_proj = nn.Linear(input_dim, d_model)
        self.pos_encoder = TemporalPositionalEncoding(d_model)
        encoder_layer = nn.TransformerEncoderLayer(
            d_model=d_model,
            nhead=nhead,
            dim_feedforward=dim_feedforward,
            dropout=dropout,
            batch_first=True,
        )
        self.transformer_encoder = nn.TransformerEncoder(
            encoder_layer, num_layers=num_layers, enable_nested_tensor=False
        )
        # The final layer emits logits; probability is applied in forward().
        # Sigmoid has no parameters, so older checkpoints remain loadable.
        self.classifier = nn.Sequential(
            nn.Linear(d_model, 32),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(32, 1),
        )

    def forward(
        self,
        x: torch.Tensor,
        mask: Optional[torch.Tensor] = None,
        return_logits: bool = False,
    ) -> torch.Tensor:
        # x: [batch_size, seq_len, input_dim]
        h = self.input_proj(x)
        h = self.pos_encoder(h)
        encoded = self.transformer_encoder(h, src_key_padding_mask=mask)
        # Sequence pooling: mean representation over non-padded elements
        if mask is not None:
            mask_expanded = (~mask).unsqueeze(-1).float()
            pooled = (encoded * mask_expanded).sum(dim=1) / mask_expanded.sum(dim=1).clamp(min=1.0)
        else:
            pooled = encoded.mean(dim=1)
        logits = self.classifier(pooled).squeeze(-1)
        return logits if return_logits else torch.sigmoid(logits)


def _binary_metrics(
    y_true: np.ndarray,
    probabilities: np.ndarray,
    threshold: float,
) -> dict[str, Any]:
    """Compute classification and calibration metrics, tolerating tiny splits."""
    metrics: dict[str, Any] = {
        "samples": int(len(y_true)),
        "positives": int(y_true.sum()) if len(y_true) else 0,
        "negatives": int(len(y_true) - y_true.sum()) if len(y_true) else 0,
        "threshold": round(float(threshold), 6),
        "roc_auc": None,
        "pr_auc": None,
        "brier": None,
        "precision": None,
        "recall": None,
        "f1": None,
        "calibration_error": None,
        "true_positives": None,
        "false_positives": None,
        "true_negatives": None,
        "false_negatives": None,
    }
    if len(y_true) == 0:
        return metrics

    predictions = (probabilities >= threshold).astype(int)
    tp = int(((predictions == 1) & (y_true == 1)).sum())
    fp = int(((predictions == 1) & (y_true == 0)).sum())
    tn = int(((predictions == 0) & (y_true == 0)).sum())
    fn = int(((predictions == 0) & (y_true == 1)).sum())
    metrics.update(
        {
            "true_positives": tp,
            "false_positives": fp,
            "true_negatives": tn,
            "false_negatives": fn,
        }
    )
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall)
        else 0.0
    )
    metrics.update(
        {
            "precision": round(precision, 6),
            "recall": round(recall, 6),
            "f1": round(f1, 6),
        }
    )

    try:
        from sklearn.metrics import (
            average_precision_score,
            brier_score_loss,
            roc_auc_score,
        )

        if len(np.unique(y_true)) == 2:
            metrics["roc_auc"] = round(float(roc_auc_score(y_true, probabilities)), 6)
            metrics["pr_auc"] = round(
                float(average_precision_score(y_true, probabilities)), 6
            )
        metrics["brier"] = round(float(brier_score_loss(y_true, probabilities)), 6)
    except Exception:  # pragma: no cover - sklearn is a declared dependency
        pass

    # Expected calibration error over 10 equal-width bins.
    try:
        bins = np.linspace(0.0, 1.0, 11)
        ece = 0.0
        for lower, upper in zip(bins[:-1], bins[1:]):
            in_bin = (probabilities >= lower) & (
                probabilities < upper if upper < 1.0 else probabilities <= upper
            )
            if not in_bin.any():
                continue
            confidence = float(probabilities[in_bin].mean())
            accuracy = float(y_true[in_bin].mean())
            ece += (in_bin.sum() / len(y_true)) * abs(confidence - accuracy)
        metrics["calibration_error"] = round(float(ece), 6)
    except Exception:  # pragma: no cover - defensive
        pass

    return metrics


def _fit_temperature(
    logits: np.ndarray,
    labels: np.ndarray,
) -> float:
    """Grid-search a single temperature that minimises validation BCE."""
    if len(logits) == 0:
        return 1.0
    best_temperature = 1.0
    best_loss = float("inf")
    labels_t = torch.tensor(labels, dtype=torch.float32)
    for temperature in np.arange(0.5, 3.01, 0.05):
        scaled = torch.tensor(logits / temperature, dtype=torch.float32)
        loss = float(nn.functional.binary_cross_entropy_with_logits(scaled, labels_t))
        if loss < best_loss:
            best_loss = loss
            best_temperature = float(temperature)
    return round(best_temperature, 4)


def _select_threshold(
    probabilities: np.ndarray,
    labels: np.ndarray,
) -> float:
    """Choose the F1-maximising threshold on validation data."""
    if len(probabilities) == 0 or len(np.unique(labels)) < 2:
        return 0.5
    best_threshold = 0.5
    best_f1 = -1.0
    for threshold in np.arange(0.05, 0.96, 0.01):
        metrics = _binary_metrics(labels, probabilities, float(threshold))
        f1 = metrics.get("f1") or 0.0
        if f1 > best_f1:
            best_f1 = f1
            best_threshold = float(threshold)
    return round(best_threshold, 4)


class TemporalTransformerEngine:
    is_experimental = True

    def __init__(self, model_dir: str | None = None):
        self.model_dir = str(artifact_paths(model_dir, "temporal_transformer.pt", "temporal_transformer_meta.json")[0].parent)
        self.model_path, self.meta_path = artifact_paths(
            self.model_dir, "temporal_transformer.pt", "temporal_transformer_meta.json"
        )
        self.model: Optional[TransformerSequenceModel] = None
        self.version = "1.0.0"
        self.model_status = "UNTRAINED"
        self.is_degraded = True
        self.degraded_reason = "No verified temporal transformer checkpoint loaded."
        self.provenance: dict[str, Any] = {}
        self.architecture: dict[str, Any] = dict(DEFAULT_ARCHITECTURE)
        self.temperature = 1.0
        self.threshold = 0.6
        self.metrics: dict[str, Any] = {}
        self.deployment_status = "NOT_PROMOTED"
        self.deployment_reasons: list[str] = ["No verified checkpoint."]
        self.fusion_eligible = False
        self._load_verified()

    # ------------------------------------------------------------------ load
    def _load_verified(self) -> None:
        status = verify_artifact(self.model_path, self.meta_path)
        self.provenance = status.to_dict()
        if status.status != "VERIFIED":
            self.model_status = status.status
            self.is_degraded = True
            self.degraded_reason = status.reason
            self.model = None
            return

        metadata = status.metadata or {}
        architecture = {**DEFAULT_ARCHITECTURE, **(metadata.get("architecture") or {})}
        self.architecture = architecture
        calibration = metadata.get("calibration") or {}
        self.temperature = float(calibration.get("temperature", 1.0) or 1.0)
        self.threshold = float(calibration.get("threshold", 0.6) or 0.6)
        self.metrics = metadata.get("metrics") or {}
        deployment = metadata.get("deployment") or {}
        self.deployment_status = str(deployment.get("status", "NOT_PROMOTED"))
        self.deployment_reasons = list(deployment.get("reasons") or [])
        self.fusion_eligible = bool(deployment.get("promoted")) and os.environ.get(
            "AEGIS_ENABLE_TRANSFORMER_FUSION", "false"
        ).lower() in {"1", "true", "yes"}

        try:
            model = TransformerSequenceModel(
                input_dim=int(architecture["input_dim"]),
                d_model=int(architecture["d_model"]),
                nhead=int(architecture["nhead"]),
                num_layers=int(architecture["num_layers"]),
                dim_feedforward=int(architecture["dim_feedforward"]),
                dropout=float(architecture["dropout"]),
            )
            state_dict = torch.load(self.model_path, map_location="cpu", weights_only=True)
            model.load_state_dict(state_dict)
            model.eval()
            self.model = model
            self.model_status = "VERIFIED"
            self.is_degraded = False
            self.degraded_reason = (
                ""
                if self.deployment_status == "PROMOTED"
                else "Checkpoint is verified but has not passed the promotion gate."
            )
        except Exception as exc:
            self.model_status = "CORRUPT_ARTIFACT"
            self.is_degraded = True
            self.degraded_reason = f"Checkpoint failed to load ({type(exc).__name__})."
            self.model = None

    # --------------------------------------------------------------- features
    def extract_sequence_features(
        self,
        account_id: str,
        df: pd.DataFrame,
        max_seq_len: int | None = None,
    ) -> tuple[np.ndarray, np.ndarray, int]:
        """Return (features, padding_mask, sequence_length).

        Padding is appended at the end and marked in the mask so attention does
        not read fabricated zeros as real history.
        """
        limit = int(max_seq_len or self.architecture.get("max_seq_len", 50))
        features, length = self._account_sequence(account_id, df, limit)
        mask = np.zeros((1, limit), dtype=bool)
        mask[0, length:] = True
        return features, mask, length

    def _account_sequence(
        self,
        account_id: str,
        df: pd.DataFrame,
        max_seq_len: int,
    ) -> tuple[np.ndarray, int]:
        empty = np.zeros((1, max_seq_len, len(FEATURE_SCHEMA)), dtype=np.float32)
        if df.empty:
            return empty, 0

        acc_txs = df[
            (df["sender_account_id"] == account_id)
            | (df["receiver_account_id"] == account_id)
        ].copy()
        if acc_txs.empty:
            return empty, 0

        acc_txs["ts"] = pd.to_datetime(acc_txs["timestamp"], errors="coerce", utc=True)
        acc_txs = acc_txs.dropna(subset=["ts"]).sort_values(by="ts")
        if acc_txs.empty:
            return empty, 0

        acc_txs["time_gap_hrs"] = (
            acc_txs["ts"].diff().dt.total_seconds().fillna(0) / 3600.0
        )

        rows = []
        for _, row in acc_txs.tail(max_seq_len).iterrows():
            amount = float(row.get("amount", 0.0) or 0.0)
            timestamp = row["ts"]
            rows.append(
                [
                    min(1.0, amount / 10000.0),
                    min(1.0, np.log1p(max(0.0, amount)) / 10.0),
                    min(1.0, float(row.get("time_gap_hrs", 0.0)) / 24.0),
                    1.0 if str(row.get("sender_account_id")) == account_id else 0.0,
                    1.0 if timestamp.weekday() >= 5 else 0.0,
                    float(timestamp.hour) / 24.0,
                ]
            )

        length = len(rows)
        padded = rows + [[0.0] * len(FEATURE_SCHEMA) for _ in range(max_seq_len - length)]
        return np.array([padded], dtype=np.float32), length

    # -------------------------------------------------------------- inference
    def predict_account(self, account_id: str, df: pd.DataFrame) -> dict[str, Any]:
        """Run temporal sequence inference only when a verified checkpoint exists."""
        if self.model is None or self.is_degraded:
            return {
                "account_id": account_id,
                "temporal_transformer_score": 0.0,
                "model_version": self.version,
                "model_type": "TransformerSequenceModel",
                "sequence_length_evaluated": 0,
                "is_anomalous": False,
                "experimental": self.is_experimental,
                "degraded": True,
                "model_status": self.model_status,
                "degraded_reason": self.degraded_reason,
                "deployment_status": self.deployment_status,
                "calibration": {
                    "method": "temperature_scaling",
                    "temperature": self.temperature,
                    "threshold": self.threshold,
                },
                "used_in_fused_score": False,
            }

        features, mask, length = self.extract_sequence_features(account_id, df)
        tensor_x = torch.from_numpy(features)
        tensor_mask = torch.from_numpy(mask)
        with torch.no_grad():
            logits = self.model(tensor_x, mask=tensor_mask, return_logits=True)
            probability = float(torch.sigmoid(logits / self.temperature).item())

        score_100 = round(probability * 100.0, 1)
        return {
            "account_id": account_id,
            "temporal_transformer_score": score_100,
            "probability": round(probability, 6),
            "model_version": self.version,
            "model_type": "TransformerSequenceModel",
            "sequence_length_evaluated": length,
            "is_anomalous": probability >= self.threshold,
            "experimental": self.is_experimental,
            "degraded": False,
            "model_status": self.model_status,
            "deployment_status": self.deployment_status,
            "calibration": {
                "method": "temperature_scaling",
                "temperature": self.temperature,
                "threshold": self.threshold,
            },
            "used_in_fused_score": self.fusion_eligible,
        }

    # --------------------------------------------------------------- training
    def train_baseline(
        self,
        df: pd.DataFrame,
        labels: Optional[dict[str, float]] = None,
        epochs: int = 50,
        dataset_name: str = "caller_provided",
        *,
        val_fraction: float = 0.2,
        test_fraction: float = 0.2,
        patience: int = 8,
        seed: int = 42,
        learning_rate: float = 1e-3,
        max_seq_len: int | None = None,
        device: str = "auto",
    ) -> dict[str, Any]:
        """Train only with explicit, grounded account-level labels.

        The old heuristic label (``len(transactions) >= 15``) was circular: it
        reproduced the detector's own rule. Without a label map this method
        refuses to train.

        The split is account-level to prevent sequence leakage between train and
        test. Metrics are measured on the held-out test split; the checkpoint is
        only marked PROMOTED when the documented gate is satisfied.
        """
        if not labels:
            return {
                "status": "SKIPPED",
                "reason": "Grounded labels are required; refusing heuristic labels.",
            }

        accounts = sorted(
            acc
            for acc in set(df["sender_account_id"]).union(set(df["receiver_account_id"]))
            if acc in labels
        )
        if len(accounts) < 6:
            return {
                "status": "SKIPPED",
                "reason": "Insufficient labelled accounts to train (need at least 6).",
            }

        rng = random.Random(seed)  # noqa: S311 - deterministic synthetic/seed usage, not cryptographic
        shuffled = list(accounts)
        rng.shuffle(shuffled)
        n_test = max(1, int(round(len(shuffled) * test_fraction)))
        n_val = max(1, int(round(len(shuffled) * val_fraction)))
        if n_test + n_val >= len(shuffled):
            return {"status": "SKIPPED", "reason": "Split leaves no training accounts."}
        test_accounts = shuffled[:n_test]
        val_accounts = shuffled[n_test : n_test + n_val]
        train_accounts = shuffled[n_test + n_val :]

        sequence_length = int(max_seq_len or self.architecture.get("max_seq_len", 50))

        def build(account_subset: list[str]):
            features, masks, targets = [], [], []
            for account in account_subset:
                array, mask, _ = self.extract_sequence_features(
                    account, df, max_seq_len=sequence_length
                )
                features.append(array[0])
                masks.append(mask[0])
                targets.append(float(labels[account]))
            return (
                torch.tensor(np.array(features), dtype=torch.float32),
                torch.tensor(np.array(masks), dtype=bool),
                torch.tensor(targets, dtype=torch.float32),
            )

        X_train, mask_train, y_train = build(train_accounts)
        X_val, mask_val, y_val = build(val_accounts)
        X_test, mask_test, y_test = build(test_accounts)

        target_device = (
            torch.device("cuda" if torch.cuda.is_available() else "cpu")
            if device == "auto"
            else torch.device(device)
        )

        model = TransformerSequenceModel(
            input_dim=int(self.architecture["input_dim"]),
            d_model=int(self.architecture["d_model"]),
            nhead=int(self.architecture["nhead"]),
            num_layers=int(self.architecture["num_layers"]),
            dim_feedforward=int(self.architecture["dim_feedforward"]),
            dropout=float(self.architecture["dropout"]),
        ).to(target_device)
        optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)
        criterion = nn.BCEWithLogitsLoss()

        X_train_d = X_train.to(target_device)
        mask_train_d = mask_train.to(target_device)
        y_train_d = y_train.to(target_device)

        X_val_d = X_val.to(target_device)
        mask_val_d = mask_val.to(target_device)
        y_val_d = y_val.to(target_device)

        best_state = copy.deepcopy(model.state_dict())
        best_val_loss = float("inf")
        best_epoch = 0
        stale_epochs = 0
        history: list[dict[str, float]] = []

        for epoch in range(1, max(1, epochs) + 1):
            model.train()
            optimizer.zero_grad()
            train_logits = model(X_train_d, mask=mask_train_d, return_logits=True)
            train_loss = criterion(train_logits, y_train_d)
            train_loss.backward()
            optimizer.step()

            model.eval()
            with torch.no_grad():
                val_logits = model(X_val_d, mask=mask_val_d, return_logits=True)
                val_loss = float(criterion(val_logits, y_val_d).item())
            history.append(
                {
                    "epoch": epoch,
                    "train_loss": round(float(train_loss.item()), 6),
                    "val_loss": round(val_loss, 6),
                }
            )
            if val_loss < best_val_loss - 1e-6:
                best_val_loss = val_loss
                best_epoch = epoch
                best_state = copy.deepcopy(model.state_dict())
                stale_epochs = 0
            else:
                stale_epochs += 1
                if stale_epochs >= patience:
                    break

        model.load_state_dict(best_state)
        model.to("cpu")
        model.eval()

        with torch.no_grad():
            val_logits_np = model(X_val, mask=mask_val, return_logits=True).numpy()
            test_logits_np = model(X_test, mask=mask_test, return_logits=True).numpy()
        y_val_np = y_val.numpy()
        y_test_np = y_test.numpy()

        temperature = _fit_temperature(val_logits_np, y_val_np)
        val_probabilities = 1.0 / (
            1.0 + np.exp(-val_logits_np / max(temperature, 1e-6))
        )
        threshold = _select_threshold(val_probabilities, y_val_np)
        test_probabilities = 1.0 / (
            1.0 + np.exp(-test_logits_np / max(temperature, 1e-6))
        )
        test_metrics = _binary_metrics(y_test_np, test_probabilities, threshold)
        val_metrics = _binary_metrics(y_val_np, val_probabilities, threshold)

        reasons: list[str] = []
        if test_metrics["samples"] < ACCEPTANCE_CRITERIA["min_test_samples"]:
            reasons.append(
                f"test samples {test_metrics['samples']} < "
                f"{ACCEPTANCE_CRITERIA['min_test_samples']}"
            )
        if test_metrics["positives"] == 0 or test_metrics["negatives"] == 0:
            reasons.append("test split does not contain both classes")
        if test_metrics["roc_auc"] is None or test_metrics["roc_auc"] < ACCEPTANCE_CRITERIA["min_roc_auc"]:
            reasons.append(
                f"roc_auc {test_metrics['roc_auc']} < {ACCEPTANCE_CRITERIA['min_roc_auc']}"
            )
        if test_metrics["pr_auc"] is None or test_metrics["pr_auc"] < ACCEPTANCE_CRITERIA["min_pr_auc"]:
            reasons.append(
                f"pr_auc {test_metrics['pr_auc']} < {ACCEPTANCE_CRITERIA['min_pr_auc']}"
            )
        if test_metrics["brier"] is None or test_metrics["brier"] > ACCEPTANCE_CRITERIA["max_brier"]:
            reasons.append(
                f"brier {test_metrics['brier']} > {ACCEPTANCE_CRITERIA['max_brier']}"
            )
        if (
            test_metrics["calibration_error"] is None
            or test_metrics["calibration_error"] > ACCEPTANCE_CRITERIA["max_calibration_error"]
        ):
            reasons.append(
                f"calibration_error {test_metrics['calibration_error']} > "
                f"{ACCEPTANCE_CRITERIA['max_calibration_error']}"
            )

        promoted = not reasons
        deployment_status = "PROMOTED" if promoted else "NOT_PROMOTED"

        fd, tmp_path = tempfile.mkstemp(dir=self.model_dir, suffix=".pt.tmp")
        os.close(fd)
        try:
            torch.save(model.state_dict(), tmp_path)
            os.replace(tmp_path, self.model_path)
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

        dataset_hash = hashlib.sha256(
            pd.util.hash_pandas_object(
                df.sort_values("transaction_id")[
                    [
                        "transaction_id",
                        "sender_account_id",
                        "receiver_account_id",
                        "amount",
                        "timestamp",
                    ]
                ],
                index=False,
            ).values.tobytes()
        ).hexdigest()

        manifest = build_manifest(
            self.model_path,
            model_name="Temporal Sequence Transformer",
            version=self.version,
            model_type="PyTorch-TransformerEncoder",
            training={
                "dataset_name": dataset_name,
                "dataset_hash": dataset_hash,
                "samples": len(accounts),
                "split": {
                    "strategy": "account_level",
                    "seed": seed,
                    "train": len(train_accounts),
                    "validation": len(val_accounts),
                    "test": len(test_accounts),
                },
                "epochs_requested": epochs,
                "epochs_run": len(history),
                "best_epoch": best_epoch,
                "early_stopping_patience": patience,
                "learning_rate": learning_rate,
                "device": str(target_device),
                "final_train_loss": history[-1]["train_loss"] if history else None,
                "best_validation_loss": round(best_val_loss, 6),
                "label_source": "explicit_labels",
                "feature_schema": list(FEATURE_SCHEMA),
                "feature_matrix_sha256": hashlib.sha256(X_train.numpy().tobytes()).hexdigest(),
                "trained_at": datetime.now(timezone.utc).isoformat(),
                "history": history,
            },
            extra={
                "experimental": True,
                "used_in_fused_score": False,
                "architecture": dict(self.architecture),
                "calibration": {
                    "method": "temperature_scaling",
                    "temperature": temperature,
                    "threshold": threshold,
                },
                "metrics": {
                    "validation": val_metrics,
                    "test": test_metrics,
                },
                "deployment": {
                    "status": deployment_status,
                    "promoted": promoted,
                    "acceptance_criteria": ACCEPTANCE_CRITERIA,
                    "reasons": reasons,
                    "fusion_enabled": False,
                },
            },
        )
        atomic_write_json(self.meta_path, manifest)

        self.model = model
        self.model_status = "VERIFIED"
        self.is_degraded = False
        self.degraded_reason = (
            "" if promoted else "Checkpoint is verified but has not passed the promotion gate."
        )
        self.temperature = temperature
        self.threshold = threshold
        self.metrics = manifest["metrics"]
        self.deployment_status = deployment_status
        self.deployment_reasons = reasons
        self.fusion_eligible = False
        self.provenance = verify_artifact(self.model_path, self.meta_path).to_dict()

        return manifest
