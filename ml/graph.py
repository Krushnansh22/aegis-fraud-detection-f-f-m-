"""Graph intelligence, behavioural anomaly detection, explainability and live GNN serving."""
from __future__ import annotations

# --- behavioral/detector.py ---
"""
AEGIS - Unsupervised Behavioral Anomaly Detection Engine
Architecture:
- Multi-dimensional behavioral feature extraction per account
- Unsupervised Isolation Forest model (scikit-learn)
- Verified artifact loading with SHA-256 provenance
- Explicit degraded mode when no verified artifact exists
- Structured behavioral evidence emission

The detector never trains on the batch it is scoring. Training is an explicit
operation (scripts/train_models.py or a caller that owns a labelled corpus).
"""

import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from ml.fusion import EvidenceItem, EvidenceSourceType, EvidenceSeverity
from ml.registry import (
    MODEL_DIR,
    artifact_paths,
    atomic_write_json,
    build_manifest,
    verify_artifact,
)


BEHAVIORAL_FEATURES = [
    "tx_count",
    "avg_amount",
    "amount_std",
    "send_recv_ratio",
    "unique_counterparties",
    "tx_velocity_per_day",
    "max_amount_ratio",
    "weekend_tx_ratio",
]


@dataclass
class BehavioralEvidence:
    account_id: str
    behavioral_score: float = 0.0
    is_anomalous: bool = False
    raw_anomaly_score: float = 0.0
    extracted_features: dict[str, float] = field(default_factory=dict)
    evidence_items: list[EvidenceItem] = field(default_factory=list)
    confidence: float = 0.90
    model_version: str = "1.0.0"
    model_status: str = "UNTRAINED"
    degraded: bool = True
    degraded_reason: str = ""
    provenance: dict[str, Any] = field(default_factory=dict)


class BehavioralAnomalyDetector:
    def __init__(self, model_dir: str | None = None):
        self.model_dir = str(Path(model_dir).resolve()) if model_dir else str(MODEL_DIR)
        self.model_path, self.meta_path = artifact_paths(
            self.model_dir, "isolation_forest.joblib", "isolation_forest_meta.json"
        )
        self.version = "1.0.0"
        self.model = IsolationForest(
            n_estimators=100,
            contamination=0.15,
            random_state=42,
            n_jobs=-1,
        )
        self.is_trained = False
        self.model_status = "UNTRAINED"
        self.degraded = True
        self.degraded_reason = "No verified Isolation Forest artifact loaded."
        self.provenance: dict[str, Any] = {}
        self._load_verified()

    def _load_verified(self) -> None:
        status = verify_artifact(self.model_path, self.meta_path)
        self.provenance = status.to_dict()
        if status.status != "VERIFIED":
            self.is_trained = False
            self.model_status = status.status
            self.degraded = True
            self.degraded_reason = status.reason
            return
        try:
            loaded = joblib.load(self.model_path)
            if not hasattr(loaded, "decision_function"):
                raise TypeError("artifact is not an IsolationForest-like model")
            self.model = loaded
            self.is_trained = True
            self.model_status = "VERIFIED"
            self.degraded = False
            self.degraded_reason = ""
        except Exception as exc:
            self.is_trained = False
            self.model_status = "CORRUPT_ARTIFACT"
            self.degraded = True
            self.degraded_reason = f"Artifact failed to load ({type(exc).__name__})."

    def extract_features(self, account_id: str, df: pd.DataFrame) -> dict[str, float]:
        if df.empty:
            return {f: 0.0 for f in BEHAVIORAL_FEATURES}

        sends = df[df["sender_account_id"] == account_id]
        recvs = df[df["receiver_account_id"] == account_id]
        acc_txs = pd.concat([sends, recvs]).drop_duplicates(subset=["transaction_id"])

        if acc_txs.empty:
            return {f: 0.0 for f in BEHAVIORAL_FEATURES}

        amounts = acc_txs["amount"].astype(float)
        total_tx = len(acc_txs)
        total_sent = float(sends["amount"].sum()) if not sends.empty else 0.0
        total_recv = float(recvs["amount"].sum()) if not recvs.empty else 0.0

        counterparties = set(sends["receiver_account_id"]).union(set(recvs["sender_account_id"]))
        counterparties.discard(account_id)

        # Timestamps for velocity
        ts = pd.to_datetime(acc_txs["timestamp"])
        days = max(1.0, (ts.max() - ts.min()).total_seconds() / 86400.0)
        velocity = total_tx / days

        weekend_count = (ts.dt.weekday >= 5).sum()
        max_amt = float(amounts.max()) if not amounts.empty else 0.0
        mean_amt = float(amounts.mean()) if not amounts.empty else 0.0

        return {
            "tx_count": float(total_tx),
            "avg_amount": round(mean_amt, 2),
            "amount_std": round(float(amounts.std()) if total_tx > 1 else 0.0, 2),
            "send_recv_ratio": round(total_sent / (total_recv + 1.0), 3),
            "unique_counterparties": float(len(counterparties)),
            "tx_velocity_per_day": round(velocity, 2),
            "max_amount_ratio": round(max_amt / (mean_amt + 1.0), 2),
            "weekend_tx_ratio": round(weekend_count / max(1, total_tx), 3),
        }

    def train(self, df: pd.DataFrame, dataset_name: str = "caller_provided") -> dict[str, Any]:
        """Explicit training entry point. Never called during scoring."""
        accounts = list(set(df["sender_account_id"]).union(set(df["receiver_account_id"])))
        if len(accounts) < 10:
            return {"status": "SKIPPED", "reason": "Need at least 10 accounts to train Isolation Forest"}

        feat_list = []
        for acc in accounts:
            feat_dict = self.extract_features(acc, df)
            feat_list.append([feat_dict[f] for f in BEHAVIORAL_FEATURES])

        X = np.array(feat_list)
        self.model.fit(X)
        self.is_trained = True

        fd, tmp_path = tempfile.mkstemp(dir=self.model_dir, suffix=".joblib.tmp")
        os.close(fd)
        try:
            joblib.dump(self.model, tmp_path)
            os.replace(tmp_path, self.model_path)
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

        manifest = build_manifest(
            self.model_path,
            model_name="Unsupervised Behavioral Anomaly Detector",
            version=self.version,
            model_type="scikit-learn IsolationForest",
            training={
                "dataset_name": dataset_name,
                "samples": len(accounts),
                "features": BEHAVIORAL_FEATURES,
                "feature_matrix_sha256": __import__("hashlib").sha256(X.tobytes()).hexdigest(),
                "contamination": 0.15,
                "n_estimators": 100,
            },
        )
        atomic_write_json(self.meta_path, manifest)
        self.model_status = "VERIFIED"
        self.degraded = False
        self.degraded_reason = ""
        self.provenance = verify_artifact(self.model_path, self.meta_path).to_dict()

        return {
            "status": "TRAINED",
            "model": "IsolationForest",
            "samples": len(accounts),
            "features": BEHAVIORAL_FEATURES,
            "version": self.version,
            "artifact": str(self.model_path),
            "metadata": str(self.meta_path),
        }

    def fit_in_memory(
        self,
        df: pd.DataFrame,
        dataset_name: str = "eval_train_window",
    ) -> dict[str, Any]:
        """Fit an evaluation-only Isolation Forest without writing artifacts.

        This exists so an out-of-time evaluation can refit the unsupervised
        model on the training window without mutating the deployed B4 artifact.
        The fitted object is intentionally not persisted and must never be used
        by the serving path.
        """
        accounts = sorted(
            set(df["sender_account_id"].astype(str)).union(
                set(df["receiver_account_id"].astype(str))
            )
        )
        if len(accounts) < 10:
            return {
                "status": "SKIPPED",
                "reason": "Need at least 10 accounts to fit Isolation Forest",
            }
        features = [self.extract_features(acc, df) for acc in accounts]
        matrix = np.asarray(
            [[row[name] for name in BEHAVIORAL_FEATURES] for row in features],
            dtype=float,
        )
        model = IsolationForest(
            n_estimators=100,
            contamination=0.15,
            random_state=42,
            n_jobs=-1,
        )
        model.fit(matrix)
        self.model = model
        self.is_trained = True
        self.model_status = "EVAL_TRAINED_IN_MEMORY"
        self.degraded = False
        self.degraded_reason = ""
        self.provenance = {
            "status": "EVAL_TRAINED_IN_MEMORY",
            "artifact_path": None,
            "sha256": None,
            "degraded": False,
            "reason": "Evaluation-only in-memory fit; not persisted and not served.",
            "metadata": {
                "dataset_name": dataset_name,
                "samples": len(accounts),
                "features": BEHAVIORAL_FEATURES,
                "contamination": 0.15,
                "n_estimators": 100,
            },
        }
        return {
            "status": "FIT_IN_MEMORY",
            "samples": len(accounts),
            "features": BEHAVIORAL_FEATURES,
        }

    def assess_account(self, account_id: str, df: pd.DataFrame) -> BehavioralEvidence:
        feat_dict = self.extract_features(account_id, df)
        vector = np.array([[feat_dict[f] for f in BEHAVIORAL_FEATURES]])

        raw_score = 0.0
        if self.is_trained:
            # decision_function: lower score = more abnormal
            dec = float(self.model.decision_function(vector)[0])
            # Map decision function (-0.5 to +0.5 typically) to 0 - 100 risk
            norm_anomaly = (0.3 - dec) / 0.6  # > 0 means anomalous
            score_100 = round(max(0.0, min(100.0, norm_anomaly * 100.0)), 1)
            raw_score = dec
        else:
            # Explicit degraded heuristic. It is not a trained model score.
            score_100 = 65.0 if feat_dict["tx_count"] > 15 else 20.0

        is_anom = score_100 >= 60.0
        evidence_items = []
        if is_anom:
            evidence_items.append(EvidenceItem(
                source_type=EvidenceSourceType.BEHAVIORAL_ISOLATION_FOREST,
                source_record=account_id,
                entity_id=account_id,
                feature="isolation_forest_anomaly",
                observed_value=score_100,
                expected_value="< 50.0",
                severity=EvidenceSeverity.HIGH if score_100 >= 75.0 else EvidenceSeverity.MEDIUM,
                score_contribution=score_100,
                rule_or_model=(
                    f"IsolationForest_{self.version}"
                    if self.is_trained
                    else "HeuristicColdStart_degraded"
                ),
                description=(
                    f"Unsupervised Isolation Forest detected severe behavioral outlier profile "
                    f"with {feat_dict['unique_counterparties']} counterparties and {feat_dict['tx_velocity_per_day']} tx/day."
                    if self.is_trained
                    else f"Degraded heuristic flagged high transaction count "
                         f"({feat_dict['tx_count']} transactions); no verified model was used."
                ),
            ))

        return BehavioralEvidence(
            account_id=account_id,
            behavioral_score=score_100,
            is_anomalous=is_anom,
            raw_anomaly_score=raw_score,
            extracted_features=feat_dict,
            evidence_items=evidence_items,
            confidence=0.91 if self.is_trained else 0.40,
            model_version=self.version,
            model_status=self.model_status,
            degraded=not self.is_trained,
            degraded_reason=self.degraded_reason,
            provenance=self.provenance,
        )

# --- explainability/engine.py ---
"""
AEGIS - SHAP-Based Explainability Engine
Requirement: VIT FF No. 180 Section 2.4 / Patent Cl. 5
Calculates exact feature contributions to the behavioral anomaly score using SHAP TreeExplainer.
Outputs:
- Top contributing features
- Positive vs negative contributions
- Feature values and baseline comparison
- Natural language explanation of driving factors

Honesty rules:
- A genuine TreeExplainer result is only reported when the SHAP matrix has the
  expected feature dimension and its values are additive for the model output
  that SHAP actually explains (the Isolation Forest raw path-length score).
- SHAP for IsolationForest explains the raw path-length score, NOT the
  transformed 0-100 risk score. The transform is exposed explicitly.
- If genuine SHAP cannot be produced, the engine returns a heuristic fallback
  that is labelled as such, with the reason.
"""

from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np
import pandas as pd
import shap

from ml.graph import BEHAVIORAL_FEATURES, BehavioralAnomalyDetector


TREE_EXPLAINER = "IsolationForest_TreeExplainer"
HEURISTIC_FALLBACK = "HEURISTIC_FALLBACK"
ADDITIVITY_TOLERANCE = 1e-5


@dataclass
class FeatureContribution:
    feature: str
    feature_value: float
    contribution: float  # SHAP value, sign inverted so positive = increases risk
    direction: str       # "INCREASES_RISK" or "DECREASES_RISK"
    description: str
    raw_shap_value: float = 0.0


@dataclass
class ExplanationResult:
    account_id: str
    base_value: float
    contributions: list[FeatureContribution] = field(default_factory=list)
    top_risk_drivers: list[str] = field(default_factory=list)
    narrative: str = ""
    model_used: str = TREE_EXPLAINER
    model_version: str = "1.0.0"
    feature_order: list[str] = field(default_factory=lambda: list(BEHAVIORAL_FEATURES))
    raw_model_output: Optional[float] = None
    decision_function: Optional[float] = None
    risk_score_transform: str = (
        "IsolationForest decision_function is mapped to 0-100 with "
        "(0.3 - decision) / 0.6. SHAP values explain the raw path-length "
        "score, not the 0-100 risk score."
    )
    additivity_error: Optional[float] = None
    additivity_verified: Optional[bool] = None
    explanation_status: str = HEURISTIC_FALLBACK
    fallback_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "account_id": self.account_id,
            "base_value": self.base_value,
            "contributions": [
                {
                    "feature": c.feature,
                    "value": c.feature_value,
                    "contribution": c.contribution,
                    "raw_shap_value": c.raw_shap_value,
                    "direction": c.direction,
                    "description": c.description,
                }
                for c in self.contributions
            ],
            "top_risk_drivers": self.top_risk_drivers,
            "narrative": self.narrative,
            "model_used": self.model_used,
            "model_version": self.model_version,
            "feature_order": self.feature_order,
            "raw_model_output": self.raw_model_output,
            "decision_function": self.decision_function,
            "risk_score_transform": self.risk_score_transform,
            "additivity_error": self.additivity_error,
            "additivity_verified": self.additivity_verified,
            "explanation_status": self.explanation_status,
            "fallback_reason": self.fallback_reason,
        }


def _single_scalar(value: Any, label: str) -> float:
    """Convert an expected value to a scalar only when it contains one value.

    SHAP returns ``expected_value`` as a 0-d array, a 1-element array or a
    Python float depending on the model and SHAP version. Anything else is a
    contract violation and must not be silently truncated.
    """
    array = np.asarray(value, dtype=float).ravel()
    if array.size != 1:
        raise ValueError(
            f"{label} must contain exactly one scalar; got shape "
            f"{np.asarray(value).shape} with {array.size} values"
        )
    scalar = float(array[0])
    if not np.isfinite(scalar):
        raise ValueError(f"{label} is not finite: {scalar!r}")
    return scalar


def _average_path_length_max_samples(model: Any) -> float:
    """Normalisation constant used by IsolationForest's score transform."""
    max_samples = getattr(model, "max_samples_", None)
    if max_samples is None:
        max_samples = getattr(model, "max_samples", 256)
    max_samples = float(max_samples)
    try:
        from sklearn.ensemble._iforest import _average_path_length

        return float(_average_path_length([max_samples])[0])
    except Exception:
        if max_samples <= 1:
            return 1.0
        if max_samples == 2:
            return 1.0
        return (
            2.0 * (np.log(max_samples - 1.0) + 0.5772156649015329)
            - 2.0 * (max_samples - 1.0) / max_samples
        )


