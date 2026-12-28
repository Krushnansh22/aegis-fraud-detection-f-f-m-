# AEGIS v3 — INCURSION 2027 Round 2 Deliverable Package

**Team Wandenreich · FireWall Zero · FZ-02 · Vishwakarma Institute of Technology, Pune**
**Round 2 deadline:** 31 Dec 2026, 23:59 IST · **Recorded & packaged:** 28 Dec 2026
**Video:** 4:30 silent MP4, 1920×1080, 30 fps, H.264, no audio — `video/AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4`
**Status:** local working prototype on synthetic data - *"Conditional Staging Ready - verified local candidate"*. **Pushed to GitHub `main` on 28 Dec 2026** (commit `ee63b82`, merge `c6dbc5e`, PR #4). **Not deployed, not production, not banking-grade.**

---

## Start here

| If you are… | Read |
| :--- | :--- |
| A judge with 5 minutes | `05_DEMO_VIDEO_TIMELINE.md` → watch the MP4 → `14_FINAL_SUBMISSION_READINESS.md` |
| Filling the submission form | `13_FINAL_SUBMISSION_ANSWERS.md` (then `02_PROJECT_DESCRIPTION.md`, `03_TECHNOLOGY_STACK.md`, `04_VERIFIED_FEATURES.md`) |
| Reviewing the repo / push record | `12_GITHUB_READINESS_REPORT.md` + `git_status_round2.txt` (post-push capture) |
| Preparing for Q&A | `11_JUDGES_QUESTIONS_AND_ANSWERS.md` (36 Q&A) + `10_VERIFIED_BENCHMARKS.md` |
| Checking what changed since Round 1 | `08_ROUND1_ROUND2_COMPARISON.md` |
| Re-running the demo | `demo/` scripts (§ below) + root `README.md` §7–§8 |

## What the recording actually showed (measured, not scripted)

| Moment | Result |
| :--- | :--- |
| Seeded workspace | 35 accounts · 89 transactions · 3 verified baseline alerts · 12 prior-day decisions (0 flagged) · wave run `RUNNING 0/24` |
| Prior-day stream in Live Monitoring | 12 `transaction.ingested` events · 20 monitoring-evidence cards · risk timeline for `SYN-ACC-LEGIT-001` (2 events + evidence) |
| Tick 1 (12 legitimate payments) | 24 cumulative decisions · 0 flagged |
| Tick 2 (mule wave: 4 full-drain transfers, hub sweep, cash-out, 4 partial structuring, 3 small) | **36 decisions · 6 flagged · 6 alerts** (all `CONTINUOUS_ML_TRANSACTION_RISK`, CRITICAL) |
| Live Scoring (PaySim preset, realtime) | **100.0% Critical** · top driver `full_drain_flag` (+99.6%) · partial-completeness + synthetic-benchmark warnings shown |
| Graph | `SYN-ACC-MULE-HUB-01` → **14 accounts · 16 links** (bounded one-hop view) |
| Investigation | 12 stages in **172 ms** (local leased worker) · **ABSTAIN_HUMAN_REVIEW** · evidence verification VERIFIED |
| Analyst decision | Confirm mule → **TRUE_POSITIVE** · case `CASE-ML-PAYSIM-203B706D` **RESOLVED** · timeline updated |
| Audit | **VERIFIED** · 26 chained events on screen (`CASE_DECISION` #26) · 28 at final capture · 0 signed / 0 anchored (disclosed) |
| Final database | 52 accounts · 113 transactions · 9 alerts (6 CRITICAL + 3 HIGH baseline) · outbox 64 published, 0 dead letters |

Raw evidence: `evidence/runtime_verification/` (18 JSONs + README) · logs: `evidence/recording_logs/` · video proof: `video/VIDEO_RECORDING_VERIFICATION.md`.

## The 14 documents

| # | File | Content |
| :--- | :--- | :--- |
| 01 | `01_SUBMISSION_TRACKER.md` | Requirement-by-requirement tracker, deliverable tree check, owner-only actions, time plan |
| 02 | `02_PROJECT_DESCRIPTION.md` | One-liner + 50 / 100 / 250 / 500-word descriptions (49 / 101 / 257 / 481 words measured) |
| 03 | `03_TECHNOLOGY_STACK.md` | Stack table with exact Round 2 status per component (running / degraded / not run / blocked) |
| 04 | `04_VERIFIED_FEATURES.md` | A verified · B implemented not verified · C partial/degraded · D not implemented · E blocked by environment |
| 05 | `05_DEMO_VIDEO_TIMELINE.md` | Timestamped chapter map, raw clip trims & speeds, on-screen facts, voice-over cue sheet |
| 06 | `06_ENGLISH_VOICEOVER_SCRIPT.md` | Primary voice-over script, timestamp-synced, **596 words** (no AI speech) |
| 07 | `07_HINGLISH_REHEARSAL_SCRIPT.md` | Optional Hinglish rehearsal script for the team |
| 08 | `08_ROUND1_ROUND2_COMPARISON.md` | What changed from the Round 1 idea deck, what stayed honest, known deltas |
| 09 | `09_EVALUATION_CRITERIA_MAPPING.md` | Six tracked criteria + official requirement checklist |
| 10 | `10_VERIFIED_BENCHMARKS.md` | All measured numbers with environment, raw source and limitations; explicit "not claimed" list |
| 11 | `11_JUDGES_QUESTIONS_AND_ANSWERS.md` | 36 judges' Q&A + rapid-fire table |
| 12 | `12_GITHUB_READINESS_REPORT.md` | Git status, secret scan, README gap analysis, sizes, recommended commit plan |
| 13 | `13_FINAL_SUBMISSION_ANSWERS.md` | Copy-paste form answers, declarations, evidence fields |
| 14 | `14_FINAL_SUBMISSION_READINESS.md` | Final verdict, deliverables checklist, evidence summary, residual risks, owner actions |

## Tree

```
docs/incursion2027/round2/
├── README.md                         ← this file
├── 01_SUBMISSION_TRACKER.md … 14_FINAL_SUBMISSION_READINESS.md
├── demo/                             local demo profile (untracked helpers; small, deterministic)
│   ├── demo_env.ps1  start_stack.ps1  stop_stack.ps1  outbox_runner.py
│   ├── build_fixture.py  seed_demo.py  reset_demo.ps1  snapshot_seed.py  restore_seed.ps1
│   └── fixtures/  demo_fixture.csv · demo_prior_day_records.json · demo_stream_records.json
├── video/
│   ├── AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4     4:30 · 60,280,739 bytes · H.264 1080p30 · no audio
│   ├── AEGIS_VOICEOVER_TIMESTAMPS.srt               15 chapter/beat cues
│   ├── VIDEO_RECORDING_VERIFICATION.md              ffmpeg + full decode + MP4 box parser
│   ├── raw_clips/raw_*.webm                         6 WebM/VP9 captures (78.2 MiB — keep OUT of git)
│   ├── cards/  (title, close)  ·  overlays/  (8 lower-thirds + watermark)
├── screenshots/
│   ├── INDEX.md
│   ├── 01_dashboard_overview.png … 08_validation_audit_verified.png   (8 canonical, 1920×1080)
│   └── full_run/  19 numbered captures from the same real runs
├── architecture/
│   ├── 01_system_context.png … 06_demo_profile_topology.png          (6 diagrams, 1920×1080)
│   └── editable_sources/  6 HTML+SVG sources
├── presentation/
│   ├── AEGIS_INCURSION_2027_R2_UPDATED.pptx        11 slides, separate file (Round 1 deck untouched)
│   └── PRESENTATION_OUTLINE.md                     slide outline + 3–5 slide short version
└── evidence/
    ├── runtime_verification/   18 JSON captures + README (seeded + final state)
    ├── test_results/           vitest 69/69 · tsc 0 · eslint 0 errors/15 warnings · backend 44 passed (7 files); 1 file timed out (disclosed) · TEST_SUMMARY.md
    ├── benchmark_results/      copies of dated v3 raw evidence + README map
    ├── security_checks/        round2 secret scan (PASS, 890 files, 0 findings) · git status capture · README
    └── recording_logs/         console logs (all takes incl. failed retakes), beats, runner log, edit log, video_verification.json, build_scripts/
```

## Reproduce the demo locally (PowerShell, from repo root)

```powershell
# 0) One-time from root README §7: .venv (Python 3.12, ML), system Python 3.13 (gateway), web deps
powershell -ExecutionPolicy Bypass -File docs\incursion2027\round2\demo\reset_demo.ps1   # fresh isolated SQLite + demo user + seed
# Console: http://127.0.0.1:3000  →  analyst@aegis-demo.local / AegisDemo#Round2-2026  (synthetic demo-only account)
# Simulator page → "Tick now" twice → Live Scoring → Graph → Alerts → Cases → Audit etc.

# Snapshot / restore for a clean retake
.\.venv\Scripts\python.exe docs\incursion2027\round2\demo\snapshot_seed.py
powershell -ExecutionPolicy Bypass -File docs\incursion2027\round2\demo\restore_seed.ps1
```

Demo profile environment is in `demo/demo_env.ps1` (SQLite at `.runtime/round2_demo/aegis_demo.db`; outbox/consumer/worker on, poll 1 s; simulator/ingestion/monitoring on; continuous ML `paysim` alert threshold 60, deep off; `LLM_PROVIDER=none`; Redis/Neo4j/ClickHouse/Kafka/Timescale/XRPL off).

## Honest limits (read before presenting)

- Synthetic data only (`SYN-*`); public/synthetic datasets for ML; no real bank, UPI/NEFT, customer or licensed data.
- SQLite laptop profile; the outbox runner is a documented local stand-in for Celery/Redis; investigation ran on the local leased worker; Graph is the SQLite-backed bounded explorer.
- Model registry **DEGRADED** (temporal transformer unavailable: torch artifact 2.11 vs runtime 2.14; sklearn 1.9 vs 1.10 for other bundles); PaySim scores are inflated by `full_drain_flag`; BAF ≈ 0.20 / IEEE-CIS ≈ 0.52 / IBM AML ≈ 0.38 PR-AUC.
- Audit chain verified but unsigned (0 Ed25519, 0 anchored checkpoints); no autonomous customer action.
- No live deployment; no production or banking-grade claim. Round 1 deck/PDF/datasets/models untouched. **Pushed to `main` on 28 Dec 2026** (commit `ee63b82`, merge `c6dbc5e`, PR #4; `raw_clips/` and `.runtime/` excluded from git) - see `12_GITHUB_READINESS_REPORT.md`.
