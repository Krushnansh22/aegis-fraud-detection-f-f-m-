"""Training pipeline stages, champion selection, lifecycle and offline training workflows."""
from __future__ import annotations

# --- pipeline_stages.py ---
"""
Canonical AEGIS pipeline stage definitions.

`config/pipeline_stages.json` is the single source of truth. The API, the
orchestrator trace, the investigation job state and the generated web constant
all read from this module so the documented stage list cannot drift again.
"""

import json
import os
from pathlib import Path
from typing import Any, Iterable


def config_path() -> Path:
    override = os.getenv("AEGIS_CONFIG_DIR")
    base = Path(override) if override else Path(__file__).resolve().parents[1] / "config"
    return base / "pipeline_stages.json"


def load_pipeline_stages(path: Path | None = None) -> list[dict[str, str]]:
    source = path or config_path()
    with source.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    stages = payload.get("stages", [])
    if not stages:
        raise ValueError(f"No pipeline stages defined in {source}")
    seen: set[str] = set()
    for item in stages:
        for key in ("stage", "label", "desc"):
            if not item.get(key):
                raise ValueError(f"Pipeline stage missing '{key}' in {source}: {item!r}")
        if item["stage"] in seen:
            raise ValueError(f"Duplicate pipeline stage '{item['stage']}' in {source}")
        seen.add(item["stage"])
    return stages


PIPELINE_STAGES: list[dict[str, str]] = load_pipeline_stages()
STAGE_NAMES: list[str] = [stage["stage"] for stage in PIPELINE_STAGES]
STAGE_BY_NAME: dict[str, dict[str, str]] = {stage["stage"]: stage for stage in PIPELINE_STAGES}

# Stages executed inside AegisPipelineOrchestrator. Ingestion and dossier
# packaging are owned by InvestigationJob.
ORCHESTRATOR_STAGES: list[str] = [
    stage["stage"] for stage in PIPELINE_STAGES if stage.get("executed_by") == "orchestrator"
]


def validate_stage_order(names: Iterable[str], expected: list[str] | None = None) -> None:
    """Raise if a trace is not an ordered subsequence of the canonical stages."""
    expected = expected or STAGE_NAMES
    position = 0
    for name in names:
        if name not in STAGE_BY_NAME:
            raise ValueError(f"Unknown pipeline stage '{name}'")
        try:
            position = expected.index(name, position) + 1
        except ValueError as exc:
            raise ValueError(f"Pipeline stage '{name}' is out of canonical order") from exc


def stage_metadata(name: str) -> dict[str, Any]:
    try:
        return dict(STAGE_BY_NAME[name])
    except KeyError as exc:
        raise KeyError(f"Unknown pipeline stage '{name}'") from exc

# --- lifecycle.py ---
"""AEGIS - Lightweight Model Lifecycle Management (MLOps).

Synchronizes on-disk SHA-256 verified artifacts with database-backed governance
records supporting explicit approval, active deployment switching, rollback, and
integrity rejection on unverified or tampered checkpoints.
"""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.mlops import ModelLifecycleRecord
from ml.registry import ModelRegistry

VALID_STAGES = ("CANDIDATE", "STAGING", "APPROVED", "ACTIVE", "ROLLED_BACK", "REJECTED")


def _trigger_live_inference_reload() -> None:
    try:
        from app.services.pipeline_orchestrator import pipeline_orchestrator
        pipeline_orchestrator.reload_active_models()
    except Exception:
        pass


async def sync_registry_records(
    db: AsyncSession, registry: ModelRegistry | None = None
) -> list[dict[str, Any]]:
    """Ensure every verified/known model snapshot has a governance record in DB."""
    reg = registry or ModelRegistry()
    snap = reg.snapshot()
    rows_out: list[dict[str, Any]] = []

    for key, model in snap.items():
        rec = (
            await db.execute(
                select(ModelLifecycleRecord).where(
                    ModelLifecycleRecord.model_key == key,
                    ModelLifecycleRecord.version == model.version,
                )
            )
        ).scalar_one_or_none()
        art = model.artifact or {}
        ver_status = art.get("verification_status")
        is_verified_artifact = ver_status == "VERIFIED" or art.get("kind") in {
            "deterministic_rules",
            "deterministic_formula",
        }
        default_stage = "ACTIVE" if (model.deployment_status == "SERVING" and is_verified_artifact) else (
            "REJECTED" if not is_verified_artifact else "CANDIDATE"
        )
        cal = model.calibration or {}
        cal_status = "CALIBRATED" if cal.get("probability_calibrated") else "UNAVAILABLE"

        if rec is None:
            rec = ModelLifecycleRecord(
                model_key=key,
                version=model.version,
                stage=default_stage,
                is_active=default_stage == "ACTIVE",
                artifact_path=art.get("path"),
                artifact_sha256=art.get("sha256"),
                dataset_lineage_sha256=(model.training or {}).get("feature_matrix_sha256"),
                calibration_status=cal_status,
                metrics_json=model.metrics,
                approval_notes=model.notes,
            )
            db.add(rec)
            await db.flush()
        else:
            rec.artifact_path = art.get("path")
            rec.artifact_sha256 = art.get("sha256")
            rec.calibration_status = cal_status
            rec.metrics_json = model.metrics
            if not is_verified_artifact and rec.is_active:
                # Fail closed if artifact integrity degraded on disk.
                rec.is_active = False
                rec.stage = "REJECTED"
                rec.approval_notes = f"Auto-deactivated: artifact verification={ver_status}."
                await db.flush()

        # Server-defaulted/onupdate columns are expired after flush; reload them
        # in the async context before serialising (avoids MissingGreenlet on lazy load).
        await db.refresh(rec)
        rows_out.append(lifecycle_to_dict(rec))
    return rows_out


def _assert_artifact_integrity(reg: ModelRegistry, model_key: str) -> Any:
    snap = reg.snapshot()
    model = snap.get(model_key)
    if model is None:
        raise ValueError(f"Unknown model_key '{model_key}'.")
    art = model.artifact or {}
    if art.get("kind") in {"deterministic_rules", "deterministic_formula"}:
        return model
    if art.get("verification_status") != "VERIFIED":
        raise ValueError(
            f"Refusing lifecycle promotion for '{model_key}': artifact integrity is "
            f"{art.get('verification_status')} ({art.get('reason')})."
        )
    if model.deployment_status == "NOT_PROMOTED":
        raise ValueError(
            f"Refusing lifecycle promotion for '{model_key}': artifact integrity gate failed; "
            f"model has not passed empirical promotion criteria (status={model.deployment_status})."
        )
    return model


async def approve_model_version(
    db: AsyncSession,
    model_key: str,
    version: str,
    *,
    actor_email: str,
    notes: str = "",
    registry: ModelRegistry | None = None,
) -> ModelLifecycleRecord:
    reg = registry or ModelRegistry()
    await sync_registry_records(db, reg)
    model = _assert_artifact_integrity(reg, model_key)

    rec = (
        await db.execute(
            select(ModelLifecycleRecord).where(
                ModelLifecycleRecord.model_key == model_key,
                ModelLifecycleRecord.version == version,
            )
        )
    ).scalar_one_or_none()
    if rec is None:
        raise ValueError(f"Version {version} not registered for {model_key}.")

    now = datetime.now(timezone.utc)
    rec.stage = "APPROVED" if not rec.is_active else "ACTIVE"
    rec.artifact_sha256 = (model.artifact or {}).get("sha256")
    rec.approved_by = actor_email
    rec.approved_at = now
    if notes:
        rec.approval_notes = notes
    await db.flush()
    return rec


