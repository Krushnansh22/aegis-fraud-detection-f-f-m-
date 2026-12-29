"""CSV parsing, schema adaptation, data-quality pipeline and XRPL ingestion adapter."""
from __future__ import annotations

# --- preprocessing/csv_parser.py ---
"""
AEGIS - Enterprise Robust CSV Parser
Handles:
- Header vs Data Row column-count discrepancies
- Prevents Pandas from silently treating column 0 as an unnamed index column (R-style index)
- Semantic alignment of header tokens to data columns when headers are missing/shifted
- Safe byte-stream, string buffer, and file-path ingestion
- Memory-efficient streaming peek for lightweight pre-validation
"""

import csv
import io
import re
from collections.abc import Callable, Iterator
from typing import Any, Optional
import pandas as pd


def is_country_code(val: str) -> bool:
    """Check if value looks like a 2-letter ISO country code (e.g. IN, US, GB)."""
    s = val.strip()
    return len(s) == 2 and s.isupper() and s.isalpha()


def is_channel_token(val: str) -> bool:
    """Check if value is a known or plausible payment channel identifier."""
    known_channels = {
        "UPI", "ATM", "NET_BANKING", "CARD", "ONLINE_NETBANKING",
        "MOBILE", "WEB", "BRANCH", "POS", "TRANSFER", "CHECK", "DEBIT", "CREDIT"
    }
    return val.strip().upper() in known_channels


def is_numeric_token(val: str) -> bool:
    """Check if value can be parsed as a float."""
    try:
        float(val.strip())
        return True
    except (ValueError, AttributeError):
        return False


def is_datetime_token(val: str) -> bool:
    """Check if value matches ISO-like date/time."""
    s = val.strip()
    return bool(re.match(r"^\d{4}-\d{2}-\d{2}[T\s]\d{2}:\d{2}", s))


def align_csv_headers(header_tokens: list[str], sample_rows: list[list[str]]) -> list[str]:
    """
    Given header tokens from CSV line 1 and sample data rows, resolve the true column names
    when row column count does not match header column count.
    """
    if not sample_rows:
        return list(header_tokens)

    # Filter out empty sample rows
    valid_samples = [r for r in sample_rows if r and len(r) > 0]
    if not valid_samples:
        return list(header_tokens)

    header_len = len(header_tokens)
    row_lens = [len(r) for r in valid_samples]
    # Dominant row length
    row_len = max(set(row_lens), key=row_lens.count)

    if header_len == row_len:
        return list(header_tokens)

    # Check if column 0 is an unnamed sequential index (0, 1, 2... or 1, 2, 3...)
    col0_vals = [r[0].strip() for r in valid_samples if len(r) > 0]
    is_col0_index = False
    try:
        nums = [int(v) for v in col0_vals]
        if nums == list(range(nums[0], nums[0] + len(nums))):
            is_col0_index = True
    except (ValueError, TypeError):
        pass

    if is_col0_index and row_len == header_len + 1:
        return ["_row_index"] + list(header_tokens)

    # Case: Row length > Header length (e.g. 15 data values vs 14 headers)
    # Trace semantic correspondence between data values and expected headers
    aligned_headers: list[str] = []
    h_idx = 0

    for col_idx in range(row_len):
        col_vals = [r[col_idx].strip() for r in valid_samples if len(r) > col_idx and r[col_idx].strip()]

        if h_idx < header_len:
            h_name = header_tokens[h_idx]

            # Scenario A: 'channel' is expected next, but column contains ISO country codes (e.g. 'IN')
            # and next column contains actual payment channel (e.g. 'UPI')
            if h_name == "channel" and col_vals and all(is_country_code(v) for v in col_vals):
                aligned_headers.append("country")
                continue

            # Scenario B: 'account_balance' is expected next, but column contains payment channel strings
            # and the subsequent column contains numeric balance
            if h_name == "account_balance" and col_vals and all(is_channel_token(v) for v in col_vals):
                aligned_headers.append("channel")
                continue

            aligned_headers.append(h_name)
            h_idx += 1
        else:
            # Trailing extra data column without header
            aligned_headers.append(f"unnamed_column_{col_idx}")

    return aligned_headers


def robust_read_csv(
    source: bytes | bytearray | io.IOBase | str,
    nrows: Optional[int] = None,
    dtype: Any = None,
) -> pd.DataFrame:
    """
    Enterprise-grade CSV loader that safely parses transaction files into DataFrames.
    Guarantees:
    - Never converts column 0 into a DataFrame index (enforces index_col=False)
    - Detects and aligns mismatched header tokens with data rows
    - Preserves all transaction rows and columns without silent column-shifting
    """
    if isinstance(source, (bytes, bytearray)):
        stream: io.IOBase = io.BytesIO(source)
    elif isinstance(source, str) and not source.startswith(("http://", "https://")) and "\n" not in source:
        with open(source, "rb") as stream:
            return _read_csv(stream, nrows=nrows, dtype=dtype)
    elif isinstance(source, str):
        stream = io.BytesIO(source.encode("utf-8"))
    else:
        stream = source

    return _read_csv(stream, nrows=nrows, dtype=dtype)


def iter_csv_chunks(
    path: str, chunksize: int, on_read: Callable[[int], None] | None = None
) -> Iterator[pd.DataFrame]:
    with open(path, "rb") as stream:
        reader = _read_csv(stream, chunksize=chunksize, dtype=str)
        if isinstance(reader, pd.DataFrame):
            yield reader
        else:
            with reader:
                for chunk in reader:
                    if on_read is not None:
                        on_read(stream.tell())
                    yield chunk


