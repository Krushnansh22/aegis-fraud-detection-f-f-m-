# 05 — Demo Video Timeline (what happens at each timestamp)

**Final video:** `video/AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4` — **4:30.00**, MP4, H.264 High@L4.1, 1920×1080, 30.0 fps, 8,100 frames, yuv420p, **no audio**. Verified in `video/VIDEO_RECORDING_VERIFICATION.md`.
**Raw material:** six WebM/VP9 clips in `video/raw_clips/`, recorded 28 Dec 2026 against the seeded local SQLite demo profile (reset → snapshot → restore before takes).
**Edit source of truth:** `evidence/recording_logs/edit_build.log` (segment trim/speed lines and solved speeds) + `evidence/recording_logs/build_scripts/make_video.py`.

---

## 1. Master timeline

| Time | Chapter | Footage (edited) | Raw source & trim | Speed | What the viewer sees |
| :--- | :--- | :--- | :--- | ---: | :--- |
| **0:00 – 0:20** | 00 Title + agenda | Title card with 8-chapter agenda | `cards/00_title_agenda.png` (static) | — | "AEGIS v3 — Real-time fraud detection and mule-network investigation", synthetic-data footer, repo URL |
| **0:20 – 0:40** | 01 Overview | Dashboard, seeded state | `raw_overview.webm` [2.0 s → 32.75 s] | 1.535× | Stat cards (35 accounts · 89 tx · 3 high-risk · 3 active alerts · 0 open cases), risk distribution donut (LOW 5 / MOD 19 / ELEV 8 / HIGH 3), alert volume bars, recent alerts, system health card (DEGRADED, 2 services need attention) |
| **0:40 – 1:20** | 02 Live Monitoring | Refresh snapshot, health tiles, diagnostics, events filter, evidence, risk timeline | `raw_monitoring.webm` [1.4 s → 49.04 s] | 1.190× | **0:44** Stream & processing health (OPERATIONAL, outbox status, pending 0/0, dead letters 0/0); **0:49–0:55** Technical diagnostics expanded (snapshot metadata); **1:03** filter `transaction.ingested` → 12 events with ledger fields; **1:09** Monitoring evidence (20 cards); **1:16** Load timeline for `SYN-ACC-LEGIT-001` → 2 events + evidence |
| **1:20 – 2:00** | 03 Detection & Scoring | Simulator ticks; Live Scoring single event | `raw_detection.webm` [0.5 s → 56.89 s] | 1.409× | **1:30.1** tick 1 clicked → RUNNING 12/24; **1:33.6** tick 2 processed → COMPLETED 24/24, "Tick emitted a bounded batch (COMPLETED)"; **1:41** Live Scoring page; **1:47.9** Score Event clicked; **1:48.8** result 100.0% Critical, `full_drain_flag` +99.6%, partial-feature-completeness + synthetic-benchmark warnings; **1:57** recent live scored events table |
| **2:00 – 2:40** | 04 Graph | Explore mule hub, hover nodes, zoom, fit, legend | `raw_graph.webm` [0.4 s → 46.21 s] | 1.144× | **2:06.8** Explore clicked for `SYN-ACC-MULE-HUB-01` → **14 accounts · 16 links**; hovers over hub / collectors / victims / cash-out; zoom + fit; risk legend; bounded-view notice |
| **2:40 – 3:20** | 05 Investigation | 6 segments: alerts → create case → case overview → run → result/evidence → decision + timeline | `raw_investigation.webm`: [15.5–29.5] 1.65× · [29.5–44.0] 2.0× · [44.5–50.5] 1.5× · [57.8–65.5] 1.7× · [69.0–79.2] 1.75× · [79.4–95.8] 1.6504× | 1.5–2.0× | **2:43.9** "Create case" on `SYN-STR-017` row → "Open CASE-ML-PAYSIM-203B706D"; **2:48** case page (ML CRITICAL Alert paysim, score 1.0000, synthetic-benchmark notice); **2:51.3** Investigation results tab, target `SYN-ACC-MULE-HUB-01`; **2:53.6** Run investigation; **2:54.3** 172 ms · 12 stages · **ABSTAIN_HUMAN_REVIEW** ("The fusion layer abstained…"); **3:00–3:04** pipeline trace + evidence verification VERIFIED (5/5 assertions); **3:04–3:10** threat memory corroboration, SHAP heuristic fallback, rule-based brief, action buttons; **3:10.2** Confirm mule (true positive) → "Case decision recorded: TRUE_POSITIVE. Feedback queued for review."; **3:11.7** RESOLVED / TRUE_POSITIVE; **3:14.4** Timeline tab → Case created (CASE-ML-PAYSIM-203B706D · Resolved) / Case updated / Evidence attached / Investigation completed |
| **3:20 – 3:50** | 06 Architecture | 6 diagram slides × 5 s, slow 1.00→1.02 zoom, lower-third 06 | `architecture/01…06_*.png` | — | **3:20** System context; **3:25** Event flow; **3:30** Detection & scoring (two paths + honest boundary); **3:35** Investigation workflow; **3:40** Data model; **3:45** Local demo profile topology & flags |
| **3:50 – 4:15** | 07 Validation & Scalability | 5 segments: health top, pipeline services, audit verify, audit events, models | `raw_validation.webm`: [4.0–8.5] 1.3× · [8.5–19.5] 1.9× · [21.0–27.5] 1.35× · [30.5–38.0] 1.6× · [38.5–48.0] 1.5135× | 1.3–1.9× | **3:50** System Health DEGRADED (temporal + behavioral engines; "excluded or fall back deterministically"); **3:53.5–3:59** pipeline services: graph engine NetworkX, threat memory, Ollama deterministic fallback, SQLite connected, job queue local async worker, outbox operational, Kafka/feature store/Neo4j/ClickHouse Disabled, audit trail SHA-256 hash chain; **3:59–4:04** Audit page: VERIFIED, 26 chained events, 0 signed, 0 anchored, "Re-verify chain" clicked, rows `CASE_DECISION`, `INVESTIGATION_COMPLETED`, `INVESTIGATION_STARTED`, `CASE_CREATED_FROM_ML_ALERT`; **4:04–4:08.8** audit events list; **4:08.8–4:15** Models page DEGRADED: 7 registered, 0 verified artifacts, 1 unavailable, `INCOMPATIBLE_RUNTIME`, drift PSI 4.611 |
| **4:15 – 4:30** | 08 Impact & close | Closing card (dark) | `cards/99_close.png` (static) | — | "What this recording demonstrated" (verified bullets), "Honest limitations", "Repository & docs", thank-you footer |