class SHAPExplainabilityEngine:
    def __init__(self, behavioral_detector: Optional[BehavioralAnomalyDetector] = None):
        self.detector = behavioral_detector or BehavioralAnomalyDetector()
        self.explainer: Optional[shap.TreeExplainer] = None
        self.explainer_error: str = ""

    def _ensure_explainer(self) -> None:
        # Never train on the scoring batch. If no verified model is loaded,
        # explain_account falls back to heuristic attributions below.
        if self.explainer is not None or not self.detector.is_trained:
            return
        try:
            self.explainer = shap.TreeExplainer(self.detector.model)
        except Exception as exc:
            self.explainer = None
            self.explainer_error = f"{type(exc).__name__}: {exc}"

    def explain_account(self, account_id: str, df: pd.DataFrame) -> ExplanationResult:
        feat_dict = self.detector.extract_features(account_id, df)
        return self.explain_from_features(account_id=account_id, feat_dict=feat_dict)

    def explain_from_features(
        self,
        *,
        account_id: str,
        feat_dict: dict[str, float],
        detector: Optional[BehavioralAnomalyDetector] = None,
    ) -> ExplanationResult:
        active_detector = detector or self.detector
        if active_detector is not self.detector and active_detector.is_trained:
            explainer = shap.TreeExplainer(active_detector.model)
            explainer_error = ""
        else:
            self._ensure_explainer()
            explainer = self.explainer
            explainer_error = self.explainer_error

        vector = np.array([[feat_dict[f] for f in BEHAVIORAL_FEATURES]], dtype=float)

        contributions: list[FeatureContribution] = []
        base_val = 0.0
        used_tree_explainer = False
        raw_output: Optional[float] = None
        decision: Optional[float] = None
        additivity_error: Optional[float] = None
        additivity_verified: Optional[bool] = None
        explanation_status = HEURISTIC_FALLBACK
        fallback_reason = explainer_error

        if explainer is not None:
            try:
                shap_vals = np.asarray(explainer.shap_values(vector), dtype=float)
                if shap_vals.ndim == 2 and shap_vals.shape[0] == 1:
                    shap_vals = shap_vals[0]
                if shap_vals.ndim != 1:
                    raise ValueError(
                        f"SHAP values must be one-dimensional after batch squeeze; "
                        f"got shape {shap_vals.shape}"
                    )
                if shap_vals.shape[0] != len(BEHAVIORAL_FEATURES):
                    raise ValueError(
                        f"SHAP feature count {shap_vals.shape[0]} does not match "
                        f"BEHAVIORAL_FEATURES ({len(BEHAVIORAL_FEATURES)})"
                    )

                base_val = _single_scalar(explainer.expected_value, "expected_value")

                # IsolationForest TreeExplainer explains the raw path-length
                # score. Reconstruct score_samples and verify additivity.
                explained_path_length = base_val + float(shap_vals.sum())
                norm = _average_path_length_max_samples(active_detector.model)
                reconstructed_score = -2.0 ** (-explained_path_length / norm)
                raw_output = float(active_detector.model.score_samples(vector)[0])
                decision = float(active_detector.model.decision_function(vector)[0])
                additivity_error = abs(reconstructed_score - raw_output)
                additivity_verified = bool(additivity_error <= ADDITIVITY_TOLERANCE)

                for i, feat in enumerate(BEHAVIORAL_FEATURES):
                    raw_shap = float(shap_vals[i])
                    # In Isolation Forest SHAP, lower prediction value means
                    # anomalous, so negative SHAP increases fraud anomaly risk.
                    # Invert for intuitive risk reporting.
                    risk_contrib = round(-raw_shap, 4)
                    direction = "INCREASES_RISK" if risk_contrib > 0 else "DECREASES_RISK"
                    val = float(feat_dict[feat])
                    desc = (
                        f"{feat.replace('_', ' ').title()}: observed {val} "
                        f"(SHAP contribution {risk_contrib:+0.3f})"
                    )
                    contributions.append(
                        FeatureContribution(
                            feature=feat,
                            feature_value=val,
                            contribution=risk_contrib,
                            direction=direction,
                            description=desc,
                            raw_shap_value=round(raw_shap, 4),
                        )
                    )

                used_tree_explainer = bool(contributions)
                if additivity_verified:
                    explanation_status = "VERIFIED"
                    fallback_reason = ""
                else:
                    explanation_status = "ADDITIVITY_MISMATCH"
                    fallback_reason = (
                        f"SHAP additivity error {additivity_error:.6g} exceeds "
                        f"tolerance {ADDITIVITY_TOLERANCE:g}"
                    )
            except Exception as exc:
                contributions = []
                used_tree_explainer = False
                explanation_status = HEURISTIC_FALLBACK
                fallback_reason = f"{type(exc).__name__}: {exc}"

        # Fallback if SHAP is unavailable or fails validation.
        if not contributions:
            for feat in BEHAVIORAL_FEATURES:
                val = float(feat_dict[feat])
                heuristic_contrib = (
                    0.15
                    if (feat == "tx_velocity_per_day" and val > 2.0)
                    or (feat == "send_recv_ratio" and 0.8 <= val <= 1.2)
                    else 0.01
                )
                contributions.append(
                    FeatureContribution(
                        feature=feat,
                        feature_value=val,
                        contribution=heuristic_contrib,
                        direction=(
                            "INCREASES_RISK" if heuristic_contrib > 0.05 else "NEUTRAL"
                        ),
                        description=f"{feat}: {val} (heuristic fallback, not SHAP)",
                        raw_shap_value=0.0,
                    )
                )
            used_tree_explainer = False
            explanation_status = HEURISTIC_FALLBACK
            base_val = 0.0
            if not fallback_reason:
                fallback_reason = "No verified behavioral model or SHAP explainer available."

        # Sort by absolute risk contribution.
        contributions.sort(key=lambda c: abs(c.contribution), reverse=True)
        top_drivers = [
            c.feature for c in contributions if c.direction == "INCREASES_RISK"
        ][:3]

        narrative = (
            f"Account {account_id}'s anomaly score is primarily driven by: "
            + ", ".join(
                [
                    f"{c.feature} (value={c.feature_value}, impact={c.contribution:+0.2f})"
                    for c in contributions[:2]
                ]
            )
            + "."
        )
        if not used_tree_explainer:
            narrative += " Explanation source: heuristic fallback, not SHAP."

        return ExplanationResult(
            account_id=account_id,
            base_value=round(base_val, 6),
            contributions=contributions,
            top_risk_drivers=top_drivers,
            narrative=narrative,
            model_used=TREE_EXPLAINER if used_tree_explainer else HEURISTIC_FALLBACK,
            model_version=str(getattr(active_detector, "version", "1.0.0")),
            feature_order=list(BEHAVIORAL_FEATURES),
            raw_model_output=round(raw_output, 6) if raw_output is not None else None,
            decision_function=round(decision, 6) if decision is not None else None,
            additivity_error=(
                round(additivity_error, 12) if additivity_error is not None else None
            ),
            additivity_verified=additivity_verified,
            explanation_status=explanation_status,
            fallback_reason=fallback_reason,
        )

# --- explainability/fidelity.py ---
"""AEGIS - Scientific Explainability (XAI) Fidelity & Stability Verification (Phase 7).

Evaluates whether SHAP feature attributions accurately reflect the IsolationForest
detector behavior:
1. Deletion faithfulness: masking top positive drivers toward background median
   reduces anomaly score / raises decision_function safety.
2. Insertion faithfulness: adding top positive drivers to a neutral baseline vector
   increases anomaly risk.
3. Perturbation stability: rank/cosine stability under small Gaussian perturbations.
"""

from typing import Any

import numpy as np
import pandas as pd

from ml.graph import BEHAVIORAL_FEATURES, BehavioralAnomalyDetector
from ml.graph import ExplanationResult


def _background_median(background_df: pd.DataFrame | None) -> dict[str, float]:
    defaults = {
        "tx_count": 3.0,
        "avg_amount": 5000.0,
        "amount_std": 500.0,
        "send_recv_ratio": 0.5,
        "unique_counterparties": 2.0,
        "tx_velocity_per_day": 0.5,
        "max_amount_ratio": 1.5,
        "weekend_tx_ratio": 0.1,
    }
    if background_df is not None and not background_df.empty:
        for col in BEHAVIORAL_FEATURES:
            if col in background_df.columns:
                defaults[col] = float(background_df[col].median())
    return defaults


def _score_vector(detector: BehavioralAnomalyDetector, feat_vec: dict[str, float]) -> float:
    frame = pd.DataFrame([{f: float(feat_vec[f]) for f in BEHAVIORAL_FEATURES}])[BEHAVIORAL_FEATURES]
    return float(detector.model.decision_function(frame)[0])