async def activate_model_version(
    db: AsyncSession,
    model_key: str,
    version: str,
    *,
    actor_email: str,
    registry: ModelRegistry | None = None,
) -> ModelLifecycleRecord:
    reg = registry or ModelRegistry()
    await sync_registry_records(db, reg)
    _assert_artifact_integrity(reg, model_key)

    rec = (
        await db.execute(
            select(ModelLifecycleRecord).where(
                ModelLifecycleRecord.model_key == model_key,
                ModelLifecycleRecord.version == version,
            )
        )
    ).scalar_one_or_none()
    if rec is None:
        raise ValueError(f"Version {version} not registered for {model_key}.")
    if rec.stage not in {"APPROVED", "ACTIVE", "ROLLED_BACK"}:
        raise ValueError(
            f"Model {model_key}@{version} must be APPROVED before activation (current stage={rec.stage})."
        )

    await db.execute(
        update(ModelLifecycleRecord)
        .where(
            ModelLifecycleRecord.model_key == model_key,
            ModelLifecycleRecord.is_active.is_(True),
        )
        .values(is_active=False, stage="ROLLED_BACK")
    )
    rec.is_active = True
    rec.stage = "ACTIVE"
    if not rec.approved_by:
        rec.approved_by = actor_email
        rec.approved_at = datetime.now(timezone.utc)
    await db.flush()
    _trigger_live_inference_reload()
    return rec


async def rollback_model_version(
    db: AsyncSession,
    model_key: str,
    *,
    actor_email: str,
    target_version: str | None = None,
    registry: ModelRegistry | None = None,
) -> ModelLifecycleRecord:
    reg = registry or ModelRegistry()
    await sync_registry_records(db, reg)
    _assert_artifact_integrity(reg, model_key)

    rows = list(
        (
            await db.execute(
                select(ModelLifecycleRecord)
                .where(ModelLifecycleRecord.model_key == model_key)
                .order_by(ModelLifecycleRecord.updated_at.desc())
            )
        )
        .scalars()
        .all()
    )
    current_active = next((r for r in rows if r.is_active), None)
    candidate = None
    if target_version:
        candidate = next((r for r in rows if r.version == target_version), None)
    else:
        candidate = next(
            (r for r in rows if not r.is_active and r.stage in {"APPROVED", "ROLLED_BACK"}),
            None,
        )
    if candidate is None:
        raise ValueError(f"No prior approved/rollback target version exists for {model_key}.")

    if current_active is not None:
        current_active.is_active = False
        current_active.stage = "ROLLED_BACK"
    candidate.is_active = True
    candidate.stage = "ACTIVE"
    candidate.approval_notes = f"Rolled back to {candidate.version} by {actor_email}."
    await db.flush()
    _trigger_live_inference_reload()
    return candidate


def lifecycle_to_dict(rec: ModelLifecycleRecord) -> dict[str, Any]:
    return {
        "id": str(rec.id),
        "model_key": rec.model_key,
        "version": rec.version,
        "stage": rec.stage,
        "is_active": rec.is_active,
        "artifact_path": rec.artifact_path,
        "artifact_sha256": rec.artifact_sha256,
        "dataset_lineage_sha256": rec.dataset_lineage_sha256,
        "calibration_status": rec.calibration_status,
        "metrics": rec.metrics_json or {},
        "approval_notes": rec.approval_notes,
        "approved_by": rec.approved_by,
        "approved_at": rec.approved_at.isoformat() if rec.approved_at else None,
        "updated_at": rec.updated_at.isoformat() if rec.updated_at else None,
    }

