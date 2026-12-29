// "How closely each result looks like the examples", in the real page, looked at by eye. A fresh browser (style model served from the
// local copy of the pinned files) says "Not now" to the building finder, adds three photos looking up at the Tribune Tower, and searches
// the owner-like album of closeness.py (cache/closeness/tribune.json: the tower's other photos plus night streets, glass towers, people
// and street scenes, no other neo-Gothic building). Screenshots (pixel ratio 2, 1280 px and 390 px): results/v2/film/near-*.png.
//   node closeness_film.mjs
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { startServer } from './serve.mjs';
import { launch } from './launch.mjs';

const say = (...a) => process.stdout.write(a.join(' ') + '\n');
const FILM = 'results/v2/film', LOCAL = process.env.MODELS_DIR || path.resolve('../../../../web/buildings/models');
const T = JSON.parse(fs.readFileSync('cache/closeness/tribune.json', 'utf8'));
let ok = true;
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
  const go = () => page.evaluate(sel => document.querySelector(sel)?.scrollIntoView({ block: 'center' }), at);
  await go(); await page.waitForTimeout(400);
  await page.screenshot({ path: `${FILM}/near-${name}-desktop.png` });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(600); await go(); await page.waitForTimeout(400);
  await page.screenshot({ path: `${FILM}/near-${name}-narrow.png` });
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.waitForTimeout(600);
};
try {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2 });
  await ctx.route(/huggingface\.co\/hubber3001\/find-buildings-models\/resolve\/[0-9a-f]+\/(.+)$/, (route, req) =>
    route.fulfill({ status: 302, headers: { location: `http://127.0.0.1:${models.address().port}/${req.url().match(/resolve\/[0-9a-f]+\/(.+)$/)[1]}`, 'access-control-allow-origin': '*' } }));
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.goto(`http://127.0.0.1:${srv.port}/buildings/`);
  await page.waitForFunction(() => document.getElementById('loading').dataset.state === 'ready', null, { timeout: 300000 });
  await page.setInputFiles('[data-testid=example-input]', T.examples);
  await page.getByTestId('consent-later').click({ timeout: 10000 });
  await page.waitForFunction(n => window.__app.state().examples === n, T.examples.length, { timeout: 60000 });
  await page.evaluate(() => { window.__lastScan = null; });
  await page.setInputFiles('[data-testid=folder-input]', T.folder);
  await page.waitForFunction(() => window.__lastScan, null, { timeout: 900000, polling: 1000 });
  await page.waitForTimeout(1500);
  const tiles = await page.$$eval('[data-testid=result]', ts => ts.map(t => ({ near: +t.dataset.near, name: t.dataset.name })));
  const div = await page.$$eval('[data-testid=near-divider]', ds => ds.map(d => ({ text: d.textContent, before: d.nextElementSibling?.dataset.rank })));
  let last = -1, run = 0;   // app.js dividerAt
  for (let r = 0; r < tiles.length; r++) { if (tiles[r].near === 2) { last = r; run = 0; } else if (++run >= 5) break; }
  say(`labels of the first 40: ${tiles.slice(0, 40).map(t => t.near).join('')}  (2 very similar, 1 somewhat, 0 less)`);
  say(`divider: ${JSON.stringify(div)}`);
  check(tiles.length >= 20 && tiles.every(t => [0, 1, 2].includes(t.near)), `every shown result has a closeness label (${tiles.length} shown)`);
  const cols = await page.$eval('[data-testid=grid]', g => getComputedStyle(g).gridTemplateColumns.split(' ').length);
  const at = last + 1 === 0 ? 0 : Math.max(cols, Math.round((last + 1) / cols) * cols);
  check(div.length === 1 && +div[0].before === at + 1 && at % cols === 0, `one divider, at the row end (${cols} columns) nearest to the end of the very similar results (after ${last + 1})`);
  const rowsOk = await page.$eval('[data-testid=near-divider]', d => { const a = d.previousElementSibling?.getBoundingClientRect(), b = d.nextElementSibling?.getBoundingClientRect();
    return !!a && !!b && b.top > d.getBoundingClientRect().bottom - 1 && a.bottom < d.getBoundingClientRect().top + 1; });
  check(rowsOk, 'the rows above and below the divider are full rows (no tile beside it)');
  check(!errors.length, `no page errors ${errors.join(' | ')}`);
  await shots(page, '1-top', '[data-testid=result]');
  await shots(page, '2-divider', '[data-testid=near-divider]');
} catch (e) { say('FAIL', e.message); ok = false; }
await browser.close(); srv.close(); models.close();
say(ok ? 'PASS' : 'FAIL');
process.exit(ok ? 0 : 1);
