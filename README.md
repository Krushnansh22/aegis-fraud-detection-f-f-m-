<p align="left">
  <img src="docs/assets/aegis-logo.png" alt="AEGIS Logo" width="280" />
</p>

# AEGIS `v3.0.0` — Explainable Anti-Mule Fraud Intelligence (INCURSION 2027 · Round 2)

> **Status:** working local prototype — **"Conditional Staging Ready — verified local candidate"** (see [`docs/v3/FINAL_RELEASE_READINESS.md`](docs/v3/FINAL_RELEASE_READINESS.md)).
> **Not** production-ready, **not** banking-grade, **not** deployed, and **not** connected to any bank, UPI/NEFT rail or real customer data. All demo data is **synthetic** (`SYN-` IDs); ML evaluation uses public/synthetic benchmark datasets only.
>
> **Round 2 deliverables:** [`docs/incursion2027/round2/`](docs/incursion2027/round2/README.md) — demo video, voice-over scripts, screenshots, architecture diagrams, evidence, judge Q&A, submission answers.

---

## 1. Overview

AEGIS is a financial-crime investigation prototype for **mule-account networks and suspicious money trails**. It connects four things that are usually separate tools: a transaction stream with a transactional outbox, a real ML inference service with explanations, a graph / case workbench where an investigation can **abstain and ask a human**, and a tamper-evident audit chain that records what the analyst decided.

In Round 2 the project was exercised end to end on a deterministic synthetic scenario and recorded unedited: a simulator ticks bounded batches → the stock unified-ingestion service writes a `transaction.ingested` outbox event → a local outbox consumer records monitoring evidence and calls the standalone ML service over HTTP → flagged events above the alert threshold raise analyst-review alerts → the analyst creates a case, explores the mule hub graph, runs an investigation, records a decision, and re-verifies the audit chain.

## 2. Round 2 Submission Snapshot (28 Dec 2026)

| Item | Where |
| :--- | :--- |
| 4:30 silent demo video (MP4 H.264, 1920×1080, 30 fps, no audio) | [`docs/incursion2027/round2/video/AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4`](docs/incursion2027/round2/video/) |
| Video verification report + raw clips + captions (SRT) | [`video/VIDEO_RECORDING_VERIFICATION.md`](docs/incursion2027/round2/video/VIDEO_RECORDING_VERIFICATION.md), `video/raw_clips/`, `video/AEGIS_VOICEOVER_TIMESTAMPS.srt` |
| English voice-over script (596 words) + Hinglish rehearsal | [`06_ENGLISH_VOICEOVER_SCRIPT.md`](docs/incursion2027/round2/06_ENGLISH_VOICEOVER_SCRIPT.md), [`07_HINGLISH_REHEARSAL_SCRIPT.md`](docs/incursion2027/round2/07_HINGLISH_REHEARSAL_SCRIPT.md) |
| What actually happened in the recording | 36 stream decisions · 6 flagged · 6 continuous-ML alerts · 9 alerts total · 1 case `RESOLVED / TRUE_POSITIVE` · investigation 172 ms · audit chain `VERIFIED` · graph 14 accounts / 16 links — [`evidence/runtime_verification/`](docs/incursion2027/round2/evidence/runtime_verification/) |
| Screenshots (8 canonical + numbered real-run shots) | [`docs/incursion2027/round2/screenshots/`](docs/incursion2027/round2/screenshots/) |
| Architecture diagrams (6 PNG + editable HTML/SVG sources) | [`docs/incursion2027/round2/architecture/`](docs/incursion2027/round2/architecture/) |
| Updated presentation (separate file; Round 1 deck untouched) | [`docs/incursion2027/round2/presentation/`](docs/incursion2027/round2/presentation/) |
| Full Round 2 document set (14 docs + README) | [`docs/incursion2027/round2/README.md`](docs/incursion2027/round2/README.md) |
| **Pushed to GitHub (28 Dec 2026)** | Round 2 package merged to `main` in PR #4 - commit [`ee63b82`](https://github.com/rohan1252030019-netizen/aegis-fraud-detection/commit/ee63b82), merge [`c6dbc5e`](https://github.com/rohan1252030019-netizen/aegis-fraud-detection/commit/c6dbc5e) - [`12_GITHUB_READINESS_REPORT.md`](docs/incursion2027/round2/12_GITHUB_READINESS_REPORT.md) |

## 3. Problem & Solution

**Problem.** A single transfer looks ordinary; the network behind it does not. Stolen money moves through mule accounts that split, forward, merge and cash out within hours. Investigators need to connect the transaction, the model score, the network evidence and the analyst's decision — and prove afterwards that the record was not altered.