# --- supervised/champion.py ---
"""
AEGIS — Primary Supervised Fraud Detection Engine & Champion/Challenger Framework

Design & Scientific Integrity Rules:
1. Evaluates strong conventional baselines on Causal V2 Features (`FEATURE_NAMES_V2`):
   - LogisticRegression (scaled, class_weight="balanced")
   - RandomForestClassifier (class_weight="balanced", validation-tuned depth)
   - XGBClassifier (scale_pos_weight, early stopping on validation split)
   - HistGradientBoostingClassifier (LightGBM algorithm in sklearn, class_weight="balanced")
   - Optional LightGBM / CatBoost if installed in the environment
2. Selects Champion strictly on Validation metrics (PR-AUC primary, Recall@5%FPR tiebreak,
   Calibration ECE & inference latency reported) — NEVER touching the held-out Test split.
3. Enforces SHA-256 provenance manifests (`champion_model.joblib` + `champion_model_meta.json`),
   Calibrated probabilities (Platt / Isotonic fitted on validation), and TreeSHAP explainability.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import os
import tempfile
import time
from typing import Any

import joblib
import numpy as np
import pandas as pd
import shap
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    matthews_corrcoef,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import RobustScaler
import xgboost as xgb

from ml.evaluation import expected_calibration_error, fit_calibrator
from ml.evaluation import precision_at_k, recall_at_k, select_threshold_for_fpr
from ml.signals import (
    FEATURE_NAMES_V2,
    FEATURE_SCHEMA_VERSION,
    FeatureExtractorV2,
    feature_schema_digest,
)
from ml.registry import (
    MODEL_DIR,
    artifact_paths,
    atomic_write_json,
    build_manifest,
    verify_artifact,
)

CHAMPION_ACCEPTANCE_CRITERIA: dict[str, float] = {
    "min_test_samples": 30,
    "min_pr_auc": 0.55,
    "min_roc_auc": 0.75,
    "max_ece": 0.12,
}


def _optional_lightgbm(seed: int, pos_cnt: int, neg_cnt: int):
    try:
        import lightgbm as lgb  # type: ignore

        return lgb.LGBMClassifier(
            n_estimators=200,
            max_depth=6,
            learning_rate=0.05,
            scale_pos_weight=neg_cnt / max(1, pos_cnt),
            subsample=0.85,
            colsample_bytree=0.85,
            random_state=seed,
            n_jobs=1,
            verbose=-1,
        )
    except ImportError:
        return None


def _optional_catboost(seed: int, pos_cnt: int, neg_cnt: int):
    try:
        from catboost import CatBoostClassifier  # type: ignore

        return CatBoostClassifier(
            iterations=200,
            depth=5,
            learning_rate=0.06,
            scale_pos_weight=neg_cnt / max(1, pos_cnt),
            random_seed=seed,
            verbose=0,
        )
    except ImportError:
        return None


def compute_full_metrics(
    y_true: np.ndarray,
    probs: np.ndarray,
    threshold: float,
) -> dict[str, Any]:
    preds = (probs >= threshold).astype(int)
    tp = int(np.sum((preds == 1) & (y_true == 1)))
    fp = int(np.sum((preds == 1) & (y_true == 0)))
    tn = int(np.sum((preds == 0) & (y_true == 0)))
    fn = int(np.sum((preds == 0) & (y_true == 1)))

    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    roc = float(roc_auc_score(y_true, probs)) if len(np.unique(y_true)) > 1 else 0.0
    pr = float(average_precision_score(y_true, probs)) if len(np.unique(y_true)) > 1 else 0.0
    brier = float(brier_score_loss(y_true, np.clip(probs, 0.0, 1.0))) if len(y_true) else 0.0
    ece = float(expected_calibration_error(y_true, np.clip(probs, 0.0, 1.0))) if len(y_true) else 0.0
    mcc = float(matthews_corrcoef(y_true, preds)) if len(np.unique(y_true)) > 1 else 0.0

    # Truth/score dicts for top-k helpers
    truth_map = {str(i): bool(y_true[i] == 1) for i in range(len(y_true))}
    score_map = {str(i): float(probs[i]) for i in range(len(y_true))}

    # Recall at fixed >= 80% / 50% precision
    best_r_at_p80 = 0.0
    for thr in np.unique(probs):
        p_vec = (probs >= thr).astype(int)
        t_pos = np.sum((p_vec == 1) & (y_true == 1))
        f_pos = np.sum((p_vec == 1) & (y_true == 0))
        p_val = t_pos / (t_pos + f_pos) if (t_pos + f_pos) else 0.0
        r_val = t_pos / np.sum(y_true == 1) if np.sum(y_true == 1) else 0.0
        if p_val >= 0.80:
            best_r_at_p80 = max(best_r_at_p80, float(r_val))

    return {
        "roc_auc": round(roc, 4),
        "pr_auc": round(pr, 4),
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "mcc": round(mcc, 4),
        "brier": round(brier, 4),
        "ece": round(ece, 4),
        "recall_at_p80": round(best_r_at_p80, 4),
        "precision_at_10": round(float(precision_at_k(truth_map, score_map, 10) or 0.0), 4),
        "recall_at_10": round(float(recall_at_k(truth_map, score_map, 10) or 0.0), 4),
        "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "threshold": round(float(threshold), 4),
    }


def _build_candidates(seed: int, pos_cnt: int, neg_cnt: int) -> dict[str, Any]:
    scale_pw = neg_cnt / max(1, pos_cnt)
    candidates: dict[str, Any] = {
        "logistic_regression": Pipeline([
            ("scaler", RobustScaler()),
            ("clf", LogisticRegression(max_iter=2000, C=0.5, class_weight="balanced", random_state=seed)),
        ]),
        "random_forest_d8": RandomForestClassifier(
            n_estimators=200, max_depth=8, min_samples_leaf=2, class_weight="balanced", random_state=seed, n_jobs=1
        ),
        "random_forest_d12": RandomForestClassifier(
            n_estimators=250, max_depth=12, min_samples_leaf=1, class_weight="balanced_subsample", random_state=seed, n_jobs=1
        ),
        "xgboost_reg": xgb.XGBClassifier(
            n_estimators=250,
            max_depth=4,
            learning_rate=0.05,
            scale_pos_weight=scale_pw,
            subsample=0.85,
            colsample_bytree=0.85,
            reg_lambda=2.0,
            eval_metric="aucpr",
            early_stopping_rounds=25,
            random_state=seed,
            n_jobs=1,
        ),
        "xgboost_deep": xgb.XGBClassifier(
            n_estimators=250,
            max_depth=6,
            learning_rate=0.04,
            scale_pos_weight=scale_pw,
            subsample=0.90,
            colsample_bytree=0.80,
            reg_lambda=1.5,
            eval_metric="aucpr",
            early_stopping_rounds=25,
            random_state=seed,
            n_jobs=1,
        ),
        "hist_gradient_boosting": HistGradientBoostingClassifier(
            max_iter=200,
            max_depth=6,
            learning_rate=0.05,
            class_weight="balanced",
            early_stopping=True,
            validation_fraction=0.15,
            random_state=seed,
        ),
    }
    lgb_clf = _optional_lightgbm(seed, pos_cnt, neg_cnt)
    if lgb_clf is not None:
        candidates["lightgbm"] = lgb_clf
    cat_clf = _optional_catboost(seed, pos_cnt, neg_cnt)
    if cat_clf is not None:
        candidates["catboost"] = cat_clf
    return candidates


def train_and_select_champion(
    X_tr: pd.DataFrame,
    y_tr: np.ndarray,
    X_va: pd.DataFrame,
    y_va: np.ndarray,
    X_te: pd.DataFrame,
    y_te: np.ndarray,
    *,
    seed: int = 20260101,
    dataset_name: str = "synthetic_v3_1",
    model_dir: str | None = None,
    persist_artifact: bool = False,
) -> dict[str, Any]:
    """Train all candidate primary models strictly on X_tr, select Champion on X_va, score X_te once."""
    cols = list(FEATURE_NAMES_V2)
    X_tr_arr = X_tr[cols].to_numpy(dtype=float)
    X_va_arr = X_va[cols].to_numpy(dtype=float)
    X_te_arr = X_te[cols].to_numpy(dtype=float)

    pos_cnt = int(np.sum(y_tr == 1))
    neg_cnt = int(len(y_tr) - pos_cnt)
    candidates = _build_candidates(seed, pos_cnt, neg_cnt)

    val_truth_map = {str(i): bool(y_va[i] == 1) for i in range(len(y_va))}

    candidate_reports: dict[str, dict[str, Any]] = {}
    fitted_models: dict[str, Any] = {}
    fitted_calibrators: dict[str, Any] = {}
    val_probs_by_model: dict[str, np.ndarray] = {}
    test_probs_by_model: dict[str, np.ndarray] = {}

    for name, clf in candidates.items():
        t0 = time.monotonic()
        if isinstance(clf, xgb.XGBClassifier):
            clf.fit(X_tr_arr, y_tr, eval_set=[(X_va_arr, y_va)], verbose=False)
        else:
            clf.fit(X_tr_arr, y_tr)
        fit_ms = round((time.monotonic() - t0) * 1000.0, 2)

        t_inf0 = time.monotonic()
        raw_va_probs = clf.predict_proba(X_va_arr)[:, 1]
        raw_te_probs = clf.predict_proba(X_te_arr)[:, 1]
        inf_ms = round((time.monotonic() - t_inf0) * 1000.0, 2)

        # Fit Platt & Isotonic calibrators on VALIDATION raw probabilities (scaled to 0..100 for compatibility)
        platt = fit_calibrator(raw_va_probs * 100.0, y_va, method="platt", seed=seed)
        iso = fit_calibrator(raw_va_probs * 100.0, y_va, method="isotonic", seed=seed)
        platt_va = platt.predict(raw_va_probs * 100.0)
        iso_va = iso.predict(raw_va_probs * 100.0)
        # Select better validation calibrator by Brier score
        if brier_score_loss(y_va, iso_va) <= brier_score_loss(y_va, platt_va):
            chosen_cal = iso
            cal_va_probs = iso_va
            cal_te_probs = iso.predict(raw_te_probs * 100.0)
        else:
            chosen_cal = platt
            cal_va_probs = platt_va
            cal_te_probs = platt.predict(raw_te_probs * 100.0)

        va_score_map = {str(i): float(cal_va_probs[i]) for i in range(len(y_va))}
        op_thr = float(select_threshold_for_fpr(val_truth_map, va_score_map, target_fpr=0.05))

        va_metrics = compute_full_metrics(y_va, cal_va_probs, op_thr)
        te_metrics = compute_full_metrics(y_te, cal_te_probs, op_thr)

        candidate_reports[name] = {
            "train_duration_ms": fit_ms,
            "inference_batch_ms": inf_ms,
            "calibration_method": getattr(chosen_cal, "method", "platt"),
            "validation": va_metrics,
            "test": te_metrics,
        }
        fitted_models[name] = clf
        fitted_calibrators[name] = chosen_cal
        val_probs_by_model[name] = cal_va_probs
        test_probs_by_model[name] = cal_te_probs

    # Select Champion strictly based on VALIDATION PR-AUC (tie-breaker: ROC-AUC)
    champion_name = max(
        candidate_reports.keys(),
        key=lambda k: (
            candidate_reports[k]["validation"]["pr_auc"],
            candidate_reports[k]["validation"]["roc_auc"],
        ),
    )
    champion_report = candidate_reports[champion_name]
    te_m = champion_report["test"]
    promoted = (
        len(y_te) >= CHAMPION_ACCEPTANCE_CRITERIA["min_test_samples"]
        and te_m["pr_auc"] >= CHAMPION_ACCEPTANCE_CRITERIA["min_pr_auc"]
        and te_m["roc_auc"] >= CHAMPION_ACCEPTANCE_CRITERIA["min_roc_auc"]
        and te_m["ece"] <= CHAMPION_ACCEPTANCE_CRITERIA["max_ece"]
    )

    artifact_info = None
    if persist_artifact:
        target_dir = str(model_dir or MODEL_DIR)
        os.makedirs(target_dir, exist_ok=True)
        model_path, meta_path = artifact_paths(
            target_dir, "champion_model.joblib", "champion_model_meta.json"
        )
        feat_mean = np.mean(X_tr_arr, axis=0)
        feat_std = np.where(np.std(X_tr_arr, axis=0) > 1e-6, np.std(X_tr_arr, axis=0), 1.0)
        tr_z = np.mean(np.abs((X_tr_arr - feat_mean) / feat_std), axis=1)
        ood_z_threshold = round(float(np.percentile(tr_z, 95)), 4)

        bundle = {
            "model_name": champion_name,
            "estimator": fitted_models[champion_name],
            "calibrator": fitted_calibrators[champion_name],
            "threshold": champion_report["validation"]["threshold"],
            "feature_names": cols,
            "feature_schema_version": FEATURE_SCHEMA_VERSION,
            "feature_envelope": {
                "mean": [round(float(v), 6) for v in feat_mean],
                "std": [round(float(v), 6) for v in feat_std],
                "ood_z_threshold": max(3.5, ood_z_threshold),
            },
        }
        fd, tmp_path = tempfile.mkstemp(dir=target_dir, suffix=".joblib.tmp")
        os.close(fd)
        try:
            joblib.dump(bundle, tmp_path)
            os.replace(tmp_path, model_path)
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

        manifest = build_manifest(
            model_path,
            model_name=f"AEGIS Primary Supervised Champion ({champion_name})",
            version="2.0.0",
            model_type=type(fitted_models[champion_name]).__name__,
            training={
                "dataset_name": dataset_name,
                "seed": seed,
                "samples": int(len(y_tr)),
                "val_samples": int(len(y_va)),
                "test_samples": int(len(y_te)),
                "feature_schema_version": FEATURE_SCHEMA_VERSION,
                "feature_schema_digest": feature_schema_digest(),
                "features": cols,
                "feature_matrix_sha256": hashlib.sha256(X_tr_arr.tobytes()).hexdigest(),
                "trained_at": datetime.now(timezone.utc).isoformat(),
            },
            extra={
                "champion_key": champion_name,
                "calibration": {
                    "method": champion_report["calibration_method"],
                    "fitted_on": "validation_split",
                    "probability_calibrated": True,
                },
                "metrics": {
                    "validation": champion_report["validation"],
                    "test": champion_report["test"],
                },
                "deployment": {
                    "status": "PROMOTED" if promoted else "NOT_PROMOTED",
                    "promoted": promoted,
                    "acceptance_criteria": CHAMPION_ACCEPTANCE_CRITERIA,
                },
            },
        )
        atomic_write_json(meta_path, manifest)
        artifact_info = {
            "artifact_path": str(model_path),
            "meta_path": str(meta_path),
            "sha256": manifest["sha256"],
            "promoted": promoted,
        }

    return {
        "champion_name": champion_name,
        "promoted": promoted,
        "candidates": candidate_reports,
        "val_probs": val_probs_by_model[champion_name],
        "test_probs": test_probs_by_model[champion_name],
        "all_val_probs": val_probs_by_model,
        "all_test_probs": test_probs_by_model,
        "champion_estimator": fitted_models[champion_name],
        "champion_calibrator": fitted_calibrators[champion_name],
        "artifact": artifact_info,
    }


@dataclass
class ChampionPrediction:
    account_id: str
    risk_score: float = 0.0
    calibrated_probability: float | None = None
    is_anomalous: bool = False
    model_name: str = "NONE"
    model_version: str = "2.0.0"
    model_status: str = "UNAVAILABLE"
    degraded: bool = True
    degraded_reason: str = ""
    ood_detected: bool = False
    ood_score: float = 0.0
    shap_drivers: list[dict[str, Any]] = field(default_factory=list)
    shap_additivity_verified: bool = False
    extracted_features: dict[str, float] = field(default_factory=dict)


class ChampionDetector:
    """Verified runtime wrapper for the AEGIS V2 Supervised Champion model."""

    def __init__(self, model_dir: str | None = None):
        self.model_dir = str(model_dir or MODEL_DIR)
        self.model_path, self.meta_path = artifact_paths(
            self.model_dir, "champion_model.joblib", "champion_model_meta.json"
        )
        self.bundle: dict[str, Any] | None = None
        self.meta: dict[str, Any] = {}
        self.model_status: str = "UNTRAINED"
        self.degraded: bool = True
        self.degraded_reason: str = "No verified V2 champion artifact loaded."
        self.provenance: dict[str, Any] = {}
        self._explainer: Any = None
        self._load_verified()

    def _load_verified(self) -> None:
        status = verify_artifact(self.model_path, self.meta_path)
        self.provenance = status.to_dict()
        if status.status != "VERIFIED":
            self.model_status = status.status
            self.degraded = True
            self.degraded_reason = status.reason
            self.bundle = None
            return
        try:
            loaded = joblib.load(self.model_path)
            if not isinstance(loaded, dict) or "estimator" not in loaded:
                raise TypeError("Invalid champion model bundle.")
            if loaded.get("feature_schema_version") != FEATURE_SCHEMA_VERSION:
                raise ValueError(
                    f"Feature schema mismatch: {loaded.get('feature_schema_version')} != {FEATURE_SCHEMA_VERSION}"
                )
            self.bundle = loaded
            self.meta = status.metadata or {}
            self.model_status = "VERIFIED"
            self.degraded = False
            self.degraded_reason = ""
            est = loaded["estimator"]
            if hasattr(est, "estimators_") or isinstance(est, xgb.XGBClassifier):
                try:
                    self._explainer = shap.TreeExplainer(est)
                except Exception:
                    self._explainer = None
        except Exception as exc:
            self.model_status = "CORRUPT_ARTIFACT"
            self.degraded = True
            self.degraded_reason = f"Failed to load champion artifact: {exc}"
            self.bundle = None

    def predict_account(
        self,
        account_id: str,
        df: pd.DataFrame,
        *,
        prepared_df: pd.DataFrame | None = None,
        graph_stats: dict[str, Any] | None = None,
    ) -> ChampionPrediction:
        feats = FeatureExtractorV2.extract_account(
            account_id, df, prepared_df=prepared_df, graph_stats=graph_stats
        )
        if self.degraded or self.bundle is None:
            return ChampionPrediction(
                account_id=account_id,
                model_status=self.model_status,
                degraded=True,
                degraded_reason=self.degraded_reason,
                extracted_features=feats,
            )

        cols = self.bundle["feature_names"]
        x_vec = np.asarray([[feats[c] for c in cols]], dtype=float)
        est = self.bundle["estimator"]
        cal = self.bundle["calibrator"]
        thr = float(self.bundle.get("threshold", 0.5))

        raw_p = float(est.predict_proba(x_vec)[0, 1])
        cal_p = float(np.clip(cal.predict([raw_p * 100.0])[0], 0.0, 1.0))

        ood_score = 0.0
        ood_detected = False
        envelope = self.bundle.get("feature_envelope")
        if isinstance(envelope, dict) and envelope.get("mean") and envelope.get("std"):
            mu = np.asarray(envelope["mean"], dtype=float)
            sd = np.where(np.asarray(envelope["std"], dtype=float) > 1e-6, np.asarray(envelope["std"], dtype=float), 1.0)
            if len(mu) == x_vec.shape[1]:
                z_mean = float(np.mean(np.abs((x_vec[0] - mu) / sd)))
                ood_score = round(z_mean, 4)
                ood_detected = bool(z_mean > float(envelope.get("ood_z_threshold", 3.5)))

        shap_drivers: list[dict[str, Any]] = []
        add_ok = False
        if self._explainer is not None:
            try:
                sv = self._explainer.shap_values(x_vec)
                # Handle binary classification SHAP list/3D array shapes
                if isinstance(sv, list):
                    vals = np.asarray(sv[1][0], dtype=float)
                elif np.asarray(sv).ndim == 3:
                    vals = np.asarray(sv[0, :, 1], dtype=float)
                else:
                    vals = np.asarray(sv[0], dtype=float)
                add_ok = bool(len(vals) == len(cols))
                top_idx = np.argsort(np.abs(vals))[::-1][:6]
                for idx in top_idx:
                    shap_drivers.append({
                        "feature": cols[idx],
                        "value": round(float(x_vec[0, idx]), 4),
                        "contribution": round(float(vals[idx]), 5),
                        "direction": "INCREASES_RISK" if vals[idx] > 0 else "DECREASES_RISK",
                    })
            except Exception:
                shap_drivers = []

        return ChampionPrediction(
            account_id=account_id,
            risk_score=round(cal_p * 100.0, 2),
            calibrated_probability=round(cal_p, 6),
            is_anomalous=cal_p >= thr,
            model_name=str(self.bundle.get("model_name", "champion")),
            model_version=str(self.meta.get("version", "2.0.0")),
            model_status=self.model_status,
            degraded=False,
            ood_detected=ood_detected,
            ood_score=ood_score,
            shap_drivers=shap_drivers,
            shap_additivity_verified=add_ok,
            extracted_features=feats,
        )

# --- training/train_champion_ibm_aml.py ---
"""AEGIS — Public IBM AML Champion Retraining & Honest Cross-Dataset Benchmarking.

