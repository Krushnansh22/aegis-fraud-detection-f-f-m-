# Presentation — Round 2 Updated Deck & Outline

## Files

| File | Size | SHA-256 | Note |
| :--- | ---: | :--- | :--- |
| `presentation/AEGIS_INCURSION_2027_R2_UPDATED.pptx` | 2,340,929 bytes | `CD468B3D8AEA278051E4F5DA6E51016C45523252D5E2F9B62E143EBF8BC7D63B` | **New Round 2 deck, 11 slides, 16:9 (13.333×7.5 in)** — separate file |
| `C:\Users\ADMIN\Downloads\AEGIS_INCURSION_2027_FINAL_REDESIGNED.pptx` (Round 1) | 1,073,790 bytes | `5327C1964382488CE07BF1EC5602B135A437843F596192B914F13810CF04AA6D` | **Original untouched** (not modified, not copied over) |
| `C:\Users\ADMIN\Downloads\AEGIS_INCURSION_2027_FINAL_REDESIGNED.pdf` (Round 1) | 810,448 bytes | Round-1 audit sha256 `CA6763…CABFA` | **Untouched** |

**Post-push text update (28 Dec 2026, after PR #4 merged):** three text boxes on slides 2 and 11 were updated in place with `python-pptx` from the pre-push wording ("Owner approval pending" / "Changes are in the local working tree; nothing committed or pushed..." / "Nothing committed or pushed yet...") to the pushed state ("Pushed to GitHub main ..."); all other slide content, images and notes are unchanged. The archived `build_pptx.py` strings were updated to match; SHA-256 above is the updated file.

Built with `python-pptx` from the Round 2 screenshots and architecture diagrams (`evidence/recording_logs/build_scripts/build_pptx.py` was run from the temp workspace; the deck embeds the real images, not links).

## Slide outline (11 slides)

1. **Title** — AEGIS v3 · INCURSION 2027 Round 2 · Working Prototype Demo. Subtitle: *From transaction stream to auditable investigation decision*. Agenda chips 01–08; team Wandenreich · FireWall Zero · FZ-02 · VIT Pune; repo URL; synthetic-data footer.
2. **Round 1 → Round 2** — two-column comparison: Round 1 idea deck (8 slides, 20 Dec) vs Round 2 recorded prototype (28 Dec): real recorded run, deterministic synthetic scenario, honesty on screen, pushed to GitHub main (28 Dec 2026, commit `ee63b82`, PR #4).
3. **Problem → Workflow** — six step cards: Ingest · Score · Alert · Trace · Investigate · Decide & Audit, each with the exact mechanism and Round 2 measured fact.
4. **Architecture — System context** (full-bleed `architecture/01_system_context.png`): four local processes, SQLite, ML service, outbox runner, audit anchors, enabled vs disabled.
5. **Architecture — Event flow** (full-bleed `architecture/02_event_flow_sequence.png`): tick → unified ingestion → outbox → runner/consumer → ML /score → decisions → alert policy → console → human decision; measured evidence band.
6. **Detection & scoring** (full-bleed `architecture/03_detection_and_scoring.png`): streaming continuous-ML path vs baseline deep-pipeline path; DEGRADED registry disclosed; model-card honesty.
7. **Demo highlights** — 6 real screenshots with captions: Overview, Live Monitoring evidence/timeline, Simulator ticks completed, Live Scoring SHAP, Graph 14/16, Investigation decision recorded.
8. **Investigation workflow** (full-bleed `architecture/04_investigation_workflow.png`): alert → case → run investigation → ABSTAIN_HUMAN_REVIEW → human decision → timeline → audit re-verify.
9. **Validation & honest limits** — 3 screenshots (System Health DEGRADED, Audit VERIFIED with 0 signed/0 anchored, Models DEGRADED) + bullets: degraded runtime, not running in Round 2, not claimed.
10. **Verified benchmarks** — table: Round 2 recording state; sustained ingestion 10 & 25 TPS (50–250 not sustained, 0 loss, 1000 not claimed); batch event plane; live stack; model validation; detection quality (ULB 0.9788 / ~10.97 FP per 1k; BAF/IEEE-CIS/IBM AML modest; PaySim inflated); GPU. Footer: raw JSON sources.
11. **Roadmap & deliverables** — Built & verified / Next: staging & hardening / Later: authorized pilot; deliverables box listing `docs/incursion2027/round2/` artefacts; "pushed to GitHub main on 28 Dec 2026 (commit `ee63b82`, merge `c6dbc5e`, PR #4); no live URL" note.

## 3–5 slide short version (if a form asks for a compact "Round 2 update" deck)

If only 3–5 slides are allowed, use slides **1, 2, 7, 9, 10** from this deck in that order:

1. **Title** (slide 1)
2. **Round 1 → Round 2** (slide 2) — what changed and what stayed honest
3. **Demo highlights** (slide 7) — real screenshots from the recording
4. **Validation & honest limits** (slide 9) — degraded/disabled/unsigned shown as-is
5. **Verified benchmarks** (slide 10) — bounded numbers with caveats

## Notes for the presenter

- Say "working local prototype on synthetic data" in the first sentence; never call it deployed or bank-ready.
- If asked why the demo uses SQLite/local worker while Round 1 slides named PostgreSQL/Redis/Celery: no container runtime on the host; local fallbacks are stock code paths and are shown as Disabled/local in System Health.
- Do not read aloud numbers that are not on the slide; all numbers come from `10_VERIFIED_BENCHMARKS.md` and `evidence/`.
- The deck has no embedded video; play `video/AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4` separately.
