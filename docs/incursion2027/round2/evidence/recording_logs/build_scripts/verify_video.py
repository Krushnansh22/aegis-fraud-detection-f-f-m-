"""Verify the final Round 2 MP4 without ffprobe:
  1. ffmpeg -i header inspection (codec, profile, size, fps, no audio)
  2. full decode pass (errors, decoded frame count via -progress)
  3. custom ISO-BMFF box parser (ftyp, moov, trak handlers, mdhd, stsd avc1, stts -> fps/frames)
Writes JSON to evidence/recording_logs/video_verification.json and prints a report.
"""
from __future__ import annotations

import json
import struct
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

FFMPEG = r"C:\Users\ADMIN\AppData\Local\Temp\aegis-r2\tools\iio\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe"
REPO = Path(r"C:\Users\ADMIN\Documents\EDI PROJECT\aegis")
R2 = REPO / "docs" / "incursion2027" / "round2"
FINAL = R2 / "video" / "AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4"
OUT = R2 / "evidence" / "recording_logs" / "video_verification.json"


def ffmpeg_info(path: Path) -> list[str]:
    p = subprocess.run([FFMPEG, "-hide_banner", "-i", str(path)], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    lines = [l.strip() for l in p.stderr.splitlines() if l.strip()]
    return lines


def full_decode(path: Path):
    p = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-map", "0:v:0", "-f", "null", "-", "-progress", "pipe:1", "-nostats"],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    frames = None
    t = None
    for line in p.stdout.splitlines():
        if line.startswith("frame="):
            frames = int(line.split("=")[1].strip())
        elif line.startswith("out_time_us=") or line.startswith("out_time_ms="):
            v = line.split("=")[1].strip()
            if v.isdigit():
                t = int(v) / 1_000_000
    return {"returncode": p.returncode, "stderr": p.stderr.strip()[:500], "decoded_frames": frames, "decoded_seconds": t}


def boxes(data: bytes, start: int, end: int, depth=0):
    out = []
    pos = start
    while pos + 8 <= end:
        size, typ = struct.unpack(">I4s", data[pos:pos + 8])
        hdr = 8
        if size == 1:
            size = struct.unpack(">Q", data[pos + 8:pos + 16])[0]
            hdr = 16
        elif size == 0:
            size = end - pos
        if size < hdr or pos + size > end:
            break
        t = typ.decode("latin1")
        out.append((t, pos, hdr, size, depth))
        pos += size
    return out


def parse_mp4(path: Path) -> dict:
    data = path.read_bytes()
    top = boxes(data, 0, len(data))
    top_names = [b[0] for b in top]
    result = {"file_size_bytes": len(data), "top_level_boxes": top_names}
    moov = next((b for b in top if b[0] == "moov"), None)
    if not moov:
        raise RuntimeError("no moov box")
    mstart, mhdr, msize = moov[1], moov[2], moov[3]
    children = boxes(data, mstart + mhdr, mstart + msize)
    # mvhd
    mv = next((b for b in children if b[0] == "mvhd"), None)
    if mv:
        p = mv[1] + mv[2]
        ver = data[p]
        if ver == 1:
            timescale, duration = struct.unpack(">IQ", data[p + 20:p + 32])
        else:
            timescale, duration = struct.unpack(">II", data[p + 12:p + 20])
        result["movie_timescale"] = timescale
        result["movie_duration_ticks"] = duration
        result["movie_duration_s"] = round(duration / timescale, 4)
    traks = []
    for t, pos, hdr, size, _ in children:
        if t != "trak":
            continue
        tc = boxes(data, pos + hdr, pos + size)
        trak = {}
        mdia = next((b for b in tc if b[0] == "mdia"), None)
        tkhd = next((b for b in tc if b[0] == "tkhd"), None)
        if tkhd:
            p = tkhd[1] + tkhd[2]
            ver = data[p]
            if ver == 1:
                w, h = struct.unpack(">II", data[p + 88:p + 96])
            else:
                w, h = struct.unpack(">II", data[p + 76:p + 84])
            trak["tkhd_width"] = w / 65536
            trak["tkhd_height"] = h / 65536
        if mdia:
            mc = boxes(data, mdia[1] + mdia[2], mdia[1] + mdia[3])
            hdlr = next((b for b in mc if b[0] == "hdlr"), None)
            if hdlr:
                p = hdlr[1] + hdlr[2]
                trak["handler"] = data[p + 8:p + 12].decode("latin1")
            mdhd = next((b for b in mc if b[0] == "mdhd"), None)
            if mdhd:
                p = mdhd[1] + mdhd[2]
                ver = data[p]
                if ver == 1:
                    ts, dur = struct.unpack(">IQ", data[p + 20:p + 32])
                else:
                    ts, dur = struct.unpack(">II", data[p + 12:p + 20])
                trak["media_timescale"] = ts
                trak["media_duration_ticks"] = dur
                trak["media_duration_s"] = round(dur / ts, 4)
            minf = next((b for b in mc if b[0] == "minf"), None)
            if minf:
                stbl = None
                for b in boxes(data, minf[1] + minf[2], minf[1] + minf[3]):
                    if b[0] == "stbl":
                        stbl = b
                if stbl:
                    sc = boxes(data, stbl[1] + stbl[2], stbl[1] + stbl[3])
                    stsd = next((b for b in sc if b[0] == "stsd"), None)
                    if stsd:
                        p = stsd[1] + stsd[2] + 8  # version/flags + entry count
                        esize, etype = struct.unpack(">I4s", data[p:p + 8])
                        trak["sample_entry"] = etype.decode("latin1")
                        if etype in (b"avc1", b"hvc1", b"vp09"):
                            w, h = struct.unpack(">HH", data[p + 32:p + 36])
                            trak["coded_width"] = w
                            trak["coded_height"] = h
                            # avcC profile/level
                            if etype == b"avc1":
                                q = p + 86
                                while q + 8 <= p + esize:
                                    bsz, btyp = struct.unpack(">I4s", data[q:q + 8])
                                    if btyp == b"avcC":
                                        trak["avc_profile_idc"] = data[q + 9]
                                        trak["avc_level_idc"] = data[q + 11] / 10.0
                                        break
                                    q += bsz
                    stts = next((b for b in sc if b[0] == "stts"), None)
                    if stts:
                        p = stts[1] + stts[2]
                        n = struct.unpack(">I", data[p + 4:p + 8])[0]
                        counts, deltas = [], []
                        q = p + 8
                        for _ in range(n):
                            c, d = struct.unpack(">II", data[q:q + 8])
                            counts.append(c)
                            deltas.append(d)
                            q += 8
                        total = sum(counts)
                        trak["sample_count"] = total
                        trak["stts_delta_first"] = deltas[0]
                        trak["fps_from_stts"] = round(trak["media_timescale"] / deltas[0], 3) if deltas else None
                        trak["frame_duration_constant"] = len(set(deltas)) == 1
        traks.append(trak)
    result["tracks"] = traks
    result["video_tracks"] = [t for t in traks if t.get("handler") == "vide"]
    result["audio_tracks"] = [t for t in traks if t.get("handler") == "soun"]
    result["has_audio_track"] = len(result["audio_tracks"]) > 0
    v = result["video_tracks"][0] if result["video_tracks"] else {}
    result["summary"] = {
        "video_codec_entry": v.get("sample_entry"),
        "width": v.get("coded_width"), "height": v.get("coded_height"),
        "fps": v.get("fps_from_stts"), "frames": v.get("sample_count"),
        "duration_s": v.get("media_duration_s"),
        "avc_profile_idc": v.get("avc_profile_idc"), "avc_level_idc": v.get("avc_level_idc"),
        "audio_tracks": len(result["audio_tracks"]),
    }
    return result


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else FINAL
    info = ffmpeg_info(path)
    video_lines = [l for l in info if "Video:" in l]
    audio_lines = [l for l in info if "Audio:" in l]
    dur_line = next((l for l in info if "Duration:" in l), "")
    dec = full_decode(path)
    mp4 = parse_mp4(path)
    report = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "file": str(path),
        "ffmpeg_version_note": "ffmpeg 9.0.2 (imageio-ffmpeg wheel); ffprobe not available",
        "ffmpeg_duration_line": dur_line,
        "ffmpeg_video_lines": video_lines,
        "ffmpeg_audio_lines": audio_lines,
        "full_decode": dec,
        "mp4": mp4,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print("file:", path, f"{path.stat().st_size:,} bytes")
    print(dur_line)
    for l in video_lines:
        print(l)
    print("audio lines:", audio_lines or "(none)")
    print("full decode:", json.dumps(dec))
    print("mp4 summary:", json.dumps(mp4["summary"]))
    print("tracks:", json.dumps(mp4["tracks"]))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
