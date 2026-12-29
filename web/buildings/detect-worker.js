// Web Worker, pass 2: finds each building in a photo with SAM 3 (Meta, SAM License, fp16 ONNX on WebGPU, fixed prompt "building"),
// then fingerprints every building crop with the same DINOv2-base and preprocessing as pass 1 (prep.js). Mirrors eval/detect_web/pool.html
// (detection) and eval/pb.py (box rule and crops), so the page ranks exactly as the harness (eval/pb_eval.py).
// On the same image features it also finds details with three more prompts (capital, window, architectural detail) and fingerprints
// them the same way: eval/detect_web/details.html, details_crops.py and details_eval.py (eval/results/v2/details.md, auto-detail.md).
import * as ort from 'https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist/ort.webgpu.min.mjs';
import { tensorFromRegion, fetchModel, maskedRegion, DIM, SIDE, BOX, MODELS, DETECTOR_FILES, MASK } from './prep.js';

const M = MODELS;
const FILES = DETECTOR_FILES;
const BYTES = 1_205_086_915;   // the seven files together, for the progress bar
let vs, ds, dino, tf, am;
const DETAILS = ['capital', 'window', 'architectural_detail'];   // index 0 is the one the automatic detail weight reads
let dt = [];   // [text features, text mask] per detail prompt: three 32 KB constants served beside this page
const OUTS = ['pred_logits', 'pred_boxes', 'presence_logits'];

// An ONNX model (protobuf bytes) cut to the nodes that the named outputs depend on: other nodes, outputs and unused inputs are dropped,
// everything else (weights, opsets) is copied byte for byte. eval/pass2_cut.py checks it against the same cut made with the onnx library.
function cut(model, keep) {
  const dec = new TextDecoder();
  const fields = (s, e) => { const out = []; let i = s;
    const varint = () => { let x = 0, m = 1, b; do { b = model[i++]; x += (b & 127) * m; m *= 128; } while (b & 128); return x; };
    while (i < e) { const f = { s: i }, tag = varint(); f.no = Math.floor(tag / 8); const wt = tag & 7;
      if (wt === 0) varint(); else if (wt === 1) i += 8; else if (wt === 5) i += 4; else if (wt === 2) { const n = varint(); f.ps = i; i += n; f.pe = i; } else throw new Error('bad model file');
      f.e = i; out.push(f); }
    return out; };
  const strs = (f, no) => fields(f.ps, f.pe).filter(x => x.no === no).map(x => dec.decode(model.subarray(x.ps, x.pe)));
  const top = fields(0, model.length), gf = top.find(f => f.no === 7), g = fields(gf.ps, gf.pe);
  const node = new Map(), maker = new Map();
  for (const f of g) if (f.no === 1) { const n = { ins: strs(f, 1), outs: strs(f, 2) }; node.set(f, n); n.outs.forEach(o => maker.set(o, n)); }
  const need = new Set(), todo = [...keep];
  while (todo.length) { const n = maker.get(todo.pop()); if (n && !need.has(n)) { need.add(n); todo.push(...n.ins); } }
  const used = new Set([...need].flatMap(n => n.ins));
  const graph = g.filter(f => f.no === 1 ? need.has(node.get(f)) : f.no === 12 ? keep.includes(strs(f, 1)[0]) : f.no === 11 ? used.has(strs(f, 1)[0]) : true);
  const len = graph.reduce((a, f) => a + f.e - f.s, 0), head = [58];   // field 7, length-delimited
  for (let n = len; ; ) { if (n < 128) { head.push(n); break; } head.push((n % 128) | 128); n = Math.floor(n / 128); }
  const parts = [...top.filter(f => f.no !== 7).map(f => model.subarray(f.s, f.e)), Uint8Array.from(head), ...graph.map(f => model.subarray(f.s, f.e))];
  const out = new Uint8Array(parts.reduce((a, p) => a + p.length, 0)); let at = 0;
  for (const p of parts) { out.set(p, at); at += p.length; }
  return out;
}

