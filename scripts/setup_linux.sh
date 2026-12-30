#!/usr/bin/env bash
# AEGIS full project setup for Linux (host or Docker build/runtime)
# Creates the UV environment, installs dependencies, prepares env files,
# runs migrations, downloads and verifies datasets, trains models and creates an admin user.
#
# Usage:
#   bash scripts/setup_linux.sh
#   bash scripts/setup_linux.sh --skip-data
#   bash scripts/setup_linux.sh --skip-data --skip-training

set -euo pipefail

SKIP_DATA=0
SKIP_TRAINING=0
SKIP_FRONTEND=0
SKIP_MIGRATIONS=0
SKIP_REGISTRY_MODELS=0
ADMIN_EMAIL="${AEGIS_ADMIN_EMAIL:-admin@aegis.local}"
ADMIN_PASSWORD="${AEGIS_ADMIN_PASSWORD:-adminaegis1234}"
ADMIN_NAME="${AEGIS_ADMIN_NAME:-Lead Investigator}"
ADMIN_ORG="${AEGIS_ADMIN_ORG:-Financial Intelligence Unit}"

for arg in "$@"; do
  case "$arg" in
    --skip-data) SKIP_DATA=1 ;;
    --skip-training) SKIP_TRAINING=1 ;;
    --skip-frontend) SKIP_FRONTEND=1 ;;
    --skip-migrations) SKIP_MIGRATIONS=1 ;;
    --skip-registry-models) SKIP_REGISTRY_MODELS=1 ;;
    -h|--help)
      echo "Usage: bash scripts/setup_linux.sh [--skip-data] [--skip-training] [--skip-frontend] [--skip-migrations] [--skip-registry-models]"
      exit 0
      ;;
    *) echo "Unknown option: $arg" >&2; exit 2 ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
VENV_DIR="$REPO_ROOT/env"
VENV_PYTHON="$VENV_DIR/bin/python"
HAS_UV=0
if command -v uv >/dev/null 2>&1; then
  HAS_UV=1
fi

step() {
  printf '\n==> %s\n' "$1"
}

run_python() {
  cd "$REPO_ROOT"
  if [ "$HAS_UV" -eq 1 ]; then
    uv run --no-project --python "$VENV_PYTHON" "$@"
  else
    "$VENV_PYTHON" "$@"
  fi
}

step "Preparing Python environment"
if [ ! -x "$VENV_PYTHON" ]; then
  if [ "$HAS_UV" -eq 1 ]; then
    cd "$REPO_ROOT"
    uv venv "$VENV_DIR" --python 3.12
  else
    cd "$REPO_ROOT"
    python3 -m venv "$VENV_DIR"
  fi
fi

step "Installing Python dependencies"
cd "$REPO_ROOT"
if [ "$HAS_UV" -eq 1 ]; then
  uv pip install --python "$VENV_PYTHON" --index-strategy unsafe-best-match -r "$REPO_ROOT/requirements.txt"
else
  "$VENV_PYTHON" -m pip install --disable-pip-version-check -r "$REPO_ROOT/requirements.txt"
fi

step "Preparing environment files"
if [ ! -f "$REPO_ROOT/backend/.env" ]; then
  "$VENV_PYTHON" - "$REPO_ROOT/backend/.env.example" "$REPO_ROOT/backend/.env" <<'PY'
import secrets
import sys
from pathlib import Path

example_path, target_path = Path(sys.argv[1]), Path(sys.argv[2])
overrides = {
    "ENVIRONMENT": "development",
    "DEBUG": "false",
    "SECRET_KEY": secrets.token_hex(32),
    "AEGIS_PII_MASK_SALT": secrets.token_hex(16),
    "ALLOWED_ORIGINS": "http://localhost:3000,http://127.0.0.1:3000",
    "DATABASE_URL": "sqlite:///./aegis.db",
}
lines = []
for line in example_path.read_text(encoding="utf-8").splitlines():
    key, sep, _ = line.partition("=")
    if sep and key in overrides:
        lines.append(f"{key}={overrides[key]}")
    else:
        lines.append(line)
target_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
PY
  echo "Created backend/.env for local development (SQLite, generated secrets, localhost origins)."
  echo "Edit backend/.env later to point DATABASE_URL at Supabase/PostgreSQL for production."
else
  echo "backend/.env already exists; leaving it unchanged"
