// The page's automatic detail matching against details_eval.py on dev data (results/v2/details_top20_ref.json from
// details_top20_ref.py build): the real page scans the 700-photo folder and runs pass 2 with the detail step; the harness ranks the
// same folder in the page's own order (details_top20_ref.py rank). For each of the six example sets the page must turn the detail
// weight on or off as the harness does, and its top 20 must share at least 19 photos with the harness's.
//   node details_top20.mjs
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { startServer } from './serve.mjs';
import { launch, openPage } from './launch.mjs';

const ref = JSON.parse(fs.readFileSync('results/v2/details_top20_ref.json', 'utf8'));
const srv = await startServer();
const browser = await launch();
let ok = true;
try {
  const { ctx, page, errors } = await openPage(browser, `http://127.0.0.1:${srv.port}`);
  page.on('console', m => { if (m.type() === 'error' && !/onnxruntime|W:onnx/.test(m.text())) console.log('  console:', m.text().slice(0, 300)); });
  await page.evaluate(() => { window.__lastScan = null; window.__pass2 = null; });
  await page.setInputFiles('[data-testid=folder-input]', path.resolve(ref.folder));
  await page.waitForFunction(() => window.__lastScan, null, { timeout: 900000, polling: 2000 });
  // the page's folder order, for the harness (its ties fall to folder order)
  const fo = await page.evaluate(() => window.__app.folder());
  fs.writeFileSync('cache/details/t20_page_order.json', JSON.stringify(fo));
  console.log(execFileSync('uv', ['run', 'details_top20_ref.py', 'rank', 'cache/details/t20_page_order.json'], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim());
  const H = JSON.parse(fs.readFileSync('results/v2/details_top20_harness.json', 'utf8'));
  for (let t0 = Date.now(); !(await page.evaluate(() => window.__pass2?.finished)); ) {
    if (Date.now() - t0 > 3 * 3600 * 1000) throw new Error('pass 2 did not finish');
    await page.waitForTimeout(20000);
  }
  const p2 = await page.evaluate(() => window.__pass2);
  console.log(`pass 2: ${p2.total} photos in ${p2.secs.toFixed(0)} s = ${(p2.secs / p2.total).toFixed(2)} s per photo = ${(p2.secs / p2.total * 1000 / 60).toFixed(1)} min per 1,000 photos`);
  for (const q of ref.queries) {
    while (await page.getByTestId('example-remove').count()) await page.getByTestId('example-remove').first().click();
    await page.setInputFiles('[data-testid=example-input]', q.examples.map(p => path.resolve(p)));
    await page.waitForFunction(n => window.__app.state().examples === n, q.examples.length, { timeout: 60000 });
    await page.waitForFunction(() => { const s = window.__app.state(); return s.exampleDetails.length && s.exampleDetails.every(Boolean); }, null, { timeout: 300000 });
    await page.waitForTimeout(500);
    const st = await page.evaluate(() => window.__app.state());
    const avg = k => st.exampleDetails.reduce((a, e) => a + e[k], 0) / st.exampleDetails.length;
    const top = st.order.slice(0, 20), h = H[q.name];
    const shared = top.filter(n => h.top20.includes(n)).length, sharedToday = top.filter(n => h.today20.includes(n)).length;
    const note = await page.textContent('#exampleNote');
    console.log(`${q.name}: page rule ${st.detail ? 'on' : 'off'} (capital score ${avg('cap').toFixed(3)}, detail share ${avg('share').toFixed(3)}), harness ${q.on ? 'on' : 'off'} (${q.cap.toFixed(3)}, ${q.share.toFixed(3)}); top 20 shares ${shared}/20 with the harness (${sharedToday}/20 with the harness's ranking without details); note: "${note}"`);
    if (st.detail !== q.on || shared < 19) { ok = false; console.log('FAIL'); }
    if (process.env.SHOTS) await page.screenshot({ path: `results/v2/film/details-${q.name.replace(/ /g, '-')}.png` });
  }
  if (errors.length) { ok = false; console.log('page errors', errors); }
  await ctx.close();
} finally { await browser.close(); srv.close(); }
console.log(ok ? 'PASS' : 'FAIL');
process.exit(ok ? 0 : 1);