async function load() {
  let got = 0;
  const onBytes = n => { got += n; postMessage({ type: 'loading', progress: Math.min(1, got / BYTES) }); };
  const get = f => fetchModel(M + f, onBytes);
  const [v, vd, d, dd, t, m, di] = await Promise.all([get(FILES.vision), get(FILES.visionData), get(FILES.det), get(FILES.detData), get(FILES.text), get(FILES.mask), get(FILES.dino)]);
  postMessage({ type: 'preparing' });
  // The boxes need only features_72 and three detector outputs. The rest of each graph makes masks this page never uses, so it is cut
  // away here (cut() below); the weights are the same files. Every output kept is bit-identical to the whole graph's (eval/results/v2/per-building.md).
  vs = await ort.InferenceSession.create(cut(v, ['features_72']), { executionProviders: ['webgpu'], externalData: [{ path: 'vision_fp16.onnx.data', data: vd }], preferredOutputLocation: 'gpu-buffer' });
  ds = await ort.InferenceSession.create(cut(d, OUTS), { executionProviders: ['webgpu'], externalData: [{ path: 'detector.onnx.data', data: dd }], preferredOutputLocation: 'gpu-buffer' });
  dino = await ort.InferenceSession.create(di, { executionProviders: ['webgpu', 'wasm'], graphOptimizationLevel: 'all' });
  tf = new ort.Tensor('float32', new Float32Array(t.buffer, t.byteOffset, t.byteLength / 4), [1, 32, 256]);
  am = new ort.Tensor('int64', new BigInt64Array(m.buffer.slice(m.byteOffset, m.byteOffset + m.byteLength)), [1, 32]);
  dt = await Promise.all(DETAILS.map(async p => {
    const [t, k] = await Promise.all([`sam3/text_${p}.f32`, `sam3/mask_${p}.i64`].map(f => fetch(new URL(f, import.meta.url)).then(r => { if (!r.ok) throw new Error(`Could not download ${f}`); return r.arrayBuffer(); })));
    return [new ort.Tensor('float32', new Float32Array(t), [1, 32, 256]), new ort.Tensor('int64', new BigInt64Array(k), [1, 32])];
  }));
  postMessage({ type: 'ready' });
}

// eval/pb.py post(): score cut, NMS at IoU 0.5, drop small boxes, drop a box holding two or more kept boxes, keep the best few.
// Run twice, as the harness does: first with the loose rule the harness stores (score 0.2, area 0.002, 20 boxes), then with BOX.
const iou = (a, b) => { const ix = Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])), iy = Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1])), i = ix * iy;
  return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i + 1e-9); };
const inside = (s, b) => { const ix = Math.max(0, Math.min(s[2], b[2]) - Math.max(s[0], b[0])), iy = Math.max(0, Math.min(s[3], b[3]) - Math.max(s[1], b[1]));
  return ix * iy / ((s[2] - s[0]) * (s[3] - s[1]) + 1e-9); };
const STORE = { score: 0.2, area: 0.002, max: 20 };
// Detail boxes, in the harness's two steps: the store rule of eval/details_crops.py keep() (pb.post at score 0.2, area 0.1%, 8 boxes,
// then both sides >= 16 px), then the matcher's cut of eval/details_eval.py kept() (score 0.3, area 0.2%, the 4 best).
const DSTORE = { score: 0.2, area: 0.001, max: 8 }, DKEEP = { score: 0.3, area: 0.002, max: 4 };
const detailBoxes = (raw, W, H) => post(raw, W, H, DSTORE).filter(b => b[2] - b[0] >= 16 && b[3] - b[1] >= 16)
  .filter(b => b[4] >= DKEEP.score && (b[2] - b[0]) * (b[3] - b[1]) >= DKEEP.area * W * H).slice(0, DKEEP.max);
