# Operations

## Environment

The inference service, gateway, workers and ML scripts share one pinned `requirements.txt`.

| Component | Runtime | Dependencies |
| :--- | :--- | :--- |
| ML pipeline, gateway (`backend`, `:8000`), workers and inference (`src/api`, `:8080`) | Python 3.12 | `requirements.txt` |
| Console (`frontend`, `:3000`) | Node.js 22 | `frontend/package.json` |

Environment variables are split by application:

- `backend/.env` (from `backend/.env.example`) holds server-only values: `DATABASE_URL`, `SECRET_KEY`, `AEGIS_PII_MASK_SALT`, `ALLOWED_ORIGINS`, `ENVIRONMENT` and `DEBUG`.
- `frontend/.env.local` (from `frontend/.env.example`) holds only browser-safe values: `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_DEMO_MODE`.

Do not put backend secrets in `frontend/.env.local`. The backend loads `backend/.env` itself, so the gateway, workers, scripts and migration commands work from any working directory. Local development defaults to SQLite. Production can use an external PostgreSQL service such as Supabase; every `docker-compose.yml` backend service loads `backend/.env` via `env_file` and never assumes a bundled database container.

## Local setup

All Python commands use UV with the dedicated `env` virtual environment and the single pinned `requirements.txt`.

### One-command setup

For a complete setup in one step, run the platform setup script from the repository root:

```powershell
# Windows (PowerShell)
.\scripts\setup_windows.ps1
```

```bash
# Linux
bash scripts/setup_linux.sh
```

Each script creates the UV environment (when missing), installs `requirements.txt` and frontend dependencies, prepares `backend/.env` and `frontend/.env.local` (creating a local-development backend env with generated secrets and SQLite only when the file does not exist), runs migrations, creates the administrator, downloads and verifies datasets when Kaggle credentials are available, trains dataset models, and trains/rebuilds the registry-packaged models. Pass `-SkipData`, `-SkipTraining`, `-SkipFrontend`, `-SkipMigrations` or `-SkipRegistryModels` on Windows (or `--skip-data`, `--skip-training`, `--skip-frontend`, `--skip-migrations`, `--skip-registry-models` on Linux) to skip stages. After setup, launch the complete stack with `.\scripts\run.ps1` locally or `.\scripts\run.ps1 -Docker` for Docker Compose.

The manual steps below show the same setup commands individually.

### Windows (PowerShell)

```powershell
# Python environment
uv venv env --python 3.12
uv pip install --python env\Scripts\python.exe --index-strategy unsafe-best-match -r requirements.txt

# Application environments and console dependencies
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env.local
npm --prefix frontend ci

# Database and first administrator
uv run --no-project --python env\Scripts\python.exe scripts\migrate_database.py
uv run --no-project --python env\Scripts\python.exe scripts\create_user.py --email admin@aegis.local --full-name "Lead Investigator" --org "Financial Intelligence Unit" --role ADMIN
```

### macOS / Linux

```bash
# Python environment
uv venv env --python 3.12
uv pip install --python env/bin/python --index-strategy unsafe-best-match -r requirements.txt

# Application environments and console dependencies
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
npm --prefix frontend ci

# Database and first administrator
uv run --no-project --python env/bin/python scripts/migrate_database.py
uv run --no-project --python env/bin/python scripts/create_user.py --email admin@aegis.local --full-name "Lead Investigator" --org "Financial Intelligence Unit" --role ADMIN
```

Activate the environment (`.\env\Scripts\Activate.ps1` or `source env/bin/activate`) to use plain `python` instead of the explicit `uv run --no-project --python ...` prefix.

### Run the services

The frontend and backend can run independently once `backend/.env` and `frontend/.env.local` exist. Start the backend and ML services from the repository root:

```powershell
# ML inference service (:8080)
uv run --no-project --python env\Scripts\python.exe -m uvicorn src.api.app:app --host 127.0.0.1 --port 8080

# API gateway (:8000); loads backend/.env automatically
uv run --no-project --python env\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

```bash
# macOS / Linux equivalents
uv run --no-project --python env/bin/python -m uvicorn src.api.app:app --host 127.0.0.1 --port 8080
uv run --no-project --python env/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

Start the frontend in a separate terminal and point `NEXT_PUBLIC_API_URL` in `frontend/.env.local` at that API URL:

```powershell
cd frontend
npm run dev
```

