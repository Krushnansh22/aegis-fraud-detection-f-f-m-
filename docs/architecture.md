# Architecture

AEGIS is a local-first fraud investigation stack with three cooperating services and optional distributed components.

## Services

| Service | Path | Default port | Role |
| :--- | :--- | :--- | :--- |
| Web console | `frontend` | 3000 | Next.js analyst console: ingestion, alerts, graph, cases, scoring, models, audit |
| API gateway | `backend` | 8000 | FastAPI: authentication, tenant scoping, ingestion, outbox events, monitoring, cases, audit, ML proxy |
| Inference service | `src/api` | 8080 | FastAPI: model loading, single-record and batch scoring, replay samples, schema metadata, clusters |

The repository is split into independent application folders: `frontend/` owns the Next.js console and its browser-safe `frontend/.env.local`, while `backend/` owns the FastAPI gateway, migrations, server secrets and its `backend/.env`. Shared ML inference (`src/api`), training code (`src/`, `ml/`, `scripts/`) and configuration (`config/`, `configs/`) live alongside them at the repository root.

SQLite is the default datastore, so the local profile runs without containers. For production, the Docker Compose stack in the repository root runs Caddy (TLS), the bundled PostgreSQL, Redis, the gateway, worker/beat, inference and the web console from a single root `.env`; `deploy/bootstrap.sh` provisions a server with one command. `DATABASE_URL` in that `.env` may instead point at an external PostgreSQL such as Supabase (session pooler or direct connection with `ssl=require`). Optional Neo4j, ClickHouse, Redpanda/Kafka, Prometheus and Ollama stay behind Compose profiles.

## Data flow

1. Transactions arrive through CSV/JSON upload, the streaming ingestion endpoint, the simulator, the multi-entity graph importer, or `scripts/seed_sample_graph.py`.
2. Accepted transactions are written once and emit an outbox event when event emission is enabled. Optional telemetry (`device_id`, `beneficiary_id`, `ip_address`, `ja3_hash`) and account onboarding metadata (`account_age_days`, `kyc_status`, `is_new_account`) are persisted on transactions and accounts.
3. Outbox consumers persist monitoring evidence and can call the inference service for continuous scoring.
4. Flagged events above the configured threshold surface as analyst-review indicators.
5. Analysts inspect alerts, explore the tenant graph, run investigations, record decisions and verify the audit chain.

## New-account fraud and KYC risk

Persisted onboarding metadata is merged with point-in-time behavioural signals from `ml/signals.py` by `backend/app/services/onboarding_risk.py`. `GET /api/v1/accounts`, `GET /api/v1/accounts/{account_id}` and `GET /api/v1/analytics/overview` expose `is_new_account`, `account_age_days`, `kyc_status`, `onboarding_risk_score`, `scam_score`, scam flag fields and explainable reason codes such as `NEW_ACCOUNT`, `KYC_REVIEW_PENDING`, `RAPID_CASHOUT`, `DORMANT_BURST`, `LURE_SPLIT`, `SUSPICIOUS_NARRATION` and `SUSPICIOUS_CHANNEL`. These are deterministic indicators for analyst triage, not a calibrated fraud probability. The dashboard and accounts page render the **New-Account Fraud & Onboarding Risk** panel and filter, with links to the two-hop graph, case workbench and graph-import comparison cards.

## Graph model

`GET /api/v1/graph/subgraph/{account_id}` returns a bounded two-hop view containing typed nodes and edges:

- Nodes: `account`, `device`, `beneficiary`, `ip`.
- Edges: `TRANSFERRED_TO` (with amount and timestamp), `USES_DEVICE`, `HAS_BENEFICIARY`, `USES_IP`.

The same view can be exported as JSON, GraphML or GEXF from the graph page or the export endpoint. A Neo4j projection is used when graph reads are explicitly enabled; otherwise the gateway queries SQL directly and reports the source.

## ML pipeline

| Dataset | Loader / config | Notes |
| :--- | :--- | :--- |
| BAF | `src/data_loaders/baf.py` | Account onboarding |
| IEEE-CIS | `src/data_loaders/ieee_cis.py` | Card transactions with history features |
| PaySim | `src/data_loaders/paysim.py` | Balance columns are dropped by the loader; `balance_free` config can omit balance-derived features |
| IBM AML | `src/data_loaders/ibm_aml.py` | Account transfers |
| Elliptic | `src/data_loaders/elliptic.py` | Bitcoin transaction graph with local and 1–2 hop neighbour aggregates, strict temporal split |

Shared feature signals, optional telemetry, balance-drain semantics, shared-IP/device correlation and scam/KYC behavioural signals live in `ml/signals.py`. The rest of `ml/` is consolidated into cohesive modules: `graph.py`, `fusion.py`, `temporal.py`, `evaluation.py`, `preprocessing.py`, `training.py` and `registry.py`. Model artifacts and metrics live under `ml/models/`, `models/` and `reports/`. Dataset download, training, artifact rebuild and evaluation commands are listed in [`command.md`](../command.md).

### Benchmark data sources and caveats

BAF, IEEE-CIS, PaySim, IBM AML and Elliptic are configured in `configs/datasets.yaml`, downloaded by `scripts/download_data.py` and verified by `scripts/verify_data.py`. Their sources and terms are listed in `docs/operations.md`. All five are archival or synthetic datasets rather than live Indian UPI records: labels, class prevalence, time spans and feature definitions differ, so cross-dataset benchmark rows are separate evaluations and should not be read as one leaderboard. Publicly reported RBI Annual Report and NCRP digital-payment fraud totals (for example, card/internet frauds of roughly ₹1,812 crore across about 29,000 cases in FY 2023-24 and NCRP digital-payment fraud reports of roughly ₹10,319 crore in FY 2022-23) are external context only and are not used as labels or evaluation values; verify the latest official publication before citing.