function post(boxes, W, H, R) {
  const bs = boxes.filter(b => b[4] >= R.score && (b[2] - b[0]) * (b[3] - b[1]) >= R.area * W * H).sort((a, b) => b[4] - a[4]);
  const keep = [];
  for (const b of bs) if (keep.every(k => iou(b, k) < 0.5)) keep.push(b);
  return keep.filter(b => keep.filter(o => o !== b && inside(o, b) > 0.8).length < 2).slice(0, R.max);
}

const cv = new OffscreenCanvas(1008, 1008), cx = cv.getContext('2d', { willReadFrequently: true });
const sig = x => 1 / (1 + Math.exp(-x));

// The work on one photo, in three steps, so that photos overlap: while the GPU runs one photo's encoder and detector, the CPU decodes
// the next photo and makes the crops of the previous one. Each step does exactly what the page did before, in the same order per photo.
// SAM 3 sees the photo decoded as the harness decoded it (eval/detect_web/pool.html and details.html: the browser's default colour
// conversion, which changes photos with a non-sRGB colour profile); the crops are cut from the unconverted pixels, as Python's PIL reads them.
async function input(file) {   // CPU: decode, and the 1008 px encoder input
  const [bmp, shown] = await Promise.all([createImageBitmap(file, { colorSpaceConversion: 'none' }), createImageBitmap(file)]);
  cx.drawImage(shown, 0, 0, 1008, 1008); shown.close();
  const px = cx.getImageData(0, 0, 1008, 1008).data, x = new Float32Array(3 * 1008 * 1008), N = 1008 * 1008;
  for (let i = 0; i < N; i++) { x[i] = px[4 * i] / 127.5 - 1; x[N + i] = px[4 * i + 1] / 127.5 - 1; x[2 * N + i] = px[4 * i + 2] / 127.5 - 1; }
  return { bmp, x };
}
async function submit(p) {   // GPU: queue the encoder, the detector once per prompt (building first) and the copy of their outputs, without waiting
  const o = await vs.run({ pixel_values: new ort.Tensor('float32', p.x, [1, 3, 1008, 1008]) });
  const rs = [];
  for (const [t, k] of [[tf, am], ...dt]) rs.push(await ds.run({ features_72: o.features_72, text_features: t, text_mask: k }));
  p.x = null;
  return { ...p, o, rs, read: Promise.all(rs.map(r => Promise.all(OUTS.map(k => r[k].getData())))) };
}
const rawBoxes = ([lg, bx, pl], W, H, withQuery = false) => { const pr = sig(pl[0]), raw = [];   // rounded as eval/detect_web/pool.html and details.html store them
  for (let q = 0; q < lg.length; q++) { const v = sig(lg[q]) * pr; if (v >= 0.1) raw.push([+(bx[4 * q] * W).toFixed(1), +(bx[4 * q + 1] * H).toFixed(1), +(bx[4 * q + 2] * W).toFixed(1), +(bx[4 * q + 3] * H).toFixed(1), +v.toFixed(4), ...(withQuery ? [q] : [])]); }
  return raw; };