Only the gateway is needed for the backend API, and only the frontend is needed for the console; the ML inference service is required for scoring, schema and batch routes. `.\scripts\run.ps1` is a convenience launcher that runs migrations and starts all three services on Windows; pass `-SkipMigrations` to skip the migration step. Add `-Docker` to build and start the full stack instead with `docker compose --env-file backend/.env --env-file frontend/.env.local up -d --build` (migrations run in the Compose `migrate` service). It is not required.

For a local production console build, run `npm run build` and then `npm run start` from `frontend/`. The gateway requires the inference service for scoring, schema and batch routes; if it is offline those routes return `503`, while `/api/v1/ml/clusters` falls back to live tenant clusters. See [`command.md`](../command.md) for all dataset download, model training, artifact rebuild and evaluation commands.

## Production database (Supabase PostgreSQL)

AEGIS can use a managed PostgreSQL instance such as Supabase for the gateway, workers and migration job. Redis remains a separate service for Celery queues, rate limiting and optional caching, and Supabase only replaces PostgreSQL.

### 1. Create the database connection string

1. Create a Supabase project and open the database connection settings.
2. Copy the **session pooler** or **direct** connection string (port `5432`). Do not use the transaction pooler for the default SQLAlchemy configuration; if a transaction pooler is required, add `statement_cache_size: 0` to the asyncpg `connect_args` in `backend/app/db/database.py` before switching.
3. Convert the scheme to `postgresql+asyncpg://`, URL-encode special characters in the password, and keep `?ssl=require` in the query string:

```text
postgresql+asyncpg://<supabase-user>:<url-encoded-password>@<supabase-host>:5432/postgres?ssl=require
```

### 2. Configure the backend `.env`

Create `backend/.env` from `backend/.env.example`. It is gitignored and must never be committed. Set at least the following production values:

```dotenv
ENVIRONMENT=production
DEBUG=false
SECRET_KEY=<unique value of at least 32 characters>
AEGIS_PII_MASK_SALT=<unique salt>
ALLOWED_ORIGINS=https://your-console-domain
DATABASE_URL=postgresql+asyncpg://<supabase-user>:<url-encoded-password>@<supabase-host>:5432/postgres?ssl=require
```

`backend/.env.example` contains exactly these six server-side deployment variables. Compose supplies internal Redis, upload, ML-service and audit-anchor values, and the code derives Celery URLs from Redis defaults. Override `REDIS_HOST`, `REDIS_PORT`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `UPLOAD_DIR`, `ML_SERVICE_URL` or `ALLOWED_ORIGIN_REGEX` only when those services run outside the Compose defaults. `DB_USER`, `DB_PASSWORD` and `DB_NAME` are optional overrides for the bundled local PostgreSQL profile. Optionally configure `AUDIT_SIGNING_PRIVATE_KEY_PEM` or `AUDIT_SIGNING_KEY_PATH` for signed audit anchors.

### 3. Configure and rebuild the console

Create `frontend/.env.local` from `frontend/.env.example` and set only the browser-facing values:

```dotenv
NEXT_PUBLIC_API_URL=https://your-api-domain
NEXT_PUBLIC_DEMO_MODE=false
```

`NEXT_PUBLIC_*` variables are inlined when Next.js builds. Rebuild the `web` Docker image (or rerun `npm --prefix frontend run build`) whenever `NEXT_PUBLIC_API_URL` changes so the browser does not keep calling an old API host.

### 4. Initialise Supabase

Run migrations with the Supabase URL, then create the first administrator with the same `DATABASE_URL` exported in the shell:

```powershell
uv run --no-project --python env\Scripts\python.exe scripts\migrate_database.py --database-url "<supabase-url>"
$env:DATABASE_URL = "<supabase-url>"
uv run --no-project --python env\Scripts\python.exe scripts\create_user.py --email <admin-email> --full-name "<name>" --org "<org>" --role ADMIN
```

The migration script applies every Alembic revision, including the account onboarding metadata columns. Confirm that `ALLOWED_ORIGINS` matches the console origin and that the API and console are both served over TLS.

### 5. Start the stack with Compose

Backend services (`migrate`, `api`, `worker`, `beat`, `kafka-consumer`) load `backend/.env` through `env_file` instead of a shared root `.env`. Pass both application env files to Compose so optional backend overrides and frontend build values are interpolated correctly. `migrate` runs before the API, workers and beat start:

```powershell
docker compose --env-file backend/.env --env-file frontend/.env.local up -d --build
```

The bundled `postgres` service is optional and gated behind the `local-db` profile:

```powershell
# Local PostgreSQL container only when needed
docker compose --profile local-db up -d postgres
```

When using that optional container, point `DATABASE_URL` at `postgresql+asyncpg://aegis:<password>@postgres:5432/aegis` (or `localhost:5432` for host-run scripts). The local container defaults to user `aegis`, database `aegis` and password `aegis_local_dev`; override them with `DB_USER`, `DB_PASSWORD` and `DB_NAME` if needed.

### Persistent storage

Supabase replaces only the relational database. Keep `uploads_data` (`UPLOAD_DIR`) and `audit_anchors` (`AUDIT_ANCHOR_PATH`) on persistent Docker volumes or host storage, and back them up together with `redis_data`. Losing the audit anchor volume breaks verification of previously recorded audit chains.

## Data and training

Raw datasets are expected under `data/raw/<dataset>/`. Only small sample CSVs are included in this repository. Download and validate the full datasets with the manifest in `configs/datasets.yaml`, then train per dataset:

```powershell
uv run --no-project --python env\Scripts\python.exe scripts\download_data.py --dataset elliptic
uv run --no-project --python env\Scripts\python.exe scripts\verify_data.py --dataset elliptic
uv run --no-project --python env\Scripts\python.exe -m src.train --dataset elliptic --model all --config configs\elliptic.yaml
```

Supported datasets are `baf`, `ieee_cis`, `paysim`, `ibm_aml` and `elliptic`. Training writes artifacts under `models/<dataset>/`, replay windows under `cache/<dataset>/` and metric tables under `reports/`. The gateway serves precision/recall and FPR values from `reports/model_comparison.csv` and `reports/*_metrics.json`; missing reports are shown as unavailable rather than fabricated.

Registry-packaged artifacts under `ml/models/` (`champion_model.joblib`, `isolation_forest.joblib`, `temporal_transformer.pt`, `gnn_sage_gat.pt`) should be retrained inside the active Python 3.12 `uv` environment created from `requirements.txt`. The registry reports `VERIFIED` when metadata matches the runtime and `DEGRADED` otherwise. The complete set of UV-oriented training, artifact rebuild and evaluation commands is listed in [`command.md`](../command.md).

To populate a deterministic multi-entity fraud graph through the live API (requires a running gateway and an existing analyst or administrator):

```powershell
uv run --no-project --python env\Scripts\python.exe scripts\seed_sample_graph.py --api-url http://127.0.0.1:8000 --email admin@aegis.local
```

The seed bundle contains cleared legitimate accounts, injected mule rings, devices, beneficiaries, transfers and newly onboarded accounts with `account_age_days`, `kyc_status` and `is_new_account` metadata. Pass `--print-bundle` to inspect the JSON without sending it.

### Dataset sources, licenses and caveats

| Dataset | Source | Terms | Caveat |
| :--- | :--- | :--- | :--- |
| BAF | Kaggle `sgpjesus/bank-account-fraud-dataset-neurips-2022` | Public research dataset; follow Kaggle dataset terms | Synthetic tabular bank-account applications; not live Indian UPI records |
| IEEE-CIS | Kaggle `ieee-fraud-detection` | Kaggle challenge rules acceptance required; do not redistribute | Anonymised card transactions with strong temporal drift |
| PaySim | Kaggle `ealaxi/paysim1` | Public synthetic dataset; follow Kaggle dataset terms | Agent-based mobile-money simulation; balance columns are dropped by the loader |
| IBM AML | Kaggle `ealtman2019/ibm-transactions-for-anti-money-laundering-aml` | Public research dataset; follow Kaggle dataset terms | Synthetic transaction graph; only small variants are retained by the downloader |
| Elliptic | Kaggle `ellipticco/elliptic-data-set` | Public research dataset; follow Kaggle dataset terms and cite the original paper | Bitcoin transaction graph with many unlabelled nodes and archival time steps |

