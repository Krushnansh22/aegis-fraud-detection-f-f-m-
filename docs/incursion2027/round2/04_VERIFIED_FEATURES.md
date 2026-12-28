# 04 — Verified Features

**Purpose:** a single, honest classification of every capability relevant to INCURSION 2027 Round 2. Nothing is moved into "verified" without an artifact in this repository or in `docs/incursion2027/round2/evidence/`.
**Last updated:** 28 Dec 2026 (after the Round 2 screen recording).

Legend:
- **A — Implemented and verified**
- **B — Implemented but not verified (this round)**
- **C — Partially implemented / degraded**
- **D — Not implemented (not claimed)**
- **E — Blocked by environment**

---

## A. Implemented and verified

### A1. Verified live in the Round 2 recording (28 Dec 2026, local SQLite profile)

| # | Feature | What was observed | Evidence |
| :--- | :--- | :--- | :--- |
| A1.1 | **Local demo profile bootstrap** | ML :8080, API :8000, web :3000 and outbox runner started; `/health/ready` READY on SQLite 3.53.1 (`aegis_demo.db`) | `video/raw_clips/`, `evidence/runtime_verification/` |
| A1.2 | **Deterministic seed & restore** | Seeded snapshot: 35 accounts, 89 transactions, 3 verified baseline alerts, 0 open cases, 12 prior-day stream decisions (0 flagged), wave run `RUNNING 0/24` | `evidence/runtime_verification/seed_state.json`, `demo/seed_demo.py`, `demo/snapshot_seed.py` |
| A1.3 | **Synthetic simulator runs (historical mode, bounded batch)** | "Tick now" 1 emitted 12 records (12/24), tick 2 emitted 12 (24/24, COMPLETED); prior-day run COMPLETED 12/12 | screenshots `05`, `06`; `evidence/runtime_verification/` |
| A1.4 | **Unified ingestion + transactional outbox** | Each tick wrote `transaction.ingested` outbox rows; runner published them; 0 dead letters, 0 failed in snapshot | `evidence/runtime_verification/outbox_after_recording.json`, outbox runner log |
| A1.5 | **Real continuous-ML scoring through the ML service** | `continuous_ml_decisions`: 12 (prior day, 0 flagged) → 24 after tick 1 (0 flagged) → 36 after tick 2 (**6 flagged, 6 alerts**) | `evidence/runtime_verification/02_continuous_status_after.json`, `16_db_table_counts.json` |
| A1.6 | **Alert policy (flagged AND score×100 ≥ 60)** | 6 `CONTINUOUS_ML_TRANSACTION_RISK` alerts created by the stock consumer/policy path (all CRITICAL); Live ML Scored Alerts panel shows 7 flagged rows (6 stream + 1 realtime); 9 alerts in total incl. 3 baseline HIGH | screenshot `full_run/09`, `evidence/runtime_verification/04_ml_alerts_flagged.json` |
| A1.7 | **Live Monitoring console** | Stream & processing health (OPERATIONAL, outbox status, pending 0/0, dead letters 0/0), Technical diagnostics expansion, event-type filter, **12 transaction.ingested events**, **20 monitoring-evidence cards**, account risk timeline for `SYN-ACC-LEGIT-001` (2 events + evidence) | `screenshots/02_live_monitoring_health.png`, `03_live_monitoring_evidence_timeline.png`, `full_run/03_live_monitoring_evidence.png` |
| A1.8 | **Live single-event scoring with SHAP reasons** | PaySim preset "Mobile Wallet (PaySim)" → **100.0% / Critical**, `full_drain_flag` top driver (+99.6%), partial-completeness and synthetic-benchmark warnings shown honestly; persisted to `ml_scored_events` | `screenshots/05_detection_live_scoring_shap.png`, `evidence/runtime_verification/16_db_table_counts.json` |
| A1.9 | **Graph exploration** | Explore `SYN-ACC-MULE-HUB-01` → **14 accounts · 16 links**; hub, collectors, victims, cash-outs visible; zoom / fit / legend controls; bounded one-hop disclosure shown | `screenshots/06_graph_mule_network.png` |
| A1.10 | **Alert → case creation** | Row `SYN-STR-017` → "Create case" → `Open CASE-ML-PAYSIM-203B706D` link → `/cases?case_id=…` with ML Critical alert summary and PaySim synthetic-benchmark notice | `screenshots/full_run/09_alerts_live_ml_case.png`, `10_case_overview.png` |
| A1.11 | **Local investigation execution** | "Run investigation" on `SYN-ACC-MULE-HUB-01` completed in **172 ms** in the recorded take (156–359 ms across dry runs and takes), 12 pipeline stages via local leased worker; result **ABSTAIN / ABSTAIN_HUMAN_REVIEW** with explicit "missing / excluded layers" and `FALLBACK_SUPPORTING_ONLY` | screenshots `full_run/11`–`13`, `evidence/runtime_verification/13_case_investigations.json` |
| A1.12 | **Human decision recorded** | "Confirm mule (true positive)" → UI "Case decision recorded: TRUE_POSITIVE. Feedback queued for review."; case `CASE-ML-PAYSIM-203B706D` becomes `RESOLVED` / `TRUE_POSITIVE` | `screenshots/07_investigation_decision_recorded.png`, `evidence/runtime_verification/10_cases_list.json` |
| A1.13 | **Case timeline** | Timeline tab lists Case created (`CASE-ML-PAYSIM-203B706D · Resolved`), Case updated, Evidence attached, Investigation completed | `screenshots/full_run/15_case_timeline.png` |
| A1.14 | **Audit hash-chain re-verification** | `/audit` → "Re-verify chain" → **VERIFIED**; 26 chained events on screen during recording incl. `CASE_DECISION` #26, `INVESTIGATION_COMPLETED` #25, `INVESTIGATION_STARTED` #24, `CASE_CREATED_FROM_ML_ALERT` #23; 28 events at final capture; 0 signed, 0 anchored checkpoint (disclosed) | `screenshots/08_validation_audit_verified.png`, `evidence/runtime_verification/14_audit_verify.json` |
| A1.15 | **Honest System Health & Models views** | System Health lists degraded services (temporal engine, behavioral engine `INCOMPATIBLE_RUNTIME`); Models page reports DEGRADED registry, 7 registered, 0 verified artifacts, 1 unavailable | `screenshots/full_run/16_system_health_degraded_honest.png`, `17_system_health_pipeline_services.png`, `19_models_registry_status.png` |
| A1.16 | **Console authentication & RBAC** | Login as `analyst@aegis-demo.local` (ADMIN, org "AEGIS Demo Org (Synthetic Data)") through the real login form; token stored and reused | recording logs |
| A1.17 | **Dashboard overview** | Cards show 35 monitored accounts, 89 transactions, high-risk accounts, active alerts, risk distribution (LOW 5 / MOD 19 / ELEV 8 / HIGH 3 / CRIT 0), alert volume, recent alerts, system health | `screenshots/01_dashboard_overview.png` |

