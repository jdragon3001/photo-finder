// SAM 3 detail boxes for a list of photos, several text prompts on one vision pass, in the browser on WebGPU (the page's path), resumable:
//   node detect_details.mjs <list.txt> <pages> <out.jsonl> <prompt,prompt,...>   (prompt slugs as details_text.py writes them)
// Appends one JSON line per photo to cache/detect/<out.jsonl>: {id, W, H, msv, msd: [ms per prompt], boxes: {prompt: [[x0,y0,x1,y1,s>=0.1]]}}.
// Photos already in that file are skipped, so a stopped run continues where it left off.
import http from 'node:http';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './launch.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const OUT = path.join(here, 'cache/detect', process.argv[4]);
const PROMPTS = process.argv[5];
const snapW = path.join(os.homedir(), '.cache/huggingface/hub/models--wW-Ww--sam3-ONNX/snapshots');
const W = path.join(snapW, fs.readdirSync(snapW)[0]);
const pages = +(process.argv[3] || 1);
const done = new Set(fs.existsSync(OUT) ? fs.readFileSync(OUT, 'utf8').split('\n').filter(Boolean).map(l => JSON.parse(l).id) : []);
const todo = [...new Set(fs.readFileSync(process.argv[2], 'utf8').split('\n').map(s => s.trim()).filter(Boolean))].filter(p => !done.has(p));
console.log(`${todo.length} photos to detect (${done.size} already done)`);
if (!todo.length) process.exit(0);
const shards = Array.from({ length: pages }, (_, k) => todo.filter((_, i) => i % pages === k));
const out = fs.createWriteStream(OUT, { flags: 'a' });
let got = 0, last = Date.now(); const t0 = Date.now();
const srv = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://x'), p = decodeURIComponent(u.pathname);
  if (p === '/list.json') return res.writeHead(200, { 'content-type': 'application/json' }).end(JSON.stringify(shards[+u.searchParams.get('shard')]));
  if (p === '/result') {
    let body = ''; req.on('data', c => body += c); req.on('end', () => {
      for (const r of JSON.parse(body)) out.write(JSON.stringify(r) + '\n');
      got += JSON.parse(body).length; last = Date.now();
      if (got % 200 < 8) console.log(`${got}/${todo.length} in ${((Date.now() - t0) / 1000).toFixed(0)} s (${((Date.now() - t0) / 1000 / got).toFixed(2)} s/photo)`);
      res.end('ok');
    }); return;
  }
  const file = p.startsWith('/img/') ? path.join(here, p.slice(5)) : p.startsWith('/c/') ? path.join(here, 'cache/detect', path.basename(p)) : p.startsWith('/w/') ? path.join(W, path.basename(p)) : path.join(here, 'detect_web', path.basename(p));
  if (!fs.existsSync(file)) return res.writeHead(404).end();
  res.writeHead(200, { 'content-type': file.endsWith('.html') ? 'text/html' : 'application/octet-stream', 'content-length': fs.statSync(file).size });
  fs.createReadStream(file).pipe(res);
});
await new Promise(r => srv.listen(0, '127.0.0.1', r));
const browser = await launch();
try {
  // watchdog: a page that sends nothing for 3 minutes has stalled (seen once on WebGPU): stop with exit code 3 so the queue restarts it
  const stall = new Promise((_, rej) => { const t = setInterval(() => { if (Date.now() - last > 180000) { clearInterval(t); rej(new Error('stalled')); } }, 10000); });
  await Promise.race([stall, Promise.all(shards.map(async (_, k) => {
    const page = await browser.newPage();
    page.on('console', m => { if (m.type() === 'error') console.log(`  [${k}]`, m.text().slice(0, 200)); });
    page.on('pageerror', e => console.log(`  [${k}] pageerror`, e.message));
    await page.goto(`http://127.0.0.1:${srv.address().port}/details.html?shard=${k}&prompts=${PROMPTS}`);
    await page.waitForFunction(() => window.__done, null, { timeout: 0, polling: 5000 });
  }))]);
} catch (e) { console.log('stopped:', e.message); process.exitCode = 3; } finally { await browser.close(); out.end(); srv.close(); }
if (process.exitCode === 3) process.exit(3);
console.log(`done: ${got} photos in ${((Date.now() - t0) / 1000).toFixed(0)} s`);
