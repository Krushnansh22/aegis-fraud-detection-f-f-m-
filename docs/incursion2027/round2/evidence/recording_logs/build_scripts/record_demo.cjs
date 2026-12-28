/* AEGIS - INCURSION 2027 Round 2 demo recorder.
 *
 * Drives the REAL running console (http://127.0.0.1:3000) with Playwright and
 * records one video per section into video/raw_clips. Every action is a real
 * mouse/keyboard event on the real backend; nothing is mocked or replayed from
 * static data. The demo data is synthetic (SYN- prefixed).
 *
 * Usage:  node record_demo.cjs [--only=overview,monitoring,...]
 */
const path = require('path');
const fs = require('fs');
const { chromium } = require('C:/Users/ADMIN/Documents/EDI PROJECT/aegis/apps/web/node_modules/playwright-core');

const REPO = 'C:/Users/ADMIN/Documents/EDI PROJECT/aegis';
const R2 = REPO + '/docs/incursion2027/round2';
const RAW_DIR = process.env.RAW_DIR || (R2 + '/video/raw_clips');
const SHOT_DIR = R2 + '/screenshots';
const BEATS_FILE = REPO + '/.runtime/round2_demo/recording_beats.json';
const BASE = 'http://127.0.0.1:3000';
const API = 'http://127.0.0.1:8000';
const EMAIL = 'analyst@aegis-demo.local';
const PASSWORD = 'AegisDemo#Round2-2026';

fs.mkdirSync(RAW_DIR, { recursive: true });
fs.mkdirSync(SHOT_DIR, { recursive: true });

const onlyArg = process.argv.find(a => a.startsWith('--only='));
const ONLY = onlyArg ? onlyArg.split('=')[1].split(',').map(s => s.trim()).filter(Boolean) : null;

const CURSOR_SCRIPT = `
(() => {
  if (window.top !== window) return;
  const install = () => {
    if (!document.documentElement || document.getElementById('__rec_cursor')) return;
    const style = document.createElement('style');
    style.textContent = \`
      #__rec_cursor { position: fixed; left: 0; top: 0; width: 30px; height: 30px; z-index: 2147483647; pointer-events: none; filter: drop-shadow(0 2px 3px rgba(0,0,0,.35)); transition: transform .08s ease; will-change: left, top; }
      #__rec_cursor.down { transform: scale(.82); }
      #__rec_ripple { position: fixed; width: 14px; height: 14px; border-radius: 999px; border: 3px solid rgba(37,99,235,.85); background: rgba(37,99,235,.16); z-index: 2147483646; pointer-events: none; transform: translate(-50%, -50%); animation: __rec_ripple .48s ease-out forwards; }
      @keyframes __rec_ripple { from { opacity: .95; width: 14px; height: 14px; } to { opacity: 0; width: 78px; height: 78px; } }
    \`;
    document.documentElement.appendChild(style);
    const c = document.createElement('div');
    c.id = '__rec_cursor';
    c.innerHTML = '<svg width="30" height="30" viewBox="0 0 30 30" xmlns="http://www.w3.org/2000/svg"><path d="M4 2.5 L4 23.5 L10.2 17.8 L14.3 27 L18.2 25.2 L14.1 16.2 L22.6 16.2 Z" fill="#111827" stroke="#ffffff" stroke-width="2" stroke-linejoin="round"/></svg>';
    document.documentElement.appendChild(c);
    let pos = { x: 960, y: 540 };
    try { const s = JSON.parse(localStorage.getItem('__rec_cursor_pos') || 'null'); if (s) pos = s; } catch (e) {}
    c.style.left = pos.x + 'px'; c.style.top = pos.y + 'px';
    window.addEventListener('mousemove', (e) => {
      pos = { x: e.clientX, y: e.clientY };
      c.style.left = pos.x + 'px'; c.style.top = pos.y + 'px';
      try { localStorage.setItem('__rec_cursor_pos', JSON.stringify(pos)); } catch (err) {}
    }, true);
    window.addEventListener('mousedown', (e) => {
      c.classList.add('down');
      const r = document.createElement('div'); r.id = '__rec_ripple';
      r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px';
      document.documentElement.appendChild(r);
      setTimeout(() => r.remove(), 540);
    }, true);
    window.addEventListener('mouseup', () => c.classList.remove('down'), true);
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', install); else install();
  setInterval(install, 700);
})();
`;

