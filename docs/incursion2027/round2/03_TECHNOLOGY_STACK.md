# 03 — Technology Stack (Round 2)

**As verified on:** 28 Dec 2026 · **Profile:** local SQLite demo profile (`docs/incursion2027/round2/demo/demo_env.ps1`) on the repository host.
**Rule for this table:** every row states exactly what was running for the Round 2 recording. Components that exist in the repository but were **not** run in this profile are listed separately as *disabled / not used* and are never counted as verified for Round 2.

---

## 1. Status legend

| Status | Meaning |
| :--- | :--- |
| **RUNNING (verified)** | Process was observed healthy and exercised during the Round 2 recording |
| **ENABLED (verified)** | Feature flag on and its effect observed in the recorded flow or API state |
| **DEGRADED (reported)** | Loads/answers but reports a degraded state in System Health / Model Registry — disclosed, not hidden |
| **INSTALLED, NOT RUN** | Present in the repo / dependency files, deliberately off in this profile |
| **BLOCKED BY ENVIRONMENT** | Cannot run on this host (no Docker / container runtime / RAM budget); not claimed |

## 2. Application & interface layer

| Component | Technology | Version evidence | Round 2 status | Notes |
| :--- | :--- | :--- | :--- | :--- |
| Analyst console | **Next.js** (App Router, standalone server), **React**, **TypeScript** | `next ^16.5.0` (runtime banner: Next.js 16.5.0), `react ^19.3.1`, `typescript ^5.6.3` | **RUNNING (verified)** | `apps/web/.next/standalone/server.js` on `127.0.0.1:3000`, prebuilt bundle |
| UI styling | **Tailwind CSS**, `tailwind-merge`, `clsx`, `lucide-react` | `tailwindcss ^3.4.13` | **RUNNING (verified)** | Light theme; accessible labels (`aria-label`) used by the recorder |
| Client data layer | **TanStack Query**, **axios** | `@tanstack/react-query ^5.59.0`, `axios ^1.7.7` | **RUNNING (verified)** | JWT access + refresh tokens in `localStorage` (`aegis_token`) |
| Charts | **Recharts**, **D3** | `recharts ^2.15.4`, `d3 ^7.9.0` | **RUNNING (verified)** | Dashboard bar/donut; Graph force-directed canvas (`/graph`) |
| Gateway API | **FastAPI** + **Uvicorn** (ASGI) | `fastapi==0.139.2`, `uvicorn[standard]==0.51.0` | **RUNNING (verified)** | `apps/api`, `python -m uvicorn app.main:app --port 8000` |
| ORM / migrations | **SQLAlchemy 2 async**, **Alembic**, `aiosqlite`, `asyncpg` | `sqlalchemy[asyncio]==2.0.51`, `alembic==1.18.5`, `aiosqlite==0.22.1` | **RUNNING (verified)** on SQLite; asyncpg/PostgreSQL **INSTALLED, NOT RUN** | `DATABASE_URL=sqlite+aiosqlite:///…/.runtime/round2_demo/aegis_demo.db` |
| Auth & validation | **PyJWT**, **bcrypt**, **cryptography**, **Pydantic v2** | `PyJWT==2.15.1`, `bcrypt==5.0.0`, `cryptography==50.0.1`, `pydantic==2.12.5` | **RUNNING (verified)** | OAuth2 password form login; RBAC (`ADMIN`, `ANALYST`, `VIEWER`) |
| HTTP client | **httpx** | `httpx==0.28.1` | **RUNNING (verified)** | Gateway → ML service `POST /score` |
| Observability | **structlog**, **prometheus-client** | `structlog==26.1.0`, `prometheus-client==0.26.0` | Installed | Structured logs redirected to `.runtime/round2_demo/logs/` |

## 3. Streaming, eventing & monitoring

