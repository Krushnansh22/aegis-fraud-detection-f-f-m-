# 10 — Verified Benchmarks & Measured Evidence

**Rules for this page**
- Every row names a **raw source file** in this repository. Numbers were not re-typed from memory; they are copied from the cited evidence and re-checked on 28 Dec 2026.
- Each row states the **environment** and **limitations**. Nothing here is a production SLO, a capacity guarantee, or a banking-grade efficacy claim.
- No row is counted twice: earlier v3 evidence is labelled **v3 evidence (Dec 18, 2026)**; what was measured live during the Round 2 recording is labelled **Round 2 recording (Dec 28, 2026)**.

---

## A. Round 2 recording — measured live on the local SQLite demo profile

Host: Windows 11 laptop, local loopback, SQLite 3.53.1 (WAL) demo database, ML inference service on :8080, API on :8000, Next.js standalone on :3000, local outbox runner polling every 1 s. Synthetic `SYN-*` data only. Raw captures: `evidence/runtime_verification/*.json`, `video/raw_clips/`, `evidence/recording_logs/`.

| Metric | Result | Source |
| :--- | :--- | :--- |
| Seeded state before recording | 35 accounts · 89 transactions · 3 verified baseline alerts · 0 open cases · 12 continuous-ML decisions (0 flagged) · wave run `RUNNING 0/24` | `evidence/runtime_verification/seed_state.json` |
| Prior-day legitimate stream | 12 events scored → **0 flagged**, 0 alerts; monitoring evidence 20 cards; 12 `transaction.ingested` events visible in Live Monitoring | `evidence/recording_logs/full_run_console.log`, `screenshots/02_live_monitoring_health.png`, `03_live_monitoring_evidence_timeline.png` |
| Day-of wave tick 1 | 12 events emitted (12/24) → cumulative 24 stream decisions, **0 flagged** | `evidence/recording_logs/retake3_detection_investigation_validation.log`, `02_continuous_status_after.json` |
| Day-of wave tick 2 | 12 events emitted (24/24, COMPLETED) → cumulative **36 decisions, 6 flagged, 6 alerts** | `02_continuous_status_after.json`, `16_db_table_counts.json` |
| Live single-event score (PaySim preset, realtime) | score 1.0 → **100.0% Critical**; top driver `full_drain_flag` (+99.6% relative); 1 realtime `ml_scored_events` row (flagged), not counted as a stream decision | `screenshots/05_detection_live_scoring_shap.png`, `16_db_table_counts.json` |
| Final state after recording | 52 accounts · 113 transactions · 9 alerts (6 `CONTINUOUS_ML_TRANSACTION_RISK` CRITICAL + 3 `MULTI_LAYER_MULE_RISK` HIGH) · 1 case `CASE-ML-PAYSIM-203B706D` `RESOLVED` / `TRUE_POSITIVE` · outbox **64 PUBLISHED** (36 `transaction.ingested` + 28 `audit.event.appended`), 0 pending / 0 dead letters · 72 monitoring evidence rows · 37 `ml_scored_events` rows (36 stream: 6 flagged; 1 realtime: 1 flagged) | `evidence/runtime_verification/16_db_table_counts.json`, `06_live_snapshot_outbox_monitoring.json` |
| Continuous-ML decisions by band | LOW 30 (0 flagged) · CRITICAL 6 (6 flagged) | `16_db_table_counts.json` |
| Investigation job | Local leased worker, status COMPLETED, `execution_backend=local`, **elapsed 172 ms**, 12 pipeline stages; recommendation `ABSTAIN_HUMAN_REVIEW` (fusion abstained) | `evidence/runtime_verification/13_case_investigations.json`, `screenshots/full_run/11`–`12` |
| Graph exploration | `SYN-ACC-MULE-HUB-01` → **14 accounts · 16 links** (bounded one-hop view) | `screenshots/06_graph_mule_network.png` |
| Audit chain | status **VERIFIED**, **28 chained events** at final capture (seq 1–28; 26 on screen during the recording), 0 Ed25519-signed, 0 anchored checkpoints, head hash `46a5730455f2…d3b1`, `first_broken_seq=null` | `evidence/runtime_verification/14_audit_verify.json`, `screenshots/08_validation_audit_verified.png` |
| Model registry / health (honest) | 7 models; DEGRADED: `champion_supervised_v2`, `behavioral_isolation_forest`, `temporal_transformer`, `gnn_hybrid_sage_gat`; UNAVAILABLE: `temporal_transformer`; verified artifacts 0 | `00_health_ready.json`, `screenshots/full_run/16`, `17`, `19` |

**Limitations for section A:** one laptop, one synthetic scenario, small numbers (36 stream decisions), no concurrency/load test in this profile, model registry degraded. This demonstrates the workflow end-to-end; it does **not** measure capacity or real-world accuracy.

