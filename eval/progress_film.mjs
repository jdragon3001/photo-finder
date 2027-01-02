// What the user sees while a folder is scanned: a real scan in the page (examples + a folder, both scans), the scan panel filmed and
// photographed at each step, and both rows read every second. At the end, every time-left the page showed is set against the time
// that was really left, and the number of times it went up is counted.
//   node progress_film.mjs [folder=data/v2/folders/pass2]
// Writes results/v2/film/progress-*.png and results/v2/film/progress-film.webm.
import fs from 'node:fs';
import path from 'node:path';
import { startServer } from './serve.mjs';
import { launch } from './launch.mjs';

const ref = JSON.parse(fs.readFileSync('results/v2/pass2_ref.json', 'utf8'));
const folder = process.argv[2] || ref.folder, FILM = 'results/v2/film';
const srv = await startServer();
const browser = await launch();
const log = [], shots = [];
try {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, recordVideo: { dir: FILM, size: { width: 1280, height: 900 } } });
  const page = await ctx.newPage();
  page.on('pageerror', e => console.log('  pageerror', e.message));
  await page.goto(`http://127.0.0.1:${srv.port}/buildings/app.html`);
  await page.waitForFunction(() => document.getElementById('loading').dataset.state === 'ready', null, { timeout: 180000 });
  await page.setInputFiles('[data-testid=example-input]', ref.examples.map(p => path.resolve(p)));
  await page.waitForFunction(n => window.__app.state().examples === n, ref.examples.length, { timeout: 60000 });
  await page.evaluate(() => document.getElementById('scans').scrollIntoView({ block: 'center' }));
  const t0 = Date.now();
  await page.setInputFiles('[data-testid=folder-input]', path.resolve(folder));
  const want = [   // [file, test on (quick, detailed) state lines]
    ['progress-1-quick-scan', (a) => /^Scanned/.test(a)],
    ['progress-2-hand-off', (a, b) => /^Finished/.test(a) && /Loading the building finder\. [0-9,]+ of/.test(b) && /to go/.test(b)],
    ['progress-3-setting-up', (a, b) => /^Setting up/.test(b)],
    ['progress-4-first-photos', (a, b) => /^Checked [1-8] of/.test(b)],
    ['progress-5-detailed-scan', (a, b, p) => p && p.done >= p.total / 2],
    ['progress-6-almost-done', (a, b, p) => p && p.done >= p.total - 3 && !p.finished],
    ['progress-7-finished', (a, b, p) => p && p.finished],
  ];
  const exShots = [['progress-0-example-details', ex => /^Looking for details/.test(ex)], ['progress-8-example-details-found', ex => /^Your examples/.test(ex)]];
  for (;;) {
    const s = await page.evaluate(() => ({ a: document.getElementById('scanNote').textContent, b: document.getElementById('pass2Note').textContent,
      help: document.getElementById('p2Help').textContent, ex: document.getElementById('exampleNote').textContent, w1: document.getElementById('scanBar').style.width, w2: document.getElementById('p2Bar').style.width, p: window.__pass2 }));
    s.t = (Date.now() - t0) / 1000;
    const last = log[log.length - 1];
    if (!last || last.a !== s.a || last.b !== s.b || last.help !== s.help || last.ex !== s.ex) log.push(s);
    for (const w of exShots) if (!shots.includes(w[0]) && w[1](s.ex)) { await page.locator('#s-examples').screenshot({ path: `${FILM}/${w[0]}.png` }); shots.push(w[0]); }
    for (const w of want) if (!shots.includes(w[0]) && w[1](s.a, s.b, s.p)) {
      await page.locator('#scans').screenshot({ path: `${FILM}/${w[0]}.png` }); shots.push(w[0]);
    }
    if (s.p?.finished) break;
    if (s.t > 3 * 3600) throw new Error('scan did not finish');
    await page.waitForTimeout(1000);
  }
  await page.waitForTimeout(2000);
  const video = page.video();
  await ctx.close();
  await video.saveAs(`${FILM}/progress-film.webm`); await video.delete();
} finally { await browser.close(); srv.close(); }
// the time-left the page showed vs the time that was left
const end = log[log.length - 1].t;
const secsOf = txt => { const m = txt.match(/(Less than a minute|About a minute|About (\d+) hours? (\d+) minutes?|About (\d+) (minute|second)s?) to go/);
  if (!m) return null; if (m[1] === 'Less than a minute') return 30; if (m[1] === 'About a minute') return 60;
  if (m[2]) return m[2] * 3600 + m[3] * 60; return m[4] * (m[5] === 'minute' ? 60 : 1); };
for (const [row, key] of [['quick scan', 'a'], ['detailed scan', 'b']]) {
  const rows = log.filter(s => /^(Scanned|Checked)/.test(s[key]) && secsOf(s[key]) !== null);
  const rowEnd = log.find(s => /^Finished/.test(s[key]))?.t ?? end;
  let ups = 0; rows.forEach((s, i) => { if (i && secsOf(s[key]) > secsOf(rows[i - 1][key])) ups++; });
  console.log(`${row}: ${rows.length} different time-left lines; went up ${ups} times; finished at ${rowEnd.toFixed(0)} s`);
  for (const s of rows) console.log(`  ${s.t.toFixed(0).padStart(5)} s  "${s[key]}"  shown ${secsOf(s[key])} s, really left ${(rowEnd - s.t).toFixed(0)} s`);
}
console.log('every state line in order:');
for (const s of log) console.log(`  ${s.t.toFixed(0).padStart(5)} s | ${s.a} | ${s.b} | ${s.help} | examples: ${s.ex}`);
console.log('screenshots:', shots.map(s => `${FILM}/${s}.png`).join(', '));
