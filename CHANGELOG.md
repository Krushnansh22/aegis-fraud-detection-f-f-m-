# Changelog

All notable build changes are recorded here. The format follows a simple approach of Added, Updated and Removed which are sorted Date-wise.

## 30-12-26

### Added

- `scripts/setup_windows.ps1` and `scripts/setup_linux.sh` one-command setup scripts covering environment creation, dependency installation, env-file preparation, migrations, administrator creation, dataset download/verification, dataset model training and registry model training/rebuild.
- `-Docker` mode in `scripts/run.ps1` to build and start the complete stack with Docker Compose, including the Compose migration service.
- `kaggle==2.2.6` direct dependency in `requirements.txt` so dataset download works from a fresh install.
- `scripts/run.ps1` Windows launcher that runs migrations and starts the ML inference service, API gateway and web console.
- Elliptic dataset entry in `configs/datasets.yaml` for uniform download and verification.
- Account onboarding metadata (`account_age_days`, `kyc_status`, `is_new_account`) with migration `0015_account_onboarding_metadata`.
- Onboarding-risk service exposing KYC, new-account and scam-signal drivers on account list, detail, risk-history and analytics overview routes.
- Deterministic `scripts/seed_sample_graph.py` bundle with cleared legitimate accounts, mule rings and newly onboarded risky accounts.
- **New-Account Fraud & Onboarding Risk** panel and filter on `/dashboard` and `/accounts`, with links to the two-hop graph, case workbench and import comparison.
- Precision and recall benchmark columns sourced from `reports/*_metrics.json`.
- `context.md` project-state reference.
- Separate application folders: `backend/` for the FastAPI gateway and `frontend/` for the Next.js console.
- Application-owned env examples: `backend/.env.example` (six server-side values) and `frontend/.env.example` (two browser-safe values).
- Route contract suite (`tests/test_routes.py`) verifying every mounted gateway and inference route, unique method/path pairs, documentation parity and onboarding-risk route wiring.
- `command.md` with all UV-oriented dataset download, model training, artifact rebuild and evaluation commands.

### Updated

- `README.md`, `docs/operations.md` and `context.md` document the two-command setup-then-run workflow for Windows and Linux, including local and Docker modes.
- Ingestion, graph import, unified ingestion and event producers persist and emit telemetry and onboarding metadata consistently.
- Run commands in `README.md`, `docs/operations.md` and `context.md` now show independent backend and frontend startup, `--reload` local gateway development, production console build, and Compose invocation with both app env files.
- Setup, migration, training and test instructions are UV-oriented (`uv venv`, `uv pip install`, `uv run --no-project --python ...`) across `README.md`, `docs/operations.md`, `context.md` and `command.md`.
- `requirements.txt` replaces the duplicate unpinned `sqlalchemy[asyncio]` entry with pinned `greenlet==3.5.6` for async SQLAlchemy support and documents the UV install command.
- `docs/api.md` lists the complete gateway route surface, service endpoints and inference routes.
- Graph import evaluation includes new-account and KYC-review reason codes.
- `/data-import` comparison cards expose onboarding fields and anchor links from account views.
- `docker-compose.yml` backend services load `backend/.env` via `env_file`, remove mandatory `postgres` dependencies, gate local `postgres` behind the `local-db` profile and mount `ml/models`/`models` read-only.
- Backend settings load `backend/.env` directly, including migrations and scripts run from the repository root; frontend uses Next.js `frontend/.env.local`.
- Bundle local PostgreSQL profile defaults to `aegis` credentials when `DB_USER`/`DB_PASSWORD`/`DB_NAME` are unset.
- Dockerfiles, CI, scripts, tests, path references and documentation updated for the `backend/` and `frontend/` layout, separate env files, onboarding risk, benchmark comparisons and Supabase deployment.
- Documentation contract test permits the root `context.md` reference file.

### Removed

- Legacy launcher scripts `scripts/dev.ps1`, `scripts/run_local.ps1`, `scripts/run_desktop.ps1` and `scripts/run_all.ps1`, replaced by `scripts/run.ps1`.
- Shared root `.env.example` and root `.env` fallback loading; Compose no longer interpolates backend secrets from the repository root.
- Hardcoded `postgres:5432` database URLs and unconditional `depends_on: postgres` links in Compose services.
- `DB_PASSWORD`-based `DATABASE_URL` construction from the Compose database wiring.

## 29-12-26

### Added

- Elliptic Bitcoin graph pipeline: loader, local and 1–2 hop neighbour features, temporal split, config, inference/batch/replay wiring and console dataset selection.
- Multi-entity graph import (accounts, devices, beneficiaries, labelled transfers) with CSV/JSON upload, persistence and evaluation.
- Bounded typed two-hop tenant graph with chronological replay and JSON/GraphML/GEXF export from the API and graph page.
- Live tenant cluster builder and graceful `/api/v1/ml/clusters` fallback to live SQL clusters when the inference service is offline.
- Realtime scoring enrichment from prior tenant transaction history when entity identifiers are present.
- Scam, fake-job and KYC behavioural signals, plus optional balance-free PaySim feature mode.
- FPR/calibration metrics surfaced in model metadata and benchmark panels.
- Consolidated `ml/` package: `signals.py`, `evaluation.py`, `graph.py`, `fusion.py`, `temporal.py`, `preprocessing.py`, `training.py` and `registry.py`.
- Environment audit and consolidation proposal in `docs/operations.md`.
- Container release workflow publishing images to GitHub Container Registry on version tags.

### Updated

- Single pinned Python dependency file (`requirements.txt`) shared by the inference service, gateway, workers, scripts and Docker images.
- Dockerfiles updated for Python 3.12, CPU PyTorch, non-root runtime users, health checks and the single requirements file.
- GitHub Actions split into backend, ML parity, PostgreSQL/Redis integration, frontend and Docker build jobs; duplicate ML lint/test setup removed.
- Imports in the gateway, scripts and tests updated to the consolidated `ml/` modules.
- Repository documentation reduced to `README.md`, `license.md` and `docs/architecture.md`, `docs/api.md`, `docs/operations.md`.

### Removed

- Separate dependency lock files (`requirements-ml.txt`, `requirements-optional.txt`, `apps/api/requirements.txt`).
- Historical documentation, generated reports/scripts and unused deployment configuration.
- Duplicate mock data modules and Electron packaging references.
