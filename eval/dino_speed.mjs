// WebGPU time of the page's DINOv2-base (web/buildings/models/dinov2-b.w16.onnx) per batch of 224 px crops: node dino_speed.mjs <dir with index.html and m.onnx>
import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path'; import { launch } from './launch.mjs';
const dir = process.argv[2];
const srv = http.createServer((q, r) => { const f = path.join(dir, q.url === '/' ? 'index.html' : q.url.slice(1)); if (!fs.existsSync(f)) return r.writeHead(404).end(); r.writeHead(200, { 'content-type': f.endsWith('.html') ? 'text/html' : 'application/octet-stream' }); fs.createReadStream(f).pipe(r); });
await new Promise(r => srv.listen(0, '127.0.0.1', r));
const b = await launch(); const p = await b.newPage();
await p.goto(`http://127.0.0.1:${srv.address().port}/`);
await p.waitForFunction(() => window.__res, null, { timeout: 300000 });
console.log('ms per batch', JSON.stringify(await p.evaluate(() => window.__res)));
await b.close(); srv.close();
