# Architecture

AEGIS is a local-first fraud investigation stack with three cooperating services and optional distributed components.

## Services

| Service | Path | Default port | Role |
| :--- | :--- | :--- | :--- |
| Web console | `apps/web` | 3000 | Next.js analyst console: ingestion, alerts, graph, cases, scoring, models, audit |
| API gateway | `apps/api` | 8000 | FastAPI: authentication, tenant scoping, ingestion, outbox events, monitoring, cases, audit, ML proxy |
| Inference service | `src/api` | 8080 | FastAPI: model loading, single-record and batch scoring, replay samples, schema metadata, clusters |

SQLite is the default datastore, so the local profile runs without containers. Docker Compose can add PostgreSQL, Redis, Neo4j, ClickHouse, Redpanda/Kafka, monitoring and Ollama when those services are available.

## Data flow

1. Transactions arrive through CSV/JSON upload, the streaming ingestion endpoint, the simulator, or the multi-entity graph importer.
2. Accepted transactions are written once and emit an outbox event when event emission is enabled.
3. Outbox consumers persist monitoring evidence and can call the inference service for continuous scoring.
4. Flagged events above the configured threshold surface as analyst-review indicators.
5. Analysts inspect alerts, explore the tenant graph, run investigations, record decisions and verify the audit chain.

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

Shared feature signals, optional telemetry, balance-drain semantics, shared-IP/device correlation and scam/KYC behavioural signals live in `ml/signals.py`. The rest of `ml/` is consolidated into cohesive modules: `graph.py`, `fusion.py`, `temporal.py`, `evaluation.py`, `preprocessing.py`, `training.py` and `registry.py`. Model artifacts and metrics live under `ml/models/`, `models/` and `reports/`.
