"""Generate the 6 AEGIS Round 2 architecture diagrams as editable HTML/SVG
sources. Render each with render_arch.cjs (Playwright) at 1920x1080.

Everything is drawn from the actual repository code paths and the local demo
profile used in the recording. Nothing here implies a deployed/production system.
"""
from __future__ import annotations

from pathlib import Path

R2 = Path(r"C:\Users\ADMIN\Documents\EDI PROJECT\aegis\docs\incursion2027\round2")
SRC = R2 / "architecture" / "editable_sources"
SRC.mkdir(parents=True, exist_ok=True)

NAVY = "#0A1B33"
SLATE = "#334155"
MUTED = "#64748B"
BLUE = "#2563EB"
GREEN = "#059669"
AMBER = "#B45309"
RED = "#B91C1C"
PURPLE = "#6D28D9"
TEAL = "#0F766E"
BORDER = "#CBD5E1"
BG = "#F5F7FB"

_marker_colors = {BLUE, GREEN, AMBER, RED, PURPLE, TEAL, MUTED, NAVY}


def marker_defs() -> str:
    out = []
    for c in _marker_colors:
        cid = c.replace("#", "")
        out.append(
            f'<marker id="ah-{cid}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
        )
    return "<defs>" + "".join(out) + "</defs>"


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def page(title: str, kicker: str, subtitle: str, body: str, footer: str, num: str, dark=False) -> str:
    bg = BG if not dark else NAVY
    fg = NAVY if not dark else "#FFFFFF"
    sub = MUTED if not dark else "#94A3B8"
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>{esc(title)}</title>
<style>
  html,body {{ margin:0; padding:0; width:1920px; height:1080px; overflow:hidden; background:{bg}; }}
  * {{ box-sizing:border-box; }}
  body {{ font-family:'Segoe UI', system-ui, sans-serif; color:{fg}; }}
  .dotgrid {{ position:absolute; inset:0; background-image:radial-gradient(#DFE6F0 1.6px, transparent 1.6px); background-size:44px 44px; }}
  .header {{ position:absolute; left:64px; top:44px; right:64px; }}
  .kicker {{ font-family:Consolas, monospace; font-weight:700; font-size:16px; letter-spacing:2.5px; color:{BLUE if not dark else '#93C5FD'}; }}
  .title {{ font-size:42px; font-weight:700; letter-spacing:-0.5px; margin-top:6px; }}
  .subtitle {{ font-size:19px; color:{sub}; margin-top:8px; max-width:1600px; line-height:1.35; }}
  .footer {{ position:absolute; left:64px; right:64px; bottom:26px; display:flex; justify-content:space-between; font-family:Consolas, monospace; font-size:14px; color:{sub}; border-top:1px solid {BORDER if not dark else '#22385C'}; padding-top:12px; }}
  .stage {{ position:absolute; left:0; top:0; width:1920px; height:1080px; }}
  svg text {{ font-family:'Segoe UI', system-ui, sans-serif; }}
</style></head>
<body>
  <div class="dotgrid"></div>
  <div class="header">
    <div class="kicker">{esc(kicker)}</div>
    <div class="title">{esc(title)}</div>
    <div class="subtitle">{esc(subtitle)}</div>
  </div>
  <svg class="stage" viewBox="0 0 1920 1080" xmlns="http://www.w3.org/2000/svg">
    {marker_defs()}
    {body}
  </svg>
  <div class="footer"><span>{esc(footer)}</span><span>AEGIS v3 · INCURSION 2027 ROUND 2 · {esc(num)} / 06</span></div>
</body></html>"""


def box(x, y, w, h, title, lines=(), accent=BLUE, fill="#FFFFFF", dashed=False, title_size=21,
        line_size=15.5, line_gap=21.5, title_color=NAVY, tag=None, tag_color=None, line_color=SLATE,
        radius=14, stroke=BORDER, bold_lines=(), opacity=1.0, center_title=False, title_y=32):
    dash = ' stroke-dasharray="7 5"' if dashed else ""
    s = [f'<g opacity="{opacity}">']
    s.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}" stroke="{stroke}" stroke-width="1.6"{dash}/>')
    if accent:
        s.append(f'<rect x="{x}" y="{y + 12}" width="6" height="{h - 24}" rx="3" fill="{accent}"/>')
    tx = x + 22
    if center_title:
        s.append(f'<text x="{x + w / 2}" y="{y + title_y}" font-size="{title_size}" font-weight="700" fill="{title_color}" text-anchor="middle">{esc(title)}</text>')
    else:
        s.append(f'<text x="{tx}" y="{y + title_y}" font-size="{title_size}" font-weight="700" fill="{title_color}">{esc(title)}</text>')
    if tag:
        tc = tag_color or accent or MUTED
        tw = 9.2 * len(tag) + 22
        tgy = y + h - 36
        s.append(f'<rect x="{x + w - tw - 14}" y="{tgy}" width="{tw}" height="24" rx="12" fill="{tc}" opacity="0.12"/>')
        s.append(f'<text x="{x + w - 14 - tw / 2}" y="{tgy + 17}" font-size="12.5" font-weight="700" fill="{tc}" text-anchor="middle" font-family="Consolas, monospace">{esc(tag)}</text>')
    ly = y + 32 + (line_size + 5 if not center_title else 0) + (title_size - 16) if False else y + title_y + 24
    for i, ln in enumerate(lines):
        weight = "700" if i in bold_lines else "400"
        col = NAVY if i in bold_lines else line_color
        s.append(f'<text x="{tx}" y="{ly}" font-size="{line_size}" font-weight="{weight}" fill="{col}">{esc(ln)}</text>')
        ly += line_gap
    s.append("</g>")
    return "".join(s)


def arr(pts, color=BLUE, dashed=False, width=2.6, both=False, marker=True):
    cid = color.replace("#", "")
    d = "M " + " L ".join(f"{x},{y}" for x, y in pts)
    dash = ' stroke-dasharray="8 6"' if dashed else ""
    m = f' marker-end="url(#ah-{cid})"' if marker else ""
    mb = f' marker-start="url(#ah-{cid})"' if both else ""
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linejoin="round" stroke-linecap="round"{dash}{m}{mb}/>'


def text(x, y, s, size=16, color=SLATE, weight="400", anchor="start", mono=False, spacing=None):
    ff = ' font-family="Consolas, monospace"' if mono else ""
    ls = f' letter-spacing="{spacing}"' if spacing else ""
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}" text-anchor="{anchor}"{ff}{ls}>{esc(s)}</text>'


def pill(x, y, label, color=BLUE, size=14, fill_opacity=0.11, h=30, mono=False, text_color=None):
    w = (8.6 if mono else 9.2) * len(label) + 24
    tc = text_color or color
    ff = ' font-family="Consolas, monospace"' if mono else ""
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h / 2}" fill="{color}" opacity="{fill_opacity}"/>'
        f'<text x="{x + w / 2}" y="{y + h / 2 + size * 0.36}" font-size="{size}" font-weight="700" fill="{tc}" text-anchor="middle"{ff}>{esc(label)}</text>'
    )


def num_circle(cx, cy, n, color=BLUE, r=17):
    return (
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{color}"/>'
        f'<text x="{cx}" y="{cy + 6}" font-size="17" font-weight="700" fill="#FFFFFF" text-anchor="middle">{n}</text>'
    )


# ===========================================================================
# 01 — System context
# ===========================================================================
def d01():
    b = []
    y0 = 190
    # Row 1: browser -> web -> api -> sqlite
    b.append(box(64, y0, 300, 150, "Analyst browser", [
        "Chromium (Playwright recording)",
        "1920×1080 console session",
        "Demo user: ADMIN role",
    ], accent=MUTED, tag="CLIENT"))
    b.append(arr([(364, y0 + 75), (414, y0 + 75)], NAVY))
    b.append(box(414, y0, 360, 150, "Next.js console  :3000", [
        "apps/web · standalone server.js",
        "Dashboard · Live Monitoring · Simulator",
        "Live Scoring · Graph · Alerts · Cases",
        "Health · Audit · Models",
    ], accent=BLUE, tag="UI"))
    b.append(arr([(774, y0 + 60), (824, y0 + 60)], BLUE, both=True))
    b.append(arr([(774, y0 + 110), (824, y0 + 110)], BLUE, both=True))
    b.append(text(799, y0 + 48, "REST", 12.5, MUTED, anchor="middle", mono=True))
    b.append(box(824, y0, 480, 150, "FastAPI gateway  :8000", [
        "apps/api/app  (Uvicorn, demo_env.ps1)",
        "JWT auth · RBAC · ingestion · simulator",
        "monitoring · continuous-ML policy · cases",
        "investigation API · audit chain",
    ], accent=PURPLE, tag="API"))
    b.append(arr([(1304, y0 + 75), (1354, y0 + 75)], PURPLE, both=True))
    b.append(box(1354, y0, 502, 150, "SQLite  aegis_demo.db", [
        "sqlite+aiosqlite · WAL mode",
        ".runtime/round2_demo/aegis_demo.db",
        "isolated demo database (not repo DB)",
        "seeded snapshot → restore for retakes",
    ], accent=TEAL, tag="DATA"))

    # Row 2: fixtures -> api ; api <-> ML service ; runner ; audit anchors
    y1 = 420
    b.append(box(64, y1, 420, 190, "Deterministic synthetic fixtures", [
        "docs/incursion2027/round2/demo/fixtures",
        "demo_fixture.csv · 77 baseline rows",
        "demo_prior_day_records.json · 12 records",
        "demo_stream_records.json · 24 records",
        "all ids SYN-* · fixed timestamps/amounts",
    ], accent=AMBER, tag="SYNTHETIC ONLY"))
    b.append(arr([(300, y1), (300, 396), (860, 396), (860, 340)], AMBER))
    b.append(text(312, 388, "upload CSV / run fixtures", 13, AMBER, mono=True))

    b.append(box(584, y1, 470, 190, "ML inference service  :8080", [
        "python -m uvicorn src.api.app:app",
        "POST /score · /score-batch · /replay-samples",
        "dataset=paysim · model artifact + reasons",
        "model registry status: DEGRADED (honest)",
    ], accent=GREEN, tag="ML"))
    b.append(arr([(940, y1), (940, 340)], GREEN, both=True))
    b.append(text(952, 384, "POST /score", 13, GREEN, mono=True))

    b.append(box(1094, y1, 400, 190, "Local outbox runner", [
        "python demo/outbox_runner.py",
        "polls event_outbox every 1 s",
        "calls stock consume_event_outbox()",
        "stand-in for Celery beat/worker",
    ], accent=BLUE, tag="WORKER"))
    b.append(arr([(1240, 340), (1240, y1)], BLUE, both=True))
    b.append(text(1252, 384, "SQLite outbox", 13, BLUE, mono=True))

    b.append(box(1534, y1, 302, 190, "Audit anchors", [
        "AUDIT_ANCHOR_BACKEND=local_file",
        ".runtime/round2_demo/audit_anchors",
        "hash-chained audit_events",
        "checkpoints for re-verification",
    ], accent=TEAL, tag="AUDIT"))
    b.append(arr([(1304, 290), (1330, 290), (1330, 368), (1695, 368), (1695, y1)], TEAL))
    b.append(text(1344, 358, "audit events + anchors", 13, TEAL, mono=True))

    # Row 3: enabled / disabled band
    y2 = 660
    b.append(f'<rect x="64" y="{y2}" width="1792" height="100" rx="14" fill="#FFFFFF" stroke="{BORDER}" stroke-width="1.6"/>')
    b.append(text(86, y2 + 32, "ENABLED IN THIS PROFILE", 14, GREEN, weight="700", mono=True, spacing=1.5))
    on = ["EVENT_OUTBOX_*", "SIMULATOR", "UNIFIED_INGESTION", "LIVE_MONITORING", "MULE_MONITORING",
          "CONTINUOUS_ML (paysim)", "ALERT ≥ 60", "local_file audit"]
    px = 86
    for t in on:
        w = 8.6 * len(t) + 24
        b.append(pill(px, y2 + 46, t, GREEN, size=13.5, h=32, mono=True))
        px += w + 10
    b.append(f'<rect x="64" y="{y2 + 120}" width="1792" height="100" rx="14" fill="#FFFFFF" stroke="{BORDER}" stroke-width="1.6"/>')
    b.append(text(86, y2 + 152, "DELIBERATELY OFF / NOT USED IN THIS PROFILE", 14, MUTED, weight="700", mono=True, spacing=1.5))
    off = ["Redis / Celery broker", "Neo4j", "Kafka / Redpanda", "ClickHouse", "TimescaleDB", "XRPL", "LLM_PROVIDER=none", "Docker"]
    px = 86
    for t in off:
        w = 9.2 * len(t) + 24
        b.append(pill(px, y2 + 166, t, MUTED, size=13.5, h=32))
        px += w + 10

    y3 = 912
    b.append(box(64, y3, 880, 86, "Why a local SQLite profile?", [
        "Laptop-sized verification with ~3 GB free RAM; distributed containers are unavailable on this machine — not claimed.",
    ], accent=BLUE, title_size=18, line_size=15.5, title_y=28))
    b.append(box(976, y3, 880, 86, "What this is NOT", [
        "No live deployment, no real bank integration, no production or bank-grade compliance claim.",
    ], accent=AMBER, title_size=18, line_size=15.5, title_y=28))
    return page(
        "System context — what actually runs in the local demo profile",
        "AEGIS v3  ·  ARCHITECTURE 01  ·  SYSTEM CONTEXT",
        "Four local processes, one isolated SQLite database, zero external services. Every box below was running during the screen recording.",
        "".join(b),
        "sources: docs/incursion2027/round2/demo/{start_stack.ps1,demo_env.ps1,outbox_runner.py} · apps/api · apps/web · src/api",
        "01",
    )


# ===========================================================================
# 02 — Event flow
# ===========================================================================
def d02():
    b = []
    y1 = 196
    xs = [64, 355, 646, 937, 1228, 1519]
    w, h = 272, 300
    # Row 1 — left to right
    b.append(box(xs[0], y1, w, h, "1 · Simulator tick", [
        "POST /api/v1/simulator/",
        "  runs/{id}/tick",
        "mode = historical",
        "bounded batch_size = 12",
        "day-of wave: 24 records",
        "status RUNNING → COMPLETED",
    ], accent=BLUE, tag="API", title_size=19))
    b.append(arr([(xs[0] + w, y1 + 90), (xs[1], y1 + 90)], BLUE))
    b.append(box(xs[1], y1, w, h, "2 · Unified ingestion", [
        "unified_ingestion.",
        "  ingest_records()",
        "validate + normalise each record",
        "persist transactions/accounts",
        "audit.event.appended",
        "never bypasses the ledger",
    ], accent=BLUE, tag="SERVICE", title_size=19))
    b.append(arr([(xs[1] + w, y1 + 90), (xs[2], y1 + 90)], BLUE))
    b.append(box(xs[2], y1, w, h, "3 · Event outbox", [
        "event_outbox row",
        "event_type =",
        "  transaction.ingested",
        "status = PENDING",
        "written in same DB transaction",
        "aggregate = account",
    ], accent=AMBER, tag="OUTBOX", title_size=19))
    b.append(arr([(xs[2] + w, y1 + 90), (xs[3], y1 + 90)], AMBER))
    b.append(box(xs[3], y1, w, h, "4 · Outbox runner", [
        "demo/outbox_runner.py",
        "polls every 1 second",
        "claims PENDING batch",
        "invokes stock consumer:",
        "  consume_event_outbox()",
        "local stand-in for Celery",
    ], accent=PURPLE, tag="WORKER", title_size=19))
    b.append(arr([(xs[3] + w, y1 + 90), (xs[4], y1 + 90)], PURPLE))
    b.append(box(xs[4], y1, w, h, "5 · Consumer fan-out", [
        "inside consume_event_outbox:",
        "a) monitoring evidence →",
        "   mule_evidence rows",
        "b) continuous_ml.score_",
        "   transaction_event_",
        "   from_envelope()",
    ], accent=PURPLE, tag="CONSUMER", title_size=19))
    b.append(arr([(xs[4] + w, y1 + 90), (xs[5], y1 + 90)], PURPLE))
    b.append(box(xs[5], y1, w, h, "6 · ML service :8080", [
        "POST /score  (httpx)",
        "dataset = paysim",
        "absolute HTTP call to",
        "src/api/app.py",
        "returns score 0..1,",
        "band, top drivers",
    ], accent=GREEN, tag="ML", title_size=19))

    # Row 2 — right to left
    y2 = 596
    w2, h2 = 420, 286
    x2 = [64, 512, 960, 1408]
    b.append(arr([(x2[3] + w2 / 2, y1 + h), (x2[3] + w2 / 2, y2)], GREEN))
    b.append(box(x2[3], y2, w2, h2, "7 · Scored + decision", [
        "ml_scored_events row",
        "  (mode=stream, score, drivers)",
        "continuous_ml_decisions row",
        "  (band, flagged, threshold)",
        "idempotent per event id",
        "at-least-once delivery",
    ], accent=GREEN, tag="SQLITE", title_size=20))
    b.append(arr([(x2[3], y2 + 143), (x2[3] - 4, y2 + 143)], GREEN, width=3))
    b.append(box(x2[2], y2, w2, h2, "8 · Alert policy", [
        "if flagged AND",
        "   score × 100 ≥ 60",
        "→ Alert(",
        "   CONTINUOUS_ML_TRANSACTION_RISK,",
        "   severity = band, risk_score)",
        "+ audit.event.appended",
    ], accent=RED, tag="ALERT", title_size=20))
    b.append(arr([(x2[2], y2 + 143), (x2[1] + w2, y2 + 143)], RED))
    b.append(box(x2[1], y2, w2, h2, "9 · Console read models", [
        "Live Monitoring snapshot:",
        "  outbox counts · evidence",
        "Live ML Scored Alerts panel",
        "  /api/v1/ml/alerts?flagged_only",
        "  → row → Create case",
        "analyst-review indicator only",
    ], accent=BLUE, tag="UI", title_size=20))
    b.append(arr([(x2[1], y2 + 143), (x2[0] + w2, y2 + 143)], BLUE))
    b.append(box(x2[0], y2, w2, h2, "10 · Human decision", [
        "Create case → case workbench",
        "Run investigation (local worker)",
        "Analyst: Confirm mule / clear",
        "POST /cases/{id}/feedback",
        "case timeline + audit events",
        "human decides; system advises",
    ], accent=BLUE, tag="CASE", title_size=20))

    # Evidence band
    y3 = 902
    b.append(box(64, y3, 1792, 120, "Measured in this recording — real application state, not simulated output", [
        "Prior-day 12 → 0 flagged  ·  Tick 1: +12 scored (24 total) → 0 flagged  ·  Tick 2: 6 flagged, 6 alerts  ·  Live Scoring: score 1.0 → 100.0% Critical (top driver full_drain_flag).",
        "Alert → Create case → Run investigation (~1.6 s) → Confirm mule (true positive) → case timeline → audit chain re-verified: VERIFIED.",
        "Full transcripts and logs: docs/incursion2027/round2/evidence/  ·  screenshots/  ·  video/VIDEO_RECORDING_VERIFICATION.md",
    ], accent=NAVY, tag="EVIDENCE", title_size=19, line_size=15.5, line_gap=23, title_y=28))

    b.append(text(64, 530, "ticks are bounded batches; every downstream step is the stock consumer + real ML HTTP call + real alert policy", 14.5, MUTED, mono=True))
    return page(
        "Event flow — from a simulator tick to an analyst-review alert",
        "AEGIS v3  ·  ARCHITECTURE 02  ·  EVENT FLOW",
        "The stock application code path, driven live during the recording. The only non-stock piece is the documented local outbox runner (Redis/Celery are absent).",
        "".join(b),
        "sources: apps/api/app/services/{simulator,unified_ingestion,outbox_consumer,continuous_ml,ml_case_service}.py · demo/outbox_runner.py",
        "02",
    )


# ===========================================================================
# 03 — Detection & scoring
# ===========================================================================
def d03():
    b = []
    # Left path
    lx, lw = 64, 880
    b.append(f'<rect x="{lx}" y="186" width="{lw}" height="700" rx="18" fill="#FFFFFF" stroke="{BORDER}" stroke-width="1.8"/>')
    b.append(text(lx + 26, 226, "PATH A — STREAMING CONTINUOUS ML (ENABLED IN THIS RECORDING)", 17, GREEN, weight="700", mono=True, spacing=1.2))
    b.append(text(lx + 26, 256, "runs on every transaction.ingested event after the outbox consumer fan-out", 15.5, MUTED))
    b.append(box(lx + 26, 278, 828, 112, "Event envelope (from transaction record)", [
        "amount · type · oldbalanceOrg/newbalanceOrig · oldbalanceDest/newbalanceDest · step · channel · ids",
        "feature note: full_drain_flag = (newbalanceOrig == 0 and amount > 0) — a real feature, but a PaySim-specific one",
    ], accent=BLUE, title_size=18, line_size=14.5, line_gap=21, title_y=28))
    b.append(arr([(lx + 440, 390), (lx + 440, 418)], GREEN))
    b.append(box(lx + 26, 420, 828, 96, "ML inference service  :8080   POST /score   dataset=paysim", [
        "tabular champion model artifact + explainability reasons · synchronous HTTP via httpx",
    ], accent=GREEN, tag="REAL HTTP", title_size=18, line_size=14.5, title_y=30))
    b.append(arr([(lx + 440, 516), (lx + 440, 544)], GREEN))
    b.append(box(lx + 26, 546, 392, 150, "Score 0..1 + band", [
        "ml_scored_events row",
        "mode = stream | realtime",
        "score, risk band, drivers",
        "review notice attached",
        "analyst-review indicator only",
    ], accent=GREEN, title_size=18, line_size=14.5, line_gap=21, title_y=28))
    b.append(box(lx + 462, 546, 392, 150, "Alert policy (configurable)", [
        "flagged = ML result (threshold 0.5)",
        "alert if flagged AND",
        "  score × 100 ≥ 60",
        "severity = band",
        "CONTINUOUS_ML_TRANSACTION_RISK",
    ], accent=RED, title_size=18, line_size=14.5, line_gap=21, title_y=28))
    b.append(arr([(lx + 418, 621), (lx + 462, 621)], RED))
    b.append(box(lx + 26, 716, 828, 142, "What was observed in this run", [
        "prior-day 12 legit payments → 12 decisions, 0 flagged, 0 alerts",
        "day-of wave 24 events → 6 flagged + 6 alerts (hub sweep, cash-out, 4 full-drain transfers)",
        "Live Scoring button (realtime, no transaction_id): score 1.0 → 100.0% Critical, top driver full_drain_flag",
        "continuous_ml_decisions total = 36 stream decisions at the end of the recording",
    ], accent=NAVY, tag="OBSERVED", title_size=18, line_size=14.5, line_gap=23, title_y=28))

    # Right path
    rx = 976
    rw = 880
    b.append(f'<rect x="{rx}" y="186" width="{rw}" height="700" rx="18" fill="#FFFFFF" stroke="{BORDER}" stroke-width="1.8"/>')
    b.append(text(rx + 26, 226, "PATH B — BASELINE UPLOAD: MULTI-LAYER ANALYSIS (DEEP PIPELINE)", 17, PURPLE, weight="700", mono=True, spacing=1.2))
    b.append(text(rx + 26, 256, "POST /api/v1/upload → ingestion pipeline (INGESTION_ANALYSIS_MAX_ACCOUNTS=100 in demo profile)", 15.5, MUTED))
    b.append(box(rx + 26, 278, rw - 52, 74, "77 synthetic baseline rows → 35 accounts analysed", [
        "accounts, transactions, anomalies, suspicious networks, verified alerts persisted",
    ], accent=PURPLE, title_size=18, line_size=14.5, title_y=28))
    layers = [
        ("Rules & anomalies", "full-drain, structuring, velocity patterns"),
        ("Behavioral", "isolation-style behavioural deviations"),
        ("Temporal", "temporal_transformer — UNAVAILABLE (artifact runtime mismatch)"),
        ("Graph / GNN", "mule-network structure signals + heuristic graph exploration"),
        ("Fusion", "weighted synthesis → risk score, band, recommendation"),
    ]
    ly = 372
    for i, (t, s) in enumerate(layers):
        col = AMBER if i == 2 else (AMBER if i == 3 else TEAL)
        b.append(box(rx + 26, ly, rw - 52, 62, t, [s], accent=col, title_size=17, line_size=14, title_y=25))
        if i < len(layers) - 1:
            b.append(arr([(rx + 440, ly + 62), (rx + 440, ly + 78)], MUTED, width=2))
        ly += 78
    b.append(box(rx + 26, ly + 6, rw - 52, 104, "Model registry is DEGRADED — reported, not hidden", [
        "7 models total · degraded: champion_supervised_v2, behavioral_isolation_forest,",
        "temporal_transformer, gnn_hybrid_sage_gat · System Health shows this live",
    ], accent=AMBER, tag="HONEST", title_size=18, line_size=14.5, line_gap=22, title_y=28))

    # Bottom band
    by = 908
    b.append(f'<rect x="64" y="{by}" width="1792" height="94" rx="16" fill="#FFFFFF" stroke="{BORDER}" stroke-width="1.6"/>')
    b.append(text(88, by + 32, "MODEL CARD HONESTY  ·  what the numbers do and do not mean", 15, NAVY, weight="700", mono=True, spacing=1.2))
    b.append(text(88, by + 60, "PaySim PR-AUC 0.998 is inflated by the full_drain_flag artifact (scores concentrate at 0/1 on full drains). Public benchmarks: ULB ROC-AUC 0.979 (~11 false alerts / 1,000 legit accounts); BAF PR-AUC ≈ 0.20; IEEE-CIS PR-AUC ≈ 0.52; IBM AML PR-AUC ≈ 0.38.", 15.5, SLATE))
    b.append(text(88, by + 83, "Synthetic and public datasets only. No production, bank-grade or live-deployment claim is made.", 15.5, AMBER, weight="700"))
    return page(
        "Detection & scoring — two real paths and one honest boundary",
        "AEGIS v3  ·  ARCHITECTURE 03  ·  DETECTION & SCORING",
        "Path A is what the stream recording exercises end to end. Path B runs on the 77-row baseline upload; parts of its deep pipeline are degraded in this environment and are reported as such.",
        "".join(b),
        "sources: apps/api/app/services/{continuous_ml,ingestion_pipeline,unified_ingestion}.py · src/api/app.py · docs/v3/BENCHMARK_RESULTS.md · docs/v3/KNOWN_LIMITATIONS.md",
        "03",
    )


# ===========================================================================
# 04 — Investigation workflow
# ===========================================================================
def d04():
    b = []
    y = 196
    # Top horizontal flow of 5 steps
    steps = [
        ("1 · Flagged alert", ["Live ML Scored Alerts panel", "flagged_only=true, newest first", "row: SYN-STR-017 · score 1.0", "alert = CONTINUOUS_ML_", "TRANSACTION_RISK"], BLUE, "ALERT"),
        ("2 · Create case", ["button: Create case", "POST → Case record", "CASE-ML-PAYSIM-…", "status OPEN", "link: Open CASE-…"], BLUE, "CASE"),
        ("3 · Case workbench", ["/cases?case_id=…", "tabs: Overview ·", "Investigation results · Timeline", "shows ML CRITICAL Alert", "(paysim) summary"], PURPLE, "UI"),
        ("4 · Run investigation", ["target account", "SYN-ACC-MULE-HUB-01", "POST investigation job", "local asyncio leased", "worker (no Redis)"], GREEN, "JOB"),
        ("5 · Fusion result", ["evidence verification", "graph corroboration", "threat-memory check", "recommendation:", "ABSTAIN_HUMAN_REVIEW"], AMBER, "RESULT"),
    ]
    sw, gap = 322, 45
    sx0 = 64
    for i, (t, lines, col, tag) in enumerate(steps):
        x = sx0 + i * (sw + gap)
        b.append(box(x, y, sw, 236, t, lines, accent=col, tag=tag, title_size=19, line_size=14.5, line_gap=22, title_y=30))
        if i < len(steps) - 1:
            b.append(arr([(x + sw + 4, y + 118), (x + sw + gap - 4, y + 118)], col))
    # Row 2: decision + timeline + audit
    y2 = 482
    b.append(arr([(sx0 + 4 * (sw + gap) + sw / 2, y + 236), (sx0 + 4 * (sw + gap) + sw / 2, 458), (sx0 + 3 * (sw + gap) + sw / 2, 458), (sx0 + 3 * (sw + gap) + sw / 2, y2)], AMBER))
    b.append(box(64, y2, 640, 250, "6 · Analyst decides — a human action", [
        "fusion abstains when evidence is insufficient; it does not convict",
        "buttons: Confirm mule (true positive) / Clear",
        "click → POST /api/v1/cases/{id}/feedback",
        "{ decision: confirmed_mule, account_id, notes }",
        "UI: “Case decision recorded … Feedback queued”",
        "audit + timeline entries are appended",
    ], accent=BLUE, title_size=20, line_size=15, line_gap=28, title_y=32))
    b.append(arr([(704, y2 + 125), (748, y2 + 125)], BLUE))
    b.append(box(748, y2, 560, 250, "7 · Case timeline (reload)", [
        "Case created · evidence attached",
        "Investigation completed",
        "Stage trace with timings and",
        "excluded layers shown honestly",
        "Case decision feedback recorded",
        "final case state RESOLVED",
    ], accent=PURPLE, title_size=20, line_size=15, line_gap=28, title_y=32))
    b.append(arr([(1308, y2 + 125), (1352, y2 + 125)], PURPLE))
    b.append(box(1352, y2, 504, 250, "8 · Audit chain re-verify", [
        "/audit → “Re-verify chain”",
        "hash-chained audit_events",
        "checkpoints in local_file anchors",
        "UI state: VERIFIED",
        "events include INVESTIGATION_",
        "COMPLETED and CASE_DECISION",
    ], accent=TEAL, title_size=20, line_size=15, line_gap=28, title_y=32))

    y3 = 764
    b.append(f'<rect x="64" y="{y3}" width="1792" height="232" rx="16" fill="#FFFFFF" stroke="{BORDER}" stroke-width="1.6"/>')
    b.append(text(88, y3 + 36, "WHY THE LOCAL WORKER MATTERS — AND WHAT IT IS NOT", 16, NAVY, weight="700", mono=True, spacing=1.2))
    b.append(text(88, y3 + 70, "•  Investigation jobs are persisted (investigation_jobs) and executed by an in-process asyncio leased worker because Redis/Celery are not running in this profile.", 16, SLATE))
    b.append(text(88, y3 + 100, "•  The investigation manager, store, case service and stage pipeline are stock application code; only the queue transport falls back to the local worker.", 16, SLATE))
    b.append(text(88, y3 + 130, "•  The case always ends with a human decision. The system abstains (ABSTAIN_HUMAN_REVIEW) rather than issuing automated adverse actions.", 16, SLATE))
    b.append(text(88, y3 + 160, "•  In this recording: investigation completed in ~1.6 s; 16 accounts / 16 links were explored for the hub; audit chain VERIFIED afterwards.", 16, SLATE))
    b.append(text(88, y3 + 198, "Synthetic data only · analyst-review indicators only · not a production or bank-grade case-management certification.", 15.5, AMBER, weight="700"))
    return page(
        "Investigation workflow — alert → case → local investigation → human decision → audit",
        "AEGIS v3  ·  ARCHITECTURE 04  ·  INVESTIGATION WORKFLOW",
        "The path recorded in the console, using the stock case workbench and the local leased worker fallback. Numbers shown are from the measured dry run and recording.",
        "".join(b),
        "sources: apps/web/src/app/(dashboard)/{alerts,cases}/page.tsx · apps/api/app/services/{ml_case_service,investigation_manager}.py · apps/api/app/api/v1/cases.py",
        "04",
    )


# ===========================================================================
# 05 — Data model
# ===========================================================================
def d05():
    b = []
    # group panels
    panels = [
        (64, 186, 420, 300, "TENANCY & IDENTITY", BLUE),
        (64, 510, 420, 340, "GOVERNANCE & AUDIT", TEAL),
        (520, 186, 420, 300, "LEDGER", PURPLE),
        (520, 510, 420, 340, "CASE WORKBENCH", BLUE),
        (976, 186, 420, 300, "EVENT PLANE", AMBER),
        (976, 510, 420, 340, "MONITORING", GREEN),
        (1432, 186, 424, 300, "SCORING", RED),
        (1432, 510, 424, 340, "SIMULATION & OPS", MUTED),
    ]
    for x, y, w, h, label, col in panels:
        b.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="#FFFFFF" fill-opacity="0.72" stroke="{BORDER}" stroke-width="1.4" stroke-dasharray="6 5"/>')
        b.append(text(x + 18, y + 30, label, 14.5, col, weight="700", mono=True, spacing=1.4))

    def tbl(x, y, w, name, cols, col=BLUE):
        h = 34 + 20 * len(cols)
        s = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#FFFFFF" stroke="{BORDER}" stroke-width="1.5"/>'
             f'<rect x="{x}" y="{y}" width="{w}" height="30" rx="10" fill="{col}" opacity="0.10"/>'
             f'<rect x="{x}" y="{y + 20}" width="{w}" height="10" fill="{col}" opacity="0.10"/>'
             f'<text x="{x + 14}" y="{y + 21}" font-size="15.5" font-weight="700" fill="{NAVY}" font-family="Consolas, monospace">{esc(name)}</text>')
        cy = y + 48
        for c in cols:
            s += f'<text x="{x + 14}" y="{cy}" font-size="13.2" fill="{SLATE}" font-family="Consolas, monospace">{esc(c)}</text>'
            cy += 19
        return s

    # Tenancy
    b.append(tbl(84, 230, 380, "organizations", ["id · name · slug · created_at"], BLUE))
    b.append(tbl(84, 288, 380, "users", ["id · org_id → organizations", "email · role (ADMIN/ANALYST/VIEWER)"], BLUE))
    b.append(tbl(84, 366, 380, "revoked_tokens", ["jti · expires_at"], BLUE))
    # Governance
    b.append(tbl(84, 554, 380, "audit_events", ["id · org_id · sequence_no", "event_type · payload · hash", "prev_hash → hash chain"], TEAL))
    b.append(tbl(84, 646, 380, "audit_checkpoints", ["id · up_to_sequence · hash", "anchor backend = local_file"], TEAL))
    b.append(text(98, 742, "anchors: .runtime/round2_demo/audit_anchors", 13, MUTED, mono=True))
    b.append(text(98, 772, "verify → hash chain recomputed in /audit", 13, MUTED))
    # Ledger
    b.append(tbl(540, 230, 380, "accounts", ["id (SYN-ACC-…) · org_id", "risk_level · risk_score", "classification · flags"], PURPLE))
    b.append(tbl(540, 326, 380, "transactions", ["id (SYN-…) · org_id", "sender/receiver · amount · type", "occurred_at · source · step"], PURPLE))
    b.append(tbl(540, 422, 380, "ingestion_jobs", ["id · filename · status · counts"], PURPLE))
    # Case workbench
    b.append(tbl(540, 554, 380, "alerts", ["id · org_id · account_id · transaction_id", "alert_type · severity · risk_score", "status · ml_decision_id"], BLUE))
    b.append(tbl(540, 646, 380, "cases", ["id · org_id · case_number · alert_id", "status · priority · decision"], BLUE))
    b.append(tbl(540, 718, 380, "investigations", ["id · case_id → cases · target_account_id", "result_json · recommendation"], BLUE))
    b.append(tbl(540, 790, 380, "investigation_jobs", ["id · investigation_id · status · lease"], BLUE))
    # Event plane
    b.append(tbl(996, 230, 380, "event_outbox", ["id · event_type · aggregate_id", "payload · status · attempts", "created_at · published_at"], AMBER))
    b.append(tbl(996, 326, 380, "event_processed", ["event_id · consumer · processed_at"], AMBER))
    b.append(tbl(996, 384, 380, "event_projection", ["projection state"], AMBER))
    b.append(tbl(996, 442, 380, "event_dead_letter", ["event_id · error · failed_at"], AMBER))
    # Monitoring
    b.append(tbl(996, 554, 380, "mule_entity_states", ["entity_type · entity_id · org_id", "risk_score · status · window"], GREEN))
    b.append(tbl(996, 630, 380, "mule_evidence", ["id · entity_type · entity_id", "evidence_type (TRANSACTION)", "source · summary · event_id"], GREEN))
    b.append(text(1010, 742, "→ Live Monitoring evidence panel &", 13, MUTED))
    b.append(text(1010, 764, "   account risk timeline", 13, MUTED))
    # Scoring
    b.append(tbl(1452, 230, 384, "ml_scored_events", ["id · org_id · transaction_id?", "mode (stream/realtime) · dataset", "score · band · drivers_json"], RED))
    b.append(tbl(1452, 326, 384, "continuous_ml_decisions", ["id · org_id · event_id", "score · flagged · band · reasons", "alert_id? · created_at"], RED))
    b.append(tbl(1452, 422, 384, "model_lifecycle_records", ["model_name · version · stage"], RED))
    # Simulation & ops
    b.append(tbl(1452, 554, 384, "simulator_runs", ["id · org_id · name · mode", "status · batch_size · tps", "emitted_events · total_events"], MUTED))
    b.append(tbl(1452, 646, 384, "threat_pattern_records", ["pattern signature · hit counts"], MUTED))
    b.append(tbl(1452, 720, 384, "service_clients", ["client_id · org_id · scopes"], MUTED))

    # Relationship summary strip (cleaner than edge routing at this density)
    b.append(box(64, 866, 1792, 150, "KEY RELATIONSHIPS — foreign keys and logical links used by the recorded flows", [
        "organizations 1—N users, accounts, transactions, alerts, cases (every tenant row carries org_id)  ·  alerts.ml_decision_id → continuous_ml_decisions.id",
        "transactions → event_outbox (transaction.ingested, aggregate = account) → event_processed / event_projection / event_dead_letter",
        "transaction events → mule_evidence (evidence rows shown in Live Monitoring + account risk timeline)  ·  transactions / events → ml_scored_events → continuous_ml_decisions → alerts",
        "alerts 1—N cases → investigations → investigation_jobs (local leased worker)  ·  cases.decision ← POST /cases/{id}/feedback",
        "audit_events are a per-org hash chain (prev_hash → hash, sequence_no) sealed by audit_checkpoints (local_file anchor backend)",
    ], accent=NAVY, title_size=17, line_size=14.6, line_gap=21, title_y=28))
    return page(
        "Data model — SQLAlchemy tables used by the demo profile",
        "AEGIS v3  ·  ARCHITECTURE 05  ·  DATA MODEL",
        "Conceptual view of the tables the recorded flows read and write. One SQLite file (aegis_demo.db) holds all of them; every tenant-scoped row carries org_id.",
        "".join(b),
        "sources: apps/api/app/models/{user,transaction,event,monitoring,ml_scored_event,continuous_ml,audit,audit_log,simulator,job,mlops,threat_memory,service_client}.py",
        "05",
    )


# ===========================================================================
# 06 — Local demo profile topology
# ===========================================================================
def d06():
    b = []
    # Left: processes
    b.append(f'<rect x="64" y="186" width="890" height="640" rx="18" fill="#FFFFFF" stroke="{BORDER}" stroke-width="1.8"/>')
    b.append(text(88, 226, "PROCESSES ON THIS MACHINE (WINDOWS, NO DOCKER)", 15.5, NAVY, weight="700", mono=True, spacing=1.3))
    rows = [
        ("ML inference", ":8080", "python -m uvicorn src.api.app:app", "repo .venv · loads paysim artifact"),
        ("API gateway", ":8000", "python -m uvicorn app.main:app (cwd apps/api)", "env from demo/demo_env.ps1"),
        ("Web console", ":3000", "node apps/web/.next/standalone/server.js", "prebuilt standalone bundle"),
        ("Outbox runner", "—", "python demo/outbox_runner.py", "polls event_outbox every 1 s"),
        ("SQLite (WAL)", "file", ".runtime/round2_demo/aegis_demo.db", "snapshot: seed_snapshot/…seeded.db"),
        ("Audit anchors", "dir", ".runtime/round2_demo/audit_anchors", "cleared & rewritten per run"),
    ]
    ry = 252
    for i, (name, port, cmd, note) in enumerate(rows):
        col = [GREEN, PURPLE, BLUE, AMBER, TEAL, TEAL][i]
        b.append(f'<rect x="88" y="{ry}" width="842" height="82" rx="12" fill="{BG}" stroke="{BORDER}" stroke-width="1.2"/>')
        b.append(f'<rect x="88" y="{ry}" width="6" height="82" rx="3" fill="{col}"/>')
        b.append(text(110, ry + 30, name, 18, NAVY, weight="700"))
        b.append(text(920, ry + 30, port, 15, col, weight="700", anchor="end", mono=True))
        b.append(text(110, ry + 54, cmd, 14.5, SLATE, mono=True))
        b.append(text(110, ry + 73, note, 13.2, MUTED))
        ry += 92

    # deterministic seed / restore strip
    b.append(f'<rect x="64" y="846" width="890" height="150" rx="16" fill="#FFFFFF" stroke="{BORDER}" stroke-width="1.6"/>')
    b.append(text(88, 880, "DETERMINISTIC SEED → RECORD → RESTORE", 14.5, NAVY, weight="700", mono=True, spacing=1.2))
    steps = ["reset_demo.ps1", "snapshot_seed.py", "record (Playwright)", "restore_seed.ps1"]
    px = 88
    for i, st in enumerate(steps):
        w = 9.2 * len(st) + 26
        b.append(pill(px, 896, st, BLUE if i < 3 else GREEN, size=14, h=32, mono=True))
        px += w + 12
    b.append(text(88, 960, "seed → 35 accounts · 89 transactions · 3 verified alerts · 12 prior-day decisions (0 flagged) · wave run RUNNING 0/24", 13.8, SLATE))
    b.append(text(88, 982, "every recording take starts from the same snapshot; nothing is hand-edited afterwards", 13.8, MUTED))

    # Right: flags
    rx = 986
    rw = 870
    b.append(f'<rect x="{rx}" y="186" width="{rw}" height="476" rx="18" fill="#FFFFFF" stroke="{BORDER}" stroke-width="1.8"/>')
    b.append(text(rx + 24, 226, "FLAGS IN demo_env.ps1 — WHAT IS ON", 15.5, GREEN, weight="700", mono=True, spacing=1.3))
    on = [
        "EVENT_OUTBOX_ENABLED=true", "EVENT_OUTBOX_CONSUMER_ENABLED=true",
        "EVENT_OUTBOX_WORKER_ENABLED=true", "EVENT_OUTBOX_POLL_INTERVAL_SECONDS=1",
        "SIMULATOR_ENABLED=true", "UNIFIED_INGESTION_ENABLED=true",
        "LIVE_MONITORING_ENABLED=true", "MULE_MONITORING_ENABLED=true",
        "INGESTION_ANALYSIS_MAX_ACCOUNTS=100", "CONTINUOUS_ML_ENABLED=true",
        "CONTINUOUS_ML_DATASET=paysim", "CONTINUOUS_ML_ALERT_ENABLED=true",
        "CONTINUOUS_ML_ALERT_THRESHOLD=60", "AUDIT_ANCHOR_BACKEND=local_file",
        "LLM_PROVIDER=none", "ENVIRONMENT=development",
    ]
    for i, f in enumerate(on):
        cx = rx + 24 + (i % 2) * 418
        cy = 250 + (i // 2) * 39
        b.append(f'<rect x="{cx}" y="{cy}" width="400" height="30" rx="8" fill="{GREEN}" opacity="0.08"/>')
        b.append(f'<circle cx="{cx + 16}" cy="{cy + 15}" r="4.5" fill="{GREEN}"/>')
        b.append(text(cx + 30, cy + 20, f, 13.5, SLATE, mono=True))
    note_y = 250 + 8 * 39 + 6
    b.append(text(rx + 24, note_y, "LLM_PROVIDER=none means no AI-generated narration or text in the demo.", 13.8, MUTED))

    b.append(f'<rect x="{rx}" y="682" width="{rw}" height="314" rx="18" fill="#FFFFFF" stroke="{BORDER}" stroke-width="1.8"/>')
    b.append(text(rx + 24, 722, "DELIBERATELY OFF IN THIS PROFILE", 15.5, AMBER, weight="700", mono=True, spacing=1.3))
    off = [
        ("Redis / Celery broker", "local worker fallback; no distributed queue"),
        ("Kafka / Redpanda sink", "event transport stays in SQLite outbox"),
        ("Neo4j graph projection", "graph view uses SQLite-backed heuristics"),
        ("ClickHouse analytics", "no OLAP store in this profile"),
        ("TimescaleDB", "no time-series cutover attempted"),
        ("XRPL ingestion", "XRPL flags off"),
        ("CONTINUOUS_ML_DEEP_ENABLED", "false — deep trigger not exercised"),
        ("Docker Compose distributed profile", "present in repo, NOT run, NOT claimed"),
    ]
    for i, (t, s) in enumerate(off):
        cy = 746 + i * 30
        b.append(f'<circle cx="{rx + 32}" cy="{cy - 5}" r="4" fill="{AMBER}" opacity="0.8"/>')
        b.append(text(rx + 46, cy, t, 14.2, NAVY, weight="700", mono=True))
        b.append(text(rx + 330, cy, "— " + s, 13.8, SLATE))
    return page(
        "Local demo profile — processes, flags and what is deliberately off",
        "AEGIS v3  ·  ARCHITECTURE 06  ·  DEMO PROFILE TOPOLOGY",
        "Exact configuration used for the recording: local SQLite + four processes. Missing infrastructure is disclosed, not simulated.",
        "".join(b),
        "sources: docs/incursion2027/round2/demo/{demo_env.ps1,start_stack.ps1,stop_stack.ps1,reset_demo.ps1,restore_seed.ps1}",
        "06",
    )


if __name__ == "__main__":
    pages = {
        "01_system_context.html": d01(),
        "02_event_flow_sequence.html": d02(),
        "03_detection_and_scoring.html": d03(),
        "04_investigation_workflow.html": d04(),
        "05_data_model.html": d05(),
        "06_demo_profile_topology.html": d06(),
    }
    for name, html in pages.items():
        (SRC / name).write_text(html, encoding="utf-8")
        print("wrote", SRC / name)
