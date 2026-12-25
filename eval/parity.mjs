// C5: the page gives the same answer as the Python harness.
//  (a) embeddings of 50 photos made in the browser vs the Python embeddings: cosine >= 0.995 for every photo
//  (b) for trials 0-2 of the first held-out style, in every shape A/B/C: the page's top 20 shares >= 19 photos with the harness top 20
import fs from 'node:fs';
import path from 'node:path';
import { startServer } from './serve.mjs';
import { launch, openPage } from './launch.mjs';

const ref = JSON.parse(fs.readFileSync((process.env.RES || 'results') + '/parity_ref.json', 'utf8'));
const srv = await startServer();
const base = `http://127.0.0.1:${srv.port}`;
const browser = await launch();
let failed = false;
try {
  const { ctx, page } = await openPage(browser, base);
  const provider = await page.evaluate(() => window.__app.state().provider);
  console.log(`model ${ref.model}, method ${ref.method}, execution provider ${provider}`);

  // (a) per-photo embedding parity
  const cos = [], names = [], regMin = [], clsCos = [];
  for (let i = 0; i < ref.photos.length; i += 10) {
    const part = ref.photos.slice(i, i + 10);
    const blobs = part.map(p => ({ name: path.basename(p.path), b64: fs.readFileSync(p.path).toString('base64') }));
    const embs = await page.evaluate(async bl => {
      const files = bl.map(b => { const bin = Uint8Array.from(atob(b.b64), c => c.charCodeAt(0)); return new File([bin], b.name, { type: b.name.endsWith('.png') ? 'image/png' : 'image/jpeg' }); });
      return await window.__app.embedFiles(files);
    }, blobs);
    embs.forEach((e, k) => {
      const r = part[k].emb;
      let d = 0, na = 0, nb = 0;
      for (let j = 0; j < r.length; j++) { d += e[j] * r[j]; na += e[j] * e[j]; nb += r[j] * r[j]; }
      cos.push(d / Math.sqrt(na * nb)); names.push(part[k].path);
      const per = []; for (let q = 0; q < r.length / 768; q++) { let a = 0, x = 0, y = 0; for (let j = q * 768; j < (q + 1) * 768; j++) { a += e[j] * r[j]; x += e[j] * e[j]; y += r[j] * r[j]; } per.push(a / Math.sqrt(x * y)); }
      regMin.push(Math.min(...per)); clsCos.push(per[0]);
    });
  }
  const minCos = Math.min(...cos), meanCos = cos.reduce((a, b) => a + b, 0) / cos.length;
  console.log(`embedding parity on ${cos.length} photos: min cosine ${minCos.toFixed(5)}, mean ${meanCos.toFixed(5)} (bar 0.995)`);
  console.log(`per region: whole-photo CLS min ${Math.min(...clsCos).toFixed(5)}; lowest single region ${Math.min(...regMin).toFixed(5)}`);
  console.log('lowest:', cos.map((c, i) => [c, names[i]]).sort((a, b) => a[0] - b[0]).slice(0, 3).map(([c, n]) => `${c.toFixed(5)} ${n}`).join(' | '));
  if (process.env.ONLY_EMB) { await ctx.close(); await browser.close(); srv.close(); process.exit(0); }
  if (!(cos.length === 50 && minCos >= 0.995)) { failed = true; console.log('FAIL: embedding parity'); }

  // (b) top-20 parity, scanning each trial's 3,000-photo folder once and ranking for each shape
  const trials = [...new Set(ref.trials.map(t => t.trial))];
  for (const tr of trials) {
    const entries = ref.trials.filter(t => t.trial === tr);
    await page.evaluate(() => { window.__lastScan = null; });
    await page.setInputFiles('[data-testid=folder-input]', path.resolve(entries[0].folder));
    await page.waitForFunction(() => window.__lastScan, null, { timeout: 900000 });
    for (const e of entries) {
      // fresh example set for each shape
      while (await page.getByTestId('example-remove').count()) await page.getByTestId('example-remove').first().click();
      await page.setInputFiles('[data-testid=example-input]', e.examples.map(p => path.resolve(p)));
      await page.waitForFunction(n => window.__app.state().examples === n, e.examples.length, { timeout: 60000 });
      await page.waitForFunction(() => document.querySelectorAll('[data-testid=result]').length >= 20, null, { timeout: 30000 });
      const order = await page.evaluate(() => window.__app.state().order.slice(0, 20));
      const shared = order.filter(n => e.top20.includes(n)).length;
      const right = order.filter(n => e.labels[n] === 1).length;
      console.log(`${e.style} trial ${e.trial} shape ${e.shape}: top 20 shares ${shared}/20 with the harness; ${right}/20 right by the labels`);
      if (shared < 19) { failed = true; console.log('FAIL: top-20 parity'); }
    }
  }
  await ctx.close();
} finally { await browser.close(); srv.close(); }
console.log(failed ? 'FAIL' : 'PASS');
process.exit(failed ? 1 : 0);
