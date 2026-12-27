// Pass 2 stage profile in the browser (detect_web/p2prof.html: the page's files and code path, one photo at a time).
//   node pass2_prof.mjs [folder=data/v2/folders/pass2] [page=p2prof.html] [out=cache/detect/p2prof.jsonl]
// Prints the median and mean of every stage in ms and whether the two detector calls gave identical numbers on every photo.
import http from 'node:http';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './launch.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const folder = process.argv[2] || 'data/v2/folders/pass2', pageName = process.argv[3] || 'p2prof.html';
const OUT = path.join(here, process.argv[4] || 'cache/detect/p2prof.jsonl');
const snapW = path.join(os.homedir(), '.cache/huggingface/hub/models--wW-Ww--sam3-ONNX/snapshots');
const W = path.join(snapW, fs.readdirSync(snapW)[0]);
const ids = fs.readdirSync(path.join(here, folder)).filter(f => /\.(jpe?g|png|webp)$/i.test(f)).sort().map(f => path.join(folder, f));
const rows = [];
let finish; const allIn = new Promise(r => (finish = r));
const srv = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://x'), p = decodeURIComponent(u.pathname);
  if (p === '/list.json') return res.writeHead(200, { 'content-type': 'application/json' }).end(JSON.stringify(ids));
  if (p === '/result') {
    let body = ''; req.on('data', c => body += c); req.on('end', () => { rows.push(...JSON.parse(body)); res.end('ok'); if (rows.length >= ids.length) finish(); }); return;
  }
  const file = p.startsWith('/img/') ? path.join(here, p.slice(5)) : p.startsWith('/c/') ? path.join(here, 'cache/detect', path.basename(p))
    : p.startsWith('/w/') ? path.join(W, path.basename(p)) : p.startsWith('/m/') ? path.join(here, 'models', path.basename(p))
    : p.startsWith('/p/') ? path.join(here, 'cache/prune', path.basename(p)) : p.startsWith('/web/') ? path.join(here, '..', p) : path.join(here, 'detect_web', path.basename(p));
  if (!fs.existsSync(file)) return res.writeHead(404).end();
  res.writeHead(200, { 'content-type': /\.html$/.test(file) ? 'text/html' : /\.m?js$/.test(file) ? 'text/javascript' : 'application/octet-stream', 'content-length': fs.statSync(file).size });
  fs.createReadStream(file).pipe(res);
});
await new Promise(r => srv.listen(0, '127.0.0.1', r));
const browser = await launch();
const t0 = Date.now();
try {
  const page = await browser.newPage();
  page.on('console', m => { if (m.type() === 'error' && !/onnxruntime|W:onnx/.test(m.text())) console.log('  console:', m.text().slice(0, 300)); });
  page.on('pageerror', e => { console.log('  pageerror', e.message, (e.stack || '').slice(0, 1500)); process.exit(4); });
  await page.goto(`http://127.0.0.1:${srv.address().port}/${pageName}${process.env.QS ? '?' + process.env.QS : ''}`);
  await page.waitForFunction(() => window.__done, null, { timeout: 0, polling: 2000 });
  await allIn;
} finally { await browser.close(); srv.close(); }
fs.writeFileSync(OUT, rows.map(r => JSON.stringify(r)).join('\n') + '\n');
const use = rows.slice(3);   // the first photos warm up the GPU kernels
const keys = [...new Set(use.flatMap(r => Object.keys(r.t)))];
const med = v => { const s = [...v].sort((a, b) => a - b); return s[Math.floor(s.length / 2)]; };
console.log(`${rows.length} photos in ${((Date.now() - t0) / 1000).toFixed(0)} s wall (model load included); stats over ${use.length} after warm-up`);
for (const k of keys) { const v = use.map(r => r.t[k]).filter(x => x !== undefined); console.log(`${k.padEnd(12)} n ${String(v.length).padStart(3)}  median ${med(v).toFixed(1).padStart(7)}  mean ${(v.reduce((a, b) => a + b, 0) / v.length).toFixed(1).padStart(7)} ms`); }
const per = use.map(r => Object.values(r.t).reduce((a, b) => a + b, 0));
console.log(`whole photo (sum of stages) median ${med(per).toFixed(0)} ms, mean ${(per.reduce((a, b) => a + b, 0) / per.length).toFixed(0)} ms; boxes per photo ${(use.reduce((a, r) => a + r.nb, 0) / use.length).toFixed(2)}`);
if ('ident' in rows[0]) console.log(`identical outputs on ${rows.filter(r => r.ident).length}/${rows.length} photos${'identF' in rows[0] ? `; identical features_72 on ${rows.filter(r => r.identF).length}` : ''}; largest logit difference ${Math.max(...rows.map(r => r.maxd ?? 0))}`);
