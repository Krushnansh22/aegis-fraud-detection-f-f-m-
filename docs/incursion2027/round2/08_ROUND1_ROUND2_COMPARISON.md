# 08 — Round 1 → Round 2 Comparison

**Round 1 — Idea Submission** (deck: `C:\Users\ADMIN\Downloads\AEGIS_INCURSION_2027_FINAL_REDESIGNED.pptx`, PDF sha256 `CA6763…CABFA`, 8 slides, 20 Dec 2026; original files remain untouched).
**Round 2 — Working Prototype Demo** (this package; recorded 28 Dec 2026; submission deadline 31 Dec 2026, 23:59 IST).

---

## 1. One-line shift

| | Round 1 | Round 2 |
| :--- | :--- | :--- |
| **What we submitted** | An idea and architecture on slides: *what AEGIS would do* | A running local prototype recorded end-to-end: *what AEGIS actually does, and what it does not* |
| **Primary artefact** | 8-slide redesigned deck | 4:30 silent 1080p30 screen recording of the real app + voice-over scripts + evidence pack + updated deck + hardened README |
| **Claim ceiling** | "Conditional Staging Ready — verified local candidate" | Same ceiling, **re-scoped and re-verified**: nothing promoted to staging/production; degraded/disabled components declared on screen |

## 2. What changed, area by area

