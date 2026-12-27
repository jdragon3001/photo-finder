// The page's detail step against the harness, on the 150-photo sample (cache/details/details_page_ref.json from details_page_ref.py):
// the real page scans the folder, pass 2 finds each photo's detail boxes and fingerprints, and each photo's kept detail boxes must
// equal the harness's (same coordinates, score and prompt); the fingerprints of equal boxes must reach cosine >= 0.98.
//   node details_page.mjs
import fs from 'node:fs';
import path from 'node:path';
import { startServer } from './serve.mjs';
import { launch, openPage } from './launch.mjs';

const ref = JSON.parse(fs.readFileSync('cache/details/details_page_ref.json', 'utf8'));
const srv = await startServer();
const browser = await launch();
let ok = true;
try {
  const { ctx, page, errors } = await openPage(browser, `http://127.0.0.1:${srv.port}`);
  page.on('console', m => { if (m.type() === 'error' && !/onnxruntime|W:onnx/.test(m.text())) console.log('  console:', m.text().slice(0, 300)); });
  await page.evaluate(() => { window.__lastScan = null; window.__pass2 = null; });
  await page.setInputFiles('[data-testid=folder-input]', path.resolve(ref.folder));
  await page.waitForFunction(() => window.__lastScan, null, { timeout: 900000, polling: 2000 });
  await page.waitForFunction(() => window.__pass2?.finished, null, { timeout: 3 * 3600 * 1000, polling: 5000 });
  const p2 = await page.evaluate(() => window.__pass2);
  console.log(`pass 2: ${p2.total} photos in ${p2.secs.toFixed(0)} s = ${(p2.secs / p2.total).toFixed(2)} s per photo`);
  const names = Object.keys(ref.photos);
  const got = await page.evaluate(n => window.__app.details(n), names);
  let same = 0, nb = 0, nbp = 0, cmin = 1; const cos = [], diff = [];
  for (const n of names) {
    const h = ref.photos[n], g = got[n];
    if (!g) { diff.push(`${n}: no details`); continue; }
    nb += h.boxes.length; nbp += g.boxes.length;
    if (JSON.stringify(g.boxes) === JSON.stringify(h.boxes)) same++; else diff.push(`${n}: page ${JSON.stringify(g.boxes)} harness ${JSON.stringify(h.boxes)}`);
    if (g.W !== h.W || g.H !== h.H) diff.push(`${n}: size ${g.W}x${g.H} vs ${h.W}x${h.H}`);
    h.boxes.forEach((b, k) => { const j = g.boxes.findIndex(x => JSON.stringify(x) === JSON.stringify(b)); if (j < 0) return;
      let d = 0; for (let i = 0; i < 768; i++) d += g.embs[j][i] * h.embs[k][i]; cos.push(d); cmin = Math.min(cmin, d);
      if (d < 0.98) diff.push(`${n} (${h.W}x${h.H}): fingerprint cosine ${d.toFixed(4)} for box ${JSON.stringify(b)}`); });
  }
  cos.sort((a, b) => a - b);
  console.log(`detail boxes: ${same}/${names.length} photos identical to the harness (${nbp} page boxes, ${nb} harness boxes)`);
  console.log(`fingerprints of equal boxes: n=${cos.length}, lowest cosine ${cmin.toFixed(4)}, median ${cos[cos.length >> 1]?.toFixed(5)}, share >= 0.98 ${(cos.filter(c => c >= 0.98).length / cos.length).toFixed(3)}`);
  if (diff.length) console.log('differences:\n  ' + diff.slice(0, 20).join('\n  '));
  if (same !== names.length || cmin < 0.98) { ok = false; console.log('FAIL: detail parity'); }
  if (errors.length) { ok = false; console.log('page errors', errors); }
  if (process.env.DUMP) fs.writeFileSync(process.env.DUMP, JSON.stringify(got));
  await ctx.close();
} finally { await browser.close(); srv.close(); }
console.log(ok ? 'PASS' : 'FAIL');
process.exit(ok ? 0 : 1);