const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

class Pilot {
  constructor(page, beats) {
    this.page = page; this.pos = { x: 960, y: 540 }; this.beats = beats;
  }
  beat(label) { this.beats.push({ t: Math.round((Date.now() - this.t0) / 100) / 10, label }); console.log(`   +${((Date.now() - this.t0) / 1000).toFixed(1)}s ${label}`); }
  start() { this.t0 = Date.now(); }
  async sync() {
    const p = await this.page.evaluate(() => { try { return JSON.parse(localStorage.getItem('__rec_cursor_pos') || 'null'); } catch (e) { return null; } });
    if (p) this.pos = p;
  }
  async goto(url, waitMs = 900) {
    await this.page.goto(BASE + url, { waitUntil: 'domcontentloaded', timeout: 60000 }).catch(() => {});
    await sleep(waitMs);
    await this.sync();
  }
  async waitText(re, timeout = 30000) {
    try {
      await this.page.getByText(re).first().waitFor({ state: 'visible', timeout });
      return true;
    } catch (e) {
      console.log('   [waitText timeout]', String(re));
      return false;
    }
  }
  async waitVisible(locator, timeout = 30000) {
    try { await locator.first().waitFor({ state: 'visible', timeout }); return true; }
    catch (e) { console.log('   [waitVisible timeout]', String(locator).slice(0, 80)); return false; }
  }
  async move(x, y, ms = 600) {
    const sx = this.pos.x, sy = this.pos.y;
    const steps = Math.max(6, Math.round(ms / 16));
    for (let i = 1; i <= steps; i++) {
      const t = ease(i / steps);
      const cx = Math.round(sx + (x - sx) * t), cy = Math.round(sy + (y - sy) * t);
      await this.page.mouse.move(cx, cy);
      this.pos = { x: cx, y: cy };
      await sleep(ms / steps);
    }
  }
  async to(locator, opts = {}) {
    const el = locator.first();
    await el.scrollIntoViewIfNeeded({ timeout: opts.timeout || 8000 }).catch(() => {});
    if (opts.settle !== 0) await sleep(opts.settle ?? 220);
    const box = await el.boundingBox({ timeout: opts.timeout || 8000 });
    if (!box) throw new Error('No bounding box: ' + (opts.name || 'locator'));
    const x = box.x + box.width * (opts.rx ?? 0.5);
    const y = box.y + box.height * (opts.ry ?? 0.5);
    await this.move(x, y, opts.ms ?? 620);
    return { x, y, box };
  }
  async click(locator, opts = {}) {
    await this.to(locator, opts);
    await sleep(opts.pre ?? 160);
    await this.page.mouse.down(); await sleep(75); await this.page.mouse.up();
    if (opts.after) await sleep(opts.after);
  }
  async hover(locator, opts = {}) { await this.to(locator, opts); if (opts.after) await sleep(opts.after); }
  async type(text, delay = 45) {
    await this.page.keyboard.type(text, { delay });
  }
  async wheelTo(y, ms = 700) {
    // keep the pointer over scrollable content, not the fixed sidebar/header
    if (this.pos.x < 300 || this.pos.y < 130 || this.pos.x > 1880) await this.move(1250, 640, 220);
    const cur = await this.page.evaluate(() => window.scrollY);
    const dy = y - cur;
    if (Math.abs(dy) < 2) return;
    const steps = Math.max(6, Math.round(ms / 18));
    for (let i = 1; i <= steps; i++) {
      const t = ease(i / steps);
      const target = cur + dy * t;
      const now = await this.page.evaluate(() => window.scrollY);
      await this.page.mouse.wheel(0, Math.round(target - now));
      await sleep(ms / steps);
    }
  }
  async wheelBy(dy, ms = 650) { const cur = await this.page.evaluate(() => window.scrollY); await this.wheelTo(cur + dy, ms); }
  async shot(name) { await this.page.screenshot({ path: path.join(SHOT_DIR, name) }); console.log('   [shot]', name); }
  async toastWait() { await sleep(900); }
}

