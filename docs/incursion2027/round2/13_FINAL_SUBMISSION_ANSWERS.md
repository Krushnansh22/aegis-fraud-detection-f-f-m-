# 13 — Final Submission Form Answers (copy-paste ready)

**Use for:** the INCURSION 2027 Round 2 submission form (fields vary by form; answers below are ordered from short to long). Replace the one bracketed placeholder only after the owner uploads the video and pushes the repository.
**Deadline:** 31 Dec 2026, 23:59 IST. **Package state:** 28 Dec 2026.

---

## A. Identity

| Field | Answer |
| :--- | :--- |
| Project name | **AEGIS v3 — Explainable Anti-Mule Fraud Intelligence** |
| Tagline (one-liner) | AEGIS v3 turns a transaction stream into explainable fraud alerts — real ML scoring, mule-network graph exploration, case investigation and a hash-chained audit trail, verified locally. |
| Team name | **Team Wandenreich** |
| Team / lab / track tag | **FireWall Zero · FZ-02** |
| Institute | Vishwakarma Institute of Technology, Pune |
| Problem statement | MuleTrace India: Uncovering Coordinated Mule-Account Networks and Suspicious Money Trails |
| Round | Round 2 — Working Prototype Demo |
| Repository | `https://github.com/rohan1252030019-netizen/aegis-fraud-detection` (branch `fix/audit-findings-v1`) |
| Live deployment link | **Not available** — AEGIS is a local working prototype and is not deployed. The brief marks this field as optional ("if available"); we do not present localhost or a tunnel as a deployment. |
| Demo video link | `[OWNER: paste uploaded video URL — file: docs/incursion2027/round2/video/AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4]` |

## B. Short description (~100 words — 101 words measured)

AEGIS v3 is an explainable anti-mule fraud intelligence prototype for analysts who need to follow money across accounts, not just score single transactions. A bounded simulator batch is ingested through the stock unified-ingestion path and written to a transactional outbox. A real consumer records monitoring evidence and calls a standalone ML inference service; flagged events above the alert threshold become analyst-review alerts. Analysts create a case, explore the mule hub in the graph, run a local investigation, record a human decision and re-verify the hash-chained audit log. Everything shown is synthetic data on a local SQLite profile, not a production system.

## C. Medium description (~250 words — 257 words measured)

**Problem.** A single transfer looks ordinary; the network behind it does not. Mule networks split, forward and cash out stolen money through account chains that rules rarely connect. Investigators need a traceable path from transaction to evidence-backed decision.

**What AEGIS v3 does.** AEGIS is a working prototype of that workflow. A deterministic simulator emits synthetic transactions in bounded batches. The stock unified-ingestion service stores them and writes a `transaction.ingested` outbox row in the same transaction. A local outbox runner (stand-in for Celery; Redis is absent) invokes the real consumer, which records monitoring evidence and calls the standalone ML service over HTTP. Flagged events above the alert threshold become analyst-review alerts. The analyst can score one event live with SHAP reasons, explore the mule hub on the graph page, create a case from an alert, run a local investigation, record a human decision, and re-verify the audit hash chain.

**What was verified (Round 2 recording).** A seeded prior-day stream of 12 legitimate payments produced 12 decisions and 0 flags. Two ticks added 24 events: the first 12 scored clean, the second produced 6 flags and 6 alerts. A live PaySim score returned 100% Critical with `full_drain_flag` as top driver. A hub graph of 14 accounts and 16 links was explored; alert → case → investigation → decision → audit verification ran in the console.

**Limits.** Synthetic data only; PaySim scores are inflated by a simulator artifact; SQLite laptop profile; Redis, Neo4j, Kafka, ClickHouse and TimescaleDB were not running; the model registry reports DEGRADED. No live deployment or bank integration exists.

## D. Long description (~500 words — 481 words measured)

**The problem.** Financial-crime investigators do not struggle to see a single suspicious payment; they struggle to see the network around it. Money moves from a victim into a mule account, splits across several accounts, merges again and cashes out within hours. A useful system has to connect the stream, the model score, the network evidence and the analyst's decision in one traceable workflow.