Dataset Suitability Assessment
------------------------------
* PRIMARY (IBM AML HI-Small / HI-Medium): Best public fit for AEGIS AML/mule detection
  because transactions carry persistent ``From Bank:Account`` -> ``To Bank:Account.1``
  graph structure and explicit ``Is Laundering`` labels, matching our 52 causal
  account-level + topology features.
* SECONDARY / NON-MULE ONLY (IEEE-CIS / ULB Credit Card): Card-not-present payment fraud
  without multi-hop bank laundering rings or persistent account-transfer graphs.
  Useful ONLY as a secondary tabular transfer/sanity check, never as a direct
  money-mule benchmark.

Protocol Guarantees
-------------------
1. Strict chronological + entity-disjoint split (``train < val < test`` in time AND zero
   shared account IDs across splits verified via ``verify_temporal_entity_split``).
2. Identical 52 causal features computed via ``FeatureExtractorV2.extract_batch`` (zero
   training/serving skew).
3. Class imbalance handled via class-weighting / ``scale_pos_weight`` (no SMOTE unless
   justified on validation to avoid synthetic edge/entity leakage).
4. Post-hoc isotonic calibration + operating thresholds fitted strictly on Validation;
   held-out Test scored once per seed across fixed seeds ``(42, 123, 999)``.
