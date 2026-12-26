// Web Worker: turns photos into style fingerprints with DINOv2-base (Apache-2.0) on onnxruntime-web (WebGPU, WASM fallback).
// The same preprocessing as eval/embed.py (prep.js): shorter side to 256 (bicubic), centre crop 224, ImageNet mean and std.
import * as ort from 'https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist/ort.webgpu.min.mjs';
import { fetchModel, tensorFromRegion, SIDE, DIM } from './prep.js';

// During development the model is served from this folder. After the owner uploads it to Hugging Face this becomes a
// URL pinned to one commit, like the face models in ../faces.js.
const MODEL_URL = new URL('models/dinov2-b.w16.onnx', self.location.href).href;
const MODEL_BYTES = 173_354_293;  // for the progress bar
const BATCH = 8, THUMB = 192;

let session;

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
  const bmp = await createImageBitmap(file, { colorSpaceConversion: 'none' });
  const sw = bmp.width, sh = bmp.height;
  const full = new OffscreenCanvas(sw, sh), fg = full.getContext('2d', { willReadFrequently: true });
  fg.drawImage(bmp, 0, 0);
  const data = tensorFromRegion(fg.getImageData(0, 0, sw, sh).data, sw, sh, null, true);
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
