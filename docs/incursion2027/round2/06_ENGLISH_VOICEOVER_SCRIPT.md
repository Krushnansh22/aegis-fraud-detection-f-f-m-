# 06 — English Voice-over Script (primary)

**For:** `video/AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4` (4:30.00, 1920×1080, 30 fps, H.264, silent).
**Synced to:** the exported video timestamps in `05_DEMO_VIDEO_TIMELINE.md` and `video/AEGIS_VOICEOVER_TIMESTAMPS.srt`.
**How to use:** read at a calm pace (≈ 115–125 words per minute). The MP4 has no audio track; if the submission form allows narration, record this script with a human voice and mux it — **do not use AI speech**. If the form requires silent video, submit the MP4 as is.
**Snapshot honesty:** the script matches what is on screen (final take: 36 stream decisions, 6 flagged, 6 alerts, investigation 172 ms, case `CASE-ML-PAYSIM-203B706D`, audit 26 chained events on the audit screen).

---

## Script (timestamped)

**[0:00 – 0:20 · Title & agenda card]**
Hi, we're Team Wandenreich, and this is AEGIS version three — our working prototype for tracing mule-account networks. In the next four and a half minutes you'll see the real application running locally on synthetic data: a transaction stream, real machine-learning scoring, a mule-hub graph, an investigation that asks a human to decide, and an audit chain we re-verify at the end. Everything is labelled synthetic, and nothing here is a production or bank deployment.

**[0:20 – 0:40 · Overview — dashboard]**
Meet the seeded workspace: thirty-five accounts, eighty-nine transactions, three verified baseline alerts, and twelve prior-day legitimate payments already scored with zero flags. The dashboard reads straight from the database; nothing is mocked. Notice the banner in the header: scores prioritize investigations — they are not calibrated fraud probabilities.

**[0:40 – 1:20 · Live Monitoring]**
Live Monitoring follows the prior-day stream. Outbox status is operational, there are no dead letters, and the refresh keeps the snapshot current. Under Technical diagnostics we can see raw snapshot metadata. Filtering to transaction-ingested shows twelve captured events, each expanding to its ledger fields. On the right, Monitoring evidence lists twenty analyst-review evidence cards recorded by the consumer. Below, we load the account risk timeline for a legitimate customer and see the two transactions and the evidence behind them.

**[1:20 – 2:00 · Detection & Scoring — simulator ticks, then live scoring]**
Now the day-of wave. The simulator holds a twenty-four-event mule scenario, running at zero of twenty-four. First tick: twelve legitimate payments. The outbox runner picks them up, the stock consumer records monitoring evidence, and the ML service scores them — twenty-four cumulative decisions, still zero flags. Second tick: twelve events, including full-drain transfers, a hub sweep and a cash-out. Within seconds we reach thirty-six decisions: six flagged, six alerts. Then Live Scoring: one PaySim event through the real ML service returns one hundred percent, critical, with full-drain flag as the top driver. The screen also warns us that PaySim scores are inflated by that simulator artifact.

**[2:00 – 2:40 · Graph — mule hub]**
Graph Network Correlation explores one hop around the mule hub. Fourteen accounts and sixteen links appear: collectors, victims and cash-out accounts. We zoom, fit the view, and the page is explicit that this is a bounded view, not the whole customer network.

**[2:40 – 3:20 · Investigation — alert to decision]**
In Alerts, six new continuous-ML alerts sit above the three verified baseline alerts. From the flagged rows we create a case for the hub sweep, open it, and see the case evidence and the synthetic-benchmark notice. On the Investigation results tab we target the mule hub and run the twelve-stage pipeline. It finishes in about a fifth of a second. The fusion layer abstains: several deep layers are unavailable in this runtime, so it recommends human review instead of an automated decision. We look at the stage trace, the evidence verification, and threat-memory matches. Then the analyst confirms the mule as a true positive. The case becomes resolved, and the timeline records the case, the evidence and the completed investigation.

**[3:20 – 3:50 · Architecture — six diagrams]**
These diagrams show how the pieces fit: the four local processes, the event path from tick to alert, the two scoring paths with their honest boundary, the investigation workflow, the data model, and exactly what is enabled — or deliberately off — in this profile.

**[3:50 – 4:15 · Validation & Scalability — honest health, audit, models]**
System Health is honest: the temporal and behavioral engines are degraded, and Kafka, the feature store, Neo4j and ClickHouse are disabled here. The Audit page re-verifies the hash chain: VERIFIED, with the case-decision and investigation events visible. Signing is not configured, and the page says so. Models reports DEGRADED: seven registered, zero verified artifacts.

**[4:15 – 4:30 · Closing card]**
Everything you saw ran locally on synthetic data: no bank integration, no autonomous decisions, and no production claim. The repository, evidence and voice-over script are in the Round 2 folder. Thank you.

---

## Delivery notes

- **Total word count:** 596 words (measured by script; target 500–600). At 270 s that is ≈ 132 wpm — brisk but comfortable for a technical narration; breathe at every bold timestamp.
- **Pronunciation:** "AEGIS" = EE-jis; "PaySim" = PAY-sim; "SHAP" = SHAP (rhymes with "map"); "mule" as in animal.
- **Pauses:** take a breath at each bold timestamp; the longest continuous read is 0:40–1:20 (40 s) — split it at the semicolons.
- **No AI voice:** the script is text for a human speaker. Do not generate synthetic narration.
- **If timings must stay intact:** do not add or remove sentences without re-checking the chapter start times; the next chapter's lower-third appears at 0:40, 1:20, 2:00, 2:40, 3:20, 3:50 and 4:15.
- **If a form limits to 3 minutes:** cut the Architecture paragraph (3:20–3:50) and the Monitoring detail (0:40–1:20) — not recommended; the 4:30 video is within the 3–5 min rule.