### A2. Verified earlier in the v3 evidence pack (not re-run end-to-end in Round 2, cited from repo evidence)

| # | Feature / benchmark | Result | Source |
| :--- | :--- | :--- | :--- |
| A2.1 | Sustained ingestion benchmark (SQLite/WAL laptop profile) | 10 & 25 target TPS sustained; 50/100/250 not sustained (producer plateau ≈ 32–33 TPS) but drained with **0 rows lost**; 1000 TPS **not claimed** | `docs/v3/evidence/2026-12-18-sustained-tps-benchmark.json`, `docs/v3/FINAL_PERFORMANCE_REPORT.md` |
| A2.2 | Event-plane laptop benchmark | Batch ingestion of 25 events median 141.7 ms warm; simulator tick median 258–268 ms; batch drain median 950–1518 ms; 200 events / 217 outbox rows / 0 duplicates, failed or dead letters; batch throughput 25.2 ev/s | `docs/v3/evidence/2026-12-18-v3-event-plane-benchmark.json` |
| A2.3 | Live stack benchmark (disposable PG + Redis + Neo4j + real ML) | 31.0 events/s accepted; batch latency median 725 ms; 306 outbox events drained in 16 rounds (round median 1.37 s, 6.27 ev/s) | `docs/v3/evidence/2026-12-18-live-stack-benchmark.json` |
| A2.4 | Model validation (H-06) | 13/13 tabular artifacts reproduced; serving parity ≤ 4.9e-7; 0 hard label/ID leakage; PaySim metadata findings recorded; composite `stacked_ensemble` NOT_RECOMPUTED | `docs/v3/evidence/2026-12-18-model-validation-v3.json`, `docs/v3/FINAL_MODEL_VALIDATION.md` |
| A2.5 | ULB real-card benchmark | ROC-AUC 0.9788, PR-AUC 0.7699, 10.97 false positives per 1,000 legitimate accounts (65 TP / 10 FN on 56,962 test rows) | `docs/evaluation/RELEASE_METRICS_TABLES.md` |
| A2.6 | GPU benchmark | RTX 4050 CUDA: XGBoost 2.34×, GNN 1.20×, temporal transformer 3.77×; parity max 5.07e-6; VRAM reserved peak 22–24 MB | `docs/v3/evidence/2026-12-18-gpu-benchmark-v3.json`, `docs/v3/FINAL_GPU_BENCHMARK.md` |
| A2.7 | Backup/restore & failure drills | pg_dump/pg_restore 0 rows lost (dump 0.34 s, restore 4.89 s, disposable container proxy); Kafka interruption, Redis AOF restart, outbox crash-lease recovery, Ollama fallback/SSRF drills pass | `docs/v3/evidence/2026-12-18-database-integrity-backup-restore.json`, `docs/v3/evidence/2026-12-18-recovery-drills-v3.json` |
| A2.8 | Live frontend audit | 14/14 routes HTTP 200, 6/6 core interactions, 17/17 interaction groups, 0 page/console errors | `docs/v3/evidence/2026-12-18-live-dashboard-audit.json`, `docs/v3/FRONTEND_FUNCTIONAL_VERIFICATION.md` |
| A2.9 | Test suites & static checks | Vitest 13 files / **69 passed**; backend focused **83 passed / 11 skipped** (env-gated live tests); Ruff E/F + S clean; ESLint 0 errors / 15 pre-existing warnings; `tsc` exit 0 | `docs/v3/FINAL_RELEASE_READINESS.md` (H-14); Round 2 re-run outputs under `evidence/test_results/` |
| A2.10 | XRPL live testnet (read-only) | Polling, cursor clamp, dedupe, unified ingestion/outbox, WebSocket stream, reconnect drill on XRPL Testnet | `docs/v3/evidence/2026-12-18-xrpl-live-testnet.json` |
| A2.11 | Security scans | Secret scan 0 findings (791 files), Bandit/Ruff SAST 0, pip-audit 0, npm production audit 0; 21 dev-tool advisories remain; no image scan / pen test | `docs/v3/evidence/2026-12-18-secret-scan-final.json`, `docs/v3/FINAL_SECURITY_ASSESSMENT.md` |
| A2.12 | Docker Compose hardening (config-level) | Base + named profiles validate; `graph` profile lifecycle verified; other optional profile lifecycles not run | `docs/v3/FINAL_RELEASE_READINESS.md` (H-08) |

