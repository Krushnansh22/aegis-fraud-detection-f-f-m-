# Screenshots — Index

All screenshots were captured by Playwright at **1920×1080** from the live, locally running console during the Round 2 recording session (28 Dec 2026) — real UI state, synthetic data only, cursor overlay visible (part of the recording page). Nothing is hand-edited.

## Canonical set (8 named PNGs, top level)

| File | What it shows | Source shot |
| :--- | :--- | :--- |
| `01_dashboard_overview.png` | Dashboard scrolled to charts + recent alerts: 3 verified alerts, risk distribution LOW 5 / MOD 19 / ELEV 8 / HIGH 3 / CRIT 0, System health DEGRADED (temporal + behavioral attention) | `full_run/01_dashboard_overview.png` |
| `02_live_monitoring_health.png` | Live Monitoring top: Stream & processing health OPERATIONAL, SSE connected, pending 0/0, dead letters 0/0, last event 53 s ago (prior-day stream) | `full_run/02_live_monitoring_health.png` |
| `03_live_monitoring_evidence_timeline.png` | Live Monitoring scrolled: 12 `transaction.ingested` events and Account risk timeline for `SYN-ACC-LEGIT-001` — Events (2): SYN-PRE-009 and SYN-PRE-001 | `full_run/04_live_monitoring_account_timeline.png` |
| `04_detection_simulator_ticks_completed.png` | Simulator after both ticks: "Tick emitted a bounded batch (COMPLETED)", run counts COMPLETED 2, wave run COMPLETED 24/24, prior-day run COMPLETED 12/12 | `full_run/06_simulator_ticks_completed.png` |
| `05_detection_live_scoring_shap.png` | Live Scoring (PaySim, realtime): 100.0% Critical / Flagged Alert, partial feature completeness + synthetic benchmark warnings, top drivers `full_drain_flag` +99.6% | `full_run/07_live_scoring_shap.png` |
| `06_graph_mule_network.png` | Graph Network Correlation: Focus `SYN-ACC-MULE-HUB-01`, 14 accounts · 16 links, bounded-view notice, risk legend | `full_run/08_graph_mule_network.png` |
| `07_investigation_decision_recorded.png` | Case workbench after Confirm mule: banner "Case decision recorded: TRUE_POSITIVE. Feedback queued for review.", case RESOLVED / TRUE_POSITIVE, Investigation complete in 172 ms · 12 pipeline stages, ABSTAIN / ABSTAIN_HUMAN_REVIEW | `full_run/14_case_decision_recorded.png` |
| `08_validation_audit_verified.png` | Audit — Cryptographic Audit Trail: VERIFIED, 26 chained events, 0 Ed25519 signed, 0 anchored checkpoints, rows #26 CASE_DECISION, #25 INVESTIGATION_COMPLETED, #24 INVESTIGATION_STARTED, #23 CASE_CREATED_FROM_ML_ALERT | `full_run/18_audit_chain_verified.png` |

## Full run capture (`full_run/`, 19 shots)

| File | Content |
| :--- | :--- |
| `01_dashboard_overview.png` | Dashboard overview (initial state) — canonical 01 source |
| `02_live_monitoring_health.png` | Live Monitoring health tiles — canonical 02 source |
| `03_live_monitoring_evidence.png` | Live Monitoring filtered to `transaction.ingested` (12 events) + Monitoring evidence (20 cards) |
| `04_live_monitoring_account_timeline.png` | Account risk timeline for `SYN-ACC-LEGIT-001` — canonical 03 source |
| `05_simulator_tick1.png` | Wave run after tick 1: RUNNING, emitted 12/24, Tick now button visible |
| `06_simulator_ticks_completed.png` | Wave run after tick 2: COMPLETED 24/24 — canonical 04 source |
| `07_live_scoring_shap.png` | Live Scoring result — canonical 05 source |
| `08_graph_mule_network.png` | Graph hub explore — canonical 06 source |
| `09_alerts_live_ml_case.png` | Alerts page: Live ML Scored Alerts & History, 7 flagged rows (6 stream + 1 realtime), target row shows "Open CASE-ML-PAYSIM-203B706D" |
| `10_case_overview.png` | Case page Overview tab: ML CRITICAL Alert (paysim): score 1.0000, synthetic benchmark notice, SHAP drivers |
| `11_case_investigation_result.png` | Investigation results: 172 ms · 12 pipeline stages, ABSTAIN / ABSTAIN_HUMAN_REVIEW, fusion abstained notice |
| `12_case_investigation_trace.png` | Evidence fusion (missing/excluded layers, `FALLBACK_SUPPORTING_ONLY`, excluded temporal transformer) + pipeline execution trace tiles |
| `13_case_investigation_evidence.png` | Evidence verification VERIFIED (5/5 assertions), threat memory corroboration, SHAP heuristic fallback, intelligence brief, Confirm mule button |
| `14_case_decision_recorded.png` | Decision recorded & RESOLVED / TRUE_POSITIVE — canonical 07 source |
| `15_case_timeline.png` | Timeline tab: Case created (CASE-ML-PAYSIM-203B706D · Resolved), Case updated, Evidence attached, Investigation completed |
| `16_system_health_degraded_honest.png` | System Health DEGRADED: temporal engine, behavioral engine (`INCOMPATIBLE_RUNTIME`, sklearn artifact 1.9.0 vs runtime 1.10.0), job queue local async worker, event outbox OPERATIONAL |
| `17_system_health_pipeline_services.png` | System Health scrolled: Kafka / feature store / Neo4j graph / ClickHouse Disabled; audit trail SHA-256 hash chain (unsigned, 0 checkpoints, local_file) |
| `18_audit_chain_verified.png` | Audit verify — canonical 08 source |
| `19_models_registry_status.png` | Models: DEGRADED, 7 registered, 0 verified artifacts, 1 unavailable, 3 used in fused score, drift PSI 4.611 / alerts 7, `INCOMPATIBLE_RUNTIME` |
