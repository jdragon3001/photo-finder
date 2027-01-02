// The percentage match on each result, in the real page, looked at by eye. Four Tudor house photos from Flickr (cache/match/tudor,
// credits.csv there; none from Wikimedia Commons) are the examples.
//   absent:  a folder of 450 street-level photos from nine cities (cache/match/street), with no Tudor house in it; the building finder is
//            agreed to, so the detailed scan runs and building and detail crops count, as in the owner's search
//   present: the same folder plus 16 other Tudor house photos (cache/match/street-tudor), quick scan only
// Checks: every result shows "N% match"; the numbers never rise down the list, also after a yes and a no mark. Screenshots (pixel
// ratio 2, 1280 px and 390 px): results/v2/film/match-*.png. Numbers: results/v2/match_film.json.
//   node match_film.mjs [absent|present]...
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { startServer } from './serve.mjs';
import { launch, allowDownloads } from './launch.mjs';

const say = (...a) => process.stdout.write(a.join(' ') + '\n');
const FILM = 'results/v2/film', LOCAL = process.env.MODELS_DIR || '/Users/jacc/Desktop/Personal/Projects/photo-finder/web/buildings/models';
const EX = ['cf1c9177', '88083d47', '5598865c', '52985a37'].map(n => path.resolve(`cache/match/tudor/${n}.jpg`));
const path_base = p => p.split('/').pop();
const list = d => fs.readdirSync(d).filter(f => /\.jpe?g$/i.test(f)).sort().map(f => path.resolve(d, f));
const RUNS = process.argv.slice(2).length ? process.argv.slice(2) : ['present', 'absent'];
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
const out = fs.existsSync('results/v2/match_film.json') ? JSON.parse(fs.readFileSync('results/v2/match_film.json', 'utf8')) : {};
const shots = async (page, name) => {
  const go = () => page.evaluate(() => { const r = document.querySelector('[data-testid=result]'); if (!r) return; r.scrollIntoView({ block: 'start' }); const h = document.querySelector('.toolbar'); window.scrollBy(0, -((h && getComputedStyle(h).position === 'sticky' ? h.getBoundingClientRect().height : 0) + 16)); });
  await go(); await page.waitForTimeout(500);
  await page.screenshot({ path: `${FILM}/match-${name}-desktop.png` });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(700); await go(); await page.waitForTimeout(500);
  await page.screenshot({ path: `${FILM}/match-${name}-narrow.png` });
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.waitForTimeout(600);
};
const look = async (page, when) => {
  const tiles = await page.$$eval('[data-testid=result]', ts => ts.map(t => ({ rank: +t.dataset.rank, name: t.dataset.name,
    pct: t.querySelector('[data-testid=match]') ? +t.querySelector('[data-testid=match]').dataset.pct : null,
    text: t.querySelector('[data-testid=match]')?.textContent, why: t.dataset.match || null, yes: t.classList.contains('yes') })));
  check(tiles.length >= 20 && tiles.every(t => t.pct !== null && t.text === `${t.pct}% match`), `${when}: every shown result says "N% match" (${tiles.length} shown)`);
  const unmarked = tiles.filter(t => !t.yes);   // a photo marked yes shows its own number
  check(unmarked.every((t, r) => r === 0 || t.pct <= unmarked[r - 1].pct), `${when}: the numbers never rise down the list (photos marked yes aside)`);
  say(`${when}: top 20 ${tiles.slice(0, 20).map(t => t.pct).join(' ')}`);
  return tiles;
};
try {
  for (const run of RUNS) {
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2 });
    await ctx.route(/huggingface\.co\/hubber3001\/find-buildings-models\/resolve\/[0-9a-f]+\/(.+)$/, (route, req) =>
      route.fulfill({ status: 302, headers: { location: `http://127.0.0.1:${models.address().port}/${req.url().match(/resolve\/[0-9a-f]+\/(.+)$/)[1]}`, 'access-control-allow-origin': '*' } }));
    const page = await ctx.newPage();
    const full = run === 'absent' || run === 'album';   // with the detailed scan
    if (full) allowDownloads(page);
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.goto(`http://127.0.0.1:${srv.port}/buildings/app.html`);
    await page.waitForFunction(() => document.getElementById('loading').dataset.state === 'ready', null, { timeout: 300000 });
    await page.setInputFiles('[data-testid=example-input]', EX);
    if (!full) await page.getByTestId('consent-later').click({ timeout: 20000 });
    await page.waitForFunction(n => window.__app.state().examples === n, EX.length, { timeout: 120000 });
    await page.evaluate(() => { window.__lastScan = null; window.__pass2 = null; });
    // album: a local folder given in ALBUM (numbers only, never screenshots: it may be the owner's own test album)
    const dir = run === 'album' ? process.env.ALBUM : path.resolve(run === 'absent' ? 'cache/match/street' : 'cache/match/street-tudor'), folder = run === 'album' ? [] : list(dir);
    await page.setInputFiles('[data-testid=folder-input]', dir);
    await page.waitForFunction(() => window.__lastScan, null, { timeout: 900000, polling: 1000 });
    if (full) await page.waitForFunction(() => window.__pass2?.finished, null, { timeout: 4 * 3600000, polling: 5000 });
    await page.evaluate(() => document.getElementById('picker') && (document.getElementById('picker').hidden = true));
    await page.waitForTimeout(1500);
    const tiles = await look(page, run);
    out[run] = { folder: folder.length, top20: tiles.slice(0, 20).map(t => ({ pct: t.pct, name: run === 'album' ? undefined : path.basename(t.name), why: t.why })),
      own: (await page.evaluate(() => window.__app.pct(40))).map(v => Math.round(v * 10) / 10) };
    if (run === 'present') {
      const tud = tiles.filter(t => path.basename(t.name).startsWith('tudor_'));
      say(`present: the 16 other Tudor photos shown: ${tud.map(t => `#${t.rank} ${t.pct}%`).join(', ')}`);
      out[run].tudor = tud.map(t => ({ rank: t.rank, pct: t.pct }));
    }
    if (run !== 'album') await shots(page, run);
    // a yes on the 3rd result and a no on the 1st: the order changes, the numbers still never rise
    await page.locator('[data-testid=result]').nth(2).hover(); await page.locator('[data-testid=result]').nth(2).getByTestId('mark-yes').click();
    await page.waitForTimeout(800);
    await page.locator('[data-testid=result]').nth(0).hover(); await page.locator('[data-testid=result]').nth(0).getByTestId('mark-no').click();
    await page.waitForTimeout(1200);
    const before = await look(page, `${run} after marking`);
    // a yes on a low result (the 30th): it moves up with its own low number, and the numbers of the others do not drop to it
    await page.locator('[data-testid=result]').nth(29).hover(); await page.locator('[data-testid=result]').nth(29).getByTestId('mark-yes').click();
    await page.waitForTimeout(1200);
    const after = await look(page, `${run} after a yes on the 30th`);
    const top = ts => ts.filter(t => !t.yes).slice(0, 10).map(t => t.pct);
    check(Math.min(...top(after)) >= Math.min(...top(before)) - 25 || Math.max(...top(before)) < 5, `${run}: a yes on a low result does not pull the top numbers down (top 10 before ${top(before).join(' ')}, after ${top(after).join(' ')})`);
    check(!errors.length, `${run}: no page errors ${errors.join(' | ')}`);
    if (run === 'absent' && !process.env.SKIP_BOXES) {   // the boxes drawn on street photos, for match_box.py: the same scanned folder searched with 15 dev example sets
      const sets = JSON.parse(fs.readFileSync('cache/match/box_examples.json', 'utf8'));
      out.streetBoxes = [];
      for (const st of sets) {
        await page.reload();
        await page.waitForFunction(() => document.getElementById('loading').dataset.state === 'ready', null, { timeout: 300000 });
        await page.waitForFunction(() => window.__app?.state().scan, null, { timeout: 120000 });
        await page.setInputFiles('[data-testid=example-input]', st.examples);
        await page.waitForFunction(n => window.__app.state().examples === n && window.__app.state().order.length > 0, st.examples.length, { timeout: 120000 });
        await page.waitForTimeout(1000);
        const why = await page.evaluate(() => window.__app.why(20));
        out.streetBoxes.push({ style: st.style, top20: why.map(w => ({ name: path_base(w.path), kind: w.kind, box: w.box || null, W: w.W, H: w.H })) });
        say(`street boxes for ${st.style}: ${why.filter(w => w.box).length} of 20 drawn`);
      }
    }
    await ctx.close();
  }
} catch (e) { say('FAIL', e.message); ok = false; }
fs.writeFileSync('results/v2/match_film.json', JSON.stringify(out, null, 1));
await browser.close(); srv.close(); models.close();
say(ok ? 'PASS' : 'FAIL');
process.exit(ok ? 0 : 1);