## B. Implemented but not verified in Round 2

| # | Feature | Status / note |
| :--- | :--- | :--- |
| B.1 | Batch CSV scoring page (`/batch-scoring`) and API | Present in repo and previously exercised; not shown in the Round 2 video |
| B.2 | Data Import UI (`/data-import`), Accounts, Transactions, Batch Scoring routes | Reachable in the console; not demonstrated in Round 2 |
| B.3 | Dossier / regulatory export (PDF, CSV, JSON) | Present in UI; **disabled in demo mode** by design because data is synthetic (honest guard) |
| B.4 | SSE live stream on Live Monitoring | UI showed "SSE connected" after snapshot refresh; deep SSE/reconnect verification not repeated in Round 2 (polling fallback was in use) |
| B.5 | Threat-memory and graph-correlation layers inside the investigation | Pipeline trace shows `COMPLETED` with inputs, but several fusion inputs report "Signal missing"; not independently validated in Round 2 |
| B.6 | XRPL connector in this profile | Flags off in `demo_env.ps1`; earlier testnet verification (A2.10) not re-run |
| B.7 | Kafka consumer group, Redis feature store, Neo4j projection, ClickHouse analytics, TimescaleDB shadow | Previously verified in v3 with disposable containers; none running in Round 2 profile |

## C. Partially implemented / degraded