async function apiLogin() {
  let lastErr;
  for (let i = 0; i < 5; i++) {
    try {
      const r = await fetch(API + '/api/v1/auth/login', {
        method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: new URLSearchParams({ username: EMAIL, password: PASSWORD }),
      });
      if (!r.ok) throw new Error('api login failed ' + r.status);
      return (await r.json()).access_token;
    } catch (e) {
      lastErr = e;
      console.log('   [apiLogin retry]', String(e).slice(0, 120));
      await sleep(2500);
    }
  }
  throw lastErr;
}
let TOKEN = null;
const H = () => ({ Authorization: 'Bearer ' + TOKEN });
async function continuous() {
  for (let i = 0; i < 4; i++) {
    try { return await (await fetch(API + '/api/v1/ml/continuous/status', { headers: H() })).json(); }
    catch (e) { await sleep(800); }
  }
  return {};
}
async function waitDecisions(min, timeoutMs = 45000) {
  const end = Date.now() + timeoutMs;
  let st = null;
  while (Date.now() < end) {
    st = await continuous();
    if ((st.total_decisions || 0) >= min) return st;
    await sleep(350);
  }
  throw new Error('continuous ML did not reach ' + min + ' decisions: ' + JSON.stringify(st));
}
async function waitOutboxDrained(timeoutMs = 20000) {
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) {
    const s = await (await fetch(API + '/api/v1/live/snapshot', { headers: H() })).json();
    const o = s.outbox || {};
    if ((o.pending || 0) === 0 && (o.processing || 0) === 0) return s;
    await sleep(300);
  }
  return null;
}

// ---------------------------------------------------------------------------
// Sections
// ---------------------------------------------------------------------------
const SECTIONS = {};

SECTIONS.overview = async (pilot, page) => {
  await pilot.goto('/dashboard', 700);
  await pilot.waitText(/Alert volume by severity/i, 45000);
  await pilot.waitText(/Account risk distribution/i, 20000);
  await sleep(900);
  await pilot.hover(page.getByText('Monitored accounts').first(), { ms: 700, after: 800 });
  await pilot.hover(page.getByText('High-risk accounts').first(), { ms: 650, after: 800 });
  await pilot.hover(page.getByText('Active alerts').first(), { ms: 650, after: 800 });
  await pilot.hover(page.getByText('Open cases').first(), { ms: 650, after: 900 });
  await pilot.hover(page.getByText('Alert volume by severity').first(), { ms: 700, after: 900 });
  await pilot.hover(page.getByText('Account risk distribution').first(), { ms: 750, after: 1100 });
  await pilot.wheelBy(640, 900);
  await sleep(900);
  await pilot.hover(page.getByText('Recent alerts').first(), { ms: 700, after: 1200 });
  await pilot.hover(page.getByText('System health', { exact: false }).last(), { ms: 750, after: 1400 });
  await pilot.wheelBy(220, 500);
  await sleep(900);
  await pilot.shot('01_dashboard_overview.png');
  await sleep(1400);
};

SECTIONS.monitoring = async (pilot, page) => {
  await pilot.goto('/live-monitoring', 700);
  await pilot.waitText(/Stream & processing health/i, 45000);
  await pilot.waitText(/Monitoring evidence \(\d+\)/i, 25000);
  await sleep(700);
  // The local profile falls back to polling; refresh once so the snapshot is fresh on screen.
  const refreshBtn = page.getByRole('button', { name: /Refresh snapshot/i }).first();
  if (await refreshBtn.count()) { await pilot.click(refreshBtn, { ms: 650, after: 1500 }); }
  await pilot.waitText(/Updated just now|Updated \ds ago/i, 6000).catch(() => {});
  await sleep(500);
  await pilot.hover(page.getByText('Stream & processing health').first(), { ms: 650, after: 800 });
  await pilot.hover(page.getByText('Outbox status').first(), { ms: 600, after: 900 });
  await pilot.hover(page.getByText('Dead letters / failed').first(), { ms: 650, after: 900 });
  await pilot.hover(page.getByText('Monitoring state').first(), { ms: 600, after: 1000 });
  await pilot.shot('02_live_monitoring_health.png');
  // expand technical diagnostics (native <details><summary>)
  const diag = page.getByText('Technical diagnostics', { exact: true }).first();
  await pilot.click(diag, { ms: 600, after: 900 });
  await pilot.waitText(/snapshot_generated_at/, 5000);
  await sleep(500);
  await pilot.hover(page.getByText('Technical diagnostics').first(), { ms: 500, after: 900 });
  await sleep(1100);
  // collapse diagnostics, scroll to events + evidence
  await pilot.click(diag, { ms: 500, after: 700 });
  await pilot.wheelTo(430, 900);
  await sleep(700);
  // filter event list to transaction.ingested (the real prior-day stream events)
  const sel = page.locator('select').first();
  const vals = await sel.locator('option').evaluateAll(os => os.map(o => o.value)).catch(() => []);
  pilot.beat('event filter options: ' + JSON.stringify(vals));
  if (vals.includes('transaction.ingested')) await sel.selectOption('transaction.ingested').catch(() => {});
  else if (vals.length > 1) await sel.selectOption(vals[1]).catch(() => {});
  await sleep(1500);
  await pilot.hover(page.getByText('Recent tenant events').first(), { ms: 550, after: 1400 });
  await pilot.hover(page.getByText('Monitoring evidence').first(), { ms: 700, after: 1000 });
  await pilot.shot('03_live_monitoring_evidence.png');
  await sleep(1000);
  // account risk timeline
  const tlInput = page.locator('input[aria-label="Entity ID"]').first();
  await tlInput.scrollIntoViewIfNeeded().catch(() => {});
  await sleep(500);
  await pilot.to(tlInput, { ms: 650, settle: 300 });
  await page.mouse.down(); await sleep(70); await page.mouse.up();
  await sleep(250);
  await pilot.type('SYN-ACC-LEGIT-001', 42);
  await sleep(400);
  await pilot.click(page.getByRole('button', { name: /Load timeline/i }).first(), { ms: 650, after: 900 });
  pilot.beat('Load timeline clicked');
  await pilot.waitText(/observed as sender|observed as receiver/i, 12000);
  await sleep(900);
  await pilot.wheelBy(420, 750);
  await sleep(1300);
  await pilot.shot('04_live_monitoring_account_timeline.png');
  await sleep(1000);
};

