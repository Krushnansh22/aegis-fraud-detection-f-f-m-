# Operations

## Environment

The inference service, gateway, workers and ML scripts share one pinned `requirements.txt`.

| Component | Runtime | Dependencies |
| :--- | :--- | :--- |
| ML pipeline, gateway (`apps/api`, `:8000`), workers and inference (`src/api`, `:8080`) | Python 3.12 | `requirements.txt` |
| Console (`apps/web`, `:3000`) | Node.js 22 | `apps/web/package.json` |

Environment variables are documented in `.env.example`; do not change them casually in shared environments.

## Local setup

```powershell
uv venv env --python 3.12
uv pip install --index-strategy unsafe-best-match --python env\Scripts\python.exe -r requirements.txt
Copy-Item apps\web\.env.example apps\web\.env.local
.\env\Scripts\python.exe scripts\migrate_database.py
.\env\Scripts\python.exe scripts\create_user.py --email admin@aegis.local --full-name "Lead Investigator" --org "Financial Intelligence Unit" --role ADMIN
.\scripts\dev.ps1
```

Manual start:

```powershell
.\env\Scripts\python.exe -m uvicorn src.api.app:app --host 127.0.0.1 --port 8080
# from apps/api
..\..\env\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# from apps/web
npm install
npm run dev
```

The gateway requires the inference service for scoring, schema and batch routes; if it is offline those routes return `503`, while `/api/v1/ml/clusters` falls back to live tenant clusters.

## Data and training

Raw datasets are expected under `data/raw/<dataset>/`. Only small sample CSVs are included in this repository. Training expects the complete datasets and writes artifacts under `models/<dataset>/` and reports under `reports/`.

```powershell
python -m src.train --dataset elliptic --model all --config configs/elliptic.yaml
```

Supported datasets are `baf`, `ieee_cis`, `paysim`, `ibm_aml` and `elliptic`.

## Optional distributed profile

`docker-compose.yml` defines the base stack (PostgreSQL/pgvector, Redis, API, worker/beat, web) and profiles for graph (Neo4j), analytics (ClickHouse), streaming (Redpanda), observability (Prometheus) and AI (Ollama). These services are optional and are not required for the SQLite local profile.

## Tests

```powershell
# Python contract and security suite
.\env\Scripts\python.exe -m pytest -q --tb=short tests

# Frontend
cd apps\web
npx tsc --noEmit
npm run lint
npm test -- --run
```

## Data handling

Uploaded data is tenant-scoped. Demo mode serves synthetic fixtures only when `NEXT_PUBLIC_DEMO_MODE=true`; it is labelled in the UI. Never commit `.env` files, credentials, keys or large raw datasets.

## Environment audit and consolidation plan

Every variable originally present in `.env.example` was traced through `apps/api`, `ml`, `src`, `scripts`, `docker-compose.yml`, the Dockerfiles and the workflows. The table records where it is read and whether it is needed by the local development profile or a production deployment. `.env.example` now contains only the core variables; no runtime values were changed and optional settings keep their code defaults.

Legend: **Core** = required or strongly recommended for the named profile, **Optional** = feature-flagged or defaulted capability, **Compose** = used by the container profile, **Unused** = not read by application code.