// Fingerprints of square crops around boxes, in batches of 8, each normalised (as pass 1). tensor(b) makes one crop's input.
async function fingerprints(rgba, W, H, boxes, tensor = b => tensorFromRegion(rgba, W, H, b)) {
  const embs = new Float32Array(boxes.length * DIM);
  for (let k = 0; k < boxes.length; k += 8) {
    const part = boxes.slice(k, k + 8);
    const t = new Float32Array(part.length * 3 * SIDE * SIDE);
    part.forEach((b, j) => t.set(tensor(b), j * 3 * SIDE * SIDE));
    const out = await dino.run({ pixels: new ort.Tensor('float32', t, [part.length, 3, SIDE, SIDE]) });
    const e = out.embedding.data;
    for (let j = 0; j < part.length; j++) {
      let n = 0; for (let i = 0; i < DIM; i++) n += e[j * DIM + i] ** 2; n = Math.sqrt(n) || 1;
      for (let i = 0; i < DIM; i++) embs[(k + j) * DIM + i] = e[j * DIM + i] / n;
    }
  }
  return embs;
}
// The boxes, then the crops' fingerprints: buildings first (exactly as before), then the details in their own batches.
// det.boxes are [x0, y0, x1, y1, score, prompt index into DETAILS]; W and H are the decoded photo's size (the detail weight needs the share).
async function finish(s) {
  const { bmp } = s, W = bmp.width, H = bmp.height;
  const outs = await s.read;
  s.o.features_72.dispose(); s.rs.forEach(r => OUTS.forEach(k => r[k].dispose()));
  const boxes = post(post(rawBoxes(outs[0], W, H), W, H, STORE), W, H, BOX);
  const det = DETAILS.flatMap((_, p) => detailBoxes(rawBoxes(outs[p + 1], W, H), W, H).map(b => [...b, p]));
  if (!boxes.length && !det.length) { bmp.close(); return { boxes, embs: new Float32Array(0), det: { boxes: det, embs: new Float32Array(0) }, W, H }; }
  const full = new OffscreenCanvas(W, H), fg = full.getContext('2d', { willReadFrequently: true });
  fg.drawImage(bmp, 0, 0); bmp.close();
  const rgba = fg.getImageData(0, 0, W, H).data;
  const embs = await fingerprints(rgba, W, H, boxes), dembs = await fingerprints(rgba, W, H, det);
  return { boxes: boxes.map(b => b.map(v => +v.toFixed(1))), embs, det: { boxes: det, embs: dembs }, W, H };
}

// At most two photos are on the GPU at once: photo k is queued before photo k-1 is finished.
async function detect(jobs) {
  const send = (id, r) => postMessage({ type: 'boxes', id, ...r }, [r.embs.buffer, r.det.embs.buffer]);
  const fail = (id, s) => { s?.bmp?.close(); postMessage({ type: 'boxes', id, boxes: [], embs: new Float32Array(0), failed: true }); };   // unreadable: tried again next visit
  const start = j => input(j.file).catch(() => null);
  let next = jobs.length ? start(jobs[0]) : null, prev = null;
  for (let k = 0; k < jobs.length; k++) {
    const p = await next;
    next = k + 1 < jobs.length ? start(jobs[k + 1]) : null;
    let cur = null;
    if (p) { try { cur = await submit(p); } catch { fail(jobs[k].id, p); } } else fail(jobs[k].id);
    if (prev) { try { send(prev.id, await finish(prev)); } catch { fail(prev.id, prev); } }
    prev = cur && { ...cur, id: jobs[k].id };
  }
  if (prev) { try { send(prev.id, await finish(prev)); } catch { fail(prev.id, prev); } }
}

