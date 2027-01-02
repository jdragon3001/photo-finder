// Choosing the building meant in an example photo, in the real page, looked at by eye. A fresh browser agrees to the building finder
// (served from the local copy of the pinned files, so no 1.2 GB download), adds a city-square photo as the only example, waits for the
// outlines, chooses one building by clicking inside its outline, then searches a folder.
// Screenshots (pixel ratio 2, 1280 px and 390 px) go to results/v2/film/pick-*.png. Checks print ok/FAIL lines.
//   node pick_film.mjs [example photo] [building index] [folder]
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { execSync } from 'node:child_process';
import { startServer } from './serve.mjs';
import { launch, allowDownloads } from './launch.mjs';

const say = (...a) => process.stdout.write(a.join(' ') + '\n');
const FILM = 'results/v2/film', LOCAL = process.env.MODELS_DIR || path.resolve('../../../../web/buildings/models');
const EX = process.argv[2] || 'data/v2/wide/img/009db35fe02ef4.jpg', K = +(process.argv[3] || 0), FOLDER = process.argv[4] || 'data/v2/folders/pass2';
let ok = true;
// memory of this test browser's GPU process (macOS footprint: what it holds in memory, graphics buffers included), in MB
const gpuMB = () => { try { const pids = execSync(`pgrep -f 'ms-playwright.*--type=gpu-process'`, { encoding: 'utf8' }).trim().split('\n').filter(Boolean);
  return pids.map(pid => { const m = execSync(`footprint -p ${pid} 2>/dev/null | grep -i 'phys_footprint:' || true`, { encoding: 'utf8' }).match(/([\d.]+)\s*([KMG])B/);
    return m ? +m[1] * { K: 1 / 1024, M: 1, G: 1024 }[m[2]] : 0; }).reduce((a, b) => a + b, 0).toFixed(0); } catch { return '?'; } };
