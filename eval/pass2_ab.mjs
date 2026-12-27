// Pass 2 A/B in one browser: the committed page's worker (A, from git HEAD) and the working copy's worker (B), both loaded at once,
// take turns on blocks of the same photos (A 0-19, B 0-19, A 20-39, ...), so a GPU shared with other programs slows both alike.
//   node pass2_ab.mjs [folder=data/v2/folders/pass2] [block=20]
// Prints seconds per photo for each worker and whether every photo's boxes and crop fingerprints are bit-identical between them.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { launch } from './launch.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const folder = path.resolve(here, process.argv[2] || 'data/v2/folders/pass2'), BLOCK = +(process.argv[3] || 20);
const root = fs.mkdtempSync(path.join(os.tmpdir(), 'pass2ab-'));
fs.mkdirSync(path.join(root, 'old'));
execSync(`git archive HEAD web | tar -x -C ${path.join(root, 'old')}`, { cwd: path.join(here, '..') });
fs.symlinkSync(path.join(here, '../web'), path.join(root, 'new'));
fs.symlinkSync(folder, path.join(root, 'photos'));
const names = fs.readdirSync(folder).filter(f => /\.(jpe?g|png|webp)$/i.test(f)).sort();
fs.writeFileSync(path.join(root, 'ab.html'), `<!doctype html><meta charset="utf-8"><pre id="out">starting</pre><script type="module">
const names = ${JSON.stringify(names)}, BLOCK = ${BLOCK};
const mk = url => { const w = new Worker(url, { type: 'module' }), wait = new Map(); let ready;
  const up = new Promise((res, rej) => (ready = { res, rej }));
  w.onmessage = ({ data }) => { if (data.type === 'ready') ready.res(); else if (data.type === 'error') ready.rej(new Error(data.message)); else if (data.type === 'boxes') wait.get(data.id)?.(data); };
  w.postMessage({ type: 'load' }); return { w, wait, up }; };
let id = 0;
const run = async (W, files) => { const jobs = files.map(f => ({ id: ++id, file: f }));
  const got = Promise.all(jobs.map(j => new Promise(r => W.wait.set(j.id, r))));
  const t0 = performance.now(); W.w.postMessage({ type: 'detect', jobs }); const res = await got; return { res, ms: performance.now() - t0 }; };
const A = mk('/old/web/buildings/detect-worker.js'); await A.up;
const B = mk('/new/buildings/detect-worker.js'); await B.up;
const files = await Promise.all(names.map(async n => new File([await (await fetch('/photos/' + n)).blob()], n)));
const ms = { A: 0, B: 0 }, out = {}; let same = 0, sameBoxes = 0, n = 0, firstA = 0, firstB = 0;
for (let i = 0; i < files.length; i += BLOCK) {
  const part = files.slice(i, i + BLOCK);
  const order = (i / BLOCK) % 2 ? [['B', B], ['A', A]] : [['A', A], ['B', B]];
  const r = {};
  for (const [k, W] of order) { r[k] = await run(W, part); ms[k] += r[k].ms; if (i === 0) { if (k === 'A') firstA = r[k].ms; else firstB = r[k].ms; } }
  part.forEach((f, j) => { const a = r.A.res[j], b = r.B.res[j];
    const bs = JSON.stringify(a.boxes) === JSON.stringify(b.boxes), es = bs && a.embs.length === b.embs.length && a.embs.every((v, q) => Object.is(v, b.embs[q]));
    sameBoxes += bs; same += es; n++; });
  document.getElementById('out').textContent = i;
  window.__prog = { i, ms };
}
window.__res = { n, same, sameBoxes, ms, firstA, firstB };
</script>`);
process.env.WEBROOT = root;   // read by serve.mjs when it loads
const srv = await (await import('./serve.mjs')).startServer();
const browser = await launch();
try {
  const page = await browser.newPage();
  page.on('pageerror', e => console.log('  pageerror', e.message));
  page.on('console', m => { if (m.type() === 'error' && !/onnxruntime|W:onnx|404/.test(m.text())) console.log('  console:', m.text().slice(0, 200)); });
  await page.goto(`http://127.0.0.1:${srv.port}/ab.html`);
  for (;;) {
    const r = await page.evaluate(() => window.__res || null);
    if (r) {
      const per = k => (r.ms[k] / 1000 / r.n).toFixed(3);
      console.log(`${r.n} photos, blocks of ${BLOCK}, taking turns. A (git HEAD) ${per('A')} s per photo, B (working copy) ${per('B')} s per photo; B/A ${(r.ms.B / r.ms.A).toFixed(3)}`);
      console.log(`  first block (includes GPU warm-up): A ${(r.firstA / 1000).toFixed(1)} s, B ${(r.firstB / 1000).toFixed(1)} s`);
      console.log(`  bit-identical boxes on ${r.sameBoxes}/${r.n} photos; boxes and crop fingerprints both bit-identical on ${r.same}/${r.n}`);
      break;
    }
    const p = await page.evaluate(() => window.__prog || null);
    if (p) console.log('  progress', p.i, JSON.stringify(p.ms));
    await page.waitForTimeout(30000);
  }
} finally { await browser.close(); srv.close(); fs.rmSync(root, { recursive: true, force: true }); }
