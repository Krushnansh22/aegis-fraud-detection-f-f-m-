"""Local and k-hop neighbour aggregation features for the Elliptic graph."""
from __future__ import annotations

import numpy as np
import pandas as pd

try:  # scipy ships with scikit-learn, but keep a graceful fallback
    from scipy import sparse
except ImportError:  # pragma: no cover
    sparse = None


def _feature_columns(df: pd.DataFrame) -> list[str]:
    excluded = {"tx_id", "time_step", "class", "label"}
    return [c for c in df.columns if c not in excluded and pd.api.types.is_numeric_dtype(df[c])]


def _build_adjacency(edges: pd.DataFrame, node_index: dict[str, int]) -> tuple[object, object] | None:
    if sparse is None or edges.empty:
        return None
    src = edges["source"].map(node_index)
    dst = edges["target"].map(node_index)
    valid = src.notna() & dst.notna()
    if not valid.any():
        return None
    s = src[valid].astype(int).to_numpy()
    d = dst[valid].astype(int).to_numpy()
    n = len(node_index)
    out_adj = sparse.csr_matrix(
        (np.ones(len(s), dtype=np.float32), (s, d)), shape=(n, n)
    )
    in_adj = sparse.csr_matrix(
        (np.ones(len(s), dtype=np.float32), (d, s)), shape=(n, n)
    )
    return out_adj, in_adj