**Solution — one continuous, auditable workflow:**

1. **Ingest** every accepted transaction once, atomically, with an outbox event.
2. **Score** continuously through a real ML inference service with explanations (SHAP / heuristic fallback).
3. **Alert** only when the event is flagged *and* crosses the configured alert threshold (default 60 on score×100).
4. **Trace** connected accounts on the graph page (bounded one-hop explorer).
5. **Investigate** in the case workbench: 12-stage pipeline, evidence verification, threat memory, fusion that can **ABSTAIN_HUMAN_REVIEW**.
6. **Decide & audit:** the analyst records the decision; the audit hash chain is re-verifiable from the console.

## 4. Architecture

```
 Analyst browser (Next.js console :3000)
        │  REST + JWT
 FastAPI gateway (:8000, apps/api)
        ├── Auth / RBAC / Audit (SHA-256 hash chain, optional Ed25519 + anchors)
        ├── Unified ingestion + transactional outbox (event_outbox, event_processed, event_dead_letter)
        ├── Simulator runs (bounded ticks) · Upload (baseline CSV)
        ├── Monitoring evidence + live snapshot + account risk timeline
        ├── Continuous ML policy → alerts (analyst-review indicators only)
        └── Case workbench · investigation jobs (Celery in distributed profile, local leased worker fallback)
        │  httpx (real HTTP)
 Standalone ML inference service (:8080, src/api/app.py) — /score, /score-batch, /health
        │
 Storage: SQLite (lightweight laptop profile)  |  PostgreSQL 16 + Redis + Neo4j + ClickHouse + Kafka (distributed profile, optional)
```

- Architecture diagrams (PNG + editable sources): [`docs/incursion2027/round2/architecture/`](docs/incursion2027/round2/architecture/)
- v3 architecture and event contracts: [`docs/v3/ARCHITECTURE_V3.md`](docs/v3/ARCHITECTURE_V3.md), [`docs/v3/STREAMING_PIPELINE.md`](docs/v3/STREAMING_PIPELINE.md), [`docs/v3/EVENT_CONTRACTS.md`](docs/v3/EVENT_CONTRACTS.md)

## 5. Technology Stack

| Layer | Technologies (versions from repo requirements / package files) | Round 2 profile status |
| :--- | :--- | :--- |
| Console | Next.js 16.5, React 19.3, TypeScript 5.6, Tailwind CSS 3.4, TanStack Query 5, axios, Recharts, D3 | **Running** (`:3000`, standalone build) |
| Gateway | FastAPI 0.139, Uvicorn 0.51, SQLAlchemy 2.0 async, Alembic 1.18, Pydantic 2.12, PyJWT, bcrypt, httpx, structlog | **Running** (`:8000`) |
| ML service | FastAPI 0.166, Uvicorn 0.56, scikit-learn 1.10, XGBoost 3.4, LightGBM 4.7, CatBoost 1.2, SHAP 0.54, pandas 3.1, NumPy 2.5, joblib, NetworkX 3.7, torch-geometric 2.8 | **Running** (`:8080`); registry **DEGRADED** (see §16) |
| Demo storage | SQLite 3.53.1 (WAL), isolated `.runtime/round2_demo/aegis_demo.db` | **Running** |
| Eventing | Transactional outbox + `consume_event_outbox()`; local runner (`docs/incursion2027/round2/demo/outbox_runner.py`) as Celery stand-in | **Running** (local runner) |
| Optional distributed stores | PostgreSQL 16 (+ pgvector), Redis 7, Neo4j 5, ClickHouse 24.8, TimescaleDB (shadow), Kafka/Redpanda, XRPL Testnet, Ollama | **Not running in Round 2** (see §9, §16) |
| Verification | pytest 9, Vitest 2, Playwright (recordVideo), ffmpeg 9.0.2 via imageio-ffmpeg, Pillow, python-pptx | Used for Round 2 evidence |

Full table with per-component evidence: [`03_TECHNOLOGY_STACK.md`](docs/incursion2027/round2/03_TECHNOLOGY_STACK.md).

## 6. Features (verified status)

