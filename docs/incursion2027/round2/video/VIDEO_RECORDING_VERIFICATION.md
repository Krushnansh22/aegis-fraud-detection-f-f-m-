# Video Recording & Encoding Verification

**File:** `docs/incursion2027/round2/video/AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4`
**Verified:** 28 Dec 2026 · **Toolchain:** Playwright `recordVideo` (Chromium, 1920×1080) → WebM/VP9 raw clips → ffmpeg 9.0.2 (imageio-ffmpeg wheel, libx264) → MP4. **ffprobe is not installed on this host**; verification uses `ffmpeg -i`, a full decode pass and a custom ISO-BMFF box parser.
**Raw JSON:** `evidence/recording_logs/video_verification.json` · **Build log:** `evidence/recording_logs/edit_build.log` · **Edit scripts:** `evidence/recording_logs/build_scripts/`

---

## 1. Technical verification results

| Check | Method | Result |
| :--- | :--- | :--- |
| File size | filesystem | **60,280,739 bytes** (60.28 MB) |
| Container / duration | `ffmpeg -i` + `mvhd` box | **MP4, 00:04:30.00** (270.000 s; movie timescale 15360, duration 4,147,200 ticks) |
| Video codec | `ffmpeg -i` + `stsd` box | **H.264 (High)**, `avc1`, profile_idc 100, **level 4.1**, `yuv420p`, progressive |
| Resolution | `ffmpeg -i` + `tkhd` + `stsd` | **1920 × 1080** (coded and display) |
| Frame rate | `ffmpeg -i` + `stts` box | **30.0 fps**, constant frame duration (stts delta 512 @ timescale 15360), 30 tbr |
| Frame count | `stts` sample count + full decode `-progress` | **8,100 frames** = 270.0 s × 30 fps |
| Audio | `ffmpeg -i` + `hdlr` handlers | **No audio stream, 0 audio tracks** (only one `vide` track) |
| Full decode | `ffmpeg -v error -i … -map 0:v:0 -f null -` | **exit 0, 0 errors/warnings**, 8100 frames decoded, 270.0 s |
| Bitrate | `ffmpeg -i` | 1,783 kb/s video (1,786 kb/s overall) |
| Fast start | `-movflags +faststart` used in final encode | `moov` before `mdat` (confirmed by box order; top-level boxes `ftyp`, `moov`, `free`/`mdat`) |
| Aspect | 1920:1080 | **16:9** |
| Audio narration | by design | **None** — silent per brief; no AI speech/avatars; written voice-over scripts only |

**MP4 box summary (from `video_verification.json`):**
```json
{"video_codec_entry":"avc1","width":1920,"height":1080,"fps":30.0,"frames":8100,"duration_s":270.0,
 "avc_profile_idc":100,"avc_level_idc":4.1,"audio_tracks":0}
```

## 2. Chapter structure (exactly on the planned boundaries)

| # | Chapter | Start | End | Length | Frames | Overlay |
| :--- | :--- | :--- | :--- | ---: | ---: | :--- |
| 00 | Title + agenda card | 0:00 | 0:20 | 20.000 s | 600 | (none — card has its own footer) |
| 01 | Overview — dashboard | 0:20 | 0:40 | 20.000 s | 600 | lower-third 01 + watermark |
| 02 | Live Monitoring | 0:40 | 1:20 | 40.000 s | 1200 | lower-third 02 + watermark |
| 03 | Detection & Scoring (ticks + live scoring) | 1:20 | 2:00 | 40.000 s | 1200 | lower-third 03 + watermark |
| 04 | Graph — mule hub | 2:00 | 2:40 | 40.000 s | 1200 | lower-third 04 + watermark |
| 05 | Investigation — alert → decision → timeline | 2:40 | 3:20 | 40.000 s | 1200 | lower-third 05 + watermark |
| 06 | Architecture — 6 diagrams × 5 s | 3:20 | 3:50 | 30.000 s | 900 | lower-third 06 + watermark |
| 07 | Validation & Scalability — health, audit, models | 3:50 | 4:15 | 25.000 s | 750 | lower-third 07 + watermark |
| 08 | Impact & honest limitations — closing card | 4:15 | 4:30 | 15.000 s | 450 | (none) |
| | **Total** | **0:00** | **4:30** | **270.000 s** | **8,100** | watermark text: "SYNTHETIC DATA · LOCAL SQLITE PROFILE · NO AUDIO" |

