// Web Worker: turns photos into style fingerprints with DINOv2-small (Apache-2.0) on onnxruntime-web (WebGPU, WASM fallback).
// The same preprocessing as eval/embed.py: shorter side to 256 (bicubic), centre crop 224, ImageNet mean and std.
import * as ort from 'https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist/ort.webgpu.min.mjs';

// During development the model is served from this folder. After the owner uploads it to Hugging Face this becomes a
// URL pinned to one commit, like the face models in ../faces.js.
const MODEL_URL = new URL('models/dinov2-s.fp16.onnx', self.location.href).href;
const MODEL_BYTES = 44_349_339;  // for the progress bar
const CACHE = 'building-models-v1';
const SIDE = 224, SHORT = 256, DIM = 384, BATCH = 8, THUMB = 192;
const MEAN = [0.485, 0.456, 0.406], STD = [0.229, 0.224, 0.225];

let session;

async function fetchModel(url, onBytes) {
  const cache = await caches.open(CACHE);
  let res = await cache.match(url);
  if (!res) {  // first visit only: after this the model loads from the browser's cache
    const net = await fetch(url);
    if (!net.ok) throw new Error(`Could not download ${url}`);
    const saving = cache.put(url, net.clone());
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

async function load() {
  let got = 0;
  const onBytes = n => { got += n; postMessage({ type: 'loading', progress: Math.min(1, got / MODEL_BYTES) }); };
  const gpu = !!(await navigator.gpu?.requestAdapter());
  if (!gpu) postMessage({ type: 'slow' });
  session = await ort.InferenceSession.create(await fetchModel(MODEL_URL, onBytes), { executionProviders: gpu ? ['webgpu', 'wasm'] : ['wasm'], graphOptimizationLevel: 'all' });
  postMessage({ type: 'ready', provider: gpu ? 'webgpu' : 'wasm' });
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
function resizeRGBA(src, sw, sh, dw, dh) {  // RGBA bytes -> RGB bytes (horizontal pass, rounded to 8 bits, then vertical pass, like PIL)
  const wx = axisWeights(sw, dw), wy = axisWeights(sh, dh);
  const mid = new Uint8ClampedArray(dw * sh * 3);
  for (let y = 0; y < sh; y++) for (let x = 0; x < dw; x++) {
    const { lo, w } = wx[x]; let r = 0, g = 0, b = 0;
    for (let j = 0; j < w.length; j++) { const p = (y * sw + lo + j) * 4; r += src[p] * w[j]; g += src[p + 1] * w[j]; b += src[p + 2] * w[j]; }
    const o = (y * dw + x) * 3; mid[o] = r + 0.5; mid[o + 1] = g + 0.5; mid[o + 2] = b + 0.5;
  }
  const out = new Uint8ClampedArray(dw * dh * 3);
  for (let y = 0; y < dh; y++) { const { lo, w } = wy[y];
    for (let x = 0; x < dw; x++) { let r = 0, g = 0, b = 0;
      for (let j = 0; j < w.length; j++) { const p = ((lo + j) * dw + x) * 3; r += mid[p] * w[j]; g += mid[p + 1] * w[j]; b += mid[p + 2] * w[j]; }
      const o = (y * dw + x) * 3; out[o] = r + 0.5; out[o + 1] = g + 0.5; out[o + 2] = b + 0.5; } }
  return out;
}

// Decode, shrink and crop one photo. Returns the CHW float tensor data and a small JPEG for the results grid.
async function prepare(file, wantThumb) {
  const bmp = await createImageBitmap(file, { colorSpaceConversion: 'none' });
  const sw = bmp.width, sh = bmp.height;
  const full = new OffscreenCanvas(sw, sh), fg = full.getContext('2d', { willReadFrequently: true });
  fg.drawImage(bmp, 0, 0);
  const scale = SHORT / Math.min(sw, sh);
  const nw = Math.max(SHORT, Math.round(sw * scale)), nh = Math.max(SHORT, Math.round(sh * scale));
  const rgb = resizeRGBA(fg.getImageData(0, 0, sw, sh).data, sw, sh, nw, nh);
  const l = Math.floor((nw - SIDE) / 2), t = Math.floor((nh - SIDE) / 2);
  const data = new Float32Array(3 * SIDE * SIDE), plane = SIDE * SIDE;
  for (let y = 0; y < SIDE; y++) for (let x = 0; x < SIDE; x++) {
    const p = ((t + y) * nw + l + x) * 3, i = y * SIDE + x;
    for (let ch = 0; ch < 3; ch++) data[ch * plane + i] = (rgb[p + ch] / 255 - MEAN[ch]) / STD[ch];
  }
  let thumb = null;
  if (wantThumb) {
    const k = THUMB / Math.min(sw, sh);
    const tc = new OffscreenCanvas(Math.round(sw * k), Math.round(sh * k));
    tc.getContext('2d').drawImage(bmp, 0, 0, tc.width, tc.height);
    thumb = await tc.convertToBlob({ type: 'image/jpeg', quality: 0.8 });
  }
  bmp.close();
  return { data, thumb };
}

async function infer(batch) {
  const x = new Float32Array(batch.length * 3 * SIDE * SIDE);
  batch.forEach((b, i) => x.set(b.data, i * 3 * SIDE * SIDE));
  const out = await session.run({ pixels: new ort.Tensor('float32', x, [batch.length, 3, SIDE, SIDE]) });
  const e = out.embedding.data;
  return batch.map((_, i) => {
    const v = Float32Array.from(e.subarray(i * DIM, (i + 1) * DIM));
    let n = 0; for (const a of v) n += a * a;
    n = Math.sqrt(n) || 1;
    for (let j = 0; j < DIM; j++) v[j] /= n;
    return v;
  });
}

// Process a list of {id, file} in groups: decode the next group while the model runs on the current one, post each result.
const GROUP = 32;
async function embedAll(jobs, wantThumb) {
  const prepGroup = i => Promise.all(jobs.slice(i, i + GROUP).map(j =>
    prepare(j.file, wantThumb).then(p => ({ id: j.id, ...p })).catch(() => { postMessage({ type: 'fail', id: j.id }); return null; })));
  let nextGroup = prepGroup(0);
  for (let i = 0; i < jobs.length; i += GROUP) {
    const cur = (await nextGroup).filter(Boolean);
    nextGroup = prepGroup(i + GROUP);
    for (let k = 0; k < cur.length; k += BATCH) {
      const batch = cur.slice(k, k + BATCH);
      const embs = await infer(batch);
      batch.forEach((b, j) => postMessage({ type: 'result', id: b.id, emb: embs[j], thumb: b.thumb }, [embs[j].buffer]));
    }
  }
}

onmessage = async ({ data }) => {
  try {
    if (data.type === 'load') await load();
    else if (data.type === 'embed') { await embedAll(data.jobs, data.thumb); postMessage({ type: 'chunkdone', chunk: data.chunk }); }
  } catch (e) { postMessage({ type: 'error', message: String(e?.message || e) }); }
};
