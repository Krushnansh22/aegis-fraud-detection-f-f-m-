/* Render architecture HTML/SVG sources to 1920x1080 PNGs (deviceScaleFactor 1). */
const path = require('path');
const fs = require('fs');
const { chromium } = require('C:/Users/ADMIN/Documents/EDI PROJECT/aegis/apps/web/node_modules/playwright-core');
const R2 = 'C:/Users/ADMIN/Documents/EDI PROJECT/aegis/docs/incursion2027/round2/architecture';
const SRC = path.join(R2, 'editable_sources');
const MAP = {
  '01_system_context.html': '01_system_context.png',
  '02_event_flow_sequence.html': '02_event_flow_sequence.png',
  '03_detection_and_scoring.html': '03_detection_and_scoring.png',
  '04_investigation_workflow.html': '04_investigation_workflow.png',
  '05_data_model.html': '05_data_model.png',
  '06_demo_profile_topology.html': '06_demo_profile_topology.png',
};
(async () => {
  const browser = await chromium.launch({ headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  for (const [src, png] of Object.entries(MAP)) {
    await page.goto('file:///' + path.join(SRC, src).replace(/\\/g, '/'), { waitUntil: 'load' });
    await page.waitForTimeout(350);
    await page.screenshot({ path: path.join(R2, png) });
    console.log('rendered', png);
  }
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
