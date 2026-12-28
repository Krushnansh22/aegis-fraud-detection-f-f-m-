# 09 — Evaluation Criteria Mapping

**Note on rubric:** the public INCURSION 2027 brief asks for a 3–5 minute demo video, a GitHub repository with source and README setup, a project description, the technology stack and the implemented features (live deployment link optional "if available"). This page maps the six criteria tracked throughout this package to concrete evidence. If the organisers' judging sheet uses different wording, re-label the six headings below — the evidence links stay valid.

**Snapshot:** every criterion below has at least one artefact in `docs/incursion2027/round2/`; gaps are stated in the "what is weak / honest caveat" line rather than hidden.

---

## Criterion 1 — Problem–solution fit and originality

| | |
| :--- | :--- |
| **What the judges should see** | A clear financial-crime problem (coordinated mule networks and money trails) and a coherent, differentiated answer (stream → real ML score → graph → case → human decision → auditable chain) |
| **Evidence** | Demo video 0:00–0:20 (problem framing on title card + agenda) and 1:20–3:20 (detection → graph → investigation); `02_PROJECT_DESCRIPTION.md`; `presentation/AEGIS_INCURSION_2027_R2_UPDATED.pptx` slides 2–4; `architecture/02_event_flow_sequence.png`, `04_investigation_workflow.png` |
| **Strength** | Differentiator is the **auditable, human-in-the-loop mule workflow** that runs end-to-end in one local stack, not a standalone classifier |
| **Honest caveat** | Research prototype on public/synthetic data; no real-bank validation; originality is in integration, explainability and auditability, not a novel ML algorithm |

## Criterion 2 — Working prototype and technical execution

| | |
| :--- | :--- |
| **What the judges should see** | The prototype actually runs; the demo shows real state changes, not slides or mocked data |
| **Evidence** | `video/AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4` (real ticks, real HTTP to ML service, real alerts/case/decision/audit); `evidence/runtime_verification/` (18 captured JSON files: overview 52 accounts / 113 transactions / 9 alerts, continuous status 36 decisions / 6 flagged / 6 alerts, investigation 172 ms local, case RESOLVED / TRUE_POSITIVE, outbox 64 published, audit VERIFIED over 28 chained events); raw clips in `video/raw_clips/`; `04_VERIFIED_FEATURES.md` A1 |
| **Strength** | Recorded on the built standalone console + FastAPI gateway + standalone ML service + local outbox runner; deterministic seed/restore makes the run reproducible |
| **Honest caveat** | Local SQLite profile; deep-model registry DEGRADED; investigation used local leased worker; live single-event scoring shows "Partial Feature Completeness (0%)" and is labelled as synthetic benchmark |

## Criterion 3 — Demo video: clarity, structure and honesty

| | |
| :--- | :--- |
| **What the judges should see** | A 3–5 min silent 1080p30 H.264 MP4 with chapter structure, readable pace and no fabricated content |
| **Evidence** | `video/AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4` (4:30, 1920×1080, 30 fps, H.264, no audio track); chapter plan and timestamps in `05_DEMO_VIDEO_TIMELINE.md`; `video/AEGIS_VOICEOVER_TIMESTAMPS.srt`; `06_ENGLISH_VOICEOVER_SCRIPT.md` (English, 500–600 words, synced); `07_HINGLISH_REHEARSAL_SCRIPT.md`; verification in `video/VIDEO_RECORDING_VERIFICATION.md` (ffmpeg + full decode + MP4 box parser) |
| **Strength** | No AI narration/avatars; persistent "SYNTHETIC DATA · LOCAL SQLITE PROFILE · NO AUDIO" watermark; lower-third labels; title and closing cards state limitations on screen |
| **Honest caveat** | The video is a screen recording of a local loopback app — it is not a hosted product tour; the voice-over is a written script (owner records it separately if wanted) |

## Criterion 4 — Feasibility, scalability and reliability

