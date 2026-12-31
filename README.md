# AEGIS

A local-first fraud and mule-account investigation platform built with Next.js, FastAPI, and a standalone ML inference service.

> **Research Prototype:** AEGIS is not connected to a bank, payment rail, or real customer data, and it is not a production or banking-grade system.

## Overview

AEGIS brings ingestion, scoring, graph exploration, case investigation, and audit into a single analyst workspace. It runs locally with SQLite by default and optionally supports PostgreSQL, Redis, Neo4j, ClickHouse, and streaming components via Docker Compose.

- **Web console** (`frontend`) — Analyst UI for ingestion, alerts, graph exploration, cases, model scoring, and audit.
- **API gateway** (`backend`) — Authentication, tenant scoping, persistence, graph queries, investigation pipeline, and ML proxy.
- **ML inference** (`src/api`) — Model loading, single-record and batch scoring, replay samples, schema metadata, and clusters.
- **ML package** (`ml`) — Consolidated feature signals, graph, fusion, temporal, evaluation, preprocessing, training, and registry modules.

## Key Features

- **Ingest** transactions through CSV/JSON upload, streaming ingestion, the simulator, or the multi-entity graph importer, then seed a deterministic sample graph with `scripts/seed_sample_graph.py`.
- **Score** records, batches, and replayed datasets across BAF, IEEE-CIS, PaySim, IBM AML, and Elliptic models.
- **Investigate** alerts in a case workbench with a staged pipeline, explanations, and an explicit human-review path.
- **Explore** a bounded two-hop tenant graph with typed nodes (`account`, `device`, `beneficiary`, `ip`), chronological replay, and JSON/GraphML/GEXF export.
- **Detect** live clusters from persisted flagged transactions and high-risk accounts alongside cached dataset clusters.
- **Surface new-account fraud and onboarding risk** with KYC status, newly onboarded account filters, explainable risk drivers, and direct links to the two-hop graph, case workbench and graph-import comparison.
- **Compare benchmarks** across datasets with PR-AUC, ROC-AUC, precision, recall, F1 and false-alert rate (FPR) read from populated report artifacts.
- **Audit** analyst decisions with a tenant-scoped SHA-256 hash chain and optional Ed25519 signatures.
- **Deploy in one command** with the bundled Docker Compose stack (Caddy TLS proxy, PostgreSQL, Redis, gateway, worker/beat, inference, web) via `deploy/bootstrap.sh`, or point `DATABASE_URL` at an external PostgreSQL such as Supabase.

## Repository Structure

```text
.
├── frontend/                Next.js analyst console, own .env.local and .env.example
├── backend/                 FastAPI gateway, ingestion, outbox, cases, audit, own .env and .env.example
├── src/                     ML pipeline: loaders, features, training, evaluation, inference API
├── ml/                      Consolidated signals, graph, fusion, temporal, evaluation, and training modules
├── config/                  Detection thresholds, pipeline stages, and JA3 fingerprints
├── configs/                 Dataset training configurations
├── data/                    Small sample CSVs (full datasets are not bundled)
├── docker/                  API, Kafka consumer, and web Dockerfiles
├── deploy/                  Bootstrap script, Caddyfile, env example, deploy guide
├── docs/                    Architecture, API, and operations documentation
├── scripts/                 Setup, migration, verification, and evaluation helpers
├── tests/                   Deployment, consolidation, and security contract tests
├── command.md               UV-oriented model training and evaluation commands
└── .github/workflows/       Continuous integration and container release workflows
```

### Documentation

- [`docs/architecture.md`](docs/architecture.md) — Services, data flow, graph model, and ML datasets.
- [`docs/api.md`](docs/api.md) — Gateway and inference endpoints.
- [`docs/operations.md`](docs/operations.md) — Setup, training, optional distributed profile, tests, and environment audit.
- [`command.md`](command.md) — Dataset downloads, model training, artifact rebuilds, and evaluation commands.

## High-Level Workflow

```mermaid
flowchart LR
    Analyst([Analyst]) --> Web[Web Console]
    Web --> API[API Gateway]
    API --> DB[(Database)]
    API --> ML[ML Inference]
    ML --> Models[(Model Registry)]
```

The console sends authenticated requests to the gateway. The gateway persists tenant-scoped data and proxies scoring requests to the inference service, which loads versioned model artifacts from the model registry.

## Setup

### Prerequisites

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Node.js 22+ and npm
- Optional: Docker with Compose for the distributed profile

The inference service, gateway, workers, and ML scripts share one pinned `requirements.txt`.

Environment configuration is split by application:

- **Backend:** copy `backend/.env.example` to `backend/.env` and set the database URL, JWT secret, PII mask salt and allowed console origins. The gateway loads this file automatically, including when launched from the repository root.
- **Frontend:** copy `frontend/.env.example` to `frontend/.env.local` and set only the browser-facing `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_DEMO_MODE`. No backend secrets belong in this file.

### One-command setup (Windows and Linux)

The setup scripts perform the complete project setup from a fresh checkout: create the UV environment, install Python and frontend dependencies, generate local development env files (existing env files are left untouched), run migrations, create the administrator, download and verify datasets when Kaggle credentials are present, train and validate dataset models, and train/rebuild the registry-packaged models.

**Windows (PowerShell):**

```powershell
.\scripts\setup_windows.ps1
```

**Linux:**

```bash
bash scripts/setup_linux.sh
```

Useful options: `-SkipData` / `--skip-data`, `-SkipTraining` / `--skip-training`, `-SkipFrontend` / `--skip-frontend`, `-SkipMigrations` / `--skip-migrations` and `-SkipRegistryModels` / `--skip-registry-models`. Dataset download requires Kaggle credentials (`KAGGLE_USERNAME`/`KAGGLE_KEY`, `KAGGLE_API_TOKEN`, or `~/.kaggle/kaggle.json`); without them the setup continues with registry model training.

After setup, run the complete stack with either local processes (`.\scripts\run.ps1`) or Docker Compose (`.\scripts\run.ps1 -Docker`). The two-command workflow is therefore setup, then run.

### Manual setup

#### Windows (PowerShell)

Create the UV virtual environment, install the pinned requirements, prepare both application env files and initialize the database:

```powershell
# Python environment
uv venv env --python 3.12
uv pip install --python env\Scripts\python.exe --index-strategy unsafe-best-match -r requirements.txt

# Application environments and console dependencies
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env.local
cd frontend
npm ci
cd ..

# Database and first administrator
uv run --no-project --python env\Scripts\python.exe scripts\migrate_database.py
uv run --no-project --python env\Scripts\python.exe scripts\create_user.py --email admin@aegis.local --full-name "Lead Investigator" --org "Financial Intelligence Unit" --role ADMIN
```

#### macOS / Linux

```bash
# Python environment
uv venv env --python 3.12
uv pip install --python env/bin/python --index-strategy unsafe-best-match -r requirements.txt

# Application environments and console dependencies
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
cd frontend
npm ci
cd ..

# Database and first administrator
uv run --no-project --python env/bin/python scripts/migrate_database.py
uv run --no-project --python env/bin/python scripts/create_user.py --email admin@aegis.local --full-name "Lead Investigator" --org "Financial Intelligence Unit" --role ADMIN
```

You can also activate the environment with `.\env\Scripts\Activate.ps1` (Windows) or `source env/bin/activate` (macOS/Linux) and replace `uv run --no-project --python ...` with `python` for subsequent commands.

### Run the services

Start the three services in separate terminals from the repository root:

```powershell
# Terminal 1 — ML inference service (:8080)
uv run --no-project --python env\Scripts\python.exe -m uvicorn src.api.app:app --host 127.0.0.1 --port 8080

# Terminal 2 — API gateway (:8000), loads backend/.env automatically
uv run --no-project --python env\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload

# Terminal 3 — Web console (:3000), loads frontend/.env.local
cd frontend
npm run dev
```

macOS/Linux uses the same commands with `uv run --no-project --python env/bin/python`. The backend and frontend run independently when each app's env file is configured: run only Terminal 2 for the gateway, or only Terminal 3 for the console with `NEXT_PUBLIC_API_URL` set in `frontend/.env.local`. For a local production console build, run `npm run build` then `npm run start` from `frontend/`.

### One-command launcher

On Windows, `.\scripts\run.ps1` runs migrations and starts the ML inference service, API gateway and web console together from the repository root. Add `-Docker` to build and start the full stack with Docker Compose instead:

```powershell
# Local processes (uses env\Scripts\python.exe and npm)
.\scripts\run.ps1

# Skip the local migration step
.\scripts\run.ps1 -SkipMigrations

# Containerized stack (equivalent to the Compose command below)
.\scripts\run.ps1 -Docker
```

The `-Docker` mode runs `docker compose up -d --build` using a root `.env` (created from `deploy/.env.example` on first run); the API container applies migrations automatically. On Linux, run `bash scripts/setup_linux.sh` for setup and use the Compose command directly or `pwsh ./scripts/run.ps1 -Docker` if PowerShell is installed.

- **Console:** `http://127.0.0.1:3000`
- **API docs:** `http://127.0.0.1:8000/docs`
- **Backend health:** `http://127.0.0.1:8000/health`