| Status | Highlights |
| :--- | :--- |
| **Implemented & verified (Round 2 recording)** | Local demo profile + deterministic seed/restore · simulator ticks · unified ingestion + outbox · real continuous-ML scoring (36 decisions / 6 flagged / 6 alerts) · Live Monitoring (snapshot, diagnostics, 12 events, 20 evidence cards, account risk timeline) · Live Scoring with SHAP reasons (100% Critical, `full_drain_flag`) · Graph exploration (14 accounts / 16 links) · Alert → Create case → local investigation (`ABSTAIN_HUMAN_REVIEW`, 172 ms) → analyst decision (`TRUE_POSITIVE`) → case timeline · Audit chain re-verify (`VERIFIED`) · honest System Health / Models views |
| **Verified earlier (v3 evidence, not re-run in Round 2)** | Sustained 10 & 25 TPS; 0-loss backup/restore & failure drills; 13/13 tabular models re-scored (parity ≤ 4.9e-7, 0 hard leakage); ULB ROC-AUC 0.9788 (~10.97 FP / 1k legit); RTX 4050 GPU speedups; XRPL Testnet read-only run; Kafka/Redis AOF/ClickHouse disposable-container checks |
| **Implemented, not verified in Round 2** | Batch scoring UI/API, Data Import UI, dossier export (disabled in demo mode because data is synthetic), SSE deep verification, threat-memory/graph fusion quality |
| **Degraded / partial** | Deep pipeline (`temporal_transformer` UNAVAILABLE, runtime mismatch), registry shows 0 verified artifacts, PaySim model-card findings open |
| **Not implemented (not claimed)** | Live hosted deployment, real-bank/UPI/NEFT integration, autonomous freeze/payment block/case closure, pen-test/container scan, TimescaleDB cutover |
| **Blocked by environment here** | Docker Compose stack, Redis/Celery, PostgreSQL, Neo4j, ClickHouse, TimescaleDB, Kafka/Redpanda, hosted GitHub Actions |

Full classification with evidence: [`04_VERIFIED_FEATURES.md`](docs/incursion2027/round2/04_VERIFIED_FEATURES.md).

## 7. Quick Start — Local Lightweight Profile

AEGIS deliberately uses **two Python environments** on Windows. Do not merge them (the ML and gateway dependency pins resolve to different FastAPI/SQLAlchemy/pandas/numpy versions).

| Component | Interpreter | Dependencies |
| :--- | :--- | :--- |
| ML pipeline + ML service (`src/api`, `:8080`) | `.venv` Python 3.12 | `requirements.txt` |
| Gateway (`apps/api`, `:8000`) | system Python 3.13 | `apps/api/requirements.txt` |
| Web console (`apps/web`, `:3000`) | Node.js 20+ | `apps/web/package.json` |

```powershell
# 0. One-time: ML venv with uv (.venv has NO pip; `uv pip` is the installer)
uv venv .venv --python 3.12
uv pip install --python .venv\Scripts\python.exe -r requirements.txt

# 1. One-time: gateway dependencies in the system Python 3.13 environment
python -m pip install -r apps\api\requirements.txt
# NEVER install apps/api/requirements.txt into .venv: it downgrades the ML stack.

# 2. One-time: web env file (gitignored, never commit it)
Copy-Item apps\web\.env.example apps\web\.env.local

# 3. Initialize the database and provision an administrator
python scripts\migrate_database.py
python scripts\create_user.py --email admin@aegis.local --full-name "Lead Investigator" --org "Financial Intelligence Unit" --role ADMIN

# 4. Start ML (:8080), gateway (:8000) and web (:3000) together
.\scripts\dev.ps1
```

- `.\scripts\run_local.ps1` also starts all three services in separate windows. If only the gateway runs, `/api/v1/ml/*` routes return `503` because the ML service is offline.
- The Next.js console reads `apps/web/.env.local` (not the repo-root `.env`). If the API is not on `http://<current-host>:8000`, set `NEXT_PUBLIC_API_URL` there.
- Interactive API docs: `http://127.0.0.1:8000/docs`. Development-only login seeding requires `ENV=dev`; never use dev defaults in any shared environment.
- Manual start: `.\.venv\Scripts\python.exe -m uvicorn src.api.app:app --host 127.0.0.1 --port 8080` · from `apps\api`: `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` · from `apps\web`: `npm install && npm run dev`.

## 8. Round 2 Demo Profile (what the video actually runs)

The Round 2 recording used an **isolated SQLite demo profile**, not the repo database, with only stock application code on the event path:

| File (under `docs/incursion2027/round2/demo/`) | Purpose |
| :--- | :--- |
| `demo_env.ps1` | Environment for the demo: outbox + consumer + worker on (poll 1 s), simulator/ingestion/monitoring on, `INGESTION_ANALYSIS_MAX_ACCOUNTS=100`, continuous ML on (`paysim`, alert threshold 60, deep off), `LLM_PROVIDER=none`, local audit anchors, Redis/Neo4j/ClickHouse/Kafka/Timescale/XRPL off |
| `start_stack.ps1` / `stop_stack.ps1` | Start/stop ML `:8080`, API `:8000` (demo env), web `:3000`, and the local outbox runner |
| `outbox_runner.py` | Documented local stand-in for Celery beat/worker: polls `event_outbox` every second and calls the stock `consume_event_outbox()` |
| `build_fixture.py` | Deterministic synthetic fixtures: 77-row baseline CSV (35 accounts), 12 prior-day legitimate payments, 24-event day-of wave — all `SYN-` IDs, fixed amounts/timestamps, no randomness |
| `seed_demo.py` | Real API calls only: upload baseline → create/tick prior-day run (12 scored, 0 flagged) → create the wave run left `RUNNING 0/24` |
| `reset_demo.ps1`, `snapshot_seed.py`, `restore_seed.ps1` | Fresh reset / snapshot / deterministic restore for re-takes |

```powershell
# Reproduce the seeded demo state (PowerShell, from repo root)
powershell -ExecutionPolicy Bypass -File docs\incursion2027\round2\demo\reset_demo.ps1
.\.venv\Scripts\python.exe docs\incursion2027\round2\demo\snapshot_seed.py
# Console: http://127.0.0.1:3000 → login analyst@aegis-demo.local / AegisDemo#Round2-2026 (demo-only credentials)
```

Seeded state: 35 accounts · 89 transactions · 3 verified baseline alerts · 12 continuous-ML decisions (0 flagged) · wave run `RUNNING 0/24`. During the recording: tick 1 → 24 decisions (0 flagged); tick 2 → 36 decisions, 6 flagged, 6 alerts; live score → 100% Critical; graph → 14 accounts / 16 links; alert → case `CASE-ML-PAYSIM-…` → investigation 172 ms `ABSTAIN_HUMAN_REVIEW` → analyst `TRUE_POSITIVE` → audit `VERIFIED`.

## 9. Distributed Enterprise Profile (Docker Compose, optional)

The repository also contains the distributed profile — **not used for the Round 2 recording** because this host has no container runtime:

- `docker-compose.yml` (base service: PostgreSQL 16 + pgvector, Redis 7, API, Celery worker/beat, web) and named profiles: `graph` (Neo4j 5), `analytics` (ClickHouse 24.8), `streaming` / `full-streaming` (Redpanda + Kafka consumer), `observability` (Prometheus), `ai` (Ollama).
- `docker-compose.timescale.yml` — TimescaleDB **shadow only**; no authoritative cutover or dual-write is enabled or claimed.
- Guides: [`docs/v3/STAGING_DEPLOYMENT_GUIDE.md`](docs/v3/STAGING_DEPLOYMENT_GUIDE.md), [`docs/v3/STAGING_RELEASE_GATE.md`](docs/v3/STAGING_RELEASE_GATE.md), [`docs/v3/DEPLOYMENT_GUIDE.md`](docs/v3/DEPLOYMENT_GUIDE.md), [`docs/DISTRIBUTED_WORKER_ARCHITECTURE.md`](docs/DISTRIBUTED_WORKER_ARCHITECTURE.md), [`docs/v3/BACKUP_RESTORE_VERIFICATION.md`](docs/v3/BACKUP_RESTORE_VERIFICATION.md).
- Audit signing key (Ed25519) is optional and **not configured** in the demo profile: `AUDIT_SIGNING_KEY_PATH` points to a key outside the repo (see `docs/AUDIT_INTEGRITY_DESIGN.md`). Without it the hash chain still verifies; signatures are honestly reported as 0.

## 10. ML Pipeline, Datasets & Benchmarks

Public/synthetic benchmark datasets only (configured in `configs/datasets.yaml`): PaySim (synthetic mobile money), BAF, IEEE-CIS, IBM AML (HI-Small); ULB credit-card is used as an external single-transaction benchmark; Kaggle setup is described in [`docs/DATASET_ACQUISITION_GUIDE.md`](docs/DATASET_ACQUISITION_GUIDE.md) and [`docs/DATASET_CARDS.md`](docs/DATASET_CARDS.md).

