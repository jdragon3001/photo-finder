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

// Decode, shrink and crop one photo. Returns the CHW float tensor data and a small JPEG for the results grid.
async function prepare(file, wantThumb) {
  let bmp = await createImageBitmap(file);
  const scale = SHORT / Math.min(bmp.width, bmp.height);
  const nw = Math.max(SHORT, Math.round(bmp.width * scale)), nh = Math.max(SHORT, Math.round(bmp.height * scale));
  const small = await createImageBitmap(bmp, { resizeWidth: nw, resizeHeight: nh, resizeQuality: 'high' });
  bmp.close();
  const c = new OffscreenCanvas(SIDE, SIDE), g = c.getContext('2d', { willReadFrequently: true });
  g.drawImage(small, -Math.floor((nw - SIDE) / 2), -Math.floor((nh - SIDE) / 2));
  const px = g.getImageData(0, 0, SIDE, SIDE).data;
  const data = new Float32Array(3 * SIDE * SIDE), plane = SIDE * SIDE;
  for (let i = 0; i < plane; i++) for (let ch = 0; ch < 3; ch++) data[ch * plane + i] = (px[i * 4 + ch] / 255 - MEAN[ch]) / STD[ch];
  let thumb = null;
  if (wantThumb) {
    const k = THUMB / Math.min(nw, nh);
    const t = new OffscreenCanvas(Math.round(nw * k), Math.round(nh * k));
    t.getContext('2d').drawImage(small, 0, 0, t.width, t.height);
    thumb = await t.convertToBlob({ type: 'image/jpeg', quality: 0.8 });
  }
  small.close();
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