const check = (cond, what) => { say(`${cond ? 'ok  ' : 'FAIL'} ${what}`); if (!cond) ok = false; };
const models = http.createServer((req, res) => {
  const f = path.join(LOCAL, decodeURIComponent(new URL(req.url, 'http://x').pathname));
  if (!f.startsWith(LOCAL) || !fs.existsSync(f)) return res.writeHead(404).end();
  res.writeHead(200, { 'access-control-allow-origin': '*', 'content-length': fs.statSync(f).size });
  fs.createReadStream(f).pipe(res);
});
await new Promise(r => models.listen(0, '127.0.0.1', r));
const srv = await startServer();
const browser = await launch();
const shots = async (page, name, at) => {
  if (at) await page.getByTestId(at).scrollIntoViewIfNeeded();
  await page.screenshot({ path: `${FILM}/pick-${name}-desktop.png` });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(600);
  if (at) await page.getByTestId(at).evaluate(e => e.scrollIntoView({ block: 'start' }));
  await page.screenshot({ path: `${FILM}/pick-${name}-narrow.png` });
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.waitForTimeout(600);
};
try {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2 });
  await ctx.route(/huggingface\.co\/hubber3001\/find-buildings-models\/resolve\/[0-9a-f]+\/(.+)$/, (route, req) =>
    route.fulfill({ status: 302, headers: { location: `http://127.0.0.1:${models.address().port}/${req.url().match(/resolve\/[0-9a-f]+\/(.+)$/)[1]}`, 'access-control-allow-origin': '*' } }));
  const page = await ctx.newPage();
  allowDownloads(page);
  const errors = []; page.on('pageerror', e => errors.push(e.message));
  page.on('console', m => { if (m.type() === 'error' && !/onnxruntime|W:onnx/.test(m.text())) say('  console:', m.text().slice(0, 300)); });
  await page.goto(`http://127.0.0.1:${srv.port}/buildings/app.html`);
  await page.waitForFunction(() => document.getElementById('loading').dataset.state === 'ready', null, { timeout: 300000 });
  say(`graphics process memory before the example: ${gpuMB()} MB`);
  await page.setInputFiles('[data-testid=example-input]', [path.resolve(EX)]);
  await page.waitForFunction(() => window.__app.state().examples === 1, null, { timeout: 60000 });
  await page.waitForFunction(() => window.__app.state().outlining, null, { timeout: 120000 }).catch(() => {});
  const note = await page.textContent('[data-testid=pick-note]');
  say(`while the outlines are found: "${note}"`);
  const t0 = Date.now();
  await page.waitForFunction(() => window.__app.state().outlines[0], null, { timeout: 600000 });
  say(`outlines found ${((Date.now() - t0) / 1000).toFixed(1)} s after the note appeared (includes loading the finder from the cache)`);
  say(`graphics process memory with the outline worker loaded: ${gpuMB()} MB`);
  const t1 = Date.now();
  await page.setInputFiles('[data-testid=example-input]', [path.resolve(EX)]);   // the same photo again: the worker is warm now
  await page.waitForFunction(() => window.__app.state().outlines[1], null, { timeout: 600000 });
  say(`a second example outlined in ${((Date.now() - t1) / 1000).toFixed(1)} s with the worker loaded (includes its fingerprint)`);
  await page.locator('[data-testid=example-remove]').nth(1).click();
  await page.waitForTimeout(25000);
  say(`graphics process memory 25 s later, after the idle outline worker is closed: ${gpuMB()} MB`);
  const st = await page.evaluate(() => window.__app.state());
  check(st.outlines[0].n >= 1, `buildings found in the example: ${st.outlines[0].n}`);
  if (st.outlines[0].n >= 2) check(st.picker === 0, 'the chooser opened by itself for a photo with two or more buildings');
  else await page.locator('[data-testid=example] img').first().click();
  await page.waitForTimeout(800);
  say('chooser text:', await page.textContent('[data-testid=pick-text]'));
  const before = await page.evaluate(() => window.__app.examples()[0]);
  check(before.emb.every((v, i) => v === before.whole[i]), 'before choosing, the example fingerprint is the whole photo, bit for bit');
  await shots(page, '1-outlines', 'picker');
  // hover, then click inside the chosen building's outline, as a user would
  const pt = await page.evaluate(k => window.__app.pickPoint(k), K);
  await page.mouse.move(pt.x, pt.y); await page.waitForTimeout(300);
  await page.mouse.click(pt.x, pt.y);
  await page.waitForTimeout(800);
  const st2 = await page.evaluate(() => window.__app.state());
  check(JSON.stringify(st2.outlines[0].pick) === JSON.stringify([K]), `clicking inside building ${K} chose it (pick ${JSON.stringify(st2.outlines[0].pick)})`);
  say('chooser text:', await page.textContent('[data-testid=pick-text]'));
  say('tag:', await page.textContent('[data-testid=example-tag]'));
  const after = await page.evaluate(() => window.__app.examples()[0]);
  check(after.emb.some((v, i) => v !== after.whole[i]), 'after choosing, the example fingerprint is the chosen building');
  await shots(page, '2-chosen', 'picker');
  // search a folder with the chosen building
  await page.evaluate(() => { window.__lastScan = null; });
  await page.setInputFiles('[data-testid=folder-input]', path.resolve(FOLDER));
  await page.waitForFunction(() => window.__lastScan, null, { timeout: 900000, polling: 2000 });
  await page.waitForTimeout(1500);
  const top = (await page.evaluate(() => window.__app.state().order)).slice(0, 20);
  say('top 20 with the chosen building:', top.join(' '));
  await page.getByTestId('pick-done').click();
  await page.waitForTimeout(500);
  check(await page.getByTestId('picker').isHidden(), 'Done closes the chooser');
  await shots(page, '3-examples', 'examples');
  await shots(page, '4-results', 'count');
  // back to the whole photo: the fingerprint and the ranking are exactly the first ones again
  await page.locator('[data-testid=example] img').first().click();
  await page.waitForTimeout(500);
  await page.getByTestId('pick-whole').click();
  await page.waitForTimeout(800);
  const back = await page.evaluate(() => window.__app.examples()[0]);
  check(back.emb.every((v, i) => v === before.whole[i]), '"Use the whole photo" restores the whole-photo fingerprint, bit for bit');
  check(errors.length === 0, `no page errors ${errors.join(' | ')}`);
  await ctx.close();
} finally { await browser.close(); srv.close(); models.close(); }
say(ok ? 'PASS' : 'FAIL');
process.exit(ok ? 0 : 1);