def evaluate_xai_fidelity(
    detector: BehavioralAnomalyDetector,
    account_id: str,
    df: pd.DataFrame,
    explanation: ExplanationResult,
    *,
    background_features_df: pd.DataFrame | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Compute deletion curve, insertion curve, and perturbation stability metrics."""
    if not detector.is_trained or detector.degraded:
        return {
            "status": "DEGRADED",
            "reason": "Behavioral detector is degraded or untrained; XAI fidelity unavailable.",
            "additivity_verified": explanation.additivity_verified,
        }

    baseline = _background_median(background_features_df)
    current = detector.extract_features(account_id, df)
    ranked = sorted(
        explanation.contributions,
        key=lambda c: c.contribution,
        reverse=True,
    )
    risk_drivers = [c.feature for c in ranked if c.contribution > 0]
    if not risk_drivers:
        risk_drivers = [c.feature for c in ranked]

    orig_decision = _score_vector(detector, current)
    base_decision = _score_vector(detector, baseline)

    # Deletion: replace top-k risk drivers with background baseline values
    del_vec = dict(current)
    deletion_decisions = [orig_decision]
    for feat in risk_drivers[:4]:
        del_vec[feat] = baseline[feat]
        deletion_decisions.append(_score_vector(detector, del_vec))

    # Insertion: start from baseline and inject top-k risk drivers from target account
    ins_vec = dict(baseline)
    insertion_decisions = [base_decision]
    for feat in risk_drivers[:4]:
        ins_vec[feat] = current[feat]
        insertion_decisions.append(_score_vector(detector, ins_vec))

    # Lower decision_function => higher anomaly risk in sklearn IsolationForest
    deletion_risk_drop = round(float(deletion_decisions[-1] - orig_decision), 6)
    insertion_risk_gain = round(float(base_decision - insertion_decisions[-1]), 6)

    # Perturbation stability (3 noisy copies at +/- 0.5% relative jitter)
    rng = np.random.default_rng(seed)
    base_contribs = {c.feature: float(c.raw_shap_value) for c in explanation.contributions}
    base_arr = np.asarray([base_contribs[f] for f in BEHAVIORAL_FEATURES], dtype=float)
    base_norm = float(np.linalg.norm(base_arr))

    cosines: list[float] = []
    if explanation.explanation_status == "VERIFIED" and hasattr(detector, "model"):
        from ml.graph import SHAPExplainabilityEngine

        explainer = SHAPExplainabilityEngine()
        for _ in range(3):
            noisy_feat = {
                f: max(0.0, float(current[f]) * (1.0 + float(rng.normal(0.0, 0.005))))
                for f in BEHAVIORAL_FEATURES
            }
            # Evaluate directly on perturbed feature vector via synthetic 1-row explainer path
            perturbed_res = explainer.explain_from_features(
                account_id=account_id,
                feat_dict=noisy_feat,
                detector=detector,
            )
            p_map = {c.feature: float(c.raw_shap_value) for c in perturbed_res.contributions}
            p_arr = np.asarray([p_map[f] for f in BEHAVIORAL_FEATURES], dtype=float)
            p_norm = float(np.linalg.norm(p_arr))
            if base_norm > 0 and p_norm > 0:
                cosines.append(float(np.dot(base_arr, p_arr) / (base_norm * p_norm)))

    return {
        "status": "MEASURED",
        "model_version": explanation.model_used,
        "additivity_verified": explanation.additivity_verified,
        "additivity_error": explanation.additivity_error,
        "original_decision_function": round(orig_decision, 6),
        "baseline_decision_function": round(base_decision, 6),
        "deletion_decision_curve": [round(x, 6) for x in deletion_decisions],
        "insertion_decision_curve": [round(x, 6) for x in insertion_decisions],
        "deletion_safety_gain": deletion_risk_drop,
        "insertion_risk_gain": insertion_risk_gain,
        "perturbation_mean_cosine": round(float(np.mean(cosines)), 6) if cosines else None,
        "top_drivers_evaluated": risk_drivers[:4],
    }

# --- graph/engine.py ---
"""
AEGIS - Backend Graph Correlation & Topology Engine
Requirement: VIT FF No. 180 / Patent Cl. 3
Detects:
1. FAN-IN (many accounts -> one target account)
2. FAN-OUT (one source account -> many target accounts)
3. RAPID PASS-THROUGH (fan-in followed immediately by fan-out)
4. CYCLES (A -> B -> C -> A)
5. TRANSACTION CHAINS (long multi-hop structuring A -> B -> C -> D)
6. SHARED IDENTIFIERS (devices, beneficiaries, IPs)
7. MULTI-HOP RISK PROPAGATION

Performance note: ``build_context`` builds the directed graph and the device
index once per batch. ``analyze_account(..., context=ctx)`` then reads that
immutable context instead of rebuilding the graph for every account. The
detection rules and their weights are unchanged by this optimisation.
"""

from dataclasses import dataclass, field
from typing import Any, Optional
import networkx as nx
import pandas as pd
from ml.signals import load_detection_thresholds
from ml.signals import P0Config, build_shared_ip_context, build_shared_ja3_context
from ml.signals import build_p1_p2_batch_context
from ml.fusion import EvidenceItem, EvidenceSourceType, EvidenceSeverity


DEFAULT_MAX_EDGE_TRANSACTIONS = 50
DEFAULT_CYCLE_WORK_BUDGET = 5000


@dataclass
class GraphContext:
    """A batch-scoped graph and identifier index.

    Treat the context as read-only for the duration of a batch. ``analyze_account``
    never mutates it.
    """

    graph: nx.DiGraph
    account_devices: dict[str, set[str]] = field(default_factory=dict)
    device_accounts: dict[str, set[str]] = field(default_factory=dict)
    shared_ip_accounts: dict[str, tuple[int, int]] = field(default_factory=dict)
    shared_ja3_accounts: dict[str, tuple[int, str]] = field(default_factory=dict)
    p1_p2_context: dict[str, Any] = field(default_factory=dict)
    max_edge_transactions: int = DEFAULT_MAX_EDGE_TRANSACTIONS

    def account_features(self, account_id: str) -> dict[str, Any]:
        """Diagnostic topology features for one account (not used for scoring)."""
        if account_id not in self.graph:
            return {
                "in_degree": 0,
                "out_degree": 0,
                "in_transactions": 0,
                "out_transactions": 0,
                "unique_senders": 0,
                "unique_receivers": 0,
                "in_repeat_ratio": 0.0,
                "out_repeat_ratio": 0.0,
                "shared_devices": 0,
                "shared_device_accounts": 0,
            }
        in_edges = list(self.graph.in_edges(account_id, data=True))
        out_edges = list(self.graph.out_edges(account_id, data=True))
        in_tx = sum(int(data.get("count", 0)) for _, _, data in in_edges)
        out_tx = sum(int(data.get("count", 0)) for _, _, data in out_edges)
        devices = self.account_devices.get(account_id, set())
        shared_accounts: set[str] = set()
        for device in devices:
            shared_accounts.update(self.device_accounts.get(device, set()))
        shared_accounts.discard(account_id)
        return {
            "in_degree": len(in_edges),
            "out_degree": len(out_edges),
            "in_transactions": in_tx,
            "out_transactions": out_tx,
            "unique_senders": len(in_edges),
            "unique_receivers": len(out_edges),
            "in_repeat_ratio": round(1.0 - (len(in_edges) / in_tx), 4) if in_tx else 0.0,
            "out_repeat_ratio": round(1.0 - (len(out_edges) / out_tx), 4) if out_tx else 0.0,
            "shared_devices": len(devices),
            "shared_device_accounts": len(shared_accounts),
        }


@dataclass
class GraphEvidence:
    account_id: str
    network_risk_score: float = 0.0
    detected_patterns: list[dict[str, Any]] = field(default_factory=list)
    evidence_items: list[EvidenceItem] = field(default_factory=list)
    fan_in_degree: int = 0
    fan_out_degree: int = 0
    in_degree: int = 0
    out_degree: int = 0
    cycles_detected: list[list[str]] = field(default_factory=list)
    shared_device_accounts: list[str] = field(default_factory=list)
    confidence: float = 0.94


class FinancialGraphEngine:
    def __init__(self):
        self.G = nx.DiGraph()

    def build_graph(
        self,
        df: pd.DataFrame,
        max_edge_transactions: int = DEFAULT_MAX_EDGE_TRANSACTIONS,
    ) -> nx.DiGraph:
        self.G = self._build_graph(df, max_edge_transactions)
        return self.G

    @staticmethod
    def _build_graph(
        df: pd.DataFrame,
        max_edge_transactions: int = DEFAULT_MAX_EDGE_TRANSACTIONS,
    ) -> nx.DiGraph:
        """Build a fresh graph. Never aliases ``self.G``.

        A batch context must own its graph: if it shared ``self.G``, building the
        next window's context would silently overwrite the previous window and
        every account in the earlier window would score zero.
        """
        graph = nx.DiGraph()
        if df is None or df.empty:
            return graph

        required = {"sender_account_id", "receiver_account_id"}
        missing = required.difference(df.columns)
        if missing:
            raise ValueError(f"DataFrame is missing graph columns: {sorted(missing)}")

        for row in df.itertuples(index=False):
            u = str(getattr(row, "sender_account_id"))
            v = str(getattr(row, "receiver_account_id"))
            amt = float(getattr(row, "amount", 0.0) or 0.0)
            tx_id = str(getattr(row, "transaction_id", "") or "")
            ts = str(getattr(row, "timestamp", "") or "")
            dev = str(getattr(row, "device_id", "") or "")

            if graph.has_edge(u, v):
                edge = graph[u][v]
                edge["weight"] += amt
                edge["count"] += 1
                if len(edge["transactions"]) < max_edge_transactions:
                    edge["transactions"].append(
                        {"id": tx_id, "amount": amt, "ts": ts, "device": dev}
                    )
            else:
                graph.add_edge(
                    u,
                    v,
                    weight=amt,
                    count=1,
                    transactions=[{"id": tx_id, "amount": amt, "ts": ts, "device": dev}],
                )
        return graph

    def build_context(
        self,
        df: pd.DataFrame,
        max_edge_transactions: int = DEFAULT_MAX_EDGE_TRANSACTIONS,
        p0_config: P0Config | None = None,
    ) -> GraphContext:
        """Build an independent graph and identifier index once for a batch."""
        graph = self._build_graph(df, max_edge_transactions)
        account_devices: dict[str, set[str]] = {}
        device_accounts: dict[str, set[str]] = {}
        if df is not None and not df.empty and "device_id" in df.columns:
            subset = df[["sender_account_id", "device_id"]].dropna()
            for account, device in subset.itertuples(index=False):
                account = str(account)
                device = str(device).strip()
                if not device or device.lower() in {"nan", "none", "null", "unknown"}:
                    continue
                account_devices.setdefault(account, set()).add(device)
                device_accounts.setdefault(device, set()).add(account)
        shared_ip_accounts = build_shared_ip_context(df, cfg=p0_config) if df is not None and not df.empty else {}
        shared_ja3_accounts = build_shared_ja3_context(df, cfg=p0_config) if (df is not None and not df.empty and p0_config and p0_config.enable_ja3_signal) else {}
        p1_p2_context = build_p1_p2_batch_context(df) if df is not None and not df.empty else {}
        return GraphContext(
            graph=graph,
            account_devices=account_devices,
            device_accounts=device_accounts,
            shared_ip_accounts=shared_ip_accounts,
            shared_ja3_accounts=shared_ja3_accounts,
            p1_p2_context=p1_p2_context,
            max_edge_transactions=max_edge_transactions,
        )

    def analyze_account(
        self,
        account_id: str,
        df: Optional[pd.DataFrame] = None,
        context: Optional[GraphContext] = None,
        p0_config: Optional[P0Config] = None,
    ) -> GraphEvidence:
        if context is None:
            if df is not None:
                self.build_graph(df)
            graph = self.G
            shared_dev_accs = self._shared_device_accounts_from_df(account_id, df)
            shared_ip_map = build_shared_ip_context(df, cfg=p0_config) if df is not None and not df.empty else {}
            p1_p2_ctx = build_p1_p2_batch_context(df) if df is not None and not df.empty else {}
        else:
            graph = context.graph
            shared_dev_accs = self._shared_device_accounts_from_context(account_id, context)
            shared_ip_map = context.shared_ip_accounts
            p1_p2_ctx = context.p1_p2_context

        if not graph.has_node(account_id):
            return GraphEvidence(account_id=account_id)

        in_deg = graph.in_degree(account_id)
        out_deg = graph.out_degree(account_id)

        detected = []
        evidence_items = []
        risk_score = 0.0

        # Pattern 1: Fan-In (Structuring convergence)
        if in_deg >= 4 and out_deg <= 2:
            detected.append({
                "pattern": "FAN_IN",
                "description": f"Fan-in pattern: {in_deg} accounts converging funds into account",
                "severity": 0.75,
            })
            risk_score += 35.0
            evidence_items.append(EvidenceItem(
                source_type=EvidenceSourceType.GRAPH_TOPOLOGY,
                source_record=account_id,
                entity_id=account_id,
                feature="fan_in_topology",
                observed_value=in_deg,
                expected_value="< 3 incoming counterparties",
                severity=EvidenceSeverity.HIGH,
                score_contribution=35.0,
                rule_or_model="GraphEngine_Topology_v1.0",
                description=f"High graph in-degree ({in_deg} senders): Suspected collection node in mule network.",
            ))

        # Pattern 2: Fan-Out (Structuring disbursement)
        if out_deg >= 4 and in_deg <= 2:
            detected.append({
                "pattern": "FAN_OUT",
                "description": f"Fan-out pattern: Single source dispersing to {out_deg} beneficiary accounts",
                "severity": 0.75,
            })
            risk_score += 35.0
            evidence_items.append(EvidenceItem(
                source_type=EvidenceSourceType.GRAPH_TOPOLOGY,
                source_record=account_id,
                entity_id=account_id,
                feature="fan_out_topology",
                observed_value=out_deg,
                expected_value="< 3 outgoing counterparties",
                severity=EvidenceSeverity.HIGH,
                score_contribution=35.0,
                rule_or_model="GraphEngine_Topology_v1.0",
                description=f"High graph out-degree ({out_deg} receivers): Suspected dispersal hub in structuring ring.",
            ))

        # Pattern 3: Rapid Pass-Through Conduit (Both high in and high out)
        if in_deg >= 3 and out_deg >= 3:
            detected.append({
                "pattern": "RAPID_PASSTHROUGH_CONDUIT",
                "description": f"Intermediate conduit mule node (In: {in_deg}, Out: {out_deg})",
                "severity": 0.90,
            })
            risk_score += 55.0
            evidence_items.append(EvidenceItem(
                source_type=EvidenceSourceType.GRAPH_TOPOLOGY,
                source_record=account_id,
                entity_id=account_id,
                feature="conduit_bridge_topology",
                observed_value=f"in={in_deg},out={out_deg}",
                expected_value="isolated in/out flow",
                severity=EvidenceSeverity.CRITICAL,
                score_contribution=55.0,
                rule_or_model="GraphEngine_Topology_v1.0",
                description=f"Conduit node: Bridges {in_deg} upstream accounts directly to {out_deg} downstream accounts.",
            ))

        # Pattern 4: Circular Fund Routing / Cycles (A -> B -> ... -> A)
        cycles = []
        try:
            def _find_target_cycles(
                target: str,
                max_len: int = 5,
                max_count: int = 3,
                work_budget: int = DEFAULT_CYCLE_WORK_BUDGET,
            ):
                found = []
                expansions = 0

                def _dfs(curr, path, visited):
                    nonlocal expansions
                    if len(path) > max_len or len(found) >= max_count:
                        return
                    for neighbor in graph.successors(curr):
                        if expansions >= work_budget:
                            return
                        expansions += 1
                        if neighbor == target and len(path) >= 2:
                            found.append(list(path))
                            if len(found) >= max_count:
                                return
                        elif neighbor not in visited and len(path) < max_len:
                            visited.add(neighbor)
                            path.append(neighbor)
                            _dfs(neighbor, path, visited)
                            path.pop()
                            visited.remove(neighbor)
                            if len(found) >= max_count:
                                return

                _dfs(target, [target], {target})
                return found

            cycles = _find_target_cycles(account_id, max_len=5, max_count=3)
        except Exception:
            pass

        if cycles:
            detected.append({
                "pattern": "CIRCULAR_FUND_ROUTING",
                "description": f"Detected {len(cycles)} closed transaction loops / wash-trading cycles",
                "severity": 0.85,
            })
            risk_score += 40.0
            evidence_items.append(EvidenceItem(
                source_type=EvidenceSourceType.GRAPH_TOPOLOGY,
                source_record=account_id,
                entity_id=account_id,
                feature="circular_transaction_cycle",
                observed_value=str(cycles[0]),
                expected_value="Acyclic transaction graphs",
                severity=EvidenceSeverity.CRITICAL,
                score_contribution=40.0,
                rule_or_model="GraphEngine_Cycles_v1.0",
                description=f"Circular routing ring detected: {' -> '.join(cycles[0])}.",
            ))

        # Pattern 5: Shared Device Clustered Accounts
        shared_dev_accs = set(shared_dev_accs)
        if shared_dev_accs:
            detected.append({
                "pattern": "SHARED_DEVICE_ASSOCIATION",
                "description": f"Device shared with {len(shared_dev_accs)} other distinct bank accounts",
                "severity": 0.80,
            })
            risk_score += 30.0
            evidence_items.append(EvidenceItem(
                source_type=EvidenceSourceType.GRAPH_TOPOLOGY,
                source_record=account_id,
                entity_id=account_id,
                feature="shared_device_fingerprint",
                observed_value=list(shared_dev_accs)[:5],
                expected_value="1 account per hardware device",
                severity=EvidenceSeverity.HIGH,
                score_contribution=30.0,
                rule_or_model="GraphEngine_DeviceFingerprint_v1.0",
                description=f"Hardware collision: Account shares device with {len(shared_dev_accs)} other accounts: {list(shared_dev_accs)[:3]}.",
            ))

        # Pattern 6 (F16): Time-Windowed Shared IP Farm (excludes CGNAT/private & NAT allowlist)
        ip_accs, ip_devs = shared_ip_map.get(account_id, (0, 0))
        if ip_accs >= (p0_config.shared_ip_min_accounts if p0_config else 3):
            detected.append({
                "pattern": "SHARED_IP_FARM",
                "description": f"Public non-allowlisted IP shared across {ip_accs} accounts within 1h window (distinct devices={ip_devs})",
                "severity": 0.80,
            })
            risk_score += 30.0
            evidence_items.append(EvidenceItem(
                source_type=EvidenceSourceType.GRAPH_TOPOLOGY,
                source_record=account_id,
                entity_id=account_id,
                feature="shared_ip_accounts_1h",
                observed_value={"accounts": ip_accs, "distinct_devices": ip_devs},
                expected_value="< 3 accounts per non-allowlisted public IP / 1h",
                severity=EvidenceSeverity.HIGH,
                score_contribution=30.0,
                rule_or_model="GraphEngine_SharedIP_v1.0",
                description=f"Coordinated IP cluster: {ip_accs} accounts routed through shared public IP within 1h.",
            ))

        # Pattern 7 (F6): Co-Beneficiary Mule Syndicate
        tcfg = load_detection_thresholds()
        min_ben_senders = int(tcfg.get("co_beneficiary_min_senders", 5))
        ben_other, ben_indeg, _ = p1_p2_ctx.get("beneficiary_map", {}).get(account_id, (0, 0, 0.0))
        if ben_indeg >= min_ben_senders:
            detected.append({
                "pattern": "CO_BENEFICIARY_CONCENTRATION",
                "description": f"{ben_indeg} distinct senders funneling funds to shared beneficiary endpoint",
                "severity": 0.80,
            })
            risk_score += 35.0
            evidence_items.append(EvidenceItem(
                source_type=EvidenceSourceType.GRAPH_TOPOLOGY,
                source_record=account_id,
                entity_id=account_id,
                feature="beneficiary_in_degree",
                observed_value=ben_indeg,
                expected_value=f"< {min_ben_senders} unrelated senders per beneficiary",
                severity=EvidenceSeverity.HIGH,
                score_contribution=35.0,
                rule_or_model="GraphEngine_CoBeneficiary_v1.0",
                description=f"Syndicate payout concentration: {ben_indeg} senders converged on one beneficiary.",
            ))

        # Pattern 8 (F13): Split-Hop Peel Chain (A -> B -> C -> D decay 0.85..0.98 in 6h)
        min_peel_hops = int(tcfg.get("peel_chain_min_hops", 3))
        peel_depth, peel_cons = p1_p2_ctx.get("peel_chain_map", {}).get(account_id, (0, 0.0))
        if peel_depth >= min_peel_hops:
            detected.append({
                "pattern": "PEEL_CHAIN_DETECTED",
                "description": f"Directed peel chain depth={peel_depth} within 6h (mean hop ratio={peel_cons:.3f})",
                "severity": 0.85,
            })
            risk_score += 40.0
            evidence_items.append(EvidenceItem(
                source_type=EvidenceSourceType.GRAPH_TOPOLOGY,
                source_record=account_id,
                entity_id=account_id,
                feature="peel_chain_depth_6h",
                observed_value=peel_depth,
                expected_value="No monotonic slight-decay forwarding chains",
                severity=EvidenceSeverity.CRITICAL,
                score_contribution=40.0,
                rule_or_model="GraphEngine_PeelChain_v1.0",
                description=f"Layering peel chain of {peel_depth} sequential hops detected within 6h window.",
            ))

        # Pattern 9 (F12): Synchronized /24 IP Batch Drop
        batch_cooc, prefix24_sz = p1_p2_ctx.get("batch_drop_map", {}).get(account_id, (0.0, 0))
        if prefix24_sz >= 4 and batch_cooc >= 0.60:
            detected.append({
                "pattern": "SYNCHRONIZED_BATCH_DROP",
                "description": f"/24 IP subnet burst across {prefix24_sz} accounts (cooccurrence={batch_cooc:.2f})",
                "severity": 0.72,
            })
            risk_score += 25.0

        final_risk = min(100.0, round(risk_score, 1))

        return GraphEvidence(
            account_id=account_id,
            network_risk_score=final_risk,
            detected_patterns=detected,
            evidence_items=evidence_items,
            fan_in_degree=in_deg,
            fan_out_degree=out_deg,
            in_degree=in_deg,
            out_degree=out_deg,
            cycles_detected=cycles,
            shared_device_accounts=list(shared_dev_accs),
            confidence=0.94,
        )

    @staticmethod
    def _shared_device_accounts_from_df(
        account_id: str,
        df: Optional[pd.DataFrame],
    ) -> set[str]:
        if df is None or "device_id" not in df.columns:
            return set()
        acc_devices = set(df[df["sender_account_id"] == account_id]["device_id"].dropna())
        if not acc_devices:
            return set()
        correlated = df[df["device_id"].isin(acc_devices) & (df["sender_account_id"] != account_id)]
        return set(correlated["sender_account_id"].unique())

    @staticmethod
    def _shared_device_accounts_from_context(
        account_id: str,
        context: GraphContext,
    ) -> set[str]:
        shared: set[str] = set()
        for device in context.account_devices.get(account_id, set()):
            shared.update(context.device_accounts.get(device, set()))
        shared.discard(account_id)
        return shared

# --- graph/engine_v2.py ---
"""Graph rule variants v2 (experimental).

The default rules remain ``graph_rules_v1``. The consolidated graph module also
provides versioned, config-flagged variants:

* ``c1``: hub / merchant discrimination. Degree alone is not enough when the
  account repeats counterparties or shows hub-like amount variation.
* ``c2``: time-windowed edges. Fan-in, fan-out and conduit use unique
  counterparties inside a rolling 24h/1h window instead of the whole 7 days.
* ``c3``: transaction-count-aware degrees. Many transactions to few
  counterparties is a separate pattern from many unique counterparties.
* ``v2``: c1 + c2 + c3 together.

Nothing here changes the default. The orchestrator only selects a variant when
``AEGIS_GRAPH_RULES`` is set to one of the variant names.
"""

import os
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import pandas as pd

from ml.fusion import EvidenceItem, EvidenceSeverity, EvidenceSourceType
from ml.graph import FinancialGraphEngine, GraphContext, GraphEvidence


VARIANTS: tuple[str, ...] = ("v1", "c1", "c2", "c3", "v2")
DEFAULT_VARIANT = "v1"
ENV_VAR = "AEGIS_GRAPH_RULES"


def configured_variant() -> str:
    """Read the config flag. Unknown values fall back to v1, never to v2."""
    value = os.environ.get(ENV_VAR, DEFAULT_VARIANT).strip().lower()
    return value if value in VARIANTS else DEFAULT_VARIANT


def _parse_ts(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        parsed = pd.Timestamp(value)
    except Exception:
        return None
    if parsed is pd.NaT:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.tz_localize("UTC")
    return parsed.to_pydatetime()


def _edge_events(context: GraphContext, account: str, incoming: bool) -> list[tuple[datetime, str]]:
    """(timestamp, counterparty) for every transaction on the account's edges."""
    events: list[tuple[datetime, str]] = []
    pairs = context.graph.in_edges(account, data=True) if incoming else context.graph.out_edges(
        account, data=True
    )
    for source, target, data in pairs:
        counterparty = str(source) if incoming else str(target)
        for tx in data.get("transactions", []) or []:
            timestamp = _parse_ts(tx.get("ts"))
            if timestamp is not None:
                events.append((timestamp, counterparty))
    return events


def _max_unique_in_window(events: list[tuple[datetime, str]], minutes: float) -> int:
    """Maximum unique counterparties in any rolling window of ``minutes``."""
    if not events:
        return 0
    ordered = sorted(events, key=lambda item: item[0])
    best = 0
    left = 0
    counts: dict[str, int] = {}
    for right, (timestamp, counterparty) in enumerate(ordered):
        counts[counterparty] = counts.get(counterparty, 0) + 1
        while (timestamp - ordered[left][0]).total_seconds() > minutes * 60.0:
            old = ordered[left][1]
            counts[old] -= 1
            if counts[old] == 0:
                del counts[old]
            left += 1
        best = max(best, len(counts))
    return best


def _amount_cv(amounts: list[float]) -> float:
    if not amounts:
        return 0.0
    values = pd.Series(amounts, dtype=float)
    mean = float(values.mean())
    return float(values.std(ddof=0) / mean) if mean else 0.0


@dataclass(frozen=True)
class VariantFeatures:
    in_degree: int
    out_degree: int
    in_transactions: int
    out_transactions: int
    in_repeat_ratio: float
    out_repeat_ratio: float
    in_degree_1h: int
    out_degree_1h: int
    in_degree_24h: int
    out_degree_24h: int
    in_amount_cv: float
    out_amount_cv: float
    shared_device_accounts: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "in_degree": self.in_degree,
            "out_degree": self.out_degree,
            "in_transactions": self.in_transactions,
            "out_transactions": self.out_transactions,
            "in_repeat_ratio": round(self.in_repeat_ratio, 4),
            "out_repeat_ratio": round(self.out_repeat_ratio, 4),
            "in_degree_1h": self.in_degree_1h,
            "out_degree_1h": self.out_degree_1h,
            "in_degree_24h": self.in_degree_24h,
            "out_degree_24h": self.out_degree_24h,
            "in_amount_cv": round(self.in_amount_cv, 4),
            "out_amount_cv": round(self.out_amount_cv, 4),
            "shared_device_accounts": self.shared_device_accounts,
        }


