"""Build the Round 2 updated AEGIS deck (separate file; Round 1 deck untouched)."""
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt, Emu

REPO = Path(r"C:\Users\ADMIN\Documents\EDI PROJECT\aegis")
R2 = REPO / "docs" / "incursion2027" / "round2"
OUT = R2 / "presentation" / "AEGIS_INCURSION_2027_R2_UPDATED.pptx"
OUT.parent.mkdir(parents=True, exist_ok=True)

NAVY = RGBColor(0x0A, 0x1B, 0x33)
SLATE = RGBColor(0x33, 0x41, 0x55)
MUTED = RGBColor(0x64, 0x74, 0x8B)
BLUE = RGBColor(0x25, 0x63, 0xEB)
BG = RGBColor(0xF5, 0xF7, 0xFB)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GREEN = RGBColor(0x05, 0x96, 0x69)
AMBER = RGBColor(0xB4, 0x53, 0x09)
RED = RGBColor(0xB9, 0x1C, 0x1C)
FONT = "Segoe UI"
MONO = "Consolas"

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]
W = 13.333
H = 7.5


def add_slide(bg=BG):
    s = prs.slides.add_slide(BLANK)
    r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height)
    r.fill.solid(); r.fill.fore_color.rgb = bg; r.line.fill.background()
    r.shadow.inherit = False
    return s


def txbox(s, x, y, w, h, text, size=16, bold=False, color=SLATE, font=FONT, align=PP_ALIGN.LEFT,
          anchor=MSO_ANCHOR.TOP, spacing=None, italic=False):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.02)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    lines = text.split("\n") if isinstance(text, str) else text
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        run = p.add_run(); run.text = line
        f = run.font
        f.name = font; f.size = Pt(size); f.bold = bold; f.italic = italic
        f.color.rgb = color
        if spacing is not None:
            try:
                from pptx.oxml.ns import qn
                rPr = run._r.get_or_add_rPr()
                rPr.set("spc", str(int(spacing * 100)))
            except Exception:
                pass
    return tb


def box(s, x, y, w, h, fill=WHITE, line=None, radius=0.12):
    shp = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    try:
        shp.adjustments[0] = radius
    except Exception:
        pass
    shp.fill.solid(); shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line; shp.line.width = Pt(1)
    shp.shadow.inherit = False
    shp.text_frame.text = ""
    return shp


def bar(s, x, y, w, h, color):
    shp = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid(); shp.fill.fore_color.rgb = color; shp.line.fill.background(); shp.shadow.inherit = False
    return shp


def header(s, kicker, title, num):
    bar(s, 0, 0, W, 0.09, NAVY); bar(s, 0, 0.09, 2.2, 0.035, BLUE)
    txbox(s, 0.55, 0.32, 9.5, 0.3, kicker, size=11, bold=True, color=BLUE, font=MONO, spacing=1.6)
    txbox(s, 0.55, 0.58, 11.6, 0.6, title, size=28, bold=True, color=NAVY)
    txbox(s, 12.0, 7.1, 0.9, 0.25, f"{num:02d}", size=10, color=MUTED, font=MONO, align=PP_ALIGN.RIGHT)
    txbox(s, 0.55, 7.1, 10.5, 0.25, "AEGIS v3 · INCURSION 2027 Round 2 · synthetic data only · local SQLite demo profile · no live deployment",
          size=9, color=MUTED, font=MONO)


def picture_fit(s, path, x, y, w, h):
    """Place picture centred inside the box keeping aspect."""
    from PIL import Image
    iw, ih = Image.open(path).size
    ar = iw / ih
    box_ar = w / h
    if ar > box_ar:
        pw, ph = w, w / ar
    else:
        ph, pw = h, h * ar
    px, py = x + (w - pw) / 2, y + (h - ph) / 2
    return s.shapes.add_picture(str(path), Inches(px), Inches(py), Inches(pw), Inches(ph))