SECTIONS.detection = async (pilot, page) => {
  await pilot.goto('/simulator', 700);
  await pilot.waitText(/SYN Wave - mule cash-out burst \(synthetic\)/i, 30000);
  const tickBtn = page.getByRole('button', { name: /Tick now/i }).first();
  await pilot.waitVisible(tickBtn, 20000);
  await sleep(700);
  await pilot.wheelTo(430, 900);
  await sleep(800);
  await pilot.hover(page.getByText('SYN Wave - mule cash-out burst (synthetic)').first(), { ms: 700, after: 1000 });
  const tick1 = page.getByRole('button', { name: /Tick now/i }).first();
  await pilot.click(tick1, { ms: 650, after: 900 });
  await sleep(1300);
  await pilot.hover(page.getByText(/Tick emitted a bounded batch/).first(), { ms: 600, after: 600 }).catch(() => {});
  await pilot.hover(page.getByText(/emitted 12 \/ 24/i).first(), { ms: 650, after: 700 }).catch(() => {});
  pilot.beat('tick1 clicked; waiting for 12 more decisions');
  await waitDecisions(24);
  await sleep(1100);
  await pilot.shot('05_simulator_tick1.png');
  const tick2 = page.getByRole('button', { name: /Tick now/i }).first();
  await pilot.click(tick2, { ms: 650, after: 700 });
  pilot.beat('tick2 clicked; waiting for 12 more decisions');
  await sleep(500);
  await waitDecisions(36);
  pilot.beat('tick2 processed: 36 decisions, 6 flagged, 6 alerts');
  await waitOutboxDrained(15000).catch(() => {});
  await sleep(1500);
  await pilot.hover(page.getByText(/Tick emitted a bounded batch \(COMPLETED\)/).first(), { ms: 600, after: 700 }).catch(() => {});
  await pilot.hover(page.getByText(/emitted 24 \/ 24/i).first(), { ms: 650, after: 900 }).catch(() => {});
  await pilot.hover(page.getByText(/COMPLETED/).first(), { ms: 550, after: 900 }).catch(() => {});
  await pilot.shot('06_simulator_ticks_completed.png');
  await sleep(1100);

  // ---- live scoring: single realtime score through the standalone ML service ----
  await pilot.goto('/live-scoring', 700);
  await pilot.waitText(/Mobile Wallet \(PaySim\)/i, 30000);
  await sleep(600);
  const preset = page.getByText('Mobile Wallet (PaySim)').first();
  await pilot.hover(page.getByText('Account Onboarding (BAF)').first(), { ms: 550, after: 450 });
  await pilot.click(preset, { ms: 600, after: 800 });
  await pilot.hover(page.getByRole('button', { name: /Score Event/ }).first(), { ms: 650, after: 300 });
  await pilot.click(page.getByRole('button', { name: /Score Event/ }).first(), { ms: 300, pre: 0, after: 500 });
  pilot.beat('Score Event clicked');
  await sleep(1200);
  for (let i = 0; i < 30; i++) {
    const t = await page.locator('body').innerText();
    if (/full_drain_flag/.test(t) && /100\.0%/.test(t)) break;
    await sleep(400);
  }
  pilot.beat('live score result rendered');
  await sleep(700);
  await pilot.hover(page.getByText('Scoring Result & Reasons').first(), { ms: 650, after: 900 }).catch(() => {});
  await pilot.hover(page.getByText('100.0%').first(), { ms: 550, after: 900 }).catch(() => {});
  await pilot.hover(page.getByText('full_drain_flag').first(), { ms: 700, after: 1400 }).catch(() => {});
  await pilot.shot('07_live_scoring_shap.png');
  await sleep(1000);
  await pilot.wheelBy(560, 750);
  await sleep(1100);
  await pilot.hover(page.getByText('Recent live scored events').first(), { ms: 650, after: 1500 }).catch(() => {});
  await sleep(1400);
};

