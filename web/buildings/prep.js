// Shared by both workers: the shipped DINOv2 preprocessing (eval/embed.py: shorter side to 256 bicubic, centre crop 224, ImageNet
// mean and std), applied to the whole photo (pass 1) or to one building box (pass 2, eval/pb.py region() and tensor()).
export const SIDE = 224, SHORT = 256, DIM = 768;
export const BOX = { score: 0.3, area: 0.04, max: 12, mode: 'square' };   // the per-building rule chosen on dev data (eval/results/v2/per-building.md)
const MEAN = [0.485, 0.456, 0.406], STD = [0.229, 0.224, 0.225];
const CACHE = 'building-models-v1';

// Where both workers load the models from: public on Hugging Face, no sign-in, pinned to one commit (as the face models in ../faces.js)
// so a cached model always matches this code.
export const MODELS = 'https://huggingface.co/hubber3001/find-buildings-models/resolve/c901c5400e9f640e480bc4c8292374b35ed57e93/';
export const STYLE_FILE = 'dinov2-b.w16.onnx';
// The building finder's files (detect-worker.js): SAM 3 and the same DINOv2 for the crops, 1.2 GB together
export const DETECTOR_FILES = { vision: 'sam3/vision_fp16.onnx', visionData: 'sam3/vision_fp16.onnx.data', det: 'sam3/detector.onnx', detData: 'sam3/detector.onnx.data',
  text: 'sam3/text_building.f32', mask: 'sam3/mask_building.i64', dino: STYLE_FILE };

