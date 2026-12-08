// Web Worker: finds faces in a photo and turns each into a face fingerprint.
// Detector: RetinaFace-R34 (MIT). Recognizer: TFace IR-50 (Apache-2.0). Both run on the GPU via WebGPU.
import * as ort from 'https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist/ort.webgpu.min.mjs';

// Public on Hugging Face, no sign-in. Pinned to one commit so a cached model always matches this code.
const HF = 'https://huggingface.co/hubber3001/find-me-face-models/resolve/98931f7c46fdf29ef90abe22e627620cc1e30340/';
const MODELS = { detector: HF + 'retinaface_r34.fp16.onnx', recognizer: HF + 'tface_ir50.fp16.onnx' };
const CACHE = 'models-v1';
const DET_SIDE = 1024;          // photos are shrunk to this for finding faces, as the desktop app did
const CONF = 0.6, NMS_IOU = 0.4;
// Where the eyes, nose and mouth corners sit in a standard 112x112 face crop.
const TEMPLATE = [[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [41.5493, 92.3655], [70.7299, 92.2041]];

let detector, recognizer;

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
  const total = 131_525_782;  // approximate size of both models, for the progress bar
  let got = 0;
  const onBytes = n => { got += n; postMessage({ type: 'loading', progress: Math.min(1, got / total) }); };
  const opts = { executionProviders: ['webgpu', 'wasm'], graphOptimizationLevel: 'all' };
  if (!(await navigator.gpu?.requestAdapter())) postMessage({ type: 'slow' });
  detector = await ort.InferenceSession.create(await fetchModel(MODELS.detector, onBytes), opts);
  recognizer = await ort.InferenceSession.create(await fetchModel(MODELS.recognizer, onBytes), opts);
  postMessage({ type: 'ready' });
}

// ---------- detection ----------
const priorCache = new Map();
function priors(h, w) {
  const key = `${h}x${w}`;
  if (!priorCache.has(key)) {
    const out = [];
    for (const [step, sizes] of [[8, [16, 32]], [16, [64, 128]], [32, [256, 512]]]) {
      const fh = Math.ceil(h / step), fw = Math.ceil(w / step);
      for (let i = 0; i < fh; i++) for (let j = 0; j < fw; j++) for (const s of sizes)
        out.push((j + 0.5) * step / w, (i + 0.5) * step / h, s / w, s / h);
    }
    priorCache.set(key, new Float32Array(out));
  }
  return priorCache.get(key);
}

function iou(a, b) {
  const w = Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0]));
  const h = Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));
  const inter = w * h;
  return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter);
}

async function detect(bitmap) {
  const scale = Math.min(1, DET_SIDE / Math.max(bitmap.width, bitmap.height));
  const w = Math.round(bitmap.width * scale), h = Math.round(bitmap.height * scale);
  // Pad to a multiple of 32 so most photos share one input shape and the GPU reuses its work.
  const W = Math.ceil(w / 32) * 32, H = Math.ceil(h / 32) * 32;
  const canvas = new OffscreenCanvas(W, H);
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  ctx.imageSmoothingQuality = 'high';  // smooth shrinking, so small faces stay recognisable
  ctx.drawImage(bitmap, 0, 0, w, h);
  const px = ctx.getImageData(0, 0, W, H).data;
  const n = W * H, input = new Float32Array(3 * n);
  for (let i = 0; i < n; i++) {  // BGR, mean-subtracted, as the detector was trained
    input[i] = px[i * 4 + 2] - 104;
    input[n + i] = px[i * 4 + 1] - 117;
    input[2 * n + i] = px[i * 4] - 123;
  }
  const out = await detector.run({ input: new ort.Tensor('float32', input, [1, 3, H, W]) });
  const loc = out.loc.data, conf = out.conf.data, lm = out.landmarks.data, p = priors(H, W);
  const found = [];
  for (let a = 0; a < conf.length / 2; a++) {
    const score = conf[a * 2 + 1];
    if (score < CONF) continue;
    const [px0, py0, pw, ph] = [p[a * 4], p[a * 4 + 1], p[a * 4 + 2], p[a * 4 + 3]];
    const cx = px0 + loc[a * 4] * 0.1 * pw, cy = py0 + loc[a * 4 + 1] * 0.1 * ph;
    const bw = pw * Math.exp(loc[a * 4 + 2] * 0.2), bh = ph * Math.exp(loc[a * 4 + 3] * 0.2);
    const k = 1 / scale;
    const box = [(cx - bw / 2) * W * k, (cy - bh / 2) * H * k, (cx + bw / 2) * W * k, (cy + bh / 2) * H * k];
    const marks = [];
    for (let m = 0; m < 5; m++)
      marks.push([(px0 + lm[a * 10 + m * 2] * 0.1 * pw) * W * k, (py0 + lm[a * 10 + m * 2 + 1] * 0.1 * ph) * H * k]);
    found.push({ score, box, marks });
  }
  found.sort((x, y) => y.score - x.score);
  const kept = [];
  for (const f of found) if (kept.every(k => iou(k.box, f.box) <= NMS_IOU)) kept.push(f);
  return kept;
}