def variant_features(context: GraphContext, account: str) -> VariantFeatures:
    if account not in context.graph:
        return VariantFeatures(0, 0, 0, 0, 0.0, 0.0, 0, 0, 0, 0, 0.0, 0.0, 0)
    in_edges = list(context.graph.in_edges(account, data=True))
    out_edges = list(context.graph.out_edges(account, data=True))
    in_transactions = sum(int(data.get("count", 0)) for _, _, data in in_edges)
    out_transactions = sum(int(data.get("count", 0)) for _, _, data in out_edges)
    in_amounts = [
        float(tx.get("amount", 0.0) or 0.0)
        for _, _, data in in_edges
        for tx in (data.get("transactions") or [])
    ]
    out_amounts = [
        float(tx.get("amount", 0.0) or 0.0)
        for _, _, data in out_edges
        for tx in (data.get("transactions") or [])
    ]
    in_events = _edge_events(context, account, incoming=True)
    out_events = _edge_events(context, account, incoming=False)
    shared = 0
    for device in context.account_devices.get(account, set()):
        shared = max(shared, len(context.device_accounts.get(device, set())) - 1)
    return VariantFeatures(
        in_degree=len(in_edges),
        out_degree=len(out_edges),
        in_transactions=in_transactions,
        out_transactions=out_transactions,
        in_repeat_ratio=(1.0 - len(in_edges) / in_transactions) if in_transactions else 0.0,
        out_repeat_ratio=(1.0 - len(out_edges) / out_transactions) if out_transactions else 0.0,
        in_degree_1h=_max_unique_in_window(in_events, 60),
        out_degree_1h=_max_unique_in_window(out_events, 60),
        in_degree_24h=_max_unique_in_window(in_events, 1_440),
        out_degree_24h=_max_unique_in_window(out_events, 1_440),
        in_amount_cv=_amount_cv(in_amounts),
        out_amount_cv=_amount_cv(out_amounts),
        shared_device_accounts=shared,
    )


def _base_components(v1: GraphEvidence) -> dict[str, float]:
    components = {"FAN_IN": 0.0, "FAN_OUT": 0.0, "RAPID_PASSTHROUGH_CONDUIT": 0.0}
    for pattern in v1.detected_patterns:
        name = pattern.get("pattern")
        if name == "FAN_IN":
            components["FAN_IN"] = 35.0
        elif name == "FAN_OUT":
            components["FAN_OUT"] = 35.0
        elif name == "RAPID_PASSTHROUGH_CONDUIT":
            components["RAPID_PASSTHROUGH_CONDUIT"] = 55.0
    return components


PATTERN_WEIGHTS: dict[str, float] = {
    "FAN_IN": 35.0,
    "FAN_OUT": 35.0,
    "RAPID_PASSTHROUGH_CONDUIT": 55.0,
    "CIRCULAR_FUND_ROUTING": 40.0,
    "SHARED_DEVICE_ASSOCIATION": 30.0,
}


def _v1_uncapped_score(v1: GraphEvidence) -> float:
    """Rebuild v1's risk total before its 100-point cap.

    ``GraphEvidence.network_risk_score`` is capped at 100. Subtracting a
    degree-based component from a capped score undercounts the remaining
    shared-device and cycle components when v1 saturated, so variants sum the
    known rule weights directly.
    """
    return sum(
        PATTERN_WEIGHTS.get(str(pattern.get("pattern")), 0.0)
        for pattern in v1.detected_patterns
    )


def _c1_keep_fan_in(features: VariantFeatures) -> bool:
    if features.in_degree < 4 or features.out_degree > 2:
        return False
    # A repeated counterparty or hub-like amount variation needs a higher
    # degree before it is treated as a collection node.
    if features.in_repeat_ratio >= 0.35 and features.in_degree < 6:
        return False
    if features.in_amount_cv > 1.2 and features.in_degree < 6:
        return False
    return True


def _c1_keep_fan_out(features: VariantFeatures) -> bool:
    if features.out_degree < 4 or features.in_degree > 2:
        return False
    if features.out_repeat_ratio >= 0.35 and features.out_degree < 6:
        return False
    if features.out_amount_cv > 1.2 and features.out_degree < 6:
        return False
    return True


def _c2_fan_in(features: VariantFeatures) -> bool:
    return features.in_degree_24h >= 4 and features.out_degree_24h <= 2


def _c2_fan_out(features: VariantFeatures) -> bool:
    return features.out_degree_24h >= 4 and features.in_degree_24h <= 2


def _c2_conduit(features: VariantFeatures) -> bool:
    return features.in_degree_1h >= 3 and features.out_degree_1h >= 3


def _c3_patterns(features: VariantFeatures) -> list[str]:
    patterns: list[str] = []
    if (
        features.out_transactions >= 8
        and features.out_degree <= 4
        and features.out_repeat_ratio >= 0.4
    ):
        patterns.append("HIGH_COUNT_FAN_OUT")
    if (
        features.in_transactions >= 8
        and features.in_degree <= 4
        and features.in_repeat_ratio >= 0.4
    ):
        patterns.append("HIGH_COUNT_FAN_IN")
    return patterns


def _score_from_v1(
    v1: GraphEvidence,
    features: VariantFeatures,
    variant: str,
) -> dict[str, Any]:
    """Score a non-v1 variant from cached v1 evidence and variant features."""
    components = _base_components(v1)
    score = _v1_uncapped_score(v1)
    patterns: list[dict[str, Any]] = []

    # Keep cycle and shared-device components from v1 untouched.
    for pattern in v1.detected_patterns:
        if pattern.get("pattern") not in {
            "FAN_IN",
            "FAN_OUT",
            "RAPID_PASSTHROUGH_CONDUIT",
        }:
            patterns.append(pattern)

    # Remove the v1 degree-based components; they are rebuilt below.
    score -= sum(components.values())

    fan_in = False
    fan_out = False
    conduit = False
    if variant == "c1":
        fan_in = _c1_keep_fan_in(features)
        fan_out = _c1_keep_fan_out(features)
        conduit = features.in_degree >= 3 and features.out_degree >= 3
    elif variant == "c2":
        fan_in = _c2_fan_in(features)
        fan_out = _c2_fan_out(features)
        conduit = _c2_conduit(features)
    elif variant == "c3":
        fan_in = features.in_degree >= 4 and features.out_degree <= 2
        fan_out = features.out_degree >= 4 and features.in_degree <= 2
        conduit = features.in_degree >= 3 and features.out_degree >= 3
    else:  # v2
        fan_in = _c2_fan_in(features) and _c1_keep_fan_in(features)
        fan_out = _c2_fan_out(features) and _c1_keep_fan_out(features)
        conduit = _c2_conduit(features)

    if fan_in:
        score += 35.0
        patterns.append(
            {
                "pattern": "FAN_IN",
                "description": f"Fan-in pattern: {features.in_degree} accounts converging funds",
                "severity": 0.75,
            }
        )
    if fan_out:
        score += 35.0
        patterns.append(
            {
                "pattern": "FAN_OUT",
                "description": f"Fan-out pattern: dispersing to {features.out_degree} accounts",
                "severity": 0.75,
            }
        )
    if conduit:
        score += 55.0
        patterns.append(
            {
                "pattern": "RAPID_PASSTHROUGH_CONDUIT",
                "description": (
                    f"Conduit node (in={features.in_degree}, out={features.out_degree})"
                ),
                "severity": 0.90,
            }
        )

    if variant in {"c3", "v2"}:
        for name in _c3_patterns(features):
            score += 45.0
            patterns.append(
                {
                    "pattern": name,
                    "description": (
                        f"High transaction count on few counterparties "
                        f"(in={features.in_transactions}/{features.in_degree}, "
                        f"out={features.out_transactions}/{features.out_degree})"
                    ),
                    "severity": 0.80,
                }
            )

    return {
        "score": min(100.0, round(score, 1)),
        "patterns": patterns,
        "features": features.as_dict(),
    }


def score_variant(
    context: GraphContext,
    account: str,
    variant: str = DEFAULT_VARIANT,
) -> dict[str, Any]:
    """Score one account under a named rule variant.

    ``v1`` delegates to ``FinancialGraphEngine`` so the default rules are not
    duplicated. The other variants start from the v1 cycle/shared-device
    components and replace only the degree-based components.
    """
    if variant not in VARIANTS:
        raise ValueError(f"unknown graph rule variant: {variant!r}")
    v1 = FinancialGraphEngine().analyze_account(account, context=context)
    if variant == "v1":
        return {
            "score": v1.network_risk_score,
            "patterns": v1.detected_patterns,
            "features": None,
        }
    return _score_from_v1(v1, variant_features(context, account), variant)


def score_variants(
    context: GraphContext,
    account: str,
    variants: tuple[str, ...] = VARIANTS,
) -> dict[str, dict[str, Any]]:
    """Score one account under several variants with shared work.

    LOAO scores every account under every variant, which made the naive loop
    recompute v1 evidence and the variant features up to five times per account.
    This computes both once and reuses them.
    """
    unknown = set(variants) - set(VARIANTS)
    if unknown:
        raise ValueError(f"unknown graph rule variants: {sorted(unknown)!r}")
    v1 = FinancialGraphEngine().analyze_account(account, context=context)
    output: dict[str, dict[str, Any]] = {}
    features: VariantFeatures | None = None
    for variant in variants:
        if variant == "v1":
            output[variant] = {
                "score": v1.network_risk_score,
                "patterns": v1.detected_patterns,
                "features": None,
            }
            continue
        if features is None:
            features = variant_features(context, account)
        output[variant] = _score_from_v1(v1, features, variant)
    return output


class FinancialGraphEngineV2(FinancialGraphEngine):
    """Same interface as v1, with a config-selected rule variant."""

    def __init__(self, variant: str | None = None):
        super().__init__()
        self.variant = variant or configured_variant()

    def analyze_account(self, account_id: str, df=None, context=None) -> GraphEvidence:
        if context is None:
            if df is not None:
                self.build_graph(df)
            context = self.build_context(df) if df is not None else None
        if context is None:
            return GraphEvidence(account_id=account_id)
        scored = score_variant(context, account_id, self.variant)
        v1 = super().analyze_account(account_id, context=context)
        evidence_items = [
            EvidenceItem(
                source_type=EvidenceSourceType.GRAPH_TOPOLOGY,
                source_record=account_id,
                entity_id=account_id,
                feature=pattern["pattern"].lower(),
                observed_value=pattern.get("description", ""),
                expected_value="ordinary topology",
                severity=EvidenceSeverity.HIGH,
                score_contribution=0.0,
                rule_or_model=f"GraphEngine_Topology_{self.variant}",
                description=pattern.get("description", ""),
            )
            for pattern in scored["patterns"]
        ]
        return GraphEvidence(
            account_id=account_id,
            network_risk_score=scored["score"],
            detected_patterns=scored["patterns"],
            evidence_items=evidence_items,
            fan_in_degree=v1.fan_in_degree,
            fan_out_degree=v1.fan_out_degree,
            in_degree=v1.in_degree,
            out_degree=v1.out_degree,
            cycles_detected=v1.cycles_detected,
            shared_device_accounts=v1.shared_device_accounts,
            confidence=0.94,
        )

# --- graph/gnn_model.py ---
"""
AEGIS — Lightweight PyTorch Graph Neural Networks (GCN, GraphSAGE, GAT)

Design Guarantees:
- Pure PyTorch implementation (runs on CUDA RTX 4050 or CPU with zero C++ extension dependencies).
- Strictly causal graph construction: Train graph, Validation graph, and Test graph
  are constructed independently from their respective temporal snapshots; zero test
  labels or future edges leak into training.
- Class-weighted `BCEWithLogitsLoss(pos_weight=...)` and validation PR-AUC early stopping.
"""

import copy
import time
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.preprocessing import RobustScaler
import torch
import torch.nn as nn
import torch.nn.functional as F