**What we built.** AEGIS v3 is a working prototype of that workflow: a Next.js analyst console, a FastAPI gateway and a standalone ML inference service, running locally against one isolated SQLite database. A deterministic synthetic fixture seeds 35 accounts and 77 baseline transactions; a prior-day stream of 12 legitimate payments is processed before recording so monitoring evidence and an account risk timeline are real, not mocked.

**How a live event flows.** When the analyst clicks "Tick now", the simulator emits a bounded synthetic batch. The stock unified-ingestion service persists them and writes a `transaction.ingested` outbox row in the same database transaction. A local outbox runner — a documented stand-in for Celery/Redis — calls the application's real consumer. The consumer records monitoring evidence and calls the ML service over HTTP with the PaySim dataset. Scores and decisions are stored in `ml_scored_events` and `continuous_ml_decisions`; flagged events above the alert threshold become `CONTINUOUS_ML_TRANSACTION_RISK` alerts and an audit event.

**What the recording shows.** The prior-day stream is scored 12 times with zero flags. In the day-of wave, the first tick adds 12 legitimate payments (24 cumulative decisions, still zero flags); the second tick adds 12 events — four full-drain transfers, a hub sweep, a cash-out, four partial structuring transfers and three small transfers — producing 6 flags and 6 alerts. A single PaySim event is scored live and returns 100% Critical with `full_drain_flag` as its top driver. On the graph page the hub `SYN-ACC-MULE-HUB-01` is explored to 14 accounts and 16 links. From the Live ML Scored Alerts panel the analyst creates a case, runs a local investigation (it abstains for human review), confirms the mule, and re-verifies the hash-chained audit log. System Health and the Models page are shown as they are, including DEGRADED registry entries and disabled optional services.

**What is verified and what is not.** Earlier v3 evidence verifies 25 TPS sustained ingestion, 0 rows lost in backup/restore and failure drills, 13/13 tabular models re-scored with serving parity ≤ 4.9e-7 and 0 hard leakage, ULB ROC-AUC 0.979 with about 11 false alerts per 1,000 legitimate accounts, and 69/69 frontend unit tests. Not claimed: production or banking-grade readiness, real customer data, live deployment, or sustained 50–250 TPS. PaySim's near-perfect scores are inflated by the `full_drain_flag` artifact; BAF PR-AUC ≈ 0.20, IEEE-CIS ≈ 0.52, IBM AML ≈ 0.38. Redis, Neo4j, Kafka, ClickHouse, TimescaleDB and XRPL were not running in this profile. AEGIS is an analyst-review aid: it never freezes accounts or blocks payments autonomously.

## E. Technology stack (short form for the form)

- **Frontend:** Next.js 16.5 (App Router, standalone), React 19.3, TypeScript 5.6, Tailwind CSS 3.4, TanStack Query, axios, Recharts, D3.
- **Gateway:** FastAPI 0.139, Uvicorn, SQLAlchemy 2 async, Alembic, Pydantic v2, PyJWT, bcrypt, httpx, structlog.
- **ML service:** FastAPI, scikit-learn 1.10, XGBoost 3.4, LightGBM 4.7, CatBoost 1.2, SHAP 0.54, pandas/NumPy, joblib, NetworkX, torch-geometric (deep models degraded in this runtime).
- **Data/eventing:** SQLite 3.53 (WAL) local profile; transactional outbox + local consumer runner; optional PostgreSQL 16, Redis 7, Neo4j 5, ClickHouse 24.8, TimescaleDB, Kafka/Redpanda in docker-compose (not running in Round 2).
- **Tooling:** Playwright (recording), ffmpeg 9.0.2, Pillow, python-pptx, pytest, Vitest, ESLint, tsc, custom secret scan.

## F. Features implemented (form-friendly summary)

