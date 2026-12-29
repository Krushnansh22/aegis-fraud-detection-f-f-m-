"""Evaluation metrics, calibration, provenance, synthetic generators and validation studies."""
from __future__ import annotations

# --- evaluation/metrics.py ---
"""Account-level metrics for imbalanced AML evaluation.

Design rules:

* Higher score always means "more risky".
* Every bootstrap resamples **accounts**, never individual transactions, so
  repeated activity from one account cannot pretend to be extra evidence.
* Prevalence-adjusted precision is computed analytically from the measured
  TPR/FPR. It is an extrapolation, not a re-labelled dataset, and the report
  says so.
* Test labels are never passed to any threshold-selection helper in this
  module. ``select_threshold_for_fpr`` is explicitly documented as a
  validation-window function.
"""

import math
from typing import Mapping, Sequence

import numpy as np
from sklearn.metrics import average_precision_score as _sklearn_average_precision
from sklearn.metrics import roc_curve


Number = int | float


def _ordered(y_true: Mapping[str, bool], scores: Mapping[str, Number]):
    """Return deterministic account order, labels and scores."""
    accounts = sorted(y_true)
    labels = np.asarray([1 if y_true[a] else 0 for a in accounts], dtype=int)
    values = np.asarray([float(scores[a]) for a in accounts], dtype=float)
    if not np.all(np.isfinite(values)):
        raise ValueError("scores contain NaN or infinite values")
    return accounts, labels, values


def confusion_counts(y_true: Mapping[str, bool], y_pred: Mapping[str, bool]) -> dict[str, int]:
    """TP/FP/TN/FN for two account-indexed boolean maps."""
    tp = fp = tn = fn = 0
    for account, truth in y_true.items():
        flagged = bool(y_pred.get(account, False))
        if truth and flagged:
            tp += 1
        elif truth and not flagged:
            fn += 1
        elif not truth and flagged:
            fp += 1
        else:
            tn += 1
    return {"TP": tp, "FP": fp, "TN": tn, "FN": fn}


def binary_metrics(y_true: Mapping[str, bool], y_pred: Mapping[str, bool]) -> dict:
    """Thresholded metrics. Missing predictions count as 'not flagged'."""
    counts = confusion_counts(y_true, y_pred)
    tp, fp, tn, fn = counts["TP"], counts["FP"], counts["TN"], counts["FN"]
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    fnr = fn / (tp + fn) if (tp + fn) else 0.0
    accuracy = (tp + tn) / len(y_true) if y_true else 0.0
    return {
        **counts,
        "Precision": round(precision, 6),
        "Recall": round(recall, 6),
        "F1": round(f1, 6),
        "FPR": round(fpr, 6),
        "FNR": round(fnr, 6),
        "Accuracy": round(accuracy, 6),
        "Alerts": tp + fp,
    }


def compute_metrics(
    y_true: Mapping[str, bool],
    y_pred: Mapping[str, bool],
    scores: Mapping[str, Number] | None = None,
) -> dict:
    """Backward-compatible headline metrics used by the B7 report."""
    metrics = binary_metrics(y_true, y_pred)
    pr_auc = None
    if scores is not None and y_true:
        labels = np.asarray([1 if y_true[a] else 0 for a in y_true])
        if 0 < labels.sum() < len(labels):
            ranking = np.asarray([scores[a] for a in y_true], dtype=float)
            pr_auc = float(_sklearn_average_precision(labels, ranking))
    metrics["Precision"] = round(metrics["Precision"], 4)
    metrics["Recall"] = round(metrics["Recall"], 4)
    metrics["F1"] = round(metrics["F1"], 4)
    metrics["PR_AUC"] = None if pr_auc is None else round(pr_auc, 4)
    metrics["FPR"] = round(metrics["FPR"], 4)
    metrics["FNR"] = round(metrics["FNR"], 4)
    metrics["Accuracy"] = round(metrics["Accuracy"], 4)
    return metrics


def average_precision(y_true: Mapping[str, bool], scores: Mapping[str, Number]) -> float | None:
    """Area under the precision-recall curve at the cohort's own prevalence."""
    _, labels, values = _ordered(y_true, scores)
    if labels.sum() == 0 or labels.sum() == len(labels):
        return None
    return float(_sklearn_average_precision(labels, values))


def precision_at_k(
    y_true: Mapping[str, bool],
    scores: Mapping[str, Number],
    k: int,
) -> float:
    """Fraction of the top-k ranked accounts that are truly mules."""
    if k <= 0:
        return 0.0
    ranked = sorted(
        y_true, key=lambda account: (-float(scores[account]), str(account))
    )[:k]
    if not ranked:
        return 0.0
    return sum(1 for account in ranked if y_true[account]) / len(ranked)


def recall_at_k(
    y_true: Mapping[str, bool],
    scores: Mapping[str, Number],
    k: int,
) -> float:
    """Fraction of all mules captured by the top-k ranked accounts."""
    positives = sum(1 for value in y_true.values() if value)
    if positives == 0 or k <= 0:
        return 0.0
    ranked = sorted(
        y_true, key=lambda account: (-float(scores[account]), str(account))
    )[:k]
    return sum(1 for account in ranked if y_true[account]) / positives


def _ranked_curve(
    y_true: Mapping[str, bool],
    scores: Mapping[str, Number],
) -> tuple[list[str], np.ndarray, np.ndarray, np.ndarray]:
    """Accounts ranked by score, with cumulative TP and precision/recall."""
    accounts = sorted(y_true, key=lambda account: (-float(scores[account]), str(account)))
    labels = np.asarray([1 if y_true[a] else 0 for a in accounts], dtype=int)
    cumulative_tp = np.cumsum(labels)
    positions = np.arange(1, len(accounts) + 1)
    precision = cumulative_tp / positions
    positives = int(labels.sum())
    recall = cumulative_tp / positives if positives else np.zeros_like(positions, dtype=float)
    return accounts, labels, precision, recall


def precision_at_recall(
    y_true: Mapping[str, bool],
    scores: Mapping[str, Number],
    target_recall: float,
) -> dict:
    """Precision and alert count when the ranking first reaches ``target_recall``.

    This is a descriptive point on the test PR curve. It is not an operating
    point selected on validation, and the threshold is not applied to serving.
    """
    if not 0.0 < target_recall <= 1.0:
        raise ValueError("target_recall must be in (0, 1]")
    accounts, labels, precision, recall = _ranked_curve(y_true, scores)
    positives = int(labels.sum())
    if positives == 0:
        return {
            "target_recall": target_recall,
            "achieved_recall": None,
            "precision": None,
            "alerts": 0,
            "tp": 0,
            "fp": 0,
            "precision_wilson_95": (None, None),
        }
    hit = np.flatnonzero(recall >= target_recall - 1e-12)
    if hit.size == 0:
        return {
            "target_recall": target_recall,
            "achieved_recall": None,
            "precision": None,
            "alerts": 0,
            "tp": 0,
            "fp": 0,
            "precision_wilson_95": (None, None),
        }
    k = int(hit[0]) + 1
    tp = int(labels[:k].sum())
    fp = k - tp
    low, high = wilson_interval(tp, k)
    return {
        "target_recall": target_recall,
        "achieved_recall": round(float(recall[k - 1]), 6),
        "precision": round(float(precision[k - 1]), 6),
        "alerts": k,
        "tp": tp,
        "fp": fp,
        "precision_wilson_95": (round(low, 6), round(high, 6)),
    }


def recall_at_precision(
    y_true: Mapping[str, bool],
    scores: Mapping[str, Number],
    target_precision: float,
) -> dict:
    """Maximum recall among prefixes whose precision is at least the target.

    Descriptive test-set summary; the prefix is chosen on the test ranking and
    is not a validation-selected operating point.
    """
    if not 0.0 < target_precision <= 1.0:
        raise ValueError("target_precision must be in (0, 1]")
    accounts, labels, precision, recall = _ranked_curve(y_true, scores)
    positives = int(labels.sum())
    feasible = np.flatnonzero(precision >= target_precision - 1e-12)
    if positives == 0 or feasible.size == 0:
        return {
            "target_precision": target_precision,
            "achieved_precision": None,
            "recall": None,
            "alerts": 0,
            "tp": 0,
            "fp": 0,
            "recall_wilson_95": (None, None),
        }
    # Highest recall among feasible prefixes; ties resolved by the smaller queue.
    best_recall = float(np.max(recall[feasible]))
    candidates = feasible[np.isclose(recall[feasible], best_recall, atol=1e-12)]
    k = int(candidates[0]) + 1
    tp = int(labels[:k].sum())
    fp = k - tp
    low, high = wilson_interval(tp, positives)
    return {
        "target_precision": target_precision,
        "achieved_precision": round(float(precision[k - 1]), 6),
        "recall": round(best_recall, 6),
        "alerts": k,
        "tp": tp,
        "fp": fp,
        "recall_wilson_95": (round(low, 6), round(high, 6)),
    }


def alert_budget_metrics(
    y_true: Mapping[str, bool],
    scores: Mapping[str, Number],
    budget: float,
) -> dict:
    """Metrics when the queue is the top ``budget`` fraction of accounts.

    This is a prevalence-matched budget: at a 5% budget on a 5%-prevalence
    cohort, a random ranker would fill the queue with roughly one mule per
    twenty alerts. Reporting precision without the queue size hides that.
    """
    if not 0.0 < budget <= 1.0:
        raise ValueError("budget must be in (0, 1]")
    accounts, labels, precision, recall = _ranked_curve(y_true, scores)
    n = len(accounts)
    positives = int(labels.sum())
    k = max(1, int(np.ceil(budget * n)))
    tp = int(labels[:k].sum())
    fp = k - tp
    precision_low, precision_high = wilson_interval(tp, k)
    recall_low, recall_high = wilson_interval(tp, positives) if positives else (0.0, 0.0)
    return {
        "budget": budget,
        "alerts": k,
        "tp": tp,
        "fp": fp,
        "precision": round(float(precision[k - 1]), 6),
        "precision_wilson_95": (round(precision_low, 6), round(precision_high, 6)),
        "recall": round(float(recall[k - 1]), 6) if positives else 0.0,
        "recall_wilson_95": (round(recall_low, 6), round(recall_high, 6)),
        "expected_precision_at_matched_prevalence": budget,
    }



def tpr_fpr_at_threshold(
    y_true: Mapping[str, bool],
    scores: Mapping[str, Number],
    threshold: float,
) -> tuple[float, float, int]:
    """TPR, FPR and alert count when ``score >= threshold`` is an alert."""
    _, labels, values = _ordered(y_true, scores)
    alerts = values >= threshold
    positives = int(labels.sum())
    negatives = int(len(labels) - positives)
    tp = int(np.sum(alerts & (labels == 1)))
    fp = int(np.sum(alerts & (labels == 0)))
    tpr = tp / positives if positives else 0.0
    fpr = fp / negatives if negatives else 0.0
    return tpr, fpr, int(alerts.sum())


def select_threshold_for_fpr(
    y_true: Mapping[str, bool],
    scores: Mapping[str, Number],
    target_fpr: float,
) -> float:
    """Pick the lowest score threshold whose FPR is at or below ``target_fpr``.

    Call this on the **validation window only**. The returned threshold is then
    frozen and applied to the test window once.
    """
    if not 0.0 <= target_fpr <= 1.0:
        raise ValueError("target_fpr must be in [0, 1]")
    _, labels, values = _ordered(y_true, scores)
    positives = int(labels.sum())
    negatives = int(len(labels) - positives)
    if positives == 0 or negatives == 0:
        return float("inf")

    # np.inf is the "never alert" threshold and is always feasible.
    candidates = np.concatenate(([np.inf], np.unique(values)))
    feasible: list[float] = []
    for threshold in np.sort(candidates):
        alerts = values >= threshold
        fp = int(np.sum(alerts & (labels == 0)))
        if (fp / negatives) <= target_fpr + 1e-12:
            feasible.append(float(threshold))
    if not feasible:
        return float("inf")
    # Lowest threshold = highest recall among feasible operating points.
    return min(feasible)


def recall_at_fpr(
    y_val: Mapping[str, bool],
    s_val: Mapping[str, Number],
    y_test: Mapping[str, bool],
    s_test: Mapping[str, Number],
    target_fpr: float,
) -> dict:
    """Select a threshold on validation, then measure it once on test."""
    threshold = select_threshold_for_fpr(y_val, s_val, target_fpr)
    val_tpr, val_fpr, val_alerts = tpr_fpr_at_threshold(y_val, s_val, threshold)
    test_tpr, test_fpr, test_alerts = tpr_fpr_at_threshold(y_test, s_test, threshold)
    return {
        "target_fpr": target_fpr,
        "threshold": None if math.isinf(threshold) else float(threshold),
        "validation_tpr": round(val_tpr, 6),
        "validation_fpr": round(val_fpr, 6),
        "validation_alerts": val_alerts,
        "test_recall": round(test_tpr, 6),
        "test_fpr": round(test_fpr, 6),
        "test_alerts": test_alerts,
        "selected_on": "validation",
    }


def prevalence_adjusted_precision(tpr: float, fpr: float, prevalence: float) -> float | None:
    """PPV implied by a fixed TPR/FPR at a chosen deployment prevalence.

    ``PPV = pi*TPR / (pi*TPR + (1-pi)*FPR)``. Returns ``None`` when the
    operating point produces no alerts at all.
    """
    if not 0.0 <= prevalence <= 1.0:
        raise ValueError("prevalence must be in [0, 1]")
    numerator = prevalence * tpr
    denominator = numerator + (1.0 - prevalence) * fpr
    if denominator <= 0.0:
        return None
    return numerator / denominator


def alert_to_case_ratio(ppv: float | None) -> float | None:
    """Alerts raised per true case (1 / PPV). ``None`` if PPV is zero."""
    if ppv is None or ppv <= 0.0:
        return None
    return 1.0 / ppv


def prevalence_adjusted_average_precision(
    y_true: Mapping[str, bool],
    scores: Mapping[str, Number],
    prevalence: float,
) -> float | None:
    """Area under the prevalence-adjusted precision-recall curve.

    The ROC operating points are measured on the supplied accounts. Each
    point's precision is recomputed at ``prevalence``; the area is the
    step-wise average precision over increasing recall. This is an analytic
    re-weighting of the same ranking, not a new sample.
    """
    _, labels, values = _ordered(y_true, scores)
    if labels.sum() == 0 or labels.sum() == len(labels):
        return None
    fpr, tpr, _ = roc_curve(labels, values, drop_intermediate=False)
    with np.errstate(divide="ignore", invalid="ignore"):
        numerator = prevalence * tpr
        denominator = numerator + (1.0 - prevalence) * fpr
        precision = np.where(denominator > 0.0, numerator / denominator, 1.0)
    # roc_curve starts at (0, 0); no recall increment there, so omit index 0.
    return float(np.sum(np.diff(tpr) * precision[1:]))


def wilson_interval(successes: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """95% Wilson score interval for a proportion."""
    if n <= 0:
        return (0.0, 0.0)
    p = successes / n
    denominator = 1.0 + z * z / n
    centre = (p + z * z / (2.0 * n)) / denominator
    margin = z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n) / denominator
    return (max(0.0, centre - margin), min(1.0, centre + margin))


def _percentile_interval(values: list[float]) -> tuple[float | None, float | None]:
    if not values:
        return (None, None)
    return (
        round(float(np.percentile(values, 2.5)), 6),
        round(float(np.percentile(values, 97.5)), 6),
    )


def bootstrap_intervals(
    y_true: Mapping[str, bool],
    scores: Mapping[str, Number],
    *,
    preds: Mapping[str, bool] | None = None,
    threshold: float | None = None,
    prevalence: float | None = None,
    prevalences: Sequence[float] | None = None,
    iterations: int = 1000,
    seed: int = 20260101,
) -> dict:
    """Percentile bootstrap CIs over accounts.

    Returns intervals for the metrics that can be computed from the supplied
    inputs. When a threshold and one or more prevalences are given it also
    returns the analytic PPV and alerts-per-case at each prevalence.
    """
    accounts, labels, values = _ordered(y_true, scores)
    n = len(accounts)
    pred_values = (
        np.asarray([1 if preds.get(a, False) else 0 for a in accounts], dtype=int)
        if preds is not None
        else None
    )
    prevalence_list: list[float] = []
    if prevalences is not None:
        prevalence_list.extend(float(p) for p in prevalences)
    elif prevalence is not None:
        prevalence_list.append(float(prevalence))
    rng = np.random.default_rng(seed)
    samples: dict[str, list[float]] = {
        "AP": [],
        "Precision": [],
        "Recall": [],
        "F1": [],
        "FPR": [],
    }
    for pi in prevalence_list:
        samples[f"PPV@{pi}"] = []
        samples[f"AlertsPerCase@{pi}"] = []

    for _ in range(iterations):
        idx = rng.integers(0, n, n)
        yb = labels[idx]
        if yb.sum() == 0 or yb.sum() == len(yb):
            continue
        sb = values[idx]
        samples["AP"].append(float(_sklearn_average_precision(yb, sb)))

        if pred_values is not None:
            pb = pred_values[idx]
            tp = int(np.sum((yb == 1) & (pb == 1)))
            fp = int(np.sum((yb == 0) & (pb == 1)))
            fn = int(np.sum((yb == 1) & (pb == 0)))
            tn = int(np.sum((yb == 0) & (pb == 0)))
            samples["Precision"].append(tp / (tp + fp) if (tp + fp) else 0.0)
            samples["Recall"].append(tp / (tp + fn) if (tp + fn) else 0.0)
            precision = tp / (tp + fp) if (tp + fp) else 0.0
            recall = tp / (tp + fn) if (tp + fn) else 0.0
            samples["F1"].append(
                2 * precision * recall / (precision + recall)
                if (precision + recall)
                else 0.0
            )
            samples["FPR"].append(fp / (fp + tn) if (fp + tn) else 0.0)

        if prevalence_list:
            if pred_values is not None:
                pb = pred_values[idx]
                positives = int(yb.sum())
                negatives = int(len(yb) - positives)
                tp = int(np.sum((yb == 1) & (pb == 1)))
                fp = int(np.sum((yb == 0) & (pb == 1)))
            elif threshold is not None:
                alerts = sb >= threshold
                positives = int(yb.sum())
                negatives = int(len(yb) - positives)
                tp = int(np.sum(alerts & (yb == 1)))
                fp = int(np.sum(alerts & (yb == 0)))
            else:
                tp = fp = positives = negatives = 0
            if positives and negatives:
                tpr = tp / positives
                fpr = fp / negatives
                for pi in prevalence_list:
                    ppv = prevalence_adjusted_precision(tpr, fpr, pi)
                    if ppv is not None:
                        samples[f"PPV@{pi}"].append(ppv)
                        samples[f"AlertsPerCase@{pi}"].append(1.0 / ppv if ppv > 0 else 0.0)

    out: dict[str, tuple[float | None, float | None]] = {}
    for metric, values_list in samples.items():
        if values_list:
            out[metric] = _percentile_interval(values_list)
    return out


def paired_bootstrap_difference(
    y_true: Mapping[str, bool],
    scores_a: Mapping[str, Number],
    scores_b: Mapping[str, Number],
    *,
    metric: str = "AP",
    threshold: float | None = None,
    threshold_a: float | None = None,
    threshold_b: float | None = None,
    iterations: int = 2000,
    seed: int = 20260101,
) -> dict:
    """Paired bootstrap for ``A - B`` on the same resampled accounts.

    ``metric`` is ``"AP"`` or ``"recall"``. For ``"recall"`` either a common
    ``threshold`` or method-specific ``threshold_a``/``threshold_b`` must be
    supplied. Method-specific thresholds are the normal case when each method's
    operating point was selected separately on validation.
    """
    accounts, labels, values_a = _ordered(y_true, scores_a)
    _, _, values_b = _ordered(y_true, scores_b)
    n = len(accounts)

    def _metric(yb: np.ndarray, sa: np.ndarray, sb: np.ndarray, which: str) -> float | None:
        if yb.sum() == 0 or yb.sum() == len(yb):
            return None
        if which == "AP":
            return float(_sklearn_average_precision(yb, sa) - _sklearn_average_precision(yb, sb))
        if which == "recall":
            ta_threshold = threshold if threshold_a is None else threshold_a
            tb_threshold = threshold if threshold_b is None else threshold_b
            if ta_threshold is None or tb_threshold is None:
                raise ValueError("threshold or threshold_a/threshold_b is required for recall")
            ta = int(np.sum((sa >= ta_threshold) & (yb == 1)))
            tb = int(np.sum((sb >= tb_threshold) & (yb == 1)))
            positives = int(yb.sum())
            return (ta - tb) / positives if positives else None
        raise ValueError(f"unknown metric: {which}")

    observed = _metric(labels, values_a, values_b, metric)
    rng = np.random.default_rng(seed)
    differences: list[float] = []
    for _ in range(iterations):
        idx = rng.integers(0, n, n)
        value = _metric(labels[idx], values_a[idx], values_b[idx], metric)
        if value is not None:
            differences.append(value)

    if not differences or observed is None:
        return {
            "metric": metric,
            "observed_difference": None,
            "ci": (None, None),
            "p_value": None,
            "iterations": iterations,
            "seed": seed,
        }

    diffs = np.asarray(differences)
    p_value = 2.0 * min(float(np.mean(diffs <= 0.0)), float(np.mean(diffs >= 0.0)))
    p_value = min(1.0, p_value)
    return {
        "metric": metric,
        "observed_difference": round(float(observed), 6),
        "ci": _percentile_interval(differences),
        "p_value": round(p_value, 6),
        "iterations": iterations,
        "seed": seed,
        "a_better_fraction": round(float(np.mean(diffs > 0.0)), 6),
    }