## 3. How the video was made (no fabricated content)

1. **Real UI, real backend.** `record_demo.cjs` (Playwright, headless Chromium, 1920×1080, deviceScaleFactor 1) logged in through the real login form and drove the real console at `http://127.0.0.1:3000` against the FastAPI gateway (`:8000`), ML service (`:8080`) and local outbox runner. A DOM cursor overlay + click ripple followed real `page.mouse` events so the pointer is visible in `recordVideo`.
2. **Seeded state, deterministic.** `restore_seed.ps1` restored the seeded SQLite snapshot (35 accounts, 89 transactions, 12 prior-day decisions with 0 flags, wave run `RUNNING 0/24`) before the takes. Read-only sections (Overview, Live Monitoring, Graph) were recorded first; the state-mutating sections (Detection, Investigation, Validation) were recorded in one continuous take after a fresh restore. A first take of Investigation hit a UI timing issue on its final tab; the section was re-recorded (retake log in `evidence/recording_logs/retake3_detection_investigation_validation.log`) and the **successful retake** is the one used.
3. **Raw clips kept untouched.** `video/raw_clips/raw_overview.webm` (33.2 s), `raw_monitoring.webm` (49.2 s), `raw_detection.webm` (57.1 s), `raw_graph.webm` (46.4 s), `raw_investigation.webm` (95.9 s), `raw_validation.webm` (47.2 s) — WebM/VP9 1920×1080. They are the source of every frame in the final MP4. Because they are large (~90 MB total), they are archived locally and should **not** be added to git staging.
4. **Editing = trim + time-compaction + overlays + cards.** No UI state was synthesized, reordered, or replaced with stills. Each chapter excerpt is a contiguous (or explicitly jump-cut, for Investigation and Validation) slice of its raw clip; speed factors are uniform per segment and listed in `05_DEMO_VIDEO_TIMELINE.md`. Title/closing cards, lower-thirds and the watermark were generated with Pillow (`make_video_assets.py`); the six architecture diagrams were rendered from hand-built HTML/SVG sources (`make_arch_sources.py` → `render_arch.cjs`).
5. **Encoding.** Each segment was normalised to 1920×1080@30 yuv420p H.264, chapters were concatenated, overlaid and cut to the exact frame count (`-frames:v N*30`), and the nine chapters were concatenated and re-encoded once to H.264 High@L4.1 CRF 18 with `-an -movflags +faststart`.

## 4. Screenshots captured during the same real runs

The 19 full-run screenshots in `screenshots/full_run/` and the 8 canonical PNGs in `screenshots/` were taken by Playwright from the live browser during the recorded takes (the cursor overlay is part of the page screenshot). They are not post-edited; see `screenshots/INDEX.md`.

## 5. Limitations of this verification

- `ffprobe` is not available on this host; the MP4 was verified with `ffmpeg -i`, a complete decode pass and a custom box parser instead (all three agree: 8,100 frames, 270.0 s, 30 fps, 1920×1080, H.264 High L4.1, no audio track).
- The custom parser reads `ftyp/moov/trak/mdia/mdhd/hdlr/minf/stbl/stsd/avcC/stts/mvhd/tkhd`; it is not a full conformance validator.
- The voice-over is a written script; no audio was produced with AI tools. If a human narration is later muxed, re-run `verify_video.py` to confirm the audio stream is the only change.