- **IMPLEMENTED & VERIFIED (live Round 2 recording):** deterministic synthetic simulator ticks; unified ingestion + transactional outbox; real continuous-ML scoring via standalone inference service (36 stream decisions → 6 flagged → 6 alerts); Live Monitoring (stream/outbox health, 12 events, 20 evidence cards, account risk timeline); single-event Live Scoring with SHAP reasons and warnings; one-hop Graph exploration (14 accounts / 16 links); Alert → Create case; local investigation (12 stages, 172 ms, ABSTAIN_HUMAN_REVIEW with excluded layers disclosed); analyst decision (TRUE_POSITIVE → RESOLVED); case timeline; audit hash-chain re-verification (VERIFIED); honest System Health / Models pages.
- **IMPLEMENTED, NOT VERIFIED IN ROUND 2:** batch CSV scoring, data import UI, dossier export (disabled in demo mode for synthetic data), deep SSE checks.
- **DEGRADED / PARTIAL:** deep multi-layer pipeline (temporal transformer unavailable; registry DEGRADED; behavioral/champion runtime mismatch; fusion fallback).
- **NOT IMPLEMENTED / NOT CLAIMED:** live hosted deployment, real bank/UPI/NEFT integration, autonomous freeze/payment block, 1000 TPS, production/banking-grade certification, TimescaleDB cutover, independent pen test.
- **BLOCKED BY ENVIRONMENT:** Docker Compose stack, Redis/Celery, PostgreSQL, Neo4j, ClickHouse, TimescaleDB, Kafka, hosted CI.

Full detail: `04_VERIFIED_FEATURES.md`.

## G. Video & evidence fields

| Field | Answer |
| :--- | :--- |
| Video duration | 4:30 (within 3–5 min) |
| Video format | MP4, H.264 High@L4.1, 1920×1080, 30 fps, 16:9, **no audio** |
| Video file name | `AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4` (60,280,739 bytes) |
| Narration | Silent per brief; no AI speech or avatars. Timestamped English voice-over script (596 words) + Hinglish rehearsal script provided in the repo |
| Raw clips | Archived at `video/raw_clips/` (6 WebM) — kept out of git staging |
| Screenshots | `screenshots/` — 8 canonical PNGs + `full_run/` 19 captures |
| Architecture | `architecture/` — 6 PNG diagrams + editable HTML/SVG sources |
| Presentation | `presentation/AEGIS_INCURSION_2027_R2_UPDATED.pptx` (11 slides; Round 1 deck untouched) |
| Judge Q&A | `11_JUDGES_QUESTIONS_AND_ANSWERS.md` (36 Q&A) |
| Reproduce demo locally | `docs/incursion2027/round2/demo/` (`reset_demo.ps1` → console at `http://127.0.0.1:3000`, demo-only login `analyst@aegis-demo.local` / `AegisDemo#Round2-2026`) |

## H. Declarations (use as written)

- **Data:** All Round 2 demo data is synthetic and labelled `SYN-*`. ML evaluation uses public/synthetic benchmark datasets only. No customer, bank, UPI/NEFT or licensed data was used.
- **AI:** Continuous ML outputs are analyst-review indicators; no autonomous customer action (freeze, payment block, case closure) exists. The demo video contains no AI-generated narration, avatars or synthetic voice.
- **Deployment:** No live deployment exists. No production or banking-grade claim is made. The verified ceiling is "Conditional Staging Ready — verified local candidate".
- **Open-source / third-party:** Libraries are used under their respective licences; no proprietary bank SDK or data is included. No `LICENSE` file exists in the repository yet (owner to add).
- **Originality:** This is the team's own work for INCURSION 2027; Round 1 material remains unchanged in the team's storage.
- **Repository status:** Round 2 changes are pushed to `main` (28 Dec 2026) - commit `ee63b82`, merge `c6dbc5e` (PR #4): https://github.com/rohan1252030019-netizen/aegis-fraud-detection . The final MP4 is committed at `docs/incursion2027/round2/video/AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4` (57.49 MiB); the raw WebM clips remain local and are excluded from git.

## I. Suggested 30-second elevator answer (if there is a call/video pitch field)

"AEGIS v3 is a working anti-mule investigation prototype. In our 4:30 silent demo you see a synthetic mule wave flow through a transactional outbox into a real ML service, produce six alerts, lead to a case, a human decision and a verified audit chain — on one laptop, with every degraded or disabled component shown honestly. No bank data, no autonomous decisions, no production claim."