| Area | Round 1 (deck) | Round 2 (verified in this round) | Where to check |
| :--- | :--- | :--- | :--- |
| **Proof** | Static slides; claim relied on Dec 18 v3 evidence pack | **Recorded live run**: simulator ticks → outbox → real ML `/score` → 36 stream decisions, 6 flags, 6 alerts; live single-event score 100% Critical with SHAP drivers | `video/AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4`, `evidence/runtime_verification/` |
| **Demo data** | "Synthetic benchmark data only" note | Deterministic **SYN-*** fixtures: baseline 77 rows (35 accounts), prior-day 12 legitimate payments, day-of 24-event mule wave; seeded snapshot + restore for retakes | `demo/build_fixture.py`, `demo/fixtures/`, `evidence/runtime_verification/seed_state.json` |
| **Event path** | "Celery workers scale out · optional Kafka · Redis feature store · Neo4j traces" | Same architecture in repo, but in Round 2 the **stock unified ingestion + outbox + consumer** runs with a **local outbox runner** (documented stand-in for Celery because Redis is absent); ML service is called by real HTTP | diagrams `architecture/02_…`, `docs/incursion2027/round2/demo/outbox_runner.py` |
| **Live Monitoring** | Described as a feature | Shown on screen: stream health, outbox status, diagnostics, event-type filter, 12 stream events, 20 monitoring-evidence cards, account risk timeline for `SYN-ACC-LEGIT-001` (2 events + evidence) | screenshots `02`–`04` |
| **Detection honesty** | "PaySim scores inflated by simulator artifact" in fine print | **On-screen warnings**: Live Scoring shows "Partial Feature Completeness (0%)" and "Synthetic Benchmark Warning"; Models page shows **DEGRADED**, 7 registered, 0 verified artifacts, 1 unavailable; System Health lists degraded services | screenshots `07`, `16`, `17`, `19` |
| **Investigation** | "One case file — cluster, evidence, analyst notes"; "human decides" | Recorded: alert → Create case (CASE-ML-PAYSIM-…) → Run investigation for `SYN-ACC-MULE-HUB-01` → **ABSTAIN_HUMAN_REVIEW**, "fusion layer abstained", excluded/incompatible layers named → **Confirm mule (true positive)** → RESOLVED → Timeline tab | screenshots `09`–`15` |
| **Audit** | "tamper-evident hash chain" | Recorded `/audit` → **Re-verify chain** → **VERIFIED**, with `CASE_DECISION`, `INVESTIGATION_COMPLETED` entries visible; page honestly shows **0 Ed25519-signed, 0 anchored checkpoints** (signing not configured) | screenshot `18`, `14_audit_verify.json` |
| **Graph** | "mule clusters found in the graph; Neo4j traces" | Graph page explored `SYN-ACC-MULE-HUB-01` → **14 accounts · 16 links**; page discloses bounded one-hop view; Neo4j not running; GNN layers degraded | screenshot `08` |
| **Distributed services** | Presented as part of the technical approach (PG 16, Redis 7, Neo4j 5, ClickHouse 24.8, TimescaleDB, Kafka; verified with disposable containers on Dec 18) | **Not running** in the Round 2 local SQLite profile (no container runtime on the host). Kept as v3 evidence only; **not claimed for Round 2** | `03_TECHNOLOGY_STACK.md` §5, `04_VERIFIED_FEATURES.md` E |
| **XRPL** | Listed as a transaction source (Testnet) | Connector exists and Dec 18 testnet evidence stands; **flags off** in the demo profile, not shown in the recording | `04_VERIFIED_FEATURES.md` B.6 / E |
| **Performance** | 25 TPS sustained · 50–250 drained, not sustained · 1000 TPS not claimed · 31 ev/s live stack | Unchanged v3 numbers, repeated with caveats; Round 2 adds **no** new load test and does not claim capacity from the demo | `10_VERIFIED_BENCHMARKS.md` |
| **Model quality** | 13/13 parity ≤ 4.9e-7, 0 leakage; ULB ROC-AUC 0.979, ~11 FP / 1k legit | Same numbers; PaySim metadata findings and `NOT_RECOMPUTED` composite explicitly listed; BAF ≈ 0.20 / IEEE-CIS ≈ 0.52 / IBM AML ≈ 0.38 PR-AUC stated | `10_VERIFIED_BENCHMARKS.md` §D |
| **Security** | SAST/secret scan/dependency audits from Dec 18 | Re-run secret scan + focused tests on the final working tree for Round 2; outputs in `evidence/security_checks/` and `evidence/test_results/`; dev-tool npm advisories still disclosed | `12_GITHUB_READINESS_REPORT.md` |
| **Presentation** | 8-slide Round 1 deck (final) | **Separate** updated deck `presentation/AEGIS_INCURSION_2027_R2_UPDATED.pptx` + outline; Round 1 files untouched | `presentation/` |
| **README / repo** | v2.0.0 README (696 lines, mojibake headings, outdated "enterprise production" framing) | Rewritten **v3.0.0 Round 2 README** with 20 sections, verified numbers only, explicit limitations, links to Round 2 docs; **pushed to `main` 28 Dec 2026** (commit `ee63b82`, merge `c6dbc5e`, PR #4) | root `README.md`, `12_GITHUB_READINESS_REPORT.md` |
| **Video** | None | 4:30 silent MP4 (H.264, 1920×1080, 30 fps, 16:9, no audio), raw clips archived, SRT timestamps, English + Hinglish scripts, verification report | `video/` |

## 3. What did **not** change (deliberately)

- **Architecture and claim ceiling**: no rebuild, no new product features, no autonomous decisions, no real-bank integration.
- **Honest limits**: synthetic/public data only; "Conditional Staging Ready — verified local candidate"; not production or banking-grade.
- **Round 1 files**: original PPTX/PDF and datasets/models/evidence were not overwritten or deleted.
- **Push record (28 Dec 2026):** after explicit owner approval, commit `ee63b82` was pushed to `fix/audit-findings-v1` and merged to `main` via PR #4 (`c6dbc5e`); raw WebM clips and `.runtime/` stay untracked; no tag or release was made.

## 4. Message to judges (short)

> In Round 1 we showed the idea and the verified evidence behind it. In Round 2 we ran the real console on a deterministic synthetic scenario and recorded exactly what happened — including the parts that are degraded or unavailable in this environment. The demo is small on purpose; it is real.

## 5. Known deltas a reviewer might notice

| Delta | Explanation |
| :--- | :--- |
| Recording shows **SQLite** and **local worker** where Round 1 slides named PostgreSQL/Redis/Celery | Environment limitation (no Docker on host); local fallbacks are stock code paths documented in `demo/` and shown in System Health as "local async worker" / "Disabled" for optional stores |
| Round 1 deck said "Neo4j traces"; Round 2 graph page says "NetworkX engine" | Neo4j projection disabled in this profile; graph page is the repository's SQLite-backed bounded explorer |
| Round 1 deck fine print on PaySim vs Round 2 on-screen warnings | Round 2 surfaces the same caveat directly in the UI and in the video; no change in underlying model artifacts (retrain remains a follow-up) |
| Audit: "tamper-evident hash chain" vs "0 signed / 0 anchored" | Signing key and external anchor are genuinely not configured in the demo profile; the hash chain verifies cleanly, signatures do not exist — both are shown |