The benchmark datasets are archival or synthetic and are not live Indian UPI records; their distributions, label definitions and class balances differ from production payment rails, so metrics are not directly comparable across datasets or to live alerts. For an Indian digital-payment context, publicly reported RBI Annual Report and NCRP figures give a reference baseline: card/internet frauds of roughly ₹1,812 crore across about 29,000 reported cases in FY 2023-24, and NCRP digital-payment fraud reports of roughly ₹10,319 crore in FY 2022-23. Treat these as external context only, verify the latest RBI/NCRP publication before citing, and do not use them as training labels or fabricated evaluation values.

## Optional distributed profile

`docker-compose.yml` defines the base stack (Redis, ML inference, migration, API, worker/beat, web) and profiles for local PostgreSQL (`local-db`), graph (Neo4j), analytics (ClickHouse), streaming (Redpanda/Kafka consumer), observability (Prometheus) and AI (Ollama). The bundled `postgres` service is optional and profile-gated. These services are not required for the SQLite local profile.

## Tests

The Python suite covers deployment contracts, ML package consolidation, documentation/env audits and gateway/inference route contracts (`tests/test_routes.py`).

```powershell
# Python contract, route and security suite
uv run --no-project --python env\Scripts\python.exe -m pytest -q --tb=short tests

# Frontend
cd frontend
npx tsc --noEmit
npm run lint
npm test -- --run
```

On macOS/Linux, replace the Python prefix with `uv run --no-project --python env/bin/python`.

## Data handling

Uploaded data is tenant-scoped. Demo mode serves synthetic fixtures only when `NEXT_PUBLIC_DEMO_MODE=true`; it is labelled in the UI. Never commit `.env` files, credentials, keys or large raw datasets.

## Environment audit and consolidation plan

Every variable originally present in the sample environment was traced through `backend`, `frontend`, `ml`, `src`, `scripts`, `docker-compose.yml`, the Dockerfiles and the workflows. The table records where it is read and whether it is needed by the local development profile or a production deployment. The sample now contains only the eight deployment variables split across `backend/.env.example` (six server-side values) and `frontend/.env.example` (two public values); no runtime values were changed and optional settings keep their code defaults.

Legend: **Core** = required or strongly recommended for the named profile, **Optional** = feature-flagged or defaulted capability, **Compose** = used by the container profile, **Unused** = not read by application code.