// ---------- outlines of the buildings in an example photo ----------
// Only a second copy of this worker, started for the example photos, gets 'outline' messages: the folder scan above never loads these
// sessions. They are the same SAM 3 files cut to also keep the masks (the encoder's two finer feature maps and the detector's pred_masks),
// so the boxes follow the same rule as the folder's buildings. For each building: its outline (a 288 x 288 grid of 0/1), the fingerprint
// of its square crop with everything outside the outline replaced (fill, prep.js maskedRegion), and a small picture of that crop.
let fv, fd;
async function loadOutline() {
  const [v, vd, d, dd, t, m, di] = await Promise.all([FILES.vision, FILES.visionData, FILES.det, FILES.detData, FILES.text, FILES.mask, FILES.dino].map(f => fetchModel(M + f, () => {})));
  fv = await ort.InferenceSession.create(cut(v, ['features_288', 'features_144', 'features_72']), { executionProviders: ['webgpu'], externalData: [{ path: 'vision_fp16.onnx.data', data: vd }], preferredOutputLocation: 'gpu-buffer' });
  fd = await ort.InferenceSession.create(cut(d, [...OUTS, 'pred_masks']), { executionProviders: ['webgpu'], externalData: [{ path: 'detector.onnx.data', data: dd }], preferredOutputLocation: 'gpu-buffer' });
  dino = await ort.InferenceSession.create(di, { executionProviders: ['webgpu', 'wasm'], graphOptimizationLevel: 'all' });
  tf = new ort.Tensor('float32', new Float32Array(t.buffer, t.byteOffset, t.byteLength / 4), [1, 32, 256]);
  am = new ort.Tensor('int64', new BigInt64Array(m.buffer.slice(m.byteOffset, m.byteOffset + m.byteLength)), [1, 32]);
}
async function outline(jobs, fills = ['gray'], fail = null) {
  if (!fv) await loadOutline();
  if (fail === 'lost') (await ort.env.webgpu.device)?.destroy();   // tests only: as if the graphics card were lost
  if (fail === 'error') throw new Error('test failure'); 
  for (const j of jobs) {
    const t0 = performance.now();
    try {
      const { bmp, x } = await input(j.file), W = bmp.width, H = bmp.height;
      const o = await fv.run({ pixel_values: new ort.Tensor('float32', x, [1, 3, 1008, 1008]) });
      const r = await fd.run({ features_288: o.features_288, features_144: o.features_144, features_72: o.features_72, text_features: tf, text_mask: am });
      const [outs, pm] = await Promise.all([Promise.all(OUTS.map(k => r[k].getData())), r.pred_masks.getData()]);
      for (const k in o) o[k].dispose(); for (const k in r) r[k].dispose();
      const kept = post(post(rawBoxes(outs, W, H, true), W, H, STORE), W, H, BOX), N = MASK * MASK;
      const masks = kept.map(b => Uint8Array.from(pm.subarray(b[5] * N, (b[5] + 1) * N), v => v > 0 ? 1 : 0));
      const boxes = kept.map(b => b.slice(0, 5).map(v => +v.toFixed(1)));
      const full = new OffscreenCanvas(W, H), fg = full.getContext('2d', { willReadFrequently: true });
      fg.drawImage(bmp, 0, 0); bmp.close();
      const rgba = fg.getImageData(0, 0, W, H).data, embs = {}, previews = [];
      for (const fill of fills) {
        const regs = boxes.map((b, k) => maskedRegion(rgba, W, H, b, masks[k], fill));
        embs[fill] = await fingerprints(null, 0, 0, regs, g => tensorFromRegion(g.px, g.sw, g.sh, null, true));
        if (fill === fills[0]) for (const g of regs) {
          const k = 160 / Math.max(g.sw, g.sh), c = new OffscreenCanvas(Math.max(1, Math.round(g.sw * k)), Math.max(1, Math.round(g.sh * k)));
          const src = new OffscreenCanvas(g.sw, g.sh); src.getContext('2d').putImageData(new ImageData(g.px, g.sw, g.sh), 0, 0);
          c.getContext('2d').drawImage(src, 0, 0, c.width, c.height);
          previews.push(await c.convertToBlob({ type: 'image/jpeg', quality: 0.85 }));
        }
      }
      postMessage({ type: 'outline', id: j.id, W, H, boxes, masks, embs, previews, ms: Math.round(performance.now() - t0) });
    } catch (e) { postMessage({ type: 'outline', id: j.id, failed: true, message: String(e?.message || e) }); }
  }
}

// Messages run one after another: the page keeps the next batch queued here so the GPU never waits for the page.
let queue = Promise.resolve();
onmessage = e => { queue = queue.then(() => handle(e)); };
async function handle({ data }) {
  try {
    if (data.type === 'load') await load();
    else if (data.type === 'detect') await detect(data.jobs);
    else if (data.type === 'outline') await outline(data.jobs, data.fills, data.fail);
  } catch (e) { postMessage({ type: 'error', message: String(e?.message || e) }); }
}
