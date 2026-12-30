# API overview

Interactive OpenAPI documentation is available at `http://127.0.0.1:8000/docs` while the gateway runs. Requests require a bearer access token except auth and health routes.

## Gateway (`/api/v1`)

### Authentication and users

- `POST /auth/login`
- `POST /auth/refresh`
- `POST /auth/logout`
- `GET /auth/me`
- `GET /auth/users`
- `POST /auth/users`
- `PATCH /auth/users/{user_id}/role`
- `PATCH /auth/users/{user_id}/status`

### Accounts and transactions

- `GET /accounts` — paginated account summaries ordered by composite risk. Query parameters: `page`, `page_size`, `risk_level`, `classification`, `search`, `new_account_only` and `kyc_status` (`review`/`pending` matches review states). Each item includes persisted onboarding fields, `kyc_review_required`, `onboarding_risk_score`, `scam_score`, scam flag fields and explainable `risk_drivers` / `scam_reason_codes`.
- `GET /accounts/{account_id}` — full account risk detail with the same onboarding and scam-signal fields.
- `GET /accounts/{account_id}/risk-history` — tenant-scoped investigation, alert, transaction and monitoring history with onboarding metadata on the account.
- `GET /transactions` — paginated transaction list with tenant filters.
- `GET /upload/sample` — sample CSV template for transaction uploads.
- `POST /upload/validate` — validate headers and preview an upload without persisting it.
- `POST /upload` — upload and ingest transactions synchronously or as a background job.
- `GET /upload/jobs/{job_id}` — progress and results for a background upload job.

### Analytics, alerts and graph

- `GET /analytics/overview` — tenant totals plus onboarding summaries: `new_accounts`, `high_risk_new_accounts`, `kyc_pending_accounts`, `scam_signal_accounts`, `reason_counts` and `onboarding_reason_counts`.
- `GET /analytics/events/daily`
- `GET /analytics/scores/summary`
- `GET /analytics/alert-funnel`
- `GET /analytics/transactions/throughput`
- `GET /analytics/transactions/volume`
- `GET /analytics/risk-distribution`
- `GET /analytics/alerts/trends`
- `GET /analytics/investigations/summary`
- `GET /analytics/projection-health`
- `GET /alerts` — tenant-scoped alert list.
- `PATCH /alerts/{alert_id}` — update alert status, assignment or disposition.
- `GET /graph/subgraph/{account_id}` — typed, timestamped, bounded two-hop subgraph. Query parameters: `limit`, `hops` (1–2), `since`, `until`.
- `GET /graph/subgraph/{account_id}/export` — same payload as `json`, `graphml` or `gexf`.

### Ingestion and streaming

- `POST /ingestion/graph-import` — JSON bundle with `accounts`, `devices`, `beneficiaries` and `transfers` arrays. Accounts and transfers may include `account_age_days`, `kyc_status` and `is_new_account`.
- `POST /ingestion/graph-import/csv` — multipart CSV uploads named after the same entities.
- Import responses include entity counts, persisted transaction counts, precision/recall/false-alert-rate evaluated against supplied labels, a flagged-vs-legitimate comparison and sample account summaries. Summaries include onboarding metadata and reason codes (`NEW_ACCOUNT`, `KYC_REVIEW_PENDING`, `RAPID_PASSTHROUGH`, `FAN_OUT`, `FAN_IN`, `SHARED_DEVICE`, `SHARED_BENEFICIARY`).
- `POST /stream/transactions` — streaming simulator transaction ingestion.
- `POST /ingest/events` — unified single-event ingestion.
- `POST /ingest/batch` — unified batch ingestion.
- `GET /ingest/status` — event outbox and consumer status.
- `GET /ingest/dead-letters` — failed event entries awaiting replay.

### Cases and investigations

