# AEGIS Model Training Commands

All commands below are UV-oriented and run from the repository root. They assume the dedicated `env` virtual environment created from `requirements.txt`.

For a fresh machine, `scripts/setup_windows.ps1` (Windows) or `scripts/setup_linux.sh` (Linux) runs the environment, dependency, env-file, migration, dataset download/verification and model-training steps in one command. The sections below show the same commands individually.

> **Runtime compatibility:** `ml/registry.py` verifies artifact SHA-256 manifests and runtime compatibility. `.joblib` and `.pt` artifacts are marked `DEGRADED` when the active `scikit-learn` or `torch` major/minor version differs from the recorded manifest. Rebuild artifacts inside the current `env` environment so the registry reports `VERIFIED`.

## 1. Prepare the Python environment

### Windows (PowerShell)

```powershell
uv venv env --python 3.12
uv pip install --python env\Scripts\python.exe --index-strategy unsafe-best-match -r requirements.txt
```

### macOS / Linux

```bash
uv venv env --python 3.12
uv pip install --python env/bin/python --index-strategy unsafe-best-match -r requirements.txt
```

With the environment activated (`.\env\Scripts\Activate.ps1` or `source env/bin/activate`), the `python` commands below work directly. The explicit commands use `uv run --no-project --python <venv-python>` so they work without activation.

## 2. Download and verify datasets

Kaggle credentials are required for dataset downloads (`KAGGLE_USERNAME`/`KAGGLE_KEY` or `KAGGLE_API_TOKEN`). Raw data is written under `data/raw/<dataset>/` and is not committed.

### Windows (PowerShell)

```powershell
# Download everything from configs/datasets.yaml, then verify
uv run --no-project --python env\Scripts\python.exe scripts\download_data.py
uv run --no-project --python env\Scripts\python.exe scripts\verify_data.py

# Or per dataset
uv run --no-project --python env\Scripts\python.exe scripts\download_data.py --dataset baf
uv run --no-project --python env\Scripts\python.exe scripts\download_data.py --dataset ieee_cis
uv run --no-project --python env\Scripts\python.exe scripts\download_data.py --dataset paysim
uv run --no-project --python env\Scripts\python.exe scripts\download_data.py --dataset ibm_aml
uv run --no-project --python env\Scripts\python.exe scripts\download_data.py --dataset elliptic
uv run --no-project --python env\Scripts\python.exe scripts\verify_data.py --dataset elliptic
```

### macOS / Linux

```bash
# Download everything from configs/datasets.yaml, then verify
uv run --no-project --python env/bin/python scripts/download_data.py
uv run --no-project --python env/bin/python scripts/verify_data.py

# Or per dataset
uv run --no-project --python env/bin/python scripts/download_data.py --dataset baf
uv run --no-project --python env/bin/python scripts/download_data.py --dataset ieee_cis
uv run --no-project --python env/bin/python scripts/download_data.py --dataset paysim
uv run --no-project --python env/bin/python scripts/download_data.py --dataset ibm_aml
uv run --no-project --python env/bin/python scripts/download_data.py --dataset elliptic
uv run --no-project --python env/bin/python scripts/verify_data.py --dataset elliptic
```

## 3. Train per-dataset tabular models (`models/<dataset>/`)

These write model bundles, replay windows and metric reports used by the inference API and console.

### Windows (PowerShell)

```powershell
uv run --no-project --python env\Scripts\python.exe -m src.train --dataset baf --model all --config configs\baf.yaml
uv run --no-project --python env\Scripts\python.exe -m src.train --dataset ieee_cis --model all --config configs\ieee_cis.yaml
uv run --no-project --python env\Scripts\python.exe -m src.train --dataset paysim --model all --config configs\paysim.yaml
uv run --no-project --python env\Scripts\python.exe -m src.train --dataset ibm_aml --model all --config configs\ibm_aml.yaml
uv run --no-project --python env\Scripts\python.exe -m src.train --dataset elliptic --model all --config configs\elliptic.yaml
```

### macOS / Linux

```bash
uv run --no-project --python env/bin/python -m src.train --dataset baf --model all --config configs/baf.yaml
uv run --no-project --python env/bin/python -m src.train --dataset ieee_cis --model all --config configs/ieee_cis.yaml
uv run --no-project --python env/bin/python -m src.train --dataset paysim --model all --config configs/paysim.yaml
uv run --no-project --python env/bin/python -m src.train --dataset ibm_aml --model all --config configs/ibm_aml.yaml
uv run --no-project --python env/bin/python -m src.train --dataset elliptic --model all --config configs/elliptic.yaml
```

## 4. Rebuild registry-packaged artifacts (`ml/models/`)

### Behavioral Isolation Forest

Rebuilds `ml/models/isolation_forest.joblib` and its manifest from a generated synthetic cohort or a caller-provided CSV.

