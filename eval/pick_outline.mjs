// The page's own example-outline path (web/buildings/detect-worker.js, 'outline' message) over a list of photos, in the browser on WebGPU.
//   node pick_outline.mjs <list.txt> <out.jsonl> [fills=rect,gray,blur]
// One JSON line per photo: {id, W, H, ms, boxes, masks (base64 of the 288 x 288 0/1 grids), embs: {fill: base64 float32 n x 768}}.
// Resumable: photos already in out.jsonl are skipped. The model files are served from web/buildings/models/ (byte-identical to the
// pinned Hugging Face files) so no run downloads 1.2 GB.
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch } from './launch.mjs';

const say = (...a) => process.stdout.write(a.join(' ') + '\n');
const here = path.dirname(fileURLToPath(import.meta.url));
const WEB = path.resolve(here, '../web'), LOCAL = process.env.MODELS_DIR || path.resolve(here, '../../../../web/buildings/models');
const [list, OUT, fillArg] = process.argv.slice(2);
const fills = (fillArg || 'rect,gray,blur').split(',');
const done = new Set(fs.existsSync(OUT) ? fs.readFileSync(OUT, 'utf8').split('\n').filter(Boolean).map(l => JSON.parse(l).id) : []);
const todo = [...new Set(fs.readFileSync(list, 'utf8').split('\n').map(s => s.trim()).filter(Boolean))].filter(p => !done.has(p));
say(`${todo.length} photos to outline (${done.size} done), fills ${fills}`);
if (!todo.length) process.exit(0);
const out = fs.createWriteStream(OUT, { flags: 'a' });
const HARNESS = `<!doctype html><meta charset="utf-8"><pre id="o">start</pre><script type="module">
const ids = await (await fetch('/list.json')).json(), fills = ${JSON.stringify(fills)};
const w = new Worker('detect-worker.js', { type: 'module' });
const b64 = a => { const u = new Uint8Array(a.buffer, a.byteOffset, a.byteLength); let s = ''; for (let i = 0; i < u.length; i += 32768) s += String.fromCharCode(...u.subarray(i, i + 32768)); return btoa(s); };
let n = 0;
w.onmessage = async ({ data: r }) => {
  if (r.type !== 'outline') { if (r.type === 'error') document.getElementById('o').textContent = 'error ' + r.message; return; }
  const id = ids[r.id];
  const rec = r.failed ? { id, failed: true, message: r.message } : { id, W: r.W, H: r.H, ms: r.ms, boxes: r.boxes, masks: r.masks.map(b64), embs: Object.fromEntries(Object.entries(r.embs).map(([k, v]) => [k, b64(v)])) };
  await fetch('/result', { method: 'POST', body: JSON.stringify(rec) });
  if (++n === ids.length) window.__done = true;
};
for (let i = 0; i < ids.length; i += 4) {
  const files = await Promise.all(ids.slice(i, i + 4).map(async (p, k) => ({ id: i + k, file: new File([await (await fetch('/img/' + encodeURIComponent(p))).blob()], p.split('/').pop()) })));
  w.postMessage({ type: 'outline', jobs: files, fills });
}
</script>`;
let got = 0; const t0 = Date.now();
const srv = http.createServer((req, res) => {
  const u = new URL(req.url, 'http://x'), p = decodeURIComponent(u.pathname);
  if (p === '/list.json') return res.writeHead(200, { 'content-type': 'application/json' }).end(JSON.stringify(todo));
  if (p === '/buildings/harness.html') return res.writeHead(200, { 'content-type': 'text/html' }).end(HARNESS);
  if (p === '/result') { let body = ''; req.on('data', c => body += c); req.on('end', () => { out.write(body + '\n'); got++;
    if (got % 25 === 0 || got === todo.length) say(`${got}/${todo.length} in ${((Date.now() - t0) / 1000).toFixed(0)} s`); res.end('ok'); }); return; }
  const file = p.startsWith('/img/') ? path.resolve(process.cwd(), p.slice(5)) : p.startsWith('/models/') ? path.join(LOCAL, p.slice(8)) : path.join(WEB, p);
  if (!fs.existsSync(file)) return res.writeHead(404).end();
  res.writeHead(200, { 'access-control-allow-origin': '*', 'content-type': file.endsWith('.html') ? 'text/html' : file.endsWith('.js') ? 'text/javascript' : 'application/octet-stream' });
  fs.createReadStream(file).pipe(res);
});
await new Promise(r => srv.listen(0, '127.0.0.1', r));
const browser = await launch();
try {
  const ctx = await browser.newContext();
  // the pinned Hugging Face files, served from the local copy
  await ctx.route(/huggingface\.co\/hubber3001\/find-buildings-models\/resolve\/[0-9a-f]+\/(.+)$/, (route, req) => route.fulfill({ status: 302, headers: { location: `http://127.0.0.1:${srv.address().port}/models/${req.url().match(/resolve\/[0-9a-f]+\/(.+)$/)[1]}`, 'access-control-allow-origin': '*' } }));
  const page = await ctx.newPage();
  page.on('console', m => { if (m.type() === 'error' && !/onnxruntime|W:onnx/.test(m.text())) say('  console:', m.text().slice(0, 300)); });
  page.on('pageerror', e => say('  pageerror', e.message));
  await page.goto(`http://127.0.0.1:${srv.address().port}/buildings/harness.html`);
  await page.waitForFunction(() => window.__done, null, { timeout: 0, polling: 5000 });
} finally { await browser.close(); out.end(); srv.close(); }
say(`done: ${got} photos in ${((Date.now() - t0) / 1000).toFixed(0)} s`);