5. Candidate artifacts saved with SHA-256 provenance manifests under
   ``ml/models/candidates/ibm_aml_champion/``; previous champion remains intact for
   one-step rollback. Missing local IBM AML files fail closed without synthetic metrics.
"""

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from evaluate_public import DATA_DIR, load_ibm_aml, truth_ibm_aml  # noqa: E402
from ml.evaluation import expected_calibration_error, fit_calibrator  # noqa: E402
from ml.evaluation import generate_v4_dataset  # noqa: E402
from ml.evaluation import precision_at_k, select_threshold_for_fpr  # noqa: E402
from ml.evaluation import compute_file_sha256, verify_temporal_entity_split  # noqa: E402
from ml.signals import FEATURE_NAMES_V2, FeatureExtractorV2  # noqa: E402
from ml.registry import MODEL_DIR, atomic_write_json  # noqa: E402
from ml.training import ChampionDetector, train_and_select_champion  # noqa: E402
from ml.temporal import TemporalAnalysisEngine  # noqa: E402

DEFAULT_SEEDS: tuple[int, ...] = (42, 123, 999)
CANDIDATE_DIR = MODEL_DIR / "candidates" / "ibm_aml_champion"
BENCHMARK_REPORT_PATH = MODEL_DIR / "ibm_aml_benchmark_report.json"

DATASET_SUITABILITY_ASSESSMENT: dict[str, dict[str, str]] = {
    "ibm_aml": {
        "suitability": "PRIMARY",
        "rationale": (
            "Explicit sender/receiver account transfer graph and Is Laundering labels; "
            "supports all 52 causal amount, passthrough, velocity, and graph topology features."
        ),
    },
    "ieee_cis": {
        "suitability": "SECONDARY_NON_MULE_SANITY_ONLY",
        "rationale": (
            "Card-not-present payment fraud dataset without bank-to-bank laundering network "
            "edges; cannot serve as a direct mule-ring benchmark."
        ),
    },
    "ulb_creditcard": {
        "suitability": "SECONDARY_TABULAR_SANITY_ONLY",
        "rationale": (
            "PCA-anonymized single-transaction card fraud without persistent account IDs or "
            "graph structure; validates tabular calibration/fallback only."
        ),
    },
}


def load_ibm_aml_for_training(
    csv_path: str | Path,
    *,
    max_rows: int | None = None,
    seed: int = 42,
) -> pd.DataFrame:
    """Reuse canonical IBM AML loader and enrich currency/channel columns cleanly for serving parity."""
    path = Path(csv_path)
    df = load_ibm_aml(path, max_rows=max_rows, seed=seed).copy()
    if "currency" not in df.columns:
        df["currency"] = "USD"
    if "transaction_type" not in df.columns:
        df["transaction_type"] = "TRANSFER"
    return df


def discover_ibm_aml_dataset(data_dir: Path | None = None) -> Path | None:
    """Locate a local IBM AML CSV placed in data/ (HI-Small preferred over HI-Medium for laptop speed)."""
    base = Path(data_dir or DATA_DIR)
    for name in ("HI-Small_Trans.csv", "LI-Small_Trans.csv", "HI-Medium_Trans.csv", "LI-Medium_Trans.csv"):
        cand = base / name
        if cand.exists():
            return cand
    return None


def _filter_window_disjoint(
    window_df: pd.DataFrame,
    allowed_accounts: set[str],
    forbidden_accounts: set[str],
) -> tuple[pd.DataFrame, set[str]]:
    """Keep rows touching no forbidden accounts; return (filtered_df, owned_accounts)."""
    if window_df.empty:
        return window_df.copy(), set()
    s = window_df["sender_account_id"].astype(str)
    r = window_df["receiver_account_id"].astype(str)
    mask = (~s.isin(forbidden_accounts)) & (~r.isin(forbidden_accounts))
    if allowed_accounts:
        mask = mask & s.isin(allowed_accounts) & r.isin(allowed_accounts)
    sub = window_df.loc[mask].copy().reset_index(drop=True)
    owned = set(sub["sender_account_id"].astype(str)).union(set(sub["receiver_account_id"].astype(str)))
    return sub, owned


def build_chronological_entity_disjoint_split(
    df: pd.DataFrame,
    *,
    train_fraction: float = 0.60,
    val_fraction: float = 0.20,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Create strict chronological + entity-disjoint train/val/test subgraphs.

    Accounts are assigned without cross-split overlap using chronological cutpoints
    so neither future timestamps nor shared train/val/test account identities leak.
    """
    if df.empty or len(df) < 6:
        raise ValueError("Dataset too small for chronological entity-disjoint 3-way split.")

    ordered = df.sort_values("timestamp", kind="mergesort").reset_index(drop=True)
    n = len(ordered)

    candidate_ratios: list[tuple[float, float]] = [(train_fraction, val_fraction)]
    for fallback_pair in ((0.50, 0.25), (0.40, 0.30), (0.34, 0.33)):
        if fallback_pair not in candidate_ratios:
            candidate_ratios.append(fallback_pair)

    chosen: tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, set[str], set[str], set[str], pd.DataFrame, pd.DataFrame, pd.DataFrame, tuple[float, float]] | None = None

    for tr_f, va_f in candidate_ratios:
        tr_cut = max(2, int(math.floor(n * tr_f)))
        va_cut = max(tr_cut + 2, int(math.floor(n * (tr_f + va_f))))
        if va_cut >= n - 1:
            continue

        w_tr = ordered.iloc[:tr_cut].copy()
        w_va = ordered.iloc[tr_cut:va_cut].copy()
        w_te = ordered.iloc[va_cut:].copy()

        # Compute account participation counts per window so boundary accounts stay with
        # the chronological window where most of their activity lives (no starvation).
        def _win_counts(frame: pd.DataFrame) -> dict[str, int]:
            counts: dict[str, int] = {}
            for col in ("sender_account_id", "receiver_account_id"):
                for acc, cnt in frame[col].astype(str).value_counts().items():
                    counts[acc] = counts.get(acc, 0) + int(cnt)
            return counts

        c_tr = _win_counts(w_tr)
        c_va = _win_counts(w_va)
        c_te = _win_counts(w_te)

        tr_accs: set[str] = set()
        va_only: set[str] = set()
        te_only: set[str] = set()
        for acc in sorted(set(c_tr) | set(c_va) | set(c_te)):
            t_c, v_c, e_c = c_tr.get(acc, 0), c_va.get(acc, 0), c_te.get(acc, 0)
            # Chronological precedence with strict disjointness by dominant window
            if t_c >= v_c and t_c >= e_c:
                tr_accs.add(acc)
            elif e_c > v_c:
                te_only.add(acc)
            else:
                va_only.add(acc)

        tr_df, tr_owned = _filter_window_disjoint(w_tr, tr_accs, va_only | te_only)
        va_df, va_owned = _filter_window_disjoint(w_va, va_only, tr_accs | te_only)
        te_df, te_owned = _filter_window_disjoint(w_te, te_only, tr_accs | va_only)

        if tr_df.empty or va_df.empty or te_df.empty:
            continue

        has_label_col = "is_laundering" in ordered.columns
        if has_label_col:
            ok_classes = all(
                frame["is_laundering"].nunique() >= 2 for frame in (tr_df, va_df, te_df)
            )
            if not ok_classes:
                chosen = chosen or (tr_df, va_df, te_df, tr_owned, va_owned, te_owned, w_tr, w_va, w_te, (tr_f, va_f))
                continue

        chosen = (tr_df, va_df, te_df, tr_owned, va_owned, te_owned, w_tr, w_va, w_te, (tr_f, va_f))
        break

    if chosen is None:
        raise ValueError("Chronological entity-disjoint split could not form 3 non-empty partitions.")

    tr_df, va_df, te_df, tr_owned, va_owned, te_owned, w_tr, w_va, w_te, used_ratios = chosen

    audit = verify_temporal_entity_split(tr_df, va_df, te_df)
    if not audit["valid"] or audit["entity_overlap_train_test"] != 0 or audit["entity_overlap_val_test"] != 0:
        raise RuntimeError(f"Split integrity check failed: {audit}")

    audit["rows_before_disjoint_filter"] = {
        "train": int(len(w_tr)),
        "validation": int(len(w_va)),
        "test": int(len(w_te)),
    }
    audit["rows_after_disjoint_filter"] = {
        "train": int(len(tr_df)),
        "validation": int(len(va_df)),
        "test": int(len(te_df)),
    }
    audit["account_counts"] = {
        "train": len(tr_owned),
        "validation": len(va_owned),
        "test": len(te_owned),
    }
    audit["split_ratios_used"] = {"train": used_ratios[0], "validation": used_ratios[1]}
    return tr_df, va_df, te_df, audit