def paired_recall_difference(
    y_true: Mapping[str, bool],
    pred_a: Mapping[str, bool],
    pred_b: Mapping[str, bool],
    *,
    iterations: int = 2000,
    seed: int = 20260101,
) -> dict:
    """Paired bootstrap for the recall difference between two frozen decisions.

    This resamples the decisions that were actually reported, so it answers
    "given these two alert queues, is A's coverage different from B's?" without
    re-applying a threshold that may not match the queue after ties.
    """
    accounts = sorted(y_true)
    labels = np.asarray([1 if y_true[a] else 0 for a in accounts], dtype=int)
    pa = np.asarray([1 if pred_a.get(a, False) else 0 for a in accounts], dtype=int)
    pb = np.asarray([1 if pred_b.get(a, False) else 0 for a in accounts], dtype=int)

    def _diff(idx: np.ndarray) -> float | None:
        yb = labels[idx]
        positives = int(yb.sum())
        if positives == 0:
            return None
        ta = int(np.sum((pa[idx] == 1) & (yb == 1)))
        tb = int(np.sum((pb[idx] == 1) & (yb == 1)))
        return (ta - tb) / positives

    observed = _diff(np.arange(len(accounts)))
    rng = np.random.default_rng(seed)
    differences: list[float] = []
    for _ in range(iterations):
        value = _diff(rng.integers(0, len(accounts), len(accounts)))
        if value is not None:
            differences.append(value)
    if observed is None or not differences:
        return {
            "metric": "recall",
            "observed_difference": None,
            "ci": (None, None),
            "p_value": None,
            "iterations": iterations,
            "seed": seed,
        }
    diffs = np.asarray(differences)
    p_value = 2.0 * min(float(np.mean(diffs <= 0.0)), float(np.mean(diffs >= 0.0)))
    return {
        "metric": "recall",
        "observed_difference": round(float(observed), 6),
        "ci": _percentile_interval(differences),
        "p_value": round(min(1.0, p_value), 6),
        "iterations": iterations,
        "seed": seed,
        "a_better_fraction": round(float(np.mean(diffs > 0.0)), 6),
    }


def mcnemar_test(
    y_true: Mapping[str, bool],
    pred_a: Mapping[str, bool],
    pred_b: Mapping[str, bool],
) -> dict:
    """Exact two-sided McNemar test on paired account-level decisions."""
    b = c = 0  # b: A correct/B wrong; c: A wrong/B correct
    for account, truth in y_true.items():
        a = bool(pred_a.get(account, False))
        bb = bool(pred_b.get(account, False))
        if a == truth and bb != truth:
            b += 1
        elif a != truth and bb == truth:
            c += 1
    n = b + c
    if n == 0:
        return {
            "b": b,
            "c": c,
            "statistic": 0.0,
            "p_value": 1.0,
            "method": "exact_binomial",
        }
    # Exact two-sided binomial test against p=0.5.
    tail = sum(math.comb(n, k) for k in range(0, min(b, c) + 1)) / (2.0**n)
    p_value = min(1.0, 2.0 * tail)
    return {
        "b": b,
        "c": c,
        "statistic": float(abs(b - c)),
        "p_value": round(p_value, 6),
        "method": "exact_binomial",
    }

# --- evaluation/calibration.py ---
"""Validation-window calibration and operating-point selection.

The test window is never an input to any function in this module. A calibrator
is fitted on validation scores, a threshold is selected on validation scores,
and only then is the frozen operating point applied to test.
"""

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import KFold

from ml.evaluation import prevalence_adjusted_precision, wilson_interval


def _as_arrays(
    scores: Sequence[float] | Mapping[str, float] | np.ndarray,
    labels: Sequence[int] | Mapping[str, bool] | np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    if isinstance(scores, Mapping):
        keys = sorted(scores)
        s = np.asarray([float(scores[k]) for k in keys], dtype=float)
        if isinstance(labels, Mapping):
            y = np.asarray([1 if labels[k] else 0 for k in keys], dtype=int)
        else:
            y = np.asarray(labels, dtype=int)
    else:
        s = np.asarray(scores, dtype=float).reshape(-1)
        y = np.asarray(labels, dtype=int).reshape(-1)
    if s.shape != y.shape:
        raise ValueError("scores and labels must have the same length")
    if s.size == 0:
        raise ValueError("cannot calibrate on an empty sample")
    if not np.all(np.isfinite(s)):
        raise ValueError("scores contain NaN or infinite values")
    return s, y


def _brier(y: np.ndarray, p: np.ndarray) -> float:
    return float(np.mean((p - y) ** 2))


@dataclass
class ScoreCalibrator:
    """A fitted, serialisable score-to-probability map."""

    method: str
    model: Any = None
    constant: float | None = None
    mean: float = 0.0
    scale: float = 1.0
    diagnostics: dict[str, Any] = field(default_factory=dict)

    def predict(self, scores: Sequence[float] | Mapping[str, float] | np.ndarray) -> np.ndarray:
        if isinstance(scores, Mapping):
            s = np.asarray([float(scores[k]) for k in sorted(scores)], dtype=float)
        else:
            s = np.asarray(scores, dtype=float).reshape(-1)
        if self.method == "constant":
            return np.full(s.shape, float(self.constant or 0.0), dtype=float)
        if self.method == "identity":
            return np.clip(s, 0.0, 1.0)
        if self.method == "platt":
            z = (s - self.mean) / self.scale
            return self.model.predict_proba(z.reshape(-1, 1))[:, 1]
        if self.method == "isotonic":
            return np.clip(self.model.predict(s), 0.0, 1.0)
        raise ValueError(f"unknown calibration method: {self.method}")

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "method": self.method,
            "mean": float(self.mean),
            "scale": float(self.scale),
            "constant": None if self.constant is None else float(self.constant),
            "diagnostics": self.diagnostics,
        }
        if self.method == "platt":
            payload["coefficient"] = float(self.model.coef_[0][0])
            payload["intercept"] = float(self.model.intercept_[0])
        elif self.method == "isotonic":
            payload["x_thresholds"] = [float(v) for v in self.model.X_thresholds_]
            payload["y_thresholds"] = [float(v) for v in self.model.y_thresholds_]
        return payload


def _fit_platt(s: np.ndarray, y: np.ndarray, seed: int) -> ScoreCalibrator:
    mean = float(np.mean(s))
    scale = float(np.std(s))
    if scale <= 0.0:
        return ScoreCalibrator("constant", constant=float(np.mean(y)))
    model = LogisticRegression(solver="lbfgs", max_iter=2000, random_state=seed)
    model.fit(((s - mean) / scale).reshape(-1, 1), y)
    return ScoreCalibrator("platt", model=model, mean=mean, scale=scale)


def _fit_isotonic(s: np.ndarray, y: np.ndarray) -> ScoreCalibrator:
    if len(np.unique(s)) < 2:
        return ScoreCalibrator("constant", constant=float(np.mean(y)))
    model = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
    model.fit(s, y)
    return ScoreCalibrator("isotonic", model=model, mean=float(np.mean(s)), scale=float(np.std(s) or 1.0))


def _cross_validated_brier(
    s: np.ndarray,
    y: np.ndarray,
    method: str,
    seed: int,
    folds: int = 5,
) -> float | None:
    if len(np.unique(y)) < 2 or len(np.unique(s)) < 2:
        return None
    n_splits = min(folds, int(min(np.bincount(y))))
    if n_splits < 2:
        return None
    splitter = KFold(n_splits=n_splits, shuffle=True, random_state=seed)
    scores: list[float] = []
    for train_idx, valid_idx in splitter.split(s):
        s_train, y_train = s[train_idx], y[train_idx]
        s_valid, y_valid = s[valid_idx], y[valid_idx]
        if len(np.unique(y_train)) < 2:
            continue
        if method == "platt":
            calibrator = _fit_platt(s_train, y_train, seed)
        elif method == "isotonic":
            calibrator = _fit_isotonic(s_train, y_train)
        else:
            raise ValueError(method)
        scores.append(_brier(y_valid, calibrator.predict(s_valid)))
    return float(np.mean(scores)) if scores else None


def fit_calibrator(
    scores: Sequence[float] | Mapping[str, float] | np.ndarray,
    labels: Sequence[int] | Mapping[str, bool] | np.ndarray,
    *,
    method: str = "auto",
    seed: int = 20260101,
) -> ScoreCalibrator:
    """Fit Platt or isotonic calibration on the validation window.

    ``auto`` compares 5-fold cross-validated Brier scores on the validation
    window and picks the better method. Platt wins ties because it is smoother
    and less likely to overfit a small validation cohort.
    """
    s, y = _as_arrays(scores, labels)
    if len(np.unique(y)) < 2:
        calibrator = ScoreCalibrator("constant", constant=float(np.mean(y)))
        calibrator.diagnostics = {
            "reason": "validation sample contains a single class",
            "n": int(len(y)),
            "positive_rate": float(np.mean(y)),
        }
        return calibrator
    if len(np.unique(s)) < 2:
        calibrator = ScoreCalibrator("constant", constant=float(np.mean(y)))
        calibrator.diagnostics = {
            "reason": "validation scores are constant",
            "n": int(len(y)),
            "positive_rate": float(np.mean(y)),
        }
        return calibrator

    if method == "platt":
        chosen = _fit_platt(s, y, seed)
        chosen.diagnostics = {"selection": "forced_platt", "n": int(len(y))}
        return chosen
    if method == "isotonic":
        chosen = _fit_isotonic(s, y)
        chosen.diagnostics = {"selection": "forced_isotonic", "n": int(len(y))}
        return chosen
    if method != "auto":
        raise ValueError(f"unknown calibration method: {method}")

    brier_platt = _cross_validated_brier(s, y, "platt", seed)
    brier_isotonic = _cross_validated_brier(s, y, "isotonic", seed)
    if brier_platt is None and brier_isotonic is None:
        chosen = _fit_platt(s, y, seed)
        chosen.diagnostics = {"selection": "fallback_platt", "n": int(len(y))}
        return chosen
    if brier_isotonic is None:
        chosen = _fit_platt(s, y, seed)
        chosen.diagnostics = {
            "selection": "platt",
            "n": int(len(y)),
            "cv_brier_platt": brier_platt,
            "cv_brier_isotonic": None,
        }
        return chosen
    if brier_platt is None:
        chosen = _fit_isotonic(s, y)
        chosen.diagnostics = {
            "selection": "isotonic",
            "n": int(len(y)),
            "cv_brier_platt": None,
            "cv_brier_isotonic": brier_isotonic,
        }
        return chosen

    if brier_isotonic + 1e-4 < brier_platt:
        chosen = _fit_isotonic(s, y)
        selection = "isotonic"
    else:
        chosen = _fit_platt(s, y, seed)
        selection = "platt"
    chosen.diagnostics = {
        "selection": selection,
        "n": int(len(y)),
        "positive_rate": float(np.mean(y)),
        "cv_brier_platt": round(float(brier_platt), 8),
        "cv_brier_isotonic": round(float(brier_isotonic), 8),
    }
    return chosen


def select_operating_threshold(
    probabilities: Sequence[float] | np.ndarray,
    labels: Sequence[int] | np.ndarray,
    *,
    prevalence: float,
    alert_budget: float,
    cost_fp: float = 1.0,
    cost_fn: float = 25.0,
) -> dict:
    """Choose the validation threshold that minimises expected cost.

    The alert budget is a hard operational constraint expressed as a fraction
    of accounts (for example ``0.01`` = at most 10 alerts per 1,000 accounts).
    Expected cost is evaluated at the deployment prevalence, not the cohort
    prevalence, so a 25%-mule validation set does not silently assume that the
    bank sees 25% mules.

    This function is kept for threshold-sensitivity work. The primary operating
    point uses :func:`select_operating_point_by_budget`, because a probability
    threshold can collapse to "alert everyone" when a calibrated score has many
    ties at 1.0.
    """
    p = np.asarray(probabilities, dtype=float).reshape(-1)
    y = np.asarray(labels, dtype=int).reshape(-1)
    if p.shape != y.shape:
        raise ValueError("probabilities and labels must have the same length")
    if not 0.0 <= alert_budget <= 1.0:
        raise ValueError("alert_budget must be in [0, 1]")
    if not 0.0 <= prevalence <= 1.0:
        raise ValueError("prevalence must be in [0, 1]")

    positives = int(y.sum())
    negatives = int(len(y) - positives)
    candidates = np.unique(np.concatenate((p, [1.000001])))
    rows: list[dict[str, Any]] = []
    for threshold in candidates:
        alerts = p >= threshold
        alert_rate = float(np.mean(alerts))
        tp = int(np.sum(alerts & (y == 1)))
        fp = int(np.sum(alerts & (y == 0)))
        tpr = tp / positives if positives else 0.0
        fpr = fp / negatives if negatives else 0.0
        expected_cost = 1000.0 * (
            prevalence * (1.0 - tpr) * cost_fn + (1.0 - prevalence) * fpr * cost_fp
        )
        rows.append(
            {
                "threshold": float(threshold),
                "alert_rate": alert_rate,
                "tpr": tpr,
                "fpr": fpr,
                "expected_cost_per_1000": expected_cost,
                "feasible": alert_rate <= alert_budget + 1e-12,
            }
        )

    feasible = [row for row in rows if row["feasible"]]
    pool = feasible or rows
    best = min(
        pool,
        key=lambda row: (
            row["expected_cost_per_1000"],
            -row["tpr"],
            row["alert_rate"],
            -row["threshold"],
        ),
    )
    ppv = prevalence_adjusted_precision(best["tpr"], best["fpr"], prevalence)
    return {
        **best,
        "prevalence": prevalence,
        "alert_budget": alert_budget,
        "cost_fp": cost_fp,
        "cost_fn": cost_fn,
        "expected_alerts_per_1000": round(best["alert_rate"] * 1000.0, 3),
        "ppv_at_prevalence": None if ppv is None else round(ppv, 6),
        "selected_on": "validation",
        "feasible": bool(feasible),
    }


def top_k_predictions(
    scores: Mapping[str, float] | Sequence[float],
    k: int,
    accounts: Sequence[str] | None = None,
) -> dict[str, bool]:
    """Select exactly ``k`` accounts, breaking ties by account id.

    A bank alert queue has a fixed review capacity. Ranking by raw score and
    cutting the queue is more honest than a probability threshold that may
    select 25% of accounts because the calibrated score saturates.
    """
    if isinstance(scores, Mapping):
        if accounts is None:
            accounts = sorted(scores)
        ranked = sorted(accounts, key=lambda account: (-float(scores[account]), str(account)))
        selected = set(ranked[: max(0, int(k))])
        return {account: account in selected for account in accounts}
    values = np.asarray(scores, dtype=float).reshape(-1)
    if accounts is None:
        accounts = [str(i) for i in range(len(values))]
    mapping = {account: float(values[i]) for i, account in enumerate(accounts)}
    return top_k_predictions(mapping, k)


def select_operating_point_by_budget(
    scores: Mapping[str, float] | Sequence[float],
    labels: Sequence[int] | np.ndarray,
    *,
    prevalence: float,
    alert_budget: float,
    cost_fp: float = 1.0,
    cost_fn: float = 25.0,
    rate_grid: Sequence[float] | None = None,
) -> dict:
    """Choose a validation alert-queue size under the budget and cost matrix.

    The queue is ranked by the supplied score. The function evaluates candidate
    queue fractions, computes TPR/FPR at each, and picks the feasible fraction
    with the lowest expected cost at the deployment prevalence. The returned
    ``threshold`` is the score of the last selected validation account and is
    informational; test predictions use the same queue fraction so a tied score
    cannot silently expand the queue.
    """
    if isinstance(scores, Mapping):
        accounts = sorted(scores)
        s = np.asarray([float(scores[a]) for a in accounts], dtype=float)
        account_order = accounts
    else:
        s = np.asarray(scores, dtype=float).reshape(-1)
        account_order = [str(i) for i in range(len(s))]
    y = np.asarray(labels, dtype=int).reshape(-1)
    if s.shape != y.shape:
        raise ValueError("scores and labels must have the same length")
    if not 0.0 <= alert_budget <= 1.0:
        raise ValueError("alert_budget must be in [0, 1]")
    if not 0.0 <= prevalence <= 1.0:
        raise ValueError("prevalence must be in [0, 1]")
    if rate_grid is None:
        rate_grid = (0.0, 0.001, 0.0025, 0.005, 0.0075, 0.01, 0.02, 0.03, 0.05, 0.075, 0.10, 0.15, 0.20, 0.25)

    n = len(s)
    positives = int(y.sum())
    negatives = int(n - positives)
    score_by_account = {account: float(s[i]) for i, account in enumerate(account_order)}
    ranked_pairs = sorted(
        zip(account_order, s), key=lambda pair: (-float(pair[1]), pair[0])
    )
    ranked_accounts = [account for account, _ in ranked_pairs]
    rows: list[dict[str, Any]] = []
    for rate in rate_grid:
        k = 0 if rate <= 0.0 else max(1, int(round(rate * n)))
        k = min(k, n)
        selected = set(ranked_accounts[:k])
        predicted = np.asarray([1 if account in selected else 0 for account in account_order], dtype=int)
        tp = int(np.sum((predicted == 1) & (y == 1)))
        fp = int(np.sum((predicted == 1) & (y == 0)))
        tpr = tp / positives if positives else 0.0
        fpr = fp / negatives if negatives else 0.0
        alert_rate = k / n if n else 0.0
        expected_cost = 1000.0 * (
            prevalence * (1.0 - tpr) * cost_fn + (1.0 - prevalence) * fpr * cost_fp
        )
        cutoff = score_by_account[ranked_accounts[k - 1]] if k > 0 else float("inf")
        rows.append(
            {
                "threshold": cutoff,
                "k": k,
                "alert_rate": alert_rate,
                "tpr": tpr,
                "fpr": fpr,
                "expected_cost_per_1000": expected_cost,
                "feasible": alert_rate <= alert_budget + 1e-12,
            }
        )

    feasible = [row for row in rows if row["feasible"]]
    pool = feasible or rows
    best = min(
        pool,
        key=lambda row: (
            row["expected_cost_per_1000"],
            -row["tpr"],
            row["alert_rate"],
            -row["k"],
        ),
    )
    ppv = prevalence_adjusted_precision(best["tpr"], best["fpr"], prevalence)
    return {
        **best,
        "prevalence": prevalence,
        "alert_budget": alert_budget,
        "cost_fp": cost_fp,
        "cost_fn": cost_fn,
        "expected_alerts_per_1000": round(best["alert_rate"] * 1000.0, 3),
        "ppv_at_prevalence": None if ppv is None else round(ppv, 6),
        "selected_on": "validation",
        "feasible": bool(feasible),
        "ranking": "raw_score",
    }


def thresholds_for_alert_rates(
    probabilities: Sequence[float] | np.ndarray,
    alert_rates: Sequence[float],
) -> list[dict]:
    """Validation quantile thresholds for a sensitivity table."""
    p = np.asarray(probabilities, dtype=float).reshape(-1)
    rows: list[dict] = []
    for rate in alert_rates:
        if not 0.0 < rate <= 1.0:
            raise ValueError("alert rates must be in (0, 1]")
        threshold = float(np.quantile(p, 1.0 - rate, method="higher"))
        rows.append(
            {
                "target_alert_rate": rate,
                "threshold": threshold,
                "validation_alert_rate": float(np.mean(p >= threshold)),
                "selected_on": "validation",
            }
        )
    return rows