| Dataset | Best tabular model (recommended threshold) | PR-AUC | ROC-AUC | Honest reading |
| :--- | :--- | ---: | ---: | :--- |
| BAF | XGBoost | 0.1984 | 0.8954 | modest precision; not banking-grade |
| IEEE-CIS | LightGBM | 0.5163 | 0.8977 | moderate |
| IBM AML (HI-Small) | LightGBM | 0.3836 | 0.9747 | modest PR-AUC |
| PaySim | LightGBM | 0.9980 | 0.9991 | **inflated by the `full_drain_flag` simulator artifact — not real-world evidence** |
| ULB (external, real public card data) | XGBoost | 0.7699 | 0.9788 | ~10.97 false alerts per 1,000 legitimate accounts |

- Validation: 13/13 tabular artifacts independently re-scored; serving parity ≤ 4.9e-7; 0 hard label/ID leakage; IBM AML `stacked_ensemble` and GNN checkpoint are **NOT_RECOMPUTED** — see [`docs/v3/FINAL_MODEL_VALIDATION.md`](docs/v3/FINAL_MODEL_VALIDATION.md).
- PaySim metadata findings (balance columns used despite prose, stale embedded metrics) remain open; retraining/metadata refresh is required before any staging use.
- ML pipeline stages live in `src/` (ingestion, features, models, evaluation, serving API); investigation stages in `ml/`; see [`docs/v3/FEATURE_ENGINE.md`](docs/v3/FEATURE_ENGINE.md), [`docs/MODEL_CARDS.md`](docs/MODEL_CARDS.md).

## 11. Live ML Scoring, Batch Scoring & Alerts

- **`POST /api/v1/ml/score`** supports `mode="replay"` (precomputed point-in-time test row; parity holds across datasets) and `mode="realtime"` (stateless single-record scoring; history/graph features default to 0/medians and the response reports `feature_completeness < 1.0` with a warning). The Live Scoring page shows score, band, ranked drivers, completeness and synthetic-benchmark warnings.
- **`POST /api/v1/ml/score-batch`** scores uploaded CSV files (≤ 50 MB, ≤ 500,000 rows, 50k chunks) with schema check and column mapping in the console (`/batch-scoring`). History-dependent features reproduce offline scores only when the uploaded file contains enough history.
- **Continuous ML** scores `transaction.ingested` events through the ML service (`CONTINUOUS_ML_DATASET=paysim` in the demo), persists `ml_scored_events` and `continuous_ml_decisions`, and raises `CONTINUOUS_ML_TRANSACTION_RISK` alerts when the event is flagged **and** score×100 ≥ `CONTINUOUS_ML_ALERT_THRESHOLD` (60). Outputs are **analyst-review indicators**, not automated decisions.
- Endpoints and payloads: [`docs/v3/API_REFERENCE.md`](docs/v3/API_REFERENCE.md) and `/docs`.

## 12. Graph, Case Workbench & Investigation

- **Graph (`/graph`)**: bounded one-hop explorer around an account (demo: `SYN-ACC-MULE-HUB-01` → 14 accounts · 16 links) showing risk legend and edge directions. Neo4j projection exists for the distributed profile; the demo uses the repository's SQLite-backed explorer and says so.
- **Alerts (`/alerts`)**: verified multi-layer alerts plus the "Live ML Scored Alerts & History" table (`flagged above threshold only`) with **Create case** and **Open CASE-…** actions.
- **Cases (`/cases`)**: Overview (case evidence, model context, synthetic-benchmark notice), Investigation results, Timeline. **Run investigation** runs the 12-stage pipeline (Data ingestion → Preprocessing → Temporal → Transformer inference → Behavioral → Graph correlation → SHAP explanation → Formal verification → Threat memory → Evidence fusion → Ollama/deterministic brief → Final dossier) with per-stage timings and an explicit list of missing/excluded layers.
- **Human decision**: `Confirm mule (true positive)` / `Mark false positive` post feedback to the case; the case becomes `RESOLVED` with a `final_decision`, and the case timeline / audit chain reflect it. The fusion layer can return `ABSTAIN_HUMAN_REVIEW` — in the Round 2 recording it did, and the analyst decided.
- **Audit (`/audit`)**: tenant-scoped SHA-256 hash chain with `Re-verify chain`; optional Ed25519 signatures and external checkpoint anchors (not configured in the demo). See [`docs/AUDIT_INTEGRITY_DESIGN.md`](docs/AUDIT_INTEGRITY_DESIGN.md), [`docs/v3/SECURITY_MODEL.md`](docs/v3/SECURITY_MODEL.md).

## 13. Security & Governance

