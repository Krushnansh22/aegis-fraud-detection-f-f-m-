# AEGIS Project Context

This file summarises the current repository state for contributors and AI agents. Update it whenever architecture, setup, data, or deployment behaviour changes.

## Current structure and stack

- **Frontend:** Next.js 16 / TypeScript under `frontend/`; owns `frontend/.env.local` (from `frontend/.env.example`) with only `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_DEMO_MODE`.
- **Backend:** Python 3.12, FastAPI, SQLAlchemy async, SQLite by default, PostgreSQL (asyncpg) for production under `backend/`; owns `backend/.env` (from `backend/.env.example`) with server-only values and loads it automatically from any working directory.
- **Inference service:** FastAPI under `src/api` on port `8080`.
- **ML package:** Consolidated modules under `ml/` (`signals`, `graph`, `fusion`, `temporal`, `evaluation`, `preprocessing`, `training`, `registry`).
- **Shared support:** `src/`, `ml/`, `scripts/`, `config/`, `configs/`, `tests/`, `docker/`, `docs/` remain at the repository root.
- **Queueing:** Redis and Celery (`worker`, `beat`), optional streaming profile.
- **Datasets:** `baf`, `ieee_cis`, `paysim`, `ibm_aml`, `elliptic` configured in `configs/datasets.yaml`.
- **Setup and run:** `scripts/setup_windows.ps1` (Windows) and `scripts/setup_linux.sh` (Linux) perform the complete environment, dependency, env-file, migration, administrator, dataset download/verification and model training setup. `scripts/run.ps1` then launches the full project locally, or with `-Docker` via Docker Compose (`docker compose --env-file backend/.env --env-file frontend/.env.local up -d --build`).
- **Local profile:** SQLite + host-run services with UV-oriented `uvicorn`/`npm` commands, or `.\scripts\run.ps1` on Windows to run migrations and start all three services; Docker Compose is optional.

## Environment layout

- `backend/.env.example` has six backend deployment variables: `ENVIRONMENT`, `DEBUG`, `SECRET_KEY`, `AEGIS_PII_MASK_SALT`, `ALLOWED_ORIGINS`, `DATABASE_URL`.
- `frontend/.env.example` has two public frontend variables: `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_DEMO_MODE`.
- The shared root `.env.example` was removed. `backend/app/core/config.py` loads `backend/.env`; Next.js loads `frontend/.env.local`.
- Compose backend services (`migrate`, `api`, `worker`, `beat`, `kafka-consumer`) load `backend/.env` via `env_file`. Run Compose with `docker compose --env-file backend/.env --env-file frontend/.env.local up -d --build` so optional backend overrides and the web build receive both files.
- Real env files are gitignored and must never be committed: `backend/.env`, `frontend/.env.local`, and local overrides.

## Implemented features

### Data and ingestion

- `configs/datasets.yaml` includes `elliptic` (`elliptic_txs_features.csv`, `elliptic_txs_classes.csv`, `elliptic_txs_edgelist.csv`) alongside the existing four datasets.
- `backend/alembic/versions/0015_account_onboarding_metadata.py` adds `account_age_days`, `kyc_status` and `is_new_account` to `accounts`.
- `ingestion.py`, `graph_import.py`, `unified_ingestion.py`, `ingestion_pipeline.py` and `events/producers.py` persist and emit optional telemetry and onboarding metadata.
- Graph import accepts onboarding fields on accounts or transfers, derives `is_new_account` from age when absent, and persists the merged profile.

### New-account fraud and KYC risk

- `backend/app/services/onboarding_risk.py` combines persisted onboarding metadata with `ml/signals.py` (`compute_scam_kyc_signals`) to produce `kyc_review_required`, `onboarding_risk_score`, `scam_score`, scam flag fields and explainable reason codes.
- `GET /api/v1/accounts` supports `new_account_only` and `kyc_status` filters and returns enriched risk fields; `GET /api/v1/accounts/{account_id}` and risk-history return onboarding metadata.
- `GET /api/v1/analytics/overview` adds `new_accounts`, `high_risk_new_accounts`, `kyc_pending_accounts`, `scam_signal_accounts`, `reason_counts` and `onboarding_reason_counts`.
- `scripts/seed_sample_graph.py` builds a deterministic bundle (cleared legitimate accounts, mule rings, newly onboarded risky accounts) and posts it to `/api/v1/ingestion/graph-import`. It has not been executed at runtime.

### Console

