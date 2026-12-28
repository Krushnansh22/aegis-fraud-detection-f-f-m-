# Benchmark Evidence — Map

These are **verbatim copies** of the dated raw v3 evidence files (18 Dec 2026) from `docs/v3/evidence/`, bundled here so a judge can follow `10_VERIFIED_BENCHMARKS.md` inside the Round 2 folder. The originals remain untouched under `docs/v3/evidence/`.

| File | Backs the claim | Key numbers |
| :--- | :--- | :--- |
| `2026-12-18-sustained-tps-benchmark.json` | Sustained ingestion envelope (SQLite/WAL laptop profile) | 10 & 25 TPS sustained; 50/100/250 not sustained (producer ≈ 32–33 TPS) but drained 0 loss; 1000 TPS not claimed |
| `2026-12-18-v3-event-plane-benchmark.json` (+ `.md`) | Batch ingestion, simulator ticks, consumer drain | Ingestion 25-event batch median 141.7 ms warm; tick 258–268 ms; batch drain 950–1518 ms; 200 events / 217 outbox rows / 0 duplicates, failed or dead-letter; 25.2 ev/s |
| `2026-12-18-live-stack-benchmark.json` | Live stack with disposable PostgreSQL + Redis + Neo4j + ML (not the Round 2 profile) | 31.0 events/s accepted; 306 outbox events, 16 rounds, 6.27 ev/s incl. scoring/audit |
| `2026-12-18-model-validation-v3.json` | Independent re-scoring of persisted tabular models | 13/13 reproduced; parity ≤ 4.9e-7; 0 hard leakage; PaySim findings; composite NOT_RECOMPUTED; per-dataset metrics |
| `2026-12-18-gpu-benchmark-v3.json` | GPU vs CPU workloads (RTX 4050 Laptop) | XGBoost 2.34×, GNN 1.20×, temporal transformer 3.77×; parity max 5.07e-6; VRAM peak reserved 22–24 MB |
| `2026-12-18-database-integrity-backup-restore.json` | PostgreSQL 16 backup/restore drill (disposable container) | 0 rows lost; dump 0.34 s / restore 4.89 s; digests + alembic + audit chain identical |
| `2026-12-18-recovery-drills-v3.json` | Failure drills | PostgreSQL outage/restart, Kafka interruption, outbox crash-lease, Ollama fallback/SSRF |
| `2026-12-18-live-dashboard-audit.json` | Live console functional audit | 14/14 routes, 6/6 interactions, 17/17 interaction groups, 0 console/page errors |

**Round 2 recording measurements** (36 decisions, 6 flagged, 6 alerts, 172 ms investigation, audit VERIFIED) come from the live local run, not from these files — see `../runtime_verification/`.

**Caveats:** single 16 GB Windows laptop; short stages; nearest-rank percentiles over small samples; public/synthetic data only. None of these files is a production SLO or a banking-grade accuracy claim.