def bullets(s, x, y, w, items, size=13.5, gap=0.06, bullet_color=BLUE, color=SLATE, line_h=None):
    cy = y
    for head, body in items:
        bar(s, x, cy + 0.08, 0.06, 0.26 if body else 0.22, bullet_color)
        txbox(s, x + 0.18, cy, w - 0.18, 0.3, head, size=size + 0.5, bold=True, color=NAVY)
        cy += 0.32
        if body:
            tb = txbox(s, x + 0.18, cy, w - 0.18, 0.3, body, size=size - 1.5, color=color)
            cy += 0.05 + 0.235 * (1 + len(body) // int(w * 13))
        cy += 0.12


SHOTS = R2 / "screenshots"
ARCH = R2 / "architecture"

# ---------------------------------------------------------------- slide 1: title
s = add_slide(WHITE)
bar(s, 0, 0, 0.16, H, NAVY); bar(s, 0.16, 0, 0.05, H, BLUE)
for i, (dx, col) in enumerate([(10.5, BLUE), (11.1, NAVY), (11.7, AMBER), (12.3, BLUE), (10.8, NAVY), (11.4, BLUE), (12.0, GREEN), (12.55, NAVY)]):
    bar(s, dx, 0.75 + (i % 4) * 0.45, 0.22, 0.22, col)
txbox(s, 0.85, 0.7, 6.0, 0.4, "AEGIS", size=30, bold=True, color=NAVY)
txbox(s, 0.87, 1.12, 6.0, 0.3, "Financial Crime Intelligence", size=12, color=MUTED)
box(s, 0.85, 1.85, 5.6, 0.42, fill=RGBColor(0xDB, 0xEA, 0xFE), radius=0.4)
txbox(s, 1.02, 1.92, 5.4, 0.3, "INCURSION 2027  ·  ROUND 2  ·  WORKING PROTOTYPE DEMO", size=11.5, bold=True, color=BLUE)
txbox(s, 0.8, 2.45, 11.0, 1.2, "AEGIS v3", size=80, bold=True, color=NAVY)
txbox(s, 0.85, 3.9, 11.5, 0.6, "From transaction stream to auditable investigation decision", size=30, color=SLATE)
txbox(s, 0.85, 4.6, 11.3, 0.4, "A silent, 4:30 screen recording of the locally running application — synthetic data only, nothing mocked.",
      size=15, color=MUTED)
for i, (n, label) in enumerate([("01", "Overview"), ("02", "Monitoring"), ("03", "Detection"), ("04", "Graph"),
                                 ("05", "Investigation"), ("06", "Architecture"), ("07", "Validation"), ("08", "Close")]):
    cx = 0.85 + (i % 4) * 2.95
    cy = 5.35 + (i // 4) * 0.72
    box(s, cx, cy, 2.8, 0.6, fill=BG, line=RGBColor(0xE2, 0xE8, 0xF0), radius=0.18)
    txbox(s, cx + 0.15, cy + 0.13, 0.5, 0.3, n, size=14, bold=True, color=BLUE, font=MONO)
    txbox(s, cx + 0.65, cy + 0.14, 2.0, 0.3, label, size=14, color=NAVY)
txbox(s, 0.85, 7.0, 8.5, 0.3, "Team Wandenreich  ·  FireWall Zero  ·  FZ-02  ·  Vishwakarma Institute of Technology, Pune", size=10, color=MUTED)
txbox(s, 8.2, 7.0, 4.5, 0.3, "github.com/rohan1252030019-netizen/aegis-fraud-detection", size=10, color=MUTED, align=PP_ALIGN.RIGHT)

# ---------------------------------------------------------------- slide 2: R1 -> R2
s = add_slide()
header(s, "ROUND 1 → ROUND 2", "From the idea deck to a recorded working prototype", 2)
box(s, 0.55, 1.45, 5.95, 5.3, fill=WHITE, line=RGBColor(0xE2, 0xE8, 0xF0))
txbox(s, 0.85, 1.62, 5.4, 0.3, "ROUND 1  ·  IDEA SUBMISSION (20 DEC)", size=11, bold=True, color=MUTED, font=MONO, spacing=1.2)
bullets(s, 0.85, 2.05, 5.45, [
    ("8-slide concept deck", "Proposed architecture, features, feasibility and roadmap; evidence referenced from the Dec 18 v3 run."),
    ("Claim ceiling", "“Conditional Staging Ready — verified local candidate”; no staging or production claim."),
    ("Gap", "No recorded run of the application itself."),
], bullet_color=MUTED)
box(s, 6.83, 1.45, 5.95, 5.3, fill=WHITE, line=RGBColor(0xC7, 0xD2, 0xFE))
txbox(s, 7.13, 1.62, 5.4, 0.3, "ROUND 2  ·  WORKING PROTOTYPE DEMO (28 DEC)", size=11, bold=True, color=BLUE, font=MONO, spacing=1.2)
bullets(s, 7.13, 2.05, 5.45, [
    ("Real recorded run", "4:30 silent 1080p30 MP4 of the running stack: 36 stream decisions → 6 flags → 6 alerts → case → investigation → human decision → audit VERIFIED."),
    ("Deterministic synthetic scenario", "Seeded snapshot + SYN- fixtures: prior-day 12 legit payments (0 flags), wave 24 events (6 flagged)."),
    ("Honesty on screen", "DEGRADED model registry, unavailable temporal transformer, 0 signed / 0 anchored audit, disabled optional stores."),
    ("Pushed to GitHub main", "Pushed to GitHub main on 28 Dec 2026 (commit ee63b82, PR #4); no live deployment exists."),
], bullet_color=BLUE)

# ---------------------------------------------------------------- slide 3: problem + workflow
s = add_slide()
header(s, "PROBLEM → WORKFLOW", "One suspicious transfer is not the story — the network is", 3)
txbox(s, 0.55, 1.4, 12.2, 0.4, "AEGIS connects the transaction stream, ML score, network evidence, human decision and tamper-evident audit chain in one local stack.",
      size=15, color=SLATE)
steps = [
    ("1 · INGEST", "Stock unified ingestion writes the transaction + a transaction.ingested outbox row in one DB transaction.", BLUE),
    ("2 · SCORE", "Outbox consumer calls the real ML service (POST /score, PaySim) and stores scores, bands and decisions.", GREEN),
    ("3 · ALERT", "Flagged AND score×100 ≥ 60 → analyst-review alert + audit event. No autonomous action.", RED),
    ("4 · TRACE", "Graph explorer shows one hop around the hub: 14 accounts · 16 links in the recording.", AMBER),
    ("5 · INVESTIGATE", "12-stage pipeline (172 ms): evidence verification, threat memory, fusion → ABSTAIN_HUMAN_REVIEW.", BLUE),
    ("6 · DECIDE & AUDIT", "Analyst confirms mule (TRUE_POSITIVE) → case RESOLVED → timeline + hash chain VERIFIED.", NAVY),
]
for i, (t, body, col) in enumerate(steps):
    cx = 0.55 + (i % 3) * 4.12
    cy = 2.05 + (i // 3) * 2.35
    box(s, cx, cy, 3.95, 2.1, fill=WHITE, line=RGBColor(0xE2, 0xE8, 0xF0))
    bar(s, cx, cy + 0.18, 0.07, 1.7, col)
    txbox(s, cx + 0.22, cy + 0.18, 3.5, 0.3, t, size=13.5, bold=True, color=col, font=MONO)
    txbox(s, cx + 0.22, cy + 0.58, 3.55, 1.4, body, size=13, color=SLATE)

# ---------------------------------------------------------------- slide 4: system context diagram
s = add_slide(WHITE)
s.shapes.add_picture(str(ARCH / "01_system_context.png"), 0, 0, prs.slide_width, prs.slide_height)

# ---------------------------------------------------------------- slide 5: event flow diagram
s = add_slide(WHITE)
s.shapes.add_picture(str(ARCH / "02_event_flow_sequence.png"), 0, 0, prs.slide_width, prs.slide_height)

# ---------------------------------------------------------------- slide 6: detection & scoring diagram
s = add_slide(WHITE)
s.shapes.add_picture(str(ARCH / "03_detection_and_scoring.png"), 0, 0, prs.slide_width, prs.slide_height)

# ---------------------------------------------------------------- slide 7: demo highlights (screenshots 2x3)
s = add_slide()
header(s, "DEMO HIGHLIGHTS  ·  REAL STATE FROM THE RECORDING", "What the viewer sees on screen", 7)
shots = [
    (SHOTS / "01_dashboard_overview.png", "01 Overview — seeded workspace (35 accounts, 3 verified alerts)"),
    (SHOTS / "03_live_monitoring_evidence_timeline.png", "02 Monitoring — 12 events, 20 evidence cards, risk timeline"),
    (SHOTS / "04_detection_simulator_ticks_completed.png", "03 Detection — tick 2 completes: 24/24 emitted, 6 alerts"),
    (SHOTS / "05_detection_live_scoring_shap.png", "03 Live Scoring — 100% Critical, full_drain_flag, warnings shown"),
    (SHOTS / "06_graph_mule_network.png", "04 Graph — SYN-ACC-MULE-HUB-01: 14 accounts · 16 links"),
    (SHOTS / "07_investigation_decision_recorded.png", "05 Investigation — TRUE_POSITIVE recorded, RESOLVED, 172 ms"),
]
for i, (p, cap) in enumerate(shots):
    cx = 0.55 + (i % 3) * 4.12
    cy = 1.42 + (i // 3) * 2.9
    box(s, cx, cy, 3.95, 2.72, fill=WHITE, line=RGBColor(0xE2, 0xE8, 0xF0))
    try:
        s.shapes.add_picture(str(p), Inches(cx + 0.06), Inches(cy + 0.06), Inches(3.83), Inches(2.15))
    except Exception as e:
        txbox(s, cx + 0.1, cy + 0.5, 3.7, 1.0, f"missing: {p.name}", size=10, color=RED)
    txbox(s, cx + 0.12, cy + 2.27, 3.75, 0.42, cap, size=9.5, color=SLATE)

# ---------------------------------------------------------------- slide 8: investigation workflow diagram
s = add_slide(WHITE)
s.shapes.add_picture(str(ARCH / "04_investigation_workflow.png"), 0, 0, prs.slide_width, prs.slide_height)

# ---------------------------------------------------------------- slide 9: validation & honest limits
s = add_slide()
header(s, "VALIDATION & HONEST LIMITS", "Shown as reported — no hidden degraded state", 9)
for i, (p, cap) in enumerate([
    (SHOTS / "full_run" / "16_system_health_degraded_honest.png", "System Health DEGRADED — temporal + behavioral engines"),
    (SHOTS / "08_validation_audit_verified.png", "Audit VERIFIED — 26 events, 0 signed, 0 anchored"),
    (SHOTS / "full_run" / "19_models_registry_status.png", "Models DEGRADED — 7 registered, 0 verified, 1 unavailable"),
]):
    cx = 0.55 + i * 4.12
    box(s, cx, 1.45, 3.95, 3.35, fill=WHITE, line=RGBColor(0xE2, 0xE8, 0xF0))
    s.shapes.add_picture(str(p), Inches(cx + 0.06), Inches(1.52), Inches(3.83), Inches(2.15))
    txbox(s, cx + 0.12, 3.75, 3.75, 0.8, cap, size=10, color=SLATE)
bullets(s, 0.55, 5.0, 12.2, [
    ("Degraded in this runtime", "temporal_transformer UNAVAILABLE (artifact torch 2.11 vs runtime 2.14); sklearn 1.9 vs 1.10 for behavioral/champion; fusion falls back (FALLBACK_SUPPORTING_ONLY) and abstains for human review."),
    ("Not running in Round 2", "Redis / Celery, PostgreSQL, Neo4j, ClickHouse, TimescaleDB, Kafka/Redpanda, Docker Compose, XRPL — environment-blocked; local fallbacks disclosed."),
    ("Not claimed", "No production/banking-grade readiness, no live deployment, no real customer data, no autonomous freeze/payment block, no 1000 TPS."),
], size=12, bullet_color=AMBER)

# ---------------------------------------------------------------- slide 10: benchmarks table
s = add_slide()
header(s, "VERIFIED BENCHMARKS  ·  BOUNDED & DATED", "What the numbers say — and what they do not", 10)
rows = [
    ("Area", "Result", "Source / caveat"),
    ("Round 2 recording", "36 decisions · 6 flagged · 6 alerts · case RESOLVED · audit VERIFIED", "evidence/runtime_verification/"),
    ("Sustained ingestion (v3, Dec 18)", "10 & 25 TPS sustained; 50/100/250 not sustained, drained 0 loss; 1000 TPS not claimed", "sustained-tps-benchmark.json · SQLite laptop profile"),
    ("Batch event plane (v3)", "25-event ingest median 141.7 ms warm · 25.2 ev/s · 0 duplicates/failed/dead-letter", "v3-event-plane-benchmark.json"),
    ("Live stack (v3, containers)", "31.0 events/s accepted · 306 outbox events drained (6.27 ev/s incl. scoring)", "live-stack-benchmark.json · not the Round 2 profile"),
    ("Model validation (v3)", "13/13 tabular models reproduced · parity ≤ 4.9e-7 · 0 hard leakage", "finetuned artifacts: torch/sklearn mismatch open"),
    ("Detection quality", "ULB ROC-AUC 0.9788 · ~10.97 FP / 1k legit · BAF PR-AUC 0.198 · IEEE-CIS 0.516 · IBM AML 0.384", "PaySim 0.998 PR-AUC inflated by full_drain_flag"),
    ("GPU (v3)", "XGBoost 2.34× · GNN 1.20× · transformer 3.77× on RTX 4050", "parity max 5.07e-6 · reserved VRAM 22–24 MB"),
]
tbl_shape = s.shapes.add_table(len(rows), 3, Inches(0.55), Inches(1.5), Inches(12.23), Inches(4.9))
tbl = tbl_shape.table
tbl.columns[0].width = Inches(2.65); tbl.columns[1].width = Inches(5.6); tbl.columns[2].width = Inches(3.98)
for r, row in enumerate(rows):
    for c, val in enumerate(row):
        cell = tbl.cell(r, c)
        cell.text = ""
        tf = cell.text_frame; tf.word_wrap = True
        p = tf.paragraphs[0]
        run = p.add_run(); run.text = val
        run.font.name = FONT; run.font.size = Pt(10.5 if r else 11); run.font.bold = (r == 0) or (c == 0 and r > 0)
        run.font.color.rgb = WHITE if r == 0 else (NAVY if c == 0 else SLATE)
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY if r == 0 else (WHITE if r % 2 else RGBColor(0xF1, 0xF5, 0xF9))
        cell.margin_left = cell.margin_right = Inches(0.08)
        cell.margin_top = cell.margin_bottom = Inches(0.03)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
txbox(s, 0.55, 6.55, 12.2, 0.4, "Single 16 GB Windows laptop; public/synthetic data only. Every figure has a raw JSON source in docs/v3/evidence/ or docs/incursion2027/round2/evidence/.",
      size=10.5, color=MUTED, font=MONO)

# ---------------------------------------------------------------- slide 11: roadmap & links
s = add_slide()
header(s, "ROADMAP & DELIVERABLES", "Where AEGIS goes next — and where everything lives", 11)
cols = [
    ("BUILT & VERIFIED", GREEN, [
        "Recorded demo: stream → ML → alert → graph → case → decision → audit",
        "Deterministic seed/restore + fixtures (SYN-*)",
        "Round 2 docs: 14 files + video, screenshots, diagrams, evidence",
        "README v3.0.0 (20 sections) + updated deck",
    ]),
    ("NEXT: STAGING & HARDENING", AMBER, [
        "Isolated staging host, managed secrets, TLS/reverse proxy",
        "Backup/restore rehearsal with off-site WORM + measured RPO/RTO",
        "Align torch/sklearn artifacts; refresh PaySim metadata",
        "Load + security reviews; hosted CI",
    ]),
    ("LATER: AUTHORIZED PILOT", BLUE, [
        "Shadow scoring on authorized historical data",
        "Analyst study and compliance review",
        "Only after staging and approvals — no real-bank integration today",
        "No autonomous customer action, ever in this prototype",
    ]),
]
for i, (head, col, items) in enumerate(cols):
    cx = 0.55 + i * 4.12
    box(s, cx, 1.45, 3.95, 3.6, fill=WHITE, line=RGBColor(0xE2, 0xE8, 0xF0))
    bar(s, cx, 1.62, 0.07, 0.34, col)
    txbox(s, cx + 0.22, 1.62, 3.6, 0.3, head, size=12.5, bold=True, color=col, font=MONO)
    cy = 2.08
    for it in items:
        txbox(s, cx + 0.22, cy, 3.55, 0.62, "• " + it, size=11.5, color=SLATE)
        cy += 0.66
box(s, 0.55, 5.3, 12.23, 1.45, fill=NAVY, radius=0.06)
txbox(s, 0.85, 5.45, 11.7, 0.3, "DELIVERABLES  ·  docs/incursion2027/round2/", size=11, bold=True, color=RGBColor(0x93, 0xC5, 0xFD), font=MONO)
txbox(s, 0.85, 5.8, 11.7, 0.85,
      "video/AEGIS_INCURSION_2027_R2_SILENT_FINAL.mp4 (4:30 · 1080p30 · H.264 · silent)  ·  screenshots/ (8 + full run)  ·  architecture/ (6 PNG + sources)\n"
      "presentation/ (this deck + outline; Round 1 deck untouched)  ·  evidence/ (runtime, tests, benchmarks, security, recording logs)  ·  01–14 docs  ·  demo/ (seed, fixtures, runner)",
      size=10.5, color=RGBColor(0xE2, 0xE8, 0xF0))
txbox(s, 0.55, 6.9, 12.2, 0.25, "Pushed to GitHub main on 28 Dec 2026 (commit ee63b82, merge c6dbc5e, PR #4). There is no live deployment link; the brief marks it optional “if available”.",
      size=10, color=MUTED, italic=True)

prs.save(str(OUT))
print("saved", OUT, OUT.stat().st_size, "bytes,", len(prs.slides), "slides")