> **Service dependency:** The gateway requires the inference service for scoring, schema, and batch routes. If it is offline, those routes return `503`, while `/api/v1/ml/clusters` falls back to live tenant clusters.

### Production deployment (single Docker Compose command)

`docker-compose.yml` is the full stack: Caddy (TLS reverse proxy on 80/443), PostgreSQL, Redis, ML inference, API gateway (runs migrations and creates the first admin on startup), worker/beat and web console. Optional Neo4j, ClickHouse, Redpanda/Kafka, Prometheus and Ollama stay behind profiles.

The whole deployment is configured by one root `.env` file. On a fresh server, `deploy/bootstrap.sh` installs Docker, generates secrets and starts everything:

```bash
bash deploy/bootstrap.sh --domain aegis.example.com --email admin@example.com --password 'ChangeMeNow123'
```

Locally or manually:

```bash
cp deploy/.env.example .env
docker compose up -d --build
```

See [`deploy/README.md`](deploy/README.md) for GitHub Actions auto-deploy, and [`docs/operations.md`](docs/operations.md) for external PostgreSQL (Supabase) setup and persistent storage requirements.

## Investigation Pipeline

The canonical investigation pipeline is shared by the gateway, worker, and console. Stage names and labels are sourced from `config/pipeline_stages.json`.

| Stage                   | Label                                           |
| :---------------------- | :---------------------------------------------- |
| `DATA_INGESTION`        | Data Ingestion                                  |
| `PREPROCESSING`         | Preprocessing & Data Quality                    |
| `TEMPORAL_ANALYSIS`     | Temporal Velocity & Structuring Rules           |
| `TRANSFORMER_INFERENCE` | Transformer Sequence Inference                  |
| `BEHAVIORAL_ANALYSIS`   | Behavioral Outlier Detection (Isolation Forest) |
| `GRAPH_CORRELATION`     | Graph Correlation & Cycle Analysis              |
| `SHAP_EXPLANATION`      | SHAP Feature Attribution (TreeExplainer)        |
| `FORMAL_VERIFICATION`   | Rule-Based Evidence Verification                |
| `THREAT_MEMORY`         | Threat Memory Retrieval & Vector Search         |
| `EVIDENCE_FUSION`       | Multi-Layer Evidence Fusion                     |
| `OLLAMA_INVESTIGATION`  | Local Investigation Intelligence (Ollama)       |
| `FINAL_DOSSIER`         | Final Compliance Dossier Compilation            |

## Models and Data

Datasets are configured in `configs/` and expected under `data/raw/<dataset>/`; only small sample files are included. Training and evaluation write metrics under `reports/` and artifacts under `models/`. Supported datasets are BAF, IEEE-CIS, PaySim, IBM AML, and Elliptic. See [`command.md`](command.md) for all UV-oriented download, training, artifact rebuild, and evaluation commands.

- **PaySim:** Synthetic mobile-money simulator. Its loader drops post-transaction balance columns, and `configs/paysim.yaml` exposes a `balance_free` option for models that omit balance-derived features.
- **Elliptic:** Loads node features, labels, and directed edges, preserves unknown-labelled nodes, and uses a strict temporal split with local and one-to-two-hop neighbour aggregates.
- **Signals:** Scam, fake-job and KYC behavioural signals live in `ml/signals.py`; account APIs combine them with persisted onboarding metadata (`account_age_days`, `kyc_status`, `is_new_account`) for explainable onboarding risk.
- **Real-time scoring:** Single-record scoring enriches records with prior tenant history when entity identifiers are present.
- **Reporting:** Model metrics in the console come from `reports/model_comparison.csv` and `reports/*_metrics.json` when present; precision, recall, PR-AUC, ROC-AUC and false-alert rate (FPR) are shown side by side, and missing values are not fabricated.
- **Benchmark caveat:** Datasets are archival or synthetic rather than live Indian UPI records; see [`docs/operations.md`](docs/operations.md) for sources, terms and the external RBI/NCRP baseline context.

## Testing

Run with your virtual environment activated:

### Windows (PowerShell)

```powershell
# Python contract, route and security suite
uv run --no-project --python env\Scripts\python.exe -m pytest -q --tb=short tests

# Console
npm --prefix frontend exec tsc -- --noEmit
npm --prefix frontend run lint
npm --prefix frontend test -- --run
```

### macOS / Linux

```bash
# Python contract, route and security suite
uv run --no-project --python env/bin/python -m pytest -q --tb=short tests

# Console
npm --prefix frontend exec tsc -- --noEmit
npm --prefix frontend run lint
npm --prefix frontend test -- --run
```

## License

MIT — see [`license.md`](license.md).