| | |
| :--- | :--- |
| **What the judges should see** | Realistic claims about performance and resilience, backed by measurements |
| **Evidence** | `10_VERIFIED_BENCHMARKS.md`; `docs/v3/FINAL_PERFORMANCE_REPORT.md` (10 & 25 TPS sustained; 50/100/250 not sustained but drained with 0 loss; 1000 TPS not claimed); `docs/v3/BENCHMARK_RESULTS.md` (batch ingestion 141.7 ms warm; 25.2 ev/s batch event plane; 31.0 ev/s live stack); `docs/v3/FINAL_GPU_BENCHMARK.md`; `docs/v3/FINAL_RECOVERY_REPORT.md`; `evidence/benchmark_results/` |
| **Strength** | Numbers are bounded, dated, raw files cited; zero-loss behaviour demonstrated in failure drills and over-capacity stages; staging prerequisites listed |
| **Honest caveat** | Single 16 GB laptop; no staging host deployment; PostgreSQL/Redis/Neo4j/ClickHouse/Kafka/TimescaleDB not exercised in Round 2; performance on staging hardware unknown |

## Criterion 5 — Responsible AI, security and honesty

| | |
| :--- | :--- |
| **What the judges should see** | Clear limits, human accountability, no harmful automation, basic security hygiene |
| **Evidence** | Synthetic `SYN-*` data only (`demo/fixtures/`); fusion **ABSTAIN_HUMAN_REVIEW** and analyst-recorded decision (screenshots `11`, `14`); "Scores prioritize investigations and are not fraud probabilities" notice in every page header; PaySim inflated-score warnings on Live Scoring and Models; DEGRADED registry shown in video; `evidence/security_checks/` (secret scan re-run, git-diff scope, no secrets in new files); `evidence/test_results/`; `docs/v3/FINAL_SECURITY_ASSESSMENT.md`, `docs/v3/KNOWN_LIMITATIONS.md` |
| **Strength** | No autonomous freeze/block/closure; audit hash chain verified; unsigned/unanchored state disclosed; no real customer data anywhere; no live deployment credentials |
| **Honest caveat** | No independent pen test, no container image scan, Ed25519 signing not configured in demo, 21 dev-tool npm advisories remain (prod dependencies 0), hosted CI not executed |

## Criterion 6 — Repository, documentation and submission completeness

| | |
| :--- | :--- |
| **What the judges should see** | A GitHub-ready repository with source, README setup, description, stack, features and a complete Round 2 deliverable tree |
| **Evidence** | Root `README.md` (v3.0.0 Round 2, 20 sections, quick start, architecture, honest limits, links); `01_SUBMISSION_TRACKER.md`; `03_TECHNOLOGY_STACK.md`; `04_VERIFIED_FEATURES.md`; `11_JUDGES_QUESTIONS_AND_ANSWERS.md`; `12_GITHUB_READINESS_REPORT.md`; `13_FINAL_SUBMISSION_ANSWERS.md`; `14_FINAL_SUBMISSION_READINESS.md`; `screenshots/` (8 canonical PNGs + extra shots); `architecture/` (6 PNGs + HTML/SVG editable sources); `presentation/` (updated PPTX + outline, original untouched); `video/`; `evidence/` |
| **Strength** | Every required directory populated; claims cross-referenced to files; README explains the two-interpreter local setup, the demo profile, the distributed profile and known limitations |
| **Honest caveat** | Pushed to `main` 28 Dec 2026 (commit `ee63b82`, merge `c6dbc5e`, PR #4); large raw clips are archived locally and excluded from git (listed in `.gitignore`); live deployment link does not exist (optional per brief) |

---

## Requirement checklist (official Round 2 brief)

| Requirement | Status | Where |
| :--- | :--- | :--- |
| 3–5 minute demo video | **DONE** — 4:30, 1920×1080, 30 fps, H.264 MP4, no audio | `video/AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4` |
| GitHub repository with source + README setup | **DONE — PUSHED TO MAIN** (28 Dec 2026, commit `ee63b82`) | root `README.md`, `12_GITHUB_READINESS_REPORT.md` |
| Project description | **DONE** — one-liner + 50/100/250/500-word versions | `02_PROJECT_DESCRIPTION.md` |
| Technology stack | **DONE** — with per-component Round 2 status | `03_TECHNOLOGY_STACK.md` |
| Features implemented | **DONE** — five-tier verified classification | `04_VERIFIED_FEATURES.md` |
| Live deployment link (optional, "if available") | **NOT AVAILABLE** — none exists; not claimed | `13_FINAL_SUBMISSION_ANSWERS.md` |
| Submission deadline | **31 Dec 2026, 23:59 IST** — package ready 28 Dec; evaluation 1–5 Jan 2027 | `01_SUBMISSION_TRACKER.md` |