- `GET /cases`
- `GET /cases/investigations`
- `GET /cases/{case_id}`
- `PATCH /cases/{case_id}`
- `POST /cases/{case_id}/briefing`
- `POST /cases/{case_id}/investigate/{account_id}`
- `GET /cases/investigations/{job_id}`
- `POST /cases/investigations/{job_id}/cancel`
- `GET /cases/{case_id}/investigate/{account_id}`
- `POST /cases/{case_id}/feedback`
- `POST /cases/{case_id}/what-if`
- `GET /cases/{case_id}/timeline`

### Monitoring and live activity

- `GET /monitoring/status`
- `GET /monitoring/entities`
- `GET /monitoring/evidence/recent`
- `GET /monitoring/entities/{entity_type}/{entity_id}`
- `POST /monitoring/entities/{entity_type}/{entity_id}/evidence`
- `POST /monitoring/entities/{entity_type}/{entity_id}/transition`
- `POST /monitoring/entities/{entity_type}/{entity_id}/assess`
- `POST /monitoring/entities/{entity_type}/{entity_id}/link-case`
- `GET /live/snapshot`
- `GET /live/entities/{entity_id}/timeline`
- `GET /live/stream`

### ML

- `POST /ml/score` — single-record realtime or replay scoring across `baf`, `ieee_cis`, `paysim`, `ibm_aml` and `elliptic`. Realtime records with entity identifiers are enriched from prior persisted tenant transactions before scoring.
- `GET /ml/replay-samples` — replay sample rows for a dataset.
- `GET /ml/models` — model registry and benchmark rows from `reports/model_comparison.csv`, enriched from `reports/*_metrics.json` with precision, recall, F1, PR-AUC, ROC-AUC and false-alert rate (FPR) where report artifacts provide them.
- `GET /ml/alerts` — scored ML alerts.
- `POST /ml/alerts/{event_id}/case` — open a case from a scored alert.
- `GET /ml/clusters` — clusters merge cached artifacts with live tenant clusters derived from persisted high-risk accounts and flagged transactions.
- `POST /ml/clusters/{cluster_id}/case` — open a case from a cluster.
- `GET /ml/schema` — required fields and sample record for a dataset.
- `POST /ml/score-batch` — CSV batch scoring with schema validation.
- `GET /ml/continuous/status` — continuous ML loop status.
- `GET /ml/continuous/decisions` — recent continuous ML decisions.

### Simulator, service clients, XRPL and audit

- `GET /simulator/status`
- `POST /simulator/runs`
- `GET /simulator/runs`
- `GET /simulator/runs/{run_id}`
- `POST /simulator/runs/{run_id}/tick`
- `POST /simulator/runs/{run_id}/pause`
- `POST /simulator/runs/{run_id}/resume`
- `POST /simulator/runs/{run_id}/stop`
- `POST /simulator/runs/{run_id}/controls`
- `GET /service-clients`
- `POST /service-clients`
- `POST /service-clients/{client_id}/rotate`
- `POST /service-clients/{client_id}/revoke`
- `POST /xrpl/start`
- `POST /xrpl/stop`
- `GET /xrpl/status`
- `GET /audit/events`
- `GET /audit/verify`
- `GET /audit/checkpoints`
- `POST /audit/checkpoints`
- `GET /audit/export`

### System health and model registry

- `GET /system/pipeline-health`
- `GET /system/feature-store/entities/{entity_id}`
- `GET /models`
- `POST /models/{model_key}/approve`
- `POST /models/{model_key}/activate`
- `POST /models/{model_key}/rollback`
- `GET /models/drift`

## Service endpoints

- `GET /health` — gateway liveness and readiness summary.
- `GET /health/live` — gateway process liveness.
- `GET /health/startup` — startup progress.
- `GET /health/ready` — dependency readiness.
- `GET /metrics` — Prometheus metrics.
- `GET /favicon.ico` — console favicon.

## Inference service (`src/api`)

- `GET /health`
- `POST /score`
- `POST /score-batch`
- `GET /replay-samples?dataset=...&limit=...`
- `GET /schema?dataset=...`
- `GET /clusters?limit=...`
