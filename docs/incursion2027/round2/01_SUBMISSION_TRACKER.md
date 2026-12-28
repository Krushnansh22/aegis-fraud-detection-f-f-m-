# 01 — Submission Tracker

**Deadline:** Round 2 closes **31 Dec 2026, 23:59 IST** · Evaluation **1–5 Jan 2027** · Top 50 **6 Jan 2027** · Grand Finale **30–31 Jan 2027**.
**Package state as of:** 28 Dec 2026 (evening IST).
**Submitting team:** Team Wandenreich · FireWall Zero · FZ-02 · Vishwakarma Institute of Technology, Pune.
**Repository:** `https://github.com/rohan1252030019-netizen/aegis-fraud-detection` (branch `fix/audit-findings-v1` merged to `main` on 28 Dec 2026 via PR #4 - commit `ee63b82`, merge `c6dbc5e`).

---

## 1. Round 2 requirements vs. status

| # | Requirement (official brief) | Status | Artefact / location | Owner action? |
| :--- | :--- | :--- | :--- | :--- |
| 1 | 3–5 minute demo video of the working prototype | **DONE** — 4:30, MP4 H.264, 1920×1080, 30 fps, 16:9, no audio | `video/AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4` | Upload to the submission form |
| 2 | Video must be silent and use no AI narration/avatars | **DONE** — no audio stream at all; original motion graphics cards; text-only voice-over script | `video/VIDEO_RECORDING_VERIFICATION.md` | — |
| 3 | Raw clips archived / verifiable | **DONE** — 6 raw WebM clips + beats + console logs; frame-accurate edit log | `video/raw_clips/`, `05_DEMO_VIDEO_TIMELINE.md` | Keep out of git staging (large) |
| 4 | Voice-over script synced to the video | **DONE** — English (target 500–600 words) + Hinglish rehearsal, SRT chapter timestamps | `06_ENGLISH_VOICEOVER_SCRIPT.md`, `07_HINGLISH_REHEARSAL_SCRIPT.md`, `video/AEGIS_VOICEOVER_TIMESTAMPS.srt` | Optional: record own voice |
| 5 | GitHub repository with source + README setup | **DONE - PUSHED TO MAIN (28 Dec 2026)** | root `README.md` rewritten (v3.0.0, 20 sections); commit `ee63b82` (merge `c6dbc5e`, PR #4); `12_GITHUB_READINESS_REPORT.md` | Verify rendering on GitHub |
| 6 | Project description | **DONE** — one-liner + 50/100/250/500-word versions (49/101/257/481 words measured) | `02_PROJECT_DESCRIPTION.md` | Paste into form |
| 7 | Technology stack | **DONE** — per-component Round 2 status | `03_TECHNOLOGY_STACK.md` | Paste into form |
| 8 | Features implemented | **DONE** — 5-tier classification with evidence | `04_VERIFIED_FEATURES.md` | Paste summary into form |
| 9 | Live deployment link (optional, "if available") | **NOT AVAILABLE** — none exists; not claimed | `13_FINAL_SUBMISSION_ANSWERS.md` | Leave blank / mark "not deployed (local prototype)" |
| 10 | Submission form answers | **DONE** — copy-paste ready | `13_FINAL_SUBMISSION_ANSWERS.md` | Submit before 31 Dec 23:59 IST |
| 11 | Final readiness verdict | **DONE** | `14_FINAL_SUBMISSION_READINESS.md` | Read before submitting |
| 12 | Updated presentation (original untouched) | **DONE** — separate PPTX + slide outline | `presentation/AEGIS_INCURSION_2027_R2_UPDATED.pptx`, `presentation/PRESENTATION_OUTLINE.md` | Optional upload |
| 13 | Screenshots | **DONE** — 8 canonical PNGs + numbered capture set (19) from the real run | `screenshots/` | Optional upload |
| 14 | Architecture diagrams | **DONE** — 6 PNGs + editable HTML/SVG sources | `architecture/` | — |
| 15 | Evidence pack | **DONE** — runtime verification JSONs, test/benchmark/security/recording logs | `evidence/` | — |
| 16 | Round 1 ↔ Round 2 comparison | **DONE** | `08_ROUND1_ROUND2_COMPARISON.md` | — |
| 17 | Evaluation criteria mapping | **DONE** (6 tracked criteria + requirement checklist) | `09_EVALUATION_CRITERIA_MAPPING.md` | Check against official rubric wording |
| 18 | Verified benchmarks (no inflated claims) | **DONE** | `10_VERIFIED_BENCHMARKS.md` | — |
| 19 | Judge Q&A (≥30) | **DONE** — 36 + rapid-fire table | `11_JUDGES_QUESTIONS_AND_ANSWERS.md` | Rehearse |
| 20 | GitHub readiness report | **DONE** | `12_GITHUB_READINESS_REPORT.md` | Review secret scan result |

## 2. Deliverable tree check (`docs/incursion2027/round2/`)

| Path | Expected | Present |
| :--- | :--- | :--- |
| `README.md` | index of the tree | ✅ |
| `01_…` – `14_…` (14 docs) | tracker, description, stack, features, timeline, EN script, HI script, R1/R2, criteria, benchmarks, Q&A, GitHub report, form answers, readiness | ✅ |
| `video/` | final MP4, SRT, verification report, `raw_clips/`, cards, overlays | ✅ |
| `screenshots/` | 8 canonical PNGs (+ numbered real-run shots) | ✅ |
| `architecture/` | 6 PNGs + `editable_sources/` | ✅ |
| `presentation/` | updated PPTX (separate) + outline | ✅ |
| `evidence/` | `runtime_verification/`, `test_results/`, `benchmark_results/`, `security_checks/`, `recording_logs/` | ✅ |
| `demo/` | local demo profile + fixtures + seed/restore/snapshot scripts (untracked helpers) | ✅ |

## 3. Owner-only actions (cannot be done by an agent)

| # | Action | Why owner-only | Suggested timing |
| :--- | :--- | :--- | :--- |
| O1 | ~~Review `git status` / `git diff`, then commit and push the Round 2 docs + README~~ **DONE 28 Dec 2026 (owner-approved)** | Commit `ee63b82` on `fix/audit-findings-v1`, PR #4 merged to `main` as `c6dbc5e`; `.runtime/` and large raw clips stay untracked; `threat_patterns.json` runtime delta reverted | Complete |
| O2 | ~~Confirm whether `demo/` should be committed and how to handle the MP4 / raw WebM clips~~ **DONE 28 Dec 2026 (owner-approved)** | `demo/` committed; final MP4 (57.49 MiB) committed (GitHub printed a >50 MiB warning only); `video/raw_clips/` (78.2 MiB) kept out of git and now listed in `.gitignore` | Complete |
| O3 | Record a human voice-over from `06_ENGLISH_VOICEOVER_SCRIPT.md` if the form allows narrated video (optional; the current MP4 is silent per brief) | Only a human voice is acceptable; no AI speech | Before 31 Dec |
| O4 | Upload the MP4 + form answers and submit | External form/login | 30–31 Dec |
| O5 | Re-check official Round 2 brief for any changed upload limits (file size, link type) | Not accessible from this environment | 30 Dec |

## 4. Environment blockers recorded (not failures of the prototype)

- No Docker/Redis/PostgreSQL/Neo4j/ClickHouse/Kafka/TimescaleDB on this host → local SQLite profile used; optional services shown as Disabled in System Health.
- Model registry DEGRADED (torch/sklearn artifact runtime mismatch) → reported on screen; `CONTINUOUS_ML_DEEP_ENABLED=false`.
- `ffprobe` unavailable → video verified with `ffmpeg -i`, full decode and a custom MP4 box parser.
- Hosted GitHub Actions not run → local equivalents only.

## 5. Time plan for the remaining days

| Date | Plan |
| :--- | :--- |
| **28 Dec (done)** | Recording, edit, verification, docs, deck, README, tests, scans, evidence pack |
| **29 Dec** | Verify GitHub README rendering and relative links on `main`; remaining owner actions are the video upload/form (O3-O4) |
| **30 Dec** | (Optional) human voice-over; final proofread of form answers; submit early if comfortable |
| **31 Dec** | Last checks; submit well before **23:59 IST** |