SECTIONS.graph = async (pilot, page) => {
  await pilot.goto('/graph', 700);
  const input = page.locator('input[aria-label="Account ID"]').first();
  await pilot.waitVisible(input, 30000);
  await sleep(900);
  await pilot.click(input, { ms: 650, pre: 200 });
  await pilot.type('SYN-ACC-MULE-HUB-01', 42);
  await sleep(400);
  await pilot.click(page.getByRole('button', { name: /^Explore$/ }).first(), { ms: 650, after: 400 });
  pilot.beat('graph explore clicked');
  await pilot.waitText(/accounts · \d+ links/i, 25000);
  await sleep(2200);
  await pilot.hover(page.getByText(/Focus: SYN-ACC-MULE-HUB-01/).first(), { ms: 650, after: 1300 }).catch(() => {});
  await pilot.move(1090, 676, 900); await sleep(1100);   // hub node centre
  await pilot.move(1207, 606, 650); await sleep(700);    // collector node
  await pilot.move(1334, 706, 650); await sleep(700);    // cash-out node
  await pilot.move(1213, 595, 650); await sleep(500);
  await pilot.move(1010, 546, 650); await sleep(700);    // victim node
  await pilot.shot('08_graph_mule_network.png');
  // zoom in twice, pan the graph, fit, then reset
  const zoomIn = page.getByRole('button', { name: 'Zoom in' }).first();
  await pilot.click(zoomIn, { ms: 550, pre: 100, after: 700 });
  await pilot.click(zoomIn, { ms: 300, pre: 80, after: 800 });
  await pilot.hover(page.getByText(/accounts · \d+ links/).first(), { ms: 550, after: 700 }).catch(() => {});
  await pilot.click(page.getByRole('button', { name: 'Fit graph to view' }).first(), { ms: 650, pre: 100, after: 900 });
  await sleep(600);
  await pilot.hover(page.getByText('Risk legend').first(), { ms: 700, after: 1200 });
  await pilot.move(1090, 680, 800); await sleep(1300);
  await pilot.hover(page.getByText(/14 accounts · 16 links/).first(), { ms: 600, after: 1400 }).catch(() => {});
  await sleep(1000);
};