- **Access**: JWT access/refresh tokens, role-based access (`ADMIN`, `ANALYST`, `VIEWER`), tenant isolation (`org_id` on scoped rows), OAuth2 password login for the console.
- **Audit**: per-tenant hash chain (`audit_events`, `audit_checkpoints`), local_file anchor backend for the demo, optional Ed25519 signing (keys live outside the repo).
- **Scans (Round 2 re-run, 28 Dec 2026)**: `scripts/secret_scan_v3.py` → **PASS, 918 files scanned, 0 findings** (`evidence/security_checks/round2_secret_scan.json`). Earlier v3 results (Dec 18): Bandit/Ruff SAST 0, pip-audit 0, npm production audit 0, 21 dev-tool npm advisories remain (vitest/vite/electron chain), SBOMs unsigned.
- **Gaps disclosed**: no independent penetration test, no container image scan, no managed secret store/WAF/SIEM, hosted GitHub Actions not executed. See [`docs/v3/FINAL_SECURITY_ASSESSMENT.md`](docs/v3/FINAL_SECURITY_ASSESSMENT.md) and [`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md).
- **Never commit**: `.env` files, `apps/web/.env.local`, `kaggle.json`, audit keys, `.runtime/`, large raw video clips.

## 14. Testing & Verification

```powershell
# Backend / gateway / event-plane (system Python 3.13, matching CI; cheap focused subset used for Round 2)
python -m pytest -q --tb=short tests/test_continuous_ml.py tests/test_event_outbox.py tests/test_event_outbox_ingestion.py tests/test_event_outbox_scoring.py tests/test_live_monitoring.py tests/test_ml_cases_integration.py tests/test_simulator_stream.py tests/test_audit_and_jobs.py

# ML pipeline suite (.venv Python 3.12)
.\.venv\Scripts\python.exe -m pytest tests/test_stage0_utils.py tests/test_stage1_baf.py tests/test_stage2_paysim.py tests/test_stage3_ieee_cis.py tests/test_stage4_ibm_aml.py tests/test_stage5_api.py tests/test_training_serving_parity.py tests/test_batch_scoring.py tests/test_data_download_and_verify.py -q

# Frontend
cd apps\web
npx tsc --noEmit
npm run lint
npm test
```

| Check | Result (Round 2 re-run, 28 Dec 2026) | Evidence |
| :--- | :--- | :--- |
| Frontend unit tests (Vitest) | **13 files / 69 passed** | `evidence/test_results/frontend_vitest.log` |
| TypeScript (`tsc --noEmit`) | exit 0 | `evidence/test_results/frontend_tsc.log` |
| ESLint | 0 errors / 15 pre-existing warnings | `evidence/test_results/frontend_eslint.log` |
| Backend focused pytest (demo-path subset, system Python 3.13) | **44 passed across 7 files** (continuous ML + outbox: 19 passed; cases/audit/outbox-ingestion: 21 passed; live monitoring: 4 passed). `tests/test_simulator_stream.py` **timed out on this host** (45 s per-test cap) and is not counted — see `evidence/test_results/TEST_SUMMARY.md` | `evidence/test_results/` |
| Secret scan | PASS — 918 files, 0 findings | `evidence/security_checks/round2_secret_scan.json` |
| Live dashboard audit (Dec 18, v3 evidence) | 14/14 routes, 17/17 interaction groups, 0 console errors | `docs/v3/evidence/2026-12-18-live-dashboard-audit.json` |
| Local CI equivalents (Dec 18, v3 evidence) | backend focused 83 passed / 11 skipped; Ruff clean | `docs/v3/FINAL_RELEASE_READINESS.md` (H-14) |

## 15. Performance & Scalability (measured, bounded)

| Benchmark | Result | Source |
| :--- | :--- | :--- |
| Sustained staged ingestion (SQLite/WAL laptop profile) | **10 and 25 TPS sustained**; 50/100/250 TPS not sustained in real time (producer plateau ≈ 32–33 TPS) but **drained to zero with 0 rows lost**; **1000 TPS not claimed** | `docs/v3/evidence/2026-12-18-sustained-tps-benchmark.json` |
| Batch event plane (25-event batch) | ingestion median 141.7 ms warm; simulator tick 258–268 ms; batch drain 950–1518 ms; 200 events / 217 outbox rows / 0 duplicates, failed or dead-letter; 25.2 ev/s | `docs/v3/evidence/2026-12-18-v3-event-plane-benchmark.json` |
| Live stack (disposable Postgres + Redis + Neo4j + ML, Dec 18) | 31.0 events/s accepted; 306 outbox events drained in 16 rounds (round median 1.37 s; 6.27 ev/s incl. scoring/audit) | `docs/v3/evidence/2026-12-18-live-stack-benchmark.json` |
| GPU (RTX 4050 Laptop) | XGBoost 2.34×, GNN 1.20×, temporal transformer 3.77×; parity max 5.07e-6; reserved VRAM peak 22–24 MB | `docs/v3/evidence/2026-12-18-gpu-benchmark-v3.json` |
| Backup/restore & failure drills | 0 rows lost (pg_dump 0.34 s / pg_restore 4.89 s on a disposable container); PostgreSQL outage, Kafka interruption, outbox crash-lease, Redis AOF restart, Ollama fallback/SSRF drills pass | `docs/v3/evidence/2026-12-18-{database-integrity-backup-restore,recovery-drills-v3}.json` |

These are single-host measurements on a 16 GB Windows laptop; they are not staging SLOs or production capacity guarantees. Details and caveats: [`10_VERIFIED_BENCHMARKS.md`](docs/incursion2027/round2/10_VERIFIED_BENCHMARKS.md), [`docs/v3/FINAL_PERFORMANCE_REPORT.md`](docs/v3/FINAL_PERFORMANCE_REPORT.md).

## 16. Known Limitations & Honest Disclosures

- **Environment**: one 16 GB Windows laptop; Round 2 ran the local SQLite profile. PostgreSQL 16, Redis 7, Neo4j 5, ClickHouse 24.8, Kafka/Redpanda, TimescaleDB and Docker Compose were **not running** and are not claimed for Round 2.
- **Model registry DEGRADED in this runtime**: 7 models registered, 0 verified artifacts, `temporal_transformer` UNAVAILABLE (artifact torch 2.11.0+cu128 vs runtime 2.14.1+cu126); `champion_supervised_v2`, `behavioral_isolation_forest`, `gnn_hybrid_sage_gat` report runtime mismatch (e.g., sklearn 1.9.0 vs 1.10.0). The investigation pipeline falls back (`FALLBACK_SUPPORTING_ONLY`) and lists excluded layers.
- **PaySim**: near-perfect metrics are an artifact of `full_drain_flag`; balance columns and stale metadata are documented findings requiring retrain/metadata refresh. BAF/IEEE-CIS/IBM AML PR-AUC are modest.
- **No real data**: synthetic/public datasets only; no bank, UPI/NEFT or customer data; no licensed or independent real-world model validation.
- **Human-in-the-loop only**: no autonomous freeze, payment block, case closure or customer decision. Continuous ML is an analyst-review indicator.
- **Demo profile fallbacks**: the outbox runner is a documented local stand-in for Celery/Redis; the investigation job ran on the local leased worker; Graph uses the SQLite-backed explorer, not Neo4j; the LLM narrative is deterministic fallback (`LLM_PROVIDER=none`). The audit chain is unsigned (Ed25519 not configured) and has 0 anchored checkpoints.
- **Security gaps**: no independent penetration test, no container image scan, 21 dev-tool npm advisories (production dependencies 0), hosted CI not run; SBOMs unsigned.
- **No deployment**: no live URL; localhost/tunnels are not presented as a deployment. The submission brief marks a live link as optional "if available".
- Full list: [`docs/v3/KNOWN_LIMITATIONS.md`](docs/v3/KNOWN_LIMITATIONS.md), [`04_VERIFIED_FEATURES.md`](docs/incursion2027/round2/04_VERIFIED_FEATURES.md).

## 17. Repository Structure

```
aegis/
├── apps/
│   ├── api/                 FastAPI gateway (app/api/v1, app/services, app/models, alembic)
│   └── web/                 Next.js 16 console (src/app/(dashboard)/…, components, tests)
├── src/                     ML pipeline + standalone inference service (src/api/app.py → :8080)
├── ml/                      Investigation pipeline stages (temporal, behavioral, graph, fusion, threat_memory, verification, …)
├── models/ cache/ reports/  Persisted artifacts, replay windows, benchmark metrics (gitignored/controlled)
├── scripts/                 dev.ps1, run_local.ps1, migrate_database.py, create_user.py, verify_*_v3.py, secret_scan_v3.py, benchmark_*_v3.py
├── tests/                   91 pytest files (gateway, event plane, audit, ML stages, parity, security)
├── docker/ docker-compose*.yml  Distributed profile (not used in Round 2)
├── docs/
│   ├── v3/                  Architecture, benchmarks, model validation, security, limitations (Dec 2026)
│   └── incursion2027/round2/  ★ Round 2 deliverable tree (video, screenshots, architecture, presentation, evidence, 14 docs, demo/)
└── .runtime/                Local runtime data — gitignored (demo DB, logs, seeded snapshot, raw recordings)
```

## 18. Documentation Index

- **Round 2 (start here):** [`docs/incursion2027/round2/README.md`](docs/incursion2027/round2/README.md) · tracker `01` · description `02` · stack `03` · features `04` · video timeline `05` · voice-over `06`/`07` · R1↔R2 `08` · criteria `09` · benchmarks `10` · judge Q&A `11` · GitHub readiness `12` · form answers `13` · readiness `14`.
- **v3 evidence & readiness:** [`docs/v3/FINAL_RELEASE_READINESS.md`](docs/v3/FINAL_RELEASE_READINESS.md), [`docs/v3/KNOWN_LIMITATIONS.md`](docs/v3/KNOWN_LIMITATIONS.md), [`docs/v3/BENCHMARK_RESULTS.md`](docs/v3/BENCHMARK_RESULTS.md), [`docs/v3/FINAL_MODEL_VALIDATION.md`](docs/v3/FINAL_MODEL_VALIDATION.md), [`docs/v3/FINAL_PERFORMANCE_REPORT.md`](docs/v3/FINAL_PERFORMANCE_REPORT.md), [`docs/v3/FINAL_SECURITY_ASSESSMENT.md`](docs/v3/FINAL_SECURITY_ASSESSMENT.md), [`docs/v3/RECOVERY_REPORT`](docs/v3/FINAL_RECOVERY_REPORT.md).
- **Architecture & operations:** [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/v3/ARCHITECTURE_V3.md`](docs/v3/ARCHITECTURE_V3.md), [`docs/v3/API_REFERENCE.md`](docs/v3/API_REFERENCE.md), [`docs/v3/STREAMING_PIPELINE.md`](docs/v3/STREAMING_PIPELINE.md), [`docs/v3/SIMULATOR_GUIDE.md`](docs/v3/SIMULATOR_GUIDE.md), [`docs/OPERATIONS_RUNBOOK.md`](docs/OPERATIONS_RUNBOOK.md), [`docs/BACKUP_RECOVERY.md`](docs/BACKUP_RECOVERY.md).
- **Model & data governance:** [`docs/CLAIMS_REGISTER.md`](docs/CLAIMS_REGISTER.md), [`docs/MODEL_CARDS.md`](docs/MODEL_CARDS.md), [`docs/DATASET_PROVENANCE.md`](docs/DATASET_PROVENANCE.md), [`docs/PRIVACY_NOTES.md`](docs/PRIVACY_NOTES.md), [`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md), [`docs/AUDIT_INTEGRITY_DESIGN.md`](docs/AUDIT_INTEGRITY_DESIGN.md).

## 19. Roadmap

| Phase | Status | What it needs |
| :--- | :--- | :--- |
| **Built & locally verified** | ✅ | Pipeline, detection, tracing, audit, failure drills, live console tests, Round 2 recorded demo |
| **Staging & hardening** | ⏳ next | Isolated staging host with managed secrets, TLS/reverse proxy, persistent volumes, restrictive origins; staging backup/restore rehearsal with off-site/WORM storage and measured RPO/RTO; align model artifacts (torch/sklearn) and refresh PaySim metadata; load/security reviews; hosted CI |
| **Authorized bank pilot** | 🔒 later | Shadow scoring on authorized historical data, analyst study, compliance review — only after staging and approvals |

See [`docs/v3/FINAL_RELEASE_READINESS.md`](docs/v3/FINAL_RELEASE_READINESS.md) §4 for the blocking prerequisites before `VERIFIED STAGING READY`.

## 20. Team, Licence & Disclaimers

- **Team Wandenreich** · FireWall Zero · FZ-02 · Vishwakarma Institute of Technology, Pune — INCURSION 2027 (MuleTrace India: Uncovering Coordinated Mule-Account Networks and Suspicious Money Trails).
- **Licence:** no `LICENSE` file is present in the repository yet; the owner should add one before making the repository public.
- **Research prototype disclaimer:** AEGIS is a research and demonstration prototype. It is not a production or banking-grade system, has not been validated on real customer or UPI/NEFT data, and does not make autonomous customer decisions. PaySim scores are inflated by a simulator artifact; BAF, IEEE-CIS and IBM AML detection quality is modest. All Round 2 data is synthetic (`SYN-`), and every screenshot/recording comes from the locally running application.
- **Contact / repo:** `https://github.com/rohan1252030019-netizen/aegis-fraud-detection`