from ml.signals import FEATURE_NAMES_V2, FeatureExtractorV2


def build_causal_graph_tensors(
    df: pd.DataFrame,
    accounts: Sequence[str],
    labels: Mapping[str, bool] | None = None,
    *,
    feature_df: pd.DataFrame | None = None,
    scaler: RobustScaler | None = None,
    fit_scaler: bool = False,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor | None, RobustScaler, dict[str, int]]:
    """Build node feature matrix X [N, F] and normalized adjacency matrix A [N, N] for a causal window."""
    acc_list = list(accounts)
    # Include counterparty context nodes up to a bounded cap so message passing works cleanly
    all_nodes_set = set(acc_list)
    if df is not None and not df.empty:
        edges_src = df["sender_account_id"].astype(str).tolist()
        edges_dst = df["receiver_account_id"].astype(str).tolist()
        for u, v in zip(edges_src, edges_dst):
            if u in all_nodes_set or v in all_nodes_set:
                all_nodes_set.add(u)
                all_nodes_set.add(v)
    ordered_nodes = acc_list + sorted(all_nodes_set - set(acc_list))
    # Cap external counterparty context nodes for fast O(N^2) dense attention on 6 GB VRAM
    max_nodes = max(len(acc_list) + 250, 650)
    if len(ordered_nodes) > max_nodes:
        ordered_nodes = acc_list + ordered_nodes[len(acc_list) : max_nodes]
    node_idx = {node: idx for idx, node in enumerate(ordered_nodes)}
    N = len(ordered_nodes)

    if feature_df is not None and set(acc_list).issubset(set(feature_df["account_id"])):
        # Re-extract only context nodes not already in feature_df
        missing_ctx = [n for n in ordered_nodes if n not in set(feature_df["account_id"])]
        if missing_ctx:
            ctx_feat_df = FeatureExtractorV2.extract_batch(df, missing_ctx)
            full_df = pd.concat([feature_df, ctx_feat_df], ignore_index=True)
        else:
            full_df = feature_df
    else:
        full_df = FeatureExtractorV2.extract_batch(df, ordered_nodes)

    indexed = full_df.set_index("account_id").reindex(ordered_nodes).fillna(0.0)
    X_raw = np.log1p(np.clip(indexed[list(FEATURE_NAMES_V2)].to_numpy(dtype=np.float32), 0.0, None))
    # Preserve sign for net_flow / degree_asymmetry via signed log1p
    net_col = list(FEATURE_NAMES_V2).index("net_flow")
    asym_col = list(FEATURE_NAMES_V2).index("degree_asymmetry")
    raw_orig = indexed[list(FEATURE_NAMES_V2)].to_numpy(dtype=np.float32)
    X_raw[:, net_col] = np.sign(raw_orig[:, net_col]) * np.log1p(np.abs(raw_orig[:, net_col]))
    X_raw[:, asym_col] = raw_orig[:, asym_col]

    if fit_scaler or scaler is None:
        scaler = RobustScaler()
        # Fit scaler strictly on labelled target nodes
        X_scaled = X_raw.copy()
        scaler.fit(X_raw[: len(acc_list)])
        X_scaled = scaler.transform(X_raw)
    else:
        X_scaled = scaler.transform(X_raw)

    X_scaled = np.clip(X_scaled, -10.0, 10.0).astype(np.float32)

    # Symmetric + self-loop adjacency for stable message passing
    adj = np.eye(N, dtype=np.float32)
    if df is not None and not df.empty:
        for row in df.itertuples(index=False):
            u = node_idx.get(str(row.sender_account_id))
            v = node_idx.get(str(row.receiver_account_id))
            if u is not None and v is not None:
                adj[u, v] = 1.0
                adj[v, u] = 1.0

    # Symmetric degree normalization D^{-1/2} A D^{-1/2}
    deg = adj.sum(axis=1)
    deg_inv_sqrt = np.power(np.maximum(deg, 1.0), -0.5)
    adj_norm = (adj * deg_inv_sqrt[:, None]) * deg_inv_sqrt[None, :]

    y_tensor = None
    if labels is not None:
        y_arr = np.asarray([1.0 if labels.get(a, False) else 0.0 for a in acc_list], dtype=np.float32)
        y_tensor = torch.from_numpy(y_arr)

    return (
        torch.from_numpy(X_scaled),
        torch.from_numpy(adj_norm.astype(np.float32)),
        y_tensor,
        scaler,
        node_idx,
    )


class GraphConvNet(nn.Module):
    """2-layer GCN with dropout and residual linear skip."""

    def __init__(self, in_dim: int, hidden_dim: int = 64, dropout: float = 0.25):
        super().__init__()
        self.lin1 = nn.Linear(in_dim, hidden_dim)
        self.lin2 = nn.Linear(hidden_dim, hidden_dim)
        self.skip = nn.Linear(in_dim, hidden_dim)
        self.norm1 = nn.LayerNorm(hidden_dim)
        self.head = nn.Linear(hidden_dim, 1)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor, adj: torch.Tensor) -> torch.Tensor:
        h = torch.matmul(adj, self.lin1(x)) + 0.3 * self.skip(x)
        h = F.gelu(self.norm1(h))
        h = self.dropout(h)
        h = torch.matmul(adj, self.lin2(h)) + h
        h = F.gelu(h)
        return self.head(h).squeeze(-1)


class GraphSAGENet(nn.Module):
    """2-layer GraphSAGE (explicit concatenation of self and mean-aggregated neighbor embeddings)."""

    def __init__(self, in_dim: int, hidden_dim: int = 64, dropout: float = 0.25):
        super().__init__()
        self.self1 = nn.Linear(in_dim, hidden_dim // 2)
        self.nbr1 = nn.Linear(in_dim, hidden_dim // 2)
        self.norm1 = nn.LayerNorm(hidden_dim)
        self.self2 = nn.Linear(hidden_dim, hidden_dim // 2)
        self.nbr2 = nn.Linear(hidden_dim, hidden_dim // 2)
        self.norm2 = nn.LayerNorm(hidden_dim)
        self.head = nn.Sequential(
            nn.Linear(hidden_dim, 32),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(32, 1),
        )
        self.dropout = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor, adj: torch.Tensor) -> torch.Tensor:
        # Row-normalized neighbor aggregate
        row_sum = adj.sum(dim=1, keepdim=True).clamp(min=1.0)
        mean_nbr = torch.matmul(adj / row_sum, x)
        h1 = torch.cat([self.self1(x), self.nbr1(mean_nbr)], dim=-1)
        h1 = self.dropout(F.gelu(self.norm1(h1)))

        nbr2 = torch.matmul(adj / row_sum, h1)
        h2 = torch.cat([self.self2(h1), self.nbr2(nbr2)], dim=-1)
        h2 = F.gelu(self.norm2(h2)) + h1
        return self.head(h2).squeeze(-1)


class GraphAttentionNet(nn.Module):
    """Lightweight masked Graph Attention Network (GAT)."""

    def __init__(self, in_dim: int, hidden_dim: int = 48, dropout: float = 0.25):
        super().__init__()
        self.W1 = nn.Linear(in_dim, hidden_dim, bias=False)
        self.a_src = nn.Parameter(torch.empty(hidden_dim, 1))
        self.a_dst = nn.Parameter(torch.empty(hidden_dim, 1))
        nn.init.xavier_uniform_(self.a_src)
        nn.init.xavier_uniform_(self.a_dst)
        self.norm = nn.LayerNorm(hidden_dim)
        self.skip = nn.Linear(in_dim, hidden_dim)
        self.head = nn.Linear(hidden_dim, 1)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor, adj: torch.Tensor) -> torch.Tensor:
        h = self.W1(x)
        e_src = torch.matmul(h, self.a_src)  # [N, 1]
        e_dst = torch.matmul(h, self.a_dst)  # [N, 1]
        attn_logits = F.leaky_relu(e_src + e_dst.transpose(0, 1), negative_slope=0.2)
        mask = adj > 0
        attn_logits = attn_logits.masked_fill(~mask, -1e9)
        alpha = F.softmax(attn_logits, dim=-1)
        alpha = self.dropout(alpha)
        out = torch.matmul(alpha, h) + 0.4 * self.skip(x)
        out = F.gelu(self.norm(out))
        return self.head(out).squeeze(-1)


class SAGEConvLayer(nn.Module):
    """Inductive GraphSAGE layer combining self and mean-aggregated neighbor representations."""

    def __init__(self, in_dim: int, out_dim: int):
        super().__init__()
        half = max(1, out_dim // 2)
        rem = max(1, out_dim - half)
        self.self_lin = nn.Linear(in_dim, half)
        self.nbr_lin = nn.Linear(in_dim, rem)

    def forward(self, x: torch.Tensor, adj: torch.Tensor) -> torch.Tensor:
        row_sum = adj.sum(dim=1, keepdim=True).clamp(min=1.0)
        mean_nbr = torch.matmul(adj / row_sum, x)
        return torch.cat([self.self_lin(x), self.nbr_lin(mean_nbr)], dim=-1)


class GATConvLayer(nn.Module):
    """Masked single-head Graph Attention layer returning features and normalized attention matrix."""

    def __init__(self, in_dim: int, out_dim: int, dropout: float = 0.25):
        super().__init__()
        self.proj = nn.Linear(in_dim, out_dim, bias=False)
        self.a_src = nn.Parameter(torch.empty(out_dim, 1))
        self.a_dst = nn.Parameter(torch.empty(out_dim, 1))
        nn.init.xavier_uniform_(self.a_src)
        nn.init.xavier_uniform_(self.a_dst)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x: torch.Tensor, adj: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        h = self.proj(x)
        e_src = torch.matmul(h, self.a_src)
        e_dst = torch.matmul(h, self.a_dst)
        attn_logits = F.leaky_relu(e_src + e_dst.transpose(0, 1), negative_slope=0.2)
        attn_logits = attn_logits.masked_fill(adj <= 0, -1e9)
        alpha = F.softmax(attn_logits, dim=-1)
        alpha_drop = self.dropout(alpha)
        return torch.matmul(alpha_drop, h), alpha


class HybridGraphSAGEGATNet(nn.Module):
    """Serving-grade 3-layer hybrid GNN: SAGEConv -> GATConv -> SAGEConv + residual skip + 3-layer MLP head."""

    def __init__(self, in_dim: int, hidden_dim: int = 64, dropout: float = 0.25):
        super().__init__()
        self.sage1 = SAGEConvLayer(in_dim, hidden_dim)
        self.norm1 = nn.LayerNorm(hidden_dim)
        self.gat2 = GATConvLayer(hidden_dim, hidden_dim, dropout=dropout)
        self.norm2 = nn.LayerNorm(hidden_dim)
        self.sage3 = SAGEConvLayer(hidden_dim, hidden_dim)
        self.norm3 = nn.LayerNorm(hidden_dim)
        self.input_skip = nn.Linear(in_dim, hidden_dim)
        self.dropout = nn.Dropout(dropout)
        self.mlp_head = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim // 2, 16),
            nn.GELU(),
            nn.Linear(16, 1),
        )

    def forward_with_attention(
        self, x: torch.Tensor, adj: torch.Tensor
    ) -> tuple[torch.Tensor, torch.Tensor]:
        h1 = self.dropout(F.gelu(self.norm1(self.sage1(x, adj))))
        h2_raw, attn = self.gat2(h1, adj)
        h2 = self.dropout(F.gelu(self.norm2(h2_raw + h1)))
        h3_raw = self.sage3(h2, adj)
        # Residual skip directly from input features into layer-3 representation
        h3 = F.gelu(self.norm3(h3_raw + 0.35 * self.input_skip(x)))
        logits = self.mlp_head(h3).squeeze(-1)
        return logits, attn

    def forward(self, x: torch.Tensor, adj: torch.Tensor) -> torch.Tensor:
        logits, _ = self.forward_with_attention(x, adj)
        return logits


def train_and_evaluate_gnn(
    arch: str,
    tr_df: pd.DataFrame,
    tr_truth: Mapping[str, bool],
    va_df: pd.DataFrame,
    va_truth: Mapping[str, bool],
    te_df: pd.DataFrame,
    te_truth: Mapping[str, bool],
    *,
    tr_feat_df: pd.DataFrame | None = None,
    va_feat_df: pd.DataFrame | None = None,
    te_feat_df: pd.DataFrame | None = None,
    precomputed_tensors: tuple | None = None,
    seed: int = 42,
    epochs: int = 80,
    patience: int = 15,
) -> dict[str, Any]:
    """Train a GNN strictly on the training snapshot, validate on val snapshot, score test snapshot once."""
    torch.manual_seed(seed)
    np.random.seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    tr_acc = sorted(tr_truth)
    va_acc = sorted(va_truth)
    te_acc = sorted(te_truth)

    t0 = time.monotonic()
    if precomputed_tensors is not None:
        X_tr, adj_tr, y_tr, X_va, adj_va, y_va, X_te, adj_te, y_te = precomputed_tensors
    else:
        X_tr, adj_tr, y_tr, scaler, _ = build_causal_graph_tensors(
            tr_df, tr_acc, tr_truth, feature_df=tr_feat_df, fit_scaler=True
        )
        X_va, adj_va, y_va, _, _ = build_causal_graph_tensors(
            va_df, va_acc, va_truth, feature_df=va_feat_df, scaler=scaler, fit_scaler=False
        )
        X_te, adj_te, y_te, _, _ = build_causal_graph_tensors(
            te_df, te_acc, te_truth, feature_df=te_feat_df, scaler=scaler, fit_scaler=False
        )

    in_dim = X_tr.shape[1]
    if arch == "gcn":
        model: nn.Module = GraphConvNet(in_dim)
    elif arch == "graphsage":
        model = GraphSAGENet(in_dim)
    elif arch == "gat":
        model = GraphAttentionNet(in_dim)
    elif arch == "hybrid_sage_gat":
        model = HybridGraphSAGEGATNet(in_dim)
    else:
        raise ValueError(f"Unsupported GNN architecture: {arch}")

    model = model.to(device)
    X_tr_d, adj_tr_d, y_tr_d = X_tr.to(device), adj_tr.to(device), y_tr.to(device)
    X_va_d, adj_va_d = X_va.to(device), adj_va.to(device)

    pos_cnt = float(y_tr.sum().item())
    neg_cnt = float(len(y_tr) - pos_cnt)
    pos_weight = torch.tensor([max(1.0, neg_cnt / max(1.0, pos_cnt))], device=device)
    criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    optimizer = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-3)

    best_state = copy.deepcopy(model.state_dict())
    best_val_ap = -1.0
    stale = 0
    y_va_np = y_va.numpy()

    for _epoch in range(1, epochs + 1):
        model.train()
        optimizer.zero_grad()
        logits = model(X_tr_d, adj_tr_d)[: len(tr_acc)]
        loss = criterion(logits, y_tr_d)
        loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), 2.0)
        optimizer.step()

        model.eval()
        with torch.no_grad():
            va_logits = model(X_va_d, adj_va_d)[: len(va_acc)].cpu().numpy()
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
        val_logits = model(X_va_d, adj_va_d)[: len(va_acc)].cpu().numpy()
        val_probs = 1.0 / (1.0 + np.exp(-np.clip(val_logits, -30.0, 30.0)))
        X_te_d, adj_te_d = X_te.to(device), adj_te.to(device)
        test_logits = model(X_te_d, adj_te_d)[: len(te_acc)].cpu().numpy()
        test_probs = 1.0 / (1.0 + np.exp(-np.clip(test_logits, -30.0, 30.0)))

    y_te_np = y_te.numpy()
    roc = float(roc_auc_score(y_te_np, test_probs)) if len(np.unique(y_te_np)) > 1 else 0.0
    pr = float(average_precision_score(y_te_np, test_probs)) if len(np.unique(y_te_np)) > 1 else 0.0

    # Validation-only post-hoc calibration (Platt / Isotonic / Temperature scaling)
    from ml.evaluation import expected_calibration_error, fit_calibrator

    y_va_int = y_va_np.astype(int)
    y_te_int = y_te_np.astype(int)

    def _brier(y_arr: np.ndarray, p_arr: np.ndarray) -> float:
        return round(float(np.mean((p_arr - y_arr) ** 2)), 4)

    # 1. Temperature scaling fitted purely on val_logits minimizing NLL
    best_temp = 1.0
    best_nll = float("inf")
    for temp in np.linspace(0.5, 5.0, 46):
        scaled_p = 1.0 / (1.0 + np.exp(-np.clip(val_logits / temp, -30.0, 30.0)))
        eps = 1e-6
        p_clip = np.clip(scaled_p, eps, 1.0 - eps)
        nll = -float(np.mean(y_va_int * np.log(p_clip) + (1 - y_va_int) * np.log(1.0 - p_clip)))
        if nll < best_nll:
            best_nll = nll
            best_temp = float(temp)

    temp_val_probs = 1.0 / (1.0 + np.exp(-np.clip(val_logits / best_temp, -30.0, 30.0)))
    temp_test_probs = 1.0 / (1.0 + np.exp(-np.clip(test_logits / best_temp, -30.0, 30.0)))

    # 2. Platt & Isotonic CV selection fitted purely on val_probs
    platt_cal = fit_calibrator(val_probs, y_va_int, method="platt", seed=seed)
    platt_val_probs = np.clip(platt_cal.predict(val_probs), 0.0, 1.0)
    platt_test_probs = np.clip(platt_cal.predict(test_probs), 0.0, 1.0)

    auto_cal = fit_calibrator(val_probs, y_va_int, method="auto", seed=seed)
    auto_val_probs = np.clip(auto_cal.predict(val_probs), 0.0, 1.0)
    auto_test_probs = np.clip(auto_cal.predict(test_probs), 0.0, 1.0)

    # Choose between temperature vs platt vs auto purely on validation Brier
    cal_candidates = [
        ("temperature_scaling", temp_val_probs, temp_test_probs),
        ("platt", platt_val_probs, platt_test_probs),
        (auto_cal.method, auto_val_probs, auto_test_probs),
    ]
    best_method, cal_val_probs, cal_test_probs = min(
        cal_candidates, key=lambda item: float(np.mean((item[1] - y_va_int) ** 2))
    )

    raw_val_ece = round(float(expected_calibration_error(y_va_int, val_probs)), 4)
    raw_test_ece = round(float(expected_calibration_error(y_te_int, test_probs)), 4)
    cal_val_ece = round(float(expected_calibration_error(y_va_int, cal_val_probs)), 4)
    cal_test_ece = round(float(expected_calibration_error(y_te_int, cal_test_probs)), 4)

    return {
        "architecture": arch,
        "device": str(device),
        "train_duration_ms": train_ms,
        "val_probs": {a: float(p) for a, p in zip(va_acc, val_probs)},
        "test_probs": {a: float(p) for a, p in zip(te_acc, test_probs)},
        "raw_val_probs": {a: float(p) for a, p in zip(va_acc, val_probs)},
        "raw_test_probs": {a: float(p) for a, p in zip(te_acc, test_probs)},
        "calibrated_val_probs": {a: float(p) for a, p in zip(va_acc, cal_val_probs)},
        "calibrated_test_probs": {a: float(p) for a, p in zip(te_acc, cal_test_probs)},
        "calibration": {
            "method": best_method,
            "temperature": round(best_temp, 3),
            "calibrated_on": "validation_split_only",
            "raw_val_ece": raw_val_ece,
            "calibrated_val_ece": cal_val_ece,
            "raw_test_ece": raw_test_ece,
            "calibrated_test_ece": cal_test_ece,
            "raw_test_brier": _brier(y_te_int, test_probs),
            "calibrated_test_brier": _brier(y_te_int, cal_test_probs),
            "temp_test_ece": round(float(expected_calibration_error(y_te_int, temp_test_probs)), 4),
            "platt_test_ece": round(float(expected_calibration_error(y_te_int, platt_test_probs)), 4),
            "auto_test_ece": round(float(expected_calibration_error(y_te_int, auto_test_probs)), 4),
            "is_raw_uncalibrated": bool(raw_test_ece > 0.12),
            "is_calibrated_acceptable": bool(cal_test_ece <= 0.12),
            "serving_guard": "NEVER_EXPOSE_RAW_GNN_SCORES_AS_CALIBRATED_PROBABILITIES",
        },
        "test_roc_auc": round(roc, 4),
        "test_pr_auc": round(pr, 4),
    }