def threshold_sensitivity(
    probabilities: Sequence[float] | np.ndarray,
    labels: Sequence[int] | np.ndarray,
    thresholds: Sequence[float],
    *,
    prevalence: float,
) -> list[dict]:
    """Metrics at fixed thresholds. Thresholds must come from validation or a
    pre-declared grid, never from the test labels."""
    p = np.asarray(probabilities, dtype=float).reshape(-1)
    y = np.asarray(labels, dtype=int).reshape(-1)
    positives = int(y.sum())
    negatives = int(len(y) - positives)
    rows: list[dict] = []
    for threshold in thresholds:
        alerts = p >= threshold
        tp = int(np.sum(alerts & (y == 1)))
        fp = int(np.sum(alerts & (y == 0)))
        tpr = tp / positives if positives else 0.0
        fpr = fp / negatives if negatives else 0.0
        ppv = prevalence_adjusted_precision(tpr, fpr, prevalence)
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        low, high = wilson_interval(tp, int(alerts.sum()))
        rows.append(
            {
                "threshold": float(threshold),
                "alerts": int(alerts.sum()),
                "tp": tp,
                "fp": fp,
                "alert_rate": round(float(np.mean(alerts)), 6),
                "precision": round(precision, 6),
                "precision_wilson_95": [round(low, 6), round(high, 6)],
                "recall": round(tpr, 6),
                "fpr": round(fpr, 6),
                "ppv_at_prevalence": None if ppv is None else round(ppv, 6),
                "alerts_per_1000": round(float(np.mean(alerts)) * 1000.0, 3),
            }
        )
    return rows


def reliability_diagram_bins(
    labels: Sequence[int] | np.ndarray,
    probabilities: Sequence[float] | np.ndarray,
    *,
    n_bins: int = 10,
) -> list[dict[str, Any]]:
    """Compute equal-width reliability diagram bins over [0, 1]."""
    y = np.asarray(labels, dtype=float).reshape(-1)
    p = np.clip(np.asarray(probabilities, dtype=float).reshape(-1), 0.0, 1.0)
    edges = np.linspace(0.0, 1.0, max(2, int(n_bins)) + 1)
    bins: list[dict[str, Any]] = []
    for i in range(len(edges) - 1):
        lo, hi = float(edges[i]), float(edges[i + 1])
        mask = (p >= lo) & (p <= hi if i == len(edges) - 2 else p < hi)
        cnt = int(mask.sum())
        bins.append(
            {
                "bin_low": round(lo, 4),
                "bin_high": round(hi, 4),
                "count": cnt,
                "mean_confidence": round(float(p[mask].mean()), 6) if cnt else None,
                "empirical_rate": round(float(y[mask].mean()), 6) if cnt else None,
            }
        )
    return bins


def expected_calibration_error(
    labels: Sequence[int] | np.ndarray,
    probabilities: Sequence[float] | np.ndarray,
    *,
    n_bins: int = 10,
) -> float:
    """Compute Expected Calibration Error (ECE) weighted by bin frequency."""
    y = np.asarray(labels, dtype=float).reshape(-1)
    n = len(y)
    if n == 0:
        return 0.0
    ece = 0.0
    for b in reliability_diagram_bins(y, probabilities, n_bins=n_bins):
        if b["count"] > 0:
            ece += (b["count"] / n) * abs(b["empirical_rate"] - b["mean_confidence"])
    return round(float(ece), 6)

# --- evaluation/provenance.py ---
"""AEGIS - Dataset provenance, split integrity & anti-leakage verification (Phase 4)."""

import hashlib
from pathlib import Path
from typing import Any

import pandas as pd


def compute_file_sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_temporal_entity_split(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    *,
    time_col: str = "timestamp",
    id_col: str = "transaction_id",
    sender_col: str = "sender_account_id",
    receiver_col: str = "receiver_account_id",
) -> dict[str, Any]:
    """Verify strict chronological split ordering and zero transaction overlap across splits."""
    errors: list[str] = []

    def _bounds(df: pd.DataFrame) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
        if df.empty or time_col not in df.columns:
            return None, None
        ts = pd.to_datetime(df[time_col], errors="coerce", utc=True).dropna()
        if ts.empty:
            return None, None
        return ts.min(), ts.max()

    tr_min, tr_max = _bounds(train_df)
    va_min, va_max = _bounds(val_df)
    te_min, te_max = _bounds(test_df)

    if tr_max is not None and va_min is not None and tr_max > va_min:
        errors.append(f"Train max timestamp ({tr_max}) exceeds validation min ({va_min}).")
    if va_max is not None and te_min is not None and va_max > te_min:
        errors.append(f"Validation max timestamp ({va_max}) exceeds test min ({te_min}).")

    tr_ids = set(train_df[id_col].astype(str)) if id_col in train_df.columns else set()
    va_ids = set(val_df[id_col].astype(str)) if id_col in val_df.columns else set()
    te_ids = set(test_df[id_col].astype(str)) if id_col in test_df.columns else set()
    tx_overlap = len(tr_ids & va_ids) + len(va_ids & te_ids) + len(tr_ids & te_ids)
    if tx_overlap > 0:
        errors.append(f"Found {tx_overlap} duplicate transaction_ids across splits.")

    def _entities(df: pd.DataFrame) -> set[str]:
        s = set()
        if sender_col in df.columns:
            s.update(df[sender_col].astype(str))
        if receiver_col in df.columns:
            s.update(df[receiver_col].astype(str))
        return s

    tr_ent, va_ent, te_ent = _entities(train_df), _entities(val_df), _entities(test_df)
    return {
        "valid": not errors,
        "errors": errors,
        "row_counts": {
            "train": int(len(train_df)),
            "validation": int(len(val_df)),
            "test": int(len(test_df)),
        },
        "windows": {
            "train": [tr_min.isoformat() if tr_min else None, tr_max.isoformat() if tr_max else None],
            "validation": [va_min.isoformat() if va_min else None, va_max.isoformat() if va_max else None],
            "test": [te_min.isoformat() if te_min else None, te_max.isoformat() if te_max else None],
        },
        "transaction_overlap_count": tx_overlap,
        "entity_overlap_train_test": len(tr_ent & te_ent),
        "entity_overlap_val_test": len(va_ent & te_ent),
    }


def dataset_file_manifest(name: str, path: str | Path, license_note: str) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        return {
            "name": name,
            "path": str(p),
            "status": "NOT_PRESENT",
            "sha256": None,
            "size_bytes": 0,
            "license_note": license_note,
        }
    return {
        "name": name,
        "path": str(p),
        "status": "PRESENT",
        "sha256": compute_file_sha256(p),
        "size_bytes": p.stat().st_size,
        "license_note": license_note,
    }

# --- evaluation/generator_v3.py ---
"""Phase 2.1d synthetic generator V3: non-circular mule archetypes.

Why V3 exists
-------------
The B7/Phase 2.1 generator (``scripts/evaluate_pipeline.py::generate_benchmark_dataset``)
had two properties that made the graph result circular:

1. Every employer-sent salary row carried the *employee's* device id. The graph
   device index is keyed by ``(sender_account_id, device_id)``, so the employer
   looked like the owner of every employee's phone. The shared-device rule then
   fired on every legitimate account by construction.
2. Mule patterns were written to the detector's own thresholds (``m % 4`` gave
   fan-in, pass-through, cycle and burst), so the detector could not fail on the
   archetypes it was designed against.

V3 keeps the same transaction schema and the same account-level truth format, but:

* A row's ``device_id`` always belongs to the account that *sent* it. Salary rows
  carry the employer's device; an employee's device is never attached to an
  employer row.
* The legitimate population contains structures a naive topology rule confuses
  with mules: merchants with many inbound payers, payroll accounts with many
  outbound payments, shared family/office devices, and ordinary salary fan-out.
* Mule archetypes are defined by behaviour (what the account does with money),
  not by a copy of the detector thresholds. Two archetypes need no topology
  signal at all.
* One entire archetype is held out from train and validation and appears only in
  test. ``UNSEEN_ARCHETYPE`` is therefore a genuine unseen-typology probe.

Nothing in this module reads a detector threshold. The archetype list is a
documented behavioural taxonomy, and the holdout is fixed before any model is
fitted. Synthetic data remains synthetic: this generator reduces circularity, it
does not create external validity.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd


# Behavioural archetypes. The names describe money movement, not detector rules.
FANIN_SWEEP = "fanin_sweep"
RAPID_PASSTHROUGH = "rapid_passthrough"
CYCLE_RING = "cycle_ring"
FANOUT_DISPERSAL = "fanout_dispersal"
VELOCITY_NO_TOPOLOGY = "velocity_no_topology"
STRUCTURING_NO_TOPOLOGY = "structuring_no_topology"

SEEN_ARCHETYPES: tuple[str, ...] = (
    FANIN_SWEEP,
    RAPID_PASSTHROUGH,
    CYCLE_RING,
    FANOUT_DISPERSAL,
    VELOCITY_NO_TOPOLOGY,
)

# Held out from train and validation, present only in the test window.
UNSEEN_ARCHETYPE = STRUCTURING_NO_TOPOLOGY
ALL_ARCHETYPES: tuple[str, ...] = SEEN_ARCHETYPES + (UNSEEN_ARCHETYPE,)

LEGIT_ROUTINE = "legit_routine"
LEGIT_MERCHANT_HUB = "legit_merchant_hub"
LEGIT_PAYROLL_HUB = "legit_payroll_hub"
LEGIT_SHARED_DEVICE = "legit_shared_device"

# The synthetic review limit used by the structuring archetype. It is a
# generator parameter, not a claim about Indian reporting law; the amount is
# deliberately a round internal limit rather than a detector threshold.
STRUCTURING_LIMIT = 50_000.0


@dataclass(frozen=True)
class GeneratedCohort:
    frame: pd.DataFrame
    truth: dict[str, bool]
    archetypes: dict[str, str]
    unseen_accounts: tuple[str, ...]
    unseen_archetype: str
    device_owner: dict[str, str]
    device_accounts: dict[str, tuple[str, ...]]

    def metadata(self) -> dict[str, Any]:
        counts = Counter(self.archetypes.values())
        return {
            "generator": "v3",
            "unseen_archetype": self.unseen_archetype,
            "unseen_accounts": list(self.unseen_accounts),
            "archetypes": dict(sorted(self.archetypes.items())),
            "archetype_counts": dict(sorted(counts.items())),
            "device_owner": dict(sorted(self.device_owner.items())),
            "device_accounts": {
                device: list(accounts)
                for device, accounts in sorted(self.device_accounts.items())
                if len(accounts) > 1
            },
        }


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


class _Builder:
    """Small deterministic builder. No global RNG state is touched."""

    def __init__(self, *, seed: int, end_time: datetime, namespace: str, lookback_days: float):
        self.rng = np.random.default_rng(seed)
        self.end_time = end_time.astimezone(timezone.utc)
        self.tag = namespace.upper()
        self.lookback_days = float(lookback_days)
        self.rows: list[dict[str, Any]] = []
        self.truth: dict[str, bool] = {}
        self.archetypes: dict[str, str] = {}
        self.device_owner: dict[str, str] = {}
        self.device_accounts: dict[str, set[str]] = {}
        self._tx_seq = 0

    # -- primitives -------------------------------------------------------
    def register(self, account: str, *, device: str, is_mule: bool, archetype: str) -> None:
        self.truth[account] = is_mule
        self.archetypes[account] = archetype
        self.device_owner[account] = device
        self.device_accounts.setdefault(device, set()).add(account)

    def _time(self, *, max_days: float | None = None) -> datetime:
        limit = self.lookback_days * 0.98 if max_days is None else max_days
        seconds = float(self.rng.uniform(0.0, max(1.0, limit * 86_400.0)))
        return self.end_time - timedelta(seconds=seconds)

    def add(
        self,
        *,
        sender: str,
        receiver: str,
        amount: float,
        timestamp: datetime,
        device: str,
        label: str,
    ) -> None:
        if not (self.end_time - timedelta(days=self.lookback_days) < timestamp < self.end_time):
            raise ValueError(
                f"transaction {label} falls outside the {self.lookback_days}-day window"
            )
        self._tx_seq += 1
        self.rows.append(
            {
                "transaction_id": f"TX_{self.tag}_{self._tx_seq:06d}_{label}",
                "sender_account_id": sender,
                "receiver_account_id": receiver,
                "amount": round(float(amount), 2),
                "timestamp": _iso(timestamp),
                "device_id": device,
            }
        )

    def external(self, kind: str, index: int) -> tuple[str, str]:
        account = f"{kind}_{self.tag}_{index:03d}"
        device = f"DEV_{self.tag}_{kind}_{index:03d}"
        self.device_owner.setdefault(account, device)
        self.device_accounts.setdefault(device, set()).add(account)
        return account, device


def _resolve_end_time(end_time: datetime | None) -> datetime:
    value = end_time or datetime.now(timezone.utc)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def generate_v3_dataset(
    num_legit: int = 80,
    num_mule: int = 25,
    seed: int = 42,
    end_time: datetime | None = None,
    namespace: str = "V3",
    lookback_days: float = 7.0,
    include_unseen: bool = False,
) -> tuple[pd.DataFrame, dict[str, bool], dict[str, Any]]:
    """Generate one V3 cohort ending just before ``end_time``.

    ``include_unseen`` controls whether the held-out archetype is present. The
    training and validation windows must pass ``False``; the test window passes
    ``True``. This is enforced by the caller and asserted by the tests.
    """
    if num_legit < 1 or num_mule < 0:
        raise ValueError("num_legit must be >= 1 and num_mule must be >= 0")

    end = _resolve_end_time(end_time)
    b = _Builder(seed=seed, end_time=end, namespace=namespace, lookback_days=lookback_days)
    tag = b.tag

    # ---- external directories ------------------------------------------
    employers = [b.external("EMPLOYER", i) for i in range(4)]
    merchants = [b.external("MERCHANT", i) for i in range(10)]

    # ---- legitimate population -----------------------------------------
    legit_accounts = [f"ACC_{tag}_LEGIT_{i:03d}" for i in range(num_legit)]
    device_of: dict[str, str] = {}
    archetype_of: dict[str, str] = {}
    for i, account in enumerate(legit_accounts):
        if account in device_of:
            continue  # already assigned as a shared-device partner
        variant = i % 12
        if variant == 2 and i + 1 < num_legit:
            shared = f"DEV_{tag}_SHARED_{i // 12:02d}"
            device_of[account] = shared
            device_of[legit_accounts[i + 1]] = shared
            archetype_of[account] = LEGIT_SHARED_DEVICE
            archetype_of[legit_accounts[i + 1]] = LEGIT_SHARED_DEVICE
        else:
            device_of[account] = f"DEV_{tag}_LEGIT_{i:03d}"
            archetype_of[account] = (
                LEGIT_PAYROLL_HUB
                if variant == 0
                else LEGIT_MERCHANT_HUB
                if variant == 1
                else LEGIT_ROUTINE
            )

    for account in legit_accounts:
        b.register(
            account,
            device=device_of[account],
            is_mule=False,
            archetype=archetype_of[account],
        )

    for i, account in enumerate(legit_accounts):
        device = device_of[account]
        archetype = archetype_of[account]
        if archetype == LEGIT_PAYROLL_HUB:
            # A small payroll account: funded by two employers, then pays many
            # employees. Legitimate, but it looks like an out-degree hub.
            for funder_index in range(2):
                employer, employer_device = employers[(i + funder_index) % len(employers)]
                b.add(
                    sender=employer,
                    receiver=account,
                    amount=float(b.rng.uniform(120_000, 220_000)),
                    timestamp=b._time(max_days=lookback_days * 0.5),
                    device=employer_device,
                    label=f"LEGIT_PAYROLL_FUND_{i}_{funder_index}",
                )
            payees = [
                legit_accounts[(i + 1 + step) % num_legit]
                for step in range(min(8, max(0, num_legit - 1)))
            ]
            for step, payee in enumerate(payees):
                if payee == account:
                    continue
                b.add(
                    sender=account,
                    receiver=payee,
                    amount=float(b.rng.uniform(3_000, 5_500)),
                    timestamp=b._time(max_days=lookback_days * 0.7),
                    device=device,
                    label=f"LEGIT_PAYROLL_PAY_{i}_{step}",
                )
        elif archetype == LEGIT_MERCHANT_HUB:
            # A merchant: many unrelated payers, then a couple of supplier
            # payments. Legitimate, but it looks like an in-degree hub.
            payers = [
                legit_accounts[(i + 1 + step) % num_legit]
                for step in range(min(10, max(0, num_legit - 1)))
            ]
            for step, payer in enumerate(payers):
                if payer == account:
                    continue
                b.add(
                    sender=payer,
                    receiver=account,
                    amount=float(b.rng.uniform(40, 350)),
                    timestamp=b._time(max_days=lookback_days * 0.8),
                    device=device_of[payer],
                    label=f"LEGIT_MERCHANT_SALE_{i}_{step}",
                )
            supplier, supplier_device = merchants[(i + 3) % len(merchants)]
            for step in range(2):
                b.add(
                    sender=account,
                    receiver=supplier,
                    amount=float(b.rng.uniform(800, 2_500)),
                    timestamp=b._time(max_days=lookback_days * 0.6),
                    device=device,
                    label=f"LEGIT_MERCHANT_SUPPLIER_{i}_{step}",
                )
        else:
            # Ordinary salary account. Salary device is the employer's device;
            # the employee's device belongs only to rows the employee sends.
            employer, employer_device = employers[i % len(employers)]
            b.add(
                sender=employer,
                receiver=account,
                amount=float(b.rng.uniform(3_200, 5_500)),
                timestamp=b._time(max_days=lookback_days * 0.9),
                device=employer_device,
                label=f"LEGIT_SALARY_{i}",
            )
            # 2-7 distinct merchants: some accounts stay below a naive
            # degree threshold, others exceed it exactly as real spending does.
            expense_count = int(b.rng.integers(2, 8))
            merchant_choices = b.rng.choice(len(merchants), size=expense_count, replace=False)
            for step, merchant_index in enumerate(merchant_choices):
                merchant, _ = merchants[int(merchant_index)]
                b.add(
                    sender=account,
                    receiver=merchant,
                    amount=float(b.rng.exponential(65.0) + 8.0),
                    timestamp=b._time(max_days=lookback_days * 0.8),
                    device=device,
                    label=f"LEGIT_SPEND_{i}_{step}",
                )

    # ---- mule population ------------------------------------------------
    allowed = (
        (UNSEEN_ARCHETYPE,) + SEEN_ARCHETYPES if include_unseen else SEEN_ARCHETYPES
    )
    unseen_accounts: list[str] = []
    mule_accounts = [f"ACC_{tag}_MULE_{m:03d}" for m in range(num_mule)]
    for m, account in enumerate(mule_accounts):
        archetype = allowed[m % len(allowed)]
        device = f"DEV_{tag}_MULE_{m:03d}"
        if archetype == CYCLE_RING:
            # Deliberate collusion: the ring shares one device.
            device = f"DEV_{tag}_RING_{m:03d}"
        elif m % 10 in (0, 1):
            # Small shared-device cluster, not a generator-wide device pool.
            device = f"DEV_{tag}_MULE_CLUSTER_{m // 10:02d}"
        b.register(account, device=device, is_mule=True, archetype=archetype)
        if archetype == UNSEEN_ARCHETYPE:
            unseen_accounts.append(account)

        if archetype == FANIN_SWEEP:
            total = 0.0
            senders = int(b.rng.integers(6, 10))
            base = b._time(max_days=lookback_days * 0.5) - timedelta(hours=6)
            for step in range(senders):
                sender, sender_device = b.external("SMURF", m * 100 + step)
                amount = float(b.rng.uniform(1_500, 2_400))
                total += amount
                b.add(
                    sender=sender,
                    receiver=account,
                    amount=amount,
                    timestamp=base + timedelta(minutes=step * 25),
                    device=sender_device,
                    label=f"MULE_FANIN_IN_{m}_{step}",
                )
            cashout, cashout_device = b.external("CASHOUT", m)
            b.add(
                sender=account,
                receiver=cashout,
                amount=total * 0.97,
                timestamp=base + timedelta(minutes=(senders + 1) * 25),
                device=device,
                label=f"MULE_FANIN_SWEEP_{m}",
            )

        elif archetype == RAPID_PASSTHROUGH:
            base = b._time(max_days=lookback_days * 0.4) - timedelta(hours=2)
            for step in range(3):
                sender, sender_device = b.external("VICTIM", m * 10 + step)
                amount = float(b.rng.uniform(4_000, 9_000))
                b.add(
                    sender=sender,
                    receiver=account,
                    amount=amount,
                    timestamp=base + timedelta(minutes=step * 12),
                    device=sender_device,
                    label=f"MULE_PASS_IN_{m}_{step}",
                )
                receiver, receiver_device = b.external("BENEFICIARY", m * 10 + step)
                b.add(
                    sender=account,
                    receiver=receiver,
                    amount=amount * 0.985,
                    timestamp=base + timedelta(minutes=step * 12 + 4),
                    device=device,
                    label=f"MULE_PASS_OUT_{m}_{step}",
                )

        elif archetype == CYCLE_RING:
            base = b._time(max_days=lookback_days * 0.4) - timedelta(hours=2)
            ring_a, ring_a_device = b.external("RING", m * 3 + 0)
            ring_b, ring_b_device = b.external("RING", m * 3 + 1)
            # Give the external ring members the same device id as the mule
            # account: this is a real shared-device cluster in the data.
            b.device_owner[ring_a] = device
            b.device_owner[ring_b] = device
            b.device_accounts.setdefault(device, set()).update({ring_a, ring_b})
            amounts = [7_500.0, 7_350.0, 7_200.0]
            chain = [
                (account, ring_a, amounts[0], 0),
                (ring_a, ring_b, amounts[1], 18),
                (ring_b, account, amounts[2], 36),
            ]
            for step, (sender, receiver, amount, minutes) in enumerate(chain):
                b.add(
                    sender=sender,
                    receiver=receiver,
                    amount=amount,
                    timestamp=base + timedelta(minutes=minutes),
                    device=device,
                    label=f"MULE_CYCLE_{m}_{step}",
                )

        elif archetype == FANOUT_DISPERSAL:
            base = b._time(max_days=lookback_days * 0.4) - timedelta(hours=2)
            source, source_device = b.external("FUNDER", m)
            b.add(
                sender=source,
                receiver=account,
                amount=float(b.rng.uniform(10_000, 18_000)),
                timestamp=base,
                device=source_device,
                label=f"MULE_FANOUT_IN_{m}",
            )
            for step in range(6):
                beneficiary, _ = b.external("BENEFICIARY", 10_000 + m * 10 + step)
                b.add(
                    sender=account,
                    receiver=beneficiary,
                    amount=float(b.rng.uniform(1_400, 2_600)),
                    timestamp=base + timedelta(minutes=8 + step * 9),
                    device=device,
                    label=f"MULE_FANOUT_OUT_{m}_{step}",
                )

        elif archetype == VELOCITY_NO_TOPOLOGY:
            # Dormant, then a fast run of small payments to two recurring
            # beneficiaries. Degree stays low: no topology rule should fire.
            base = b._time(max_days=lookback_days * 0.25) - timedelta(hours=6)
            beneficiary_a, _ = b.external("RECURRING", m * 2)
            beneficiary_b, _ = b.external("RECURRING", m * 2 + 1)
            for step in range(20):
                beneficiary = beneficiary_a if step % 2 == 0 else beneficiary_b
                b.add(
                    sender=account,
                    receiver=beneficiary,
                    amount=float(b.rng.uniform(300, 900)),
                    timestamp=base + timedelta(minutes=step * 15),
                    device=device,
                    label=f"MULE_VELOCITY_{m}_{step}",
                )

        else:  # STRUCTURING_NO_TOPOLOGY (held out)
            # Many near-identical transfers just under a round internal review
            # limit, spread across three beneficiaries. Degree stays at three.
            base = b._time(max_days=lookback_days * 0.6) - timedelta(hours=48)
            source, source_device = b.external("FUNDER", 20_000 + m)
            b.add(
                sender=source,
                receiver=account,
                amount=float(b.rng.uniform(180_000, 260_000)),
                timestamp=base,
                device=source_device,
                label=f"MULE_STRUCTURE_IN_{m}",
            )
            beneficiaries = [
                b.external("BENEFICIARY", 30_000 + m * 10 + step)[0] for step in range(3)
            ]
            for step in range(12):
                b.add(
                    sender=account,
                    receiver=beneficiaries[step % 3],
                    amount=STRUCTURING_LIMIT - float(b.rng.uniform(150, 600)),
                    timestamp=base + timedelta(hours=2 + step * 4),
                    device=device,
                    label=f"MULE_STRUCTURE_OUT_{m}_{step}",
                )

    frame = pd.DataFrame(b.rows)
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True, format="ISO8601")
    if frame.empty:
        raise ValueError("V3 generator produced no transactions")

    device_accounts = {
        device: tuple(sorted(accounts)) for device, accounts in b.device_accounts.items()
    }
    cohort = GeneratedCohort(
        frame=frame,
        truth=dict(b.truth),
        archetypes=dict(b.archetypes),
        unseen_accounts=tuple(unseen_accounts),
        unseen_archetype=UNSEEN_ARCHETYPE,
        device_owner=dict(b.device_owner),
        device_accounts=device_accounts,
    )
    _validate(cohort)
    return frame, cohort.truth, cohort.metadata()


def _validate(cohort: GeneratedCohort) -> None:
    """Fail closed if device attribution or the holdout contract is broken."""
    frame = cohort.frame
    if not set(cohort.truth) <= set(cohort.archetypes):
        raise AssertionError("every labelled account must have an archetype")
    if set(cohort.unseen_accounts) & {
        account for account, is_mule in cohort.truth.items() if not is_mule
    }:
        raise AssertionError("unseen archetype must contain only mule labels")
    if cohort.unseen_accounts:
        expected_archetype = cohort.unseen_archetype or UNSEEN_ARCHETYPE
        for account in cohort.unseen_accounts:
            if cohort.archetypes[account] != expected_archetype:
                raise AssertionError("unseen account has the wrong archetype")

    for row in frame.itertuples(index=False):
        sender = str(row.sender_account_id)
        device = str(row.device_id or "")
        expected = cohort.device_owner.get(sender)
        if expected is None:
            raise AssertionError(f"unmapped sender {sender!r} in device index")
        if device != expected:
            raise AssertionError(
                f"device {device!r} on row sent by {sender!r} does not belong to the sender"
            )

# --- evaluation/generator_v3_1.py ---
"""Phase 2.2 synthetic generator V3.1: remove generator tells.