SECTIONS.investigation = async (pilot, page) => {
  await pilot.goto('/alerts', 700);
  await pilot.waitText(/Live ML Scored Alerts/i, 45000);
  await pilot.waitText(/Multi-Layer Alert: High Risk Account SYN-ACC-CYCLE-A/i, 25000).catch(() => {});
  await sleep(700);
  await pilot.hover(page.getByText('Alerts', { exact: true }).last(), { ms: 500, after: 600 }).catch(() => {});
  await pilot.wheelBy(360, 700);
  await sleep(900);
  await pilot.hover(page.getByText(/Continuous ML review \(paysim\)/).first(), { ms: 700, after: 1400 });
  await pilot.hover(page.getByText(/Multi-Layer Alert: High Risk Account SYN-ACC-CYCLE-A/).first(), { ms: 700, after: 1000 });
  await pilot.wheelBy(480, 750);
  await sleep(800);
  await pilot.hover(page.getByRole('heading', { name: /Live ML Scored Alerts/i }).first(), { ms: 650, after: 700 });
  // compute target row index exactly like the UI query (newest first, flagged only)
  const ml = await (await fetch(API + '/api/v1/ml/alerts?flagged_only=true&limit=10&sort_by=created_at&sort_dir=desc', { headers: H() })).json();
  const targetIdx = ml.items.findIndex(it => (it.record_summary || {}).transaction_id === 'SYN-STR-017');
  pilot.beat(`flagged ml rows=${ml.total} target(SYN-STR-017) index=${targetIdx}`);
  if (targetIdx < 0) throw new Error('SYN-STR-017 not found in flagged ML alerts');
  const mlTable = page.locator('div', { has: page.getByRole('heading', { name: /Live ML Scored Alerts/i }) }).locator('table').last();
  const row = mlTable.locator('tbody tr').nth(targetIdx);
  await row.scrollIntoViewIfNeeded();
  await sleep(600);
  await pilot.hover(row.locator('td').nth(4), { ms: 650, after: 700 });
  const createBtn = row.getByRole('button', { name: /^Create case$/ });
  await pilot.click(createBtn, { ms: 650, after: 700 });
  pilot.beat('create case clicked');
  const openLink = row.getByRole('link', { name: /^Open / });
  await openLink.waitFor({ timeout: 15000 });
  await sleep(1100);
  await pilot.hover(openLink, { ms: 550, after: 900 });
  await pilot.shot('09_alerts_live_ml_case.png');
  await pilot.click(openLink, { ms: 500, pre: 150, after: 400 });
  await page.waitForURL(u => u.pathname.startsWith('/cases'), { timeout: 20000 });
  await pilot.waitText(/ML CRITICAL Alert \(paysim\)/i, 30000);
  await sleep(1200);
  await pilot.sync();
  pilot.beat('case page loaded: ' + page.url());
  await pilot.hover(page.getByText(/ML CRITICAL Alert \(paysim\)/).first(), { ms: 650, after: 1000 }).catch(() => {});
  await pilot.shot('10_case_overview.png');
  await sleep(1200);
  // Investigation results tab
  await pilot.click(page.getByRole('tab', { name: /Investigation results/i }).first(), { ms: 650, after: 900 });
  const targetInput = page.locator('input[aria-label="Target account ID"]').first();
  await pilot.click(targetInput, { ms: 650, pre: 200 });
  await pilot.type('SYN-ACC-MULE-HUB-01', 42);
  await sleep(350);
  await pilot.click(page.getByRole('button', { name: /Run investigation/i }).first(), { ms: 650, pre: 120 });
  pilot.beat('run investigation clicked');
  // the local leased worker completes in a few hundred ms; wait for Re-run button
  await page.getByRole('button', { name: /Re-run/i }).first().waitFor({ timeout: 30000 });
  await sleep(1200);
  await pilot.hover(page.getByText(/Investigation complete in/i).first(), { ms: 600, after: 900 }).catch(() => {});
  await pilot.hover(page.getByText(/ABSTAIN_HUMAN_REVIEW|ABSTAIN/i).first(), { ms: 650, after: 1300 }).catch(() => {});
  await pilot.hover(page.getByText(/The fusion layer abstained/i).first(), { ms: 650, after: 1300 }).catch(() => {});
  await pilot.shot('11_case_investigation_result.png');
  await sleep(900);
  await pilot.wheelBy(700, 800);
  await sleep(900);
  await pilot.hover(page.getByText(/Pipeline execution trace/i).first(), { ms: 650, after: 1100 }).catch(() => {});
  await pilot.move(1010, 640, 700); await sleep(900);   // stage tiles
  await pilot.hover(page.getByText(/Excluded layers/i).first(), { ms: 650, after: 1100 }).catch(() => {});
  await pilot.shot('12_case_investigation_trace.png');
  await sleep(800);
  await pilot.wheelBy(650, 800);
  await sleep(900);
  await pilot.hover(page.getByText(/Evidence verification/i).first(), { ms: 650, after: 1100 }).catch(() => {});
  await pilot.hover(page.getByText(/Threat memory corroboration/i).first(), { ms: 650, after: 1200 }).catch(() => {});
  await pilot.hover(page.getByText(/Investigation intelligence brief/i).first(), { ms: 650, after: 1200 }).catch(() => {});
  await pilot.shot('13_case_investigation_evidence.png');
  await sleep(900);
  await pilot.wheelBy(420, 650);
  await sleep(900);
  const confirm = page.getByRole('button', { name: /Confirm mule \(true positive\)/i }).first();
  const hasBanner = async () => /Case decision recorded/i.test(await page.locator('body').innerText());
  let decided = false;
  for (let attempt = 1; attempt <= 3 && !decided; attempt++) {
    await pilot.hover(confirm, { ms: 650, after: 500 });
    await pilot.click(confirm, { ms: 300, pre: 250, after: 700 });
    pilot.beat(`confirm mule clicked (attempt ${attempt})`);
    for (let i = 0; i < 16; i++) { if (await hasBanner()) { decided = true; break; } await sleep(350); }
    if (!decided) {
      const bodyText = await page.locator('body').innerText();
      console.log('   [warn] decision banner not seen; page hints:', JSON.stringify(bodyText.split('\n').filter(l => /error|timeout|fail|unable/i.test(l)).slice(0, 5)));
    }
  }
  if (!decided) throw new Error('Case decision was not recorded (banner missing)');
  pilot.beat('decision recorded banner visible');
  await sleep(700);
  await pilot.hover(page.getByText(/Case decision recorded/i).first(), { ms: 600, after: 1100 });
  await pilot.hover(page.getByText(/RESOLVED/).first(), { ms: 650, after: 1300 });
  await pilot.shot('14_case_decision_recorded.png');
  await sleep(900);
  // Timeline tab: submitDecision() calls loadCases(), which refreshes selectedCase — no reload needed.
  const tabTl = page.getByRole('tab', { name: /^Timeline$/i }).first();
  await pilot.click(tabTl, { ms: 650, after: 1100 });
  const tlShown = await pilot.waitText(/Case timeline/i, 10000);
  if (!tlShown) throw new Error('Timeline tab did not render');
  await pilot.waitText(/Investigation completed/i, 8000).catch(() => {});
  await pilot.hover(page.getByText('Case timeline').first(), { ms: 600, after: 800 });
  await pilot.hover(page.getByText(/Investigation completed/i).first(), { ms: 650, after: 1400 }).catch(() => {});
  await pilot.shot('15_case_timeline.png');
  await sleep(1300);
  pilot.beat('timeline shown after decision');
};

