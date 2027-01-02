// Graphics memory of outlining example photos, and what happens when it fails. A fresh browser (models served from the local copy of
// the pinned files) agrees to the building finder and adds a city-square photo as an example; the browser's GPU process memory
// (macOS footprint) is sampled every half second throughout, so the peak is measured, not guessed. Then a second example is outlined
// with the graphics card forced lost inside the outliner, a third with the outliner failing to start, and a small folder is scanned
// to show the detailed scan still runs.
//   node pick_memory.mjs            the page as it is now
//   OLD=<rev> node pick_memory.mjs  app.js and detect-worker.js of that commit (memory only)
//   LOWMEM=1 node pick_memory.mjs   as on a computer with little memory: the detector and the outliner take turns
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { exec, execFileSync } from 'node:child_process';
import { startServer } from './serve.mjs';
import { launch, allowDownloads } from './launch.mjs';

const say = (...a) => process.stdout.write(a.join(' ') + '\n');
const LOCAL = process.env.MODELS_DIR || path.resolve('../../../../web/buildings/models');
const EX = 'data/v2/wide/img/009db35fe02ef4.jpg', FOLDER = process.env.FOLDER || '../../../../eval/cache/pick/folder-small', OLD = process.env.OLD;
let ok = true;
const check = (cond, what) => { say(`${cond ? 'ok  ' : 'FAIL'} ${what}`); if (!cond) ok = false; };
const gpuMB = () => new Promise(res => exec(`for p in $(pgrep -f 'ms-playwright.*--type=gpu-process'); do footprint -p $p 2>/dev/null | grep -i 'phys_footprint:'; done`, (e, out) => {
  res((out || '').split('\n').map(l => l.match(/([\d.]+)\s*([KMG])B/)).filter(Boolean).reduce((a, m) => a + +m[1] * { K: 1 / 1024, M: 1, G: 1024 }[m[2]], 0)); }));
let peak = 0, sampling = true;
const marks = [];
(async () => { while (sampling) { const v = await gpuMB(); peak = Math.max(peak, v); marks.push(v); await new Promise(r => setTimeout(r, 500)); } })();
const phase = async name => { const now = await gpuMB(); say(`${name}: now ${now.toFixed(0)} MB, peak so far ${peak.toFixed(0)} MB`); const p = peak; peak = now; return p; };

const models = http.createServer((req, res) => {
  const f = path.join(LOCAL, decodeURIComponent(new URL(req.url, 'http://x').pathname));
  if (!f.startsWith(LOCAL) || !fs.existsSync(f)) return res.writeHead(404).end();
  res.writeHead(200, { 'access-control-allow-origin': '*', 'content-length': fs.statSync(f).size });
  fs.createReadStream(f).pipe(res);
});
await new Promise(r => models.listen(0, '127.0.0.1', r));
const srv = await startServer();
const browser = await launch();
try {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  await ctx.route(/huggingface\.co\/hubber3001\/find-buildings-models\/resolve\/[0-9a-f]+\/(.+)$/, (route, req) =>
    route.fulfill({ status: 302, headers: { location: `http://127.0.0.1:${models.address().port}/${req.url().match(/resolve\/[0-9a-f]+\/(.+)$/)[1]}`, 'access-control-allow-origin': '*' } }));
  if (OLD) for (const f of ['app.js', 'detect-worker.js']) {
    const body = execFileSync('git', ['show', `${OLD}:web/buildings/app.html${f}`], { encoding: 'utf8' });
    await ctx.route(`**/buildings/app.html${f}`, async route => { const r = await route.fetch(); await route.fulfill({ response: r, body }); });
  }
  const page = await ctx.newPage();
  allowDownloads(page);
  const errors = []; page.on('pageerror', e => errors.push(e.message));
  await page.goto(`http://127.0.0.1:${srv.port}/buildings/app.html${process.env.LOWMEM ? '?lowmem=1' : ''}`);
  await page.waitForFunction(() => document.getElementById('loading').dataset.state === 'ready', null, { timeout: 300000 });
  await phase('page with the style model');
  await page.setInputFiles('[data-testid=example-input]', [path.resolve(EX)]);
  await page.waitForFunction(() => window.__app.state().outlines?.[0], null, { timeout: 600000 });
  await page.waitForTimeout(3000);
  const p1 = await phase('first example outlined (finder loaded, outlined)');
  say(`PEAK while outlining the first example: ${p1.toFixed(0)} MB`);
  if (OLD) { sampling = false; throw 'done'; }
  await page.keyboard.press('Escape'); await page.locator('[data-testid=pick-close]').click().catch(() => {});

  // the graphics card lost inside the outliner: the example stays a whole photo and the page says so in one sentence
  await page.evaluate(() => window.__app.failOutline('lost'));
  await page.setInputFiles('[data-testid=example-input]', [path.resolve('data/v2/wide/img/' + fs.readdirSync('data/v2/wide/img').find(f => f.endsWith('.jpg') && !EX.endsWith(f)))]);
  await page.waitForFunction(() => window.__app.state().examples === 2 && !window.__app.state().outlining && !window.__app.state().outlines[1], null, { timeout: 300000 });
  await page.waitForFunction(() => document.querySelector('[data-testid=pick-note]').textContent.includes('could not be outlined'), null, { timeout: 300000 });
  const note = await page.textContent('[data-testid=pick-note]');
  say(`after a lost graphics card: "${note}"`);
  const ex = await page.evaluate(() => window.__app.examples()[1]);
  check(ex.emb.every((v, i) => v === ex.whole[i]), 'that example is searched as the whole photo, bit for bit');
  // the outliner failing to start (as when there is too little graphics memory)
  await page.evaluate(() => window.__app.failOutline('error'));
  await page.setInputFiles('[data-testid=example-input]', [path.resolve(EX)]);
  await page.waitForFunction(() => document.querySelector('[data-testid=pick-note]').textContent.includes('2 example photos could not'), null, { timeout: 300000 });
  say(`after the outliner failed to start: "${await page.textContent('[data-testid=pick-note]')}"`);
  check(true, 'a failure to start falls back the same way');
  await page.evaluate(() => window.__app.failOutline(null));
  // the folder scan still runs, detailed scan included
  await page.evaluate(() => { window.__lastScan = null; window.__pass2 = null; });
  await page.setInputFiles('[data-testid=folder-input]', path.resolve(FOLDER));
  await page.waitForFunction(() => window.__lastScan, null, { timeout: 600000 });
  await page.waitForFunction(() => window.__pass2?.finished, null, { timeout: 1200000, polling: 2000 });
  const p2 = await page.evaluate(() => window.__pass2);
  check(p2.done === p2.total && p2.total > 0, `after the failures the detailed scan finished: ${p2.done} of ${p2.total} photos`);
  check((await page.$$('[data-testid=result]')).length > 0, 'results are shown');
  const pk = await phase('detailed scan of the folder');
  say(`PEAK during the detailed scan: ${pk.toFixed(0)} MB`);
  check(!errors.length, `no page errors ${errors.join(' | ')}`);
} catch (e) { if (e !== 'done') { say('FAIL', e.message || e); ok = false; } }
sampling = false;
await browser.close(); srv.close(); models.close();
say(ok ? 'PASS' : 'FAIL');
process.exit(ok ? 0 : 1);