fi
if [ ! -f "$REPO_ROOT/frontend/.env.local" ]; then
  cp "$REPO_ROOT/frontend/.env.example" "$REPO_ROOT/frontend/.env.local"
  echo "Created frontend/.env.local from frontend/.env.example"
else
  echo "frontend/.env.local already exists; leaving it unchanged"
fi

if [ "$SKIP_FRONTEND" -eq 0 ]; then
  step "Installing frontend dependencies"
  if command -v npm >/dev/null 2>&1; then
    cd "$REPO_ROOT/frontend"
    npm ci
  else
    echo "npm not found; skipping frontend dependencies." >&2
  fi
fi

if [ "$SKIP_MIGRATIONS" -eq 0 ]; then
  step "Running database migrations"
  run_python "$REPO_ROOT/scripts/migrate_database.py"
fi

step "Creating or confirming administrator"
AEGIS_NEW_USER_PASSWORD="$ADMIN_PASSWORD" \
  run_python "$REPO_ROOT/scripts/create_user.py" \
    --email "$ADMIN_EMAIL" \
    --full-name "$ADMIN_NAME" \
    --org "$ADMIN_ORG" \
    --role ADMIN || echo "Administrator already exists or could not be created; continuing."

DATASETS_TRAINED=0
if [ "$SKIP_DATA" -eq 0 ]; then
  step "Downloading and verifying datasets"
  HAS_KAGGLE=0
  if [ -n "${KAGGLE_USERNAME:-}" ] && [ -n "${KAGGLE_KEY:-}" ]; then HAS_KAGGLE=1; fi
  if [ -n "${KAGGLE_API_TOKEN:-}" ]; then HAS_KAGGLE=1; fi
  if [ -f "$HOME/.kaggle/kaggle.json" ] || [ -f "$REPO_ROOT/kaggle.json" ]; then HAS_KAGGLE=1; fi

  if [ "$HAS_KAGGLE" -eq 0 ]; then
    echo "Kaggle credentials not found (KAGGLE_USERNAME/KAGGLE_KEY, KAGGLE_API_TOKEN, or kaggle.json)." >&2
    echo "Skipping dataset download and per-dataset training. Set credentials and rerun without --skip-data." >&2
  else
    if run_python "$REPO_ROOT/scripts/download_data.py" && run_python "$REPO_ROOT/scripts/verify_data.py"; then
      if [ "$SKIP_TRAINING" -eq 0 ]; then
        step "Training dataset models"
        run_python -m src.train --dataset baf --model all --config "$REPO_ROOT/configs/baf.yaml"
        run_python -m src.train --dataset ieee_cis --model all --config "$REPO_ROOT/configs/ieee_cis.yaml"
        run_python -m src.train --dataset paysim --model all --config "$REPO_ROOT/configs/paysim.yaml"
        run_python -m src.train --dataset ibm_aml --model all --config "$REPO_ROOT/configs/ibm_aml.yaml"
        run_python -m src.train --dataset elliptic --model all --config "$REPO_ROOT/configs/elliptic.yaml"
        DATASETS_TRAINED=1
      fi
    else
      echo "Dataset download, verification or training failed; continuing with registry-packaged model training." >&2
    fi
  fi
fi

if [ "$SKIP_TRAINING" -eq 0 ] && [ "$SKIP_REGISTRY_MODELS" -eq 0 ]; then
  step "Training registry-packaged models"
  run_python "$REPO_ROOT/scripts/train_models.py" --synthetic-seed 7 --dataset-name synthetic_seed_v1
  run_python "$REPO_ROOT/scripts/run_intelligence_v2_benchmark.py"
  run_python "$REPO_ROOT/scripts/train_gnn.py" --seed 202609 --epochs 60
  run_python "$REPO_ROOT/scripts/reproduce_transformer_training.py"
  run_python "$REPO_ROOT/scripts/retrain_models.py" --force
  run_python "$REPO_ROOT/scripts/build_model_registry.py"
fi

if [ "$DATASETS_TRAINED" -eq 1 ]; then
  step "Validating trained dataset models"
  run_python "$REPO_ROOT/scripts/validate_models_v3.py" --datasets baf ibm_aml ieee_cis paysim
fi

printf '\nSetup complete.\n'
printf 'Run with Docker Compose: docker compose --env-file backend/.env --env-file frontend/.env.local up -d --build\n'
printf 'Run locally: start the services listed in README.md, or run pwsh ./scripts/run.ps1 if PowerShell is installed\n'