## B. v3 evidence — sustained ingestion & event plane (Dec 18, 2026)

Environment: Windows 11 laptop, 12 logical / 8 physical CPU, 15.71 GiB RAM (5.07 GiB available), Python 3.12.14, SQLite 3.53.1 WAL (`synchronous=NORMAL`), Redis/Neo4j/ClickHouse/Kafka/ML/continuous-ML disabled; deterministic synthetic records only.

| Metric | Result | Source |
| :--- | :--- | :--- |
| Sustained staged TPS (4 s arrivals, then drain to zero) | **10 TPS: sustained** (40/40 accepted, 80/80 outbox rows, produce 10.13 TPS, drain 107.02 TPS) · **25 TPS: sustained** (100/100, 200/200, produce 24.54 TPS, drain 102.10 TPS) | `docs/v3/evidence/2026-12-18-sustained-tps-benchmark.json`, `docs/v3/FINAL_PERFORMANCE_REPORT.md` |
| 50 / 100 / 250 TPS stages | **NOT sustained in real time** — producer plateaued at 33.08 / 31.85 / 31.97 TPS; backlog grew; every stage drained to zero pending with **0 rows lost / 0 failures / 0 dead letters** | same |
| Supported sustained rate | Highest staged sustained target = **25 TPS** on the SQLite single-event laptop profile. **1000 TPS is not supported or claimed.** | same |
| Ingest latency at 25 TPS | p50 28.7 ms / p95 60.8 ms / p99 96.2 ms; process RSS ≈ 611–616 MB; CPU avg ≈ 39–41 %; VRAM 0 MB | same |
| Unified ingestion batch (25 events) | median 141.7 ms warm (vs 274.8 ms cold); p95 244–370 ms warm | `docs/v3/evidence/2026-12-18-v3-event-plane-benchmark.json` |
| Simulator tick latency | median 258–268 ms; p95 392–801 ms | same |
| Consumer batch drain (limit=25) | median 950–1518 ms; p95 1294–2000 ms; single-event consumer median 85–87 ms; apply avg 39.5 ms / max 234 ms | same |
| Batch event-plane run | 200 events in 8 ticks → 217 outbox rows published, 0 duplicates / failed / dead-letter; batch throughput **25.2 events/s** | same |

**Limitations for section B:** single host, short 4-second stages, nearest-rank percentiles over small samples, SQLite lightweight profile; not a distributed-system capacity claim.

## C. v3 evidence — live stack benchmark (Dec 18, 2026, disposable containers)

Environment: 16 GB Windows laptop + disposable PostgreSQL 16.14, Redis 7.4.9, Neo4j 5-community (heap 512 MB) containers + real ML inference service + API on :8000; 100 synthetic non-fraud transactions (20 warm-up + 4×20 measured), 200 accounts.

| Metric | Result | Source |
| :--- | :--- | :--- |
| Unified ingestion HTTP batch (20 events) | median 725 ms / p50 758 ms / p95 836 ms; throughput **31.0 events/s** accepted | `docs/v3/evidence/2026-12-18-live-stack-benchmark.json` |
| Outbox drain incl. Redis + Neo4j + ML | 306 claimed/published, 16 rounds; round median 1,365 ms / p95 8,201 ms; apply avg 157.2 ms; aggregate 6.27 outbox events/s (includes scoring + audit events) | same |

**Limitations for section C:** not the Round 2 profile; disposable containers on one laptop; small sample; includes scoring/audit event overhead in outbox numbers.

## D. v3 evidence — model validation & detection quality (Dec 18, 2026)

Environment: public / synthetic research datasets only (no licensed or customer data); independent re-scoring via `scripts/validate_models_v3.py`.

| Metric | Result | Source |
| :--- | :--- | :--- |
| Tabular artefacts re-scored | **13 / 13 reproduced**, 0 failed, 0 mismatches; max serving-parity delta **4.9e-7**; **0 hard label/ID leakage** | `docs/v3/evidence/2026-12-18-model-validation-v3.json`, `docs/v3/FINAL_MODEL_VALIDATION.md` |
| BAF (best: xgboost) | PR-AUC 0.1984 · ROC-AUC 0.8954 · F1 0.2838 · Precision@1000 0.307 · Brier 0.01290 · ECE 0.00316 | same |
| IEEE-CIS (best: lightgbm) | PR-AUC 0.5163 · ROC-AUC 0.8977 · F1 0.4270 · Precision@1000 0.863 | same |
| IBM AML (best: lightgbm) | PR-AUC 0.3836 · ROC-AUC 0.9747 · F1 0.4425 · Precision@1000 0.570 | same |
| PaySim (best: lightgbm) — **inflated** | PR-AUC 0.9980 · ROC-AUC 0.9991 · F1 0.9989 — near-perfect because of the synthetic `full_drain_flag` mechanism; not real-world evidence | same |
| Composite artefact `stacked_ensemble` (IBM AML) & GNN checkpoint | **NOT_RECOMPUTED** (require graph/OOF base-model pipeline); report-traceable only | same |
| ULB credit-card benchmark (real public card data, 56,962 test rows, 75 frauds) | ROC-AUC **0.9788**, PR-AUC 0.7699, recall 0.8667, **10.97 false positives per 1,000 legitimate accounts** (TP 65 / FP 624 / TN 56,263 / FN 10) | `docs/evaluation/RELEASE_METRICS_TABLES.md` |