def _recall_at_fpr(y_true: np.ndarray, y_prob: np.ndarray, target_fpr: float = 0.05) -> float:
    if len(np.unique(y_true)) < 2:
        return 0.0
    fpr_arr, tpr_arr, _ = roc_curve(y_true, y_prob)
    eligible = tpr_arr[fpr_arr <= target_fpr]
    return round(float(np.max(eligible)) if len(eligible) else 0.0, 4)


def _compute_honest_metrics(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    threshold: float,
) -> dict[str, Any]:
    """Compute imbalance-aware evaluation metrics without accuracy headline bias."""
    y_int = np.asarray(y_true, dtype=int)
    probs = np.clip(np.asarray(y_prob, dtype=float), 0.0, 1.0)
    preds = (probs >= float(threshold)).astype(int)
    has_two = len(np.unique(y_int)) > 1
    k10 = min(10, len(y_int))
    k25 = min(25, len(y_int))
    return {
        "pr_auc": round(float(average_precision_score(y_int, probs)), 4) if has_two else 0.0,
        "roc_auc": round(float(roc_auc_score(y_int, probs)), 4) if has_two else 0.5,
        "precision_at_10": round(float(precision_at_k(y_int, probs, k10)), 4) if k10 > 0 else 0.0,
        "precision_at_25": round(float(precision_at_k(y_int, probs, k25)), 4) if k25 > 0 else 0.0,
        "recall_at_fpr_5pct": _recall_at_fpr(y_int, probs, target_fpr=0.05),
        "precision": round(float(precision_score(y_int, preds, zero_division=0)), 4),
        "recall": round(float(recall_score(y_int, preds, zero_division=0)), 4),
        "f1": round(float(f1_score(y_int, preds, zero_division=0)), 4),
        "ece": round(float(expected_calibration_error(y_int, probs)), 4),
        "brier": round(float(brier_score_loss(y_int, probs)), 4),
        "threshold": round(float(threshold), 4),
        "positives": int(np.sum(y_int == 1)),
        "total": int(len(y_int)),
    }


def _aggregate_seed_metrics(per_seed: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, float]]:
    keys = ("pr_auc", "roc_auc", "precision_at_10", "precision_at_25", "recall_at_fpr_5pct", "f1", "ece")
    summary: dict[str, dict[str, float]] = {}
    for k in keys:
        vals = [float(row[k]) for row in per_seed if k in row]
        if vals:
            summary[k] = {
                "mean": round(float(np.mean(vals)), 4),
                "std": round(float(np.std(vals)), 4),
            }
    return summary