SECTIONS.validation = async (pilot, page) => {
  await pilot.goto('/health', 700);
  await pilot.waitText(/Degraded services/i, 45000);
  await sleep(800);
  await pilot.hover(page.getByText(/Degraded services/i).first(), { ms: 650, after: 1300 });
  await pilot.shot('16_system_health_degraded_honest.png');
  await pilot.wheelBy(290, 700);
  await sleep(800);
  await pilot.hover(page.getByText('Temporal engine').first(), { ms: 650, after: 700 }).catch(() => {});
  await pilot.hover(page.getByText('Behavioral engine').first(), { ms: 650, after: 800 }).catch(() => {});
  await pilot.hover(page.getByText('Graph engine').first(), { ms: 600, after: 600 }).catch(() => {});
  await pilot.hover(page.getByText('Event outbox').first(), { ms: 650, after: 800 }).catch(() => {});
  await pilot.shot('17_system_health_pipeline_services.png');
  await sleep(700);

  await pilot.goto('/audit', 700);
  await pilot.waitText(/Verification/, 45000);
  await sleep(700);
  await pilot.hover(page.getByText('Verification', { exact: false }).first(), { ms: 600, after: 900 });
  const rv = page.getByRole('button', { name: /Re-verify chain/i }).first();
  await pilot.click(rv, { ms: 650, after: 900 });
  pilot.beat('re-verify chain clicked');
  for (let i = 0; i < 30; i++) {
    const t = await page.locator('body').innerText();
    if (/VERIFIED/.test(t)) break;
    await sleep(500);
  }
  pilot.beat('audit verification result rendered');
  await sleep(600);
  await pilot.hover(page.getByText(/VERIFIED/).first(), { ms: 600, after: 1000 }).catch(() => {});
  await pilot.shot('18_audit_chain_verified.png');
  await pilot.wheelBy(470, 750);
  await sleep(900);
  await pilot.hover(page.getByText(/CASE_DECISION/).first(), { ms: 650, after: 1000 }).catch(() => {});
  await pilot.hover(page.getByText(/INVESTIGATION_COMPLETED/).first(), { ms: 650, after: 1100 }).catch(() => {});
  await sleep(700);

  await pilot.goto('/models', 700);
  await pilot.waitText(/DEGRADED|INCOMPATIBLE_RUNTIME/i, 45000);
  await sleep(700);
  await pilot.hover(page.getByText(/model registry|Model Registry|Models/i).first(), { ms: 600, after: 700 }).catch(() => {});
  await pilot.wheelBy(520, 750);
  await sleep(1000);
  await pilot.hover(page.getByText(/DEGRADED|INCOMPATIBLE_RUNTIME/i).first(), { ms: 650, after: 1600 }).catch(() => {});
  await pilot.shot('19_models_registry_status.png');
  await sleep(900);
};