| Component | Technology | Version evidence | Round 2 status | Notes |
| :--- | :--- | :--- | :--- | :--- |
| Transactional outbox | `event_outbox` / `event_processed` / `event_projection` / `event_dead_letter` tables | SQLAlchemy models `apps/api/app/models/event.py` | **ENABLED (verified)** | `transaction.ingested` rows written in the same DB transaction as the ledger row |
| Outbox consumer | Stock `consume_event_outbox()` invoked by **`demo/outbox_runner.py`** | Repository script + demo helper | **RUNNING (verified)** | Runner is a documented **local stand-in** for Celery beat/worker (Redis/Celery not running); polls every 1 s |
| Simulator | Stock simulator API (`/api/v1/simulator/runs`, `/tick`) in `historical` mode | `apps/api/app/api/v1/simulator.py`, `services/simulator.py` | **ENABLED (verified)** | Bounded batches: 12 + 12 day-of events; prior-day 12-event run seeded before recording |
| Unified ingestion | `unified_ingestion.ingest_records()` | `apps/api/app/services/unified_ingestion.py` | **ENABLED (verified)** | Baseline CSV upload (77 rows) + stream events |
| Live / mule monitoring | Live snapshot, tenant events, monitoring evidence (`mule_evidence`), account risk timeline | `services/live_monitoring.py`, `services/mule_monitoring.py` | **ENABLED (verified)** | UI `/live-monitoring`; polling fallback with SSE status indicator |
| Celery workers / Redis broker | `celery[redis]==5.6.3`, `redis==8.1.0` | requirements only | **INSTALLED, NOT RUN / BLOCKED BY ENVIRONMENT** | No broker available on host; local worker fallback used |
| Kafka / Redpanda transport | `aiokafka` consumer/sink code in repo, Redpanda profile in Compose | repo services + Compose | **INSTALLED, NOT RUN / BLOCKED BY ENVIRONMENT** | Outbox stays in SQLite |
| XRPL connector | `xrpl-py==5.2.1` | requirements | **INSTALLED, NOT RUN** | XRPL flags off in demo profile |

## 4. Machine learning & inference

| Component | Technology | Version evidence | Round 2 status | Notes |
| :--- | :--- | :--- | :--- | :--- |
| ML inference service | **FastAPI** + **Uvicorn** (`src/api/app.py`) | `fastapi==0.166.0`, `uvicorn==0.56.0` (ML requirements) | **RUNNING (verified)** | `python -m uvicorn src.api.app:app --port 8080` from repo `.venv` (Python 3.12) |
| Tabular models | **scikit-learn**, **XGBoost**, **LightGBM**, **CatBoost**, **joblib** | `scikit-learn==1.10.0`, `xgboost==3.4.1`, `lightgbm==4.7.0`, `catboost==1.2.10`, `joblib==1.6.0` (ML requirements) | Service **RUNNING**; registry **DEGRADED (reported)** | 7 models listed; degraded: `champion_supervised_v2`, `behavioral_isolation_forest`, `temporal_transformer`, `gnn_hybrid_sage_gat`; unavailable: `temporal_transformer` (artifact runtime mismatch) |
| Explainability | **SHAP** | `shap==0.54.1` (ML) / `0.52.0` (API requirements) | **RUNNING (verified)** | Live Scoring shows ranked relative drivers (`full_drain_flag` top driver in the recorded PaySim preset) |
| Deep / graph models | **PyTorch** + **torch-geometric** (temporal transformer, GNN hybrid SAGE/GAT) | `torch-geometric==2.8.1` | **DEGRADED / NOT USED IN RECORDED PATH** | `CONTINUOUS_ML_DEEP_ENABLED=false`; deep pipeline reports `INCOMPATIBLE_RUNTIME` / fallback states |
| Feature engineering | pandas / numpy / scipy / networkx | `pandas==3.1.2`, `numpy==2.5.5`, `scipy==1.18.1`, `networkx==3.7` | Installed (ML env) | Baselines recomputed in validation scripts (see 10_VERIFIED_BENCHMARKS.md) |
| Datasets (public / synthetic only) | PaySim (synthetic), BAF, IEEE-CIS, IBM AML (HI-Small) | `reports/`, `cache/`, `docs/v3/FINAL_MODEL_VALIDATION.md` | PaySim used live in demo; others benchmark-only | **No real bank or customer data anywhere** |
| LLM narration / assistant | `LLM_PROVIDER=none` | `demo_env.ps1` | **OFF (verified)** | No AI-generated narration, avatars, or LLM calls in the demo or video |