```powershell
# Synthetic cohort
uv run --no-project --python env\Scripts\python.exe scripts\train_models.py --synthetic-seed 7 --dataset-name synthetic_seed_v1

# Caller-provided CSV
uv run --no-project --python env\Scripts\python.exe scripts\train_models.py --csv data\sample\transactions.csv --dataset-name caller_provided
```

### Primary Supervised Champion

Trains and persists the promoted synthetic-v4 champion (`ml/models/champion_model.joblib` + manifest).

```powershell
uv run --no-project --python env\Scripts\python.exe scripts\run_intelligence_v2_benchmark.py
```

Optional explicit seeds and output path:

```powershell
uv run --no-project --python env\Scripts\python.exe scripts\run_intelligence_v2_benchmark.py --seeds 20260101 20260102 20260103 --output ml\models\intelligence_v2_benchmark.json
```

### Hybrid GraphSAGE-GAT Checkpoint

Rebuilds `ml/models/gnn_sage_gat.pt` and its manifest.

```powershell
uv run --no-project --python env\Scripts\python.exe scripts\train_gnn.py --seed 202609 --epochs 60
```

### Temporal Transformer

Requires an explicit grounded label file (`{"ACCOUNT_ID": 0|1}`). It refuses to train on heuristic labels.

```powershell
uv run --no-project --python env\Scripts\python.exe scripts\train_transformer.py --dataset data\labelled\transactions.csv --labels data\labelled\labels.json --dataset-name bank_holdout_2026 --epochs 50
```

Reproducible synthetic transformer training and lineage verification:

```powershell
uv run --no-project --python env\Scripts\python.exe scripts\reproduce_transformer_training.py
```

### IBM AML Benchmark, Candidate and Promotion

Writes a candidate under `ml/models/candidates/ibm_aml_champion/`; `--promote` is a separate explicit operator action with a backup of the previous champion.

```powershell
# Benchmark against a local IBM AML CSV and persist the candidate
uv run --no-project --python env\Scripts\python.exe -m ml.training --csv data\raw\ibm_aml\HI-Small_Trans.csv --seeds 20260101 20260102 20260103

# Promote the candidate to active champion
uv run --no-project --python env\Scripts\python.exe -m ml.training --promote

# Roll back to the previous champion backup
uv run --no-project --python env\Scripts\python.exe -m ml.training --rollback
```

### Candidate Refit (No Promotion)

Refits a candidate into `ml/models/candidates/v3_train_refit/` without touching the deployed champion.

```powershell
uv run --no-project --python env\Scripts\python.exe scripts\retrain_models.py --force
```

### Registry Snapshot and Validation

```powershell
uv run --no-project --python env\Scripts\python.exe scripts\build_model_registry.py
uv run --no-project --python env\Scripts\python.exe scripts\validate_models_v3.py --datasets baf ibm_aml ieee_cis paysim
```

## 5. Evaluation and benchmark reproductions

```powershell
# Synthetic v5 export plus unseen-typology evaluation
uv run --no-project --python env\Scripts\python.exe scripts\generate_synthetic_v5.py --seed 2026 --evaluate

# Quick and full pipeline evaluation
uv run --no-project --python env\Scripts\python.exe scripts\evaluate_pipeline.py --quick

# Cross-generator, fusion, LOAO and scientific validation studies
uv run --no-project --python env\Scripts\python.exe scripts\run_cross_generator_validation.py
uv run --no-project --python env\Scripts\python.exe scripts\evaluate_fusion_study.py
uv run --no-project --python env\Scripts\python.exe scripts\leave_one_archetype_out.py
uv run --no-project --python env\Scripts\python.exe scripts\run_scientific_validation.py --seeds 3
uv run --no-project --python env\Scripts\python.exe scripts\run_phase6_phase7_study.py
uv run --no-project --python env\Scripts\python.exe scripts\evaluate_public.py
uv run --no-project --python env\Scripts\python.exe scripts\evaluate_real_world_v2.py
uv run --no-project --python env\Scripts\python.exe scripts\evaluate_v21_comparison.py

# Unified release metrics tables from JSON reports
uv run --no-project --python env\Scripts\python.exe scripts\generate_release_metrics.py
```

For macOS/Linux, use the same commands with `uv run --no-project --python env/bin/python` and forward-slash paths.

## 6. Serve models with the inference API

`src/api/app.py` discovers dataset models under `models/<dataset>/`. To serve the promoted champion directly, point `AEGIS_MODEL_PATH` at the artifact before starting the service.

```powershell
$env:AEGIS_MODEL_PATH = "ml\models\champion_model.joblib"
uv run --no-project --python env\Scripts\python.exe -m uvicorn src.api.app:app --host 127.0.0.1 --port 8080
```

```bash
AEGIS_MODEL_PATH=ml/models/champion_model.joblib uv run --no-project --python env/bin/python -m uvicorn src.api.app:app --host 127.0.0.1 --port 8080
```
