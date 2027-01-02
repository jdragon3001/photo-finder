// Shared by the building finder walks. The models come from this Mac's copy through a small local server that answers Range requests
// and CORS as Hugging Face does, so a walk downloads nothing. A walk can make parts fail (control.fail) or hide the size header (control.hide).
import fs from 'node:fs'; import path from 'node:path'; import http from 'node:http';
export const MODELS = '/Users/jacc/Desktop/Personal/Projects/photo-finder/web/buildings/models';
export const DATA = '/Users/jacc/Desktop/Personal/Projects/photo-finder/eval/cache/match';
export const TUDOR = fs.readdirSync(DATA + '/tudor').filter(f => f.endsWith('.jpg')).sort().map(f => path.join(DATA, 'tudor', f));
export const STREET60 = DATA + '/street60';   // every 7th photo of street
export const STREET = DATA + '/street';
export const PART = 32 * 1024 * 1024;
// asked: [file, part or 'whole'] per request; fail(file, part) -> true makes that request drop; hide: answer parts without exposing their size
export const control = { asked: [], fail: () => false, hide: false };
let server;
function serve() {
  server ??= new Promise(res => {
    const s = http.createServer((req, out) => {
      const name = decodeURIComponent(new URL(req.url, 'http://x').pathname.slice(1)), f = path.join(MODELS, name);
      const cors = { 'access-control-allow-origin': '*', ...(control.hide ? {} : { 'access-control-expose-headers': '*' }) };
      if (req.method === 'OPTIONS') return out.writeHead(204, { ...cors, 'access-control-allow-headers': '*' }).end();
      if (!f.startsWith(MODELS) || !fs.existsSync(f)) return out.writeHead(404, cors).end();
      const size = fs.statSync(f).size, m = /bytes=(\d+)-(\d+)/.exec(req.headers.range || '');
      const part = m ? +m[1] / PART : 'whole';
      control.asked.push([name, part]);
      if (control.fail(name, part)) return req.socket.destroy();
      if (!m) { out.writeHead(200, { ...cors, 'content-length': size }); return fs.createReadStream(f).pipe(out); }
      const from = +m[1], to = Math.min(+m[2], size - 1);
      out.writeHead(206, { ...cors, 'content-length': to - from + 1, 'content-range': `bytes ${from}-${to}/${size}` });
      fs.createReadStream(f, { start: from, end: to }).pipe(out);
    });
    s.listen(0, '127.0.0.1', () => res(s.address().port));
  });
  return server;
}
export async function models(page) {
  const port = await serve();
  await page.context().route(/huggingface\.co\/hubber3001\/find-buildings-models\/resolve\/[0-9a-f]+\/(.+)$/, (route, req) =>
    route.fulfill({ status: 302, headers: { location: `http://127.0.0.1:${port}/${req.url().match(/resolve\/[0-9a-f]+\/(.+)$/)[1]}`, 'access-control-allow-origin': '*' } }));
}
export const ready = page => page.waitForFunction(() => document.getElementById('loading').dataset.state === 'ready', null, { timeout: 300000 });