def train_hybrid_gnn_artifact(
    tr_df: pd.DataFrame,
    tr_truth: Mapping[str, bool],
    va_df: pd.DataFrame,
    va_truth: Mapping[str, bool],
    te_df: pd.DataFrame,
    te_truth: Mapping[str, bool],
    *,
    model_dir: str | None = None,
    dataset_name: str = "synthetic_v4_chronological",
    seed: int = 202609,
    epochs: int = 60,
    patience: int = 12,
    rf_val_probs: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Train HybridGraphSAGEGATNet cleanly, fit validation-only calibrator + RF/GNN stacker, and write SHA-256 manifest."""
    import hashlib
    import os
    import tempfile
    from sklearn.linear_model import LogisticRegression
    from ml.evaluation import expected_calibration_error, fit_calibrator
    from ml.signals import FEATURE_SCHEMA_VERSION, feature_schema_digest
    from ml.registry import MODEL_DIR, artifact_paths, atomic_write_json, build_manifest

    torch.manual_seed(seed)
    np.random.seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    tr_acc = sorted(tr_truth)
    va_acc = sorted(va_truth)
    te_acc = sorted(te_truth)

    X_tr, adj_tr, y_tr, scaler, _ = build_causal_graph_tensors(tr_df, tr_acc, tr_truth, fit_scaler=True)
    X_va, adj_va, y_va, _, _ = build_causal_graph_tensors(va_df, va_acc, va_truth, scaler=scaler, fit_scaler=False)
    X_te, adj_te, y_te, _, _ = build_causal_graph_tensors(te_df, te_acc, te_truth, scaler=scaler, fit_scaler=False)

    in_dim = X_tr.shape[1]
    model = HybridGraphSAGEGATNet(in_dim).to(device)
    X_tr_d, adj_tr_d, y_tr_d = X_tr.to(device), adj_tr.to(device), y_tr.to(device)
    X_va_d, adj_va_d = X_va.to(device), adj_va.to(device)

    pos_cnt = float(y_tr.sum().item())
    neg_cnt = float(len(y_tr) - pos_cnt)
    pos_weight = torch.tensor([max(1.0, neg_cnt / max(1.0, pos_cnt))], device=device)
    criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    optimizer = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-3)

    best_state = copy.deepcopy(model.state_dict())
    best_val_ap = -1.0
    stale = 0
    y_va_np = y_va.numpy()

    t0 = time.monotonic()
    for _epoch in range(1, epochs + 1):
        model.train()
        optimizer.zero_grad()
        logits = model(X_tr_d, adj_tr_d)[: len(tr_acc)]
        loss = criterion(logits, y_tr_d)
        loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), 2.0)
        optimizer.step()

        model.eval()
        with torch.no_grad():
            va_logits = model(X_va_d, adj_va_d)[: len(va_acc)].cpu().numpy()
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
        va_logits = model(X_va_d, adj_va_d)[: len(va_acc)].cpu().numpy()
        val_probs = 1.0 / (1.0 + np.exp(-np.clip(va_logits, -30.0, 30.0)))
        X_te_d, adj_te_d = X_te.to(device), adj_te.to(device)
        te_logits = model(X_te_d, adj_te_d)[: len(te_acc)].cpu().numpy()
        test_probs = 1.0 / (1.0 + np.exp(-np.clip(te_logits, -30.0, 30.0)))

    y_va_int = y_va_np.astype(int)
    y_te_int = y_te.numpy().astype(int)

    calibrator = fit_calibrator(val_probs, y_va_int, method="auto", seed=seed)
    cal_val = np.clip(calibrator.predict(val_probs), 0.0, 1.0)
    cal_test = np.clip(calibrator.predict(test_probs), 0.0, 1.0)

    stacker_weights: dict[str, float] | None = None
    if rf_val_probs and len(np.unique(y_va_int)) > 1:
        p_rf_va = np.asarray([float(rf_val_probs.get(a, 0.5)) for a in va_acc], dtype=float)
        X_meta = np.column_stack([p_rf_va, cal_val])
        meta_clf = LogisticRegression(C=1.0, class_weight="balanced", max_iter=500, random_state=seed)
        meta_clf.fit(X_meta, y_va_int)
        stacker_weights = {
            "intercept": round(float(meta_clf.intercept_[0]), 6),
            "rf_coef": round(float(meta_clf.coef_[0][0]), 6),
            "gnn_coef": round(float(meta_clf.coef_[0][1]), 6),
            "method": "validation_logistic_regression",
        }

    cal_params: dict[str, Any] = calibrator.to_dict()

    target_dir = str(model_dir or MODEL_DIR)
    os.makedirs(target_dir, exist_ok=True)
    artifact_path, meta_path = artifact_paths(target_dir, "gnn_sage_gat.pt", "gnn_sage_gat_meta.json")

    checkpoint = {
        "architecture": "HybridGraphSAGEGATNet",
        "version": "1.0.0",
        "in_dim": int(in_dim),
        "hidden_dim": 64,
        "dropout": 0.25,
        "feature_names": list(FEATURE_NAMES_V2),
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "state_dict": {k: v.cpu() for k, v in best_state.items()},
        "scaler_center": scaler.center_.tolist() if scaler.center_ is not None else [0.0] * in_dim,
        "scaler_scale": scaler.scale_.tolist() if scaler.scale_ is not None else [1.0] * in_dim,
        "calibration": cal_params,
        "stacker_weights": stacker_weights,
        "seed": int(seed),
    }

    fd, tmp_name = tempfile.mkstemp(dir=target_dir, suffix=".pt.tmp")
    os.close(fd)
    try:
        torch.save(checkpoint, tmp_name)
        os.replace(tmp_name, artifact_path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)

    val_roc = round(float(roc_auc_score(y_va_int, cal_val)), 4) if len(np.unique(y_va_int)) > 1 else 0.5
    val_pr = round(float(average_precision_score(y_va_int, cal_val)), 4) if len(np.unique(y_va_int)) > 1 else 0.0
    test_roc = round(float(roc_auc_score(y_te_int, cal_test)), 4) if len(np.unique(y_te_int)) > 1 else 0.5
    test_pr = round(float(average_precision_score(y_te_int, cal_test)), 4) if len(np.unique(y_te_int)) > 1 else 0.0
    val_ece = round(float(expected_calibration_error(y_va_int, cal_val)), 4)
    test_ece = round(float(expected_calibration_error(y_te_int, cal_test)), 4)

    manifest = build_manifest(
        artifact_path,
        model_name="AEGIS Hybrid GraphSAGE-GAT Detector (SAGE->GAT->SAGE)",
        version="1.0.0",
        model_type="PyTorch-HybridGraphSAGEGATNet",
        training={
            "dataset_name": dataset_name,
            "seed": int(seed),
            "samples": int(len(tr_acc)),
            "val_samples": int(len(va_acc)),
            "test_samples": int(len(te_acc)),
            "feature_schema_version": FEATURE_SCHEMA_VERSION,
            "feature_schema_digest": feature_schema_digest(),
            "features": list(FEATURE_NAMES_V2),
            "feature_matrix_sha256": hashlib.sha256(X_tr.numpy().tobytes()).hexdigest(),
            "train_duration_ms": train_ms,
        },
        extra={
            "calibration": {
                "method": calibrator.method,
                "fitted_on": "validation_split",
                "probability_calibrated": True,
                "val_ece": val_ece,
                "test_ece": test_ece,
            },
            "stacker_weights": stacker_weights,
            "metrics": {
                "validation": {"roc_auc": val_roc, "pr_auc": val_pr, "ece": val_ece},
                "test": {"roc_auc": test_roc, "pr_auc": test_pr, "ece": test_ece},
            },
            "deployment": {
                "status": "FEATURE_FLAGGED",
                "feature_flag": "ENABLE_LIVE_GNN",
                "validated_on_synthetic_only": True,
            },
        },
    )
    atomic_write_json(meta_path, manifest)
    return {
        "artifact_path": str(artifact_path),
        "meta_path": str(meta_path),
        "sha256": manifest["sha256"],
        "metrics": manifest["metrics"],
        "stacker_weights": stacker_weights,
    }

# --- graph/gnn_service.py ---
"""AEGIS — Serving-Grade Live GNN Inference Service (Hybrid SAGE->GAT->SAGE).

Design Guarantees:
1. SHA-256 & runtime provenance verified via `ml.registry` (verify_artifact) (`ModelRegistry`).
   Tampered or missing checkpoints fail closed (`gnn_score=None`, `status="gnn_unavailable"`).
2. Bounded per-org K-hop + recent-N-days subgraph extraction (`build_bounded_account_subgraph`)
   prevents full-graph rebuilds on every API / Celery request.
3. Explicit inference latency budget (`timeout_ms=300.0` default); deadline overruns return
   `status="gnn_unavailable"` (`unavailable_reason="LATENCY_BUDGET_EXCEEDED"`), never throwing.
4. Deterministic node ordering & `eval()` inference; returns calibrated `gnn_score` (0..1)
   plus top GAT neighbor attention weights for analyst explainability.
"""

from collections import deque
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from dataclasses import dataclass, field
from datetime import timedelta
import math
from pathlib import Path
import threading
import time
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd
from sklearn.preprocessing import RobustScaler
import torch

from ml.signals import FEATURE_NAMES_V2, FEATURE_SCHEMA_VERSION, FeatureExtractorV2
from ml.graph import HybridGraphSAGEGATNet, build_causal_graph_tensors
from ml.registry import MODEL_DIR, artifact_paths, verify_artifact


@dataclass
class GNNPredictionResult:
    account_id: str
    gnn_score: float | None = None  # Calibrated probability [0, 1]; None when unavailable/timeout
    gnn_risk_score_100: float | None = None
    gnn_version: str = "1.0.0"
    model_key: str = "gnn_hybrid_sage_gat"
    status: str = "gnn_unavailable"  # VERIFIED | gnn_unavailable | DISABLED | INSUFFICIENT_TOPOLOGY
    unavailable_reason: str = ""
    top_neighbor_attentions: list[dict[str, Any]] = field(default_factory=list)
    latency_ms: float = 0.0
    subgraph_nodes: int = 0
    subgraph_edges: int = 0
    calibration_status: str = "UNAVAILABLE"
    stacker_weights: dict[str, float] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "account_id": self.account_id,
            "gnn_score": self.gnn_score,
            "gnn_risk_score_100": self.gnn_risk_score_100,
            "gnn_version": self.gnn_version,
            "model_key": self.model_key,
            "status": self.status,
            "unavailable_reason": self.unavailable_reason,
            "top_neighbor_attentions": self.top_neighbor_attentions,
            "latency_ms": self.latency_ms,
            "subgraph_nodes": self.subgraph_nodes,
            "subgraph_edges": self.subgraph_edges,
            "calibration_status": self.calibration_status,
            "stacker_weights": self.stacker_weights,
        }


def build_bounded_account_subgraph(
    df: pd.DataFrame,
    target_accounts: Sequence[str],
    *,
    lookback_days: int = 30,
    hops: int = 2,
    max_nodes: int = 250,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Extract a bounded recent-N-days, K-hop subgraph around `target_accounts`.

    Deterministic ordering guarantees reproducible tensors and inference scores.
    """
    if df is None or df.empty or not target_accounts:
        return pd.DataFrame(), {"nodes": 0, "edges": 0}

    work = df
    if "timestamp" in work.columns and lookback_days > 0:
        ts = pd.to_datetime(work["timestamp"], errors="coerce", utc=True)
        valid_ts = ts.dropna()
        if not valid_ts.empty:
            cutoff = valid_ts.max() - timedelta(days=int(lookback_days))
            mask = ts >= cutoff
            filtered = work.loc[mask]
            if not filtered.empty:
                work = filtered

    # Build deterministic undirected adjacency lookup for bounded K-hop expansion
    nbrs: dict[str, set[str]] = {}
    src_col = work["sender_account_id"].astype(str).tolist()
    dst_col = work["receiver_account_id"].astype(str).tolist()
    for u, v in zip(src_col, dst_col):
        nbrs.setdefault(u, set()).add(v)
        nbrs.setdefault(v, set()).add(u)

    visited: list[str] = []
    seen: set[str] = set()
    queue: deque[tuple[str, int]] = deque()
    for acc in sorted(set(str(a) for a in target_accounts)):
        seen.add(acc)
        visited.append(acc)
        queue.append((acc, 0))

    cap = max(len(visited), int(max_nodes))
    while queue and len(visited) < cap:
        curr, depth = queue.popleft()
        if depth >= max(1, int(hops)):
            continue
        for nxt in sorted(nbrs.get(curr, ())):
            if nxt not in seen:
                seen.add(nxt)
                visited.append(nxt)
                if len(visited) >= cap:
                    break
                queue.append((nxt, depth + 1))

    sub_mask = work["sender_account_id"].astype(str).isin(seen) & work["receiver_account_id"].astype(str).isin(seen)
    sub_df = work.loc[sub_mask].copy().reset_index(drop=True)
    return sub_df, {"nodes": len(seen), "edges": int(len(sub_df))}


def _apply_saved_calibration(raw_prob: float, cal_spec: Mapping[str, Any] | None) -> float:
    p = float(min(1.0, max(0.0, raw_prob)))
    if not cal_spec:
        return p
    method = str(cal_spec.get("method", "none")).lower()
    if method == "constant" and cal_spec.get("constant") is not None:
        return float(min(1.0, max(0.0, float(cal_spec["constant"]))))
    if method == "isotonic" and cal_spec.get("x_thresholds") and cal_spec.get("y_thresholds"):
        xs = np.asarray(cal_spec["x_thresholds"], dtype=float)
        ys = np.asarray(cal_spec["y_thresholds"], dtype=float)
        return float(np.clip(np.interp(p, xs, ys), 0.0, 1.0))
    if method == "platt" and ("coefficient" in cal_spec or "coef" in cal_spec) and "intercept" in cal_spec:
        mean = float(cal_spec.get("mean", 0.0))
        scale = float(cal_spec.get("scale", 1.0)) or 1.0
        coef = float(cal_spec.get("coefficient", cal_spec.get("coef", 1.0)))
        z_raw = (p - mean) / scale
        z = coef * z_raw + float(cal_spec["intercept"])
        z = max(-30.0, min(30.0, z))
        return float(1.0 / (1.0 + math.exp(-z)))
    return p


class LiveGNNService:
    """Lazy-loading, SHA-256 verified, timeout-bounded Hybrid SAGE-GAT inference engine."""

    def __init__(self, model_dir: str | Path | None = None, *, default_timeout_ms: float = 300.0):
        self.model_dir = str(model_dir or MODEL_DIR)
        self.model_path, self.meta_path = artifact_paths(
            self.model_dir, "gnn_sage_gat.pt", "gnn_sage_gat_meta.json"
        )
        self.default_timeout_ms = float(default_timeout_ms)
        self._lock = threading.Lock()
        self._loaded_sha: str | None = None
        self._model: HybridGraphSAGEGATNet | None = None
        self._scaler: RobustScaler | None = None
        self._meta: dict[str, Any] = {}
        self._checkpoint: dict[str, Any] = {}
        self._provenance: dict[str, Any] = {}
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="aegis-gnn")

    def _ensure_loaded(self) -> tuple[bool, str, str]:
        """Lazy load and verify SHA-256 + schema on every first load or file change."""
        with self._lock:
            status = verify_artifact(self.model_path, self.meta_path)
            self._provenance = status.to_dict()
            if status.status != "VERIFIED":
                self._model = None
                self._loaded_sha = None
                return False, status.status, status.reason

            if self._model is not None and self._loaded_sha == status.sha256:
                return True, "VERIFIED", ""

            try:
                ckpt = torch.load(self.model_path, map_location="cpu", weights_only=True)
                if not isinstance(ckpt, dict) or ckpt.get("architecture") != "HybridGraphSAGEGATNet":
                    raise TypeError("Unsupported or invalid GNN checkpoint structure.")
                if ckpt.get("feature_schema_version") != FEATURE_SCHEMA_VERSION:
                    raise ValueError(
                        f"Feature schema mismatch: {ckpt.get('feature_schema_version')} != {FEATURE_SCHEMA_VERSION}"
                    )

                in_dim = int(ckpt.get("in_dim", len(FEATURE_NAMES_V2)))
                hidden_dim = int(ckpt.get("hidden_dim", 64))
                dropout = float(ckpt.get("dropout", 0.25))
                model = HybridGraphSAGEGATNet(in_dim=in_dim, hidden_dim=hidden_dim, dropout=dropout)
                model.load_state_dict(ckpt["state_dict"])
                model.eval()

                scaler = RobustScaler()
                scaler.center_ = np.asarray(ckpt["scaler_center"], dtype=np.float32)
                scaler.scale_ = np.asarray(ckpt["scaler_scale"], dtype=np.float32)

                self._model = model
                self._scaler = scaler
                self._checkpoint = ckpt
                self._meta = status.metadata or {}
                self._loaded_sha = status.sha256
                return True, "VERIFIED", ""
            except Exception as exc:
                self._model = None
                self._loaded_sha = None
                return False, "CORRUPT_ARTIFACT", f"Failed to load GNN checkpoint: {type(exc).__name__}: {exc}"

    def provenance(self) -> dict[str, Any]:
        self._ensure_loaded()
        return dict(self._provenance)

    def _run_forward(
        self,
        accounts: Sequence[str],
        df: pd.DataFrame,
        *,
        lookback_days: int,
        hops: int,
        max_nodes: int,
        deadline: float,
    ) -> dict[str, GNNPredictionResult]:
        t0 = time.monotonic()
        ver = str(self._meta.get("version") or self._checkpoint.get("version") or "1.0.0")
        cal_spec = self._checkpoint.get("calibration")
        stacker = self._checkpoint.get("stacker_weights")

        if time.monotonic() > deadline:
            return {
                a: GNNPredictionResult(
                    account_id=a,
                    gnn_version=ver,
                    status="gnn_unavailable",
                    unavailable_reason="LATENCY_BUDGET_EXCEEDED",
                    latency_ms=round((time.monotonic() - t0) * 1000.0, 2),
                )
                for a in accounts
            }

        sub_df, graph_stats = build_bounded_account_subgraph(
            df,
            accounts,
            lookback_days=lookback_days,
            hops=hops,
            max_nodes=max_nodes,
        )
        if sub_df.empty or graph_stats["edges"] == 0:
            return {
                a: GNNPredictionResult(
                    account_id=a,
                    gnn_version=ver,
                    status="INSUFFICIENT_TOPOLOGY",
                    unavailable_reason="No graph edges in bounded window.",
                    latency_ms=round((time.monotonic() - t0) * 1000.0, 2),
                    subgraph_nodes=graph_stats["nodes"],
                    subgraph_edges=0,
                )
                for a in accounts
            }

        if time.monotonic() > deadline:
            return {
                a: GNNPredictionResult(
                    account_id=a,
                    gnn_version=ver,
                    status="gnn_unavailable",
                    unavailable_reason="LATENCY_BUDGET_EXCEEDED",
                    latency_ms=round((time.monotonic() - t0) * 1000.0, 2),
                    subgraph_nodes=graph_stats["nodes"],
                    subgraph_edges=graph_stats["edges"],
                )
                for a in accounts
            }

        ordered_targets = list(accounts)
        all_nodes = sorted(
            set(sub_df["sender_account_id"].astype(str)).union(sub_df["receiver_account_id"].astype(str))
        )
        feat_df = FeatureExtractorV2.extract_batch(sub_df, all_nodes)
        X, adj, _, _, node_idx = build_causal_graph_tensors(
            sub_df,
            ordered_targets,
            feature_df=feat_df,
            scaler=self._scaler,
            fit_scaler=False,
        )

        if time.monotonic() > deadline:
            return {
                a: GNNPredictionResult(
                    account_id=a,
                    gnn_version=ver,
                    status="gnn_unavailable",
                    unavailable_reason="LATENCY_BUDGET_EXCEEDED",
                    latency_ms=round((time.monotonic() - t0) * 1000.0, 2),
                    subgraph_nodes=int(X.shape[0]),
                    subgraph_edges=graph_stats["edges"],
                )
                for a in accounts
            }

        assert self._model is not None  # noqa: S101 - invariant checked inside trusted serving path
        idx_to_node = {idx: name for name, idx in node_idx.items()}
        with torch.no_grad():
            logits, attn = self._model.forward_with_attention(X, adj)
            logits_np = logits.cpu().numpy()
            attn_np = attn.cpu().numpy()

        total_ms = round((time.monotonic() - t0) * 1000.0, 2)
        if time.monotonic() > deadline:
            return {
                a: GNNPredictionResult(
                    account_id=a,
                    gnn_version=ver,
                    status="gnn_unavailable",
                    unavailable_reason="LATENCY_BUDGET_EXCEEDED",
                    latency_ms=total_ms,
                    subgraph_nodes=int(X.shape[0]),
                    subgraph_edges=graph_stats["edges"],
                )
                for a in accounts
            }

        results: dict[str, GNNPredictionResult] = {}
        for acc in ordered_targets:
            i = node_idx.get(acc)
            if i is None:
                results[acc] = GNNPredictionResult(
                    account_id=acc,
                    gnn_version=ver,
                    status="INSUFFICIENT_TOPOLOGY",
                    unavailable_reason="Account missing in bounded subgraph.",
                    latency_ms=total_ms,
                    subgraph_nodes=int(X.shape[0]),
                    subgraph_edges=graph_stats["edges"],
                )
                continue

            raw_logit = float(np.clip(logits_np[i], -30.0, 30.0))
            raw_p = 1.0 / (1.0 + math.exp(-raw_logit))
            cal_p = round(_apply_saved_calibration(raw_p, cal_spec), 6)

            row_attn = attn_np[i]
            nbr_indices = np.argsort(row_attn)[::-1]
            top_neighbors: list[dict[str, Any]] = []
            for j in nbr_indices:
                j_int = int(j)
                if j_int == i:
                    continue
                w = float(row_attn[j_int])
                if w <= 1e-4 or float(adj[i, j_int].item()) <= 0.0:
                    continue
                top_neighbors.append({
                    "neighbor_account_id": idx_to_node.get(j_int, f"node_{j_int}"),
                    "attention_weight": round(w, 4),
                })
                if len(top_neighbors) >= 5:
                    break

            results[acc] = GNNPredictionResult(
                account_id=acc,
                gnn_score=cal_p,
                gnn_risk_score_100=round(cal_p * 100.0, 2),
                gnn_version=ver,
                status="VERIFIED",
                top_neighbor_attentions=top_neighbors,
                latency_ms=total_ms,
                subgraph_nodes=int(X.shape[0]),
                subgraph_edges=graph_stats["edges"],
                calibration_status=str((cal_spec or {}).get("method", "none")).upper(),
                stacker_weights=dict(stacker) if isinstance(stacker, dict) else None,
            )
        return results

    def score_accounts_batch(
        self,
        accounts: Sequence[str],
        df: pd.DataFrame,
        *,
        timeout_ms: float | None = None,
        lookback_days: int = 30,
        hops: int = 2,
        max_nodes: int = 250,
    ) -> dict[str, GNNPredictionResult]:
        """Score a batch of target accounts with SHA-256 verification and strict timeout budget."""
        t_start = time.monotonic()
        acc_list = [str(a) for a in accounts]
        if not acc_list:
            return {}

        ok, load_status, reason = self._ensure_loaded()
        if not ok:
            return {
                a: GNNPredictionResult(
                    account_id=a,
                    status="gnn_unavailable",
                    unavailable_reason=f"{load_status}: {reason}",
                    latency_ms=round((time.monotonic() - t_start) * 1000.0, 2),
                )
                for a in acc_list
            }

        budget_ms = float(self.default_timeout_ms if timeout_ms is None else timeout_ms)
        if budget_ms <= 0.0:
            return {
                a: GNNPredictionResult(
                    account_id=a,
                    gnn_version=str(self._meta.get("version") or "1.0.0"),
                    status="gnn_unavailable",
                    unavailable_reason="LATENCY_BUDGET_EXCEEDED",
                    latency_ms=0.0,
                )
                for a in acc_list
            }

        t_infer_start = time.monotonic()
        deadline = t_infer_start + (budget_ms / 1000.0)
        fut = self._executor.submit(
            self._run_forward,
            acc_list,
            df,
            lookback_days=lookback_days,
            hops=hops,
            max_nodes=max_nodes,
            deadline=deadline,
        )
        try:
            return fut.result(timeout=max(0.001, budget_ms / 1000.0))
        except FuturesTimeoutError:
            return {
                a: GNNPredictionResult(
                    account_id=a,
                    gnn_version=str(self._meta.get("version") or "1.0.0"),
                    status="gnn_unavailable",
                    unavailable_reason="LATENCY_BUDGET_EXCEEDED",
                    latency_ms=round((time.monotonic() - t_start) * 1000.0, 2),
                )
                for a in acc_list
            }
        except Exception as exc:
            return {
                a: GNNPredictionResult(
                    account_id=a,
                    gnn_version=str(self._meta.get("version") or "1.0.0"),
                    status="gnn_unavailable",
                    unavailable_reason=f"INFERENCE_ERROR: {type(exc).__name__}",
                    latency_ms=round((time.monotonic() - t_start) * 1000.0, 2),
                )
                for a in acc_list
            }

    def score_account(
        self,
        account_id: str,
        df: pd.DataFrame,
        *,
        timeout_ms: float | None = None,
        lookback_days: int = 30,
        hops: int = 2,
        max_nodes: int = 250,
    ) -> GNNPredictionResult:
        res = self.score_accounts_batch(
            [account_id],
            df,
            timeout_ms=timeout_ms,
            lookback_days=lookback_days,
            hops=hops,
            max_nodes=max_nodes,
        )
        return res[str(account_id)]