## 5. Data stores & infrastructure (repo vs. Round 2 profile)

| Store | Repo support | Round 2 status | Reason / note |
| :--- | :--- | :--- | :--- |
| **SQLite 3.53.1 (WAL)** | Local lightweight profile | **RUNNING (verified)** | Isolated file `.runtime/round2_demo/aegis_demo.db`; snapshot + restore for deterministic takes |
| PostgreSQL 16 (+ pgvector) | Distributed profile, Docker Compose | **BLOCKED BY ENVIRONMENT** | No Docker on host; not started for Round 2 |
| Redis 7 (feature store, broker) | Distributed profile | **BLOCKED BY ENVIRONMENT** | Feature store and Celery broker absent; local fallbacks used |
| Neo4j 5 (graph projection) | `graph` Compose profile | **BLOCKED BY ENVIRONMENT** | Graph page uses the repository's SQLite-backed graph exploration path |
| ClickHouse 24.8 (analytics) | `analytics` Compose profile | **BLOCKED BY ENVIRONMENT** | Disabled in demo profile |
| TimescaleDB | Shadow-only `docker-compose.timescale.yml` | **NOT RUN** | No cutover attempted or claimed |
| Kafka / Redpanda | Optional transport | **BLOCKED BY ENVIRONMENT** | Outbox + local runner instead |
| Docker / Compose | `docker-compose.yml` (base + profiles) | **BLOCKED BY ENVIRONMENT** | Container runtime unavailable on this host |

## 6. Verification, recording & production tooling

| Tool | Version / source | Used for |
| :--- | :--- | :--- |
| **Playwright** (`playwright-core`, Chromium) | repo `apps/web/node_modules/playwright-core`; browser builds in `ms-playwright` | Driving the real UI; `recordVideo` clips at 1920×1080 |
| **ffmpeg** | `imageio-ffmpeg` wheel **v9.0.2** (libx264, VP9 decode, AAC; no ffprobe) | Trimming, overlays, concat, H.264 1080p30 silent encode; verification by `ffmpeg -i`, full decode, custom MP4 box parser |
| **Pillow** | system Python (`PIL`) | Title / closing cards, lower-third overlays, watermark |
| **python-pptx** | system Python 3.13 | Updated Round 2 presentation (original Round 1 deck untouched) |
| **pytest** | `pytest==9.2.0` | Backend / ML test suites (evidence in `evidence/test_results/`) |
| **Vitest** | `vitest ^2.1.2` | Frontend unit tests (evidence in `evidence/test_results/`) |
| **Ruff / ESLint / tsc** | `ruff==0.17.7`, `eslint ^9.12.0`, `typescript ^5.6.3` | Static checks |
| **secret_scan_v3.py** | `scripts/secret_scan_v3.py` | Repository secret scan (evidence in `evidence/security_checks/`) |

## 7. What is deliberately *not* in the stack for Round 2

- No live deployment / hosted URL (local loopback only; `vercel.json` exists but no deployment was made).
- No container runtime, no distributed queue, no external database, no WAF, no managed secret store.
- No generative AI narration or avatars in the video; the voice-over is a written script only (`06_ENGLISH_VOICEOVER_SCRIPT.md`).
- No real-bank, UPI/NEFT, or customer-data integration.

> Full end-to-end flow and measured numbers from the recording are in `05_DEMO_VIDEO_TIMELINE.md`, `video/VIDEO_RECORDING_VERIFICATION.md`, and `evidence/`.