// True when every file is already in this browser's model cache. fetchModel stores a file only once its whole download has arrived
// (cache.put of the response), so a file found here is complete and loads without touching the network.
export async function cached(files) {
  if (!self.caches) return false;
  const cache = await caches.open(CACHE);
  return (await Promise.all(files.map(f => cache.match(MODELS + f)))).every(Boolean);
}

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
  // Joined in place, not through a Blob: Chrome may page a large Blob to disk and then fail to read it back ("The requested file could
  // not be read"), which stopped the building finder from loading in some visits. The bytes are the same.
  const out = new Uint8Array(chunks.reduce((n, c) => n + c.length, 0));
  let at = 0;
  for (const c of chunks) { out.set(c, at); at += c.length; }
  return out;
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
    // Pillow's fixed point (Resample.c normalize_coeffs_8bpc): each weight times 2^22, rounded away from zero
    out.push({ lo, w: Float64Array.from(w, v => v < 0 ? Math.trunc(-0.5 + v * FIX) : Math.trunc(0.5 + v * FIX)) });
  }
  return out;
}
// Pillow's 8-bit sum: start at half of 2^22, add pixel x integer weight, shift right 22 bits, clip to 0..255 (exact in doubles)
const FIX = 4194304, clip8 = v => v <= 0 ? 0 : v >= FIX * 256 ? 255 : Math.floor(v / FIX);
// RGBA bytes of a sub-rectangle (x0, y0, sw, sh) of a photo stride W -> RGB bytes dw x dh (horizontal pass rounded to 8 bits, then vertical, like PIL)
function resizeRGBA(src, W, x0, y0, sw, sh, dw, dh) {
  const wx = axisWeights(sw, dw), wy = axisWeights(sh, dh);
  const mid = new Uint8ClampedArray(dw * sh * 3);
  for (let y = 0; y < sh; y++) for (let x = 0; x < dw; x++) {
    const { lo, w } = wx[x]; let r = FIX / 2, g = FIX / 2, b = FIX / 2;
    for (let j = 0; j < w.length; j++) { const p = ((y0 + y) * W + x0 + lo + j) * 4; r += src[p] * w[j]; g += src[p + 1] * w[j]; b += src[p + 2] * w[j]; }
    const o = (y * dw + x) * 3; mid[o] = clip8(r); mid[o + 1] = clip8(g); mid[o + 2] = clip8(b);
  }
  const out = new Uint8ClampedArray(dw * dh * 3);
  for (let y = 0; y < dh; y++) { const { lo, w } = wy[y];
    for (let x = 0; x < dw; x++) { let r = FIX / 2, g = FIX / 2, b = FIX / 2;
      for (let j = 0; j < w.length; j++) { const p = ((lo + j) * dw + x) * 3; r += mid[p] * w[j]; g += mid[p + 1] * w[j]; b += mid[p + 2] * w[j]; }
      const o = (y * dw + x) * 3; out[o] = clip8(r); out[o + 1] = clip8(g); out[o + 2] = clip8(b); } }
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

// A building's outline from SAM 3: a 288 x 288 grid of 0/1 over the whole photo (the photo is stretched to a square for SAM 3, so the grid
// is stretched back the same way). True when pixel (x, y) of a photo W x H is inside: the four nearest grid cells, weighted by distance, are
// half or more inside. The page draws the outline with this and the example's fingerprint uses it, so both show the same shape.
export const MASK = 288;
export function inMask(m, x, y, W, H) {
  const u = Math.min(MASK - 1, Math.max(0, (x + 0.5) * MASK / W - 0.5)), v = Math.min(MASK - 1, Math.max(0, (y + 0.5) * MASK / H - 0.5));
  const u0 = Math.floor(u), v0 = Math.floor(v), u1 = Math.min(MASK - 1, u0 + 1), v1 = Math.min(MASK - 1, v0 + 1), a = u - u0, b = v - v0;
  return (m[v0 * MASK + u0] * (1 - a) + m[v0 * MASK + u1] * a) * (1 - b) + (m[v1 * MASK + u0] * (1 - a) + m[v1 * MASK + u1] * a) * b >= 0.5;
}
// An example's chosen building as the style model sees it: the same square around the box as every building crop in the folder, with
// everything outside the building's outline replaced. fill 'rect': nothing replaced (the folder's own crop); 'gray': the mean colour the
// model was trained around (it counts as zero after normalising); 'blur': a heavy blur of the same pixels. Returns the region's RGBA
// pixels with its size, ready for tensorFromRegion(..., true) and for showing the user what the search uses.
export const FILL_GRAY = [124, 116, 104];   // ImageNet mean, as bytes
export function maskedRegion(rgba, W, H, box, m, fill) {
  const [x0, y0, x1, y1] = region(box, W, H), sw = x1 - x0, sh = y1 - y0, out = new Uint8ClampedArray(sw * sh * 4);
  for (let y = 0; y < sh; y++) out.set(rgba.subarray(((y0 + y) * W + x0) * 4, ((y0 + y) * W + x1) * 4), y * sw * 4);
  if (fill === 'rect') return { px: out, sw, sh };
  const bg = fill === 'blur' ? blurred(out, sw, sh, Math.max(2, Math.round(Math.max(sw, sh) / 24))) : null;
  for (let y = 0; y < sh; y++) for (let x = 0; x < sw; x++) {
    if (inMask(m, x0 + x, y0 + y, W, H)) continue;
    const p = (y * sw + x) * 4;
    if (bg) { out[p] = bg[p]; out[p + 1] = bg[p + 1]; out[p + 2] = bg[p + 2]; } else { out[p] = FILL_GRAY[0]; out[p + 1] = FILL_GRAY[1]; out[p + 2] = FILL_GRAY[2]; }
  }
  return { px: out, sw, sh };
}
// Three box blurs of radius r in each direction (close to a Gaussian), on RGBA bytes
function blurred(src, w, h, r) {
  let a = Float32Array.from(src), b = new Float32Array(a.length);
  const pass = (n, m, at) => { for (let i = 0; i < m; i++) for (let c = 0; c < 3; c++) {
    let s = 0; const v = k => a[at(i, Math.min(n - 1, Math.max(0, k))) + c];
    for (let k = -r; k <= r; k++) s += v(k);
    for (let k = 0; k < n; k++) { b[at(i, k) + c] = s / (2 * r + 1); s += v(k + r + 1) - v(k - r); } } [a, b] = [b, a]; };
  for (let t = 0; t < 3; t++) { pass(w, h, (y, x) => (y * w + x) * 4); pass(h, w, (x, y) => (y * w + x) * 4); }
  return a;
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
