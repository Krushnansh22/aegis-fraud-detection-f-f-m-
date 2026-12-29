# API overview

Interactive OpenAPI documentation is available at `http://127.0.0.1:8000/docs` while the gateway runs. Requests require a bearer access token except auth and health routes.

## Gateway (`/api/v1`)

### Ingestion and graph import

- `POST /ingestion/graph-import` — JSON bundle with `accounts`, `devices`, `beneficiaries` and `transfers` arrays.
- `POST /ingestion/graph-import/csv` — multipart CSV uploads named after the same entities.
- Import responses include entity counts, persisted transaction counts, precision/recall/false-alert-rate evaluated against supplied labels, a flagged-vs-legitimate comparison and sample account summaries.

### Graph

- `GET /graph/subgraph/{account_id}` — typed, timestamped, bounded two-hop subgraph. Query parameters: `limit`, `hops` (1–2), `since`, `until`.
- `GET /graph/subgraph/{account_id}/export` — same payload as `json`, `graphml` or `gexf`.

### ML

- `POST /ml/score` — single-record realtime or replay scoring across `baf`, `ieee_cis`, `paysim`, `ibm_aml` and `elliptic`. Realtime records with entity identifiers are enriched from prior persisted tenant transactions before scoring.
- `GET /ml/schema` — required fields and sample record for a dataset.
- `POST /ml/score-batch` — CSV batch scoring with schema validation.
- `GET /ml/models` — model registry and benchmark rows, including false-alert rate where report artifacts provide it.
- `GET /ml/alerts`, `GET /ml/clusters` — scored alerts and clusters; clusters merge cached artifacts with live tenant clusters derived from persisted high-risk accounts and flagged transactions.

Other routes cover accounts, transactions, alerts, cases, investigations, simulator runs, monitoring, audit and system health.

## Inference service (`src/api`)

- `GET /health`
- `POST /score`
- `POST /score-batch`
- `GET /replay-samples?dataset=...&limit=...`
- `GET /schema?dataset=...`
- `GET /clusters?limit=...`
