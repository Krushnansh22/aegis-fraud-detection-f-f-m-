# AEGIS

A local-first fraud and mule-account investigation platform built with Next.js, FastAPI and a standalone ML inference service.

> AEGIS is a research prototype. It is not connected to a bank, payment rail or real customer data, and it is not a production or banking-grade system.

## Overview

AEGIS brings ingestion, scoring, graph exploration, case investigation and audit into one analyst workspace. It runs locally with SQLite by default and can optionally use PostgreSQL, Redis, Neo4j, ClickHouse and streaming components through Docker Compose.

- **Web console** (`apps/web`) — analyst UI for ingestion, alerts, graph, cases, model scoring and audit.
- **API gateway** (`apps/api`) — authentication, tenant scoping, persistence, graph queries, investigation pipeline and ML proxy.
- **ML inference** (`src/api`) — model loading, single-record and batch scoring, replay samples, schema metadata and clusters.
- **ML package** (`ml`) — consolidated feature signals, graph, fusion, temporal, evaluation, preprocessing, training and registry modules.

## Key Features

- **Ingest** transactions through CSV/JSON upload, streaming ingestion, the simulator or the multi-entity graph importer.
- **Score** records, batches and replayed datasets across BAF, IEEE-CIS, PaySim, IBM AML and Elliptic models.
- **Investigate** alerts in a case workbench with a staged pipeline, explanations and an explicit human-review path.
- **Explore** a bounded two-hop tenant graph with typed nodes (`account`, `device`, `beneficiary`, `ip`), chronological replay and JSON/GraphML/GEXF export.
- **Detect** live clusters from persisted flagged transactions and high-risk accounts alongside cached dataset clusters.
- **Audit** analyst decisions with a tenant-scoped SHA-256 hash chain and optional Ed25519 signatures.

## Repository Structure

```text
.
├── apps/
│   ├── api/                 FastAPI gateway, ingestion, outbox, cases and audit
│   └── web/                 Next.js analyst console
├── src/                     ML pipeline: loaders, features, training, evaluation, inference API
├── ml/                      Consolidated signals, graph, fusion, temporal, evaluation and training modules
├── config/                  Detection thresholds, pipeline stages and JA3 fingerprints
├── configs/                 Dataset training configurations
├── data/                    Small sample CSVs (full datasets are not bundled)
├── docker/                  API, Kafka consumer and web Dockerfiles
├── docs/                    Architecture, API and operations documentation
├── scripts/                 Setup, migration, verification and evaluation helpers
├── tests/                   Deployment, consolidation and security contract tests
└── .github/workflows/       Continuous integration and container release workflows
```

Key documentation:

- [`docs/architecture.md`](docs/architecture.md) — services, data flow, graph model and ML datasets.
- [`docs/api.md`](docs/api.md) — gateway and inference endpoints.
- [`docs/operations.md`](docs/operations.md) — setup, training, optional distributed profile, tests and environment audit.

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

The inference service, gateway, workers and ML scripts share one pinned `requirements.txt`.

### Windows (PowerShell)

```powershell
# Python environment
uv venv env --python 3.12
uv pip install --index-strategy unsafe-best-match --python env\Scripts\python.exe -r requirements.txt

# Console environment
Copy-Item apps\web\.env.example apps\web\.env.local
Push-Location apps\web
npm ci
Pop-Location

# Database and first administrator
.\env\Scripts\python.exe scripts/migrate_database.py
.\env\Scripts\python.exe scripts/create_user.py --email admin@aegis.local --full-name "Lead Investigator" --org "Financial Intelligence Unit" --role ADMIN

# Start ML (:8080), gateway (:8000) and console (:3000)
.\scripts\dev.ps1
```

### macOS / Linux

```bash
# Python environment
uv venv env --python 3.12
uv pip install --index-strategy unsafe-best-match --python env/bin/python -r requirements.txt

# Console environment
cp apps/web/.env.example apps/web/.env.local
(cd apps/web && npm ci)

# Database and first administrator
env/bin/python scripts/migrate_database.py
env/bin/python scripts/create_user.py --email admin@aegis.local --full-name "Lead Investigator" --org "Financial Intelligence Unit" --role ADMIN
```

Start the three services in separate terminals:

```bash
# Terminal 1 - ML inference service
env/bin/python -m uvicorn src.api.app:app --host 127.0.0.1 --port 8080

# Terminal 2 - API gateway
(cd apps/api && ../../env/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000)

# Terminal 3 - web console
(cd apps/web && npm run dev)
```

Open `http://127.0.0.1:3000` for the console. API documentation is served at `http://127.0.0.1:8000/docs`.

The gateway requires the inference service for scoring, schema and batch routes. If the inference service is offline, those routes return `503`, while `/api/v1/ml/clusters` falls back to live tenant clusters.

### Optional container profile

`docker-compose.yml` provides PostgreSQL/pgvector, Redis, API, worker/beat and web services, plus profiles for graph, analytics, streaming, observability and local AI. These services are optional for the SQLite local profile and require a container runtime. See [`docs/operations.md`](docs/operations.md) for environment requirements.

## Investigation Pipeline

The canonical investigation pipeline is shared by the gateway, worker and console. Stage names and labels are sourced from `config/pipeline_stages.json`.

| Stage | Label |
| :--- | :--- |
| `DATA_INGESTION` | Data Ingestion |
| `PREPROCESSING` | Preprocessing & Data Quality |
| `TEMPORAL_ANALYSIS` | Temporal Velocity & Structuring Rules |
| `TRANSFORMER_INFERENCE` | Transformer Sequence Inference |
| `BEHAVIORAL_ANALYSIS` | Behavioral Outlier Detection (Isolation Forest) |
| `GRAPH_CORRELATION` | Graph Correlation & Cycle Analysis |
| `SHAP_EXPLANATION` | SHAP Feature Attribution (TreeExplainer) |
| `FORMAL_VERIFICATION` | Rule-Based Evidence Verification |
| `THREAT_MEMORY` | Threat Memory Retrieval & Vector Search |
| `EVIDENCE_FUSION` | Multi-Layer Evidence Fusion |
| `OLLAMA_INVESTIGATION` | Local Investigation Intelligence (Ollama) |
| `FINAL_DOSSIER` | Final Compliance Dossier Compilation |

## Models and Data

Datasets are configured in `configs/` and expected under `data/raw/<dataset>/`; only small sample files are included. Training and evaluation write metrics under `reports/` and artifacts under `models/`. Supported datasets are BAF, IEEE-CIS, PaySim, IBM AML and Elliptic.

- PaySim is a synthetic mobile-money simulator. Its loader drops post-transaction balance columns, and `configs/paysim.yaml` exposes a `balance_free` option for models that omit balance-derived features.
- Elliptic loads node features, labels and directed edges, preserves unknown-labelled nodes and uses a strict temporal split with local and one-to-two-hop neighbour aggregates.
- Scam and fake-job/KYC behavioural signals live in `ml/signals.py`.
- Realtime single-record scoring enriches records with prior tenant history when entity identifiers are present.
- Model metrics in the console come from report artifacts when present; values are not fabricated when a report is missing.

## Testing

Windows (PowerShell):

```powershell
# Python contract and security suite
.\env\Scripts\python.exe -m pytest -q --tb=short tests

# Console
Push-Location apps\web
npx tsc --noEmit
npm run lint
npm test -- --run
Pop-Location
```

macOS / Linux:

```bash
# Python contract and security suite
env/bin/python -m pytest -q --tb=short tests

# Console
(cd apps/web && npx tsc --noEmit && npm run lint && npm test -- --run)
```

## License

MIT — see [`license.md`](license.md).
