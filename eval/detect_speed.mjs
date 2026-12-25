// Browser speed of the building detectors (onnxruntime-web WebGPU in headed Chromium, model already loaded):
//   node detect_speed.mjs sam3-fp16 sam3-fp32 sam3-int4 owl-l owl-b gdino dino   -> one JSON line each (ms per photo; dino = DINOv2 crop cost)
//   node detect_speed.mjs run   -> SAM 3 fp16 on every street photo inside the page -> cache/detect/sam3-web.json (draw/grade it as model sam3-web)
// Serves eval/detect_web/ plus the SAM 3 ONNX files from the Hugging Face cache (/m/...) and one street photo (/photo.jpg).
import http from 'node:http';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './launch.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const snap = path.join(os.homedir(), '.cache/huggingface/hub/models--danilobukvic--sam3-text-onnx/snapshots');
const M = path.join(snap, fs.readdirSync(snap)[0]);
const snapW = path.join(os.homedir(), '.cache/huggingface/hub/models--wW-Ww--sam3-ONNX/snapshots');
const W = fs.existsSync(snapW) ? path.join(snapW, fs.readdirSync(snapW)[0]) : '';
const photo = fs.readFileSync(path.join(here, 'data/v2/street/photos.csv'), 'utf8').split('\n')[1].split(',').at(-1).trim();
const rows = fs.readFileSync(path.join(here, 'data/v2/street/photos.csv'), 'utf8').trim().split('\n').slice(1).map(l => [l.split(',')[0], l.split(',').at(-1).trim()]);
const srv = http.createServer((req, res) => {
  const p = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  if (p === '/list.json') { res.writeHead(200, { 'content-type': 'application/json' }).end(JSON.stringify(rows.map(r => r[0]))); return; }
  const file = p.startsWith('/m/') ? path.join(M, path.basename(p)) : p.startsWith('/b/') ? path.join(here, '../web/buildings/models', path.basename(p)) : p.startsWith('/img/') ? path.join(here, rows.find(r => r[0] === path.basename(p))[1]) : p.startsWith('/c/') ? path.join(here, 'cache/detect', path.basename(p)) : p.startsWith('/w/') ? path.join(W, path.basename(p)) : p === '/photo.jpg' ? path.join(here, photo) : path.join(here, 'detect_web', p === '/' ? 'index.html' : path.basename(p));
  if (!fs.existsSync(file)) { res.writeHead(404).end(); return; }
  res.writeHead(200, { 'content-type': file.endsWith('.html') ? 'text/html' : 'application/octet-stream', 'content-length': fs.statSync(file).size });
  fs.createReadStream(file).pipe(res);
});
await new Promise(r => srv.listen(0, '127.0.0.1', r));
const browser = await launch();
try {
  for (const m of process.argv.slice(2)) {
    const page = await browser.newPage();
    page.on('console', msg => { if (msg.type() === 'error') console.log('  console:', msg.text().slice(0, 200)); });
    await page.goto(`http://127.0.0.1:${srv.address().port}/${m === 'run' ? 'run.html' : '?m=' + m}`);
    await page.waitForFunction(() => window.__result, null, { timeout: 900000 });
    if (m === 'run') { const r = await page.evaluate(() => window.__result); fs.writeFileSync('cache/detect/sam3-web.json', JSON.stringify(r)); console.log(`sam3-web ${r._secs.toFixed(2)} s/photo in page`); continue; }
    console.log(JSON.stringify(await page.evaluate(() => window.__result)));
    await page.close();
  }
} finally { await browser.close(); srv.close(); }
