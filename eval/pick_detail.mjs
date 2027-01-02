// The automatic detail weight with chosen buildings, in the real page (dev example sets of details_top20_ref.json). A folder is scanned
// so it has detail crops; then for each example set: the rule and the examples' capital score and detail share with whole photos, then
// with the largest building of every example chosen by clicking inside its outline. Prints both, so the effect of choosing can be read.
//   node pick_detail.mjs
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { startServer } from './serve.mjs';
import { launch, allowDownloads } from './launch.mjs';

const say = (...a) => process.stdout.write(a.join(' ') + '\n');
const LOCAL = process.env.MODELS_DIR || path.resolve('../../../../web/buildings/models');
const ref = JSON.parse(fs.readFileSync('results/v2/details_top20_ref.json', 'utf8'));
const NAMES = ['corinthian full A', 'ionic full C', 'doric close C', 'doric full A', 'ionic full A', 'corinthian close A'];
const models = http.createServer((req, res) => {
  const f = path.join(LOCAL, decodeURIComponent(new URL(req.url, 'http://x').pathname));
  if (!f.startsWith(LOCAL) || !fs.existsSync(f)) return res.writeHead(404).end();
  res.writeHead(200, { 'access-control-allow-origin': '*', 'content-length': fs.statSync(f).size });
  fs.createReadStream(f).pipe(res);
});
await new Promise(r => models.listen(0, '127.0.0.1', r));
const srv = await startServer();
const browser = await launch();
let ok = true;
try {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  await ctx.route(/huggingface\.co\/hubber3001\/find-buildings-models\/resolve\/[0-9a-f]+\/(.+)$/, (route, req) =>
    route.fulfill({ status: 302, headers: { location: `http://127.0.0.1:${models.address().port}/${req.url().match(/resolve\/[0-9a-f]+\/(.+)$/)[1]}`, 'access-control-allow-origin': '*' } }));
  const page = await ctx.newPage();
  allowDownloads(page);
  const errors = []; page.on('pageerror', e => errors.push(e.message));
  await page.goto(`http://127.0.0.1:${srv.port}/buildings/app.html`);
  await page.waitForFunction(() => document.getElementById('loading').dataset.state === 'ready', null, { timeout: 300000 });
  await page.evaluate(() => { window.__lastScan = null; });
  await page.setInputFiles('[data-testid=folder-input]', path.resolve('data/v2/folders/pass2-small'));
  await page.waitForFunction(() => window.__pass2?.finished, null, { timeout: 1800000, polling: 2000 });
  const fmt = s => s.map(d => d ? `${d.cap.toFixed(2)}/${d.share.toFixed(2)}` : '-').join(' ');
  for (const name of NAMES) {
    const q = ref.queries.find(x => x.name === name);
    while (await page.getByTestId('example-remove').count()) await page.getByTestId('example-remove').first().click();
    await page.setInputFiles('[data-testid=example-input]', q.examples.map(p => path.resolve(p)));
    await page.waitForFunction(n => { const s = window.__app.state(); return s.examples === n && s.exampleDetails.every(Boolean) && s.outlines.every(Boolean); }, q.examples.length, { timeout: 600000 });
    await page.waitForTimeout(500);
    const s0 = await page.evaluate(() => window.__app.state());
    const avg = (s, k) => s.reduce((a, d) => a + d[k], 0) / s.length;
    if (s0.detail !== q.on) { ok = false; say(`FAIL ${name}: whole photos, rule ${s0.detail ? 'on' : 'off'} but the harness says ${q.on ? 'on' : 'off'}`); }
    for (let i = 0; i < q.examples.length; i++) {
      const o = s0.outlines[i];
      if (!o.n) continue;
      if (await page.getByTestId('picker').isVisible()) await page.getByTestId('pick-done').click();
      await page.locator('[data-testid=example] img').nth(i).click();
      await page.waitForTimeout(500);
      const k = o.boxes.map((b, j) => [(b[2] - b[0]) * (b[3] - b[1]), j]).sort((a, b) => b[0] - a[0])[0][1];
      const pt = await page.evaluate(k => window.__app.pickPoint(k), k);
      await page.mouse.click(pt.x, pt.y);
      await page.waitForTimeout(300);
      await page.getByTestId('pick-done').click();
    }
    await page.waitForTimeout(800);
    const s1 = await page.evaluate(() => window.__app.state());
    const picked = s1.outlines.filter(o => o.pick.length).length;
    say(`${name}: whole photos rule ${s0.detail ? 'on' : 'off'} (capital ${avg(s0.exampleDetailsUsed, 'cap').toFixed(3)}, share ${avg(s0.exampleDetailsUsed, 'share').toFixed(3)}; per example ${fmt(s0.exampleDetailsUsed)}); `
      + `largest building chosen in ${picked} of ${q.examples.length}: rule ${s1.detail ? 'on' : 'off'} (capital ${avg(s1.exampleDetailsUsed, 'cap').toFixed(3)}, share ${avg(s1.exampleDetailsUsed, 'share').toFixed(3)}; per example ${fmt(s1.exampleDetailsUsed)}; details kept ${s1.exampleDetailsUsed.map(d => d.n).join(',')} of ${s1.exampleDetails.map(d => d.boxes.length).join(',')})`);
    say(`  note: "${await page.textContent('#exampleNote')}"`);
  }
  if (errors.length) { ok = false; say('page errors', errors.join(' | ')); }
  await ctx.close();
} finally { await browser.close(); srv.close(); models.close(); }
say(ok ? 'PASS' : 'FAIL');
process.exit(ok ? 0 : 1);