V3 is kept byte-for-byte and reproducible under its own seed. V3.1 is a new,
versioned generator that fixes the tells found by ``scripts/audit_leaks.py``:

* Account, transaction and device identifiers are opaque hashes. They no longer
  contain ``MULE``, ``LEGIT``, ``FANIN`` or any other label token.
* Legitimate behaviour now includes the shapes a naive detector calls mule-like:
  bill splitting, rent collection, business disbursement, subscriptions, gig
  work, family pooling and refund loops. These are ordinary account behaviours.
* Mule archetypes use wide, overlapping counts, amounts and time spans. They are
  not compressed into the last two days and do not reuse one fixed amount.
* Amount distributions and timing jitter overlap the legitimate population.

V3.1 keeps V3's contract: same transaction schema, same account-level truth,
same behavioural archetype names, and one archetype (``structuring_no_topology``)
can be held out of train and validation. It is still synthetic data.
"""

import hashlib
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence

import numpy as np
import pandas as pd

from ml.evaluation import (
    ALL_ARCHETYPES,
    CYCLE_RING,
    FANIN_SWEEP,
    FANOUT_DISPERSAL,
    GeneratedCohort,
    RAPID_PASSTHROUGH,
    SEEN_ARCHETYPES,
    STRUCTURING_LIMIT,
    STRUCTURING_NO_TOPOLOGY,
    UNSEEN_ARCHETYPE,
    VELOCITY_NO_TOPOLOGY,
    _validate,
)

__all__ = [
    "ALL_ARCHETYPES",
    "CYCLE_RING",
    "FANIN_SWEEP",
    "FANOUT_DISPERSAL",
    "GeneratedCohort",
    "RAPID_PASSTHROUGH",
    "SEEN_ARCHETYPES",
    "STRUCTURING_LIMIT",
    "STRUCTURING_NO_TOPOLOGY",
    "UNSEEN_ARCHETYPE",
    "VELOCITY_NO_TOPOLOGY",
    "generate_v31_dataset",
]


LEGIT_ROUTINE = "legit_routine"
LEGIT_MERCHANT_HUB = "legit_merchant_hub"
LEGIT_PAYROLL_HUB = "legit_payroll_hub"
LEGIT_SHARED_DEVICE = "legit_shared_device"
LEGIT_BILL_SPLITTER = "legit_bill_splitter"
LEGIT_RENT_COLLECTOR = "legit_rent_collector"
LEGIT_BUSINESS_DISBURSER = "legit_business_disburser"
LEGIT_SUBSCRIPTION_PAYER = "legit_subscription_payer"
LEGIT_GIG_WORKER = "legit_gig_worker"
LEGIT_FAMILY_POOL = "legit_family_pool"
LEGIT_REFUND_LOOP = "legit_refund_loop"
LEGIT_DORMANT_BURST = "legit_dormant_burst"

LEGIT_ARCHETYPES: tuple[str, ...] = (
    LEGIT_ROUTINE,
    LEGIT_MERCHANT_HUB,
    LEGIT_PAYROLL_HUB,
    LEGIT_SHARED_DEVICE,
    LEGIT_BILL_SPLITTER,
    LEGIT_RENT_COLLECTOR,
    LEGIT_BUSINESS_DISBURSER,
    LEGIT_SUBSCRIPTION_PAYER,
    LEGIT_GIG_WORKER,
    LEGIT_FAMILY_POOL,
    LEGIT_REFUND_LOOP,
    LEGIT_DORMANT_BURST,
)


def _token(seed: int, namespace: str, kind: str, index: int, length: int = 12) -> str:
    payload = f"{seed}|{namespace}|{kind}|{index}".encode("utf-8")
    return hashlib.blake2s(payload, digest_size=length // 2).hexdigest().upper()


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


class _OpaqueBuilder:
    """Deterministic builder with opaque identifiers and a fixed-row schema."""

    def __init__(self, *, seed: int, end_time: datetime, namespace: str, lookback_days: float):
        self.rng = np.random.default_rng(seed)
        self.seed = seed
        self.end_time = end_time.astimezone(timezone.utc)
        self.tag = namespace.upper()
        self.lookback_days = float(lookback_days)
        self.rows: list[dict[str, Any]] = []
        self.truth: dict[str, bool] = {}
        self.archetypes: dict[str, str] = {}
        self.device_owner: dict[str, str] = {}
        self.device_accounts: dict[str, set[str]] = {}
        self._tx_seq = 0
        self._external_index = 0

    # -- identifiers ------------------------------------------------------
    def account(self, kind: str, index: int) -> str:
        return f"ACC_{self.tag}_{_token(self.seed, self.tag, kind, index)}"

    def device(self, kind: str, index: int) -> str:
        return f"DEV_{self.tag}_{_token(self.seed, self.tag, kind, index)}"

    def external(self, kind: str, index: int) -> tuple[str, str]:
        account = self.account(kind, index)
        device = self.device(kind, index)
        self.device_owner.setdefault(account, device)
        self.device_accounts.setdefault(device, set()).add(account)
        return account, device

    def register(self, account: str, *, device: str, is_mule: bool, archetype: str) -> None:
        self.truth[account] = is_mule
        self.archetypes[account] = archetype
        self.device_owner[account] = device
        self.device_accounts.setdefault(device, set()).add(account)

    # -- primitives -------------------------------------------------------
    def time(self, *, start_days: float = 0.0, end_days: float | None = None) -> datetime:
        """Uniform timestamp in the window, with real second-level jitter."""
        if end_days is None:
            end_days = self.lookback_days * 0.98
        if start_days > end_days:
            start_days, end_days = end_days, start_days
        seconds = float(self.rng.uniform(start_days * 86_400.0, end_days * 86_400.0))
        seconds += float(self.rng.normal(0.0, 45.0))
        return self.end_time - timedelta(seconds=max(1.0, seconds))

    def burst_time(self, *, base: datetime, max_minutes: float) -> datetime:
        minutes = float(self.rng.uniform(0.0, max(1.0, max_minutes)))
        return base + timedelta(minutes=minutes, seconds=float(self.rng.normal(0.0, 30.0)))

    def add(
        self,
        *,
        sender: str,
        receiver: str,
        amount: float,
        timestamp: datetime,
        device: str,
        label: str,
    ) -> None:
        if not (self.end_time - timedelta(days=self.lookback_days) < timestamp < self.end_time):
            timestamp = self.end_time - timedelta(
                seconds=float(self.rng.uniform(60.0, self.lookback_days * 86_400.0 * 0.98))
            )
        self._tx_seq += 1
        self._external_index += 1
        token = _token(self.seed, self.tag, "tx", self._tx_seq, length=8)
        self.rows.append(
            {
                "transaction_id": f"TX_{self.tag}_{self._tx_seq:06d}_{token}",
                "sender_account_id": sender,
                "receiver_account_id": receiver,
                "amount": round(float(amount), 2),
                "timestamp": _iso(timestamp),
                "device_id": device,
            }
        )


def _lognormal(rng: np.random.Generator, median: float, sigma: float) -> float:
    return float(rng.lognormal(mean=np.log(max(1.0, median)), sigma=sigma))


def _limit(rng: np.random.Generator) -> float:
    """A round internal review limit, not the detector's structuring threshold."""
    return float(rng.choice([20_000.0, 25_000.0, 40_000.0, 50_000.0, 60_000.0]))


def _choose_count(rng: np.random.Generator, low: int, high: int) -> int:
    return int(rng.integers(low, high + 1))


