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
  // Labels and divider read from the shown page; checked once as searched and again after one yes and one no mark (the order changes)
  const look = async (when) => {
    const tiles = await page.$$eval('[data-testid=result]', ts => ts.map(t => ({ near: +t.dataset.near, rank: +t.dataset.rank,
      label: !!t.querySelector('[data-testid=closeness]') })));
    const div = await page.$$eval('[data-testid=near-divider]', ds => ds.map(d => ({ text: d.textContent, at: +d.dataset.at, before: +d.nextElementSibling?.dataset.rank })));
    const n = tiles.filter(t => t.near).length;
    say(`${when}: labels of the first 40: ${tiles.slice(0, 40).map(t => t.near).join('')}  (1 = Looks very similar); ${n} labelled; divider ${JSON.stringify(div)}`);
    check(tiles.length >= 20 && tiles.every((t, r) => t.rank === r + 1 && t.label === !!t.near), `${when}: tiles in rank order, label shown exactly where marked (${tiles.length} shown)`);
    check(tiles.every((t, r) => !t.near || r === 0 || tiles[r - 1].near), `${when}: the labelled results are the first ${n} of the ranking, never one below an unlabelled result`);
    const cols = await page.$eval('[data-testid=grid]', g => getComputedStyle(g).gridTemplateColumns.split(' ').length);
    const at = Math.ceil(n / cols) * cols;
    check(div.length === 1 && div[0].at === at && div[0].before === at + 1, `${when}: one divider, after the row (${cols} columns) holding the last labelled result (at ${at})`);
    check(!tiles.some(t => t.near && t.rank > div[0]?.at), `${when}: no "Looks very similar" label below the divider`);
    const rowsOk = await page.$eval('[data-testid=near-divider]', d => { const a = d.previousElementSibling?.getBoundingClientRect(), b = d.nextElementSibling?.getBoundingClientRect();
      return (!a || a.bottom < d.getBoundingClientRect().top + 1) && !!b && b.top > d.getBoundingClientRect().bottom - 1; });
    check(rowsOk, `${when}: the rows above and below the divider are full rows (no tile beside it)`);
    return tiles;
  };
  await look('as searched');
  await shots(page, '1-top', '[data-testid=result]');
  await shots(page, '2-divider', '[data-testid=near-divider]');
  // mark the 3rd result yes and the 1st no, then look again
  await page.locator('[data-testid=result]').nth(2).hover(); await page.locator('[data-testid=result]').nth(2).getByTestId('mark-yes').click();
  await page.waitForTimeout(800);
  await page.locator('[data-testid=result]').nth(0).hover(); await page.locator('[data-testid=result]').nth(0).getByTestId('mark-no').click();
  await page.waitForTimeout(1200);
  check(await page.evaluate(() => /marked 1 as yes and 1 as no/.test(document.getElementById('markInfo').textContent)), 'one yes and one no recorded');
  await look('after marking');
  check(!errors.length, `no page errors ${errors.join(' | ')}`);
} catch (e) { say('FAIL', e.message); ok = false; }
await browser.close(); srv.close(); models.close();
say(ok ? 'PASS' : 'FAIL');
process.exit(ok ? 0 : 1);