def add_elliptic_graph_features(
    df: pd.DataFrame,
    edges: pd.DataFrame | None = None,
    *,
    max_hop: int = 2,
) -> tuple[pd.DataFrame, list[str], list[str]]:
    """Add local neighbour aggregates up to ``max_hop`` hops.

    Node feature vectors are aggregated over 1-hop and 2-hop neighbours using
    row-normalised adjacency. Only features present in the input frame and the
    supplied edge list are used; labels are never read, so features are safe to
    compute point-in-time.
    """
    if max_hop not in (1, 2):
        raise ValueError("max_hop must be 1 or 2")
    out = df.reset_index(drop=True).copy()
    feature_cols = _feature_columns(out)
    if not feature_cols:
        return out, [], ["label"]

    x = out[feature_cols].to_numpy(dtype=np.float32)
    x = np.nan_to_num(x, nan=0.0, posinf=0.0, neginf=0.0)
    x_norm = np.clip(x, -10.0, 10.0)

    # Degree signals from the edge list (even without scipy).
    out_deg = np.zeros(len(out), dtype=np.float32)
    in_deg = np.zeros(len(out), dtype=np.float32)
    two_hop_out = np.zeros(len(out), dtype=np.float32)
    two_hop_in = np.zeros(len(out), dtype=np.float32)

    if edges is not None and not edges.empty:
        node_index = {str(tx): i for i, tx in enumerate(out["tx_id"].astype(str))}
        valid_edges = edges[
            edges["source"].astype(str).isin(node_index)
            & edges["target"].astype(str).isin(node_index)
        ].drop_duplicates()
        if not valid_edges.empty:
            s = valid_edges["source"].astype(str).map(node_index).to_numpy(dtype=np.int64)
            d = valid_edges["target"].astype(str).map(node_index).to_numpy(dtype=np.int64)
            out_deg = np.bincount(s, minlength=len(out)).astype(np.float32)
            in_deg = np.bincount(d, minlength=len(out)).astype(np.float32)
            if sparse is not None:
                adj = _build_adjacency(valid_edges, node_index)
                if adj is not None:
                    out_adj, in_adj = adj
                    # Two-hop degree counts via sparse matrix multiplication
                    hop2_out = out_adj @ out_adj
                    hop2_in = in_adj @ in_adj
                    two_hop_out = np.asarray(hop2_out.sum(axis=1)).ravel().astype(np.float32)
                    two_hop_in = np.asarray(hop2_in.sum(axis=1)).ravel().astype(np.float32)

    out["elliptic_out_degree"] = out_deg
    out["elliptic_in_degree"] = in_deg
    out["elliptic_total_degree"] = out_deg + in_deg
    out["elliptic_degree_ratio"] = (out_deg + 1.0) / (in_deg + 1.0)
    out["elliptic_two_hop_out"] = two_hop_out
    out["elliptic_two_hop_in"] = two_hop_in

    new_cols = [
        "elliptic_out_degree",
        "elliptic_in_degree",
        "elliptic_total_degree",
        "elliptic_degree_ratio",
        "elliptic_two_hop_out",
        "elliptic_two_hop_in",
    ]

    if sparse is not None and edges is not None and not edges.empty:
        node_index = {str(tx): i for i, tx in enumerate(out["tx_id"].astype(str))}
        adj = _build_adjacency(edges, node_index)
        if adj is not None:
            out_adj, in_adj = adj
            # Row-normalise adjacency (drop zero rows)
            for hop in range(1, max_hop + 1):
                if hop == 1:
                    agg_out = _row_normalised_mul(out_adj, x_norm)
                    agg_in = _row_normalised_mul(in_adj, x_norm)
                    agg_both = _row_normalised_mul(out_adj + in_adj, x_norm)
                else:
                    out2 = out_adj @ out_adj
                    in2 = in_adj @ in_adj
                    both2 = out2 + in2
                    agg_out = _row_normalised_mul(out2, x_norm)
                    agg_in = _row_normalised_mul(in2, x_norm)
                    agg_both = _row_normalised_mul(both2, x_norm)

                # Keep feature dimensionality compact by aggregating summary
                # statistics of the neighbour feature vector per hop.
                for prefix, agg in (("out", agg_out), ("in", agg_in), ("all", agg_both)):
                    mean_feat = agg.mean(axis=1)
                    std_feat = np.sqrt(np.maximum(((agg - agg.mean(axis=1, keepdims=True)) ** 2).mean(axis=1), 0.0))
                    out[f"elliptic_hop{hop}_{prefix}_mean"] = mean_feat.astype(np.float32)
                    out[f"elliptic_hop{hop}_{prefix}_std"] = std_feat.astype(np.float32)
                    new_cols.extend(
                        [f"elliptic_hop{hop}_{prefix}_mean", f"elliptic_hop{hop}_{prefix}_std"]
                    )
    else:
        for hop in range(1, max_hop + 1):
            for prefix in ("out", "in", "all"):
                out[f"elliptic_hop{hop}_{prefix}_mean"] = np.zeros(len(out), dtype=np.float32)
                out[f"elliptic_hop{hop}_{prefix}_std"] = np.zeros(len(out), dtype=np.float32)
                new_cols.extend(
                    [f"elliptic_hop{hop}_{prefix}_mean", f"elliptic_hop{hop}_{prefix}_std"]
                )

    if "label" in out.columns:
        out["elliptic_is_unknown"] = (pd.to_numeric(out["label"], errors="coerce") < 0).astype(np.float32)
    else:
        out["elliptic_is_unknown"] = np.ones(len(out), dtype=np.float32)
    new_cols.append("elliptic_is_unknown")

    num_cols = [*feature_cols, "time_step", *new_cols]
    cat_cols = ["class"]
    return out, num_cols, cat_cols


def _row_normalised_mul(adj, x: np.ndarray) -> np.ndarray:
    row_sum = np.asarray(adj.sum(axis=1)).ravel()
    inv = np.where(row_sum > 0, 1.0 / np.maximum(row_sum, 1.0), 0.0).astype(np.float32)
    return (adj @ x) * inv[:, None]


def label_distribution(df: pd.DataFrame) -> dict[str, int]:
    """Return counts of licit/illicit/unknown nodes for reporting."""
    labels = df["label"] if "label" in df.columns else pd.Series(dtype="int8")
    return {
        "licit": int((labels == 0).sum()),
        "illicit": int((labels == 1).sum()),
        "unknown": int((labels == -1).sum()),
    }