def _legit_device_plan(
    b: _OpaqueBuilder, num_legit: int
) -> tuple[list[str], dict[str, str], dict[str, str]]:
    accounts = [b.account("person", i) for i in range(num_legit)]
    device_of: dict[str, str] = {}
    # Archetype assignment is independent of device sharing. Tying the two
    # together previously overwrote the bill-splitter, refund-loop and
    # dormant-burst decoys with the shared-device/family blocks.
    archetype_of: dict[str, str] = {
        account: LEGIT_ARCHETYPES[i % len(LEGIT_ARCHETYPES)]
        for i, account in enumerate(accounts)
    }
    i = 0
    while i < num_legit:
        variant = i % 12
        if variant == 3 and i + 1 < num_legit:
            shared = b.device("shared", i // 12)
            device_of[accounts[i]] = shared
            device_of[accounts[i + 1]] = shared
            i += 2
        elif variant == 9 and i + 2 < num_legit:
            shared = b.device("family", i // 12)
            for offset in range(3):
                device_of[accounts[i + offset]] = shared
            i += 3
        else:
            device_of[accounts[i]] = b.device("person", i)
            i += 1
    return accounts, device_of, archetype_of


def generate_v31_dataset(
    num_legit: int = 80,
    num_mule: int = 25,
    seed: int = 42,
    end_time: datetime | None = None,
    namespace: str = "V31",
    lookback_days: float = 7.0,
    *,
    archetypes: Sequence[str] | None = None,
    force_archetype: str | None = None,
    heldout_archetype: str | None = None,
) -> tuple[pd.DataFrame, dict[str, bool], dict[str, Any]]:
    """Generate one V3.1 cohort.

    ``archetypes`` limits which mule archetypes can appear (used by
    leave-one-archetype-out evaluation). ``force_archetype`` assigns the first
    block of mule slots to one archetype so a small test window still exercises
    it. ``heldout_archetype`` controls which accounts are reported as the
    unseen holdout; it does not change the data.
    """
    if num_legit < 1 or num_mule < 0:
        raise ValueError("num_legit must be >= 1 and num_mule must be >= 0")

    end = end_time or datetime.now(timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    b = _OpaqueBuilder(seed=seed, end_time=end, namespace=namespace, lookback_days=lookback_days)
    rng = b.rng

    employers = [b.external("employer", i) for i in range(4)]
    merchants = [b.external("merchant", i) for i in range(14)]

    # ---- legitimate population -----------------------------------------
    legit_accounts, device_of, archetype_of = _legit_device_plan(b, num_legit)
    for account in legit_accounts:
        b.register(
            account,
            device=device_of[account],
            is_mule=False,
            archetype=archetype_of[account],
        )

    for i, account in enumerate(legit_accounts):
        device = device_of[account]
        archetype = archetype_of[account]
        salary_amount = _lognormal(rng, 5_500.0, 0.55)
        salary_amount = float(np.clip(salary_amount, 500.0, 90_000.0))

        if archetype == LEGIT_MERCHANT_HUB:
            payer_count = _choose_count(rng, 6, 18)
            payers = [
                b.external("customer", i * 100 + step)[0] for step in range(payer_count)
            ]
            for step, payer in enumerate(payers):
                repeats = _choose_count(rng, 1, 3)
                for repeat in range(repeats):
                    b.add(
                        sender=payer,
                        receiver=account,
                        amount=_lognormal(rng, 180.0, 1.15),
                        timestamp=b.time(),
                        device=b.device_owner[payer],
                        label=f"L_MERCHANT_SALE_{i}_{step}_{repeat}",
                    )
            for step in range(_choose_count(rng, 1, 5)):
                supplier, supplier_device = merchants[(i + step) % len(merchants)]
                b.add(
                    sender=account,
                    receiver=supplier,
                    amount=_lognormal(rng, 2_000.0, 1.0),
                    timestamp=b.time(),
                    device=device,
                    label=f"L_MERCHANT_SUPPLIER_{i}_{step}",
                )

        elif archetype == LEGIT_PAYROLL_HUB:
            for step in range(_choose_count(rng, 1, 4)):
                employer, employer_device = employers[(i + step) % len(employers)]
                b.add(
                    sender=employer,
                    receiver=account,
                    amount=_lognormal(rng, 160_000.0, 0.6),
                    timestamp=b.time(),
                    device=employer_device,
                    label=f"L_PAYROLL_FUND_{i}_{step}",
                )
            payee_count = _choose_count(rng, 5, 15)
            payees = [
                legit_accounts[(i + 1 + step) % num_legit] for step in range(payee_count)
            ]
            for step, payee in enumerate(payees):
                if payee == account:
                    continue
                b.add(
                    sender=account,
                    receiver=payee,
                    amount=_lognormal(rng, 6_000.0, 0.45),
                    timestamp=b.time(),
                    device=device,
                    label=f"L_PAYROLL_PAY_{i}_{step}",
                )

        elif archetype in {LEGIT_BILL_SPLITTER, LEGIT_REFUND_LOOP, LEGIT_FAMILY_POOL}:
            # Ordinary shared expenses: receive from peers, send near-equal
            # amounts to a few payees. This deliberately looks pass-through.
            group_size = _choose_count(rng, 3, 9)
            peers = [b.external("peer", i * 100 + step)[0] for step in range(group_size)]
            for step, peer in enumerate(peers):
                amount = _lognormal(rng, 900.0, 1.1)
                b.add(
                    sender=peer,
                    receiver=account,
                    amount=amount,
                    timestamp=b.time(),
                    device=b.device_owner[peer],
                    label=f"L_SPLIT_IN_{i}_{step}",
                )
                if step % 2 == 0 or archetype == LEGIT_REFUND_LOOP:
                    b.add(
                        sender=account,
                        receiver=peer,
                        amount=amount * float(rng.uniform(0.88, 1.02)),
                        timestamp=b.time(),
                        device=device,
                        label=f"L_SPLIT_OUT_{i}_{step}",
                    )
            for step in range(_choose_count(rng, 1, 3)):
                payee, payee_device = b.external("payee", i * 100 + 900 + step)
                b.add(
                    sender=account,
                    receiver=payee,
                    amount=_lognormal(rng, 2_500.0, 0.8),
                    timestamp=b.time(),
                    device=device,
                    label=f"L_SPLIT_BILL_{i}_{step}",
                )

        elif archetype == LEGIT_RENT_COLLECTOR:
            tenant_count = _choose_count(rng, 5, 13)
            tenants = [
                b.external("tenant", i * 100 + step)[0] for step in range(tenant_count)
            ]
            for step, tenant in enumerate(tenants):
                b.add(
                    sender=tenant,
                    receiver=account,
                    amount=_lognormal(rng, 12_000.0, 0.5),
                    timestamp=b.time(),
                    device=b.device_owner[tenant],
                    label=f"L_RENT_IN_{i}_{step}",
                )
            for step in range(_choose_count(rng, 1, 3)):
                landlord, landlord_device = b.external("landlord", i * 10 + step)
                b.add(
                    sender=account,
                    receiver=landlord,
                    amount=_lognormal(rng, 70_000.0, 0.5),
                    timestamp=b.time(),
                    device=device,
                    label=f"L_RENT_OUT_{i}_{step}",
                )

        elif archetype == LEGIT_BUSINESS_DISBURSER:
            for step in range(_choose_count(rng, 1, 4)):
                client, client_device = b.external("client", i * 10 + step)
                b.add(
                    sender=client,
                    receiver=account,
                    amount=_lognormal(rng, 90_000.0, 0.8),
                    timestamp=b.time(),
                    device=client_device,
                    label=f"L_BUSINESS_IN_{i}_{step}",
                )
            for step in range(_choose_count(rng, 6, 14)):
                supplier, _ = b.external("supplier", i * 100 + step)
                b.add(
                    sender=account,
                    receiver=supplier,
                    amount=_lognormal(rng, 8_000.0, 1.0),
                    timestamp=b.time(),
                    device=device,
                    label=f"L_BUSINESS_OUT_{i}_{step}",
                )

        elif archetype == LEGIT_SUBSCRIPTION_PAYER:
            subscription_count = _choose_count(rng, 2, 5)
            subscriptions = [
                b.external("subscription", i * 10 + step)[0]
                for step in range(subscription_count)
            ]
            base_amount = float(rng.choice([199.0, 499.0, 999.0, 1_499.0, 2_999.0]))
            for step in range(_choose_count(rng, 8, 16)):
                subscription = subscriptions[step % len(subscriptions)]
                b.add(
                    sender=account,
                    receiver=subscription,
                    amount=base_amount * float(rng.uniform(0.94, 1.06)),
                    timestamp=b.time(),
                    device=device,
                    label=f"L_SUBSCRIPTION_{i}_{step}",
                )

        elif archetype == LEGIT_GIG_WORKER:
            platform, platform_device = b.external("platform", i)
            for step in range(_choose_count(rng, 12, 30)):
                if step % 4 == 0:
                    sender, sender_device = platform, platform_device
                else:
                    sender, sender_device = b.external("gig_customer", i * 100 + step)
                b.add(
                    sender=sender,
                    receiver=account,
                    amount=_lognormal(rng, 600.0, 1.15),
                    timestamp=b.time(),
                    device=sender_device,
                    label=f"L_GIG_IN_{i}_{step}",
                )
            for step in range(_choose_count(rng, 8, 20)):
                payee, _ = b.external("gig_expense", i * 100 + step)
                b.add(
                    sender=account,
                    receiver=payee,
                    amount=_lognormal(rng, 450.0, 1.0),
                    timestamp=b.time(),
                    device=device,
                    label=f"L_GIG_OUT_{i}_{step}",
                )

        elif archetype == LEGIT_DORMANT_BURST:
            for step in range(_choose_count(rng, 2, 4)):
                merchant, _ = merchants[(i + step) % len(merchants)]
                b.add(
                    sender=account,
                    receiver=merchant,
                    amount=_lognormal(rng, 70.0, 0.9),
                    timestamp=b.time(start_days=lookback_days * 0.55, end_days=lookback_days * 0.9),
                    device=device,
                    label=f"L_DORMANT_EARLY_{i}_{step}",
                )
            base = b.time(start_days=0.2, end_days=1.6)
            for step in range(_choose_count(rng, 8, 18)):
                merchant, _ = merchants[int(rng.integers(0, len(merchants)))]
                b.add(
                    sender=account,
                    receiver=merchant,
                    amount=_lognormal(rng, 160.0, 1.0),
                    timestamp=b.burst_time(base=base, max_minutes=1_800),
                    device=device,
                    label=f"L_DORMANT_BURST_{i}_{step}",
                )

        else:
            # Routine salaried account, with varied activity and an occasional
            # large purchase or transfer.
            employer, employer_device = employers[i % len(employers)]
            b.add(
                sender=employer,
                receiver=account,
                amount=salary_amount,
                timestamp=b.time(),
                device=employer_device,
                label=f"L_SALARY_{i}",
            )
            for step in range(_choose_count(rng, 2, 10)):
                merchant, _ = merchants[int(rng.integers(0, len(merchants)))]
                b.add(
                    sender=account,
                    receiver=merchant,
                    amount=_lognormal(rng, 110.0, 1.2),
                    timestamp=b.time(),
                    device=device,
                    label=f"L_SPEND_{i}_{step}",
                )
            if rng.random() < 0.25:
                payee, _ = b.external("large_payee", i)
                b.add(
                    sender=account,
                    receiver=payee,
                    amount=_lognormal(rng, 18_000.0, 0.8),
                    timestamp=b.time(),
                    device=device,
                    label=f"L_LARGE_TRANSFER_{i}",
                )

    # ---- mule population ------------------------------------------------
    allowed = list(archetypes) if archetypes is not None else (
        list(ALL_ARCHETYPES) if heldout_archetype or force_archetype else list(SEEN_ARCHETYPES)
    )
    available = [name for name in ALL_ARCHETYPES if name in allowed]
    if not available:
        raise ValueError("no mule archetypes are enabled")

    assignment: list[str] = []
    if force_archetype and force_archetype in available:
        block = max(1, num_mule // len(ALL_ARCHETYPES))
        assignment.extend([force_archetype] * block)
        others = [name for name in available if name != force_archetype]
        while len(assignment) < num_mule:
            assignment.append(others[(len(assignment) - block) % len(others)])
    else:
        assignment = [available[index % len(available)] for index in range(num_mule)]

    mule_accounts = [b.account("business", 10_000 + m) for m in range(num_mule)]
    unseen_accounts: list[str] = []
    for m, account in enumerate(mule_accounts):
        archetype = assignment[m]
        device = b.device("mule_device", m)
        if archetype == CYCLE_RING:
            device = b.device("ring_device", m // 2)
        elif rng.random() < 0.22:
            device = b.device("cluster_device", m // 4)
        b.register(account, device=device, is_mule=True, archetype=archetype)
        if heldout_archetype and archetype == heldout_archetype:
            unseen_accounts.append(account)

        if archetype == FANIN_SWEEP:
            sender_count = _choose_count(rng, 4, 12)
            total = 0.0
            base = b.time(start_days=0.2, end_days=lookback_days * 0.95)
            for step in range(sender_count):
                sender, sender_device = b.external("collector", m * 100 + step)
                amount = _lognormal(rng, 1_800.0, 1.1)
                total += amount
                b.add(
                    sender=sender,
                    receiver=account,
                    amount=amount,
                    timestamp=b.burst_time(base=base, max_minutes=lookback_days * 1_440 * 0.98),
                    device=sender_device,
                    label=f"M_FANIN_IN_{m}_{step}",
                )
            for step in range(_choose_count(rng, 1, 3)):
                cashout, cashout_device = b.external("cashout", m * 10 + step)
                b.add(
                    sender=account,
                    receiver=cashout,
                    amount=total * float(rng.uniform(0.55, 0.95)) / 2.0,
                    timestamp=b.burst_time(base=base, max_minutes=lookback_days * 1_440),
                    device=device,
                    label=f"M_FANIN_SWEEP_{m}_{step}",
                )

        elif archetype == RAPID_PASSTHROUGH:
            base = b.time(start_days=0.2, end_days=lookback_days * 0.95)
            for step in range(_choose_count(rng, 2, 6)):
                sender, sender_device = b.external("payer", m * 100 + step)
                amount = _lognormal(rng, 3_500.0, 1.2)
                b.add(
                    sender=sender,
                    receiver=account,
                    amount=amount,
                    timestamp=b.burst_time(base=base, max_minutes=lookback_days * 1_440 * 0.98),
                    device=sender_device,
                    label=f"M_PASS_IN_{m}_{step}",
                )
                receiver, _ = b.external("beneficiary", m * 100 + step)
                b.add(
                    sender=account,
                    receiver=receiver,
                    amount=amount * float(rng.uniform(0.70, 0.99)),
                    timestamp=b.burst_time(base=base, max_minutes=lookback_days * 1_440),
                    device=device,
                    label=f"M_PASS_OUT_{m}_{step}",
                )

        elif archetype == CYCLE_RING:
            ring_size = _choose_count(rng, 2, 5)
            members = []
            for step in range(ring_size):
                member, _ = b.external("ring", m * 10 + step)
                b.device_owner[member] = device
                b.device_accounts.setdefault(device, set()).add(member)
                members.append(member)
            chain = [account] + members
            amount = _lognormal(rng, 9_000.0, 0.9)
            base = b.time(start_days=0.2, end_days=lookback_days * 0.95)
            for step in range(len(chain)):
                sender = chain[step]
                receiver = chain[(step + 1) % len(chain)]
                b.add(
                    sender=sender,
                    receiver=receiver,
                    amount=amount * float(rng.uniform(0.92, 1.0)),
                    timestamp=b.burst_time(base=base, max_minutes=lookback_days * 1_440 * 0.98),
                    device=device,
                    label=f"M_CYCLE_{m}_{step}",
                )

        elif archetype == FANOUT_DISPERSAL:
            base = b.time(start_days=0.2, end_days=lookback_days * 0.95)
            total = 0.0
            for step in range(_choose_count(rng, 1, 4)):
                source, source_device = b.external("funder", m * 10 + step)
                amount = _lognormal(rng, 25_000.0, 1.0)
                total += amount
                b.add(
                    sender=source,
                    receiver=account,
                    amount=amount,
                    timestamp=b.burst_time(base=base, max_minutes=lookback_days * 1_440 * 0.98),
                    device=source_device,
                    label=f"M_FANOUT_IN_{m}_{step}",
                )
            for step in range(_choose_count(rng, 4, 14)):
                beneficiary, _ = b.external("beneficiary", 20_000 + m * 100 + step)
                b.add(
                    sender=account,
                    receiver=beneficiary,
                    amount=max(20.0, _lognormal(rng, max(60.0, total / 8.0), 0.9)),
                    timestamp=b.burst_time(base=base, max_minutes=lookback_days * 1_440),
                    device=device,
                    label=f"M_FANOUT_OUT_{m}_{step}",
                )

        elif archetype == VELOCITY_NO_TOPOLOGY:
            base = b.time(start_days=0.2, end_days=lookback_days * 0.95)
            beneficiaries = [
                b.external("recurring", m * 10 + step)[0]
                for step in range(_choose_count(rng, 2, 6))
            ]
            for step in range(_choose_count(rng, 8, 30)):
                beneficiary = beneficiaries[step % len(beneficiaries)]
                b.add(
                    sender=account,
                    receiver=beneficiary,
                    amount=_lognormal(rng, 650.0, 1.2),
                    timestamp=b.burst_time(base=base, max_minutes=lookback_days * 1_440 * 0.98),
                    device=device,
                    label=f"M_VELOCITY_{m}_{step}",
                )

        else:  # STRUCTURING_NO_TOPOLOGY
            base = b.time(start_days=0.2, end_days=lookback_days * 0.95)
            for step in range(_choose_count(rng, 1, 3)):
                source, source_device = b.external("funder", 40_000 + m * 10 + step)
                b.add(
                    sender=source,
                    receiver=account,
                    amount=_lognormal(rng, 180_000.0, 0.8),
                    timestamp=b.burst_time(base=base, max_minutes=lookback_days * 1_440 * 0.98),
                    device=source_device,
                    label=f"M_STRUCTURE_IN_{m}_{step}",
                )
            beneficiaries = [
                b.external("beneficiary", 60_000 + m * 10 + step)[0]
                for step in range(_choose_count(rng, 2, 6))
            ]
            limit = _limit(rng)
            for step in range(_choose_count(rng, 6, 20)):
                beneficiary = beneficiaries[step % len(beneficiaries)]
                b.add(
                    sender=account,
                    receiver=beneficiary,
                    amount=limit * float(rng.uniform(0.90, 0.998)),
                    timestamp=b.burst_time(base=base, max_minutes=lookback_days * 1_440 * 0.98),
                    device=device,
                    label=f"M_STRUCTURE_OUT_{m}_{step}",
                )

        # Common cover behaviour: many mule accounts also receive an ordinary
        # payment and buy from merchants. This deliberately overlaps the
        # legitimate amount, timing and activity shapes.
        if rng.random() < 0.55:
            employer, employer_device = employers[int(rng.integers(0, len(employers)))]
            b.add(
                sender=employer,
                receiver=account,
                amount=_lognormal(rng, 4_500.0, 0.6),
                timestamp=b.time(),
                device=employer_device,
                label=f"M_COVER_INCOME_{m}",
            )
        if rng.random() < 0.70:
            for step in range(_choose_count(rng, 1, 7)):
                merchant, _ = merchants[int(rng.integers(0, len(merchants)))]
                b.add(
                    sender=account,
                    receiver=merchant,
                    amount=_lognormal(rng, 120.0, 1.2),
                    timestamp=b.time(),
                    device=device,
                    label=f"M_COVER_SPEND_{m}_{step}",
                )

    frame = pd.DataFrame(b.rows)
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True, format="ISO8601")
    if frame.empty:
        raise ValueError("V3.1 generator produced no transactions")

    device_accounts = {
        device: tuple(sorted(accounts)) for device, accounts in b.device_accounts.items()
    }
    cohort = GeneratedCohort(
        frame=frame,
        truth=dict(b.truth),
        archetypes=dict(b.archetypes),
        unseen_accounts=tuple(unseen_accounts),
        unseen_archetype=heldout_archetype or "",
        device_owner=dict(b.device_owner),
        device_accounts=device_accounts,
    )
    _validate(cohort)
    meta = cohort.metadata()
    meta["generator"] = "v3_1"
    meta["archetype_counts"] = dict(sorted(Counter(b.archetypes.values()).items()))
    return frame, cohort.truth, meta

# --- evaluation/generator_v4.py ---
"""
AEGIS — Synthetic Fraud & AML Cohort Generator V4 (Controlled Experimental Benchmark)

PROMINENT DISCLOSURE:
This module generates SYNTHETIC transaction populations strictly for controlled
ablation, out-of-time robustness, and software pipeline stress testing.
Results on this generator NEVER represent real banking performance.

Key V4 Enhancements over V3.1:
- Larger-scale continuous distributions with heavier overlap between legitimate hubs
  and illicit syndicates (non-trivial ROC/PR boundaries).
- Adds `sleeper_smurfing` (dormant legit account compromised -> multi-tier structured cashouts).
- Preserves strict opaque identifiers (`blake2s` hashes), zero generator label tells,
  disjoint time windows (`[-21d..-14d]`, `[-14d..-7d]`, `[-7d..0d]`), and held-out typologies.
"""

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd

from ml.evaluation import (
    ALL_ARCHETYPES,
    CYCLE_RING,
    FANIN_SWEEP,
    FANOUT_DISPERSAL,
    RAPID_PASSTHROUGH,
    STRUCTURING_NO_TOPOLOGY,
    VELOCITY_NO_TOPOLOGY,
    _choose_count,
    _legit_device_plan,
    _limit,
    _lognormal,
    _OpaqueBuilder,
)

SLEEPER_SMURFING = "sleeper_smurfing"
V4_MULE_ARCHETYPES: tuple[str, ...] = ALL_ARCHETYPES + (SLEEPER_SMURFING,)
V4_SEEN_ARCHETYPES: tuple[str, ...] = tuple(
    a for a in ALL_ARCHETYPES if a != STRUCTURING_NO_TOPOLOGY
) + (SLEEPER_SMURFING,)


def generate_v4_dataset(
    num_legit: int = 200,
    num_mule: int = 40,
    seed: int = 2026,
    end_time: datetime | None = None,
    namespace: str = "V4",
    lookback_days: float = 10.0,
    *,
    heldout_archetype: str = STRUCTURING_NO_TOPOLOGY,
    only_seen: bool = False,
    force_archetype: str | None = None,
) -> tuple[pd.DataFrame, dict[str, bool], dict[str, Any]]:
    """Generate a V4 synthetic cohort with realistic legitimate/fraud behavioral overlap."""
    if num_legit < 1 or num_mule < 0:
        raise ValueError("num_legit must be >= 1 and num_mule must be >= 0")

    end = end_time or datetime.now(timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    b = _OpaqueBuilder(seed=seed, end_time=end, namespace=namespace, lookback_days=lookback_days)
    rng = b.rng

    employers = [b.external("employer", i) for i in range(6)]
    merchants = [b.external("merchant", i) for i in range(20)]

    # 1. Generate realistic overlapping legitimate population
    legit_accounts, device_of, archetype_of = _legit_device_plan(b, num_legit)
    for account in legit_accounts:
        b.register(
            account,
            device=device_of[account],
            is_mule=False,
            archetype=archetype_of[account],
        )

    for i, account in enumerate(legit_accounts):
        device = device_of[account]
        archetype = archetype_of[account]
        # Varied routine + hub personas
        salary_amount = float(np.clip(_lognormal(rng, 5_800.0, 0.65), 400.0, 95_000.0))
        if archetype in {"legit_merchant_hub", "legit_business_disburser"}:
            n_in = _choose_count(rng, 4, 16)
            n_out = _choose_count(rng, 2, 10)
            for s in range(n_in):
                payer, p_dev = b.external("cust", i * 100 + s)
                b.add(
                    sender=payer,
                    receiver=account,
                    amount=_lognormal(rng, 320.0, 1.15),
                    timestamp=b.time(),
                    device=p_dev,
                    label=f"L4_IN_{i}_{s}",
                )
            for s in range(n_out):
                sup, _ = merchants[(i + s) % len(merchants)]
                b.add(
                    sender=account,
                    receiver=sup,
                    amount=_lognormal(rng, 2_200.0, 1.05),
                    timestamp=b.time(),
                    device=device,
                    label=f"L4_OUT_{i}_{s}",
                )
        elif archetype in {"legit_bill_splitter", "legit_refund_loop", "legit_family_pool"}:
            g_size = _choose_count(rng, 3, 8)
            peers = [b.external("peer", i * 100 + s)[0] for s in range(g_size)]
            for s, peer in enumerate(peers):
                amt = _lognormal(rng, 1_100.0, 1.1)
                b.add(
                    sender=peer,
                    receiver=account,
                    amount=amt,
                    timestamp=b.time(),
                    device=b.device_owner[peer],
                    label=f"L4_PEER_IN_{i}_{s}",
                )
                if rng.random() < 0.75:
                    b.add(
                        sender=account,
                        receiver=peer,
                        amount=amt * float(rng.uniform(0.85, 1.05)),
                        timestamp=b.time(),
                        device=device,
                        label=f"L4_PEER_OUT_{i}_{s}",
                    )
        elif archetype == "legit_payroll_hub":
            emp, emp_dev = employers[i % len(employers)]
            b.add(
                sender=emp,
                receiver=account,
                amount=_lognormal(rng, 140_000.0, 0.7),
                timestamp=b.time(),
                device=emp_dev,
                label=f"L4_PAY_FUND_{i}",
            )
            for s in range(_choose_count(rng, 5, 14)):
                payee = legit_accounts[(i + s + 1) % num_legit]
                if payee != account:
                    b.add(
                        sender=account,
                        receiver=payee,
                        amount=_lognormal(rng, 5_500.0, 0.5),
                        timestamp=b.time(),
                        device=device,
                        label=f"L4_PAY_OUT_{i}_{s}",
                    )
        else:
            # Routine + occasional bursts + subscriptions
            emp, emp_dev = employers[i % len(employers)]
            b.add(
                sender=emp,
                receiver=account,
                amount=salary_amount,
                timestamp=b.time(),
                device=emp_dev,
                label=f"L4_SAL_{i}",
            )
            for s in range(_choose_count(rng, 4, 15)):
                merch, _ = merchants[int(rng.integers(0, len(merchants)))]
                b.add(
                    sender=account,
                    receiver=merch,
                    amount=_lognormal(rng, 160.0, 1.15),
                    timestamp=b.time(),
                    device=device,
                    label=f"L4_SPEND_{i}_{s}",
                )
            if rng.random() < 0.25:
                # Occasional legitimate near-limit large transfer (creates realistic overlap!)
                b.add(
                    sender=account,
                    receiver=b.external("escrow", i)[0],
                    amount=_limit(rng) * float(rng.uniform(0.88, 0.99)),
                    timestamp=b.time(),
                    device=device,
                    label=f"L4_LARGE_{i}",
                )

    # 2. Generate illicit / mule accounts
    if force_archetype:
        available = [a for a in V4_MULE_ARCHETYPES if a != heldout_archetype] if only_seen else list(V4_MULE_ARCHETYPES)
        if force_archetype not in available:
            available.append(force_archetype)
        block = max(1, num_mule // 3)
        assignment = [force_archetype] * block
        others = [a for a in available if a != force_archetype]
        while len(assignment) < num_mule:
            assignment.append(others[(len(assignment) - block) % len(others)])
    else:
        pool = V4_SEEN_ARCHETYPES if only_seen else V4_MULE_ARCHETYPES
        assignment = [pool[idx % len(pool)] for idx in range(num_mule)]

    mule_accounts = [b.account("biz", 20_000 + m) for m in range(num_mule)]
    unseen_accounts: list[str] = []

    for m, account in enumerate(mule_accounts):
        archetype = assignment[m]
        device = b.device("mule_dev", m)
        if archetype == CYCLE_RING:
            device = b.device("ring_dev", m // 2)
        elif rng.random() < 0.18:
            device = b.device("cluster_dev", m // 4)
        b.register(account, device=device, is_mule=True, archetype=archetype)
        if archetype == heldout_archetype:
            unseen_accounts.append(account)

        base = b.time(start_days=0.3, end_days=lookback_days * 0.92)
        if archetype == FANIN_SWEEP:
            total = 0.0
            for s in range(_choose_count(rng, 4, 12)):
                src, src_dev = b.external("col", m * 100 + s)
                amt = _lognormal(rng, 2_100.0, 1.05)
                total += amt
                b.add(sender=src, receiver=account, amount=amt, timestamp=b.burst_time(base=base, max_minutes=2_400), device=src_dev, label=f"M4_FI_{m}_{s}")
            for s in range(_choose_count(rng, 1, 2)):
                dst, _ = b.external("cashout", m * 10 + s)
                b.add(sender=account, receiver=dst, amount=total * float(rng.uniform(0.75, 0.98)) / 2.0, timestamp=b.burst_time(base=base, max_minutes=3_600), device=device, label=f"M4_FO_{m}_{s}")

        elif archetype == RAPID_PASSTHROUGH:
            for s in range(_choose_count(rng, 3, 7)):
                src, src_dev = b.external("pay", m * 100 + s)
                dst, _ = b.external("ben", m * 100 + s)
                amt = _lognormal(rng, 4_200.0, 1.1)
                t_in = b.burst_time(base=base, max_minutes=3_600)
                t_out = t_in + timedelta(minutes=float(rng.uniform(3.0, 90.0)))
                b.add(sender=src, receiver=account, amount=amt, timestamp=t_in, device=src_dev, label=f"M4_RP_IN_{m}_{s}")
                b.add(sender=account, receiver=dst, amount=amt * float(rng.uniform(0.85, 0.99)), timestamp=t_out, device=device, label=f"M4_RP_OUT_{m}_{s}")

        elif archetype == CYCLE_RING:
            ring_len = _choose_count(rng, 3, 5)  # 3-to-5 hop ring cycles
            members = [b.external("ring_n", m * 10 + s)[0] for s in range(ring_len - 1)]
            chain = [account] + members
            amt = _lognormal(rng, 8_500.0, 0.85)
            for s in range(len(chain)):
                b.add(
                    sender=chain[s],
                    receiver=chain[(s + 1) % len(chain)],
                    amount=amt * float(rng.uniform(0.92, 0.995)),
                    timestamp=base + timedelta(minutes=15.0 * (s + 1)),
                    device=device,
                    label=f"M4_CYC_{m}_{s}",
                )

        elif archetype == FANOUT_DISPERSAL:
            src, src_dev = b.external("funder", m)
            total = _lognormal(rng, 30_000.0, 0.9)
            b.add(sender=src, receiver=account, amount=total, timestamp=base, device=src_dev, label=f"M4_FO_IN_{m}")
            n_dest = _choose_count(rng, 5, 13)
            for s in range(n_dest):
                dst, _ = b.external("mule_ben", 30_000 + m * 100 + s)
                b.add(sender=account, receiver=dst, amount=max(50.0, total / n_dest * float(rng.uniform(0.75, 1.15))), timestamp=b.burst_time(base=base, max_minutes=1_800), device=device, label=f"M4_FO_OUT_{m}_{s}")

        elif archetype == SLEEPER_SMURFING:
            # 3-6 mundane early cover txs, then sudden multi-tier structured burst just below tier limits
            for s in range(_choose_count(rng, 3, 6)):
                merch, _ = merchants[int(rng.integers(0, len(merchants)))]
                b.add(sender=account, receiver=merch, amount=_lognormal(rng, 90.0, 0.8), timestamp=b.time(start_days=lookback_days * 0.5, end_days=lookback_days * 0.9), device=device, label=f"M4_SLP_COV_{m}_{s}")
            burst_start = b.time(start_days=0.1, end_days=1.5)
            limit = _limit(rng)
            receivers = [b.external("slp_rec", m * 10 + s)[0] for s in range(_choose_count(rng, 2, 4))]
            for s in range(_choose_count(rng, 6, 14)):
                b.add(sender=account, receiver=receivers[s % len(receivers)], amount=limit * float(rng.uniform(0.91, 0.996)), timestamp=b.burst_time(base=burst_start, max_minutes=720), device=device, label=f"M4_SLP_OUT_{m}_{s}")

        elif archetype == VELOCITY_NO_TOPOLOGY:
            bens = [b.external("vel_rec", m * 10 + s)[0] for s in range(_choose_count(rng, 2, 4))]
            for s in range(_choose_count(rng, 10, 26)):
                b.add(sender=account, receiver=bens[s % len(bens)], amount=_lognormal(rng, 750.0, 1.15), timestamp=b.burst_time(base=base, max_minutes=1_440), device=device, label=f"M4_VEL_{m}_{s}")

        else:  # STRUCTURING_NO_TOPOLOGY
            funder, f_dev = b.external("str_fund", m)
            b.add(sender=funder, receiver=account, amount=_lognormal(rng, 160_000.0, 0.7), timestamp=base, device=f_dev, label=f"M4_STR_IN_{m}")
            bens = [b.external("str_ben", m * 10 + s)[0] for s in range(_choose_count(rng, 2, 5))]
            limit = _limit(rng)
            for s in range(_choose_count(rng, 6, 16)):
                b.add(sender=account, receiver=bens[s % len(bens)], amount=limit * float(rng.uniform(0.91, 0.998)), timestamp=b.burst_time(base=base, max_minutes=2_880), device=device, label=f"M4_STR_OUT_{m}_{s}")

        # Realistic noisy legitimate cover activity on 60% of mules
        if rng.random() < 0.60:
            for s in range(_choose_count(rng, 2, 5)):
                merch, _ = merchants[int(rng.integers(0, len(merchants)))]
                b.add(sender=account, receiver=merch, amount=_lognormal(rng, 130.0, 1.0), timestamp=b.time(), device=device, label=f"M4_COV_{m}_{s}")

    frame = pd.DataFrame(b.rows)
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True, format="ISO8601")
    meta = {
        "generator": "v4_synthetic_internal",
        "warning": "SYNTHETIC_INTERNAL: Do not report as real banking performance.",
        "seed": seed,
        "heldout_archetype": heldout_archetype,
        "unseen_accounts": unseen_accounts,
        "archetypes": dict(sorted(b.archetypes.items())),
        "archetype_counts": dict(sorted(Counter(b.archetypes.values()).items())),
    }
    return frame, dict(b.truth), meta

# --- evaluation/generator_v5.py ---
"""
AEGIS — Synthetic Fraud & AML Cohort Generator V5 (Extended Typology Benchmark)

PROMINENT DISCLOSURE:
This module generates SYNTHETIC transaction populations for controlled evaluation
and software stress testing. Results on this generator NEVER represent real banking
performance and must not be reported as such.

V5 extends a V4 cohort (same schema, same opaque identifier format, same time
window) with five additional laundering typologies documented in public AML
guidance (FATF money-mule and professional-money-laundering reports):

- ``layering_chain``     the account is one hop in a 4-6 hop chain; each hop forwards
                         the received value minus a small fee after minutes to hours.
- ``scatter_gather``     one source scatters funds to several intermediaries, which all
                         forward to the labelled collector account within a day.
- ``recruited_mule``     a newly active account receives 1-3 deposits from unrelated
                         senders late in the window and forwards nearly all of it to
                         one beneficiary, then goes quiet.
- ``round_tripping``     funds leave the account and return through 2-3 external hops
                         days later, less a small loss.
- ``device_farm``        4-8 mule accounts operated from one device each receive modest
                         amounts and forward them to a shared collector.

Each typology is paired with a legitimate look-alike population so that no single
feature separates the classes trivially:

- ``legit_new_customer``      new accounts with a few genuine early transactions.
- ``legit_treasury_sweep``    businesses sweeping funds to their own sub-accounts and back.
- ``legit_household_device``  4-6 relatives sharing one device with ordinary spending.

Generation is deterministic for a given seed.
"""

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd

from ml.evaluation import _choose_count, _lognormal, _OpaqueBuilder
from ml.evaluation import V4_MULE_ARCHETYPES, generate_v4_dataset

LAYERING_CHAIN = "layering_chain"
SCATTER_GATHER = "scatter_gather"
RECRUITED_MULE = "recruited_mule"
ROUND_TRIPPING = "round_tripping"
DEVICE_FARM = "device_farm"

V5_NEW_ARCHETYPES: tuple[str, ...] = (
    LAYERING_CHAIN,
    SCATTER_GATHER,
    RECRUITED_MULE,
    ROUND_TRIPPING,
    DEVICE_FARM,
)
V5_MULE_ARCHETYPES: tuple[str, ...] = V4_MULE_ARCHETYPES + V5_NEW_ARCHETYPES

LEGIT_NEW_CUSTOMER = "legit_new_customer"
LEGIT_TREASURY_SWEEP = "legit_treasury_sweep"
LEGIT_HOUSEHOLD_DEVICE = "legit_household_device"
V5_DECOY_ARCHETYPES: tuple[str, ...] = (
    LEGIT_NEW_CUSTOMER,
    LEGIT_TREASURY_SWEEP,
    LEGIT_HOUSEHOLD_DEVICE,
)


def _blocks(archetypes: tuple[str, ...], total: int) -> list[str]:
    """Split ``total`` account slots evenly across archetypes, as contiguous blocks."""
    if not archetypes or total <= 0:
        return []
    base, extra = divmod(total, len(archetypes))
    plan: list[str] = []
    for i, archetype in enumerate(archetypes):
        plan += [archetype] * (base + (1 if i < extra else 0))
    return plan


def _run(plan: list[str], start: int) -> int:
    """Number of consecutive slots from ``start`` that share the archetype at ``start``."""
    end = start
    while end < len(plan) and plan[end] == plan[start]:
        end += 1
    return end - start


def generate_v5_dataset(
    num_legit: int = 200,
    num_mule: int = 40,
    num_v5_mule: int = 40,
    num_v5_decoy: int = 40,
    seed: int = 2026,
    end_time: datetime | None = None,
    namespace: str = "V5",
    lookback_days: float = 10.0,
    *,
    heldout_archetype: str | None = None,
    only_seen: bool = False,
) -> tuple[pd.DataFrame, dict[str, bool], dict[str, Any]]:
    """Generate a V5 cohort: a V4 base population plus the V5 typologies and decoys.

    ``heldout_archetype`` names one V5 typology to withhold when ``only_seen`` is
    true, so it can be used for unseen-typology evaluation.
    """
    if num_v5_mule < 0 or num_v5_decoy < 0:
        raise ValueError("num_v5_mule and num_v5_decoy must be >= 0")
    if heldout_archetype is not None and heldout_archetype not in V5_NEW_ARCHETYPES:
        raise ValueError(f"heldout_archetype must be one of {V5_NEW_ARCHETYPES}")

    end = end_time or datetime.now(timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)

    base_frame, truth, base_meta = generate_v4_dataset(
        num_legit=num_legit,
        num_mule=num_mule,
        seed=seed,
        end_time=end,
        namespace=namespace,
        lookback_days=lookback_days,
        only_seen=False,
    )

    # A second builder shares the namespace tag, so identifiers keep the same
    # format as the base cohort. A derived seed keeps its tokens and draws
    # independent; transaction numbering continues after the base rows.
    b = _OpaqueBuilder(seed=seed + 7_919, end_time=end, namespace=namespace, lookback_days=lookback_days)
    b._tx_seq = len(base_frame)
    rng = b.rng
    # Reuse the base cohort's merchants so cover spending lands on the same counterparties.
    base_builder = _OpaqueBuilder(seed=seed, end_time=end, namespace=namespace, lookback_days=lookback_days)
    merchants = [base_builder.external("merchant", i)[0] for i in range(20)]
    legit_pool = sorted(a for a, is_mule in truth.items() if not is_mule)
    # Devices are always the sender's own; take each base account's device from its outgoing rows.
    sender_device = base_frame.drop_duplicates("sender_account_id").set_index("sender_account_id")["device_id"].to_dict()
    legit_pool = [a for a in legit_pool if a in sender_device]

    def cover_spend(account: str, device: str, tag: str, low: int, high: int) -> None:
        for s in range(_choose_count(rng, low, high)):
            b.add(
                sender=account,
                receiver=merchants[int(rng.integers(0, len(merchants)))],
                amount=_lognormal(rng, 140.0, 1.05),
                timestamp=b.time(),
                device=device,
                label=f"{tag}_{s}",
            )

    # ---- legitimate look-alikes ------------------------------------------------
    # Quotas are in accounts, grouped by archetype, so multi-account groups
    # (households, device farms) only consume their own share.
    decoy_plan = _blocks(V5_DECOY_ARCHETYPES, num_v5_decoy)
    d = 0
    while d < len(decoy_plan):
        archetype = decoy_plan[d]
        if archetype == LEGIT_HOUSEHOLD_DEVICE:
            shared = b.device("household", d)
            members = [b.account("household", d * 10 + k) for k in range(min(_choose_count(rng, 4, 6), _run(decoy_plan, d)))]
            for k, member in enumerate(members):
                b.register(member, device=shared, is_mule=False, archetype=archetype)
                if legit_pool:
                    payer = legit_pool[int(rng.integers(0, len(legit_pool)))]
                    payer_dev = sender_device[payer]
                else:
                    payer, payer_dev = b.external("hh_payer", d * 10 + k)
                b.add(sender=payer, receiver=member, amount=_lognormal(rng, 900.0, 0.8), timestamp=b.time(), device=payer_dev, label=f"L5_HH_IN_{d}_{k}")
                cover_spend(member, shared, f"L5_HH_SPEND_{d}_{k}", 3, 9)
            d += len(members)
            continue

        account = b.account("customer5", d)
        device = b.device("customer5", d)
        b.register(account, device=device, is_mule=False, archetype=archetype)
        if archetype == LEGIT_NEW_CUSTOMER:
            opened = b.time(start_days=0.2, end_days=2.0)
            employer, employer_dev = b.external("employer5", d)
            b.add(sender=employer, receiver=account, amount=_lognormal(rng, 3_800.0, 0.6), timestamp=opened, device=employer_dev, label=f"L5_NEW_SAL_{d}")
            if rng.random() < 0.5:
                # Moving savings in from an old bank: one large in, one large out.
                old, old_dev = b.external("oldbank", d)
                amt = _lognormal(rng, 12_000.0, 0.7)
                b.add(sender=old, receiver=account, amount=amt, timestamp=opened + timedelta(hours=float(rng.uniform(1, 30))), device=old_dev, label=f"L5_NEW_MOVE_IN_{d}")
                b.add(sender=account, receiver=b.external("landlord5", d)[0], amount=amt * float(rng.uniform(0.5, 0.95)), timestamp=opened + timedelta(hours=float(rng.uniform(30, 44))), device=device, label=f"L5_NEW_MOVE_OUT_{d}")
            for s in range(_choose_count(rng, 1, 5)):
                b.add(sender=account, receiver=merchants[int(rng.integers(0, len(merchants)))], amount=_lognormal(rng, 120.0, 1.0), timestamp=opened + timedelta(hours=float(rng.uniform(2, 46))), device=device, label=f"L5_NEW_SPEND_{d}_{s}")
        else:  # LEGIT_TREASURY_SWEEP
            subs = [b.external("subacct", d * 10 + k)[0] for k in range(_choose_count(rng, 2, 4))]
            for s in range(_choose_count(rng, 3, 8)):
                payer, payer_dev = b.external("client5", d * 100 + s)
                b.add(sender=payer, receiver=account, amount=_lognormal(rng, 6_000.0, 0.9), timestamp=b.time(), device=payer_dev, label=f"L5_TRS_IN_{d}_{s}")
            for k, sub in enumerate(subs):
                amt = _lognormal(rng, 15_000.0, 0.6)
                t_out = b.time(start_days=2.0)
                b.add(sender=account, receiver=sub, amount=amt, timestamp=t_out, device=device, label=f"L5_TRS_SWEEP_{d}_{k}")
                b.add(sender=sub, receiver=account, amount=amt * float(rng.uniform(0.97, 1.01)), timestamp=t_out + timedelta(days=float(rng.uniform(0.5, 2.0))), device=b.device_owner[sub], label=f"L5_TRS_BACK_{d}_{k}")
            cover_spend(account, device, f"L5_TRS_OPS_{d}", 2, 6)
        d += 1

    # ---- V5 laundering typologies --------------------------------------------
    pool = [a for a in V5_NEW_ARCHETYPES if not (only_seen and a == heldout_archetype)]
    assignment = _blocks(tuple(pool), num_v5_mule)
    unseen_accounts: list[str] = []

    m = 0
    while m < len(assignment):
        archetype = assignment[m]
        base_t = b.time(start_days=0.3, end_days=lookback_days * 0.85)

        if archetype == DEVICE_FARM:
            farm_device = b.device("farm", m)
            collector = b.external("farm_collector", m)[0]
            size = min(_choose_count(rng, 4, 8), _run(assignment, m))
            for k in range(max(1, size)):
                account = b.account("farm_mule", m * 10 + k)
                b.register(account, device=farm_device, is_mule=True, archetype=archetype)
                if archetype == heldout_archetype:
                    unseen_accounts.append(account)
                total = 0.0
                for s in range(_choose_count(rng, 2, 5)):
                    src, src_dev = b.external("farm_src", m * 100 + k * 10 + s)
                    amt = _lognormal(rng, 900.0, 0.9)
                    total += amt
                    b.add(sender=src, receiver=account, amount=amt, timestamp=b.burst_time(base=base_t, max_minutes=2_880), device=src_dev, label=f"M5_FARM_IN_{m}_{k}_{s}")
                b.add(sender=account, receiver=collector, amount=total * float(rng.uniform(0.85, 0.97)), timestamp=base_t + timedelta(hours=float(rng.uniform(30, 60))), device=farm_device, label=f"M5_FARM_OUT_{m}_{k}")
                if rng.random() < 0.5:
                    cover_spend(account, farm_device, f"M5_FARM_COV_{m}_{k}", 1, 3)
            m += max(1, size)
            continue

        account = b.account("mule5", m)
        device = b.device("mule5", m)
        b.register(account, device=device, is_mule=True, archetype=archetype)
        if archetype == heldout_archetype:
            unseen_accounts.append(account)

        if archetype == LAYERING_CHAIN:
            hops_before = _choose_count(rng, 1, 3)
            hops_after = _choose_count(rng, 1, 3)
            chain = [b.external("layer", m * 10 + h) for h in range(hops_before)]
            chain.append((account, device))
            chain += [b.external("layer", m * 10 + 5 + h) for h in range(hops_after)]
            amt = _lognormal(rng, 18_000.0, 0.8)
            t = base_t
            for h in range(len(chain) - 1):
                sender, s_dev = chain[h]
                t = t + timedelta(minutes=float(rng.uniform(20.0, 360.0)))
                b.add(sender=sender, receiver=chain[h + 1][0], amount=amt, timestamp=t, device=s_dev, label=f"M5_LAY_{m}_{h}")
                amt *= float(rng.uniform(0.97, 0.995))

        elif archetype == SCATTER_GATHER:
            source, source_dev = b.external("scatter_src", m)
            mids = [b.external("scatter_mid", m * 10 + k) for k in range(_choose_count(rng, 3, 7))]
            for k, (mid, mid_dev) in enumerate(mids):
                amt = _lognormal(rng, 4_500.0, 0.5)
                t_in = b.burst_time(base=base_t, max_minutes=240)
                b.add(sender=source, receiver=mid, amount=amt, timestamp=t_in, device=source_dev, label=f"M5_SG_OUT_{m}_{k}")
                b.add(sender=mid, receiver=account, amount=amt * float(rng.uniform(0.95, 0.99)), timestamp=t_in + timedelta(hours=float(rng.uniform(1, 20))), device=mid_dev, label=f"M5_SG_IN_{m}_{k}")
            b.add(sender=account, receiver=b.external("sg_exit", m)[0], amount=_lognormal(rng, 4_500.0, 0.5) * len(mids) * 0.9, timestamp=base_t + timedelta(hours=float(rng.uniform(24, 48))), device=device, label=f"M5_SG_EXIT_{m}")

        elif archetype == RECRUITED_MULE:
            opened = b.time(start_days=0.2, end_days=2.0)
            total = 0.0
            for s in range(_choose_count(rng, 1, 3)):
                src, src_dev = b.external("victim", m * 10 + s)
                amt = _lognormal(rng, 7_000.0, 0.7)
                total += amt
                b.add(sender=src, receiver=account, amount=amt, timestamp=opened + timedelta(hours=float(rng.uniform(0, 10))), device=src_dev, label=f"M5_REC_IN_{m}_{s}")
            b.add(sender=account, receiver=b.external("handler", m)[0], amount=total * float(rng.uniform(0.85, 0.95)), timestamp=opened + timedelta(hours=float(rng.uniform(11, 30))), device=device, label=f"M5_REC_OUT_{m}")
            if rng.random() < 0.4:
                b.add(sender=account, receiver=merchants[int(rng.integers(0, len(merchants)))], amount=_lognormal(rng, 60.0, 0.6), timestamp=opened + timedelta(hours=float(rng.uniform(1, 30))), device=device, label=f"M5_REC_COV_{m}")

        else:  # ROUND_TRIPPING
            hops = [b.external("rt_hop", m * 10 + h) for h in range(_choose_count(rng, 2, 3))]
            funder, funder_dev = b.external("rt_fund", m)
            amt = _lognormal(rng, 25_000.0, 0.7)
            t = b.time(start_days=lookback_days * 0.6, end_days=lookback_days * 0.9)
            b.add(sender=funder, receiver=account, amount=amt, timestamp=t, device=funder_dev, label=f"M5_RT_FUND_{m}")
            t += timedelta(hours=float(rng.uniform(2, 24)))
            b.add(sender=account, receiver=hops[0][0], amount=amt * 0.99, timestamp=t, device=device, label=f"M5_RT_OUT_{m}")
            for h in range(len(hops)):
                sender, s_dev = hops[h]
                receiver = hops[h + 1][0] if h + 1 < len(hops) else account
                t += timedelta(days=float(rng.uniform(0.5, 2.0)))
                amt *= float(rng.uniform(0.95, 0.99))
                b.add(sender=sender, receiver=receiver, amount=amt, timestamp=t, device=s_dev, label=f"M5_RT_HOP_{m}_{h}")
            if rng.random() < 0.6:
                cover_spend(account, device, f"M5_RT_COV_{m}", 2, 5)

        m += 1

    extra = pd.DataFrame(b.rows)
    if not extra.empty:
        extra["timestamp"] = pd.to_datetime(extra["timestamp"], utc=True, format="ISO8601")
    frame = pd.concat([base_frame, extra], ignore_index=True).sort_values("timestamp", kind="stable").reset_index(drop=True)
    truth = {**truth, **b.truth}
    archetypes = {**base_meta["archetypes"], **b.archetypes}

    meta = {
        "generator": "v5_synthetic_internal",
        "warning": "SYNTHETIC_INTERNAL: Do not report as real banking performance.",
        "seed": seed,
        "base_generator": base_meta["generator"],
        "heldout_archetype": heldout_archetype,
        "only_seen": only_seen,
        "unseen_accounts": unseen_accounts,
        "archetypes": dict(sorted(archetypes.items())),
        "archetype_counts": dict(sorted(Counter(archetypes.values()).items())),
        "num_accounts": len(truth),
        "num_mule_accounts": int(sum(truth.values())),
        "num_transactions": int(len(frame)),
    }
    return frame, truth, meta

# --- evaluation/leak_audit.py ---
"""Single-feature leak audit for the synthetic cohorts.

The audit ranks every candidate feature and every engine score by univariate
ROC-AUC. A feature with AUC near 1.0 means the synthetic label can be recovered
from that one column, which is a generator tell rather than evidence that a
detector generalises.

This module only describes the data. It never tunes a detector and never uses a
test-window label to change anything. The audit table is produced on the
train + validation windows so a later generator can be fixed without touching
the final test score.
"""

from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from ml.graph import BEHAVIORAL_FEATURES, BehavioralAnomalyDetector
from ml.graph import FinancialGraphEngine, GraphContext


TELL_EXPLANATIONS: dict[str, str] = {
    "account_id_labelled": "Account id embeds a MULE/LEGIT token, so an id-aware model can read the label.",
    "tx_id_labelled_fraction": "Transaction ids embed MULE/LEGIT/archetype words.",
    "device_id_labelled": "Device ids embed MULE/LEGIT/SYNDICATE words.",
    "tx_count": "Archetypes use fixed transaction counts (velocity ~20, structuring ~13) while routine accounts use 3-12.",
    "unique_counterparties": "Archetype degree is fixed by construction (fan-in 6-9, fan-out 6, cycle 2).",
    "send_recv_ratio": "Mule archetypes are built as near pass-through, so sent/received amount separates them from salaried accounts.",
    "tx_velocity_per_day": "Mule bursts are placed in the last 1-3 days of the window while routine activity is spread over 7 days.",
    "max_amount_ratio": "Mule flows use one large funding transfer followed by many similar disbursements.",
    "amount_std": "Structuring uses 12 near-identical amounts, so the standard deviation is unusually small.",
    "amount_cv": "Same as amount_std: the amount distribution shape follows the archetype.",
    "same_amount_fraction": "Structuring and velocity archetypes reuse near-identical amounts.",
    "round_amount_fraction": "Mule funding and structuring amounts are round or just below a round limit; routine spend is exponential.",
    "round_1000_fraction": "Large mule funding transfers are round thousands; legitimate salaries are not.",
    "activity_span_days": "Mule activity is compressed into a short burst, legitimate activity spans most of the week.",
    "median_gap_minutes": "Archetype events are emitted at fixed minute offsets.",
    "min_gap_minutes": "Archetype events are emitted at fixed minute offsets.",
    "distinct_hours": "Bursty mule activity occupies fewer distinct hours.",
    "night_tx_ratio": "Archetype base timestamps are drawn from a uniform window, not a realistic hour-of-day profile.",
    "weekend_fraction": "Weekend share follows the random base timestamp, not a realistic calendar.",
    "burstiness": "Fixed inter-arrival spacing makes mule sequences more regular than ordinary spending.",
    "timestamp_second_zero_fraction": "Archetype timestamps share a base second and then add whole minutes.",
    "in_out_amount_ratio": "Near pass-through archetypes send almost exactly what they receive.",
    "net_flow_ratio": "Mule accounts are net pass-through, legitimate accounts retain salary.",
    "send_fraction": "Mule archetypes are either all-outbound (velocity, structuring) or balanced (pass-through).",
    "tx_per_counterparty": "Repeated payments to few counterparties is an archetype convention.",
    "counterparty_per_tx": "Degree relative to transaction count is fixed per archetype.",
    "in_degree": "Graph degree is the archetype shape.",
    "out_degree": "Graph degree is the archetype shape.",
    "in_transactions": "Transaction count per direction is fixed by the archetype.",
    "out_transactions": "Transaction count per direction is fixed by the archetype.",
    "in_repeat_ratio": "Archetype counterparties repeat at a fixed rate.",
    "out_repeat_ratio": "Archetype counterparties repeat at a fixed rate.",
    "shared_devices": "Device sharing is assigned per archetype, not by observed behaviour.",
    "shared_device_accounts": "Device sharing is assigned per archetype, not by observed behaviour.",
}

ENGINE_EXPLANATIONS: dict[str, str] = {
    "XGBoost": "Supervised model fitted on the generated labels; it can combine the generator's archetype conventions.",
    "Plain Isolation Forest": "Unsupervised model fitted on the same behavioural features that encode the archetypes.",
    "AEGIS Temporal": "Rule engine with fixed velocity/structuring thresholds that match the archetype design.",
    "AEGIS Behavioral": "Isolation Forest behavioural score built from the same eight features.",
    "AEGIS Graph": "Topology rules built from the same degree shapes.",
    "AEGIS Threat Memory": "Synthetic seed records and generated account fingerprints.",
    "AEGIS Fusion": "Weighted combination of the engines above.",
}


def _mask_for_account(df: pd.DataFrame, account: str) -> pd.Series:
    return (df["sender_account_id"] == account) | (df["receiver_account_id"] == account)


def _safe_ratio(numerator: float, denominator: float) -> float:
    return float(numerator) / float(denominator) if denominator else 0.0


def _entropy(values: Iterable[float]) -> float:
    array = np.asarray([value for value in values if value > 0], dtype=float)
    if array.size == 0:
        return 0.0
    probabilities = array / array.sum()
    return float(-np.sum(probabilities * np.log(probabilities + 1e-12)))


def account_features(
    df: pd.DataFrame,
    account: str,
    *,
    detector: BehavioralAnomalyDetector | None = None,
    context: GraphContext | None = None,
) -> dict[str, float]:
    """All audited features for one account, including obvious ID tells."""
    detector = detector or BehavioralAnomalyDetector()
    base = detector.extract_features(account, df)
    row: dict[str, float] = {name: float(base[name]) for name in BEHAVIORAL_FEATURES}

    account_df = df[_mask_for_account(df, account)]
    if account_df.empty:
        row.update({key: 0.0 for key in TELL_EXPLANATIONS if key not in row})
        return row

    sends = account_df[account_df["sender_account_id"] == account]
    receives = account_df[account_df["receiver_account_id"] == account]
    amounts = account_df["amount"].astype(float)
    timestamps = pd.to_datetime(account_df["timestamp"], utc=True).sort_values()
    gaps = timestamps.diff().dt.total_seconds().dropna() / 60.0

    total_sent = float(sends["amount"].sum()) if not sends.empty else 0.0
    total_received = float(receives["amount"].sum()) if not receives.empty else 0.0
    counterparties = set(sends["receiver_account_id"]).union(set(receives["sender_account_id"]))
    counterparties.discard(account)

    amount_values = amounts.to_numpy(dtype=float)
    mean_amount = float(amount_values.mean()) if amount_values.size else 0.0
    std_amount = float(amount_values.std(ddof=0)) if amount_values.size else 0.0
    p95 = float(np.percentile(amount_values, 95)) if amount_values.size else 0.0
    median = float(np.median(amount_values)) if amount_values.size else 0.0
    modal = float(np.median(amount_values)) if amount_values.size else 0.0
    same_amount = (
        float(np.mean(np.isclose(amount_values, modal, rtol=0.01, atol=1.0)))
        if amount_values.size
        else 0.0
    )
    round_amount = (
        float(np.mean(np.isclose(np.mod(amount_values, 100.0), 0.0)))
        if amount_values.size
        else 0.0
    )
    round_1000 = (
        float(np.mean(np.isclose(np.mod(amount_values, 1000.0), 0.0)))
        if amount_values.size
        else 0.0
    )
    span_days = (
        float((timestamps.max() - timestamps.min()).total_seconds() / 86_400.0)
        if len(timestamps) > 1
        else 0.0
    )
    gap_mean = float(gaps.mean()) if not gaps.empty else 0.0
    gap_std = float(gaps.std(ddof=0)) if not gaps.empty else 0.0
    hours = timestamps.dt.hour
    weekend = timestamps.dt.weekday >= 5
    seconds = timestamps.dt.second

    tx_ids = account_df["transaction_id"].astype(str)
    device_ids = account_df["device_id"].astype(str) if "device_id" in account_df else pd.Series([], dtype=str)
    label_tokens = ("MULE", "LEGIT", "FANIN", "PASSTHROUGH", "CYCLE", "FANOUT", "VELOCITY", "STRUCTURE")
    account_label = any(token in str(account).upper() for token in label_tokens)
    tx_label_fraction = float(
        np.mean([any(token in value.upper() for token in label_tokens) for value in tx_ids])
    ) if len(tx_ids) else 0.0
    device_label = any(
        any(token in value.upper() for token in label_tokens) for value in device_ids
    ) if len(device_ids) else False

    row.update(
        {
            "activity_span_days": span_days,
            "median_gap_minutes": float(gaps.median()) if not gaps.empty else 0.0,
            "min_gap_minutes": float(gaps.min()) if not gaps.empty else 0.0,
            "distinct_hours": float(hours.nunique()),
            "night_tx_ratio": float(((hours < 6) | (hours >= 22)).mean()),
            "weekend_fraction": float(weekend.mean()),
            "round_amount_fraction": round_amount,
            "round_1000_fraction": round_1000,
            "same_amount_fraction": same_amount,
            "amount_cv": _safe_ratio(std_amount, mean_amount),
            "amount_p95_over_median": _safe_ratio(p95, median),
            "in_out_amount_ratio": _safe_ratio(total_received, total_sent),
            "net_flow_ratio": _safe_ratio(total_received - total_sent, total_received + total_sent),
            "send_fraction": _safe_ratio(len(sends), len(account_df)),
            "tx_per_counterparty": _safe_ratio(len(account_df), len(counterparties)),
            "counterparty_per_tx": _safe_ratio(len(counterparties), len(account_df)),
            "burstiness": _safe_ratio(gap_std, gap_mean),
            "timestamp_second_zero_fraction": float((seconds == 0).mean()),
            "account_id_labelled": float(account_label),
            "tx_id_labelled_fraction": tx_label_fraction,
            "device_id_labelled": float(device_label),
        }
    )

    if context is not None:
        graph_features = context.account_features(account)
        row.update({key: float(value) for key, value in graph_features.items()})

    return row


def feature_table(
    df: pd.DataFrame,
    truth: Mapping[str, bool],
    *,
    context: GraphContext | None = None,
) -> pd.DataFrame:
    """One row per labelled account, all audited features plus the label."""
    detector = BehavioralAnomalyDetector()
    if context is None:
        context = FinancialGraphEngine().build_context(df)
    rows: list[dict[str, Any]] = []
    for account, is_mule in truth.items():
        features = account_features(df, account, detector=detector, context=context)
        features["account"] = account
        features["is_mule"] = bool(is_mule)
        rows.append(features)
    return pd.DataFrame(rows)


def univariate_auc(
    table: pd.DataFrame,
    *,
    label_column: str = "is_mule",
) -> dict[str, dict[str, Any]]:
    """ROC-AUC of every numeric column against the label.

    AUC is reported in the direction of the raw value. ``strength`` is
    ``max(AUC, 1-AUC)`` and ``direction`` says whether higher or lower values
    lean mule, so a feature is not hidden by being inverted.
    """
    labels = table[label_column].astype(int).to_numpy()
    output: dict[str, dict[str, Any]] = {}
    for column in table.columns:
        if column in {label_column, "account"}:
            continue
        values = pd.to_numeric(table[column], errors="coerce").to_numpy(dtype=float)
        if not np.all(np.isfinite(values)) or values.std() == 0.0:
            continue
        if labels.sum() == 0 or labels.sum() == len(labels):
            continue
        auc = float(roc_auc_score(labels, values))
        output[column] = {
            "auc": round(auc, 6),
            "strength": round(max(auc, 1.0 - auc), 6),
            "direction": "higher_is_mule" if auc >= 0.5 else "lower_is_mule",
        }
    return output


ID_TOKEN_FEATURES: tuple[str, ...] = (
    "account_id_labelled",
    "tx_id_labelled_fraction",
    "device_id_labelled",
)


def constant_columns(
    table: pd.DataFrame,
    *,
    label_column: str = "is_mule",
) -> list[dict[str, Any]]:
    """Report columns that carry no account-level variation.

    ``univariate_auc`` skips zero-variance columns because AUC is undefined.
    That is exactly how a hard identifier leak can hide: if every account id
    contains a ``MULE``/``LEGIT`` token, ``account_id_labelled`` is constant
    ``1.0``. A constant ``0.0`` means no label token was found in any id.
    """
    rows: list[dict[str, Any]] = []
    for column in table.columns:
        if column in {label_column, "account"}:
            continue
        values = pd.to_numeric(table[column], errors="coerce").to_numpy(dtype=float)
        if values.size == 0 or not np.all(np.isfinite(values)):
            continue
        if float(np.max(values) - np.min(values)) != 0.0:
            continue
        value = float(values[0])
        is_id_token = column in ID_TOKEN_FEATURES
        rows.append(
            {
                "feature": column,
                "value": round(value, 6),
                "id_token_feature": is_id_token,
                "leak": bool(is_id_token and value > 0.0),
                "note": TELL_EXPLANATIONS.get(
                    column,
                    "Constant column; it carries no account-level variation.",
                ),
            }
        )
    return sorted(rows, key=lambda item: (not item["leak"], item["feature"]))


def high_leak_features(
    aucs: Mapping[str, Mapping[str, Any]],
    *,
    threshold: float = 0.95,
) -> list[dict[str, Any]]:
    """Features whose univariate separation crosses ``threshold``."""
    rows: list[dict[str, Any]] = []
    for name, values in aucs.items():
        if values["strength"] >= threshold:
            rows.append(
                {
                    "feature": name,
                    "auc": values["auc"],
                    "strength": values["strength"],
                    "direction": values["direction"],
                    "explanation": TELL_EXPLANATIONS.get(
                        name, "Generator convention; inspect the feature definition."
                    ),
                }
            )
    return sorted(rows, key=lambda item: (-item["strength"], item["feature"]))


def summarize_engine_scores(
    scores: Mapping[str, Mapping[str, float]],
    truth: Mapping[str, bool],
) -> dict[str, dict[str, Any]]:
    """AUC for each engine score against the same labels."""
    labels = np.asarray([1 if truth[a] else 0 for a in sorted(truth)], dtype=int)
    rows: dict[str, dict[str, Any]] = {}
    for name, score_map in scores.items():
        values = np.asarray([float(score_map[a]) for a in sorted(truth)], dtype=float)
        if labels.sum() == 0 or labels.sum() == len(labels) or values.std() == 0.0:
            rows[name] = {"auc": None, "strength": None, "explanation": ENGINE_EXPLANATIONS.get(name, "")}
            continue
        auc = float(roc_auc_score(labels, values))
        rows[name] = {
            "auc": round(auc, 6),
            "strength": round(max(auc, 1.0 - auc), 6),
            "direction": "higher_is_mule" if auc >= 0.5 else "lower_is_mule",
            "explanation": ENGINE_EXPLANATIONS.get(name, ""),
        }
    return rows

# --- evaluation/signature_free.py ---
"""Signature-free candidate signals (Phase 2.2).

These signals do not encode a known mule archetype. They describe how an
account differs from its peers, how it differs from its own earlier behaviour,
how novel its counterparties are, and what shape its balance flow has.

They are candidates, not deployed fusion components. Selection is done by
leave-one-archetype-out on train/validation only; the final test is never used
to choose one. A signal that does not help is marked experimental.
"""

from dataclasses import dataclass, field
from typing import Iterable

import numpy as np
import pandas as pd

from ml.graph import BEHAVIORAL_FEATURES, BehavioralAnomalyDetector


PEER_FEATURES = (
    "avg_amount",
    "tx_velocity_per_day",
    "send_recv_ratio",
    "unique_counterparties",
)


@dataclass
class PeerModel:
    """Unsupervised peer bands fitted on a training window only."""

    edges: list[float] = field(default_factory=list)
    medians: dict[int, dict[str, float]] = field(default_factory=dict)
    scales: dict[int, dict[str, float]] = field(default_factory=dict)

    def group(self, tx_count: float) -> int:
        if not self.edges:
            return 0
        return int(np.searchsorted(self.edges, tx_count, side="right"))


def _safe(value: float) -> float:
    return float(value) if np.isfinite(value) else 0.0


def _account_frame(df: pd.DataFrame, account: str) -> pd.DataFrame:
    return df[(df["sender_account_id"] == account) | (df["receiver_account_id"] == account)].copy()


def _feature_row(df: pd.DataFrame, account: str, detector: BehavioralAnomalyDetector) -> dict[str, float]:
    base = detector.extract_features(account, df)
    return {name: float(base[name]) for name in BEHAVIORAL_FEATURES}


def fit_peer_model(
    df: pd.DataFrame,
    accounts: Iterable[str],
    *,
    detector: BehavioralAnomalyDetector | None = None,
) -> PeerModel:
    detector = detector or BehavioralAnomalyDetector()
    rows = [_feature_row(df, account, detector) for account in accounts]
    if not rows:
        return PeerModel()
    tx_counts = np.asarray([row["tx_count"] for row in rows], dtype=float)
    edges = sorted({float(np.quantile(tx_counts, q)) for q in (0.2, 0.4, 0.6, 0.8)})
    model = PeerModel(edges=edges)
    groups = [model.group(row["tx_count"]) for row in rows]
    for group in sorted(set(groups)):
        members = [row for row, g in zip(rows, groups) if g == group]
        if len(members) < 5:
            continue
        model.medians[group] = {
            name: float(np.median([row[name] for row in members])) for name in PEER_FEATURES
        }
        model.scales[group] = {}
        for name in PEER_FEATURES:
            values = np.asarray([row[name] for row in members], dtype=float)
            q75, q25 = np.percentile(values, [75, 25])
            model.scales[group][name] = max(float(q75 - q25), 1e-6)
    return model


def peer_deviation(
    df: pd.DataFrame,
    account: str,
    peer: PeerModel,
    *,
    detector: BehavioralAnomalyDetector | None = None,
) -> float:
    detector = detector or BehavioralAnomalyDetector()
    row = _feature_row(df, account, detector)
    group = peer.group(row["tx_count"])
    if group not in peer.medians:
        return 0.0
    z_scores = [
        abs(row[name] - peer.medians[group][name]) / peer.scales[group][name]
        for name in PEER_FEATURES
    ]
    return min(100.0, 18.0 * max(z_scores))


def self_history_deviation(
    df: pd.DataFrame,
    account: str,
    *,
    detector: BehavioralAnomalyDetector | None = None,
) -> float:
    detector = detector or BehavioralAnomalyDetector()
    account_df = _account_frame(df, account)
    if len(account_df) < 4:
        return 0.0
    account_df["timestamp"] = pd.to_datetime(account_df["timestamp"], utc=True)
    account_df = account_df.sort_values("timestamp")
    midpoint = len(account_df) // 2
    early = account_df.iloc[:midpoint]
    late = account_df.iloc[midpoint:]
    early_row = detector.extract_features(account, early)
    late_row = detector.extract_features(account, late)
    changes: list[float] = []
    for name in ("avg_amount", "tx_velocity_per_day", "unique_counterparties"):
        before = float(early_row.get(name, 0.0))
        after = float(late_row.get(name, 0.0))
        if before > 0 and after > 0:
            changes.append(abs(float(np.log(after / before))))
    if not changes:
        return 0.0
    return min(100.0, 30.0 * max(changes))


def counterparty_novelty(
    df: pd.DataFrame,
    account: str,
) -> float:
    account_df = _account_frame(df, account)
    if len(account_df) < 4:
        return 0.0
    account_df["timestamp"] = pd.to_datetime(account_df["timestamp"], utc=True)
    account_df = account_df.sort_values("timestamp")
    sends = account_df[account_df["sender_account_id"] == account]
    receives = account_df[account_df["receiver_account_id"] == account]
    counterparties = pd.concat(
        [
            sends.assign(counterparty=sends["receiver_account_id"]),
            receives.assign(counterparty=receives["sender_account_id"]),
        ]
    )
    if counterparties.empty:
        return 0.0
    midpoint = len(counterparties) // 2
    early = set(counterparties.iloc[:midpoint]["counterparty"])
    late = set(counterparties.iloc[midpoint:]["counterparty"])
    novel = len(late - early) / max(1, len(late))
    counts = counterparties["counterparty"].value_counts(normalize=True).to_numpy(dtype=float)
    entropy = float(-np.sum(counts * np.log(counts + 1e-12)))
    normalised_entropy = entropy / max(1e-6, np.log(max(2, len(counts))))
    return min(100.0, 55.0 * novel + 25.0 * normalised_entropy)


def balance_flow_shape(
    df: pd.DataFrame,
    account: str,
    *,
    detector: BehavioralAnomalyDetector | None = None,
) -> float:
    detector = detector or BehavioralAnomalyDetector()
    account_df = _account_frame(df, account)
    if account_df.empty:
        return 0.0
    account_df["timestamp"] = pd.to_datetime(account_df["timestamp"], utc=True)
    sends = account_df[account_df["sender_account_id"] == account].sort_values("timestamp")
    receives = account_df[account_df["receiver_account_id"] == account].sort_values("timestamp")
    total_sent = float(sends["amount"].sum()) if not sends.empty else 0.0
    total_received = float(receives["amount"].sum()) if not receives.empty else 0.0
    if total_received <= 0 or total_sent <= 0:
        return 0.0

    ratio = total_sent / total_received
    pass_through = max(0.0, 1.0 - abs(np.log(max(ratio, 1e-6))))  # 1.0 at perfect pass-through
    net_flow = abs(total_received - total_sent) / (total_received + total_sent)
    preservation = pass_through * (1.0 - net_flow)

    lags: list[float] = []
    for _, receive in receives.iterrows():
        later = sends[sends["timestamp"] >= receive["timestamp"]]
        if not later.empty:
            lags.append(float((later.iloc[0]["timestamp"] - receive["timestamp"]).total_seconds() / 3600.0))
    short_lag = 0.0
    if lags:
        median_lag = float(np.median(lags))
        short_lag = float(np.exp(-median_lag / 24.0))

    amounts = account_df["amount"].to_numpy(dtype=float)
    round_share = float(np.mean(np.isclose(np.mod(amounts, 100.0), 0.0))) if len(amounts) else 0.0
    return min(
        100.0,
        55.0 * preservation + 25.0 * short_lag + 20.0 * round_share,
    )


def signal_scores(
    df: pd.DataFrame,
    accounts: Iterable[str],
    *,
    peer: PeerModel | None = None,
    detector: BehavioralAnomalyDetector | None = None,
) -> dict[str, dict[str, float]]:
    """Return all four signature-free signals as account -> 0-100 scores."""
    detector = detector or BehavioralAnomalyDetector()
    accounts = list(accounts)
    peer = peer or fit_peer_model(df, accounts, detector=detector)
    return {
        "peer_deviation": {
            account: round(peer_deviation(df, account, peer, detector=detector), 4)
            for account in accounts
        },
        "self_history_deviation": {
            account: round(self_history_deviation(df, account, detector=detector), 4)
            for account in accounts
        },
        "counterparty_novelty": {
            account: round(counterparty_novelty(df, account), 4) for account in accounts
        },
        "balance_flow_shape": {
            account: round(balance_flow_shape(df, account, detector=detector), 4)
            for account in accounts
        },
    }

# --- evaluation/scientific_validation.py ---
"""AEGIS - Scientific ML Validation, Baseline Comparison, Calibration & XAI Benchmark (Phases 5-7).

All evaluations obey strict anti-leakage rules:
- Chronological split: train window precedes validation window, which precedes test window.
- Supervised models & unsupervised IsolationForest refit ONLY on train data.
- Probability calibrators & operating thresholds fit ONLY on validation data.
- Test metrics are computed in a single frozen forward pass.
- Synthetic generator provenance (`generator_v3_1`) is always labelled explicitly;
  zero real-world banking accuracy is claimed when public/bank datasets are absent.
"""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score
from sklearn.preprocessing import StandardScaler
import xgboost as xgb

from ml.graph import BEHAVIORAL_FEATURES, BehavioralAnomalyDetector
from ml.evaluation import expected_calibration_error, fit_calibrator
from ml.evaluation import STRUCTURING_NO_TOPOLOGY
from ml.evaluation import generate_v31_dataset
from ml.evaluation import precision_at_k, recall_at_k, select_threshold_for_fpr
from ml.evaluation import verify_temporal_entity_split
from ml.graph import SHAPExplainabilityEngine
from ml.graph import evaluate_xai_fidelity
from ml.fusion import EvidenceFusionEngine
from ml.graph import FinancialGraphEngine
from ml.temporal import TemporalAnalysisEngine


def _extract_feature_matrix(
    df: pd.DataFrame, accounts: list[str], detector: BehavioralAnomalyDetector
) -> pd.DataFrame:
    rows = []
    for acc in accounts:
        feat = detector.extract_features(acc, df)
        rows.append({"account_id": acc, **{f: float(feat[f]) for f in BEHAVIORAL_FEATURES}})
    return pd.DataFrame(rows)


def _score_aegis_layers(
    df: pd.DataFrame,
    accounts: list[str],
    beh_detector: BehavioralAnomalyDetector,
) -> dict[str, dict[str, float]]:
    temp_engine = TemporalAnalysisEngine()
    graph_engine = FinancialGraphEngine()
    fusion = EvidenceFusionEngine()
    ctx = graph_engine.build_context(df)

    scores: dict[str, dict[str, float]] = {
        "temporal_only": {},
        "behavioral_only": {},
        "graph_only": {},
        "temporal_behavioral": {},
        "temporal_graph": {},
        "behavioral_graph": {},
        "aegis_full_fusion": {},
    }
    for acc in accounts:
        t_res = temp_engine.analyze_rules(acc, df)
        t_score = float(t_res[0])
        b_ev = beh_detector.assess_account(acc, df)
        b_score = float(b_ev.behavioral_score)
        g_ev = graph_engine.analyze_account(acc, df, context=ctx)
        g_score = float(g_ev.network_risk_score)

        scores["temporal_only"][acc] = t_score
        scores["behavioral_only"][acc] = b_score
        scores["graph_only"][acc] = g_score
        scores["temporal_behavioral"][acc] = float(
            fusion.fuse(
                acc,
                temporal_score=t_score,
                behavioral_score=b_score,
                available_layers={
                    "temporal": True,
                    "behavioral": True,
                    "graph": False,
                    "historical": False,
                    "contextual": False,
                },
            ).composite_score
        )
        scores["temporal_graph"][acc] = float(
            fusion.fuse(
                acc,
                temporal_score=t_score,
                graph_score=g_score,
                available_layers={
                    "temporal": True,
                    "behavioral": False,
                    "graph": True,
                    "historical": False,
                    "contextual": False,
                },
            ).composite_score
        )
        scores["behavioral_graph"][acc] = float(
            fusion.fuse(
                acc,
                behavioral_score=b_score,
                graph_score=g_score,
                available_layers={
                    "temporal": False,
                    "behavioral": True,
                    "graph": True,
                    "historical": False,
                    "contextual": False,
                },
            ).composite_score
        )
        scores["aegis_full_fusion"][acc] = float(
            fusion.fuse(
                acc,
                temporal_score=t_score,
                behavioral_score=b_score,
                graph_score=g_score,
                available_layers={
                    "temporal": True,
                    "behavioral": True,
                    "graph": True,
                    "historical": False,
                    "contextual": False,
                },
            ).composite_score
        )
    return scores


def _eval_binary(
    y_true: dict[str, bool],
    val_scores: dict[str, float],
    test_scores: dict[str, float],
    val_truth: dict[str, bool],
) -> dict[str, Any]:
    accounts = sorted(y_true)
    y_arr = np.asarray([1 if y_true[a] else 0 for a in accounts], dtype=int)
    s_arr = np.asarray([float(test_scores[a]) for a in accounts], dtype=float)
    roc = float(roc_auc_score(y_arr, s_arr)) if len(np.unique(y_arr)) > 1 else 0.0
    pr = float(average_precision_score(y_arr, s_arr)) if len(np.unique(y_arr)) > 1 else 0.0
    threshold = float(select_threshold_for_fpr(val_truth, val_scores, target_fpr=0.05))
    preds = (s_arr >= threshold).astype(int)
    tp = int(np.sum((preds == 1) & (y_arr == 1)))
    fp = int(np.sum((preds == 1) & (y_arr == 0)))
    pos = int(y_arr.sum())
    neg = int(len(y_arr) - pos)
    return {
        "roc_auc": round(roc, 4),
        "pr_auc": round(pr, 4),
        "f1_at_val_5pct_fpr": round(float(f1_score(y_arr, preds, zero_division=0)), 4),
        "recall_at_val_5pct_fpr": round(tp / pos if pos else 0.0, 4),
        "fpr_realized": round(fp / neg if neg else 0.0, 4),
        "precision_at_10": round(float(precision_at_k(y_true, test_scores, 10) or 0.0), 4),
        "recall_at_10": round(float(recall_at_k(y_true, test_scores, 10) or 0.0), 4),
    }


def _fit_in_memory_iforest(train_feat: pd.DataFrame, seed: int) -> BehavioralAnomalyDetector:
    det = BehavioralAnomalyDetector(model_dir=None)
    det.model = IsolationForest(n_estimators=100, contamination=0.15, random_state=seed, n_jobs=1)
    det.model.fit(train_feat[BEHAVIORAL_FEATURES].to_numpy(dtype=float))
    det.is_trained = True
    det.degraded = False
    det.model_status = "VALIDATION_REFIT_IN_MEMORY"
    return det


def run_single_seed_experiment(
    *,
    seed: int = 20260101,
    num_legit: int = 120,
    num_mule: int = 30,
    unseen_holdout: str | None = STRUCTURING_NO_TOPOLOGY,
) -> dict[str, Any]:
    base_end = datetime(2026, 9, 30, 0, 0, tzinfo=timezone.utc)
    # Disjoint chronological windows: train [-21d..-14d], val [-14d..-7d], test [-7d..0d]
    tr_df, tr_truth, _ = generate_v31_dataset(
        num_legit=num_legit,
        num_mule=num_mule,
        seed=seed,
        end_time=base_end - timedelta(days=14),
        namespace=f"TR{seed}",
        lookback_days=6.5,
        archetypes=[a for a in ("fanin_sweep", "cycle_ring", "fanout_dispersal", "rapid_passthrough", "velocity_no_topology") if a != unseen_holdout],
    )
    va_df, va_truth, _ = generate_v31_dataset(
        num_legit=max(60, num_legit // 2),
        num_mule=max(15, num_mule // 2),
        seed=seed + 1000,
        end_time=base_end - timedelta(days=7),
        namespace=f"VA{seed}",
        lookback_days=6.5,
        archetypes=[a for a in ("fanin_sweep", "cycle_ring", "fanout_dispersal", "rapid_passthrough", "velocity_no_topology") if a != unseen_holdout],
    )
    te_df, te_truth, te_meta = generate_v31_dataset(
        num_legit=max(60, num_legit // 2),
        num_mule=max(15, num_mule // 2),
        seed=seed + 2000,
        end_time=base_end,
        namespace=f"TE{seed}",
        lookback_days=6.5,
        force_archetype=unseen_holdout,
        heldout_archetype=unseen_holdout,
    )

    split_audit = verify_temporal_entity_split(tr_df, va_df, te_df)
    if not split_audit["valid"]:
        raise AssertionError(f"Temporal/entity split violation: {split_audit['errors']}")

    tr_acc = sorted(tr_truth)
    va_acc = sorted(va_truth)
    te_acc = sorted(te_truth)

    raw_extractor = BehavioralAnomalyDetector(model_dir=None)
    X_tr_df = _extract_feature_matrix(tr_df, tr_acc, raw_extractor)
    X_va_df = _extract_feature_matrix(va_df, va_acc, raw_extractor)
    X_te_df = _extract_feature_matrix(te_df, te_acc, raw_extractor)

    iforest_det = _fit_in_memory_iforest(X_tr_df, seed)

    val_aegis = _score_aegis_layers(va_df, va_acc, iforest_det)
    te_aegis = _score_aegis_layers(te_df, te_acc, iforest_det)

    # Train supervised baselines STRICTLY on train feature matrix
    X_tr = X_tr_df[BEHAVIORAL_FEATURES].to_numpy(dtype=float)
    y_tr = np.asarray([1 if tr_truth[a] else 0 for a in tr_acc], dtype=int)
    X_va = X_va_df[BEHAVIORAL_FEATURES].to_numpy(dtype=float)
    X_te = X_te_df[BEHAVIORAL_FEATURES].to_numpy(dtype=float)

    scaler = StandardScaler()
    X_tr_sc = scaler.fit_transform(X_tr)
    X_va_sc = scaler.transform(X_va)
    X_te_sc = scaler.transform(X_te)

    lr = LogisticRegression(max_iter=2000, class_weight="balanced", random_state=seed)
    lr.fit(X_tr_sc, y_tr)
    rf = RandomForestClassifier(
        n_estimators=120, max_depth=8, class_weight="balanced", random_state=seed, n_jobs=1
    )
    rf.fit(X_tr, y_tr)
    pos_cnt = max(1, int(y_tr.sum()))
    neg_cnt = max(1, int(len(y_tr) - pos_cnt))
    xgb_clf = xgb.XGBClassifier(
        n_estimators=120,
        max_depth=4,
        learning_rate=0.08,
        scale_pos_weight=neg_cnt / pos_cnt,
        subsample=0.9,
        colsample_bytree=0.9,
        eval_metric="logloss",
        random_state=seed,
        n_jobs=1,
    )
    xgb_clf.fit(X_tr, y_tr)

    model_scores_val = {
        **val_aegis,
        "baseline_logistic_regression": {
            a: float(p) for a, p in zip(va_acc, lr.predict_proba(X_va_sc)[:, 1])
        },
        "baseline_random_forest": {
            a: float(p) for a, p in zip(va_acc, rf.predict_proba(X_va)[:, 1])
        },
        "baseline_xgboost": {
            a: float(p) for a, p in zip(va_acc, xgb_clf.predict_proba(X_va)[:, 1])
        },
    }
    model_scores_test = {
        **te_aegis,
        "baseline_logistic_regression": {
            a: float(p) for a, p in zip(te_acc, lr.predict_proba(X_te_sc)[:, 1])
        },
        "baseline_random_forest": {
            a: float(p) for a, p in zip(te_acc, rf.predict_proba(X_te)[:, 1])
        },
        "baseline_xgboost": {
            a: float(p) for a, p in zip(te_acc, xgb_clf.predict_proba(X_te)[:, 1])
        },
    }

    metrics_table = {
        name: _eval_binary(te_truth, model_scores_val[name], model_scores_test[name], va_truth)
        for name in model_scores_test
    }

    # Probability calibration evaluation (validation-only Platt & Isotonic vs raw index / 100)
    va_y_arr = np.asarray([1 if va_truth[a] else 0 for a in va_acc], dtype=int)
    te_y_arr = np.asarray([1 if te_truth[a] else 0 for a in te_acc], dtype=int)
    va_raw = np.asarray([val_aegis["aegis_full_fusion"][a] for a in va_acc], dtype=float)
    te_raw = np.asarray([te_aegis["aegis_full_fusion"][a] for a in te_acc], dtype=float)
    te_uncal_prob = np.clip(te_raw / 100.0, 0.0, 1.0)

    platt = fit_calibrator(va_raw, va_y_arr, method="platt", seed=seed)
    iso = fit_calibrator(va_raw, va_y_arr, method="isotonic", seed=seed)
    te_platt_prob = platt.predict(te_raw)
    te_iso_prob = iso.predict(te_raw)

    calibration_report = {
        "uncalibrated_index_div_100": {
            "brier": round(float(np.mean((te_uncal_prob - te_y_arr) ** 2)), 6),
            "ece": expected_calibration_error(te_y_arr, te_uncal_prob),
        },
        "platt_validation_fitted": {
            "brier": round(float(np.mean((te_platt_prob - te_y_arr) ** 2)), 6),
            "ece": expected_calibration_error(te_y_arr, te_platt_prob),
        },
        "isotonic_validation_fitted": {
            "brier": round(float(np.mean((te_iso_prob - te_y_arr) ** 2)), 6),
            "ece": expected_calibration_error(te_y_arr, te_iso_prob),
        },
    }

    # XAI fidelity check on top-risk test mule
    top_mule = max(
        [a for a in te_acc if te_truth[a]],
        key=lambda a: te_aegis["aegis_full_fusion"][a],
    )
    shap_engine = SHAPExplainabilityEngine(behavioral_detector=iforest_det)
    exp = shap_engine.explain_account(top_mule, te_df)
    xai_fidelity = evaluate_xai_fidelity(
        iforest_det, top_mule, te_df, exp, background_features_df=X_tr_df, seed=seed
    )

    return {
        "seed": seed,
        "dataset": "synthetic_generator_v3_1",
        "unseen_test_archetype": unseen_holdout,
        "split_verification": split_audit,
        "test_positives": int(te_y_arr.sum()),
        "test_total": int(len(te_y_arr)),
        "models": metrics_table,
        "calibration": calibration_report,
        "xai_fidelity": xai_fidelity,
        "unseen_count": len(te_meta.get("unseen_accounts", ())),
    }


def run_multi_seed_validation(
    seeds: list[int] | None = None,
    *,
    num_legit: int = 120,
    num_mule: int = 30,
    output_json: Path | None = None,
) -> dict[str, Any]:
    chosen_seeds = seeds or [20260101, 20260102, 20260103]
    runs = [
        run_single_seed_experiment(seed=s, num_legit=num_legit, num_mule=num_mule)
        for s in chosen_seeds
    ]
    model_names = list(runs[0]["models"].keys())
    summary: dict[str, Any] = {}
    for m in model_names:
        rocs = [r["models"][m]["roc_auc"] for r in runs]
        prs = [r["models"][m]["pr_auc"] for r in runs]
        f1s = [r["models"][m]["f1_at_val_5pct_fpr"] for r in runs]
        recs = [r["models"][m]["recall_at_val_5pct_fpr"] for r in runs]
        p10s = [r["models"][m]["precision_at_10"] for r in runs]
        summary[m] = {
            "roc_auc_mean": round(float(np.mean(rocs)), 4),
            "roc_auc_std": round(float(np.std(rocs)), 4),
            "pr_auc_mean": round(float(np.mean(prs)), 4),
            "pr_auc_std": round(float(np.std(prs)), 4),
            "f1_mean": round(float(np.mean(f1s)), 4),
            "recall_at_5pct_fpr_mean": round(float(np.mean(recs)), 4),
            "precision_at_10_mean": round(float(np.mean(p10s)), 4),
        }

    cal_summary = {}
    for cal_key in ("uncalibrated_index_div_100", "platt_validation_fitted", "isotonic_validation_fitted"):
        briers = [r["calibration"][cal_key]["brier"] for r in runs]
        eces = [r["calibration"][cal_key]["ece"] for r in runs]
        cal_summary[cal_key] = {
            "brier_mean": round(float(np.mean(briers)), 6),
            "ece_mean": round(float(np.mean(eces)), 6),
        }

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "warning": (
            "Executed on synthetic generator V3.1 cohorts ONLY. Real bank / licensed public datasets "
            "(IBM AML, PaySim, Elliptic) are not present locally; real-world performance is UNVERIFIED."
        ),
        "seeds": chosen_seeds,
        "summary_by_model": summary,
        "calibration_summary": cal_summary,
        "runs": runs,
    }
    if output_json is not None:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        output_json.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload
