"""Structural tests for the consolidated `ml/` package.

They verify that the package layout stays small, all repository imports resolve
to real consolidated symbols, and no code still points at removed subpackages.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

EXPECTED_MODULES = {
    "evaluation",
    "fusion",
    "graph",
    "preprocessing",
    "registry",
    "signals",
    "temporal",
    "training",
}

API_EXPORTS = {
    "signals": {
        "FeatureExtractorV2",
        "FeatureExtractorV21",
        "P0Config",
        "compute_account_p0_signals",
        "compute_scam_kyc_signals",
        "sanitize_log_telemetry",
    },
    "evaluation": {
        "expected_calibration_error",
        "fit_calibrator",
        "generate_v4_dataset",
        "generate_v31_dataset",
        "run_single_seed_experiment",
        "compute_file_sha256",
    },
    "graph": {
        "BehavioralAnomalyDetector",
        "FinancialGraphEngine",
        "FinancialGraphEngineV2",
        "GraphIntelligenceV2",
        "LiveGNNService",
        "SHAPExplainabilityEngine",
    },
    "fusion": {
        "EvidenceFusionEngine",
        "EvidenceFusionV2",
        "UnifiedRiskProfile",
        "FormalVerificationEngine",
        "apply_verification_gate",
        "OllamaIntelligenceClient",
        "ThreatMemoryStore",
    },
    "temporal": {
        "TemporalAnalysisEngine",
        "TemporalTransformerEngine",
        "assess_feature_drift",
        "assess_v21_feature_drift_from_transactions",
    },
    "preprocessing": {
        "DataQualityPipeline",
        "robust_read_csv",
        "iter_csv_chunks",
        "XrplIngestionAdapter",
        "map_xrpl_payment",
    },
    "training": {
        "ChampionDetector",
        "train_and_select_champion",
        "PIPELINE_STAGES",
        "validate_stage_order",
        "run_ibm_aml_benchmark",
        "activate_model_version",
    },
    "registry": {
        "ModelRegistry",
        "MODEL_DIR",
        "build_manifest",
        "verify_artifact",
        "promote_champion_candidate",
        "rollback_champion",
    },
}

OLD_PACKAGE_DIRS = {
    "behavioral",
    "evaluation",
    "explainability",
    "features",
    "fusion",
    "graph",
    "ingestion",
    "llm",
    "preprocessing",
    "supervised",
    "temporal",
    "threat_memory",
    "training",
    "verification",
}


def _module_names(module: str) -> set[str]:
    path = ROOT / "ml" / f"{module}.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))

    names: set[str] = set()

    def add_target(node: ast.AST) -> None:
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, (ast.Tuple, ast.List)):
            for item in node.elts:
                add_target(item)

    def collect(nodes: list[ast.stmt]) -> None:
        for node in nodes:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    add_target(target)
            elif isinstance(node, ast.AnnAssign):
                add_target(node.target)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    names.add(alias.asname or alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    names.add(alias.asname or alias.name)
            elif isinstance(node, (ast.If, ast.Try, ast.With, ast.AsyncWith)):
                collect(node.body)
                collect(getattr(node, "orelse", []))
                for handler in getattr(node, "handlers", []):
                    collect(handler.body)
                collect(getattr(node, "finalbody", []))

    collect(tree.body)
    return names


def _repo_python_files():
    skip = {".git", "node_modules", ".next", "__pycache__", ".pytest_cache", "env", ".venv", "venv", "reports", "data"}
    for path in ROOT.rglob("*.py"):
        if any(part in skip for part in path.parts):
            continue
        if path == Path(__file__).resolve():
            continue
        yield path


def test_ml_package_is_small_and_old_subpackages_are_removed():
    ml_dir = ROOT / "ml"
    assert ml_dir.is_dir()
    modules = {p.stem for p in ml_dir.glob("*.py") if p.name != "__init__.py"}
    assert modules == EXPECTED_MODULES
    for old in OLD_PACKAGE_DIRS:
        assert not (ml_dir / old).exists(), f"obsolete ml/{old}/ directory returned"

    # Model artifacts are data, not obsolete modules, and must remain available.
    assert (ml_dir / "models" / "champion_model.joblib").is_file()
    assert (ml_dir / "models" / "gnn_sage_gat.pt").is_file()


def test_consolidated_modules_compile_and_expose_public_apis():
    for module in sorted(EXPECTED_MODULES):
        path = ROOT / "ml" / f"{module}.py"
        compile(path.read_text(encoding="utf-8"), str(path), "exec")
        exports = _module_names(module)
        missing = API_EXPORTS[module] - exports
        assert not missing, f"ml/{module}.py is missing expected symbols: {sorted(missing)}"


def test_all_repository_ml_imports_resolve_to_consolidated_symbols():
    allowed = {f"ml.{module}": module for module in EXPECTED_MODULES}
    symbols = {f"ml.{module}": _module_names(module) for module in EXPECTED_MODULES}
    broken: list[str] = []

    for path in _repo_python_files():
        try:
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        except SyntaxError as exc:  # pragma: no cover - compile tests catch this
            broken.append(f"{path.relative_to(ROOT)}: syntax error {exc}")
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom):
                continue
            module = node.module or ""
            if module == "ml":
                broken.append(f"{path.relative_to(ROOT)}:{node.lineno}: bare 'from ml' import")
                continue
            if not module.startswith("ml."):
                continue
            if module not in allowed:
                broken.append(f"{path.relative_to(ROOT)}:{node.lineno}: stale module {module}")
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                if alias.name not in symbols[module]:
                    broken.append(
                        f"{path.relative_to(ROOT)}:{node.lineno}: {module} has no symbol {alias.name}"
                    )
            # `import ml.x` handled separately below
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("ml.") and alias.name not in allowed:
                        broken.append(
                            f"{path.relative_to(ROOT)}:{node.lineno}: stale import {alias.name}"
                        )

    assert not broken, "Unresolved or stale ml imports:\n" + "\n".join(broken[:40])


def test_docs_configs_and_code_have_no_stale_ml_paths():
    stale_patterns = [
        r"\bml\.(features|behavioral|explainability|verification|llm|threat_memory|ingestion|supervised|model_store|lifecycle|pipeline_stages)\b",
        r"\bml\.(evaluation\.(generator_v5|metrics)|graph\.(engine|engine_v2)|preprocessing\.(xrpl_adapter|schema_adapter)|signals\.config_loader)\b",
        r"ml/(features|behavioral|explainability|verification|llm|threat_memory|ingestion|supervised|evaluation|graph|fusion|temporal|preprocessing|training)/",
        r"requirements-(ml|optional)\.txt",
        r"apps/api/requirements\.txt",
    ]
    skip = {".git", "node_modules", ".next", "__pycache__", ".pytest_cache", "env", ".venv", "venv", "reports", "data", "ml", "tests"}
    offenders: list[str] = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in skip for part in path.parts):
            continue
        if path.suffix.lower() not in {".py", ".md", ".yml", ".yaml", ".toml", ".json", ".txt", ".ps1"}:
            continue
        if path.name in {"CHANGELOG.md", "package-lock.json"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pattern in stale_patterns:
            if re.search(pattern, text):
                offenders.append(f"{path.relative_to(ROOT)}: {pattern}")

    assert not offenders, "Stale references to removed ml layout or requirements files:\n" + "\n".join(
        offenders[:40]
    )


def test_ml_modules_do_not_reintroduce_runtime_god_imports():
    # Cross-module imports must stay at the small module boundary, not cycle
    # back into removed subpackages or private helper modules.
    allowed = {f"ml.{module}" for module in EXPECTED_MODULES}
    for module in EXPECTED_MODULES:
        tree = ast.parse((ROOT / "ml" / f"{module}.py").read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("ml."):
                assert node.module in allowed, f"ml/{module}.py imports {node.module}"