// ---------- recognition ----------
// Least-squares rotation + scale + shift that moves the face's landmarks onto the template.
function alignTransform(marks) {
  const mean = pts => pts.reduce((s, q) => [s[0] + q[0] / 5, s[1] + q[1] / 5], [0, 0]);
  const [sx, sy] = mean(marks), [dx, dy] = mean(TEMPLATE);
  let num1 = 0, num2 = 0, den = 0;
  for (let i = 0; i < 5; i++) {
    const ax = marks[i][0] - sx, ay = marks[i][1] - sy, bx = TEMPLATE[i][0] - dx, by = TEMPLATE[i][1] - dy;
    num1 += ax * bx + ay * by;
    num2 += ax * by - ay * bx;
    den += ax * ax + ay * ay;
  }
  const a = num1 / den, b = num2 / den;
  return [a, b, -b, a, dx - (a * sx - b * sy), dy - (b * sx + a * sy)];
}

const crop = new OffscreenCanvas(112, 112);
const cropCtx = crop.getContext('2d', { willReadFrequently: true });
cropCtx.imageSmoothingQuality = 'high';

async function embed(source, faces) {
  if (!faces.length) return [];
  const per = 3 * 112 * 112, input = new Float32Array(faces.length * per);
  faces.forEach((f, i) => {
    cropCtx.setTransform(1, 0, 0, 1, 0, 0);
    cropCtx.fillStyle = '#000';
    cropCtx.fillRect(0, 0, 112, 112);
    cropCtx.setTransform(...alignTransform(f.marks));
    cropCtx.drawImage(source, 0, 0);
    const px = cropCtx.getImageData(0, 0, 112, 112).data, o = i * per;
    for (let j = 0; j < 112 * 112; j++) {  // RGB scaled to [-1, 1]
      input[o + j] = (px[j * 4] - 127.5) / 127.5;
      input[o + 12544 + j] = (px[j * 4 + 1] - 127.5) / 127.5;
      input[o + 25088 + j] = (px[j * 4 + 2] - 127.5) / 127.5;
    }
  });
  const out = await recognizer.run({ input: new ort.Tensor('float32', input, [faces.length, 3, 112, 112]) });
  const e = out.emb.data, result = [];
  for (let i = 0; i < faces.length; i++) {
    const v = e.slice(i * 512, (i + 1) * 512);
    const norm = Math.hypot(...v);
    result.push(v.map(x => x / norm));
  }
  return result;
}

const area = f => (f.box[2] - f.box[0]) * (f.box[3] - f.box[1]);

// Faces are found on a 1024px copy but cut from the full-resolution photo, for the sharpest crops.
async function analyse(bitmap, { reference = false, known = [] } = {}) {
  let source = bitmap, faces = await detect(bitmap);
  if (!faces.length && reference) {
    // A tight snip of a face: give the detector some margin around it.
    const pad = Math.round(Math.max(bitmap.width, bitmap.height) / 2);
    const padded = new OffscreenCanvas(bitmap.width + 2 * pad, bitmap.height + 2 * pad);
    const ctx = padded.getContext('2d');
    ctx.fillStyle = '#808080';
    ctx.fillRect(0, 0, padded.width, padded.height);
    ctx.drawImage(bitmap, pad, pad);
    const pb = padded.transferToImageBitmap();
    source = pb;
    faces = await detect(pb);
  }
  const embeddings = await embed(source, faces);
  bitmap.close();
  if (!reference) return embeddings;
  if (!embeddings.length) return null;
  // A photo of you: the biggest face is you. A group photo you marked "this is me": the face most like you.
  if (known.length) {
    const sim = e => Math.max(...known.map(r => r.reduce((s, x, i) => s + x * e[i], 0)));
    return embeddings.reduce((best, e) => (sim(e) > sim(best) ? e : best));
  }
  return embeddings[faces.indexOf(faces.reduce((a, b) => (area(b) > area(a) ? b : a)))];
}

// Photos decode in parallel as they arrive; the GPU takes them one at a time, so it never waits on a decode.
let gpu = Promise.resolve();
onmessage = async ({ data }) => {
  if (data.type === 'load') return load().catch(err => postMessage({ type: 'error', message: String(err?.message || err) }));
  const decoded = createImageBitmap(data.file);
  const job = gpu.then(async () => analyse(await decoded, data));
  gpu = job.catch(() => { /* the queue only orders jobs; this photo's error is reported below */ });
  try {
    postMessage({ type: 'result', id: data.id, result: await job });
  } catch (err) {
    postMessage({ type: 'error', id: data.id, message: String(err?.message || err) });
  }
};