- `NewAccountRiskPanel` appears on `/dashboard` and `/accounts` with risk drivers, onboarding metadata, and links to the two-hop graph, case workbench (`/cases?account_id=...`) and `/data-import#graph-import-comparison`.
- `/accounts` adds an onboarding column, a new-account risk toggle, and comparison/graph/case actions.
- `/data-import` exposes an anchor around `GraphImportPanel`, whose comparison cards and table show onboarding fields.
- `CrossDatasetBenchmarksPanel` on `/models` shows PR-AUC, ROC-AUC, precision, recall, F1, FPR, threshold calibration, recall@1%FPR and prevalence.
- `/ml/models` enriches `reports/model_comparison.csv` rows from `reports/*_metrics.json` with precision, recall, F1 and FPR.

### Deployment and configuration

- `docker-compose.yml` backend services load `backend/.env` via `env_file`; `depends_on: postgres` is removed from those services.
- Bundled `postgres` is gated behind `profiles: ["local-db"]`. `ml-service`, `api`, `worker`, `beat` and `kafka-consumer` mount `./ml/models` and `./models` read-only where needed.
- Dockerfiles copy `backend/` and `frontend/`; `.dockerignore` excludes nested `.env` and `.env.local` files.
- `tests/test_deployment_artifacts.py` and `tests/test_security_docs_and_env_audit.py` cover the split layout, env examples, Compose contract and root `context.md`.
- `tests/test_routes.py` statically verifies every mounted gateway and inference route, route uniqueness, documentation parity with `docs/api.md`, and onboarding-risk route wiring.

### Documentation

- `README.md`, `CHANGELOG.md`, `docs/operations.md`, `docs/architecture.md`, and `docs/api.md` cover features, Supabase production setup, the frontend/backend env split, complete v1 gateway and inference route groups, independent run commands, benchmark sources/caveats and external RBI/NCRP baseline context.
- `command.md` lists every UV-oriented model training, artifact rebuild, dataset download and evaluation command, including runtime-compatibility notes for registry artifacts.

## Runtime steps still required

These require the user's environment and have not been executed by the agent. All Python commands assume the UV environment created with `uv venv env --python 3.12` and `uv pip install --python env\Scripts\python.exe --index-strategy unsafe-best-match -r requirements.txt`; use `env/bin/python` on macOS/Linux. See `command.md` for the complete command list.

1. Create `backend/.env` from `backend/.env.example` and `frontend/.env.local` from `frontend/.env.example`.
2. Download and verify datasets: `uv run --no-project --python env\Scripts\python.exe scripts\download_data.py` then `scripts\verify_data.py` (or per `--dataset`).
3. Train per dataset with `uv run --no-project --python env\Scripts\python.exe -m src.train --dataset <name> --model all --config configs\<name>.yaml` to populate `models/<dataset>/`, `cache/<dataset>/` and `reports/`.
4. Retrain `ml/models/` inside the current UV `requirements.txt` environment so `ml/registry.py` reports `VERIFIED`.
5. Apply migrations to Supabase: `uv run --no-project --python env\Scripts\python.exe scripts\migrate_database.py --database-url "<supabase-url>"`.
6. Create the first administrator with `DATABASE_URL` exported: `uv run --no-project --python env\Scripts\python.exe scripts\create_user.py --email <admin-email> --full-name "<name>" --org "<org>" --role ADMIN`.
7. Optionally seed the sample graph against a running gateway: `uv run --no-project --python env\Scripts\python.exe scripts\seed_sample_graph.py --api-url http://127.0.0.1:8000 --email admin@aegis.local`.
8. Run verification suites: `uv run --no-project --python env\Scripts\python.exe -m pytest tests -q`, `npm --prefix frontend exec tsc -- --noEmit`, `npm --prefix frontend run lint`, `npm --prefix frontend test -- --run`.

## Operational notes

- Never commit `backend/.env`, `frontend/.env.local`, credentials or raw datasets.
- Backend production values: `ENVIRONMENT=production`, `DEBUG=false`, unique 32+ character `SECRET_KEY` and `AEGIS_PII_MASK_SALT`, `ALLOWED_ORIGINS`, `DATABASE_URL` (session pooler/direct with `ssl=require`).
- Frontend values: `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_DEMO_MODE=false`; rebuild the `web` image whenever `NEXT_PUBLIC_API_URL` changes because `NEXT_PUBLIC_*` values are inlined at build time.
- Keep `uploads_data` and `audit_anchors` on persistent storage; Supabase replaces only PostgreSQL. Keep Redis separate for Celery.
- Dataset benchmark figures are archival/synthetic and not live Indian UPI records; external RBI/NCRP figures are context only and must be checked against the latest official publication.
