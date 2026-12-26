// Pass 2 in the real page (web/buildings): a folder of v2 photos plus one wide street photo that holds one building of the query's
// style. After pass 1 the street photo is ranked by its whole photo; after pass 2 it must be in the top 20. Also measures pass 2 time
// per photo and checks the page's building crops against the harness's (cache/pb/crops_*.npz via results/v2/pass2_ref.json).
//   node pass2.mjs            config: results/v2/pass2_ref.json (written by pb_eval.py pass2ref)
import fs from 'node:fs';
import path from 'node:path';
import { startServer } from './serve.mjs';
import { launch, openPage } from './launch.mjs';

const ref = JSON.parse(fs.readFileSync(process.env.REF || 'results/v2/pass2_ref.json', 'utf8'));
const srv = await startServer();
const base = `http://127.0.0.1:${srv.port}`;
const browser = await launch();
let ok = true;
try {
  const { ctx, page, errors } = await openPage(browser, base, { recordVideo: process.env.FILM ? { dir: 'results/v2/film', size: { width: 1280, height: 900 } } : undefined });
  page.on('console', m => { if (m.type() === 'error' && !/onnxruntime|W:onnx/.test(m.text())) console.log('  console:', m.text().slice(0, 300)); });
  await page.setInputFiles('[data-testid=example-input]', ref.examples.map(p => path.resolve(p)));
  await page.waitForFunction(n => window.__app.state().examples === n, ref.examples.length, { timeout: 60000 });
  await page.evaluate(() => { window.__lastScan = null; window.__pass2 = null; });
  await page.setInputFiles('[data-testid=folder-input]', path.resolve(ref.folder));
  await page.waitForFunction(() => window.__lastScan, null, { timeout: 900000, polling: 2000 }).catch(async e => { console.log('scan note:', await page.textContent('#scanNote'), '| pass2:', await page.textContent('#pass2Note'), '| loading:', await page.textContent('#loading')); throw e; });
  const rankOf = async () => (await page.evaluate(() => window.__app.state().order)).indexOf(ref.street) + 1;
  const r1 = await rankOf();
  console.log(`after pass 1 (whole photos): street photo ranked ${r1} of ${ref.n}`);
  page.on('crash', () => console.log('PAGE CRASHED'));
  for (let t0 = Date.now(); ; ) {
    const st = await page.evaluate(() => [window.__pass2, document.querySelector('#pass2Note')?.textContent]);
    if (st[0] && st[0].finished) break;
    if (Date.now() - t0 > 3 * 3600 * 1000) throw new Error('pass 2 did not finish');
    console.log('  pass 2 progress:', JSON.stringify(st[0]), '|', st[1]);
    await page.waitForTimeout(20000);
  }
  const p2 = await page.evaluate(() => window.__pass2);
  console.log(`pass 2: ${p2.total} photos in ${p2.secs.toFixed(0)} s = ${(p2.secs / p2.total).toFixed(2)} s per photo = ${(p2.secs / p2.total * 1000 / 60).toFixed(1)} min per 1,000 photos`);
  await page.waitForTimeout(1500);
  const r2 = await rankOf();
  console.log(`after pass 2 (per building): street photo ranked ${r2}`);
  if (!(r2 >= 1 && r2 <= 20)) { ok = false; console.log('FAIL: street photo not in the top 20'); }
  await page.screenshot({ path: 'results/v2/film/pass2-after.png' });
  // crop parity, box by box. SAM 3 in fp16 on WebGPU is not bit-for-bit repeatable between runs (a box edge can move a few percent),
  // so: matched boxes (IoU >= 0.9) must cover 95% of the harness's boxes, and where the page found the same box (IoU >= 0.98) the
  // crop fingerprint must match the harness's (cosine >= 0.98: same pixels, same preprocessing).
  const got = await page.evaluate(names => window.__app.crops(names), Object.keys(ref.crops));
  const pbox = await page.evaluate(names => window.__app.boxes(names), Object.keys(ref.crops));
  if (process.env.DUMP) { fs.writeFileSync(process.env.DUMP, JSON.stringify(pbox)); fs.writeFileSync(process.env.DUMP + '.crops.json', JSON.stringify(got)); }
  const iou = (a, b) => { const ix = Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])), iy = Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1])), i = ix * iy;
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i + 1e-9); };
  let nh = 0, nMatched = 0, nSame = 0, cmin = 1, moved = [];
  for (const [name, hv] of Object.entries(ref.crops)) {
    const pv = got[name] || [], pb = pbox[name] || [], hb = ref.boxes[name];
    hv.forEach((h, k) => {
      nh++;
      let bj = -1, bi = 0; pb.forEach((b, j) => { const v = iou(b, hb[k]); if (v > bi) { bi = v; bj = j; } });
      if (bi >= 0.9) nMatched++;
      if (bi >= 0.98) { nSame++; let d = 0; for (let i = 0; i < 768; i++) d += pv[bj][i] * h[i]; cmin = Math.min(cmin, d); }
      else moved.push(`${name} (IoU ${bi.toFixed(3)})`);
    });
  }
  console.log(`crop parity: ${nMatched}/${nh} harness buildings found by the page (IoU >= 0.9), ${nSame} with the same box (IoU >= 0.98); lowest cosine of those crops ${cmin.toFixed(4)}`);
  if (moved.length) console.log('  boxes that moved between runs:', moved.join(', '));
  if (nMatched < 0.95 * nh || cmin < 0.98) { ok = false; console.log('FAIL: crop parity'); }
  if (errors.length) { ok = false; console.log('page errors', errors); }
  await ctx.close();
} finally { await browser.close(); srv.close(); }
console.log(ok ? 'PASS' : 'FAIL');
process.exit(ok ? 0 : 1);