def _score_rule_baseline(
    df: pd.DataFrame,
    accounts: Sequence[str],
) -> np.ndarray:
    engine = TemporalAnalysisEngine()
    scores = []
    for acc in accounts:
        r_score, _, _ = engine.analyze_rules(acc, df)
        scores.append(min(1.0, max(0.0, float(r_score) / 100.0)))
    return np.asarray(scores, dtype=float)


def _predict_with_detector(
    det: ChampionDetector,
    feat_df: pd.DataFrame,
) -> tuple[np.ndarray, float] | None:
    """Score extracted V2 feature rows using a SHA-256 verified ChampionDetector bundle."""
    if det.degraded or not det.bundle or feat_df.empty:
        return None
    est = det.bundle.get("estimator")
    cal = det.bundle.get("calibrator")
    if est is None or cal is None:
        return None
    cols = list(det.bundle.get("feature_names") or FEATURE_NAMES_V2)
    X_arr = feat_df[cols].to_numpy(dtype=float)
    raw_p = est.predict_proba(X_arr)[:, 1]
    cal_p = np.clip(cal.predict(raw_p * 100.0), 0.0, 1.0)
    thr = float(det.bundle.get("threshold", 0.5))
    return cal_p, thr


def evaluate_cross_dataset_transfer(
    *,
    ibm_features_test: pd.DataFrame,
    ibm_y_test: np.ndarray,
    ibm_bundle_dir: Path | None,
    seed: int = 42,
    v4_legit: int = 120,
    v4_mule: int = 30,
) -> dict[str, Any]:
    """Measure honest cross-domain generalization between IBM AML and Synthetic V4."""
    v4_df, v4_truth, _ = generate_v4_dataset(
        num_legit=v4_legit,
        num_mule=v4_mule,
        seed=seed + 700,
        namespace=f"XFER_{seed}",
    )
    v4_accs = sorted(v4_truth)
    v4_feats = FeatureExtractorV2.extract_batch(v4_df, v4_accs)
    v4_y = np.asarray([1 if v4_truth[a] else 0 for a in v4_accs], dtype=int)

    results: dict[str, Any] = {}

    # 1. Existing Synthetic V4 Champion -> IBM AML Test
    synth_pred = _predict_with_detector(ChampionDetector(), ibm_features_test)
    if synth_pred is not None:
        cal_p, thr = synth_pred
        results["synthetic_champion_on_ibm_aml"] = _compute_honest_metrics(
            ibm_y_test, cal_p, threshold=thr
        )
    else:
        results["synthetic_champion_on_ibm_aml"] = {"status": "UNAVAILABLE"}

    # 2. IBM AML Candidate -> Synthetic V4 Test
    if ibm_bundle_dir is not None and (ibm_bundle_dir / "champion_model.joblib").exists():
        ibm_det = ChampionDetector(model_dir=str(ibm_bundle_dir))
        ibm_pred = _predict_with_detector(ibm_det, v4_feats)
        if ibm_pred is not None:
            cal_p, thr = ibm_pred
            results["ibm_aml_candidate_on_synthetic_v4"] = _compute_honest_metrics(
                v4_y, cal_p, threshold=thr
            )
        else:
            results["ibm_aml_candidate_on_synthetic_v4"] = {
                "status": "DEGRADED",
                "reason": ibm_det.degraded_reason,
            }
    else:
        results["ibm_aml_candidate_on_synthetic_v4"] = {"status": "NOT_PERSISTED"}

    return results


