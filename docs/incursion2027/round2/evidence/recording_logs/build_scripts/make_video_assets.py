"""Generate title/agenda card, closing card, chapter lower-thirds and a
persistent synthetic-data watermark for the AEGIS Round 2 demo video.

All artwork is original vector-style drawing with PIL. Rendered at 2x and
downsampled with LANCZOS for clean edges.
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path(r"C:\Users\ADMIN\Documents\EDI PROJECT\aegis")
VIDEO = REPO / "docs" / "incursion2027" / "round2" / "video"
CARDS = VIDEO / "cards"
OVER = VIDEO / "overlays"
CARDS.mkdir(parents=True, exist_ok=True)
OVER.mkdir(parents=True, exist_ok=True)

FONTS = Path(r"C:\Windows\Fonts")
S = 2  # supersample
W, H = 1920 * S, 1080 * S

NAVY = (10, 27, 51)
NAVY2 = (17, 38, 70)
BLUE = (37, 99, 235)
BLUE_SOFT = (219, 234, 254)
AMBER = (180, 83, 9)
GREEN = (5, 150, 105)
SLATE = (51, 65, 85)
MUTED = (100, 116, 139)
BORDER = (226, 232, 240)
BG = (245, 247, 251)
WHITE = (255, 255, 255)


def font(name: str, px: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), px * S)


def bold(px: int) -> ImageFont.FreeTypeFont:
    return font("segoeuib.ttf", px)


def semi(px: int) -> ImageFont.FreeTypeFont:
    return font("segoeuisl.ttf", px)


def reg(px: int) -> ImageFont.FreeTypeFont:
    return font("segoeui.ttf", px)


def light(px: int) -> ImageFont.FreeTypeFont:
    return font("segoeuil.ttf", px)


def mono(px: int) -> ImageFont.FreeTypeFont:
    return font("consola.ttf", px)


def mono_b(px: int) -> ImageFont.FreeTypeFont:
    return font("consolab.ttf", px)


def tracked(draw, xy, text, fnt, fill, spacing=3.0, anchor="la"):
    """Draw letter-spaced text; spacing in points (pre-supersample)."""
    sp = spacing * S
    widths = [draw.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + sp * (len(text) - 1)
    x, y = xy
    if anchor[0] == "m":
        x -= total / 2
    elif anchor[0] == "r":
        x -= total
    for ch, w in zip(text, widths):
        draw.text((x, y), ch, font=fnt, fill=fill, anchor="l" + anchor[1])
        x += w + sp
    return total


def rrect(draw, box, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius * S, fill=fill, outline=outline, width=width * S)


def shield_logo(draw, x, y, size=64, color=NAVY, accent=BLUE):
    """Simple original shield mark, coordinates in logical px."""
    s = size * S
    px, py = x * S, y * S
    pts = [
        (px + s * 0.50, py + s * 0.04),
        (px + s * 0.92, py + s * 0.18),
        (px + s * 0.92, py + s * 0.52),
        (px + s * 0.80, py + s * 0.76),
        (px + s * 0.50, py + s * 0.96),
        (px + s * 0.20, py + s * 0.76),
        (px + s * 0.08, py + s * 0.52),
        (px + s * 0.08, py + s * 0.18),
    ]
    draw.polygon(pts, fill=color)
    inner = [
        (px + s * 0.50, py + s * 0.20),
        (px + s * 0.78, py + s * 0.29),
        (px + s * 0.78, py + s * 0.50),
        (px + s * 0.70, py + s * 0.67),
        (px + s * 0.50, py + s * 0.80),
        (px + s * 0.30, py + s * 0.67),
        (px + s * 0.22, py + s * 0.50),
        (px + s * 0.22, py + s * 0.29),
    ]
    draw.polygon(inner, fill=NAVY2)
    # pulse line inside the shield
    lw = int(3.5 * S)
    line = [
        (px + s * 0.30, py + s * 0.50),
        (px + s * 0.42, py + s * 0.50),
        (px + s * 0.48, py + s * 0.37),
        (px + s * 0.56, py + s * 0.62),
        (px + s * 0.62, py + s * 0.48),
        (px + s * 0.71, py + s * 0.48),
    ]
    draw.line(line, fill=(255, 255, 255), width=lw, joint="curve")
    r = int(3.0 * S)
    ex, ey = line[-1]
    draw.ellipse((ex - r, ey - r, ex + r, ey + r), fill=accent)


def dots_bg(draw):
    """Subtle dot grid for light backgrounds."""
    step = 44 * S
    for gy in range(step, H, step):
        for gx in range(step, W, step):
            draw.ellipse((gx - 2, gy - 2, gx + 2, gy + 2), fill=(226, 232, 242))


# ---------------------------------------------------------------------------
# 1. Title + agenda card
# ---------------------------------------------------------------------------
def build_title():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    dots_bg(d)
    # left accent band
    d.rectangle((0, 0, 14 * S, H), fill=NAVY)
    d.rectangle((14 * S, 0, 20 * S, H), fill=BLUE)
    # soft decorative arcs / graph motif top-right
    cx, cy = int(W * 0.90), int(H * 0.16)
    for r, a in ((250, 26), (190, 34), (130, 46)):
        rr = r * S
        d.arc((cx - rr, cy - rr, cx + rr, cy + rr), 150, 380, fill=(37, 99, 235, a), width=2 * S)
    dots = [(206, 118), (330, 76), (430, 168), (480, 104), (392, 60), (286, 52), (168, 64), (470, 216), (352, 214)]
    for i, (dx, dy) in enumerate(dots):
        px, py = W - dx * S, dy * S
        for j, (ex, ey) in enumerate(dots):
            if j <= i:
                continue
            qx, qy = W - ex * S, ey * S
            if math.hypot(ex - dx, ey - dy) < 125:
                d.line((px, py, qx, qy), fill=(191, 207, 232), width=2)
        col = BLUE if i % 3 == 0 else NAVY
        rad = 7 if i % 3 == 0 else 5
        d.ellipse((px - rad * S, py - rad * S, px + rad * S, py + rad * S), fill=col)

    # brand row
    shield_logo(d, 118, 84, 62)
    d.text((196 * S, 84 * S), "AEGIS", font=bold(38), fill=NAVY)
    d.text((198 * S, 130 * S), "Financial Crime Intelligence", font=reg(19), fill=MUTED)

    # kicker
    y = 258
    rrect(d, (120 * S, (y - 14) * S, 122 * S + d.textlength("INCURSION 2027  ·  ROUND 2  ·  WORKING DEMO", font=bold(21)) + 34 * S, (y + 30) * S), 22, fill=BLUE_SOFT)
    d.text((137 * S, y * S), "INCURSION 2027  ·  ROUND 2  ·  WORKING DEMO", font=bold(21), fill=BLUE)

    # title
    d.text((112 * S, 322 * S), "AEGIS v3", font=bold(150), fill=NAVY)
    d.text((118 * S, 522 * S), "Real-time fraud detection and", font=light(60), fill=SLATE)
    d.text((118 * S, 594 * S), "mule-network investigation", font=light(60), fill=SLATE)
    d.text((120 * S, 696 * S), "A silent recording of the actually running application — synthetic data only.", font=reg(27), fill=MUTED)

    # agenda chips (2 rows x 4)
    items = [
        ("01", "Overview"), ("02", "Live Monitoring"), ("03", "Detection & Scoring"), ("04", "Graph"),
        ("05", "Investigation"), ("06", "Architecture"), ("07", "Validation"), ("08", "Impact & Close"),
    ]
    x0, y0, cw, ch, gx, gy = 120, 792, 404, 74, 18, 16
    for i, (num, label) in enumerate(items):
        cxx = x0 + (i % 4) * (cw + gx)
        cyy = y0 + (i // 4) * (ch + gy)
        rrect(d, (cxx * S, cyy * S, (cxx + cw) * S, (cyy + ch) * S), 14, fill=WHITE, outline=BORDER, width=1)
        d.text(((cxx + 22) * S, (cyy + 19) * S), num, font=mono_b(26), fill=BLUE)
        d.text(((cxx + 74) * S, (cyy + 21) * S), label, font=semi(26), fill=NAVY)

    # footer
    fy = 1016
    d.line((120 * S, (fy - 26) * S, 1800 * S, (fy - 26) * S), fill=BORDER, width=2)
    d.text((120 * S, fy * S), "SYNTHETIC DATA (SYN- IDs)   ·   LOCAL SQLITE PROFILE   ·   NO AUDIO   ·   1920×1080   ·   30 FPS", font=mono(19), fill=MUTED)
    d.text((1800 * S, fy * S), "github.com/rohan1252030019-netizen/aegis-fraud-detection", font=reg(19), fill=MUTED, anchor="ra")

    img = img.resize((1920, 1080), Image.LANCZOS)
    out = CARDS / "00_title_agenda.png"
    img.save(out, optimize=True)
    print("wrote", out)


# ---------------------------------------------------------------------------
# 2. Closing card (dark)
# ---------------------------------------------------------------------------
def build_close():
    img = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(img)
    # subtle grid
    for gx in range(0, W, 60 * S):
        d.line((gx, 0, gx, H), fill=(15, 34, 63), width=1)
    for gy in range(0, H, 60 * S):
        d.line((0, gy, W, gy), fill=(15, 34, 63), width=1)
    d.rectangle((0, 0, W, 10 * S), fill=BLUE)

    shield_logo(d, 118, 76, 58, color=(255, 255, 255), accent=(147, 197, 253))
    d.text((192 * S, 78 * S), "AEGIS", font=bold(36), fill=WHITE)
    d.text((194 * S, 122 * S), "Financial Crime Intelligence", font=reg(18), fill=(148, 163, 184))

    d.text((118 * S, 206 * S), "What this recording demonstrated", font=bold(66), fill=WHITE)
    d.text((120 * S, 300 * S), "Every screen was driven live in the local stack: FastAPI gateway · Next.js console · standalone ML inference service · parity outbox consumer.", font=reg(25), fill=(203, 213, 225))

    cols = [
        ("VERIFIED IN THIS RUN", GREEN, (167, 243, 208), [
            "Prior-day synthetic stream: 12 events scored, 0 flagged",
            "Day-of wave ticks: 24 events → 6 continuous-ML alerts",
            "Live realtime score: 100% critical, SHAP driver shown",
            "Mule hub graph: 14 accounts · 16 links explored",
            "Alert → case → local investigation → analyst decision",
            "Audit hash chain re-verified from the console",
        ]),
        ("HONEST LIMITATIONS", AMBER, (253, 230, 138), [
            "Synthetic data only (PaySim-style); no real bank traffic",
            "PaySim PR-AUC is inflated by the full_drain_flag artifact",
            "SQLite/WAL laptop profile — not a distributed deployment",
            "Redis, Neo4j, Kafka, ClickHouse, TimescaleDB disabled here",
            "Model registry reports DEGRADED (artifact runtime mismatch)",
            "No production or bank-grade compliance claim is made",
        ]),
        ("REPOSITORY & DOCS", BLUE, (191, 219, 254), [
            "github.com/rohan1252030019-netizen/",
            ">>aegis-fraud-detection",
            "docs/incursion2027/round2 — all Round 2 deliverables",
            "video/ — this MP4, SRT timestamps, voice-over scripts",
            "screenshots/ · architecture/ · presentation/ · evidence/",
            "Deterministic fixtures under round2/demo/fixtures",
            "Built for INCURSION 2027 Round 2 · 31 Dec 2026",
        ]),
    ]
    cw = 552
    gap = 26
    x0 = 118
    ty = 396
    for i, (head, accent, accent_text, lines) in enumerate(cols):
        cx = x0 + i * (cw + gap)
        rrect(d, (cx * S, ty * S, (cx + cw) * S, 962 * S), 18, fill=(15, 33, 61), outline=(34, 56, 92), width=2)
        d.rectangle(((cx) * S, (ty + 30) * S, (cx + 6) * S, (ty + 62) * S), fill=accent)
        tracked(d, ((cx + 24) * S, (ty + 30) * S), head, bold(20), accent_text, spacing=2.0)
        ly = ty + 92
        def wrap_line(line: str, fnt, max_w: float) -> list[str]:
            out_lines: list[str] = []
            cur = ""
            for tok in line.split(" "):
                trial = (cur + " " + tok).strip()
                if cur and d.textlength(trial, font=fnt) > max_w:
                    out_lines.append(cur)
                    cur = tok
                else:
                    cur = trial
            if cur:
                out_lines.append(cur)
            return out_lines

        for line in lines:
            cont = line.startswith(">>")
            if cont:
                line = line[2:]
            wrapped = wrap_line(line, reg(23), (cw - 56) * S)
            if not cont:
                d.ellipse(((cx + 26) * S, (ly + 11) * S, (cx + 33) * S, (ly + 18) * S), fill=accent)
            for wl in wrapped:
                assert d.textlength(wl, font=reg(23)) <= (cw - 50) * S, wl
                d.text(((cx + 46) * S, ly * S), wl, font=reg(23), fill=(226, 232, 240))
                ly += 31
            if not cont:
                ly += 10

    fy = 1014
    d.line((118 * S, (fy - 24) * S, 1802 * S, (fy - 24) * S), fill=(34, 56, 92), width=2)
    d.text((118 * S, fy * S), "SYNTHETIC DATA ONLY  ·  LOCAL VERIFICATION, NOT PRODUCTION CERTIFICATION  ·  SILENT SCREEN RECORDING", font=mono(19), fill=(148, 163, 184))
    d.text((1802 * S, fy * S), "Thank you — questions welcome", font=reg(20), fill=(203, 213, 225), anchor="ra")

    img = img.resize((1920, 1080), Image.LANCZOS)
    out = CARDS / "99_close.png"
    img.save(out, optimize=True)
    print("wrote", out)


# ---------------------------------------------------------------------------
# 3. Lower thirds per chapter (transparent 1920x1080)
# ---------------------------------------------------------------------------
CHAPTERS = [
    ("01", "Overview", "Seeded workspace: 35 synthetic accounts · 89 transactions · 3 verified baseline alerts"),
    ("02", "Live Monitoring", "Seeded prior-day stream: outbox health, captured events, evidence and account risk timeline"),
    ("03", "Detection & Scoring", "Simulator ticks drive continuous ML; one event is then scored in real time with SHAP reasons"),
    ("04", "Graph", "Exploring the mule hub SYN-ACC-MULE-HUB-01 — 14 accounts · 16 links discovered from the ledger"),
    ("05", "Investigation", "Alert → case → local investigation → analyst decision → case timeline"),
    ("06", "Architecture", "How the pieces fit: ingestion, outbox, continuous ML, case workbench and audit chain"),
    ("07", "Validation & Scalability", "Honest service health, model-registry limits, audit verification and the measured benchmark envelope"),
    ("08", "Impact & Close", "What was verified, what is out of scope, and where the full evidence lives"),
]


def build_lower_thirds():
    for num, title, sub in CHAPTERS:
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        f_num = mono_b(24)
        f_title = bold(34)
        f_sub = reg(19)
        pad_x = 26
        w_num = d.textlength(num, font=f_num)
        w_title = d.textlength(title, font=f_title)
        w_sub = d.textlength(sub, font=f_sub)
        top_w = max(w_title, w_sub)
        box_w = int(pad_x + 12 + 22 + top_w + 34)
        box_h = 116
        bx = 56
        by = 1080 - box_h - 44 - 46  # leave room for the watermark strip below
        sh = 8
        # soft shadow
        rrect(d, ((bx + sh) * S, (by + sh) * S, (bx + box_w + sh) * S, (by + box_h + sh) * S), 16, fill=(10, 27, 51, 40))
        rrect(d, (bx * S, by * S, (bx + box_w) * S, (by + box_h) * S), 16, fill=(255, 255, 255, 242), outline=(203, 213, 225, 255), width=1)
        d.rectangle((bx * S, (by + 18) * S, (bx + 7) * S, (by + box_h - 18) * S), fill=(37, 99, 235, 255))
        tx = bx + pad_x + 8
        tw = d.textlength(num, font=f_num)
        d.text((tx * S, (by + 17) * S), num, font=f_num, fill=(37, 99, 235, 255))
        d.text(((tx + tw + 14) * S, (by + 11) * S), title, font=f_title, fill=(10, 27, 51, 255))
        d.text((tx * S, (by + 69) * S), sub, font=f_sub, fill=(71, 85, 105, 255))
        out = OVER / f"lower_third_{num}.png"
        # downsample with premultiplied alpha to avoid dark fringes
        img = img.resize((1920, 1080), Image.LANCZOS)
        img.save(out)
        print("wrote", out)


def build_watermark():
    wm = "SYNTHETIC DATA  ·  LOCAL SQLITE PROFILE  ·  NO AUDIO"
    f = mono_b(22)
    tmp = Image.new("RGBA", (10, 10))
    d = ImageDraw.Draw(tmp)
    tw = d.textlength(wm, font=f)
    bw, bh = int(tw + 44), 46
    strip = Image.new("RGBA", (bw * S, bh * S), (0, 0, 0, 0))
    ds = ImageDraw.Draw(strip)
    ds.rounded_rectangle((0, 0, bw * S - 1, bh * S - 1), radius=10 * S, fill=(10, 27, 51, 196))
    ds.ellipse((16 * S, (bh / 2 - 4) * S, 24 * S, (bh / 2 + 4) * S), fill=(52, 211, 153, 255))
    ds.text((34 * S, (bh / 2 - 13) * S), wm, font=f, fill=(255, 255, 255, 255))
    strip = strip.resize((bw, bh), Image.LANCZOS)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    x = W - bw - 44
    y = H - bh - 30
    img.paste(strip, (x, y), strip)
    out = OVER / "watermark.png"
    img.save(out)
    print("wrote", out)


if __name__ == "__main__":
    build_title()
    build_close()
    build_lower_thirds()
    build_watermark()