| Variable | Referenced in | Production | Development | Consolidation |
| :--- | :--- | :--- | :--- | :--- |
| `ENVIRONMENT` | `docker-compose.yml`, `apps/api/app/main.py`, `apps/api/app/core/config.py` (+5) | Core | Core | Keep in trimmed sample |
| `DEBUG` | `docker-compose.yml`, `apps/api/app/core/config.py`, `scripts/verify_compose_stack.py` (+2) | Core | Core | Keep in trimmed sample |
| `SECRET_KEY` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/core/security.py` (+6) | Core | Core | Keep in trimmed sample |
| `AEGIS_PII_MASK_SALT` | `docker-compose.yml`, `ml/signals.py`, `scripts/verify_database_integrity_v3.py` (+1) | Core | Recommended | Keep in trimmed sample |
| `ALGORITHM` | `apps/api/app/core/config.py`, `apps/api/app/core/security.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `apps/api/app/core/config.py`, `apps/api/app/core/security.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `apps/api/app/core/config.py`, `apps/api/app/core/security.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `DATABASE_URL` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/db/database.py` (+7) | Core | Core | Keep in trimmed sample |
| `DB_USER` | `docker-compose.yml`, `scripts/verify_compose_stack.py`, `scripts/verify_endurance_reliability.py` | Core | Recommended | Keep in trimmed sample |
| `DB_PASSWORD` | `docker-compose.yml`, `scripts/verify_compose_stack.py`, `scripts/verify_endurance_reliability.py` | Core | Recommended | Keep in trimmed sample |
| `DB_HOST` | not referenced in application code | Unused | Unused | Drop from sample (unused) |
| `DB_PORT` | not referenced in application code | Unused | Unused | Drop from sample (unused) |
| `DB_NAME` | `docker-compose.yml`, `scripts/verify_compose_stack.py`, `scripts/verify_endurance_reliability.py` | Core | Recommended | Keep in trimmed sample |
| `INGESTION_BATCH_SIZE` | `apps/api/app/core/config.py`, `apps/api/app/events/policy.py`, `apps/api/app/services/ingestion_pipeline.py` (+1) | Optional feature | Optional | Keep code default or profile-specific override |
| `MAX_INGEST_ROWS` | `apps/api/app/core/config.py`, `apps/api/app/services/ingestion_pipeline.py`, `apps/api/app/services/xrpl_ingestor.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `ANALYSIS_BATCH_SIZE` | `apps/api/app/core/config.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `MAX_ANALYZED_ACCOUNTS` | `apps/api/app/core/config.py`, `apps/api/app/services/ingestion_pipeline.py`, `apps/api/app/services/xrpl_ingestor.py` (+1) | Optional feature | Optional | Keep code default or profile-specific override |
| `LOGIN_RATE_LIMIT_ATTEMPTS` | `apps/api/app/api/v1/auth.py`, `apps/api/app/core/config.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `LOGIN_RATE_LIMIT_WINDOW_SECONDS` | `apps/api/app/api/v1/auth.py`, `apps/api/app/core/config.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `AEGIS_ENABLE_TRANSFORMER_FUSION` | `ml/temporal.py`, `scripts/train_transformer.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `TIMESCALE_ENABLED` | `apps/api/app/core/config.py`, `apps/api/app/services/timescale.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `TIMESCALE_READS_ENABLED` | `apps/api/app/core/config.py`, `apps/api/app/services/timescale.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `TIMESCALE_BACKFILL_CHUNK_SIZE` | `apps/api/app/core/config.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `EVENT_OUTBOX_TRANSACTION_ENABLED` | `docker-compose.yml`, `apps/api/app/api/v1/system_health.py`, `apps/api/app/core/config.py` (+2) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_FEATURES_ENABLED` | `docker-compose.yml`, `apps/api/app/api/v1/system_health.py`, `apps/api/app/core/config.py` (+9) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_FEATURES_READS_ENABLED` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/feature_store.py` (+4) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_FEATURE_TTL_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/feature_store.py`, `scripts/verify_redis_persistence.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_FEATURE_STALE_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/feature_store.py`, `scripts/verify_redis_persistence.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_FEATURE_IDEMPOTENCY_TTL_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/feature_store.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_FEATURE_KEY_PREFIX` | `apps/api/app/core/config.py`, `apps/api/app/services/feature_store.py`, `scripts/verify_redis_persistence.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_FEATURE_SOCKET_TIMEOUT_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/feature_store.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_FEATURE_SCAN_LIMIT` | `apps/api/app/core/config.py`, `apps/api/app/services/feature_store.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_URI` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/neo4j_graph.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_USER` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/neo4j_graph.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_PASSWORD` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/neo4j_graph.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_DATABASE` | `apps/api/app/core/config.py`, `apps/api/app/services/neo4j_graph.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_PROJECTION_ENABLED` | `docker-compose.yml`, `apps/api/app/api/v1/system_health.py`, `apps/api/app/core/config.py` (+8) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_GRAPH_READS_ENABLED` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/neo4j_graph.py` (+2) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_CONNECTION_TIMEOUT_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/neo4j_graph.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_QUERY_TIMEOUT_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/neo4j_graph.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `NEO4J_PROJECTION_LAG_WARN_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/neo4j_graph.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `MULE_MONITORING_ENABLED` | `docker-compose.yml`, `apps/api/app/api/v1/accounts_transactions.py`, `apps/api/app/api/v1/monitoring.py` (+8) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `MULE_MONITORING_POLICY_ENABLED` | `apps/api/app/core/config.py`, `apps/api/app/services/mule_monitoring.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `EVENT_OUTBOX_MONITORING_ENABLED` | `apps/api/app/core/config.py`, `apps/api/app/events/lifecycle.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `MULE_MONITORING_LEASE_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/mule_monitoring.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `MULE_MONITORING_RISK_SUSPICIOUS` | `apps/api/app/core/config.py`, `apps/api/app/services/mule_monitoring.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `MULE_MONITORING_RISK_HIGH` | `apps/api/app/core/config.py`, `apps/api/app/services/mule_monitoring.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `MULE_MONITORING_WINDOW_DAYS` | `apps/api/app/core/config.py`, `apps/api/app/services/mule_monitoring.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CLICKHOUSE_ENABLED` | `docker-compose.yml`, `apps/api/app/api/v1/system_health.py`, `apps/api/app/core/config.py` (+9) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CLICKHOUSE_READS_ENABLED` | `docker-compose.yml`, `apps/api/app/api/v1/system_health.py`, `apps/api/app/core/config.py` (+5) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CLICKHOUSE_URL` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/clickhouse_analytics.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CLICKHOUSE_DATABASE` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/clickhouse_analytics.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CLICKHOUSE_USER` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/clickhouse_analytics.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CLICKHOUSE_PASSWORD` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/clickhouse_analytics.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CLICKHOUSE_TIMEOUT_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/clickhouse_analytics.py`, `scripts/verify_v3_live_failures.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `UNIFIED_INGESTION_ENABLED` | `docker-compose.yml`, `apps/api/app/api/v1/ingestion.py`, `apps/api/app/api/v1/simulator.py` (+8) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `UNIFIED_INGESTION_MAX_BATCH` | `apps/api/app/core/config.py`, `apps/api/app/services/unified_ingestion.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `SERVICE_INGEST_RATE_LIMIT_PER_MINUTE` | `apps/api/app/core/config.py`, `apps/api/app/core/service_dependencies.py`, `apps/api/app/services/unified_ingestion.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `SERVICE_CLIENT_DEFAULT_TTL_DAYS` | `apps/api/app/core/config.py`, `apps/api/app/services/service_auth.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `SIMULATOR_ENABLED` | `docker-compose.yml`, `apps/api/app/api/v1/simulator.py`, `apps/api/app/core/config.py` (+5) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `SIMULATOR_MAX_BATCH_PER_TICK` | `apps/api/app/core/config.py`, `apps/api/app/services/simulator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `SIMULATOR_DEFAULT_TPS` | `apps/api/app/core/config.py`, `apps/api/app/services/simulator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `SIMULATOR_MAX_TOTAL_EVENTS` | `apps/api/app/core/config.py`, `apps/api/app/services/simulator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `SIMULATOR_TICK_INTERVAL_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/simulator.py`, `apps/api/app/worker/celery_app.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CONTINUOUS_ML_ENABLED` | `docker-compose.yml`, `apps/api/app/api/v1/accounts_transactions.py`, `apps/api/app/core/config.py` (+7) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CONTINUOUS_ML_DATASET` | `apps/api/app/core/config.py`, `apps/api/app/services/continuous_ml.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CONTINUOUS_ML_ALERT_ENABLED` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/continuous_ml.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CONTINUOUS_ML_ALERT_THRESHOLD` | `apps/api/app/core/config.py`, `apps/api/app/services/continuous_ml.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CONTINUOUS_ML_DEEP_ENABLED` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/continuous_ml.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `CONTINUOUS_ML_DEEP_THRESHOLD` | `apps/api/app/core/config.py`, `apps/api/app/services/continuous_ml.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `LIVE_MONITORING_ENABLED` | `docker-compose.yml`, `apps/api/app/api/v1/live_monitoring.py`, `apps/api/app/core/config.py` (+5) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `LIVE_MONITORING_POLL_SECONDS` | `apps/api/app/api/v1/live_monitoring.py`, `apps/api/app/core/config.py`, `apps/api/app/services/live_monitoring.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `LIVE_MONITORING_SSE_SECONDS` | `apps/api/app/api/v1/live_monitoring.py`, `apps/api/app/core/config.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `LIVE_MONITORING_MAX_EVENTS` | `apps/api/app/core/config.py`, `apps/api/app/services/live_monitoring.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_ENABLED` | `docker-compose.yml`, `apps/api/app/api/v1/system_health.py`, `apps/api/app/core/config.py` (+9) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_BOOTSTRAP_SERVERS` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/kafka_consumer.py` (+2) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_TOPIC_EVENTS` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/kafka_consumer.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CLIENT_ID` | `apps/api/app/core/config.py`, `apps/api/app/services/kafka_consumer.py`, `apps/api/app/services/kafka_transport.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_PUBLISH_TIMEOUT_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/kafka_consumer.py`, `apps/api/app/services/kafka_transport.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_ENABLED` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/kafka_consumer.py` (+5) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_GROUP_ID` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/kafka_consumer.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_TOPIC` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/kafka_consumer.py` (+1) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_DEAD_LETTER_SUFFIX` | `apps/api/app/core/config.py`, `apps/api/app/services/kafka_consumer.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_MAX_ATTEMPTS` | `apps/api/app/core/config.py`, `apps/api/app/services/kafka_consumer.py`, `scripts/verify_recovery_drills_v3.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_RETRY_BACKOFF_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/kafka_consumer.py`, `scripts/verify_recovery_drills_v3.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_POLL_TIMEOUT_MS` | `apps/api/app/core/config.py`, `apps/api/app/services/kafka_consumer.py`, `scripts/verify_recovery_drills_v3.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_MAX_MESSAGES` | `apps/api/app/core/config.py`, `apps/api/app/services/kafka_consumer.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_AUTO_OFFSET_RESET` | `apps/api/app/core/config.py`, `apps/api/app/services/kafka_consumer.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `KAFKA_CONSUMER_ORG_ID` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/kafka_consumer.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `REDIS_HOST` | `docker-compose.yml`, `apps/api/app/core/config.py`, `scripts/verify_redis_persistence.py` | Core | Core | Keep in trimmed sample |
| `REDIS_PORT` | `docker-compose.yml`, `apps/api/app/core/config.py`, `scripts/verify_redis_persistence.py` | Core | Core | Keep in trimmed sample |
| `REDIS_PASSWORD` | `apps/api/app/core/config.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `REDIS_DB` | `apps/api/app/core/config.py`, `apps/api/app/core/rate_limit.py`, `apps/api/app/services/feature_store.py` (+1) | Optional feature | Optional | Keep code default or profile-specific override |
| `REDIS_CELERY_DB` | `apps/api/app/core/config.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `CELERY_BROKER_URL` | `apps/api/app/core/config.py` | Core | Recommended | Keep in trimmed sample |
| `CELERY_RESULT_BACKEND` | `apps/api/app/core/config.py` | Core | Recommended | Keep in trimmed sample |
| `LLM_PROVIDER` | `docker-compose.yml`, `apps/api/app/api/v1/system_health.py`, `apps/api/app/core/config.py` (+4) | Optional feature | Optional | Keep code default or profile-specific override |
| `LLM_MODEL` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/ml_case_service.py` (+1) | Optional feature | Optional | Keep code default or profile-specific override |
| `OLLAMA_BASE_URL` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/ml_case_service.py` (+1) | Optional feature | Optional | Keep code default or profile-specific override |
| `OLLAMA_GENERATION_TIMEOUT_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/ml_case_service.py`, `ml/fusion.py` (+1) | Optional feature | Optional | Keep code default or profile-specific override |
| `MAX_UPLOAD_SIZE_MB` | `apps/api/app/core/config.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `UPLOAD_DIR` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/ingestion_jobs.py` | Core | Core | Keep in trimmed sample |
| `ALLOWED_ORIGINS` | `docker-compose.yml`, `apps/api/app/main.py`, `apps/api/app/core/config.py` (+2) | Core | Core | Keep in trimmed sample |
| `ALLOWED_ORIGIN_REGEX` | `docker-compose.yml`, `apps/api/app/main.py`, `apps/api/app/core/config.py` | Core | Recommended | Keep in trimmed sample |
| `NEXT_PUBLIC_API_URL` | `docker-compose.yml`, `apps/web/src/lib/api.ts`, `docker/web/Dockerfile` (+2) | Core | Core | Keep in trimmed sample |
| `NEXT_PUBLIC_DEMO_MODE` | `docker-compose.yml`, `apps/web/playwright.config.ts`, `apps/web/src/proxy.ts` (+7) | Core | Core | Keep in trimmed sample |
| `XRPL_NETWORK` | `apps/api/app/core/config.py`, `apps/api/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_MODE` | `apps/api/app/core/config.py`, `apps/api/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_RPC_URL` | `apps/api/app/core/config.py`, `apps/api/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_WS_URL` | `apps/api/app/core/config.py`, `apps/api/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_WATCH_ACCOUNTS` | `apps/api/app/api/v1/xrpl.py`, `apps/api/app/core/config.py`, `apps/api/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_POLL_INTERVAL_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_CURRENCY_MODE` | `apps/api/app/core/config.py`, `apps/api/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_REFERENCE_CURRENCY` | `apps/api/app/core/config.py`, `apps/api/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_CONVERSION_RATES_JSON` | `apps/api/app/core/config.py`, `apps/api/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_ACCOUNT_COUNTRY_MAP_JSON` | `apps/api/app/core/config.py`, `apps/api/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_ALERT_RISK_THRESHOLD` | `apps/api/app/core/config.py`, `apps/api/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_CASE_RISK_THRESHOLD` | `apps/api/app/core/config.py`, `apps/api/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_CONTINUOUS_EVENTS_ENABLED` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/ingestion.py` (+2) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_RECONNECT_BASE_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `XRPL_RECONNECT_MAX_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/xrpl_ingestor.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `ENABLE_LIVE_GNN` | `apps/api/app/core/config.py`, `apps/api/app/services/pipeline_orchestrator.py`, `apps/api/app/worker/tasks.py` (+3) | Optional feature | Optional | Move to optional feature profile; keep code default |
| `GNN_TIMEOUT_MS` | `apps/api/app/core/config.py`, `apps/api/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `GNN_SUBGRAPH_LOOKBACK_DAYS` | `apps/api/app/core/config.py`, `apps/api/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `GNN_SUBGRAPH_HOPS` | `apps/api/app/core/config.py`, `apps/api/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `GNN_SUBGRAPH_MAX_NODES` | `apps/api/app/core/config.py`, `apps/api/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `GNN_FUSION_WEIGHT` | `apps/api/app/core/config.py`, `apps/api/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `ENABLE_JA3_SIGNAL` | `apps/api/app/core/config.py`, `apps/api/app/core/ja3.py`, `apps/api/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `JA3_TRUSTED_PROXIES` | `apps/api/app/core/config.py`, `apps/api/app/core/ja3.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `JA3_PROXY_SHARED_SECRET` | `apps/api/app/core/config.py`, `apps/api/app/core/ja3.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `JA3_SHARED_WINDOW_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `JA3_SHARED_MIN_ACCOUNTS` | `apps/api/app/core/config.py`, `apps/api/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `JA3_ROTATION_WINDOW_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `JA3_ROTATION_MIN_DISTINCT` | `apps/api/app/core/config.py`, `apps/api/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `JA3_CONFIG_PATH` | `apps/api/app/core/config.py`, `apps/api/app/services/pipeline_orchestrator.py` | Optional feature | Optional | Move to optional feature profile; keep code default |
| `ML_SERVICE_URL` | `docker-compose.yml`, `apps/api/app/core/config.py`, `apps/api/app/services/ml_client.py` | Core | Core | Keep in trimmed sample |
| `ML_SERVICE_TIMEOUT_SECONDS` | `apps/api/app/core/config.py`, `apps/api/app/services/ml_client.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `ML_SCORE_RATE_LIMIT_PER_MINUTE` | `apps/api/app/api/v1/ml_live.py`, `apps/api/app/core/config.py` | Optional feature | Optional | Keep code default or profile-specific override |
| `KAGGLE_USERNAME` | `scripts/download_data.py` | Optional (data download) | Optional | Keep code default or profile-specific override |
| `KAGGLE_KEY` | `scripts/download_data.py` | Optional (data download) | Optional | Keep code default or profile-specific override |
| `KAGGLE_API_TOKEN` | `scripts/download_data.py` | Optional (data download) | Optional | Keep code default or profile-specific override |

### Trimmed `.env.example`

`.env.example` keeps a small core block and leaves the feature-flag families out of the default sample, with code defaults unchanged.

- **Application identity and security:** `ENVIRONMENT`, `DEBUG`, `SECRET_KEY`, `AEGIS_PII_MASK_SALT`, `ALLOWED_ORIGINS`, `ALLOWED_ORIGIN_REGEX`.
- **Datastore:** `DATABASE_URL` (SQLite default for development, PostgreSQL URL for production) plus the Compose-only `DB_USER`, `DB_PASSWORD`, `DB_NAME`.
- **Gateway and ML wiring:** `ML_SERVICE_URL`, `UPLOAD_DIR`, `REDIS_HOST`, `REDIS_PORT`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`. Compose injects `AUDIT_ANCHOR_PATH`, `UPLOAD_DIR` and `EXECUTION_BACKEND` for container services.
- **Console:** `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_DEMO_MODE`.
- **Optional capability groups (documented here, omitted from the default sample):** XRPL, outbox/event plane, Redis online features, Neo4j, ClickHouse, Kafka, mule monitoring, simulator, continuous ML, live monitoring, GNN, JA3, unified ingestion, Timescale overrides, Kaggle download credentials and tuning knobs. All have safe defaults in `Settings` or the relevant module.

Net effect: the sample shrank from 141 variables to 18 core variables; the remaining 123 stay available as deployment-specific overrides without cluttering the default configuration.
