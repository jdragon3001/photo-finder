// Web Worker, pass 2: finds each building in a photo with SAM 3 (Meta, SAM License, fp16 ONNX on WebGPU, fixed prompt "building"),
// then fingerprints every building crop with the same DINOv2-base and preprocessing as pass 1 (prep.js). Mirrors eval/detect_web/pool.html
// (detection) and eval/pb.py (box rule and crops), so the page ranks exactly as the harness (eval/pb_eval.py).
import * as ort from 'https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist/ort.webgpu.min.mjs';
import { tensorFromRegion, fetchModel, DIM, SIDE, BOX } from './prep.js';

const M = new URL('models/', self.location.href).href;
const FILES = { vision: 'sam3/vision_fp16.onnx', visionData: 'sam3/vision_fp16.onnx.data', det: 'sam3/detector.onnx', detData: 'sam3/detector.onnx.data',
  text: 'sam3/text_building.f32', mask: 'sam3/mask_building.i64', dino: 'dinov2-b.w16.onnx' };
const BYTES = 1_200_000_000;   // about, for the progress bar
let vs, ds, dino, tf, am;

async function load() {
  let got = 0;
  const onBytes = n => { got += n; postMessage({ type: 'loading', progress: Math.min(1, got / BYTES) }); };
  const get = f => fetchModel(M + f, onBytes);
  const [v, vd, d, dd, t, m, di] = await Promise.all([get(FILES.vision), get(FILES.visionData), get(FILES.det), get(FILES.detData), get(FILES.text), get(FILES.mask), get(FILES.dino)]);
  vs = await ort.InferenceSession.create(v, { executionProviders: ['webgpu'], externalData: [{ path: 'vision_fp16.onnx.data', data: vd }], preferredOutputLocation: 'gpu-buffer' });
  ds = await ort.InferenceSession.create(d, { executionProviders: ['webgpu'], externalData: [{ path: 'detector.onnx.data', data: dd }], preferredOutputLocation: { pred_masks: 'gpu-buffer', semantic_seg: 'gpu-buffer' } });
  dino = await ort.InferenceSession.create(di, { executionProviders: ['webgpu', 'wasm'], graphOptimizationLevel: 'all' });
  tf = new ort.Tensor('float32', new Float32Array(t.buffer, t.byteOffset, t.byteLength / 4), [1, 32, 256]);
  am = new ort.Tensor('int64', new BigInt64Array(m.buffer.slice(m.byteOffset, m.byteOffset + m.byteLength)), [1, 32]);
  postMessage({ type: 'ready' });
}

// eval/pb.py post(): score cut, NMS at IoU 0.5, drop small boxes, drop a box holding two or more kept boxes, keep the best few.
// Run twice, as the harness does: first with the loose rule the harness stores (score 0.2, area 0.002, 20 boxes), then with BOX.
const iou = (a, b) => { const ix = Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])), iy = Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1])), i = ix * iy;
  return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i + 1e-9); };
const inside = (s, b) => { const ix = Math.max(0, Math.min(s[2], b[2]) - Math.max(s[0], b[0])), iy = Math.max(0, Math.min(s[3], b[3]) - Math.max(s[1], b[1]));
  return ix * iy / ((s[2] - s[0]) * (s[3] - s[1]) + 1e-9); };
const STORE = { score: 0.2, area: 0.002, max: 20 };
function post(boxes, W, H, R) {
  const bs = boxes.filter(b => b[4] >= R.score && (b[2] - b[0]) * (b[3] - b[1]) >= R.area * W * H).sort((a, b) => b[4] - a[4]);
  const keep = [];
  for (const b of bs) if (keep.every(k => iou(b, k) < 0.5)) keep.push(b);
  return keep.filter(b => keep.filter(o => o !== b && inside(o, b) > 0.8).length < 2).slice(0, R.max);
}

const cv = new OffscreenCanvas(1008, 1008), cx = cv.getContext('2d', { willReadFrequently: true });
const sig = x => 1 / (1 + Math.exp(-x));

async function one(file) {
  const bmp = await createImageBitmap(file, { colorSpaceConversion: 'none' });
  const W = bmp.width, H = bmp.height;
  cx.drawImage(bmp, 0, 0, 1008, 1008);
  const px = cx.getImageData(0, 0, 1008, 1008).data, x = new Float32Array(3 * 1008 * 1008), N = 1008 * 1008;
  for (let i = 0; i < N; i++) { x[i] = px[4 * i] / 127.5 - 1; x[N + i] = px[4 * i + 1] / 127.5 - 1; x[2 * N + i] = px[4 * i + 2] / 127.5 - 1; }
  const o = await vs.run({ pixel_values: new ort.Tensor('float32', x, [1, 3, 1008, 1008]) });
  const r = await ds.run({ features_288: o.features_288, features_144: o.features_144, features_72: o.features_72, text_features: tf, text_mask: am });
  const lg = await r.pred_logits.getData(), bx = await r.pred_boxes.getData(), pr = sig((await r.presence_logits.getData())[0]);
  for (const k in o) o[k].dispose(); r.pred_masks.dispose(); r.semantic_seg.dispose();
  const raw = [];
  for (let q = 0; q < lg.length; q++) { const s = sig(lg[q]) * pr; if (s >= 0.1) raw.push([+(bx[4 * q] * W).toFixed(1), +(bx[4 * q + 1] * H).toFixed(1), +(bx[4 * q + 2] * W).toFixed(1), +(bx[4 * q + 3] * H).toFixed(1), +s.toFixed(4)]); }  // rounded as eval/detect_web/pool.html stores them
  const boxes = post(post(raw, W, H, STORE), W, H, BOX);
  if (!boxes.length) { bmp.close(); return { boxes, embs: new Float32Array(0) }; }
  const full = new OffscreenCanvas(W, H), fg = full.getContext('2d', { willReadFrequently: true });
  fg.drawImage(bmp, 0, 0); bmp.close();
  const rgba = fg.getImageData(0, 0, W, H).data;
  const embs = new Float32Array(boxes.length * DIM);
  for (let k = 0; k < boxes.length; k += 8) {
    const part = boxes.slice(k, k + 8);
    const t = new Float32Array(part.length * 3 * SIDE * SIDE);
    part.forEach((b, j) => t.set(tensorFromRegion(rgba, W, H, b), j * 3 * SIDE * SIDE));
    const out = await dino.run({ pixels: new ort.Tensor('float32', t, [part.length, 3, SIDE, SIDE]) });
    const e = out.embedding.data;
    for (let j = 0; j < part.length; j++) {
      let n = 0; for (let i = 0; i < DIM; i++) n += e[j * DIM + i] ** 2; n = Math.sqrt(n) || 1;
      for (let i = 0; i < DIM; i++) embs[(k + j) * DIM + i] = e[j * DIM + i] / n;
    }
  }
  return { boxes: boxes.map(b => b.map(v => +v.toFixed(1))), embs };
}

onmessage = async ({ data }) => {
  try {
    if (data.type === 'load') await load();
    else if (data.type === 'detect') {
      for (const j of data.jobs) {
        try { const r = await one(j.file); postMessage({ type: 'boxes', id: j.id, ...r }, [r.embs.buffer]); }
        catch { postMessage({ type: 'boxes', id: j.id, boxes: [], embs: new Float32Array(0), failed: true }); }
      }
      postMessage({ type: 'detectdone', chunk: data.chunk });
    }
  } catch (e) { postMessage({ type: 'error', message: String(e?.message || e) }); }
};
