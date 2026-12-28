# Runtime Verification Captures (Round 2 recording, 28 Dec 2026)

Captured with `capture_final_state.py` (read-only HTTP GETs + read-only SQLite queries) immediately after the final recording take, plus `seed_state.json` derived read-only from the seeded snapshot restored before each take.

| File | Content |
| :--- | :--- |
| `seed_state.json` | Seeded snapshot: 35 accounts · 89 transactions · 3 verified alerts · 0 cases · 12 continuous-ML decisions (0 flagged) · runs (prior-day COMPLETED 12/12, wave RUNNING 0/24) |
| `00_health_ready.json` | `/health/ready`: READY, SQLite 3.53.1, model registry DEGRADED (4 degraded, 1 unavailable, 0 verified artifacts) |
| `01_overview_after.json` | Post-recording overview: 52 accounts, 113 transactions, 9 active alerts, 0 open cases, risk breakdown |
| `02_continuous_status_after.json` | `total_decisions=36`, `flagged=6`, `alerts_created=6`, `counts.SCORED=36`, threshold 60, dataset paysim, deep off, review notice |
| `03_continuous_decisions_summary.json` | Per-decision summary (score, flagged, band, threshold, alert_id) |
| `04_ml_alerts_flagged.json` | Flagged ML alerts (7 rows: 6 stream with `SYN-STR-013..018`, 1 realtime), case id attached to `SYN-STR-017` |
| `05_simulator_runs.json` | Simulator runs after recording (wave COMPLETED 24/24, prior-day COMPLETED 12/12) |
| `06_live_snapshot_outbox_monitoring.json` | Outbox + monitoring snapshot, event/evidence counts (snapshot captured 1 freshly queued audit row pending; runner published it seconds later) |
| `07_monitoring_evidence_recent.json` | 72 evidence rows summary (entity, type, source, summary) |
| `08_timeline_legit001.json` | Account risk timeline for `SYN-ACC-LEGIT-001` (2 events + 2 evidence) |
| `09_timeline_hub.json` | Account risk timeline for `SYN-ACC-MULE-HUB-01` |
| `10_cases_list.json` / `11_case_detail.json` | Case `CASE-ML-PAYSIM-203B706D`, RESOLVED, `final_decision=TRUE_POSITIVE`, source `ml_score`, evidence JSON with SHAP drivers |
| `12_case_timeline.json` | Raw API response for the timeline endpoint without the required `account_id` query (HTTP 422) — kept as captured; the UI timeline is rendered client-side from case + investigation jobs (see `13_case_investigations.json`) |
| `13_case_investigations.json` | Investigation job `3e8c69c4-…`: COMPLETED, `elapsed_ms=172.0`, 12 stages, `case_id=CASE-ML-PAYSIM-203B706D`, account `SYN-ACC-MULE-HUB-01` |
| `14_audit_verify.json` | `/audit/verify`: **VERIFIED**, 28 events (seq 1–28), 0 signed, 0 anchored checkpoints, `first_broken_seq=null`, head hash `46a5730455f2…d3b1` |
| `15_audit_events_summary.json` | Audit event list summary (action/entity/outcome/timestamp) |
| `16_db_table_counts.json` | Direct read-only SQLite counts: 52 accounts · 113 transactions · 9 alerts (6 continuous CRITICAL + 3 multi-layer HIGH) · 1 case RESOLVED/TRUE_POSITIVE · 1 investigation job local 172 ms · outbox 36 `transaction.ingested` + 28 `audit.event.appended` · 72 `mule_evidence` · 37 `ml_scored_events` (36 stream: 6 flagged; 1 realtime: 1 flagged) · 36 `continuous_ml_decisions` (30 LOW / 6 CRITICAL flagged) · 25 → 28 audit events · 0 checkpoints |

**Note on counts over time:** the capture script logs in once, which itself appends an `AUTH_LOGIN` audit event; the Audit screenshot in the video was taken slightly earlier (26 chained events). The outbox row pending in `06_…json` was published by the runner within 1 s; the final SQLite check after capture showed **64 PUBLISHED, 0 pending, 0 dead letters** (`transaction.ingested` 36 + `audit.event.appended` 28).
