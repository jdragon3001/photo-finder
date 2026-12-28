// C8: scanning a folder is quick enough. 1,000 eval photos read, decoded and embedded in the page, model already cached.
import fs from 'node:fs';
import { startServer } from './serve.mjs';
import { launch, openPage } from './launch.mjs';

const BAR = 60;
const dir = process.env.RES === 'results/v2' ? 'data/v2/folders/speed-1000' : 'data/folders/speed-1000';
if (!fs.existsSync(dir)) { console.error('missing ' + dir + ' (run uv run materialise.py)'); process.exit(2); }
const srv = await startServer();
const base = `http://127.0.0.1:${srv.port}`;
const browser = await launch();
try {
  // visit 1 caches the model; visit 2 in the same browser context loads it from the cache
  const { ctx, page } = await openPage(browser, base);
  await page.reload();
  await page.waitForFunction(() => document.getElementById('loading').dataset.state === 'ready', null, { timeout: 180000 });
  const provider = await page.evaluate(() => window.__app.state().provider);
  const t0 = Date.now();
  await page.setInputFiles('#folderInput', dir);
  await page.waitForFunction(() => window.__lastScan, null, { timeout: 600000 });
  const wall = (Date.now() - t0) / 1000;
  const r = await page.evaluate(() => window.__lastScan);
  const n = await page.getAttribute('#scanInfo', 'data-count');
  console.log(`provider ${provider}; photos in folder ${n}; embedded ${r.scanned}; scan time inside page ${r.secs.toFixed(1)} s; wall clock including reading the folder ${wall.toFixed(1)} s`);
  const pass = provider === 'webgpu' && Number(n) === 1000 && r.scanned === 1000 && wall <= BAR;
  console.log(pass ? `PASS: 1,000 photos in ${wall.toFixed(1)} s (bar ${BAR} s)` : `FAIL (bar ${BAR} s, 1,000 photos, WebGPU)`);
  await ctx.close();
  process.exitCode = pass ? 0 : 1;
} finally { await browser.close(); srv.close(); }