# --- graph/intelligence_v2.py ---
"""
AEGIS — Graph Intelligence V2 (Structural & Reciprocity-Calibrated Graph Engine)

Fixes concrete V1 graph defects identified in docs/ML_ROOT_CAUSE_ANALYSIS.md:
1. Excludes 2-node reciprocal pairs (A <-> B) from `CIRCULAR_FUND_ROUTING`
   so ordinary bill splitters, refund loops, and family pools do not score 100.
2. Detects directed cycles strictly of length >= 3 (`A -> B -> ... -> A`).
3. Measures reciprocity & counterparty repeat ratios to discount legitimate
   merchant/payroll/bill-splitting hubs vs asymmetric one-way funneling.
4. Distinguishes **missing/sparse topology** (`in_deg + out_deg <= 2` or
   no multi-party spread) from genuine low-risk evidence, returning
   `topology_informative: bool` for Missing-Evidence-Aware Fusion V2.
"""

from dataclasses import dataclass, field
from typing import Any, Optional

import networkx as nx
import pandas as pd

from ml.signals import load_detection_thresholds
from ml.signals import P0Config
from ml.fusion import EvidenceItem, EvidenceSeverity, EvidenceSourceType
from ml.graph import FinancialGraphEngine, GraphContext


@dataclass
class GraphIntelligenceV2Result:
    account_id: str
    graph_risk_score: float = 0.0
    topology_informative: bool = False
    reciprocity_ratio: float = 0.0
    in_degree: int = 0
    out_degree: int = 0
    cycles_3plus: list[list[str]] = field(default_factory=list)
    shared_device_accounts: list[str] = field(default_factory=list)
    detected_patterns: list[dict[str, Any]] = field(default_factory=list)
    evidence_items: list[EvidenceItem] = field(default_factory=list)
    explanation: str = ""
    pagerank: float = 0.0
    local_clustering: float = 0.0