| # | Area | What works | What is degraded / missing |
| :--- | :--- | :--- | :--- |
| C.1 | **Deep multi-layer pipeline** | Ingestion, rules/anomalies, behavioral fallback, graph correlation, SHAP, fusion, dossier stages complete (trace in screenshot `12`); 77-row baseline produced 11 anomalies, 17 suspicious networks, 3 verified alerts | Model registry **DEGRADED**: `temporal_transformer` **UNAVAILABLE** (artifact torch runtime 2.11.0+cu128 vs runtime 2.14.1+cu126); `champion_supervised_v2`, `behavioral_isolation_forest`, `gnn_hybrid_sage_gat` degraded; fusion strategy `FALLBACK_SUPPORTING_ONLY`; investigation result **ABSTAIN_HUMAN_REVIEW** |
| C.2 | **Graph page** | One-hop bounded exploration from SQLite works (14 accounts / 16 links) | Neo4j projection not running; GNN deep layers unavailable; page discloses bounded view |
| C.3 | **PaySim model artifacts** | Live scoring works; synthetic-benchmark warning shown in UI | Documented model-card findings: balance-column usage vs prose, stale embedded metadata, PR-AUC inflated by `full_drain_flag` artifact; requires retrain/metadata refresh before any staging use |
| C.4 | **Investigation worker** | Stock investigation manager + store + stage pipeline executed the job in 172 ms (recorded take) | Executed by local asyncio leased worker instead of Celery/Redis; excluded layers reported honestly |
| C.5 | **Distributed deployment profile** | `docker-compose.yml`, Dockerfiles and staging docs exist in repo | Not started or verified in Round 2 (no container runtime); not claimed as Round 2 evidence |
| C.6 | **CI/CD** | Workflows updated in repo; local equivalents run | Hosted GitHub Actions not executed; results are local-only |

## D. Not implemented (not claimed)

| # | Item | Note |
| :--- | :--- | :--- |
| D.1 | Live hosted deployment URL | None exists; local loopback only. `vercel.json` is present but no deployment was made. |
| D.2 | Real bank / UPI / NEFT / card-network integration or customer data | None; synthetic + public datasets only |
| D.3 | Autonomous adverse action (freeze account, block payment, close case) | Deliberately absent; analyst-review indicators only; human records the decision |
| D.4 | Production / banking-grade certification, regulatory compliance sign-off | Not claimed; "Conditional Staging Ready — verified local candidate" is the ceiling |
| D.5 | Independent penetration test, container image scan, managed WAF/SIEM/secret store | Not done; listed as gaps |
| D.6 | TimescaleDB cutover or dual-write | Not attempted; requires separate approval and rehearsal |
| D.7 | Mobile app / HA multi-region deployment | Not built |
| D.8 | AI narration / avatars in the demo video | Not used; silent screen recording with written voice-over script |

## E. Blocked by environment (this Windows laptop, 28 Dec 2026)

| # | Component | Blocker |
| :--- | :--- | :--- |
| E.1 | Docker / Docker Compose profiles | No container runtime available on this host |
| E.2 | Redis / Celery workers, Celery beat | Broker not running; local worker fallbacks used and disclosed |
| E.3 | PostgreSQL 16 (+ pgvector) | Not running; SQLite demo profile used |
| E.4 | Neo4j 5, ClickHouse 24.8, TimescaleDB, Kafka/Redpanda | Not running; flags off in demo profile |
| E.5 | Heavy deep-model runtime alignment (torch 2.14.1+cu126 vs artifact 2.11.0+cu128) | Artifacts incompatible with current runtime → registry DEGRADED (reported, not hidden) |
| E.6 | Hosted GitHub Actions CI | Not executed from this host; local equivalents only |
| E.7 | Staging deployment | No staging host/credentials provided; prerequisites listed in `docs/v3/FINAL_RELEASE_READINESS.md` §4 |
| E.8 | `ffprobe` binary | Could not be downloaded on this network; video verified with `ffmpeg -i`, full decode and a custom MP4 box parser (see `video/VIDEO_RECORDING_VERIFICATION.md`) |

---

**Cross-check:** the same classification is reflected in `03_TECHNOLOGY_STACK.md`, `10_VERIFIED_BENCHMARKS.md`, `12_GITHUB_READINESS_REPORT.md`, the root `README.md`, and the closing card of the demo video.