| Variable | Referenced in | Production | Development | Consolidation |
| :--- | :--- | :--- | :--- | :--- |
| `ENVIRONMENT` | `docker-compose.yml`, `backend/app/main.py`, `backend/app/core/config.py` (+5) | Core | Core | Keep in trimmed sample |
| `DEBUG` | `docker-compose.yml`, `backend/app/core/config.py`, `scripts/verify_compose_stack.py` (+2) | Core | Core | Keep in trimmed sample |
| `SECRET_KEY` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/core/security.py` (+6) | Core | Core | Keep in trimmed sample |
| `AEGIS_PII_MASK_SALT` | `docker-compose.yml`, `ml/signals.py`, `scripts/verify_database_integrity_v3.py` (+1) | Core | Recommended | Keep in trimmed sample |
| `ALGORITHM` | `backend/app/core/config.py`, `backend/app/core/security.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `backend/app/core/config.py`, `backend/app/core/security.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `backend/app/core/config.py`, `backend/app/core/security.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `DATABASE_URL` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/db/database.py` (+7) | Core | Core | Keep in trimmed sample |
| `DB_USER` | `docker-compose.yml`, `scripts/verify_compose_stack.py`, `scripts/verify_endurance_reliability.py` | Core | Recommended | Compose or code default; omitted from samples |
| `DB_PASSWORD` | `docker-compose.yml`, `scripts/verify_compose_stack.py`, `scripts/verify_endurance_reliability.py` | Core | Recommended | Compose or code default; omitted from samples |
| `DB_HOST` | not referenced in application code | Unused | Unused | Drop from sample (unused) |
| `DB_PORT` | not referenced in application code | Unused | Unused | Drop from sample (unused) |
| `DB_NAME` | `docker-compose.yml`, `scripts/verify_compose_stack.py`, `scripts/verify_endurance_reliability.py` | Core | Recommended | Compose or code default; omitted from samples |
| `INGESTION_BATCH_SIZE` | `backend/app/core/config.py`, `backend/app/events/policy.py`, `backend/app/services/ingestion_pipeline.py` (+1) | Optional feature | Optional | Keep code default or profile-specific override |
| `MAX_INGEST_ROWS` | `backend/app/core/config.py`, `backend/app/services/ingestion_pipeline.py`, `backend/app/services/xrpl_ingestor.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `ANALYSIS_BATCH_SIZE` | `backend/app/core/config.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `MAX_ANALYZED_ACCOUNTS` | `backend/app/core/config.py`, `backend/app/services/ingestion_pipeline.py`, `backend/app/services/xrpl_ingestor.py` (+1) | Optional feature | Optional | Keep code default or profile-specific override |
| `LOGIN_RATE_LIMIT_ATTEMPTS` | `backend/app/api/v1/auth.py`, `backend/app/core/config.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `LOGIN_RATE_LIMIT_WINDOW_SECONDS` | `backend/app/api/v1/auth.py`, `backend/app/core/config.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `AEGIS_ENABLE_TRANSFORMER_FUSION` | `ml/temporal.py`, `scripts/train_transformer.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `TIMESCALE_ENABLED` | `backend/app/core/config.py`, `backend/app/services/timescale.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `TIMESCALE_READS_ENABLED` | `backend/app/core/config.py`, `backend/app/services/timescale.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `TIMESCALE_BACKFILL_CHUNK_SIZE` | `backend/app/core/config.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `EVENT_OUTBOX_TRANSACTION_ENABLED` | `docker-compose.yml`, `backend/app/api/v1/system_health.py`, `backend/app/core/config.py` (+2) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_FEATURES_ENABLED` | `docker-compose.yml`, `backend/app/api/v1/system_health.py`, `backend/app/core/config.py` (+9) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_FEATURES_READS_ENABLED` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/feature_store.py` (+4) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_FEATURE_TTL_SECONDS` | `backend/app/core/config.py`, `backend/app/services/feature_store.py`, `scripts/verify_redis_persistence.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_FEATURE_STALE_SECONDS` | `backend/app/core/config.py`, `backend/app/services/feature_store.py`, `scripts/verify_redis_persistence.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_FEATURE_IDEMPOTENCY_TTL_SECONDS` | `backend/app/core/config.py`, `backend/app/services/feature_store.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_FEATURE_KEY_PREFIX` | `backend/app/core/config.py`, `backend/app/services/feature_store.py`, `scripts/verify_redis_persistence.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_FEATURE_SOCKET_TIMEOUT_SECONDS` | `backend/app/core/config.py`, `backend/app/services/feature_store.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_FEATURE_SCAN_LIMIT` | `backend/app/core/config.py`, `backend/app/services/feature_store.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_URI` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/neo4j_graph.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_USER` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/neo4j_graph.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_PASSWORD` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/neo4j_graph.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_DATABASE` | `backend/app/core/config.py`, `backend/app/services/neo4j_graph.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_PROJECTION_ENABLED` | `docker-compose.yml`, `backend/app/api/v1/system_health.py`, `backend/app/core/config.py` (+8) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_GRAPH_READS_ENABLED` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/neo4j_graph.py` (+2) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_CONNECTION_TIMEOUT_SECONDS` | `backend/app/core/config.py`, `backend/app/services/neo4j_graph.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_QUERY_TIMEOUT_SECONDS` | `backend/app/core/config.py`, `backend/app/services/neo4j_graph.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_PROJECTION_LAG_WARN_SECONDS` | `backend/app/core/config.py`, `backend/app/services/neo4j_graph.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `MULE_MONITORING_ENABLED` | `docker-compose.yml`, `backend/app/api/v1/accounts_transactions.py`, `backend/app/api/v1/monitoring.py` (+8) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `MULE_MONITORING_POLICY_ENABLED` | `backend/app/core/config.py`, `backend/app/services/mule_monitoring.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `EVENT_OUTBOX_MONITORING_ENABLED` | `backend/app/core/config.py`, `backend/app/events/lifecycle.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `MULE_MONITORING_LEASE_SECONDS` | `backend/app/core/config.py`, `backend/app/services/mule_monitoring.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `MULE_MONITORING_RISK_SUSPICIOUS` | `backend/app/core/config.py`, `backend/app/services/mule_monitoring.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `MULE_MONITORING_RISK_HIGH` | `backend/app/core/config.py`, `backend/app/services/mule_monitoring.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `MULE_MONITORING_WINDOW_DAYS` | `backend/app/core/config.py`, `backend/app/services/mule_monitoring.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CLICKHOUSE_ENABLED` | `docker-compose.yml`, `backend/app/api/v1/system_health.py`, `backend/app/core/config.py` (+9) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CLICKHOUSE_READS_ENABLED` | `docker-compose.yml`, `backend/app/api/v1/system_health.py`, `backend/app/core/config.py` (+5) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CLICKHOUSE_URL` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/clickhouse_analytics.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CLICKHOUSE_DATABASE` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/clickhouse_analytics.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CLICKHOUSE_USER` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/clickhouse_analytics.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CLICKHOUSE_PASSWORD` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/clickhouse_analytics.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CLICKHOUSE_TIMEOUT_SECONDS` | `backend/app/core/config.py`, `backend/app/services/clickhouse_analytics.py`, `scripts/verify_v3_live_failures.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `UNIFIED_INGESTION_ENABLED` | `docker-compose.yml`, `backend/app/api/v1/ingestion.py`, `backend/app/api/v1/simulator.py` (+8) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `UNIFIED_INGESTION_MAX_BATCH` | `backend/app/core/config.py`, `backend/app/services/unified_ingestion.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `SERVICE_INGEST_RATE_LIMIT_PER_MINUTE` | `backend/app/core/config.py`, `backend/app/core/service_dependencies.py`, `backend/app/services/unified_ingestion.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `SERVICE_CLIENT_DEFAULT_TTL_DAYS` | `backend/app/core/config.py`, `backend/app/services/service_auth.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `SIMULATOR_ENABLED` | `docker-compose.yml`, `backend/app/api/v1/simulator.py`, `backend/app/core/config.py` (+5) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `SIMULATOR_MAX_BATCH_PER_TICK` | `backend/app/core/config.py`, `backend/app/services/simulator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `SIMULATOR_DEFAULT_TPS` | `backend/app/core/config.py`, `backend/app/services/simulator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `SIMULATOR_MAX_TOTAL_EVENTS` | `backend/app/core/config.py`, `backend/app/services/simulator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `SIMULATOR_TICK_INTERVAL_SECONDS` | `backend/app/core/config.py`, `backend/app/services/simulator.py`, `backend/app/worker/celery_app.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CONTINUOUS_ML_ENABLED` | `docker-compose.yml`, `backend/app/api/v1/accounts_transactions.py`, `backend/app/core/config.py` (+7) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CONTINUOUS_ML_DATASET` | `backend/app/core/config.py`, `backend/app/services/continuous_ml.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CONTINUOUS_ML_ALERT_ENABLED` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/continuous_ml.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CONTINUOUS_ML_ALERT_THRESHOLD` | `backend/app/core/config.py`, `backend/app/services/continuous_ml.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CONTINUOUS_ML_DEEP_ENABLED` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/continuous_ml.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CONTINUOUS_ML_DEEP_THRESHOLD` | `backend/app/core/config.py`, `backend/app/services/continuous_ml.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `LIVE_MONITORING_ENABLED` | `docker-compose.yml`, `backend/app/api/v1/live_monitoring.py`, `backend/app/core/config.py` (+5) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `LIVE_MONITORING_POLL_SECONDS` | `backend/app/api/v1/live_monitoring.py`, `backend/app/core/config.py`, `backend/app/services/live_monitoring.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `LIVE_MONITORING_SSE_SECONDS` | `backend/app/api/v1/live_monitoring.py`, `backend/app/core/config.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `LIVE_MONITORING_MAX_EVENTS` | `backend/app/core/config.py`, `backend/app/services/live_monitoring.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_ENABLED` | `docker-compose.yml`, `backend/app/api/v1/system_health.py`, `backend/app/core/config.py` (+9) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_BOOTSTRAP_SERVERS` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/kafka_consumer.py` (+2) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_TOPIC_EVENTS` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/kafka_consumer.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CLIENT_ID` | `backend/app/core/config.py`, `backend/app/services/kafka_consumer.py`, `backend/app/services/kafka_transport.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_PUBLISH_TIMEOUT_SECONDS` | `backend/app/core/config.py`, `backend/app/services/kafka_consumer.py`, `backend/app/services/kafka_transport.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_ENABLED` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/kafka_consumer.py` (+5) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_GROUP_ID` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/kafka_consumer.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_TOPIC` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/kafka_consumer.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_DEAD_LETTER_SUFFIX` | `backend/app/core/config.py`, `backend/app/services/kafka_consumer.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_MAX_ATTEMPTS` | `backend/app/core/config.py`, `backend/app/services/kafka_consumer.py`, `scripts/verify_recovery_drills_v3.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_RETRY_BACKOFF_SECONDS` | `backend/app/core/config.py`, `backend/app/services/kafka_consumer.py`, `scripts/verify_recovery_drills_v3.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_POLL_TIMEOUT_MS` | `backend/app/core/config.py`, `backend/app/services/kafka_consumer.py`, `scripts/verify_recovery_drills_v3.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_MAX_MESSAGES` | `backend/app/core/config.py`, `backend/app/services/kafka_consumer.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_AUTO_OFFSET_RESET` | `backend/app/core/config.py`, `backend/app/services/kafka_consumer.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_ORG_ID` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/kafka_consumer.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_HOST` | `docker-compose.yml`, `backend/app/core/config.py`, `scripts/verify_redis_persistence.py` | Core | Core | Compose or code default; omitted from samples |
| `REDIS_PORT` | `docker-compose.yml`, `backend/app/core/config.py`, `scripts/verify_redis_persistence.py` | Core | Core | Compose or code default; omitted from samples |
| `REDIS_PASSWORD` | `backend/app/core/config.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `REDIS_DB` | `backend/app/core/config.py`, `backend/app/core/rate_limit.py`, `backend/app/services/feature_store.py` (+1) | Optional feature | Optional | Keep code default or profile-specific override |
| `REDIS_CELERY_DB` | `backend/app/core/config.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `CELERY_BROKER_URL` | `backend/app/core/config.py` | Core | Recommended | Compose or code default; omitted from samples |
| `CELERY_RESULT_BACKEND` | `backend/app/core/config.py` | Core | Recommended | Compose or code default; omitted from samples |
| `LLM_PROVIDER` | `docker-compose.yml`, `backend/app/api/v1/system_health.py`, `backend/app/core/config.py` (+4) | Optional feature | Optional | Keep code default or profile-specific override |
| `LLM_MODEL` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/ml_case_service.py` (+1) | Optional feature | Optional | Keep code default or profile-specific override |
| `OLLAMA_BASE_URL` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/ml_case_service.py` (+1) | Optional feature | Optional | Keep code default or profile-specific override |
| `OLLAMA_GENERATION_TIMEOUT_SECONDS` | `backend/app/core/config.py`, `backend/app/services/ml_case_service.py`, `ml/fusion.py` (+1) | Optional feature | Optional | Keep code default or profile-specific override |
| `MAX_UPLOAD_SIZE_MB` | `backend/app/core/config.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `UPLOAD_DIR` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/ingestion_jobs.py` | Core | Core | Compose or code default; omitted from samples |
| `ALLOWED_ORIGINS` | `docker-compose.yml`, `backend/app/main.py`, `backend/app/core/config.py` (+2) | Core | Core | Keep in trimmed sample |
| `ALLOWED_ORIGIN_REGEX` | `docker-compose.yml`, `backend/app/main.py`, `backend/app/core/config.py` | Core | Recommended | Compose or code default; omitted from samples |
| `NEXT_PUBLIC_API_URL` | `docker-compose.yml`, `frontend/src/lib/api.ts`, `docker/web/Dockerfile` (+2) | Core | Core | Keep in trimmed sample |
| `NEXT_PUBLIC_DEMO_MODE` | `docker-compose.yml`, `frontend/playwright.config.ts`, `frontend/src/proxy.ts` (+7) | Core | Core | Keep in trimmed sample |
| `XRPL_NETWORK` | `backend/app/core/config.py`, `backend/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_MODE` | `backend/app/core/config.py`, `backend/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_RPC_URL` | `backend/app/core/config.py`, `backend/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_WS_URL` | `backend/app/core/config.py`, `backend/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_WATCH_ACCOUNTS` | `backend/app/api/v1/xrpl.py`, `backend/app/core/config.py`, `backend/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_POLL_INTERVAL_SECONDS` | `backend/app/core/config.py`, `backend/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_CURRENCY_MODE` | `backend/app/core/config.py`, `backend/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_REFERENCE_CURRENCY` | `backend/app/core/config.py`, `backend/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_CONVERSION_RATES_JSON` | `backend/app/core/config.py`, `backend/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_ACCOUNT_COUNTRY_MAP_JSON` | `backend/app/core/config.py`, `backend/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_ALERT_RISK_THRESHOLD` | `backend/app/core/config.py`, `backend/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_CASE_RISK_THRESHOLD` | `backend/app/core/config.py`, `backend/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_CONTINUOUS_EVENTS_ENABLED` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/ingestion.py` (+2) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_RECONNECT_BASE_SECONDS` | `backend/app/core/config.py`, `backend/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_RECONNECT_MAX_SECONDS` | `backend/app/core/config.py`, `backend/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `ENABLE_LIVE_GNN` | `backend/app/core/config.py`, `backend/app/services/pipeline_orchestrator.py`, `backend/app/worker/tasks.py` (+3) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `GNN_TIMEOUT_MS` | `backend/app/core/config.py`, `backend/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `GNN_SUBGRAPH_LOOKBACK_DAYS` | `backend/app/core/config.py`, `backend/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `GNN_SUBGRAPH_HOPS` | `backend/app/core/config.py`, `backend/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `GNN_SUBGRAPH_MAX_NODES` | `backend/app/core/config.py`, `backend/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `GNN_FUSION_WEIGHT` | `backend/app/core/config.py`, `backend/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `ENABLE_JA3_SIGNAL` | `backend/app/core/config.py`, `backend/app/core/ja3.py`, `backend/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `JA3_TRUSTED_PROXIES` | `backend/app/core/config.py`, `backend/app/core/ja3.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `JA3_PROXY_SHARED_SECRET` | `backend/app/core/config.py`, `backend/app/core/ja3.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `JA3_SHARED_WINDOW_SECONDS` | `backend/app/core/config.py`, `backend/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `JA3_SHARED_MIN_ACCOUNTS` | `backend/app/core/config.py`, `backend/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `JA3_ROTATION_WINDOW_SECONDS` | `backend/app/core/config.py`, `backend/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `JA3_ROTATION_MIN_DISTINCT` | `backend/app/core/config.py`, `backend/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `JA3_CONFIG_PATH` | `backend/app/core/config.py`, `backend/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `ML_SERVICE_URL` | `docker-compose.yml`, `backend/app/core/config.py`, `backend/app/services/ml_client.py` | Core | Core | Compose or code default; omitted from samples |
| `ML_SERVICE_TIMEOUT_SECONDS` | `backend/app/core/config.py`, `backend/app/services/ml_client.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `ML_SCORE_RATE_LIMIT_PER_MINUTE` | `backend/app/api/v1/ml_live.py`, `backend/app/core/config.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `KAGGLE_USERNAME` | `scripts/download_data.py` | Optional (data download) | Optional | Keep code default or profile-specific override |
| `KAGGLE_KEY` | `scripts/download_data.py` | Optional (data download) | Optional | Keep code default or profile-specific override |
| `KAGGLE_API_TOKEN` | `scripts/download_data.py` | Optional (data download) | Optional | Keep code default or profile-specific override |

### Trimmed `.env.example`

The split env examples keep only deployment essentials and leave local overrides and feature-flag families out of the sample, with code defaults unchanged.

- **Backend application identity and security (`backend/.env.example`):** `ENVIRONMENT`, `DEBUG`, `SECRET_KEY`, `AEGIS_PII_MASK_SALT`, `ALLOWED_ORIGINS`.
- **Backend datastore (`backend/.env.example`):** `DATABASE_URL` set to the Supabase PostgreSQL placeholder (session pooler or direct connection with `ssl=require`).
- **Frontend console (`frontend/.env.example`):** `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_DEMO_MODE`.
- **Supplied by Compose or code defaults:** `REDIS_HOST`, `REDIS_PORT`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `UPLOAD_DIR`, `ML_SERVICE_URL`, `ALLOWED_ORIGIN_REGEX`, `AUDIT_ANCHOR_PATH`, `EXECUTION_BACKEND`, and optional local PostgreSQL credentials `DB_USER`, `DB_PASSWORD`, `DB_NAME`.
- **Optional capability groups (documented here, omitted from the default sample):** XRPL, outbox/event plane, Redis online features, Neo4j, ClickHouse, Kafka, mule monitoring, simulator, continuous ML, live monitoring, GNN, JA3, unified ingestion, Timescale overrides, Kaggle download credentials and tuning knobs. All have safe defaults in `Settings` or the relevant module.

Net effect: the sample shrank from 141 variables to 8 deployment variables; the remaining variables stay available as environment-specific overrides without cluttering the default configuration.