**Limitations for section D:** reproducibility/calibration/hygiene validation, not independent real-world validation; PaySim metadata findings open (balance columns used despite prose; stale embedded metrics); BAF/IEEE-CIS/IBM AML PR-AUC are modest and must not be marketed as banking-grade accuracy.

## E. v3 evidence — GPU, resilience, frontend & tests

| Metric | Result | Source |
| :--- | :--- | :--- |
| GPU benchmark (RTX 4050 Laptop, 6 GB, PyTorch 2.14.1+cu126, XGBoost 3.4.1) | XGBoost BAF 20k rows **2.34×** (86.50 → 36.92 ms; 541,713 rows/s) · Hybrid SAGE/GAT 256 nodes **1.20×** (4.15 → 3.46 ms) · temporal transformer batch 64×32 **3.77×** (11.23 → 2.98 ms); parity max 5.07e-6; reserved VRAM peak 22–24 MB | `docs/v3/evidence/2026-12-18-gpu-benchmark-v3.json`, `docs/v3/FINAL_GPU_BENCHMARK.md` |
| Backup/restore (disposable PostgreSQL 16 container) | **0 rows lost**; pg_dump 0.34 s, pg_restore 4.89 s; content digests, alembic revision and audit chain hashes identical | `docs/v3/evidence/2026-12-18-database-integrity-backup-restore.json` |
| Failure drills | PostgreSQL outage/restart, Kafka interruption + consumer restart, outbox crash-lease recovery (expired lease reclaimed, 0 loss), Redis AOF restart, Ollama fallback + SSRF-block — all pass | `docs/v3/evidence/2026-12-18-recovery-drills-v3.json`, `docs/v3/FINAL_RECOVERY_REPORT.md` |
| Live dashboard audit (built Next.js standalone + real API, seeded SQLite) | **14/14 routes HTTP 200**, 6/6 interactions, 17/17 interaction groups, 0 page/console errors, 0 unexpected 5xx; ML pages checked for non-crash degraded states (ML service not started in that audit) | `docs/v3/evidence/2026-12-18-live-dashboard-audit.json`, `docs/v3/FRONTEND_FUNCTIONAL_VERIFICATION.md` |
| Test suites & static checks (local CI equivalents, Dec 18) | Backend focused **83 passed / 11 skipped** (env-gated live tests); frontend **Vitest 13 files / 69 passed**; Ruff E/F + S clean; ESLint 0 errors / 15 pre-existing warnings; `tsc` exit 0. Re-run results for Round 2 are in `evidence/test_results/` | `docs/v3/FINAL_RELEASE_READINESS.md` (H-14) + Round 2 re-run logs |
| Security tooling (Dec 18) | Secret scan **0 findings** across 791 files; Bandit/Ruff SAST 0; pip-audit 0; npm production audit 0; 21 dev-tool npm advisories remain; SBOMs unsigned; no container scan / independent pen test | `docs/v3/evidence/2026-12-18-secret-scan-final.json`, `docs/v3/FINAL_SECURITY_ASSESSMENT.md`; Round 2 re-run in `evidence/security_checks/` |

## F. Explicitly NOT claimed

- **1000 TPS**, or sustained **50 / 100 / 250 TPS** (those stages offered more than the laptop producer could sustain; they drained with zero loss only).
- Production latency SLOs, multi-node failover, HA, real TLS/reverse-proxy load, or staging RTO/RPO guarantees.
- Banking-grade detection accuracy or real-bank performance; PaySim scores are inflated by design.
- Any live deployment, hosted URL, real-bank/UPI/NEFT/customer data, or autonomous customer action.
- Independent penetration test, container image scan, WAF/SIEM, or managed-WORM backup verification.
- Round 2 profile performance for Redis / Neo4j / ClickHouse / Kafka / TimescaleDB — none were running.

> Cross-references: `04_VERIFIED_FEATURES.md`, `03_TECHNOLOGY_STACK.md`, `docs/v3/BENCHMARK_RESULTS.md`, `docs/v3/FINAL_PERFORMANCE_REPORT.md`, `docs/v3/FINAL_MODEL_VALIDATION.md`, `docs/v3/KNOWN_LIMITATIONS.md`, `evidence/benchmark_results/`.
