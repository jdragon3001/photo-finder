// Hand-cropped examples through the real page (handcrop_build.py makes the folder and the sets). The page scans the folder and runs
// pass 2 with its detail step, then every set of crops is added as the researcher's examples. For each set it records what the page
// itself decides (the examples' capital score, detail share and boxes, the rule on or off) and the top 20 three ways: the page's own
// choice, detail matching off and detail matching on. The only change to the page is made in this browser: app.js is served with
// examplesQualify() reading window.__force when it is set (true/false; null = the shipped rule) and refresh() exposed, so all three
// rankings come from the shipped code. The browser profile is kept in cache/handcrop_profile, so a rerun reuses pass 2.
//   node handcrop_page.mjs [ref.json] [out.json]
import fs from 'node:fs';
import path from 'node:path';
import { chromium } from '@playwright/test';
import { startServer } from './serve.mjs';

const REF = process.argv[2] || 'results/v2/handcrop_dev_ref.json', OUT = process.argv[3] || 'results/v2/handcrop_dev_page.json';
const ref = JSON.parse(fs.readFileSync(REF, 'utf8'));
const done = fs.existsSync(OUT) ? JSON.parse(fs.readFileSync(OUT, 'utf8')) : { sets: {} };
const srv = await startServer();
const ctx = await chromium.launchPersistentContext(path.resolve('cache/handcrop_profile'), { headless: false, viewport: { width: 1280, height: 900 },
  args: ['--enable-unsafe-webgpu', '--enable-features=Vulkan,WebGPU', '--use-angle=metal'] });
const RULE = "return avg('cap') >= D_CAP || avg('share') >= D_SHARE;";
await ctx.route('**/buildings/app.js', async route => {
  const r = await route.fetch(); let s = await r.text();
  if (!s.includes(RULE) || !s.includes('let detailOn = false;')) throw new Error('app.js changed: update the patch');
  s = s.replace(RULE, `return window.__force != null ? window.__force : (avg('cap') >= D_CAP || avg('share') >= D_SHARE);`)
    .replace('let detailOn = false;', 'let detailOn = false; window.__refresh = () => refresh(false);');
  await route.fulfill({ response: r, body: s });
});
let ok = true;
try {
  const page = ctx.pages()[0] || await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', m => { if (m.type() === 'error' && !/onnxruntime|W:onnx/.test(m.text())) console.log('  console:', m.text().slice(0, 300)); });
  await page.goto(`http://127.0.0.1:${srv.port}/buildings/app.html`);
  await page.waitForFunction(() => document.getElementById('loading').dataset.state === 'ready', null, { timeout: 300000 });
  await page.evaluate(() => { window.__lastScan = null; window.__pass2 = null; });
  await page.setInputFiles('[data-testid=folder-input]', path.resolve(ref.folder));
  await page.waitForFunction(() => window.__lastScan, null, { timeout: 1800000, polling: 2000 });
  for (let t0 = Date.now(), last = -1; !(await page.evaluate(() => window.__pass2?.finished)); ) {
    if (Date.now() - t0 > 4 * 3600 * 1000) throw new Error('pass 2 did not finish');
    const p = await page.evaluate(() => window.__pass2);
    if (p && p.done !== last && p.done % 100 < 10) console.log(`pass 2: ${p.done}/${p.total}`);
    last = p?.done ?? -1;
    await page.waitForTimeout(30000);
  }
  const p2 = await page.evaluate(() => window.__pass2);
  console.log(`pass 2 finished: ${p2.total} photos${p2.total ? ` in ${p2.secs.toFixed(0)} s` : ' (reused from the saved profile)'}`);
  for (const q of ref.sets) {
    if (done.sets[q.name]) continue;
    while (await page.getByTestId('example-remove').count()) await page.getByTestId('example-remove').first().click();
    await page.setInputFiles('[data-testid=example-input]', q.examples.map(e => path.resolve(e.crop)));
    try {
      await page.waitForFunction(n => window.__app.state().examples === n, q.examples.length, { timeout: 60000 });
      await page.waitForFunction(() => { const s = window.__app.state(); return s.exampleDetails.length && s.exampleDetails.every(Boolean); }, null, { timeout: 300000 });
    } catch (e) { console.log(`${q.name}: the examples' details were not found (${e.message.split('\n')[0]})`); done.sets[q.name] = { failed: true }; continue; }
    await page.waitForTimeout(300);
    const r = await page.evaluate(() => {
      const top = () => window.__app.state().order.slice(0, 20);
      window.__force = null; window.__refresh();
      const st = window.__app.state(), auto = top();
      window.__force = false; window.__refresh(); const off = top();
      window.__force = true; window.__refresh(); const on = top();
      window.__force = null; window.__refresh();
      return { examples: st.exampleDetails, rule: st.detail, auto, off, on };
    });
    done.sets[q.name] = r;
    const avg = k => r.examples.reduce((a, e) => a + e[k], 0) / r.examples.length;
    console.log(`${q.name}: rule ${r.rule ? 'on ' : 'off'} (capital ${avg('cap').toFixed(2)}, share ${avg('share').toFixed(2)}; per crop ${r.examples.map(e => `${e.cap.toFixed(2)}/${e.share.toFixed(2)}`).join(' ')})`);
    fs.writeFileSync(OUT, JSON.stringify(done));
  }
  if (errors.length) { ok = false; console.log('page errors', errors); }
} finally { await ctx.close(); srv.close(); }
console.log(ok ? 'DONE' : 'FAIL');
process.exit(ok ? 0 : 1);