def _find_cycles_3plus(
    graph: nx.DiGraph,
    target: str,
    max_len: int = 5,
    max_count: int = 3,
    work_budget: int = 3000,
) -> list[list[str]]:
    """Find directed simple cycles of length >= 3 passing through `target`."""
    if target not in graph or graph.out_degree(target) == 0 or graph.in_degree(target) == 0:
        return []
    found: list[list[str]] = []
    expansions = 0

    def _dfs(curr: str, path: list[str], visited: set[str]) -> None:
        nonlocal expansions
        if len(path) > max_len or len(found) >= max_count:
            return
        for nbr in graph.successors(curr):
            if expansions >= work_budget:
                return
            expansions += 1
            # Strictly require cycle length >= 3 to exclude 2-node reciprocal A <-> B edges
            if nbr == target and len(path) >= 3:
                found.append(list(path))
                if len(found) >= max_count:
                    return
            elif nbr not in visited and len(path) < max_len:
                visited.add(nbr)
                path.append(nbr)
                _dfs(nbr, path, visited)
                path.pop()
                visited.remove(nbr)
                if len(found) >= max_count:
                    return

    _dfs(target, [target], {target})
    return found


class GraphIntelligenceV2:
    """Calibrated Graph Structural & Topology Engine V2."""

    def __init__(self):
        self._builder = FinancialGraphEngine()

    def build_context(
        self,
        df: pd.DataFrame,
        *,
        p0_config: Optional[P0Config] = None,
    ) -> dict[str, Any]:
        ctx = self._builder.build_context(df, p0_config=p0_config)
        G = ctx.graph
        try:
            pagerank = nx.pagerank(G, alpha=0.85, max_iter=50) if G.number_of_nodes() > 0 else {}
        except Exception:
            pagerank = {}
        try:
            clustering = nx.clustering(G.to_undirected()) if G.number_of_nodes() > 0 else {}
        except Exception:
            clustering = {}
        return {
            "graph_context": ctx,
            "pagerank": pagerank,
            "clustering": clustering,
            "p0_config": p0_config,
        }

    def analyze_account(
        self,
        account_id: str,
        df: Optional[pd.DataFrame] = None,
        v2_context: Optional[dict[str, Any]] = None,
        *,
        p0_config: Optional[P0Config] = None,
    ) -> GraphIntelligenceV2Result:
        if v2_context is None:
            if df is None or df.empty:
                return GraphIntelligenceV2Result(account_id=account_id)
            v2_context = self.build_context(df, p0_config=p0_config)

        cfg = p0_config or v2_context.get("p0_config") or P0Config()
        ctx: GraphContext = v2_context["graph_context"]
        G = ctx.graph
        if not G.has_node(account_id):
            return GraphIntelligenceV2Result(
                account_id=account_id,
                topology_informative=False,
                explanation="Account has no edges in the current transaction graph window (missing topology).",
            )

        in_edges = list(G.in_edges(account_id, data=True))
        out_edges = list(G.out_edges(account_id, data=True))
        in_deg = len(in_edges)
        out_deg = len(out_edges)

        senders = {str(u) for u, _, _ in in_edges if str(u) != account_id}
        receivers = {str(v) for _, v, _ in out_edges if str(v) != account_id}
        all_cp = senders.union(receivers)
        mutual_cp = senders.intersection(receivers)
        reciprocity = float(len(mutual_cp) / len(all_cp)) if all_cp else 0.0

        in_txs = sum(int(d.get("count", 0)) for _, _, d in in_edges)
        out_txs = sum(int(d.get("count", 0)) for _, _, d in out_edges)
        # Identify whether graph topology AND tx volume are sufficient (cold-start: tx_count < cold_start_min_tx)
        topology_informative = (in_txs + out_txs) >= cfg.cold_start_min_tx and (in_deg + out_deg) >= 3
        in_repeat_ratio = 1.0 - (in_deg / in_txs) if in_txs > 0 else 0.0
        out_repeat_ratio = 1.0 - (out_deg / out_txs) if out_txs > 0 else 0.0

        shared_dev: set[str] = set()
        for dev in ctx.account_devices.get(account_id, set()):
            shared_dev.update(ctx.device_accounts.get(dev, set()))
        shared_dev.discard(account_id)

        cycles_3plus = _find_cycles_3plus(G, account_id, max_len=5, max_count=3)

        detected: list[dict[str, Any]] = []
        evidence: list[EvidenceItem] = []
        risk = 0.0

        # 1. 3+ node laundering rings (immune to 2-node A<->B refund false positives)
        if cycles_3plus:
            pts = 45.0
            risk += pts
            detected.append({
                "pattern": "MULTI_HOP_CIRCULAR_RING",
                "description": f"Detected {len(cycles_3plus)} multi-hop (3+ accounts) closed laundering loop(s).",
                "severity": 0.90,
            })
            evidence.append(EvidenceItem(
                source_type=EvidenceSourceType.GRAPH_TOPOLOGY,
                source_record=account_id,
                entity_id=account_id,
                feature="cycle_3plus_ring",
                observed_value=" -> ".join(cycles_3plus[0]),
                expected_value="Acyclic or mutual 2-party only",
                severity=EvidenceSeverity.CRITICAL,
                score_contribution=pts,
                rule_or_model="GraphIntelligenceV2_Cycles3Plus",
                description=f"3+-hop circular routing detected: {' -> '.join(cycles_3plus[0])}.",
            ))

        # 2. Asymmetric Fan-In / Fan-Out / Conduit (heavily discounted when reciprocity >= 0.35 or high repeat merchant)
        hub_discount = 0.35 if reciprocity >= 0.30 else (0.60 if max(in_repeat_ratio, out_repeat_ratio) >= 0.40 else 1.0)

        if in_deg >= 4 and out_deg <= 2 and in_repeat_ratio < 0.45:
            pts = round(35.0 * hub_discount, 1)
            risk += pts
            detected.append({
                "pattern": "ASYMMETRIC_FAN_IN",
                "description": f"Asymmetric fan-in: {in_deg} senders converging to {out_deg} outflows (reciprocity={reciprocity:.2f}).",
                "severity": 0.70,
            })
            evidence.append(EvidenceItem(
                source_type=EvidenceSourceType.GRAPH_TOPOLOGY,
                source_record=account_id,
                entity_id=account_id,
                feature="asymmetric_fan_in",
                observed_value=f"in={in_deg},out={out_deg}",
                expected_value="Balanced or repeat counterparties",
                severity=EvidenceSeverity.HIGH,
                score_contribution=pts,
                rule_or_model="GraphIntelligenceV2_FanIn",
                description=f"Asymmetric collection topology ({in_deg} unique senders -> {out_deg} receivers).",
            ))

        if out_deg >= 4 and in_deg <= 2 and reciprocity < 0.25:
            pts = round(35.0 * hub_discount, 1)
            risk += pts
            detected.append({
                "pattern": "ASYMMETRIC_FAN_OUT",
                "description": f"Asymmetric dispersal to {out_deg} recipients from {in_deg} source(s).",
                "severity": 0.70,
            })
            evidence.append(EvidenceItem(
                source_type=EvidenceSourceType.GRAPH_TOPOLOGY,
                source_record=account_id,
                entity_id=account_id,
                feature="asymmetric_fan_out",
                observed_value=f"in={in_deg},out={out_deg}",
                expected_value="Balanced spend topology",
                severity=EvidenceSeverity.HIGH,
                score_contribution=pts,
                rule_or_model="GraphIntelligenceV2_FanOut",
                description=f"Asymmetric dispersal hub ({in_deg} funding sources -> {out_deg} beneficiaries).",
            ))

        if in_deg >= 3 and out_deg >= 3 and reciprocity < 0.20:
            pts = round(45.0 * hub_discount, 1)
            risk += pts
            detected.append({
                "pattern": "NON_RECIPROCAL_CONDUIT",
                "description": f"One-way funnel conduit: {in_deg} senders -> {out_deg} distinct receivers (reciprocity={reciprocity:.2f}).",
                "severity": 0.85,
            })
            evidence.append(EvidenceItem(
                source_type=EvidenceSourceType.GRAPH_TOPOLOGY,
                source_record=account_id,
                entity_id=account_id,
                feature="non_reciprocal_conduit",
                observed_value=f"in={in_deg},out={out_deg},recip={reciprocity:.2f}",
                expected_value="High reciprocity or single-role account",
                severity=EvidenceSeverity.CRITICAL,
                score_contribution=pts,
                rule_or_model="GraphIntelligenceV2_Conduit",
                description=f"One-way conduit funnel bridging {in_deg} senders to {out_deg} distinct recipients.",
            ))

        # 3. Shared device cluster (requires >= 2 other accounts or pairing with another risk cue to curb 2-person family FPs)
        if len(shared_dev) >= 2 or (len(shared_dev) == 1 and risk > 0):
            pts = min(35.0, 15.0 + 10.0 * len(shared_dev))
            risk += pts
            detected.append({
                "pattern": "MULTI_ACCOUNT_DEVICE_CLUSTER",
                "description": f"Device fingerprint shared across {len(shared_dev) + 1} accounts.",
                "severity": 0.75,
            })
            evidence.append(EvidenceItem(
                source_type=EvidenceSourceType.GRAPH_TOPOLOGY,
                source_record=account_id,
                entity_id=account_id,
                feature="device_cluster",
                observed_value=len(shared_dev),
                expected_value="0-1 family sharing without other risk",
                severity=EvidenceSeverity.HIGH,
                score_contribution=pts,
                rule_or_model="GraphIntelligenceV2_DeviceCluster",
                description=f"Device shared with {len(shared_dev)} other accounts in cluster.",
            ))

        # 4. Shared IP farm (1h time-windowed public IPs, skipping private/CGNAT & NAT allowlist)
        ip_accs, ip_devs = ctx.shared_ip_accounts.get(account_id, (0, 0))
        if ip_accs >= cfg.shared_ip_min_accounts:
            pts = min(35.0, 15.0 + 5.0 * ip_accs)
            risk += pts
            detected.append({
                "pattern": "SHARED_IP_FARM",
                "description": f"Non-allowlisted public IP shared across {ip_accs} accounts within 1h (distinct devices={ip_devs}).",
                "severity": 0.78,
            })
            evidence.append(EvidenceItem(
                source_type=EvidenceSourceType.GRAPH_TOPOLOGY,
                source_record=account_id,
                entity_id=account_id,
                feature="shared_ip_accounts_1h",
                observed_value=ip_accs,
                expected_value=f"< {cfg.shared_ip_min_accounts} accounts per non-allowlisted public IP / 1h",
                severity=EvidenceSeverity.HIGH,
                score_contribution=pts,
                rule_or_model="GraphIntelligenceV2_SharedIPFarm",
                description=f"Public IP shared across {ip_accs} accounts in 1h window (distinct devices={ip_devs}).",
            ))

        # 5. P1 F6 Co-Beneficiary Syndicate
        tcfg = load_detection_thresholds()
        p1_p2 = ctx.p1_p2_context or {}
        min_ben = int(tcfg.get("co_beneficiary_min_senders", 5))
        _, ben_indeg, _ = p1_p2.get("beneficiary_map", {}).get(account_id, (0, 0, 0.0))
        if ben_indeg >= min_ben:
            pts = 35.0
            risk += pts
            detected.append({
                "pattern": "CO_BENEFICIARY_CONCENTRATION",
                "description": f"{ben_indeg} distinct senders routing funds to shared external beneficiary",
                "severity": 0.80,
            })
            evidence.append(EvidenceItem(
                source_type=EvidenceSourceType.GRAPH_TOPOLOGY,
                source_record=account_id,
                entity_id=account_id,
                feature="beneficiary_in_degree",
                observed_value=ben_indeg,
                expected_value=f"< {min_ben} senders per beneficiary",
                severity=EvidenceSeverity.HIGH,
                score_contribution=pts,
                rule_or_model="GraphIntelligenceV2_CoBeneficiary",
                description=f"{ben_indeg} senders converging onto common external beneficiary endpoint.",
            ))

        # 6. P1 F13 Directed Peel Chain (depth >= 3 within 6h, decay 0.85..0.98)
        min_peel = int(tcfg.get("peel_chain_min_hops", 3))
        peel_depth, peel_cons = p1_p2.get("peel_chain_map", {}).get(account_id, (0, 0.0))
        if peel_depth >= min_peel:
            pts = 40.0
            risk += pts
            detected.append({
                "pattern": "PEEL_CHAIN_DETECTED",
                "description": f"Split-hop peel chain depth={peel_depth} in 6h (mean hop ratio={peel_cons:.3f})",
                "severity": 0.85,
            })
            evidence.append(EvidenceItem(
                source_type=EvidenceSourceType.GRAPH_TOPOLOGY,
                source_record=account_id,
                entity_id=account_id,
                feature="peel_chain_depth_6h",
                observed_value=peel_depth,
                expected_value="No monotonic slight-decay forwarding chains",
                severity=EvidenceSeverity.CRITICAL,
                score_contribution=pts,
                rule_or_model="GraphIntelligenceV2_PeelChain",
                description=f"Directed {peel_depth}-hop peel chain detected within 6h.",
            ))

        # 7. Payroll Whitelist Pattern Notice (when inbound=0 & repeat dispersal without risk)
        # M9: the heuristic notice is suppressed when an ASYMMETRIC_FAN_OUT alert already fired;
        # a one-way funnel must not simultaneously be labelled legitimate payroll. The explicit
        # operator allowlist below is authoritative and still wipes the risk/patterns.
        payroll_wl = {str(x).strip() for x in (tcfg.get("payroll_allowlist", []) or []) if str(x).strip()}
        fan_out_fired = any(p["pattern"] == "ASYMMETRIC_FAN_OUT" for p in detected)
        payroll_heuristic = (
            in_deg == 0
            and out_deg >= 4
            and out_repeat_ratio >= 0.40
            and len(shared_dev) == 0
            and ip_accs == 0
            and peel_depth == 0
            and not fan_out_fired
        )
        if account_id in payroll_wl or payroll_heuristic:
            if account_id in payroll_wl:
                risk = 0.0
                detected = []
            detected.append({
                "pattern": "LEGITIMATE_PAYROLL_PATTERN",
                "description": "High repeat outbound dispersal with zero inflows/passthrough consistent with payroll",
                "severity": 0.0,
            })

        final_risk = min(100.0, round(risk, 1))
        pr_val = float(v2_context["pagerank"].get(account_id, 0.0))
        clust_val = float(v2_context["clustering"].get(account_id, 0.0))

        summary_bits = [f"in_deg={in_deg}", f"out_deg={out_deg}", f"reciprocity={reciprocity:.2f}", f"3+_cycles={len(cycles_3plus)}"]
        if not topology_informative:
            expl = f"Sparse local topology ({', '.join(summary_bits)}); graph signal is uninformative / low coverage."
        elif detected:
            expl = f"Structural patterns flagged: {', '.join(d['pattern'] for d in detected)} ({', '.join(summary_bits)})."
        else:
            expl = f"Ordinary local topology ({', '.join(summary_bits)}); high reciprocity or balanced flow."

        return GraphIntelligenceV2Result(
            account_id=account_id,
            graph_risk_score=final_risk,
            topology_informative=topology_informative,
            reciprocity_ratio=round(reciprocity, 4),
            in_degree=in_deg,
            out_degree=out_deg,
            cycles_3plus=cycles_3plus,
            shared_device_accounts=sorted(shared_dev),
            detected_patterns=detected,
            evidence_items=evidence,
            explanation=expl,
            pagerank=round(pr_val, 6),
            local_clustering=round(clust_val, 4),
        )