// ---------------------------------------------------------------------------
// Main
// ---------------------------------------------------------------------------
(async () => {
  TOKEN = await apiLogin();
  const browser = await chromium.launch({ headless: true, args: ['--force-device-scale-factor=1', '--hide-scrollbars=false'] });
  // one interactive login to capture the storage state (token in localStorage)
  const loginCtx = await browser.newContext({ viewport: { width: 1920, height: 1080 } });
  const lp = await loginCtx.newPage();
  await lp.goto(BASE + '/login', { waitUntil: 'domcontentloaded', timeout: 60000 });
  const emailInput = lp.locator('input[type="email"], input[name="email"], input#email').first();
  await emailInput.waitFor({ timeout: 30000 });
  await emailInput.fill(EMAIL);
  await lp.locator('input[type="password"]').first().fill(PASSWORD);
  await lp.keyboard.press('Enter');
  await lp.waitForURL(u => !u.pathname.startsWith('/login'), { timeout: 60000 });
  try { await lp.getByText(/Alert volume by severity/i).first().waitFor({ timeout: 45000 }); } catch (e) {}
  await sleep(800);
  await lp.evaluate(() => { try { localStorage.setItem('__rec_cursor_pos', JSON.stringify({ x: 900, y: 560 })); } catch (e) {} });
  const state = await loginCtx.storageState();
  await loginCtx.close();

  const beatsAll = fs.existsSync(BEATS_FILE) ? JSON.parse(fs.readFileSync(BEATS_FILE, 'utf8')) : {};
  const order = ['overview', 'monitoring', 'detection', 'graph', 'investigation', 'validation'];
  const toRun = ONLY || order;
  for (const name of toRun) {
    if (!SECTIONS[name]) { console.log('unknown section', name); continue; }
    console.log('=== section:', name);
    const ctx = await browser.newContext({
      viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1,
      storageState: state,
      recordVideo: { dir: RAW_DIR, size: { width: 1920, height: 1080 } },
    });
    await ctx.addInitScript({ content: CURSOR_SCRIPT });
    const page = await ctx.newPage();
    page.on('console', m => { if (m.type() === 'error') console.log('   [console error]', m.text().slice(0, 160)); });
    page.on('pageerror', e => console.log('   [page error]', String(e).slice(0, 160)));
    const beats = [];
    const pilot = new Pilot(page, beats);
    pilot.start();
    const video = page.video();
    let failed = null;
    try {
      await SECTIONS[name](pilot, page);
    } catch (e) {
      failed = String(e && e.stack ? e.stack : e);
      console.log('   [SECTION FAILED]', failed.slice(0, 600));
      try { await page.screenshot({ path: path.join(RAW_DIR, `FAILED_${name}.png`) }); } catch (_) {}
    }
    const dur = ((Date.now() - pilot.t0) / 1000).toFixed(1);
    await ctx.close();
    const tmpPath = await video.path();
    const finalPath = path.join(RAW_DIR, `raw_${name}.webm`);
    try { if (fs.existsSync(finalPath)) fs.unlinkSync(finalPath); fs.renameSync(tmpPath, finalPath); } catch (e) { console.log('   [warn] rename failed', e.message); }
    beatsAll[name] = { duration_s: Number(dur), beats, failed };
    fs.writeFileSync(BEATS_FILE, JSON.stringify(beatsAll, null, 1));
    console.log(`=== ${name} done in ${dur}s -> ${finalPath}${failed ? ' (FAILED)' : ''}`);
    await sleep(400);
  }
  await browser.close();
  console.log('ALL DONE');
})().catch(e => { console.error('FATAL', e); process.exit(1); });