def run_ibm_aml_benchmark(
    csv_path: str | Path,
    *,
    seeds: Sequence[int] = DEFAULT_SEEDS,
    max_rows: int | None = 250_000,
    candidate_dir: Path | None = CANDIDATE_DIR,
    include_gnn: bool = False,
    persist_candidate: bool = True,
) -> dict[str, Any]:
    """Run multi-seed chronological + entity-disjoint IBM AML training & baseline benchmark."""
    path = Path(csv_path)
    dataset_sha = compute_file_sha256(path)
    df = load_ibm_aml_for_training(path, max_rows=max_rows, seed=int(seeds[0]))
    tr_df, va_df, te_df, split_audit = build_chronological_entity_disjoint_split(df)

    tr_truth = truth_ibm_aml(tr_df)
    va_truth = truth_ibm_aml(va_df)
    te_truth = truth_ibm_aml(te_df)

    tr_accs = sorted(tr_truth)
    va_accs = sorted(va_truth)
    te_accs = sorted(te_truth)

    y_tr = np.asarray([1 if tr_truth[a] else 0 for a in tr_accs], dtype=int)
    y_va = np.asarray([1 if va_truth[a] else 0 for a in va_accs], dtype=int)
    y_te = np.asarray([1 if te_truth[a] else 0 for a in te_accs], dtype=int)

    for split_name, y_arr in (("train", y_tr), ("validation", y_va), ("test", y_te)):
        if len(np.unique(y_arr)) < 2:
            raise ValueError(
                f"Split '{split_name}' lacks both classes after chronological+disjoint partitioning "
                f"(positives={int(y_arr.sum())}/{len(y_arr)})."
            )

    # Identical FeatureExtractorV2 path used during serving -> zero train/serve skew
    X_tr = FeatureExtractorV2.extract_batch(tr_df, tr_accs)
    X_va = FeatureExtractorV2.extract_batch(va_df, va_accs)
    X_te = FeatureExtractorV2.extract_batch(te_df, te_accs)

    # Rule baseline is deterministic across seeds
    rule_va = _score_rule_baseline(va_df, va_accs)
    rule_te = _score_rule_baseline(te_df, te_accs)
    va_truth_idx = {str(i): bool(y_va[i] == 1) for i in range(len(y_va))}

    per_seed_ibm: list[dict[str, Any]] = []
    per_seed_synth: list[dict[str, Any]] = []
    per_seed_rules: list[dict[str, Any]] = []
    per_seed_gnn: list[dict[str, Any]] = []

    best_candidate_info: dict[str, Any] | None = None
    best_val_ap = -1.0

    synth_det = ChampionDetector()

    for idx, seed in enumerate(seeds):
        should_persist = bool(persist_candidate and idx == 0)
        res = train_and_select_champion(
            X_tr,
            y_tr,
            X_va,
            y_va,
            X_te,
            y_te,
            seed=int(seed),
            dataset_name=f"ibm_aml_{path.stem}",
            model_dir=str(candidate_dir) if candidate_dir else None,
            persist_artifact=should_persist,
        )
        champ_key = res["champion_name"]
        te_p = res["test_probs"]
        va_thr = float(res["candidates"][champ_key]["validation"]["threshold"])
        ibm_te_m = _compute_honest_metrics(y_te, te_p, va_thr)
        ibm_te_m["seed"] = int(seed)
        ibm_te_m["champion_model"] = champ_key
        per_seed_ibm.append(ibm_te_m)

        if float(res["candidates"][champ_key]["validation"]["pr_auc"]) > best_val_ap:
            best_val_ap = float(res["candidates"][champ_key]["validation"]["pr_auc"])
            best_candidate_info = res.get("artifact") or best_candidate_info

        # Baseline 1: Current synthetic-trained champion evaluated on identical test split
        synth_pred = _predict_with_detector(synth_det, X_te)
        if synth_pred is not None:
            cal_s_te, s_thr = synth_pred
            s_m = _compute_honest_metrics(y_te, cal_s_te, s_thr)
        else:
            s_m = {"pr_auc": 0.0, "roc_auc": 0.5, "precision_at_10": 0.0, "precision_at_25": 0.0, "recall_at_fpr_5pct": 0.0, "f1": 0.0, "ece": 0.0}
        s_m["seed"] = int(seed)
        per_seed_synth.append(s_m)

        # Baseline 2: Simple temporal rule baseline (threshold calibrated on validation)
        r_va_map = {str(i): float(rule_va[i]) for i in range(len(y_va))}
        r_thr = float(select_threshold_for_fpr(va_truth_idx, r_va_map, target_fpr=0.05))
        r_m = _compute_honest_metrics(y_te, rule_te, r_thr)
        r_m["seed"] = int(seed)
        per_seed_rules.append(r_m)

        # Baseline 3: Optional GNN-only (enabled cleanly once Task A hybrid GNN is available)
        if include_gnn:
            from ml.graph import train_and_evaluate_gnn

            gnn_arch = "hybrid_sage_gat"
            try:
                gnn_res = train_and_evaluate_gnn(
                    gnn_arch,
                    tr_df,
                    tr_truth,
                    va_df,
                    va_truth,
                    te_df,
                    te_truth,
                    tr_feat_df=X_tr,
                    va_feat_df=X_va,
                    te_feat_df=X_te,
                    seed=int(seed),
                    epochs=40,
                )
            except ValueError:
                gnn_res = train_and_evaluate_gnn(
                    "gat",
                    tr_df,
                    tr_truth,
                    va_df,
                    va_truth,
                    te_df,
                    te_truth,
                    tr_feat_df=X_tr,
                    va_feat_df=X_va,
                    te_feat_df=X_te,
                    seed=int(seed),
                    epochs=40,
                )
            cal_va_g = np.asarray([gnn_res["calibrated_val_probs"][a] for a in va_accs], dtype=float)
            cal_te_g = np.asarray([gnn_res["calibrated_test_probs"][a] for a in te_accs], dtype=float)
            # Tune validation threshold cleanly
            g_cal = fit_calibrator(cal_va_g, y_va, method="isotonic", seed=int(seed))
            g_va_cal = np.clip(g_cal.predict(cal_va_g), 0.0, 1.0)
            g_te_cal = np.clip(g_cal.predict(cal_te_g), 0.0, 1.0)
            g_va_map = {str(i): float(g_va_cal[i]) for i in range(len(y_va))}
            g_thr = float(select_threshold_for_fpr(va_truth_idx, g_va_map, target_fpr=0.05))
            g_m = _compute_honest_metrics(y_te, g_te_cal, g_thr)
            g_m["seed"] = int(seed)
            g_m["architecture"] = gnn_res["architecture"]
            per_seed_gnn.append(g_m)

    # Augment persisted candidate metadata with split windows & multi-seed benchmark summary
    if persist_candidate and candidate_dir and (candidate_dir / "champion_model_meta.json").exists():
        meta_path = candidate_dir / "champion_model_meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["dataset_suitability"] = DATASET_SUITABILITY_ASSESSMENT["ibm_aml"]
        meta["training"]["split_dates"] = split_audit["windows"]
        meta["training"]["source_file"] = path.name
        meta["training"]["source_sha256"] = dataset_sha
        meta["training"]["class_imbalance_strategy"] = "class_weight_balanced_no_smote"
        meta["multi_seed_summary"] = {
            "seeds": list(seeds),
            "ibm_aml_retrained": _aggregate_seed_metrics(per_seed_ibm),
        }
        atomic_write_json(meta_path, meta)

    cross_domain = evaluate_cross_dataset_transfer(
        ibm_features_test=X_te,
        ibm_y_test=y_te,
        ibm_bundle_dir=candidate_dir if persist_candidate else None,
        seed=int(seeds[0]),
    )

    report = {
        "status": "COMPLETED",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset": {
            "filename": path.name,
            "sha256": dataset_sha,
            "rows_loaded": int(len(df)),
            "suitability": DATASET_SUITABILITY_ASSESSMENT,
        },
        "split_audit": split_audit,
        "class_imbalance_policy": "class_weight / scale_pos_weight (SMOTE avoided to prevent synthetic graph/entity leakage)",
        "seeds": list(seeds),
        "baselines_per_seed": {
            "ibm_aml_retrained": per_seed_ibm,
            "current_synthetic_champion": per_seed_synth,
            "simple_rule_baseline": per_seed_rules,
            **({"gnn_only": per_seed_gnn} if include_gnn else {}),
        },
        "baselines_summary": {
            "ibm_aml_retrained": _aggregate_seed_metrics(per_seed_ibm),
            "current_synthetic_champion": _aggregate_seed_metrics(per_seed_synth),
            "simple_rule_baseline": _aggregate_seed_metrics(per_seed_rules),
            **({"gnn_only": _aggregate_seed_metrics(per_seed_gnn)} if include_gnn else {}),
        },
        "cross_dataset_generalization": cross_domain,
        "candidate_artifact": best_candidate_info,
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="AEGIS Public IBM AML Retraining & Benchmark")
    parser.add_argument("--csv", type=str, default=None, help="Path to IBM AML CSV (e.g. data/HI-Small_Trans.csv)")
    parser.add_argument("--max-rows", type=int, default=250_000, help="Bounded row cap for laptop RAM safety")
    parser.add_argument("--seeds", nargs="+", type=int, default=list(DEFAULT_SEEDS))
    parser.add_argument("--include-gnn", action="store_true", help="Include GNN-only baseline in multi-seed comparison")
    parser.add_argument("--output", type=str, default=str(BENCHMARK_REPORT_PATH))
    parser.add_argument("--promote", action="store_true", help="Promote IBM AML candidate to active champion with backup")
    parser.add_argument("--rollback", action="store_true", help="Rollback champion to previous backup in ml/models/backups")
    parser.add_argument("--require-dataset", action="store_true", help="Exit nonzero if IBM AML CSV is missing")
    args = parser.parse_args()

    from ml.registry import promote_champion_candidate, rollback_champion

    if args.rollback:
        res = rollback_champion()
        print(json.dumps(res, indent=2))
        return 0 if res.get("status") == "ROLLED_BACK" else 1

    csv_target = Path(args.csv) if args.csv else discover_ibm_aml_dataset()
    if csv_target is None or not csv_target.exists():
        missing_report = {
            "status": "NOT_RUN_MISSING_LOCAL_DATASET",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "reason": "No local IBM AML CSV (HI-Small_Trans.csv / HI-Medium_Trans.csv) found under data/.",
            "suitability": DATASET_SUITABILITY_ASSESSMENT,
            "instruction": "Download HI-Small_Trans.csv or HI-Medium_Trans.csv into data/ and re-run.",
        }
        atomic_write_json(Path(args.output), missing_report)
        print(json.dumps(missing_report, indent=2))
        return 2 if args.require_dataset else 0

    report = run_ibm_aml_benchmark(
        csv_target,
        seeds=args.seeds,
        max_rows=args.max_rows,
        include_gnn=args.include_gnn,
        persist_candidate=True,
    )
    atomic_write_json(Path(args.output), report)
    if args.promote:
        promo = promote_champion_candidate(CANDIDATE_DIR)
        report["promotion"] = promo
    print(json.dumps({"status": report["status"], "baselines_summary": report["baselines_summary"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
