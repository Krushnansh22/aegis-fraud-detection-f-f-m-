"""Build the AEGIS Round 2 demo video (4:30, 1920x1080, 30fps, H.264, silent).

Pipeline per chapter:
  1. trim raw clip(s), apply speed factor, normalise to 1920x1080@30 yuv420p H.264 (intermediate)
  2. concat segments (stream copy)
  3. overlay chapter lower-third (from t=0.35s) + persistent synthetic-data watermark,
     cut to exactly N*30 frames  -> chapter_NN.mp4
Title / closing cards are static PNG -> H.264 clips; architecture chapter = 6 diagrams x 5s (slow zoom).
Final: concat 9 chapters -> re-encode H.264 High, yuv420p, 30fps, CRF 18, faststart, no audio.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

FFMPEG = r"C:\Users\ADMIN\AppData\Local\Temp\aegis-r2\tools\iio\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe"
REPO = Path(r"C:\Users\ADMIN\Documents\EDI PROJECT\aegis")
R2 = REPO / "docs" / "incursion2027" / "round2"
VIDEO = R2 / "video"
RAW = VIDEO / "raw_clips"
OVER = VIDEO / "overlays"
CARDS = VIDEO / "cards"
ARCH = R2 / "architecture"
EDIT = Path(r"C:\Users\ADMIN\AppData\Local\Temp\aegis-r2\edit")
SEG = EDIT / "segments"
CH = EDIT / "chapters"
FINAL = VIDEO / "AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4"
FPS = 30
W, H = 1920, 1080
os_environ = __import__("os").environ
os_environ["PYTHONIOENCODING"] = "utf-8"


def run(cmd: list[str], verbose=False) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if verbose:
        print(" ".join(cmd)[:300])
    if p.returncode != 0:
        print("FFMPEG FAILED:", " ".join(cmd)[:500])
        print(p.stderr[-2500:])
        raise SystemExit(1)
    return p


def duration(path: Path) -> float:
    p = subprocess.run([FFMPEG, "-hide_banner", "-i", str(path)], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", p.stderr)
    if not m:
        raise RuntimeError(f"no duration for {path}")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def seg_norm(src: Path, start: float, end: float, speed: float, out: Path) -> float:
    """Trim [start,end] from src, speed it up, normalise to 1920x1080@30 H.264."""
    out.parent.mkdir(parents=True, exist_ok=True)
    length = end - start
    vf = f"setpts=(PTS-STARTPTS)/{speed:.6f},fps={FPS},scale={W}:{H}:flags=lanczos,format=yuv420p"
    run([FFMPEG, "-y", "-v", "error", "-ss", f"{start:.3f}", "-i", str(src), "-t", f"{length:.3f}",
         "-vf", vf, "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "15", "-pix_fmt", "yuv420p",
         "-r", str(FPS), "-video_track_timescale", "15360", str(out)])
    d = duration(out)
    print(f"   seg {out.name}: src[{start:.2f},{end:.2f}] len={length:.2f}s /{speed:.3f} -> {d:.3f}s")
    return d


def concat_copy(parts: list[Path], out: Path) -> None:
    lst = out.with_suffix(".txt")
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    run([FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)])
    print(f"   concat -> {out.name}: {duration(out):.3f}s")


def overlay_and_cut(base: Path, seconds: float, out: Path, lower: Path | None, watermark: Path | None,
                    frames_limit: bool = True) -> None:
    cmd = [FFMPEG, "-y", "-v", "error", "-i", str(base)]
    idx = 1
    lower_i = wm_i = None
    if lower is not None:
        cmd += ["-i", str(lower)]
        lower_i = idx
        idx += 1
    if watermark is not None:
        cmd += ["-i", str(watermark)]
        wm_i = idx
        idx += 1
    fc = []
    cur = "[0:v]"
    if lower_i is not None:
        fc.append(f"[0:v][{lower_i}:v]overlay=0:0:enable='gte(t,0.35)'[v1]")
        cur = "[v1]"
    if wm_i is not None:
        nxt = "[v2]" if lower_i is not None else "[v1]"
        fc.append(f"{cur}[{wm_i}:v]overlay=0:0{nxt}")
        cur = nxt
    fc.append(f"{cur}fps={FPS},format=yuv420p[vout]")
    cmd += ["-filter_complex", ";".join(fc), "-map", "[vout]", "-an",
            "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-r", str(FPS),
            "-video_track_timescale", "15360"]
    if frames_limit:
        cmd += ["-frames:v", str(int(round(seconds * FPS)))]
    cmd += [str(out)]
    run(cmd)
    print(f"   chapter {out.name}: target={seconds:.2f}s frames={int(round(seconds*FPS))} actual={duration(out):.3f}s")


def build_raw_chapter(name: str, segments_spec: list[tuple[str, float, float | None, float | None]], target: float,
                      lower: Path, watermark: Path, solve_last: bool = True) -> None:
    """segments_spec: list of (raw_file, start, end_or_None_to_solve, speed_or_None)."""
    print(f"== chapter {name} target={target}s")
    segs: list[Path] = []
    others_total = 0.0
    solved = None
    durs = []
    for i, (raw, st, en, sp) in enumerate(segments_spec):
        src = RAW / raw
        dur = duration(src)
        end = en if en is not None else dur - 0.08
        if sp is None:
            # solve speed for the last segment to hit target + 0.03s margin
            want = target + 0.03 - others_total
            length = end - st
            speed = length / want
            print(f"   solving last segment: len={length:.2f}s want={want:.3f}s -> speed={speed:.4f}")
            solved = (raw, st, end, speed)
            segs.append((src, st, end, speed))
        else:
            others_total += (end - st) / sp
            segs.append((src, st, end, sp))
    parts = []
    for i, (src, st, en, sp) in enumerate(segs):
        p = SEG / f"{name}_{i}.mp4"
        seg_norm(src, st, en, sp, p)
        parts.append(p)
        durs.append(duration(p))
    base = EDIT / f"{name}_base.mp4"
    if len(parts) == 1:
        shutil.copyfile(parts[0], base)
    else:
        concat_copy(parts, base)
    print(f"   base total={duration(base):.3f}s (sum segs={sum(durs):.3f}s)")
    overlay_and_cut(base, target, CH / f"{name}.mp4", lower, watermark)
    return solved


def build_slides(name: str, images: list[Path], per_image: float, lower: Path, watermark: Path) -> None:
    print(f"== chapter {name}: {len(images)} slides x {per_image}s")
    frames = int(round(per_image * FPS))
    parts = []
    for i, img in enumerate(images):
        out = SEG / f"{name}_slide_{i}.mp4"
        # slow zoom from 1.00 to 1.02 across the slide (keeps 64px margins visible)
        z = f"1+0.02*on/{max(frames - 1, 1)}"
        vf = (f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS},"
              f"format=yuv420p")
        run([FFMPEG, "-y", "-v", "error", "-loop", "1", "-framerate", str(FPS), "-i", str(img),
             "-vf", vf, "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "15",
             "-pix_fmt", "yuv420p", "-r", str(FPS), "-video_track_timescale", "15360", str(out)])
        parts.append(out)
        print(f"   slide {i+1}: {img.name} -> {duration(out):.3f}s")
    base = EDIT / f"{name}_base.mp4"
    concat_copy(parts, base)
    overlay_and_cut(base, per_image * len(images), CH / f"{name}.mp4", lower, watermark)


def build_card(name: str, png: Path, seconds: float, out: Path) -> None:
    print(f"== card {name} ({seconds}s)")
    documents = [FFMPEG, "-y", "-v", "error", "-loop", "1", "-framerate", str(FPS), "-i", str(png),
                 "-frames:v", str(int(round(seconds * FPS))), "-an", "-c:v", "libx264", "-preset", "medium",
                 "-crf", "16", "-pix_fmt", "yuv420p", "-r", str(FPS), "-tune", "stillimage",
                 "-video_track_timescale", "15360", str(out)]
    run(documents)
    print(f"   card -> {out.name}: {duration(out):.3f}s")


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    for d in (SEG, CH):
        d.mkdir(parents=True, exist_ok=True)
    meta = {}
    if what in ("all", "chapters"):
        # 00 title card (20s)
        build_card("intro", CARDS / "00_title_agenda.png", 20.0, CH / "ch00_intro.mp4")
        # 01 overview (20s) - single segment, solve speed
        seg_norm(RAW / "raw_overview.webm", 2.0, min(32.75, duration(RAW / "raw_overview.webm") - 0.1),
                 (min(32.75, duration(RAW / "raw_overview.webm") - 0.1) - 2.0) / 20.03, SEG / "01_overview_0.mp4")
        shutil.copyfile(SEG / "01_overview_0.mp4", EDIT / "01_overview_base.mp4")
        overlay_and_cut(EDIT / "01_overview_base.mp4", 20.0, CH / "ch01_overview.mp4", OVER / "lower_third_01.png", OVER / "watermark.png")
        meta["overview"] = {"seg": [2.0, 32.75], "speed": round((32.75 - 2.0) / 20.03, 4)}

        # 02 monitoring (40s)
        d = duration(RAW / "raw_monitoring.webm")
        end = d - 0.2
        seg_norm(RAW / "raw_monitoring.webm", 1.4, end, (end - 1.4) / 40.03, SEG / "02_monitoring_0.mp4")
        overlay_and_cut(SEG / "02_monitoring_0.mp4", 40.0, CH / "ch02_monitoring.mp4", OVER / "lower_third_02.png", OVER / "watermark.png")
        meta["monitoring"] = {"seg": [1.4, round(end, 2)], "speed": round((end - 1.4) / 40.03, 4)}

        # 03 detection (40s)
        d = duration(RAW / "raw_detection.webm")
        end = d - 0.15
        seg_norm(RAW / "raw_detection.webm", 0.5, end, (end - 0.5) / 40.03, SEG / "03_detection_0.mp4")
        overlay_and_cut(SEG / "03_detection_0.mp4", 40.0, CH / "ch03_detection.mp4", OVER / "lower_third_03.png", OVER / "watermark.png")
        meta["detection"] = {"seg": [0.5, round(end, 2)], "speed": round((end - 0.5) / 40.03, 4)}

        # 04 graph (40s)
        d = duration(RAW / "raw_graph.webm")
        end = d - 0.15
        seg_norm(RAW / "raw_graph.webm", 0.4, end, (end - 0.4) / 40.03, SEG / "04_graph_0.mp4")
        overlay_and_cut(SEG / "04_graph_0.mp4", 40.0, CH / "ch04_graph.mp4", OVER / "lower_third_04.png", OVER / "watermark.png")
        meta["graph"] = {"seg": [0.4, round(end, 2)], "speed": round((end - 0.4) / 40.03, 4)}

        # 05 investigation (40s, 6 segments, last solved)
        solved = build_raw_chapter("ch05_investigation", [
            ("raw_investigation.webm", 15.5, 29.5, 1.65),
            ("raw_investigation.webm", 29.5, 44.0, 2.0),
            ("raw_investigation.webm", 44.5, 50.5, 1.5),
            ("raw_investigation.webm", 57.8, 65.5, 1.7),
            ("raw_investigation.webm", 69.0, 79.2, 1.75),
            ("raw_investigation.webm", 79.4, None, None),
        ], 40.0, OVER / "lower_third_05.png", OVER / "watermark.png")
        meta["investigation"] = {"segments": [[15.5, 29.5, 1.65], [29.5, 44.0, 2.0], [44.5, 50.5, 1.5], [57.8, 65.5, 1.7], [69.0, 79.2, 1.75], [79.4, round(solved[2], 2), round(solved[3], 4)]]}

        # 06 architecture (30s, 6 diagrams x 5s)
        build_slides("ch06_architecture", [
            ARCH / "01_system_context.png", ARCH / "02_event_flow_sequence.png", ARCH / "03_detection_and_scoring.png",
            ARCH / "04_investigation_workflow.png", ARCH / "05_data_model.png", ARCH / "06_demo_profile_topology.png",
        ], 5.0, OVER / "lower_third_06.png", OVER / "watermark.png")

        # 07 validation (25s, 5 segments, last solved)
        solved = build_raw_chapter("ch07_validation", [
            ("raw_validation.webm", 4.0, 8.5, 1.3),
            ("raw_validation.webm", 8.5, 19.5, 1.9),
            ("raw_validation.webm", 21.0, 27.5, 1.35),
            ("raw_validation.webm", 30.5, 38.0, 1.6),
            ("raw_validation.webm", 38.5, None, None),
        ], 25.0, OVER / "lower_third_07.png", OVER / "watermark.png")
        meta["validation"] = {"segments": [[4.0, 8.5, 1.3], [8.5, 19.5, 1.9], [21.0, 27.5, 1.35], [30.5, 38.0, 1.6], [38.5, round(solved[2], 2), round(solved[3], 4)]]}

        # 08 closing card (15s)
        build_card("close", CARDS / "99_close.png", 15.0, CH / "ch08_close.mp4")
        (EDIT / "edit_meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        print("meta:", json.dumps(meta))

    if what in ("all", "final"):
        order = ["ch00_intro", "ch01_overview", "ch02_monitoring", "ch03_detection", "ch04_graph",
                 "ch05_investigation", "ch06_architecture", "ch07_validation", "ch08_close"]
        parts = [CH / f"{n}.mp4" for n in order]
        for p in parts:
            print(f"  {p.name}: {duration(p):.3f}s")
        lst = EDIT / "final_concat.txt"
        lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
        run([FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
             "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-profile:v", "high", "-level", "4.1",
             "-pix_fmt", "yuv420p", "-r", str(FPS), "-g", "60", "-movflags", "+faststart",
             "-metadata", "title=AEGIS v3 - INCURSION 2027 Round 2 working prototype demo (synthetic data, silent)",
             "-metadata", "comment=Synthetic data only. Recorded from the real local application; see docs/incursion2027/round2/video/VIDEO_RECORDING_VERIFICATION.md",
             str(FINAL)])
        print("FINAL:", FINAL, f"{FINAL.stat().st_size/1e6:.2f} MB", f"{duration(FINAL):.3f}s")


if __name__ == "__main__":
    main()