def _read_csv(stream: io.IOBase, **options: Any):
    stream.seek(0)

    # Use TextIOWrapper to inspect first lines
    text_stream = io.TextIOWrapper(stream, encoding="utf-8", errors="replace")
    reader = csv.reader(text_stream)
    try:
        header_row = next(reader)
    except StopIteration:
        text_stream.detach()
        return pd.DataFrame()

    sample_rows = []
    for _ in range(50):
        try:
            r = next(reader)
            if r:
                sample_rows.append(r)
        except StopIteration:
            break

    # Detach wrapper so the underlying stream is preserved
    text_stream.detach()
    if hasattr(stream, "seek"):
        stream.seek(0)

    if options.get("chunksize") and sample_rows:
        # Wide rows need smaller chunks even when the row limit is unchanged.
        sample_width = max(sum(len(cell.encode("utf-8")) + 1 for cell in row) for row in sample_rows)
        options["chunksize"] = min(options["chunksize"], max(1, (8 * 1024 * 1024) // sample_width))

    if not sample_rows:
        return pd.read_csv(stream, index_col=False, **options)

    header_tokens = [col.strip() for col in header_row]
    valid_samples = [r for r in sample_rows if r and len(r) > 0]
    if not valid_samples:
        return pd.read_csv(stream, index_col=False, **options)

    header_len = len(header_tokens)
    row_lens = [len(r) for r in valid_samples]
    dominant_row_len = max(set(row_lens), key=row_lens.count)

    if header_len == dominant_row_len:
        # Standard 1:1 matching
        return pd.read_csv(stream, index_col=False, **options)

    # Mismatched lengths: compute aligned headers
    resolved_headers = align_csv_headers(header_tokens, valid_samples)
    df = pd.read_csv(
        stream,
        skiprows=1,
        names=resolved_headers,
        index_col=False,
        **options,
    )
    return df


_FORMULA_PREFIX_RE = re.compile(r"^[=+\-@\t\r]")

# Text/identifier columns that can appear in CSV exports. Numeric columns such as
# ``amount`` and ``account_balance`` are deliberately excluded: prefixing ``-500``
# with an apostrophe would break numeric validation.
CSV_TEXT_COLUMNS: tuple[str, ...] = (
    "transaction_id",
    "sender_account_id",
    "receiver_account_id",
    "merchant_id",
    "beneficiary_id",
    "device_id",
    "ip_address",
    "location",
    "country",
    "source_country",
    "destination_country",
    "ja3_hash",
    "channel",
    "currency",
    "transaction_type",
)


def sanitize_csv_cell(value: Any, *, quote: bool = False) -> str:
    """Neutralize spreadsheet formula-injection prefixes (`=`, `+`, `-`, `@`, `\\t`, `\\r`).

    Matches ``apps/web/src/lib/sanitize.ts`` (`sanitizeCsvCell`) so CSV exports or
    rendered summaries cannot trigger Excel/Calc formula execution (e.g. `=cmd|'/C calc'!A0`).
    Leading whitespace is ignored when detecting the prefix, so ``" =1+1"`` is
    neutralized as well.
    """
    if value is None:
        raw = ""
    else:
        try:
            raw = "" if pd.isna(value) else str(value)
        except Exception:
            raw = str(value)
    safe = f"'{raw}" if _FORMULA_PREFIX_RE.match(raw.lstrip()) else raw
    if quote:
        escaped = safe.replace('"', '""')
        return f'"{escaped}"'
    return safe

# --- preprocessing/schema_adapter.py ---
"""
AEGIS - Dataset Schema Detection & Semantic Adapter Layer
Handles:
- Canonical AEGIS schema definition & validation
- Source dataset format detection (AEGIS, PaySim, Banking/ISO, Generic)
- Safe semantic column mapping with recorded confidence, rationale & transformations
- Critical field protection (never fabricates transaction_id, sender, receiver, timestamp)
- File size boundary enforcement (250 MB limit)
"""

from dataclasses import dataclass, field, asdict
from typing import Any, Optional
import re
import pandas as pd

# Canonical 250 MB limit in bytes (250 * 1024 * 1024)
MAX_FILE_SIZE_BYTES = 250 * 1024 * 1024  # 262,144,000 bytes

CANONICAL_REQUIRED_COLUMNS = [
    "transaction_id",
    "sender_account_id",
    "receiver_account_id",
    "amount",
    "timestamp",
]

CANONICAL_OPTIONAL_COLUMNS = [
    "currency",
    "transaction_type",
    "beneficiary_id",
    "merchant_id",
    "device_id",
    "ip_address",
    "location",
    "country",
    "source_country",
    "destination_country",
    "ja3_hash",
    "channel",
    "account_balance",
]

# High-confidence semantic aliases for banking / AML data
SEMANTIC_ALIASES: dict[str, list[tuple[str, str, float]]] = {
    # target_field: [(source_pattern, rationale, confidence)]
    "transaction_id": [
        (r"^(txn?_?id|transaction_?id|tx_?ref|reference_?no|trans_?id|transfer_?id)$", "Standard transaction reference identifier", 0.98),
    ],
    "sender_account_id": [
        (r"^(sender(_account)?(_id)?|source(_account)?(_id)?|from_account|originator(_account)?|from_acc|debit_account)$", "Originator / debtor account identifier", 0.95),
        (r"^nameorig$", "PaySim mobile money originator account identifier", 0.98),
    ],
    "receiver_account_id": [
        (r"^(receiver(_account)?(_id)?|destination(_account)?(_id)?|to_account|beneficiary(_account)?(_id)?|to_acc|credit_account)$", "Recipient / creditor account identifier", 0.95),
        (r"^namedest$", "PaySim mobile money destination account identifier", 0.98),
    ],
    "amount": [
        (r"^(amount|txn?_?amount|trans_?amount|sum|value|transfer_?amount)$", "Primary transaction currency amount", 0.99),
    ],
    "timestamp": [
        (r"^(timestamp|trans?_?date_?time|datetime|tx_?date|trans_?date|created_?at|time_?stamp|date_?time)$", "Transaction occurrence timestamp", 0.98),
    ],
    "currency": [
        (r"^(currency|curr|ccy|currency_?code)$", "ISO currency code", 0.95),
    ],
    "transaction_type": [
        (r"^(type|transaction_?type|txn?_?type|trans_?type|payment_?type|action_?type)$", "Transaction classification / payment method", 0.95),
    ],
    "account_balance": [
        (r"^(oldbalanceorg|balance|account_?balance|sender_?balance)$", "Pre-transaction account balance", 0.90),
    ],
    "country": [
        (r"^(country|country_?code|iso_?country|nation)$", "ISO country code or transaction country", 0.95),
    ],
    "channel": [
        (r"^(channel|payment_?channel|transaction_?channel|payment_?method)$", "Payment delivery channel", 0.95),
    ],
    "location": [
        (r"^(location|city|region|geo|place)$", "Geographic location or city", 0.95),
    ],
}


@dataclass
class ColumnMappingRecord:
    source_column: str
    canonical_column: str
    mapping_reason: str
    confidence: float
    transformation: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SchemaValidationResult:
    valid: bool
    file_size_bytes: Optional[int] = None
    max_file_size_bytes: int = MAX_FILE_SIZE_BYTES
    detected_format: str = "UNKNOWN"
    detected_columns: list[str] = field(default_factory=list)
    required_columns: list[str] = field(default_factory=lambda: list(CANONICAL_REQUIRED_COLUMNS))
    missing_required_columns: list[str] = field(default_factory=list)
    optional_columns: list[str] = field(default_factory=list)
    unexpected_columns: list[str] = field(default_factory=list)
    column_mappings: list[dict[str, Any]] = field(default_factory=list)
    inferred_types: dict[str, str] = field(default_factory=dict)
    sample_preview: list[dict[str, Any]] = field(default_factory=list)
    row_count: Optional[int] = None
    null_counts: dict[str, int] = field(default_factory=dict)
    invalid_values: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    rejection_reason_counts: dict[str, int] = field(default_factory=dict)
    sample_errors: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class DatasetSchemaAdapter:
    """
    Analyzes uploaded datasets, identifies format signatures, safely maps compatible
    semantic columns, and enforces rigorous AEGIS canonical requirements.
    """

    @staticmethod
    def detect_format(columns: list[str]) -> str:
        clean_cols = [c.lower().strip() for c in columns]
        col_set = set(clean_cols)

        # Check for PaySim signature: step, type, amount, nameOrig, nameDest...
        paysim_markers = {"nameorig", "namedest", "step", "amount"}
        if paysim_markers.issubset(col_set):
            return "PAYSIM_SYNTHETIC_AML"

        # Check for AEGIS Canonical
        aegis_canonical_markers = {"transaction_id", "sender_account_id", "receiver_account_id", "amount", "timestamp"}
        if aegis_canonical_markers.issubset(col_set):
            return "AEGIS_CANONICAL"

        # Check for ISO 20022 / Swift banking alias format
        banking_sender = any(re.match(r"^(sender|from_account|debtor)", c) for c in clean_cols)
        banking_receiver = any(re.match(r"^(receiver|to_account|creditor|beneficiary)", c) for c in clean_cols)
        if banking_sender and banking_receiver:
            return "EXTERNAL_BANKING_LEDGER"

        return "CUSTOM_OR_UNSTRUCTURED_CSV"

    @classmethod
    def inspect_schema(
        cls,
        columns: list[str],
        sample_df: Optional[pd.DataFrame] = None,
        file_size_bytes: Optional[int] = None,
    ) -> SchemaValidationResult:
        detected_format = cls.detect_format(columns)
        clean_cols = [c.strip() for c in columns]
        norm_map = {c: re.sub(r"[^\w]", "_", c.lower()) for c in clean_cols}

        mappings: list[ColumnMappingRecord] = []
        mapped_canonical: set[str] = set()
        source_mapped: set[str] = set()

        errors: list[str] = []
        warnings: list[str] = []

        # 1. Enforce 250 MB File Size Boundary
        if file_size_bytes is not None:
            if file_size_bytes > MAX_FILE_SIZE_BYTES:
                size_mb = file_size_bytes / (1024 * 1024)
                errors.append(
                    f"File exceeds the 250 MB AEGIS ingestion limit. "
                    f"Uploaded size: {size_mb:.2f} MB, Maximum allowed: 250.00 MB."
                )

        # 2. Check exact canonical matches first
        for orig_c, norm_c in norm_map.items():
            if norm_c in CANONICAL_REQUIRED_COLUMNS or norm_c in CANONICAL_OPTIONAL_COLUMNS:
                mappings.append(
                    ColumnMappingRecord(
                        source_column=orig_c,
                        canonical_column=norm_c,
                        mapping_reason="Direct canonical column match",
                        confidence=1.0,
                        transformation="exact_canonical_match",
                    )
                )
                mapped_canonical.add(norm_c)
                source_mapped.add(orig_c)

        # 3. For unmapped canonical fields, check safe semantic aliases
        unresolved_canonical = (set(CANONICAL_REQUIRED_COLUMNS) | set(CANONICAL_OPTIONAL_COLUMNS)) - mapped_canonical
        for target_field in unresolved_canonical:
            rules = SEMANTIC_ALIASES.get(target_field, [])
            for orig_c, norm_c in norm_map.items():
                if orig_c in source_mapped:
                    continue
                for pattern, rationale, conf in rules:
                    if re.match(pattern, norm_c, re.IGNORECASE):
                        mappings.append(
                            ColumnMappingRecord(
                                source_column=orig_c,
                                canonical_column=target_field,
                                mapping_reason=rationale,
                                confidence=conf,
                                transformation="semantic_alias_cast",
                            )
                        )
                        mapped_canonical.add(target_field)
                        source_mapped.add(orig_c)
                        break
                if target_field in mapped_canonical:
                    break

        # 4. Identify missing required columns
        missing_req = [c for c in CANONICAL_REQUIRED_COLUMNS if c not in mapped_canonical]

        # 5. Specialized checks for known incompatible formats (e.g. PaySim)
        if detected_format == "PAYSIM_SYNTHETIC_AML":
            if "transaction_id" in missing_req or "timestamp" in missing_req:
                errors.append(
                    "PaySim synthetic financial log detected. While sender ('nameOrig') and receiver ('nameDest') "
                    "can be mapped, PaySim lacks immutable 'transaction_id' references and real-world 'timestamp' provenance. "
                    "AEGIS does not fabricate critical transaction identifiers or dates."
                )

        if missing_req and not (detected_format == "PAYSIM_SYNTHETIC_AML" and errors):
            errors.append(
                f"Missing required AEGIS canonical columns: {missing_req}. "
                f"Every ingested dataset must supply verifiable transaction identifiers, accounts, amount, and timestamps."
            )

        # 6. Categorize optional and unexpected columns
        optional_found = [c for c in CANONICAL_OPTIONAL_COLUMNS if c in mapped_canonical]
        unexpected = [c for c in clean_cols if c not in source_mapped]

        # 7. Inferred types and sample validation
        inferred_types: dict[str, str] = {}
        null_counts: dict[str, int] = {}
        invalid_vals: list[dict[str, Any]] = []
        row_count: Optional[int] = None
        preview: list[dict[str, Any]] = []

        if sample_df is not None and not sample_df.empty:
            row_count = len(sample_df)
            import json as _json
            preview = _json.loads(sample_df.head(5).to_json(orient="records"))

            for c in sample_df.columns:
                inferred_types[c] = str(sample_df[c].dtype)
                null_counts[c] = int(sample_df[c].isnull().sum())

            # Check amounts if amount column resolved
            amt_map = next((m for m in mappings if m.canonical_column == "amount"), None)
            if amt_map and amt_map.source_column in sample_df.columns:
                amt_col = amt_map.source_column
                numeric_amts = pd.to_numeric(sample_df[amt_col], errors="coerce")
                bad_amts = sample_df[numeric_amts.isna() | (numeric_amts <= 0)]
                if len(bad_amts) > 0:
                    invalid_vals.append({
                        "field": amt_col,
                        "issue": "NON_POSITIVE_OR_NON_NUMERIC_AMOUNT",
                        "count": len(bad_amts),
                    })
                    warnings.append(f"Found {len(bad_amts)} non-positive or non-numeric amounts in '{amt_col}'.")

            # Check timestamps if timestamp column resolved
            ts_map = next((m for m in mappings if m.canonical_column == "timestamp"), None)
            if ts_map and ts_map.source_column in sample_df.columns:
                ts_col = ts_map.source_column
                parsed_ts = pd.to_datetime(sample_df[ts_col], errors="coerce", utc=True)
                bad_ts = sample_df[parsed_ts.isna()]
                if len(bad_ts) > 0:
                    invalid_vals.append({
                        "field": ts_col,
                        "issue": "MALFORMED_TIMESTAMP",
                        "count": len(bad_ts),
                    })
                    warnings.append(f"Found {len(bad_ts)} malformed timestamp values in '{ts_col}'.")

        is_valid = len(errors) == 0 and len(missing_req) == 0

        return SchemaValidationResult(
            valid=is_valid,
            file_size_bytes=file_size_bytes,
            max_file_size_bytes=MAX_FILE_SIZE_BYTES,
            detected_format=detected_format,
            detected_columns=clean_cols,
            required_columns=CANONICAL_REQUIRED_COLUMNS,
            missing_required_columns=missing_req,
            optional_columns=optional_found,
            unexpected_columns=unexpected,
            column_mappings=[m.to_dict() for m in mappings],
            inferred_types=inferred_types,
            sample_preview=preview,
            row_count=row_count,
            null_counts=null_counts,
            invalid_values=invalid_vals,
            errors=errors,
            warnings=warnings,
        )

    @classmethod
    def adapt_dataframe(cls, df: pd.DataFrame) -> tuple[pd.DataFrame, SchemaValidationResult]:
        """
        Applies verified semantic mappings to convert source dataframe into AEGIS canonical schema.
        Rejects immediately if required canonical columns cannot be resolved.
        """
        inspection = cls.inspect_schema(list(df.columns), sample_df=df)
        if not inspection.valid:
            return pd.DataFrame(), inspection

        # Rename columns according to mapping
        rename_dict = {
            m["source_column"]: m["canonical_column"]
            for m in inspection.column_mappings
        }
        adapted_df = df.rename(columns=rename_dict)

        # Keep canonical columns present in the adapted dataframe
        keep_cols = [c for c in adapted_df.columns if c in CANONICAL_REQUIRED_COLUMNS or c in CANONICAL_OPTIONAL_COLUMNS]
        return adapted_df[keep_cols].copy(), inspection

# --- preprocessing/pipeline.py ---
"""
AEGIS - Data Quality, Validation & Preprocessing Pipeline
Handles:
- Upload verification (CSV, JSON)
- Schema validation & semantic column adapter
- Duplicate detection & tracking
- Missing value profiling
- Categorical & numerical cleaning
- Timestamp parsing & ISO-8601 normalization
- Transaction window & sequence grouping
- Data quality score calculation
"""

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Optional
import pandas as pd

from ml.preprocessing import (
    DatasetSchemaAdapter,
    CANONICAL_REQUIRED_COLUMNS,
    CANONICAL_OPTIONAL_COLUMNS,
)
from ml.preprocessing import CSV_TEXT_COLUMNS, sanitize_csv_cell

REQUIRED_COLUMNS = set(CANONICAL_REQUIRED_COLUMNS)
OPTIONAL_COLUMNS = set(CANONICAL_OPTIONAL_COLUMNS)


@dataclass
class PreprocessingReport:
    records_received: int = 0
    records_valid: int = 0
    records_rejected: int = 0
    duplicates_detected: int = 0
    missing_values_detected: int = 0
    invalid_amounts: int = 0
    timestamp_format_errors: int = 0
    unknown_entities: int = 0
    quality_score: float = 100.0
    quality_grade: str = "EXCELLENT"  # EXCELLENT, GOOD, MARGINAL, POOR
    rejection_reasons: list[dict[str, Any]] = field(default_factory=list)
    rejection_reason_counts: dict[str, int] = field(default_factory=lambda: {
        "invalid_timestamp": 0,
        "invalid_amount": 0,
        "invalid_currency": 0,
        "missing_transaction_id": 0,
        "missing_sender_account_id": 0,
        "missing_receiver_account_id": 0,
        "invalid_transaction_type": 0,
        "invalid_channel": 0,
        "invalid_ip_address": 0,
        "invalid_account_balance": 0,
        "schema_validation": 0,
        "duplicate_transaction_id": 0,
        "other": 0,
    })
    sample_errors: list[dict[str, Any]] = field(default_factory=list)
    schema_findings: dict[str, Any] = field(default_factory=dict)
    summary: str = ""
    processed_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class DataQualityPipeline:
    def __init__(self, strict_mode: bool = False):
        self.strict_mode = strict_mode

    def process(
        self,
        raw_data: pd.DataFrame | list[dict[str, Any]],
        file_size_bytes: Optional[int] = None,
    ) -> tuple[pd.DataFrame, PreprocessingReport]:
        report = PreprocessingReport()

        if isinstance(raw_data, list):
            df = pd.DataFrame(raw_data)
        else:
            df = raw_data.copy()

        report.records_received = len(df)
        if df.empty:
            report.quality_score = 0.0
            report.quality_grade = "POOR"
            report.summary = "Empty dataset provided: no records found."
            report.rejection_reasons.append({"issue": "EMPTY_DATASET", "detail": "Dataset contains 0 rows."})
            report.rejection_reason_counts["other"] = 1
            return pd.DataFrame(), report

        # 1. Semantic Schema Adaptation & Validation
        inspection = DatasetSchemaAdapter.inspect_schema(
            columns=list(df.columns),
            sample_df=df,
            file_size_bytes=file_size_bytes,
        )

        report.schema_findings = inspection.to_dict()

        if not inspection.valid:
            report.records_rejected = len(df)
            report.quality_score = 0.0
            report.quality_grade = "POOR"
            report.summary = f"Schema validation failed: {'; '.join(inspection.errors)}"
            report.rejection_reasons.append({
                "issue": "SCHEMA_VALIDATION_FAILURE",
                "errors": inspection.errors,
                "missing_required_columns": inspection.missing_required_columns,
                "detected_columns": inspection.detected_columns,
                "detected_format": inspection.detected_format,
            })
            report.rejection_reason_counts["schema_validation"] = len(df)
            report.sample_errors.append({
                "field": "schema",
                "actual_value": list(df.columns)[:8],
                "expected": "Valid AEGIS Canonical or compatible mapped schema",
                "reason": f"Schema validation failed: {'; '.join(inspection.errors)}",
                "row_index": None,
            })
            return pd.DataFrame(), report

        # 2. Apply verified column renames
        rename_map = {
            m["source_column"]: m["canonical_column"]
            for m in inspection.column_mappings
            if m["source_column"] in df.columns
        }
        df = df.rename(columns=rename_map)

        # 3. Detect & Filter Duplicates on transaction_id
        if "transaction_id" in df.columns:
            dups = df[df.duplicated(subset=["transaction_id"], keep="first")]
            report.duplicates_detected = len(dups)
            if len(dups) > 0:
                report.rejection_reasons.append({
                    "issue": "DUPLICATE_TRANSACTION_ID",
                    "count": len(dups),
                    "sample_ids": dups["transaction_id"].head(5).astype(str).tolist(),
                })
                report.rejection_reason_counts["duplicate_transaction_id"] += len(dups)
                for _, dup_row in dups.head(3).iterrows():
                    if len(report.sample_errors) < 5:
                        report.sample_errors.append({
                            "field": "transaction_id",
                            "actual_value": str(dup_row.get("transaction_id", "")),
                            "expected": "Unique transaction identifier",
                            "reason": "Duplicate transaction_id detected; subsequent occurrences rejected",
                            "row_index": int(dup_row.name) if isinstance(dup_row.name, int) else None,
                        })
                # Keep first occurrence, drop duplicates
                df = df.drop_duplicates(subset=["transaction_id"], keep="first")

        # 4. Check Missing Values in Required Fields
        null_counts = df.isnull().sum().to_dict()
        report.missing_values_detected = int(sum(null_counts.values()))

        for col in ["transaction_id", "sender_account_id", "receiver_account_id"]:
            if col in df.columns:
                null_mask = df[col].isnull() | (df[col].astype(str).str.strip() == "")
                null_count = int(null_mask.sum())
                if null_count > 0:
                    report.rejection_reasons.append({
                        "issue": "NULL_REQUIRED_IDENTIFIER",
                        "field": col,
                        "count": null_count,
                    })
                    count_key = f"missing_{col}"
                    if count_key in report.rejection_reason_counts:
                        report.rejection_reason_counts[count_key] += null_count
                    else:
                        report.rejection_reason_counts["other"] += null_count
                    bad_rows = df[null_mask].head(2)
                    for _, b_row in bad_rows.iterrows():
                        if len(report.sample_errors) < 5:
                            report.sample_errors.append({
                                "field": col,
                                "actual_value": str(b_row.get(col, "")),
                                "expected": "Non-empty string identifier",
                                "reason": f"Required identifier '{col}' is missing or blank",
                                "row_index": int(b_row.name) if isinstance(b_row.name, int) else None,
                            })
                    df = df[~null_mask]

        # 5. Amount Validation & Normalization
        if "amount" in df.columns:
            df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
            invalid_amt_mask = df["amount"].isna() | (df["amount"] <= 0)
            invalid_amt_count = int(invalid_amt_mask.sum())
            report.invalid_amounts = invalid_amt_count
            if invalid_amt_count > 0:
                report.rejection_reasons.append({
                    "issue": "NON_POSITIVE_OR_NON_NUMERIC_AMOUNT",
                    "count": invalid_amt_count,
                })
                report.rejection_reason_counts["invalid_amount"] += invalid_amt_count
                bad_rows = df[invalid_amt_mask].head(3)
                for _, b_row in bad_rows.iterrows():
                    if len(report.sample_errors) < 5:
                        report.sample_errors.append({
                            "field": "amount",
                            "actual_value": str(b_row.get("amount", "")),
                            "expected": "Positive numeric decimal (> 0)",
                            "reason": "Amount must be a finite positive numeric value",
                            "row_index": int(b_row.name) if isinstance(b_row.name, int) else None,
                        })
                df = df[~invalid_amt_mask]

        # 6. Timestamp Normalization (ISO-8601 UTC)
        if "timestamp" in df.columns:
            parsed_ts = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
            invalid_ts_mask = parsed_ts.isna()
            invalid_ts_count = int(invalid_ts_mask.sum())
            report.timestamp_format_errors = invalid_ts_count
            if invalid_ts_count > 0:
                report.rejection_reasons.append({
                    "issue": "INVALID_TIMESTAMP_FORMAT",
                    "count": invalid_ts_count,
                })
                report.rejection_reason_counts["invalid_timestamp"] += invalid_ts_count
                bad_rows = df[invalid_ts_mask].head(3)
                for _, b_row in bad_rows.iterrows():
                    if len(report.sample_errors) < 5:
                        report.sample_errors.append({
                            "field": "timestamp",
                            "actual_value": str(b_row.get("timestamp", "")),
                            "expected": "ISO-8601 datetime (e.g. YYYY-MM-DDTHH:MM:SSZ)",
                            "reason": "Timestamp could not be parsed into a valid UTC datetime",
                            "row_index": int(b_row.name) if isinstance(b_row.name, int) else None,
                        })
                df = df[~invalid_ts_mask]
                df["timestamp"] = parsed_ts[~invalid_ts_mask].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            else:
                df["timestamp"] = parsed_ts.dt.strftime("%Y-%m-%dT%H:%M:%SZ")

        # 7. Normalize Categoricals & Optional Fields (Non-Dropping)
        if "currency" in df.columns:
            df["currency"] = df["currency"].fillna("INR").astype(str).str.upper().str.strip()
        else:
            df["currency"] = "INR"

        if "transaction_type" in df.columns:
            df["transaction_type"] = df["transaction_type"].fillna("TRANSFER").astype(str).str.upper().str.strip()
        else:
            df["transaction_type"] = "TRANSFER"

        # Optional fields: clean values without dropping records
        for opt_col in ["beneficiary_id", "merchant_id", "device_id", "ip_address", "location", "country", "source_country", "destination_country", "ja3_hash"]:
            if opt_col in df.columns:
                df[opt_col] = df[opt_col].fillna("").astype(str).str.strip()
        if "ja3_hash" in df.columns:
            from ml.signals import normalize_valid_ja3

            df["ja3_hash"] = df["ja3_hash"].map(normalize_valid_ja3)

        if "channel" in df.columns:
            df["channel"] = df["channel"].fillna("ONLINE").astype(str).str.upper().str.strip()

        if "account_balance" in df.columns:
            # Preserve NaN for missing balance telemetry rather than coercing into false 0.0
            df["account_balance"] = pd.to_numeric(df["account_balance"], errors="coerce")

        # 7b. Neutralize spreadsheet formula injection at the ingestion boundary.
        # Only text/identifier columns are touched; numeric fields keep their dtype.
        for col in CSV_TEXT_COLUMNS:
            if col in df.columns:
                df[col] = df[col].map(
                    lambda value: sanitize_csv_cell(value) if isinstance(value, str) else value
                )

        # 8. Sort chronologically
        if "timestamp" in df.columns:
            df = df.sort_values(by="timestamp", ascending=True)

        report.records_valid = len(df)
        report.records_rejected = report.records_received - report.records_valid

        # 9. Compute Overall Quality Score (0.0 - 100.0)
        # Consistent logic: If 0 records are valid, quality score MUST be 0.0% (POOR)
        if report.records_received == 0 or report.records_valid == 0:
            report.quality_score = 0.0
            report.quality_grade = "POOR"
        else:
            valid_pct = (report.records_valid / report.records_received) * 100.0
            col_count = max(1, len(df.columns))
            missing_penalty = (report.missing_values_detected / max(1, report.records_received * col_count)) * 20.0
            dup_penalty = (report.duplicates_detected / report.records_received) * 10.0
            score = max(0.0, valid_pct - missing_penalty - dup_penalty)
            report.quality_score = round(min(100.0, score), 1)

            if report.quality_score >= 90:
                report.quality_grade = "EXCELLENT"
            elif report.quality_score >= 75:
                report.quality_grade = "GOOD"
            elif report.quality_score >= 50:
                report.quality_grade = "MARGINAL"
            else:
                report.quality_grade = "POOR"

        report.summary = (
            f"Processed {report.records_received} records: {report.records_valid} valid, "
            f"{report.records_rejected} rejected. Data Quality Score: {report.quality_score}% ({report.quality_grade})."
        )

        # Filter to canonical schema fields that exist
        keep_fields = [c for c in df.columns if c in REQUIRED_COLUMNS or c in OPTIONAL_COLUMNS]
        return df[keep_fields].reset_index(drop=True), report

# --- ingestion/xrpl_adapter.py ---
"""AEGIS — XRP Ledger (XRPL) International Payment Ingestion Adapter.

Connects via ``xrpl-py`` JSON-RPC polling (``AccountTx``) or WebSocket subscription
(``Subscribe``) for configured accounts (defaulting to XRPL Testnet; Mainnet via ``.env``),
normalizes validated Payment transactions safely (using ``Decimal`` for issued tokens and
``delivered_amount`` to prevent partial-payment spoofing), enforces single-currency consistency
(``xrp_only`` or ``convert`` to a configurable reference currency), and routes cleaned rows
through ``DataQualityPipeline`` without modifying any downstream ML engine.
"""

import asyncio
from dataclasses import dataclass, field
from datetime import timezone
from decimal import Decimal, InvalidOperation
import random
from typing import Any, AsyncIterator, Mapping, Optional

import pandas as pd
from xrpl.asyncio.clients import AsyncJsonRpcClient, AsyncWebsocketClient
from xrpl.models.requests import AccountTx, ServerInfo, Subscribe
from xrpl.utils import drops_to_xrp, hex_to_str, ripple_time_to_datetime

from ml.preprocessing import DataQualityPipeline, PreprocessingReport

XRPL_NETWORK_URLS: dict[str, dict[str, str]] = {
    "testnet": {
        "rpc": "https://s.altnet.rippletest.net:51234",
        "ws": "wss://s.altnet.rippletest.net:51233",
    },
    "mainnet": {
        "rpc": "https://xrplcluster.com",
        "ws": "wss://xrplcluster.com",
    },
}

DEFAULT_CONVERSION_RATES_TO_XRP: dict[str, Decimal] = {
    "XRP": Decimal("1"),
    "USD": Decimal("2.0"),
    "EUR": Decimal("2.17"),
    "GBP": Decimal("2.54"),
    "INR": Decimal("0.024"),
    "RLUSD": Decimal("2.0"),
}

_RATE_LIMIT_TOKENS = ("429", "slowdown", "toobusy", "ratelimit", "rate limit", "too many requests")


def decode_xrpl_currency(raw_currency: str) -> str:
    """Decode standard 3-char or 40-hex XRPL currency code cleanly."""
    code = (raw_currency or "").strip()
    if len(code) == 40:
        try:
            decoded = hex_to_str(code).rstrip("\x00").strip()
            if decoded:
                return decoded.upper()
        except Exception:
            pass
    return code.upper()


def ripple_epoch_to_iso8601(ripple_seconds: int | float) -> str:
    """Convert Ripple epoch integer seconds (epoch 2000-01-01T00:00:00Z) into UTC ISO-8601."""
    dt = ripple_time_to_datetime(int(ripple_seconds)).astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _extract_delivered_amount(tx_obj: Mapping[str, Any], meta_obj: Mapping[str, Any] | None) -> Any:
    """Prefer meta.delivered_amount / DeliveredAmount over raw tx.Amount (partial-payment guard)."""
    if meta_obj:
        if "delivered_amount" in meta_obj and meta_obj["delivered_amount"] is not None:
            return meta_obj["delivered_amount"]
        if "DeliveredAmount" in meta_obj and meta_obj["DeliveredAmount"] is not None:
            return meta_obj["DeliveredAmount"]
    return tx_obj.get("Amount")


def _parse_amount_and_currency(
    delivered_raw: Any,
    *,
    currency_mode: str = "xrp_only",
    reference_currency: str = "XRP",
    conversion_rates: Mapping[str, Decimal] | None = None,
) -> tuple[Decimal, str, str | None]:
    """Return `(amount_decimal, currency_code, skip_reason)`. Uses Decimal strictly for issued tokens."""
    if delivered_raw is None:
        return Decimal("0"), "", "missing_amount"

    mode = (currency_mode or "xrp_only").strip().lower()
    ref_curr = decode_xrpl_currency(reference_currency or "XRP")
    rates = conversion_rates or DEFAULT_CONVERSION_RATES_TO_XRP

    # Native XRP delivered as string or integer drops
    if isinstance(delivered_raw, (str, int)):
        try:
            xrp_val = drops_to_xrp(str(delivered_raw))
        except Exception:
            return Decimal("0"), "", "invalid_xrp_drops"
        if xrp_val <= 0:
            return Decimal("0"), "", "non_positive_amount"
        if mode == "xrp_only":
            return xrp_val, "XRP", None
        # Convert mode -> convert XRP into reference_currency if needed
        if ref_curr == "XRP":
            return xrp_val, "XRP", None
        xrp_rate = rates.get("XRP")
        ref_rate = rates.get(ref_curr)
        if xrp_rate is None or ref_rate is None or ref_rate <= 0:
            return Decimal("0"), "", "unmapped_conversion_rate"
        return (xrp_val * xrp_rate / ref_rate).quantize(Decimal("0.000001")), ref_curr, None

    # Issued token (IOU) dict: {"value": "125.50", "currency": "USD", "issuer": "..."}
    if isinstance(delivered_raw, Mapping):
        if mode == "xrp_only":
            return Decimal("0"), "", "skipped_non_xrp_iou"
        raw_val = delivered_raw.get("value")
        raw_curr = decode_xrpl_currency(str(delivered_raw.get("currency", "")))
        if not raw_curr or raw_val is None:
            return Decimal("0"), "", "invalid_iou_payload"
        try:
            iou_dec = Decimal(str(raw_val))
        except (InvalidOperation, ValueError):
            return Decimal("0"), "", "invalid_iou_decimal"
        if iou_dec <= 0:
            return Decimal("0"), "", "non_positive_amount"
        if raw_curr == ref_curr:
            return iou_dec, ref_curr, None
        src_rate = rates.get(raw_curr)
        dst_rate = rates.get(ref_curr, Decimal("1") if ref_curr == "XRP" else None)
        if src_rate is None or dst_rate is None or dst_rate <= 0:
            return Decimal("0"), "", "unmapped_conversion_rate"
        converted = (iou_dec * src_rate / dst_rate).quantize(Decimal("0.000001"))
        return converted, ref_curr, None

    return Decimal("0"), "", "unsupported_amount_type"


def map_xrpl_payment(
    entry: Mapping[str, Any],
    *,
    currency_mode: str = "xrp_only",
    reference_currency: str = "XRP",
    conversion_rates: Mapping[str, Decimal] | None = None,
    account_country_map: Mapping[str, str] | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Normalize an XRPL `account_tx` entry or WebSocket `transaction` message to AEGIS canonical fields.

    Supports both rippled/clio v1 (`tx`/`transaction`) and v2 (`tx_json`) formats.
    Returns `(mapped_record, skip_reason)`.
    """
    if entry.get("validated") is False:
        return None, "unvalidated"

    tx_obj = entry.get("tx_json") or entry.get("tx") or entry.get("transaction") or entry
    if not isinstance(tx_obj, Mapping):
        return None, "malformed_tx"

    if str(tx_obj.get("TransactionType", "")).strip() != "Payment":
        return None, "non_payment_tx"

    meta_obj = entry.get("meta") if isinstance(entry.get("meta"), Mapping) else entry.get("meta_data")
    if isinstance(meta_obj, Mapping):
        tx_res = str(meta_obj.get("TransactionResult", "tesSUCCESS"))
        if tx_res != "tesSUCCESS":
            return None, f"failed_result:{tx_res}"

    tx_hash = str(tx_obj.get("hash") or entry.get("hash") or "").strip()
    sender = str(tx_obj.get("Account") or "").strip()
    receiver = str(tx_obj.get("Destination") or "").strip()
    if not tx_hash or not sender or not receiver:
        return None, "missing_core_identifiers"

    raw_date = tx_obj.get("date")
    if raw_date is None:
        return None, "missing_ripple_timestamp"
    try:
        ts_iso = ripple_epoch_to_iso8601(raw_date)
    except Exception:
        return None, "invalid_ripple_timestamp"

    delivered_raw = _extract_delivered_amount(tx_obj, meta_obj if isinstance(meta_obj, Mapping) else None)
    amt_dec, curr_code, skip_reason = _parse_amount_and_currency(
        delivered_raw,
        currency_mode=currency_mode,
        reference_currency=reference_currency,
        conversion_rates=conversion_rates,
    )
    if skip_reason is not None:
        return None, skip_reason

    c_map = account_country_map or {}
    src_country = str(c_map.get(sender, "")).strip().upper() or None
    dst_country = str(c_map.get(receiver, "")).strip().upper() or None
    ledger_idx = _coerce_ledger_index(tx_obj.get("ledger_index") or entry.get("ledger_index"))

    record: dict[str, Any] = {
        "transaction_id": tx_hash,
        "sender_account_id": sender,
        "receiver_account_id": receiver,
        "amount": float(amt_dec),
        "currency": curr_code,
        "transaction_type": "PAYMENT",
        "timestamp": ts_iso,
        "channel": "XRPL",
    }
    if src_country:
        record["source_country"] = src_country
    if dst_country:
        record["destination_country"] = dst_country
    if ledger_idx > 0:
        record["_xrpl_ledger_index"] = ledger_idx

    return record, None


def _is_rate_limit_error(exc_or_msg: Any) -> bool:
    text = str(exc_or_msg).lower()
    return any(tok in text for tok in _RATE_LIMIT_TOKENS)


def _coerce_ledger_index(value: Any) -> int:
    """Tolerate ledger_index values such as ``\"validated\"`` without aborting a whole poll."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


@dataclass
class XrplAdapterConfig:
    network: str = "testnet"
    mode: str = "poll"  # "poll" | "subscribe"
    accounts: tuple[str, ...] = ()
    rpc_url: str = ""
    ws_url: str = ""
    currency_mode: str = "xrp_only"  # "xrp_only" | "convert"
    reference_currency: str = "XRP"
    conversion_rates_to_reference: dict[str, Decimal] = field(
        default_factory=lambda: dict(DEFAULT_CONVERSION_RATES_TO_XRP)
    )
    account_country_map: dict[str, str] = field(default_factory=dict)
    page_limit: int = 100
    max_pages_per_poll: int = 5
    max_rate_limit_retries: int = 4
    backoff_base_sec: float = 1.0
    backoff_max_sec: float = 60.0

    def resolved_rpc_url(self) -> str:
        if self.rpc_url.strip():
            return self.rpc_url.strip()
        net = (self.network or "testnet").strip().lower()
        return XRPL_NETWORK_URLS.get(net, XRPL_NETWORK_URLS["testnet"])["rpc"]

    def resolved_ws_url(self) -> str:
        if self.ws_url.strip():
            return self.ws_url.strip()
        net = (self.network or "testnet").strip().lower()
        return XRPL_NETWORK_URLS.get(net, XRPL_NETWORK_URLS["testnet"])["ws"]


@dataclass
class XrplPollResult:
    clean_df: pd.DataFrame
    quality_report: PreprocessingReport
    raw_fetched: int = 0
    payments_mapped: int = 0
    skipped_non_xrp: int = 0
    skipped_other: int = 0
    rate_limit_hits: int = 0
    updated_cursors: dict[str, tuple[int, Any]] = field(default_factory=dict)


class XrplIngestionAdapter:
    """Async XRPL adapter supporting JSON-RPC polling and WebSocket subscribe with backoff & cursors."""

    def __init__(self, config: XrplAdapterConfig | None = None):
        self.config = config or XrplAdapterConfig()
        self.pipeline = DataQualityPipeline()

    def _compute_backoff(self, attempt: int) -> float:
        base = max(0.05, float(self.config.backoff_base_sec))
        cap = max(base, float(self.config.backoff_max_sec))
        raw = min(cap, base * (2 ** max(0, attempt)))
        return round(raw * random.uniform(0.85, 1.15), 3)  # noqa: S311 - jitter, not cryptographic randomness

    async def _request_with_rate_limit_backoff(
        self,
        client: Any,
        request_obj: Any,
    ) -> tuple[Any, int]:
        rate_hits = 0
        for attempt in range(max(1, self.config.max_rate_limit_retries + 1)):
            try:
                resp = await client.request(request_obj)
            except Exception as exc:
                if _is_rate_limit_error(exc) and attempt < self.config.max_rate_limit_retries:
                    rate_hits += 1
                    await asyncio.sleep(self._compute_backoff(attempt))
                    continue
                raise

            # Check rippled JSON-RPC response-level rate limit errors
            is_err = (
                getattr(resp, "is_successful", None) is not None and not resp.is_successful()
            )
            if is_err:
                res_dict = getattr(resp, "result", {}) or {}
                err_msg = res_dict.get("error_message") or res_dict.get("error") or str(res_dict)
                if _is_rate_limit_error(err_msg) and attempt < self.config.max_rate_limit_retries:
                    rate_hits += 1
                    await asyncio.sleep(self._compute_backoff(attempt))
                    continue
                raise RuntimeError(f"XRPL JSON-RPC error: {err_msg}")

            return resp, rate_hits
        raise RuntimeError("XRPL request exceeded max rate-limit retries")

    def normalize_entries(
        self,
        entries: list[Mapping[str, Any]],
    ) -> tuple[pd.DataFrame, PreprocessingReport, dict[str, int]]:
        """Map raw XRPL Payment items, dedupe by hash, and validate through DataQualityPipeline."""
        mapped_rows: list[dict[str, Any]] = []
        seen_hashes: set[str] = set()
        stats = {
            "raw_fetched": len(entries),
            "payments_mapped": 0,
            "skipped_non_xrp": 0,
            "skipped_duplicate_hash": 0,
            "skipped_other": 0,
        }
        for item in entries:
            rec, skip_reason = map_xrpl_payment(
                item,
                currency_mode=self.config.currency_mode,
                reference_currency=self.config.reference_currency,
                conversion_rates=self.config.conversion_rates_to_reference,
                account_country_map=self.config.account_country_map,
            )
            if rec is None:
                if skip_reason == "skipped_non_xrp_iou":
                    stats["skipped_non_xrp"] += 1
                else:
                    stats["skipped_other"] += 1
                continue
            tx_id = rec["transaction_id"]
            if tx_id in seen_hashes:
                stats["skipped_duplicate_hash"] += 1
                continue
            seen_hashes.add(tx_id)
            rec.pop("_xrpl_ledger_index", None)
            mapped_rows.append(rec)

        stats["payments_mapped"] = len(mapped_rows)
        if not mapped_rows:
            return pd.DataFrame(), PreprocessingReport(summary="No eligible XRPL payments in batch."), stats

        clean_df, report = self.pipeline.process(mapped_rows)
        return clean_df, report, stats

    async def poll_accounts(
        self,
        *,
        cursors: Mapping[str, tuple[int, Any]] | None = None,
        client: Optional[Any] = None,
    ) -> XrplPollResult:
        """Poll configured XRPL accounts via JSON-RPC `account_tx`, resuming from saved cursors."""
        accounts = [str(a).strip() for a in self.config.accounts if str(a).strip()]
        if not accounts:
            return XrplPollResult(
                clean_df=pd.DataFrame(),
                quality_report=PreprocessingReport(summary="No XRPL accounts configured."),
            )

        cursor_map = dict(cursors or {})
        owns_client = client is None
        rpc_client = client or AsyncJsonRpcClient(self.config.resolved_rpc_url())

        all_entries: list[Mapping[str, Any]] = []
        updated_cursors: dict[str, tuple[int, Any]] = {}
        rate_limit_hits = 0

        try:
            for acc in accounts:
                last_ledger, marker = cursor_map.get(acc, (0, None))
                max_ledger = int(last_ledger or 0)
                cur_marker = marker
                ledger_min = max_ledger + 1 if (max_ledger > 0 and cur_marker is None) else -1

                for _page in range(max(1, self.config.max_pages_per_poll)):
                    req_kwargs: dict[str, Any] = {
                        "account": acc,
                        "limit": int(self.config.page_limit),
                        "forward": True,
                    }
                    if ledger_min > 0:
                        req_kwargs["ledger_index_min"] = ledger_min
                    if cur_marker is not None:
                        req_kwargs["marker"] = cur_marker

                    try:
                        resp, hits = await self._request_with_rate_limit_backoff(
                            rpc_client,
                            AccountTx(**req_kwargs),
                        )
                    except RuntimeError as exc:
                        # A saved cursor may advance to the node's latest reported
                        # ledger_index_max, which can momentarily be ahead of the
                        # next validated ledger. Asking for ledger_min > validated
                        # makes rippled return "Ledger range is invalid." Clamp the
                        # cursor to the currently validated ledger instead of failing.
                        if (
                            "ledger range is invalid" in str(exc).lower()
                            and ledger_min > 0
                            and cur_marker is None
                        ):
                            info_resp, info_hits = await self._request_with_rate_limit_backoff(
                                rpc_client, ServerInfo()
                            )
                            rate_limit_hits += info_hits
                            validated_seq = _coerce_ledger_index(
                                ((getattr(info_resp, "result", {}) or {}).get("info") or {})
                                .get("validated_ledger", {})
                                .get("seq")
                            )
                            if validated_seq > 0 and ledger_min > validated_seq:
                                max_ledger = validated_seq
                                break
                        raise
                    rate_limit_hits += hits
                    result = getattr(resp, "result", {}) or {}
                    txs = result.get("transactions") or []
                    for item in txs:
                        all_entries.append(item)
                        tx_obj = item.get("tx_json") or item.get("tx") or item.get("transaction") or item
                        idx_val = _coerce_ledger_index(
                            tx_obj.get("ledger_index") or item.get("ledger_index")
                        )
                        if idx_val > max_ledger:
                            max_ledger = idx_val

                    next_marker = result.get("marker")
                    ledger_max_resp = _coerce_ledger_index(result.get("ledger_index_max"))
                    if next_marker is None and ledger_max_resp > max_ledger:
                        max_ledger = ledger_max_resp
                    cur_marker = next_marker
                    if cur_marker is None:
                        break

                updated_cursors[acc] = (max_ledger, cur_marker)
        finally:
            if owns_client and hasattr(rpc_client, "close"):
                try:
                    await rpc_client.close()
                except Exception:
                    pass

        clean_df, report, stats = self.normalize_entries(all_entries)
        return XrplPollResult(
            clean_df=clean_df,
            quality_report=report,
            raw_fetched=stats["raw_fetched"],
            payments_mapped=stats["payments_mapped"],
            skipped_non_xrp=stats["skipped_non_xrp"],
            skipped_other=stats["skipped_other"],
            rate_limit_hits=rate_limit_hits,
            updated_cursors=updated_cursors,
        )

    async def stream_payments(
        self,
        *,
        stop_event: asyncio.Event | None = None,
        ws_client_factory: Any = None,
        on_reconnect: Any = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Yield mapped canonical XRPL Payment dicts from WebSocket Subscribe with reconnect backoff."""
        accounts = [str(a).strip() for a in self.config.accounts if str(a).strip()]
        if not accounts:
            return

        attempt = 0
        factory = ws_client_factory or (lambda: AsyncWebsocketClient(self.config.resolved_ws_url()))

        while stop_event is None or not stop_event.is_set():
            try:
                async with factory() as ws_client:
                    await ws_client.send(Subscribe(accounts=accounts))
                    attempt = 0
                    async for msg in ws_client:
                        if stop_event is not None and stop_event.is_set():
                            return
                        if not isinstance(msg, Mapping):
                            continue
                        if str(msg.get("type", "")).lower() != "transaction":
                            if _is_rate_limit_error(msg):
                                await asyncio.sleep(self._compute_backoff(attempt))
                                attempt += 1
                            continue
                        rec, _ = map_xrpl_payment(
                            msg,
                            currency_mode=self.config.currency_mode,
                            reference_currency=self.config.reference_currency,
                            conversion_rates=self.config.conversion_rates_to_reference,
                            account_country_map=self.config.account_country_map,
                        )
                        if rec is not None:
                            yield rec
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if stop_event is not None and stop_event.is_set():
                    return
                if on_reconnect is not None:
                    on_reconnect(exc, attempt)
                await asyncio.sleep(self._compute_backoff(attempt))
                attempt += 1
