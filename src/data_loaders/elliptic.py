"""Loader for the Elliptic Bitcoin transaction graph dataset.

The loader combines the node feature table, class labels and directed edge list,
preserves unknown-labelled nodes, and provides a strict temporal split on
``time_step``.
"""
from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd

from src.utils.logging_utils import get_logger

logger = get_logger("aegis.data_loaders.elliptic")

FEATURES_FILE = "elliptic_txs_features.csv"
CLASSES_FILE = "elliptic_txs_classes.csv"
EDGES_FILE = "elliptic_txs_edgelist.csv"


def _find_file(raw_dir: Path, name: str) -> Path:
    direct = raw_dir / name
    if direct.is_file():
        return direct
    matches = list(raw_dir.rglob(name))
    if not matches:
        raise FileNotFoundError(f"Elliptic file '{name}' not found under {raw_dir}")
    return matches[0]


def load_elliptic_edgelist(raw_dir: Path = Path("data/raw/elliptic")) -> pd.DataFrame:
    """Load the directed transaction edge list as ``(source, target)`` string columns."""
    edge_path = _find_file(raw_dir, EDGES_FILE)
    df = pd.read_csv(edge_path, dtype=str)
    if df.shape[1] < 2:
        raise ValueError(f"Elliptic edge list must have two columns, found {df.shape[1]}")
    df = df.iloc[:, :2].copy()
    df.columns = ["source", "target"]
    df["source"] = df["source"].astype(str).str.strip()
    df["target"] = df["target"].astype(str).str.strip()
    return df[df["source"] != df["target"]].reset_index(drop=True)


def load_elliptic(
    raw_dir: Path = Path("data/raw/elliptic"),
    cache_dir: Path | None = Path("cache/elliptic"),
    *,
    validate: bool = True,
) -> pd.DataFrame:
    """Load the Elliptic node table with labels, preserving unknown-labelled nodes.

    Returns a frame with ``tx_id``, ``time_step``, numeric feature columns, the
    raw ``class`` string and an integer ``label`` (-1 unknown, 0 licit, 1 illicit).
    """
    cache_path = cache_dir / "elliptic_nodes.parquet" if cache_dir is not None else None
    if cache_path is not None and cache_path.is_file():
        return pd.read_parquet(cache_path)

    feat_path = _find_file(raw_dir, FEATURES_FILE)
    header = pd.read_csv(feat_path, nrows=0).columns.tolist()
    first_is_numeric = bool(header) and str(header[0]).strip().lstrip("-").replace(".", "", 1).isdigit()
    if first_is_numeric:
        # Headerless file: txId, time_step, f1..f165
        header = ["tx_id", "time_step"] + [f"f{i}" for i in range(1, len(header) - 1)]
        features = pd.read_csv(feat_path, header=None, names=header)
    else:
        features = pd.read_csv(feat_path)
        features.columns = [
            "tx_id" if i == 0 else "time_step" if i == 1 else str(c)
            for i, c in enumerate(features.columns)
        ]
    features["tx_id"] = features["tx_id"].astype(str).str.strip()
    features["time_step"] = pd.to_numeric(features["time_step"], errors="coerce").astype("int32")
    features = features[features["time_step"].notna()].reset_index(drop=True)

    classes_path = _find_file(raw_dir, CLASSES_FILE)
    classes = pd.read_csv(classes_path, dtype=str)
    if classes.shape[1] < 2:
        raise ValueError("Elliptic classes file must contain txId and class columns")
    classes = classes.iloc[:, :2].copy()
    classes.columns = ["tx_id", "class"]
    classes["tx_id"] = classes["tx_id"].astype(str).str.strip()
    classes["class"] = classes["class"].astype(str).str.strip().str.lower()
    class_to_label = {"1": 0, "licit": 0, "2": 1, "illicit": 1}
    classes["label"] = classes["class"].map(class_to_label).fillna(-1).astype("int8")

    merged = features.merge(classes[["tx_id", "class", "label"]], on="tx_id", how="left")
    merged["class"] = merged["class"].fillna("unknown")
    merged["label"] = merged["label"].fillna(-1).astype("int8")

    feature_cols = [c for c in merged.columns if c not in {"tx_id", "time_step", "class", "label"}]
    for col in feature_cols:
        merged[col] = pd.to_numeric(merged[col], errors="coerce").astype("float32")
    if validate:
        _validate_elliptic(merged)
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        merged.to_parquet(cache_path, index=False)
    logger.info(
        "Loaded Elliptic nodes=%d edges_file_present=%s",
        len(merged),
        _find_file(raw_dir, EDGES_FILE).is_file(),
    )
    return merged


def _validate_elliptic(df: pd.DataFrame) -> None:
    required = {"tx_id", "time_step", "label"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Elliptic frame missing required columns: {sorted(missing)}")
    if df["tx_id"].duplicated().any():
        raise ValueError("Elliptic frame contains duplicate tx_id values")
    if not set(df["label"].unique()).issubset({-1, 0, 1}):
        raise ValueError("Elliptic labels must be -1 (unknown), 0 (licit) or 1 (illicit)")
    if (df["time_step"] < 1).any():
        raise ValueError("Elliptic time_step must be positive")


class EllipticSplit(NamedTuple):
    train: pd.DataFrame
    val: pd.DataFrame
    test: pd.DataFrame


def split_elliptic_by_time(
    df: pd.DataFrame,
    *,
    train_max_step: int = 34,
    val_max_step: int = 42,
) -> EllipticSplit:
    """Strict temporal split on ``time_step`` (no future steps leak backwards).

    Nodes with unknown labels are kept in all partitions; callers filter for
    supervised training/evaluation using ``label >= 0``.
    """
    if not train_max_step < val_max_step:
        raise ValueError("train_max_step must be less than val_max_step")
    ordered = df.sort_values(["time_step", "tx_id"], kind="mergesort").reset_index(drop=True)
    train = ordered[ordered["time_step"] <= train_max_step].reset_index(drop=True)
    val = ordered[
        (ordered["time_step"] > train_max_step) & (ordered["time_step"] <= val_max_step)
    ].reset_index(drop=True)
    test = ordered[ordered["time_step"] > val_max_step].reset_index(drop=True)
    return EllipticSplit(train=train, val=val, test=test)


def elliptic_time_split_config(total_steps: int = 49) -> tuple[int, int]:
    """Return default (train_max_step, val_max_step) aligned to a 49-step range."""
    if total_steps <= 3:
        raise ValueError("total_steps must be greater than 3")
    train_max = max(1, int(round(total_steps * 0.70)))
    val_max = max(train_max + 1, int(round(total_steps * 0.86)))
    return train_max, min(val_max, total_steps - 1)
