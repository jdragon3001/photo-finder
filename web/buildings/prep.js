// Shared by both workers: the shipped DINOv2 preprocessing (eval/embed.py: shorter side to 256 bicubic, centre crop 224, ImageNet
// mean and std), applied to the whole photo (pass 1) or to one building box (pass 2, eval/pb.py region() and tensor()).
export const SIDE = 224, SHORT = 256, DIM = 768;
export const BOX = { score: 0.3, area: 0.04, max: 12, mode: 'square' };   // the per-building rule chosen on dev data (eval/results/v2/per-building.md)
const MEAN = [0.485, 0.456, 0.406], STD = [0.229, 0.224, 0.225];
const CACHE = 'building-models-v1';

// Where both workers load the models from: public on Hugging Face, no sign-in, pinned to one commit (as the face models in ../faces.js)
// so a cached model always matches this code.
export const MODELS = 'https://huggingface.co/hubber3001/find-buildings-models/resolve/c901c5400e9f640e480bc4c8292374b35ed57e93/';

export async function fetchModel(url, onBytes) {
  const cache = await caches.open(CACHE);
  let res = await cache.match(url);
  if (!res) {  // first visit only: after this the model loads from the browser's cache
    const net = await fetch(url);
    if (!net.ok) throw new Error(`Could not download ${url}`);
    const saving = cache.put(url, net.clone()).catch(() => {});  // a full disk or a small quota only costs a re-download next visit
    const bytes = await readAll(net, onBytes);
    await saving;
    return bytes;
  }
  return readAll(res, onBytes);
}

async function readAll(res, onBytes) {
  const reader = res.body.getReader(), chunks = [];
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
    onBytes(value.length);
  }
  return new Uint8Array(await new Blob(chunks).arrayBuffer());
}

// PIL-style bicubic resize of one axis (Keys kernel a=-0.5, support scaled when shrinking), the same arithmetic as eval/embed.py.
function axisWeights(inSize, outSize) {
  const scale = inSize / outSize, fs = Math.max(scale, 1), support = 2 * fs, ss = 1 / fs;
  const cubic = x => { x = Math.abs(x); return x < 1 ? ((1.5 * x - 2.5) * x) * x + 1 : x < 2 ? ((((x - 5) * x + 8) * x) - 4) * -0.5 : 0; };
  const out = [];
  for (let x = 0; x < outSize; x++) {
    const center = (x + 0.5) * scale;
    const lo = Math.max(0, Math.trunc(center - support + 0.5)), hi = Math.min(inSize, Math.trunc(center + support + 0.5));
    const w = new Float64Array(hi - lo); let sum = 0;
    for (let j = 0; j < w.length; j++) { w[j] = cubic((j + lo - center + 0.5) * ss); sum += w[j]; }
    for (let j = 0; j < w.length; j++) w[j] /= sum || 1;
    out.push({ lo, w });
  }
  return out;
}
// RGBA bytes of a sub-rectangle (x0, y0, sw, sh) of a photo stride W -> RGB bytes dw x dh (horizontal pass rounded to 8 bits, then vertical, like PIL)
function resizeRGBA(src, W, x0, y0, sw, sh, dw, dh) {
  const wx = axisWeights(sw, dw), wy = axisWeights(sh, dh);
  const mid = new Uint8ClampedArray(dw * sh * 3);
  for (let y = 0; y < sh; y++) for (let x = 0; x < dw; x++) {
    const { lo, w } = wx[x]; let r = 0, g = 0, b = 0;
    for (let j = 0; j < w.length; j++) { const p = ((y0 + y) * W + x0 + lo + j) * 4; r += src[p] * w[j]; g += src[p + 1] * w[j]; b += src[p + 2] * w[j]; }
    const o = (y * dw + x) * 3; mid[o] = r + 0.5; mid[o + 1] = g + 0.5; mid[o + 2] = b + 0.5;
  }
  const out = new Uint8ClampedArray(dw * dh * 3);
  for (let y = 0; y < dh; y++) { const { lo, w } = wy[y];
    for (let x = 0; x < dw; x++) { let r = 0, g = 0, b = 0;
      for (let j = 0; j < w.length; j++) { const p = ((lo + j) * dw + x) * 3; r += mid[p] * w[j]; g += mid[p + 1] * w[j]; b += mid[p + 2] * w[j]; }
      const o = (y * dw + x) * 3; out[o] = r + 0.5; out[o + 1] = g + 0.5; out[o + 2] = b + 0.5; } }
  return out;
}

// eval/pb.py region(): the pixels of a box (mode "square" grows it to a square around its centre, clipped to the photo)
export function region(b, W, H, mode = BOX.mode) {
  let [x0, y0, x1, y1] = b;
  if (mode === 'square') {
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, s = Math.max(x1 - x0, y1 - y0);
    x0 = cx - s / 2; x1 = cx + s / 2; y0 = cy - s / 2; y1 = cy + s / 2;
    const dx = Math.max(0, -x0) - Math.max(0, x1 - W), dy = Math.max(0, -y0) - Math.max(0, y1 - H);
    x0 = Math.max(0, x0 + dx); x1 = Math.min(W, x1 + dx); y0 = Math.max(0, y0 + dy); y1 = Math.min(H, y1 + dy);
  }
  // Python's round (half to even): a one-pixel shift of a crop edge moves its fingerprint by up to 0.03 cosine
  const rnd = v => { const f = Math.floor(v), d = v - f; return d > 0.5 || (d === 0.5 && f % 2) ? f + 1 : f; };
  const rx0 = rnd(Math.max(0, x0)), ry0 = rnd(Math.max(0, y0));
  return [rx0, ry0, Math.max(rnd(Math.min(W, x1)), rx0 + 1), Math.max(rnd(Math.min(H, y1)), ry0 + 1)];
}

// CHW float tensor of a region [x0, y0, x1, y1] of an RGBA photo W x H
export function tensorFromRegion(rgba, W, H, box, whole = false) {
  const [x0, y0, x1, y1] = whole ? [0, 0, W, H] : region(box, W, H);
  const sw = x1 - x0, sh = y1 - y0;
  const scale = SHORT / Math.min(sw, sh);
  const nw = Math.max(SHORT, Math.round(sw * scale)), nh = Math.max(SHORT, Math.round(sh * scale));
  const rgb = resizeRGBA(rgba, W, x0, y0, sw, sh, nw, nh);
  const l = Math.floor((nw - SIDE) / 2), t = Math.floor((nh - SIDE) / 2);
  const data = new Float32Array(3 * SIDE * SIDE), plane = SIDE * SIDE;
  for (let y = 0; y < SIDE; y++) for (let x = 0; x < SIDE; x++) {
    const p = ((t + y) * nw + l + x) * 3, i = y * SIDE + x;
    for (let ch = 0; ch < 3; ch++) data[ch * plane + i] = (rgb[p + ch] / 255 - MEAN[ch]) / STD[ch];
  }
  return data;
}