**Overlays:** every chapter from 01 to 07 has its own lower-third PNG (title + one-line context, bottom-left, from t=0.35 s) and the persistent watermark `SYNTHETIC DATA · LOCAL SQLITE PROFILE · NO AUDIO` (bottom-right). Cards (00, 08) carry their own footers instead.

## 2. Measured on-screen numbers (match `evidence/runtime_verification/`)

| Fact | Value | Where in the video |
| :--- | :--- | :--- |
| Seeded workspace | 35 accounts · 89 transactions · 3 verified alerts · 12 prior-day decisions (0 flagged) · wave `RUNNING 0/24` | 0:20–0:40, 1:20–1:33 |
| Prior-day monitoring proof | 12 `transaction.ingested` events · 20 evidence cards · timeline 2 events + 2 evidence for `SYN-ACC-LEGIT-001` | 1:03–1:20 |
| Tick 1 / tick 2 | 24 decisions (0 flagged) / 36 decisions (6 flagged, 6 alerts) | 1:30–1:41 (UI), evidence JSONs |
| Live Scoring | 100.0% Critical, `full_drain_flag` top driver, realtime row stored | 1:44–2:00 |
| Graph | 14 accounts · 16 links | 2:07–2:40 |
| Investigation | 172 ms · 12 stages · `ABSTAIN_HUMAN_REVIEW` · primary model `BehavioralAnomalyDetector_Fallback` · `FALLBACK_SUPPORTING_ONLY` | 2:54–3:10 |
| Decision & case | `TRUE_POSITIVE`, case `CASE-ML-PAYSIM-203B706D`, `RESOLVED` | 3:10–3:20 |
| Audit | VERIFIED at 26 chained events on screen (28 at final capture, incl. post-recording logins); 0 signed, 0 anchored | 3:59–4:08 |
| Models | DEGRADED · 7 registered · 0 verified · 1 unavailable | 4:09–4:15 |

## 3. Raw clips archived

| Raw file | Duration | Size (MB) | Used by |
| :--- | ---: | ---: | :--- |
| `raw_clips/raw_overview.webm` | 33.2 s | 6.3 | Chapter 01 |
| `raw_clips/raw_monitoring.webm` | 49.2 s | 13.1 | Chapter 02 |
| `raw_clips/raw_detection.webm` | 57.1 s | 12.9 | Chapter 03 |
| `raw_clips/raw_graph.webm` | 46.4 s | 10.1 | Chapter 04 |
| `raw_clips/raw_investigation.webm` | 95.9 s | 28.6 | Chapter 05 |
| `raw_clips/raw_validation.webm` | 47.2 s | 17.7 | Chapter 07 |

(Total raw ≈ 90 MB — keep out of git staging; see `12_GITHUB_READINESS_REPORT.md`.)

## 4. Voice-over cue sheet

- Primary script: `06_ENGLISH_VOICEOVER_SCRIPT.md` (596 words, timestamps identical to this table).
- Hinglish rehearsal: `07_HINGLISH_REHEARSAL_SCRIPT.md`.
- Captions: `video/AEGIS_VOICEOVER_TIMESTAMPS.srt` (15 cues aligned to chapter and beat boundaries).

## 5. Honest notes about the edit

- Chapter 03 includes a wait-time speed-up (1.41×) and Chapter 05 uses jump cuts between alert creation → case overview → result → evidence → decision → timeline; both are visible as cuts, not hidden. The Investigation chapter is time-compacted most aggressively (1.5–2.0×) to keep the full alert→decision arc inside 40 s.
- Chapter 06 (architecture) is a set of six static diagrams with a slow zoom; no app footage was replaced by diagrams.
- The final video is silent. No AI narration or avatar was generated.
