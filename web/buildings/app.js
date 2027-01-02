import * as store from './store.js';
import { cached, inMask, region, FILL_GRAY, DETECTOR_FILES, STYLE_FILE } from './prep.js';

const $ = id => document.getElementById(id);
const EXTS = /\.(jpe?g|png|webp|avif|gif|bmp)$/i;
const canPickFolders = 'showDirectoryPicker' in window;
const BETA = 0.5, PAGE = 20, CHUNK = 64;   // the tested ranking: see eval/run.py
const DIM = 768;
const DELTA = 0;   // per-building rule chosen on dev data: eval/results/v2/per-building.md
// The automatic detail weight, frozen on dev data and passed on a fresh test (eval/results/v2/auto-detail.md; details_eval.py
// det,P=capital+window+architectural_detail,fuse=post,auto=1): on when the examples' best column-top boxes average a score of 0.5 or
// more, or their largest detail box covers 30% or more of the photo on average; then the diffused top 500 is re-ranked by
// rank + 3 x detail rank. Otherwise the ranking is exactly the one without details.
const D_BETA = 20, D_CAP = 0.5, D_SHARE = 0.3, D_LAM = 3;

// ---------- the embedding worker ----------
const worker = new Worker('embed-worker.js', { type: 'module' });
let ready; const modelReady = new Promise(r => (ready = r));
const waiting = new Map();   // photo id -> { resolve }
let chunkResolvers = new Map(), chunkNo = 0, provider = '';
worker.onmessage = ({ data }) => {
  if (data.type === 'loading') $('loadBar').style.width = `${Math.round(data.progress * 100)}%`;
  else if (data.type === 'slow') $('slowNote').hidden = false;
  else if (data.type === 'ready') { provider = data.provider; $('loading').textContent = provider === 'webgpu' ? 'The style model is ready.' : 'The style model is ready. Without a GPU, scanning will be slower.'; $('loading').dataset.state = 'ready'; ready(); }
  else if (data.type === 'result') waiting.get(data.id)?.({ emb: data.emb, thumb: data.thumb });
  else if (data.type === 'fail') waiting.get(data.id)?.(null);
  else if (data.type === 'chunkdone') chunkResolvers.get(data.chunk)?.();
  else if (data.type === 'error') { $('loading').textContent = `The style model could not load (${data.message}).`; $('loading').dataset.state = 'error'; }
};
worker.postMessage({ type: 'load' });
cached([STYLE_FILE]).then(c => { if (!$('loading').dataset.state) $('loadText').textContent = c ? 'Loading the style model from this browser.'
  : 'Downloading the style model, about 170 MB. It compares each photo as a whole and is needed for every search. This happens once; after that it loads from this browser.'; });

// ---------- pass 2: building finder (SAM 3 + DINOv2 crops), started only after pass 1 so it never slows the first scan ----------
const PASS2 = new URLSearchParams(location.search).get('pass2') !== 'off';   // tests of pass 1 alone turn it off
let detector = null, detReady = null, detIsReady = false, detStarting = null, finderHere = false, loadT0 = 0;
const detWaiting = new Map();
// The detector and the example outliner (below) each hold the building finder on the graphics card, a few GB each. Both stay loaded
// where there is memory for it, so nothing reloads. On a computer with little memory (the browser reports under 8 GB, or ?lowmem=1)
// they take turns instead: starting the detector waits for the outliner's jobs and closes it, and the outliner closes an idle detector.
const LOW_MEMORY = (navigator.deviceMemory || 8) < 8 || new URLSearchParams(location.search).has('lowmem');
function startDetector() {
  if (detector) return detReady;
  if (outliner && LOW_MEMORY) return detStarting ||= closeOutliner().then(() => { detStarting = null; return startDetector(); });
  detIsReady = false;
  detector = new Worker('detect-worker.js', { type: 'module' });
  detReady = new Promise((res, rej) => {
    detector.onmessage = ({ data }) => {
      if (data.type === 'ready') { detIsReady = finderHere = true; res(); outlineExamples(); }
      else if (data.type === 'loading') {
        const p = data.progress, el = (performance.now() - (loadT0 ||= performance.now())) / 1000, mb = n => Math.round(n * 1205).toLocaleString();
        const left = p >= 0.05 && p < 1 ? fmtLeft(el * (1 - p) / p) : '';
        if (pass2Active) scanRow(2, { state: `Loading the building finder. ${mb(p)} of ${mb(1)} MB are loaded. ${left}`.trim(), pct: p,
          help: 'The first time, this downloads 1.2 GB. After that it loads from this browser in a few seconds. You can search while you wait.', mode: '' });
        else finderNote(`Loading the building finder. ${mb(p)} of ${mb(1)} MB are loaded. ${left} You can keep working while it loads.`.replace('  ', ' '), p);
      }
      else if (data.type === 'preparing') {
        if (pass2Active) scanRow(2, { state: 'Setting up the building finder on the graphics card. The scan starts in a few seconds.', pct: 0, help: 'This step takes a few seconds on every visit. You can search while you wait.', mode: '' });
        else finderNote('Setting up the building finder on the graphics card. It is ready in a few seconds.', 1);
      }
      else if (data.type === 'boxes') detWaiting.get(data.id)?.(data);
      else if (data.type === 'error') {
        if (pass2Active || !$('scans').hidden) scanRow(2, { state: 'The detailed scan could not run.', pct: 0, help: `Something went wrong (${data.message}). The results from the quick scan still work.`, mode: 'wait' });
        else finderNote(`The building finder could not load (${data.message}). The quick scan and search still work.`);
        rej(new Error(data.message));
      }
      if (pass2Active && ['loading', 'preparing', 'ready'].includes(data.type)) finderNote('');   // the detailed scan's row shows it
      else if (data.type === 'ready') finderNote($('scans').hidden ? 'The building finder is ready. This browser keeps it for next time.' : '', undefined, 'done');
    };
  });
  detector.postMessage({ type: 'load' });
  return detReady;
}

// ---------- asking before the building finder downloads ----------
// The building finder is 1.2 GB, so it downloads only after the user agrees. It is asked once a visit, as soon as the first example
// photo or a folder is added. When an earlier visit downloaded it, it is in this browser's cache and loads from there without asking.
// Without it the quick scan and search work fully and every photo is matched as a whole. This changes only when the download starts.
const finderCached = PASS2 ? cached(Object.values(DETECTOR_FILES)) : Promise.resolve(false);
let allowed = false, asked = false, pass2Waiting = 0, allow;
const allowedP = new Promise(r => (allow = r));
finderCached.then(c => { if (c) { allowed = true; allow(); } });
async function askToDownload() {
  if (!PASS2 || asked || allowed || await finderCached || allowed) return;
  asked = true;
  $('consent').showModal();
}
function allowDownload() {
  if (allowed) return;
  allowed = true; allow();
  if ($('consent').open) $('consent').close();
  consentUI();
  // A quick scan running now is never slowed: the detailed scan right after it starts the download.
  finderNote(scanning || pass2Active ? '' : 'Starting the download of the building finder.', 0);
  if (!scanning) { startDetector().catch(() => {}); detectExamples(); outlineExamples(); }
}
// The banner under the style model's: the choice to download after "Not now", then the download's progress while no detailed scan
// row shows it.
function finderNote(text, pct, state = '') {
  const b = $('finderStatus');
  b.hidden = !text; b.dataset.state = state;
  $('finderText').textContent = text || '';
  $('finderDownload').hidden = true;
  $('finderBarWrap').hidden = pct === undefined;
  if (pct !== undefined) $('finderBar').style.width = `${Math.round(pct * 100)}%`;
}
function consentUI() {
  $('p2Download').hidden = allowed || !pass2Waiting;
  if (allowed) return;
  const offer = asked && !$('consent').open && !pass2Waiting;
  finderNote(offer ? 'The building finder is not downloaded, so for now each photo is matched as a whole.' : '');
  $('finderDownload').hidden = !offer;
}
$('consentYes').onclick = allowDownload;
$('consentNo').onclick = () => $('consent').close();
$('consent').onclose = consentUI;
$('finderDownload').onclick = allowDownload;
$('p2Download').onclick = allowDownload;

let jobId = 0;
// Embed a list of [file] and return [{emb, thumb}|null] in order.
async function embedFiles(files, wantThumb, onProgress) {
  await modelReady;
  const out = new Array(files.length);
  let done = 0;
  for (let i = 0; i < files.length; i += CHUNK) {
    const slice = files.slice(i, i + CHUNK);
    const jobs = slice.map((file, j) => ({ id: ++jobId, file, at: i + j }));
    const proms = jobs.map(j => new Promise(res => waiting.set(j.id, res)));
    const chunk = ++chunkNo;
    const fin = new Promise(r => chunkResolvers.set(chunk, r));
    worker.postMessage({ type: 'embed', jobs: jobs.map(j => ({ id: j.id, file: j.file })), thumb: wantThumb, chunk });
    const res = await Promise.all(proms);
    await fin;
    jobs.forEach((j, k) => { out[j.at] = res[k]; waiting.delete(j.id); });
    done += slice.length;
    onProgress?.(done, files.length);
  }
  return out;
}

// ---------- state ----------
let examples = [];      // { id, name, thumb(blob), emb, file, det: { cap, share, embs } once the detail boxes are found,
                        //   whole: the whole photo's fingerprint, outline: the buildings found in it, pick: the chosen ones (none = whole photo) }
let marks = { yes: new Map(), no: new Map() };   // photo key -> { emb }
let profileName = '';
let scan = null;        // { id, name, keys[], embs: Float32Array, meta: [{path, size, thumb}], crops: [Float32Array|null] (pass 2),
                        //   det: [Float32Array|null] detail crops (pass 2), detN: photos whose details were looked for }
let scanning = false, pass2Active = false;   // the detector never starts during a quick scan
let order = [], shown = 0;
const liveFiles = new Map();   // photo key -> File, only for the folder chosen in this visit
let saved = new Set();         // photo keys the user saved in this scanned folder, kept in its scan record
const urls = new Map();
const urlOf = b => { if (!urls.has(b)) urls.set(b, URL.createObjectURL(b)); return urls.get(b); };
// The two scans each have a row in #scans: a state line, a bar and (scan 2) a help line.
const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
const span = secs => secs < 90 ? plural(Math.max(1, Math.round(secs)), 'second') : secs < 3600 ? plural(Math.round(secs / 60), 'minute') : `${plural(Math.floor(secs / 3600), 'hour')} ${plural(Math.round(secs % 3600 / 60), 'minute')}`;
const fmtLeft = secs => secs < 50 ? 'Less than a minute to go.' : secs < 90 ? 'About a minute to go.' : `About ${span(secs)} to go.`;
const fmtTook = span;
function scanRow(n, { state, pct, help, mode }) {
  $('scans').hidden = false;
  const row = $('scan' + n);
  if (n === 2) row.hidden = !PASS2;
  row.className = 'scanrow' + (mode ? ' ' + mode : '');
  if (state !== undefined) (n === 1 ? $('scanNote') : $('pass2Note')).textContent = state;
  if (pct !== undefined) (n === 1 ? $('scanBar') : $('p2Bar')).style.width = `${Math.round(Math.min(1, pct) * 100)}%`;
  if (n === 2 && help !== undefined) $('p2Help').textContent = help;
}
const toast = msg => { const t = $('toast'); t.textContent = msg; t.classList.add('show'); setTimeout(() => t.classList.remove('show'), 2200); };

// ---------- math (mirrors eval/run.py) ----------
function normalize(v) { let n = 0; for (let i = 0; i < v.length; i++) n += v[i] * v[i]; n = Math.sqrt(n) || 1; const o = new Float32Array(v.length); for (let i = 0; i < v.length; i++) o[i] = v[i] / n; return o; }
function mean(list) { const o = new Float32Array(DIM); for (const v of list) for (let i = 0; i < DIM; i++) o[i] += v[i]; for (let i = 0; i < DIM; i++) o[i] /= list.length; return o; }
const dot = (a, b) => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * b[i]; return s; };

function queryVector() {
  const pos = [...examples.map(e => e.emb), ...[...marks.yes.values()].map(m => m.emb)];
  let q = normalize(mean(pos));
  if (marks.no.size) {
    const no = normalize(mean([...marks.no.values()].map(m => m.emb)));
    q = normalize(q.map((x, i) => x - BETA * no[i]));
  }
  return q;
}

// Graph smoothing of the best photos' scores (diffusion re-ranking): photos that look like other high scorers move up.
// Mirrors diffuse() in eval/run.py: top 500, 20 nearest neighbours weighted by similarity^8, alpha 0.9, 10 iterations.
function diffuse(rows, s0, TOP = 500, K = 20, POWER = 8, ALPHA = 0.9, ITERS = 10) {
  const cand = s0.map((_, i) => i).sort((a, b) => s0[b] - s0[a]).slice(0, TOP), m = cand.length;
  const S = new Float32Array(m * m);
  for (let a = 0; a < m; a++) for (let b = a + 1; b < m; b++) { const v = dot(rows[cand[a]], rows[cand[b]]); S[a * m + b] = v; S[b * m + a] = v; }
  const A = new Float32Array(m * m);
  for (let a = 0; a < m; a++) {
    const ids = [...Array(m).keys()].filter(b => b !== a).sort((x, y) => S[a * m + y] - S[a * m + x]).slice(0, K);
    for (const b of ids) A[a * m + b] = Math.max(S[a * m + b], 0) ** POWER;
  }
  for (let a = 0; a < m; a++) for (let b = a + 1; b < m; b++) { const v = (A[a * m + b] + A[b * m + a]) / 2; A[a * m + b] = v; A[b * m + a] = v; }
  const d = new Float32Array(m);
  for (let a = 0; a < m; a++) { let t = 1e-9; for (let b = 0; b < m; b++) t += A[a * m + b]; d[a] = t; }
  for (let a = 0; a < m; a++) for (let b = 0; b < m; b++) A[a * m + b] /= Math.sqrt(d[a] * d[b]);
  const top = s0[cand[0]];
  let y = cand.map(i => Math.exp((s0[i] - top) * 10)); const ys = y.reduce((p, c) => p + c, 0); y = y.map(v => v / ys);
  let f = y.slice();
  for (let it = 0; it < ITERS; it++) f = f.map((_, a) => { let t = 0; for (let b = 0; b < m; b++) t += A[a * m + b] * f[b]; return ALPHA * t + (1 - ALPHA) * y[a]; });
  const out = new Float32Array(s0.length).fill(-1e9);
  cand.forEach((i, a) => { out[i] = f[a] + 1e-3 * s0[i]; });
  return out;
}

// The examples' detail units and the automatic weight (eval/details_eval.py auto_on and scorer). Null when the weight is 0: then the
// ranking is exactly the one without details. Folders checked before details existed have no detail crops, so they stay as they were.
function examplesQualify() {
  if (!examples.length || examples.some(e => !e.det)) return false;
  const avg = k => examples.reduce((a, e) => a + exDet(e)[k], 0) / examples.length;
  return avg('cap') >= D_CAP || avg('share') >= D_SHARE;
}
function detailQuery() {
  if (!scan?.detN || !examplesQualify()) return null;
  const Q = [], qo = [];
  examples.forEach((e, k) => { const d = exDet(e); Q.push(e.emb); qo.push(k); for (let u = 0; u < d.embs.length / DIM; u++) { Q.push(d.embs.subarray(u * DIM, (u + 1) * DIM)); qo.push(k); } });
  return { Q, qo, key: examples.map(e => e.id + ':' + (e.gen || 0)).join() };   // gen: bumped on every change of the chosen buildings
}
// M[q] for photo i: the best cosine of query unit q among the photo's units (its whole photo and its detail crops), kept per photo
// until the examples or that photo's details change.
let mCache = { key: '', cols: new Map() };
function detailColumn(dq, i) {
  if (mCache.key !== dq.key) mCache = { key: dq.key, cols: new Map() };
  let col = mCache.cols.get(i);
  if (!col) {
    const units = [scan.embs.subarray(i * DIM, (i + 1) * DIM)], d = scan.det[i];
    if (d) for (let u = 0; u < d.length / DIM; u++) units.push(d.subarray(u * DIM, (u + 1) * DIM));
    col = Float32Array.from(dq.Q, q => Math.max(...units.map(u => dot(q, u))));
    mCache.cols.set(i, col);
  }
  return col;
}
// Re-ranks the diffused top 500 by rank + 3 x detail rank, ties by folder order (details_eval.py fuse=post). Returns d with the
// candidates' diffusion values handed out again in the new order, so the later steps see the same spread of values as before.
function detailRerank(dq, idx, d) {
  const { Q, qo } = dq, nq = Q.length, ne = examples.length;
  const M = idx.map(i => detailColumn(dq, i));
  const b = new Float64Array(nq);
  for (const col of M) for (let q = 0; q < nq; q++) b[q] += col[q];
  const z = Array.from({ length: nq }, (_, q) => {
    const best = new Float64Array(ne).fill(-Infinity);   // best match of unit q among each other example's units
    for (let u = 0; u < nq; u++) if (qo[u] !== qo[q]) best[qo[u]] = Math.max(best[qo[u]], dot(Q[q], Q[u]));
    let c = 0; for (let k = 0; k < ne; k++) if (k !== qo[q]) c += best[k];
    return D_BETA * (c / Math.max(1, ne - 1) - b[q] / M.length);
  });
  const zm = Math.max(...z), w = z.map(v => Math.exp(v - zm)), ws = w.reduce((a, v) => a + v, 0);
  const sd = M.map(col => { let t = 0; for (let q = 0; q < nq; q++) t += w[q] / ws * col[q]; return t; });
  detWeights = { dq, w: w.map(v => v / ws) };
  const cand = idx.map((_, j) => j).filter(j => d[j] > -1e8).sort((a, c) => d[c] - d[a] || a - c);
  const rd = new Map(cand.map((j, r) => [j, r]));
  const rs = new Map([...cand].sort((a, c) => sd[c] - sd[a] || rd.get(a) - rd.get(c)).map((j, r) => [j, r]));
  const now = [...cand].sort((a, c) => (rd.get(a) + D_LAM * rs.get(a)) - (rd.get(c) + D_LAM * rs.get(c)) || a - c);
  const out = Float32Array.from(d);
  now.forEach((j, r) => { out[j] = d[cand[r]]; });
  return out;
}

function rank() {
  order = []; winBuilding = new Map(); detWeights = null; matchPct = new Map();
  if (!scan || !examples.length) return;
  const q = queryVector();
  const exEmbs = examples.map(e => e.emb), selfEmbs = examples.map(e => e.whole || e.emb);
  const idx = [], rows = [];
  for (let i = 0; i < scan.keys.length; i++) {
    const key = scan.keys[i];
    if (marks.no.has(key)) continue;                                  // marked "no": leaves the results
    const row = scan.embs.subarray(i * DIM, (i + 1) * DIM);
    if (selfEmbs.some(e => dot(e, row) >= 0.995)) continue;            // an example photo itself is never a result
    idx.push(i); rows.push(row);
  }
  // First ranking: examples' prototype + diffusion. After marking (mirrors feedback_scores in eval/run.py): half that ranking,
  // half a feedback score (prototype with yes added and no pushed away, plus half of nearest-yes minus nearest-no), each z-scored.
  // Per building (mirrors scorer() in eval/pb_eval.py): a photo's score is its best unit, the whole photo or one of its building crops
  // from pass 2 (a crop counts DELTA less); diffusion then runs on each photo's best unit.
  const p0 = normalize(mean(exEmbs));
  const s0 = new Float32Array(rows.length);
  idx.forEach((i, j) => {
    let best = dot(rows[j], p0), bk = -1;
    const c = scan.crops?.[i];
    if (c) for (let k = 0; k < c.length / DIM; k++) {
      const u = c.subarray(k * DIM, (k + 1) * DIM), v = dot(u, p0) - DELTA;
      if (v > best) { best = v; rows[j] = u; bk = k; }
    }
    s0[j] = best; winBuilding.set(i, bk);
  });
  let d = diffuse(rows, s0);
  const dq = detailQuery();
  detailOn = !!dq;
  if (dq) d = detailRerank(dq, idx, d);
  let s = Float32Array.from(s0, (v, j) => d[j] > -1e8 ? d[j] + 10 : v);   // diffused candidates first, the rest by plain score
  if (marks.yes.size || marks.no.size) {
    const yes = [...marks.yes.values()].map(m => m.emb), no = [...marks.no.values()].map(m => m.emb);
    const fb = Float32Array.from(rows, r => dot(r, q)
      + (yes.length ? 0.5 * Math.max(...yes.map(y => dot(r, y))) : 0)
      - (no.length ? 0.5 * Math.max(...no.map(n => dot(r, n))) : 0));
    const z = (arr, ok) => { const v = arr.filter((_, j) => ok(j)); const m = v.reduce((a, b) => a + b, 0) / v.length;
      const sd = Math.sqrt(v.reduce((a, b) => a + (b - m) ** 2, 0) / v.length) + 1e-9; return Float32Array.from(arr, x => (x - m) / sd); };
    const zf = z(fb, () => true), zb = z(d, j => d[j] > -1e8);
    const floor = Math.min(...zf) - 1;
    s = Float32Array.from(zf, (v, j) => 0.5 * v + 0.5 * (d[j] > -1e8 ? zb[j] : floor));
  }
  order = idx.map((_, j) => j).sort((a, b) => s[b] - s[a]).map(j => idx[j]);
  const tab = MATCH[Math.min(4, examples.length)], own = new Map(idx.map((i, j) => [i, pctOf(tab, s0[j])]));
  let lo = 100;
  for (const i of order) {   // never higher than a result above it; a photo marked yes shows its own number and lowers no other
    if (marks.yes.has(scan.keys[i])) { matchPct.set(i, own.get(i)); continue; }
    lo = Math.min(lo, own.get(i)); matchPct.set(i, lo);
  }
}

// ---------- percentage match (display only: read from the ranking's own numbers, changes nothing in it) ----------
// From the photo's best-unit score s0 alone (its cosine to the examples' mean; it does not depend on the rest of the folder), mapped to
// "of 100 photos with this score, this many were the searched style" by eval/match.py: isotonic fit on dev searches, with the style
// weighted to 1 photo in 100 of the folder, one table per number of examples (4 = four or more), capped at the share seen at the top
// on styles the fit had not seen (67-72%). Scores 0.00-0.95 in steps of 0.01. Shown as a running minimum down the order, so a number never rises below a higher-ranked result.
const MATCH = {
  1: [0,0,0,0,0,0,0,0,0,0,1,1,1,1,1,2,2,2,2,3,4,4,4,5,5,6,7,7,7,7,8,10,10,12,12,13,14,14,15,18,18,20,20,20,20,22,22,26,26,28,31,34,34,34,34,40,40,43,46,46,50,50,50,52,54,64,64,64,69,72,72,72,72,72,72,72,72,72,72,72,72,72,72,72,72,72,72,72,72,72,72,72,72,72,72,72],
  2: [0,0,0,0,0,0,0,0,0,0,0,0,1,1,1,1,1,2,2,2,2,2,3,3,4,4,5,5,6,7,8,8,9,9,11,11,13,13,13,15,16,16,16,20,20,20,23,24,24,24,31,31,32,32,35,35,38,45,45,46,49,49,51,51,59,61,61,61,62,67,67,67,71,71,71,71,71,71,71,71,71,71,71,71,71,71,71,71,71,71,71,71,71,71,71,71],
  3: [0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,1,1,1,1,1,2,2,2,2,3,3,4,4,4,6,6,7,7,8,9,9,11,12,13,14,15,15,16,18,19,20,20,22,22,24,28,28,29,33,33,33,36,36,36,43,44,48,52,52,52,57,58,62,62,62,63,66,70,70,70,71,71,71,71,71,71,71,71,71,71,71,71,71,71,71,71,71,71,71,71,71],
  4: [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,1,1,1,1,1,1,2,2,2,3,3,4,4,4,5,6,7,7,8,9,10,11,12,13,15,15,15,19,19,19,20,20,23,23,24,26,29,30,30,33,33,38,39,40,45,45,48,48,52,57,57,57,64,64,64,64,65,67,67,67,67,67,67,67,67,67,67,67,67,67,67,67,67,67,67,67,67,67,67,67]
};
let matchPct = new Map();
function pctOf(tab, v) {
  const g = Math.min(95, Math.max(0, v * 100)), i = Math.min(94, Math.floor(g));
  return tab[i] + (tab[i + 1] - tab[i]) * (g - i);
}

// ---------- what caused the match (display only: read from the ranking's own numbers, changes nothing in it) ----------
// A photo's unit that won: with detail matching on, the unit (whole photo or detail crop) that the most weight of the examples' units
// picked as its best match, when that is a detail; otherwise the building crop that set the photo's score, or the whole photo.
// Null until the detailed scan has checked the photo, so nothing is shown that could change once it does.
let winBuilding = new Map(), detWeights = null;
const DETAIL_NAME = ['a column top', 'a window', 'an architectural detail'];
function matchOf(i) {
  const g = scan.geo?.[i];
  if (!g) return null;
  const d = scan.det[i];
  if (detailOn && detWeights && d) {
    const { dq: { Q }, w } = detWeights, units = [scan.embs.subarray(i * DIM, (i + 1) * DIM)];
    for (let u = 0; u < d.length / DIM; u++) units.push(d.subarray(u * DIM, (u + 1) * DIM));
    const acc = new Float64Array(units.length);
    Q.forEach((q, k) => { let bu = 0, bv = -Infinity; units.forEach((u, n) => { const v = dot(q, u); if (v > bv) { bv = v; bu = n; } }); acc[bu] += w[k]; });
    let top = 0; acc.forEach((v, n) => { if (v > acc[top]) top = n; });
    if (top > 0) { const b = g.d[top - 1]; return { kind: 'detail', box: b, W: g.W, H: g.H, name: DETAIL_NAME[b[5]] || 'a detail' }; }
  }
  const k = winBuilding.get(i) ?? -1;
  if (!(k >= 0 && g.b[k])) return { kind: 'whole', W: g.W, H: g.H };
  return boxShown(g.b[k], g.W, g.H) ? { kind: 'building', box: g.b[k], W: g.W, H: g.H } : { kind: 'part', W: g.W, H: g.H };
}
// A building box is drawn only when it covers at least 5% of the photo and is not a strip under 15% wide along its edge. On 133 boxes
// from street photos, 118 were on a building; of the 107 this rule keeps, 101 are (the 26 it drops held 9 trees, walls or blurred
// strips and 17 buildings). eval/match_box.py, labels by a blind reader.
function boxShown(b, W, H) {
  const w = (b[2] - b[0]) / W, h = (b[3] - b[1]) / H, edge = Math.min(b[0] / W, b[1] / H, 1 - b[2] / W, 1 - b[3] / H) < 0.01;
  return w * h >= 0.05 && !(edge && Math.min(w, h) < 0.15);
}
const WHY = { building: 'Matched on this building', detail: 'Matched on this detail', whole: 'Matched on the whole photo', part: 'Matched on a small part' };
const OUT_OF_VIEW = { building: 'Open to see what matched', detail: 'Open to see what matched' };   // the box is mostly cropped out of the tile
function whySentence(m) {
  if (!m) return 'The detailed scan has not checked this photo yet, so for now it is matched on the whole photo.';
  if (m.kind === 'building') return 'Matched on the outlined building. It looks more like your examples than the photo as a whole or any other building in it.';
  if (m.kind === 'part') return 'Matched on a small part of the photo. It is too small or too close to the edge to outline reliably, so no box is drawn.';
  if (m.kind === 'detail') return `Matched on the outlined detail. The finder took it for ${m.name}, and it looks like the details in your examples.`;
  return 'Matched on the whole photo. No single building or detail in it matched your examples better than the photo as a whole.';
}
// The box in percent of a frame of aspect A that shows the photo with object-fit: cover (A = the photo's own aspect: no crop)
function causeBox(el, m, A) {
  const a = m.W / m.H, sx = Math.max(1, a / A), sy = Math.max(1, A / a);   // how much larger than the frame the shown photo is
  const [x0, y0, x1, y1] = m.box, X = v => (v / m.W * sx - (sx - 1) / 2) * 100, Y = v => (v / m.H * sy - (sy - 1) / 2) * 100;
  Object.assign(el.style, { left: `${X(x0)}%`, top: `${Y(y0)}%`, width: `${X(x1) - X(x0)}%`, height: `${Y(y1) - Y(y0)}%` });
  const vis = (Math.min(100, X(x1)) - Math.max(0, X(x0))) * (Math.min(100, Y(y1)) - Math.max(0, Y(y0)));
  return vis > 0 && vis >= 0.5 * (X(x1) - X(x0)) * (Y(y1) - Y(y0));   // at least half of it is in view
}

// ---------- rendering ----------
function renderExamples() {
  const box = $('refs');
  [...box.querySelectorAll('.ref')].forEach(n => n.remove());
  examples.forEach(e => {
    const d = document.createElement('div');
    d.className = 'ref'; d.dataset.testid = 'example';
    d.innerHTML = `<img alt=""><button title="Remove" data-testid="example-remove">×</button>`;
    const img = d.querySelector('img'), n = e.outline?.boxes.length, c = e.outline ? chosen(e) : 0;
    img.src = urlOf(c ? previewsOf(e)[0] : e.thumb);
    if (e.outline) {   // the buildings are found: the photo opens the chooser, and a tag says what the search uses
      img.classList.add('pickable'); img.title = 'Choose the building you mean in this photo';
      img.onclick = () => openPicker(e);
      const t = document.createElement('span'); t.className = 'tag' + (c ? ' on' : ''); t.dataset.testid = 'example-tag';
      t.textContent = c ? (c === 1 ? 'One building' : `${c} buildings`) : 'Whole photo';
      t.title = c ? 'The search uses only the chosen building' + (c === 1 ? '' : 's') : 'The search uses the whole photo';
      d.append(t);
    }
    d.querySelector('button').onclick = () => { examples = examples.filter(x => x !== e); if (pickFor === e) closePicker(false); renderExamples(); refresh(true); };
    box.insertBefore(d, $('drop'));
  });
  $('saveProfile').disabled = !examples.length;
  pickNote();
}

function renderResults(reset) {
  const grid = $('grid');
  if (reset) { grid.textContent = ''; shown = 0; }
  const ready = scan && examples.length;
  $('empty').hidden = !!ready;
  $('count').textContent = ready ? `${order.length.toLocaleString()} photos ranked from ${scan.name}` : 'No results yet';
  $('markInfo').textContent = ready ? `You marked ${marks.yes.size} as yes and ${marks.no.size} as no.` : '';
  const end = Math.min(order.length, reset ? Math.max(PAGE, shown) : shown + PAGE);
  for (let r = shown; r < end; r++) {
    const i = order[r], key = scan.keys[i], meta = scan.meta[i];
    const t = document.createElement('div');
    t.className = 'tile' + (marks.yes.has(key) ? ' yes' : '') + (saved.has(key) ? ' saved' : '');
    t.dataset.testid = 'result'; t.dataset.key = key; t.dataset.name = meta.path; t.dataset.rank = r + 1;
    t.innerHTML = `<img alt=""><span class="rank">#${r + 1}</span><div class="mark"><button class="y ${marks.yes.has(key) ? 'on' : ''}" data-testid="mark-yes" title="Yes, this is the style">✓</button><button class="fav ${saved.has(key) ? 'on' : ''}" data-testid="save" title="Save, to copy to a folder later">${saved.has(key) ? '\u2665' : '\u2661'}</button><button class="n" data-testid="mark-no" title="No, not this style">✗</button></div>`;
    t.querySelector('img').src = urlOf(meta.thumb);
    const pc = Math.round(matchPct.get(i) ?? 0), pe = document.createElement('span');
    pe.className = 'pct'; pe.dataset.testid = 'match'; pe.dataset.pct = pc; pe.textContent = `${pc}% match`;
    pe.title = `In our tests, about ${pc} in 100 photos this close to the examples were the same style. A low number means the photo `
      + 'does not look much like your examples, even if it is near the top. A result never shows a higher number than the results above it, '
      + 'so some show less than their own. A photo you marked yes shows its own number.';
    t.append(pe);
    const m = matchOf(i);
    if (m) {
      t.dataset.match = m.kind;
      let title = whySentence(m);
      let label = WHY[m.kind];
      if (m.box) { const c = document.createElement('div'); c.className = 'cause'; t.querySelector('img').after(c);
        if (!causeBox(c, m, 3 / 2)) { title += ' Most of it is cut off in this preview. Open the photo to see all of it.'; label = OUT_OF_VIEW[m.kind]; } }
      const w = document.createElement('span'); w.className = 'why' + (m.kind === 'whole' || m.kind === 'part' ? ' whole' : ''); w.textContent = label; t.append(w);
      t.title = title;
    }
    t.onclick = () => openLight(key);
    t.querySelector('.y').onclick = e => { e.stopPropagation(); mark(key, i, 'yes'); };
    t.querySelector('.n').onclick = e => { e.stopPropagation(); mark(key, i, 'no'); };
    t.querySelector('.fav').onclick = e => { e.stopPropagation(); toggleSave(key); };
    grid.append(t);
  }
  shown = end;
  $('more').hidden = !(ready && shown < order.length);
  renderSaveBar();
}

let detailOn = false;
function refresh(reset = true) { rank(); renderResults(reset); exampleNote(); }

// ---------- the examples' details (the same detector as pass 2, started with pass 2 or for a folder that has detail crops) ----------
function exampleNote(text) {
  const el = $('exampleNote');
  if (text === undefined) {
    const looking = examples.some(e => e.detecting), all = examples.length && examples.every(e => e.det);
    text = looking ? 'Looking for details in your examples, such as column tops and windows. The results may change a little when this is done.'
      : !all ? ''
      : !examplesQualify() ? 'Your examples are matched building by building. Close-ups of one detail, or photos with clear column tops, are also matched detail by detail.'
      : detailOn ? 'Your examples show clear details, such as column tops, so the results are also matched detail by detail.'
      : 'Your examples show clear details, such as column tops. The results are matched detail by detail once the detailed scan has checked this folder.';
  }
  el.textContent = text; el.hidden = !text;
}
const summarize = r => { const area = r.W * r.H, kb = r.det.boxes;
  return { cap: Math.max(0, ...kb.filter(b => b[5] === 0).map(b => b[4])), share: Math.max(0, ...kb.map(b => (b[2] - b[0]) * (b[3] - b[1]) / area)), embs: r.det.embs, boxes: kb }; };
async function detectExamples() {
  const todo = examples.filter(e => !e.det && e.file && !e.detecting);
  if (!todo.length || !allowed || (!detector && !pass2Active && (scanning || !scan?.detN))) return;   // no folder to use them on yet: they are found with pass 2
  todo.forEach(e => { e.detecting = true; }); exampleNote();
  try { await startDetector(); } catch { todo.forEach(e => { e.detecting = false; }); exampleNote(); return; }
  const jobs = todo.map(e => ({ id: ++jobId, file: e.file, e }));
  const all = Promise.all(jobs.map(j => new Promise(res => detWaiting.set(j.id, r => { detWaiting.delete(j.id); j.e.detecting = false; if (!r.failed) j.e.det = summarize(r); res(); }))));
  detector.postMessage({ type: 'detect', jobs: jobs.map(j => ({ id: j.id, file: j.file })) });
  await all;
  await persistProfile();
  refresh(true);
}

// ---------- choosing the building meant in an example photo ----------
// When the building finder is in this browser, each example photo is checked for buildings by a second copy of the detection worker that
// also makes each building's outline (detect-worker.js 'outline'; the folder's detailed scan never uses it, so it runs exactly as before).
// The user can then tap the building they mean: the example's fingerprint becomes that building alone, with everything outside its outline
// replaced by a plain colour (FILL, chosen on dev data: eval/results/v2/per-building.md). Without a choice the example is the whole photo,
// exactly as before. The second worker is closed when idle, so it holds no graphics memory while it is not needed.
const FILL = 'gray', OUTLINE_WAIT = 120000;   // a job not answered in two minutes (the worker or the graphics card stopped) has failed
let outliner = null, outlinerIdle = 0, outlineFail = null;
const outWaiting = new Map();
finderCached.then(c => { finderHere ||= c; });
function getOutliner() {
  clearTimeout(outlinerIdle);
  if (outliner) return outliner;
  outliner = new Worker('detect-worker.js', { type: 'module' });
  const failAll = () => { [...outWaiting.values()].forEach(f => f({ failed: true })); outliner?.terminate(); outliner = null; };
  outliner.onmessage = ({ data }) => {
    if (data.type === 'outline') outWaiting.get(data.id)?.(data);
    else if (data.type === 'error') failAll();   // could not load (for example, too little graphics memory): the examples stay whole photos
  };
  outliner.onerror = failAll;
  return outliner;
}
// Frees the outliner's graphics memory once its jobs are done
function closeOutliner() {
  return new Promise(res => { const tick = () => { if (outWaiting.size) return setTimeout(tick, 200); clearTimeout(outlinerIdle); outliner?.terminate(); outliner = null; res(); }; tick(); });
}
// Closes the detector while it has nothing to do, so the outliner has the graphics card to itself; false when a scan needs it
function freeDetector() {
  return new Promise(res => { const tick = () => {
    if (scanning || pass2Active || detStarting) return res(false);
    if (detWaiting.size || (detector && !detIsReady)) return setTimeout(tick, 200);
    if (detector) { detector.terminate(); detector = null; detReady = null; }
    res(true); }; tick(); });
}
async function outlineExamples() {
  const todo = examples.filter(e => e.file && !e.outline && !e.outlining && !e.outlineFailed);
  if (!PASS2 || !allowed || scanning || pass2Active || !todo.length) { pickNote(); return; }   // a scan running now is never slowed: called again when it ends
  await finderCached;
  if (!finderHere && !detReady) return;                           // the download has not started: called again when the finder is ready
  todo.forEach(e => { e.outlining = true; }); pickNote();
  const stop = () => { todo.forEach(e => { e.outlining = false; }); pickNote(); };
  if (!finderHere) { try { await detReady; } catch { return stop(); } }
  if (LOW_MEMORY && !(await freeDetector())) return stop();       // a scan started: called again when it ends
  const w = getOutliner();
  await Promise.all(todo.map(e => new Promise(res => {
    const id = ++jobId;
    const late = setTimeout(() => outWaiting.get(id)?.({ failed: true }), OUTLINE_WAIT);
    outWaiting.set(id, r => { clearTimeout(late); outWaiting.delete(id); e.outlining = false;
      if (r.failed) e.outlineFailed = true; else e.outline = { W: r.W, H: r.H, boxes: r.boxes, masks: r.masks, embs: r.embs[FILL], previews: r.previews };
      if (examples.includes(e)) { renderExamples(); offerPicker(); }
      res(); });
    w.postMessage({ type: 'outline', jobs: [{ id, file: e.file }], fills: [FILL], fail: outlineFail });
  })));
  if (todo.some(e => e.outlineFailed)) { outliner?.terminate(); outliner = null; }   // after a failure, start clean next time
  outlinerIdle = setTimeout(() => { if (!outWaiting.size && outliner) { outliner.terminate(); outliner = null; } }, 20000);
  persistProfile();
}
function pickNote() {
  const busy = examples.some(e => e.outlining), el = $('pickNote');
  const later = !busy && PASS2 && allowed && pass2Active && examples.some(e => e.file && !e.outline && !e.outlineFailed);
  const failed = examples.filter(e => e.outlineFailed).length;
  el.textContent = busy ? 'Finding the buildings in your example photos, so you can choose the one you mean.'
    : later ? 'When the detailed scan finishes, the buildings in your example photos are outlined, so you can choose the one you mean.'
    : failed ? `The buildings in ${failed === 1 ? 'one example photo' : `${failed} example photos`} could not be outlined on this computer, so ${failed === 1 ? 'it is' : 'they are'} searched as ${failed === 1 ? 'a whole photo' : 'whole photos'}.` : '';
  el.hidden = !el.textContent;
}
// The example's fingerprint: the mean of its chosen buildings' fingerprints (tapped outlines and drawn boxes), or the whole photo when
// nothing is chosen
function setPick(e, pick, boxes = e.boxes || []) {
  e.whole ||= e.emb;   // a fingerprint saved before this change keeps its whole photo here
  e.pick = pick; e.boxes = boxes; e.gen = (e.gen || 0) + 1;
  const embs = [...pick.map(k => e.outline.embs.subarray(k * DIM, (k + 1) * DIM)), ...boxes.map(b => b.emb)];
  e.emb = embs.length ? normalize(mean(embs)) : e.whole;
}
const chosen = e => (e.pick?.length || 0) + (e.boxes?.length || 0);
const previewsOf = e => [...(e.pick || []).map(k => e.outline.previews[k]), ...(e.boxes || []).map(b => b.preview)];
// A box the user drew: when it clearly frames a building the finder outlined (the boxes overlap by 60% or more), that outline is chosen;
// otherwise the box itself is the building, with everything outside it filled the same way as outside an outline, so it works on a
// building the finder missed. Its fingerprint comes from the page's style model, like every whole photo.
const iou = (a, b) => { const w = Math.min(a[2], b[2]) - Math.max(a[0], b[0]), h = Math.min(a[3], b[3]) - Math.max(a[1], b[1]);
  const i = w > 0 && h > 0 ? w * h : 0; return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i); };
async function boxBuilding(e, box) {
  const bmp = await createImageBitmap(e.file, { colorSpaceConversion: 'none' }), W = bmp.width, H = bmp.height;
  const [x0, y0, x1, y1] = region(box, W, H), sw = x1 - x0, sh = y1 - y0;   // only the square the style model sees is decoded
  const rc = new OffscreenCanvas(sw, sh), g = rc.getContext('2d', { willReadFrequently: true });
  g.drawImage(bmp, x0, y0, sw, sh, 0, 0, sw, sh); bmp.close();
  const im = g.getImageData(0, 0, sw, sh), px = im.data;
  for (let y = 0; y < sh; y++) for (let x = 0; x < sw; x++) {
    const p = (y * sw + x) * 4, X = x0 + x + 0.5, Y = y0 + y + 0.5;
    if (!(X >= box[0] && X < box[2] && Y >= box[1] && Y < box[3])) { px[p] = FILL_GRAY[0]; px[p + 1] = FILL_GRAY[1]; px[p + 2] = FILL_GRAY[2]; }
    px[p + 3] = 255;   // opaque, so a see-through PNG example keeps its colours
  }
  g.putImageData(im, 0, 0);
  const r = { sw, sh };
  const png = await rc.convertToBlob({ type: 'image/png' });   // lossless: the style model sees exactly these pixels
  const [res] = await embedFiles([new File([png], 'box.png', { type: 'image/png' })], false);
  if (!res) throw new Error('the box could not be read');
  const k = 160 / Math.max(r.sw, r.sh), pc = new OffscreenCanvas(Math.max(1, Math.round(r.sw * k)), Math.max(1, Math.round(r.sh * k)));
  pc.getContext('2d').drawImage(rc, 0, 0, pc.width, pc.height);
  return { box, emb: res.emb, preview: await pc.convertToBlob({ type: 'image/jpeg', quality: 0.85 }) };
}
// The example's details for the automatic detail weight: with a chosen building, only the details inside its outline count, and a
// detail's share is of the chosen building's square (the part of the photo its fingerprint sees), as the share of a whole photo before.
function exDet(e) {
  if (!e.det || !chosen(e) || !e.outline) return e.det;
  const { W, H, boxes, masks } = e.outline, kb = [], shares = [], embs = [];
  e.det.boxes.forEach((b, u) => {
    const cx = (b[0] + b[2]) / 2, cy = (b[1] + b[3]) / 2;
    const k = (e.pick || []).find(k => inMask(masks[k], cx, cy, W, H));
    const d = k === undefined ? (e.boxes || []).find(d => cx >= d.box[0] && cx < d.box[2] && cy >= d.box[1] && cy < d.box[3]) : null;
    if (k === undefined && !d) return;
    const [x0, y0, x1, y1] = region(d ? d.box : boxes[k], W, H);
    kb.push(b); shares.push((b[2] - b[0]) * (b[3] - b[1]) / ((x1 - x0) * (y1 - y0))); embs.push(e.det.embs.subarray(u * DIM, (u + 1) * DIM));
  });
  const out = new Float32Array(embs.length * DIM); embs.forEach((v, j) => out.set(v, j * DIM));
  return { cap: Math.max(0, ...kb.filter(b => b[5] === 0).map(b => b[4])), share: Math.max(0, ...shares), boxes: kb, embs: out };
}
// The chooser opens by itself for a photo with two or more buildings, once; any example photo opens it when clicked.
let pickFor = null, pickLabels = null, pickEdges = null, pickHover = -1;
function offerPicker() {
  if (pickFor) return;
  const e = examples.find(e => e.outline?.boxes.length >= 2 && !e.offered);
  if (e) openPicker(e);
}
function openPicker(e) {
  pickFor = e; e.offered = true; pickLabels = null; pickHover = -1;
  const img = $('pickImg');
  img.onload = () => drawPicker();
  img.src = urlOf(e.file);
  $('picker').hidden = false;
  pickTexts();
}
function closePicker(next = true) {
  pickFor = null; pickLabels = null;
  $('picker').hidden = true;
  if (next) { persistProfile(); offerPicker(); }
}
function pickTexts() {
  const e = pickFor, n = e.outline.boxes.length, c = chosen(e);
  $('pickTitle').textContent = 'Which building do you mean?';
  $('pickText').textContent = (c ? `The search now uses only the ${c === 1 ? 'chosen building' : `${c} chosen buildings`}, cut out from the rest of the photo. Tap an outlined building to add or remove it, tap a box to remove it, or use the whole photo again.`
    : !n ? 'The building finder found no separate building in this photo, so the search uses the whole photo.'
    : n === 1 ? 'The building finder found one building in this photo, outlined below. Tap it to search with that building alone, without the sky, the street or anything around it.'
    : `The building finder found ${n} buildings in this photo, outlined below. Tap the building you are looking for, and the search will use only that building. You can choose more than one.`)
    + ' To choose any other building, drag a box around it.' + (e.measuring ? ' Reading the box you drew…' : '');
  $('pickUseText').textContent = c ? 'The search uses:' : 'The search uses the whole photo:';
  const use = $('pickUse'); use.textContent = '';
  for (const b of c ? previewsOf(e) : [e.thumb]) { const i = document.createElement('img'); i.alt = ''; i.src = urlOf(b); use.append(i); }
  $('pickWhole').hidden = !c;
}
// Each pixel of the drawn photo gets the building it belongs to (the smallest outline that holds it, so a building in front of a larger
// one can be tapped), computed once per size; the outlines are the edges between those regions.
function drawPicker() {
  const e = pickFor; if (!e) return;
  const img = $('pickImg'), cv = $('pickCanvas'), dpr = window.devicePixelRatio || 1;
  const cw = Math.max(1, Math.round(img.clientWidth * dpr)), ch = Math.max(1, Math.round(img.clientHeight * dpr));
  const { W, H, boxes, masks } = e.outline;
  if (!pickLabels || cv.width !== cw || cv.height !== ch) {
    cv.width = cw; cv.height = ch;
    const order = boxes.map((b, k) => k).sort((a, b) => masks[a].reduce((t, v) => t + v, 0) - masks[b].reduce((t, v) => t + v, 0));
    pickLabels = new Int8Array(cw * ch).fill(-1);
    for (let y = 0; y < ch; y++) for (let x = 0; x < cw; x++) {
      const px = (x + 0.5) * W / cw, py = (y + 0.5) * H / ch;
      for (const k of order) if (inMask(masks[k], px, py, W, H)) { pickLabels[y * cw + x] = k; break; }
    }
    const L = pickLabels, r = Math.max(1, Math.round(1.5 * dpr));
    pickEdges = new Uint8Array(cw * ch);
    for (let y = 0; y < ch; y++) for (let x = 0; x < cw; x++) {
      const k = L[y * cw + x];
      if (k >= 0) for (let dy = -r; dy <= r; dy++) for (let dx = -r; dx <= r; dx++) {
        const xx = x + dx, yy = y + dy;
        if (xx < 0 || yy < 0 || xx >= cw || yy >= ch || L[yy * cw + xx] !== k) { pickEdges[y * cw + x] = 1; dy = r + 1; break; }
      }
    }
  }
  const L = pickLabels, pick = e.pick || [], any = chosen(e) > 0, im = new ImageData(cw, ch), d = im.data;
  const rects = (e.boxes || []).map(b => [b.box[0] * cw / W, b.box[1] * ch / H, b.box[2] * cw / W, b.box[3] * ch / H]);
  for (let i = 0; i < cw * ch; i++) {
    const x = i % cw, y = (i - x) / cw, inBox = rects.some(r => x >= r[0] && x < r[2] && y >= r[1] && y < r[3]);
    const k = L[i], on = (k >= 0 && pick.includes(k)) || inBox, o = i * 4;
    if (pickEdges[i]) { if (on) { d[o] = 251; d[o + 1] = 191; d[o + 2] = 36; d[o + 3] = 255; } else { d[o] = d[o + 1] = d[o + 2] = 255; d[o + 3] = 230; } }
    else if (any && !on) d[o + 3] = 120;                                                  // outside the chosen buildings: dimmed
    else if (k >= 0 && !on) { d[o] = d[o + 1] = d[o + 2] = 255; d[o + 3] = k === pickHover ? 90 : 40; }   // a building that can be chosen
  }
  const g = cv.getContext('2d');
  g.putImageData(im, 0, 0);
  g.lineWidth = Math.max(2, Math.round(2 * dpr));
  g.strokeStyle = 'rgb(251,191,36)'; g.setLineDash([]);
  for (const r of rects) g.strokeRect(r[0], r[1], r[2] - r[0], r[3] - r[1]);
  if (drag?.moved) {   // the box being drawn
    const b = cv.getBoundingClientRect(), sx = cw / b.width, sy = ch / b.height;
    g.setLineDash([6 * dpr, 4 * dpr]); g.strokeStyle = '#fff';
    g.strokeRect(Math.min(drag.x0, drag.x1) * sx, Math.min(drag.y0, drag.y1) * sy, Math.abs(drag.x1 - drag.x0) * sx, Math.abs(drag.y1 - drag.y0) * sy);
  }
}
const labelAt = ev => { const cv = $('pickCanvas'), b = cv.getBoundingClientRect();
  const x = Math.floor((ev.clientX - b.left) / b.width * cv.width), y = Math.floor((ev.clientY - b.top) / b.height * cv.height);
  return pickLabels && x >= 0 && y >= 0 && x < cv.width && y < cv.height ? pickLabels[y * cv.width + x] : -1; };
// A tap chooses or drops the outlined building under it, or drops the drawn box under it; a drag of more than a few pixels draws a box.
let drag = null;
const pickChanged = e => { if (pickFor === e) { drawPicker(); pickTexts(); } else persistProfile(); renderExamples(); refresh(true); };
const local = ev => { const b = $('pickCanvas').getBoundingClientRect(); return [ev.clientX - b.left, ev.clientY - b.top, b.width, b.height]; };
$('pickCanvas').onpointerdown = ev => {
  if (!pickFor || drag || (ev.pointerType === 'mouse' && ev.button !== 0)) return;   // a second finger is ignored
  const [x, y] = local(ev);
  ev.preventDefault();   // no text selection or page scroll while drawing
  $('pickCanvas').setPointerCapture(ev.pointerId);
  drag = { id: ev.pointerId, x0: x, y0: y, x1: x, y1: y, moved: false };
};
$('pickCanvas').onpointermove = ev => {
  if (drag) { if (ev.pointerId !== drag.id) return; const [x, y] = local(ev); drag.x1 = x; drag.y1 = y; if (Math.hypot(x - drag.x0, y - drag.y0) > 8) drag.moved = true; if (drag.moved) drawPicker(); return; }
  const k = labelAt(ev); if (k !== pickHover) { pickHover = k; drawPicker(); }
};
$('pickCanvas').onpointerleave = () => { if (!drag) { pickHover = -1; drawPicker(); } };
$('pickCanvas').onpointercancel = ev => { if (drag?.id === ev.pointerId) { drag = null; drawPicker(); } };
$('pickCanvas').onpointerup = async ev => {
  const d = drag, e = pickFor;
  if (!d || d.id !== ev.pointerId) return;
  drag = null; if (!e) return;
  const [, , bw, bh] = local(ev), { W, H, boxes } = e.outline;
  if (!d.moved) {   // a tap
    const px = d.x0 / bw * W, py = d.y0 / bh * H;
    const hit = (e.boxes || []).filter(b => px >= b.box[0] && px < b.box[2] && py >= b.box[1] && py < b.box[3])
      .sort((a, b) => (a.box[2] - a.box[0]) * (a.box[3] - a.box[1]) - (b.box[2] - b.box[0]) * (b.box[3] - b.box[1]))[0];
    if (hit) { setPick(e, e.pick || [], e.boxes.filter(b => b !== hit)); return pickChanged(e); }
    const k = labelAt(ev);
    if (k < 0) return;
    setPick(e, e.pick?.includes(k) ? e.pick.filter(x => x !== k) : [...(e.pick || []), k].sort((a, b) => a - b));
    return pickChanged(e);
  }
  const box = [Math.min(d.x0, d.x1) / bw * W, Math.min(d.y0, d.y1) / bh * H, Math.max(d.x0, d.x1) / bw * W, Math.max(d.y0, d.y1) / bh * H]
    .map((v, j) => Math.round(Math.min(j % 2 ? H : W, Math.max(0, v))));
  if (box[2] - box[0] < 0.03 * W || box[3] - box[1] < 0.03 * H) return drawPicker();   // too small to be a building
  let best = -1, bi = 0.6;
  boxes.forEach((b, k) => { const v = iou(box, b); if (v >= bi) { bi = v; best = k; } });
  if (best >= 0) { if (!e.pick?.includes(best)) setPick(e, [...(e.pick || []), best].sort((a, b) => a - b)); return pickChanged(e); }
  const gen = e.gen || 0; let b;
  e.measuring = (e.measuring || 0) + 1; pickTexts();
  try { b = await boxBuilding(e, box); } catch (err) { console.warn('The box could not be measured:', err); }
  e.measuring--;
  // dropped when the example was removed or its choice changed meanwhile (another tap, or "Use the whole photo")
  if (b && examples.includes(e) && (e.gen || 0) === gen) { setPick(e, e.pick || [], [...(e.boxes || []), b]); return pickChanged(e); }
  if (pickFor === e) { drawPicker(); pickTexts(); }
};
$('pickWhole').onclick = () => { setPick(pickFor, [], []); renderExamples(); refresh(true); closePicker(); };
$('pickDone').onclick = () => closePicker();
$('pickClose').onclick = () => closePicker();
new ResizeObserver(() => { if (pickFor) drawPicker(); }).observe($('pickImg'));

function mark(key, i, kind) {
  const emb = scan.embs.slice(i * DIM, (i + 1) * DIM);
  const other = kind === 'yes' ? 'no' : 'yes';
  marks[other].delete(key);
  if (marks[kind].has(key)) marks[kind].delete(key); else marks[kind].set(key, { emb });
  refresh(true);
  persistProfile();
}

$('more').onclick = () => renderResults(false);
// The button stays as a fallback; scrolling near it loads the next page on its own.
// The observer fires only when the button crosses the margin, so keep loading while it is still near after a page.
const nearMore = () => !$('more').hidden && $('more').getBoundingClientRect().top < innerHeight + 800;
new IntersectionObserver(es => {
  if (!es[0].isIntersecting) return;
  for (let n = 0; n < 10 && nearMore(); n++) renderResults(false);
}, { rootMargin: '800px 0px' }).observe($('more'));

// ---------- lightbox ----------
let lightKey = '', plainView = false;
async function openLight(key) {
  lightKey = key; renderLightTools();
  const i = scan.keys.indexOf(key);
  let src = urlOf(scan.meta[i].thumb);
  const f = liveFiles.get(key);
  if (f) src = URL.createObjectURL(f);
  $('lightImg').src = src; $('lightbox').classList.add('open');
  const m = matchOf(i), c = $('lightCause');
  c.hidden = !m?.box;
  $('lightOutline').hidden = !m?.box;
  if (m?.box) causeBox(c, m, m.W / m.H);
  $('lightCap').textContent = whySentence(m);
}
$('lightbox').onclick = () => { $('lightbox').classList.remove('open'); lightKey = ''; };
function renderLightTools() {
  $('lightwrap').classList.toggle('plain', plainView);
  $('lightOutline').textContent = plainView ? 'Show outline (O)' : 'Hide outline (O)';
  $('lightSave').innerHTML = saved.has(lightKey) ? '&#9829; Saved (S)' : '&#9825; Save (S)';
}
$('lightOutline').onclick = e => { e.stopPropagation(); plainView = !plainView; renderLightTools(); };
$('lightSave').onclick = e => { e.stopPropagation(); toggleSave(lightKey); };
addEventListener('keydown', e => {
  if (!lightKey || e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.key === 'Escape') $('lightbox').onclick();
  else if (e.key === 'o' || e.key === 'O') $('lightOutline').onclick(e);
  else if (e.key === 's' || e.key === 'S') $('lightSave').onclick(e);
});

// ---------- saving matches and copying them to a folder ----------
async function toggleSave(key) {
  if (saved.has(key)) saved.delete(key); else saved.add(key);
  const t = [...$('grid').children].find(el => el.dataset.key === key);
  if (t) { t.classList.toggle('saved', saved.has(key)); const b = t.querySelector('.fav'); b.classList.toggle('on', saved.has(key)); b.textContent = saved.has(key) ? '\u2665' : '\u2661'; }
  if (lightKey === key) renderLightTools();
  renderSaveBar();
  const rec = await store.get('scans', scan.id);
  if (rec) await store.put('scans', scan.id, { ...rec, saved: [...saved] });
}
const abovePct = () => { const p = +$('copyPct').value || 0; return order.filter(i => (matchPct.get(i) ?? 0) >= p).map(i => scan.keys[i]); };
function renderSaveBar() {
  const ready = !!(scan && examples.length && order.length);
  $('saveBar').hidden = !ready;
  if (!ready) return;
  const n = [...saved].filter(k => scan.keys.includes(k)).length, m = abovePct().length;
  $('copySaved').textContent = `Copy ${n} saved photo${n === 1 ? '' : 's'}`;
  $('copySaved').disabled = !n || !canPickFolders;
  $('copyAbove').textContent = `Copy ${m.toLocaleString()} photo${m === 1 ? '' : 's'}`;
  $('copyAbove').disabled = !m || !canPickFolders;
}
$('copyPct').oninput = renderSaveBar;
$('copySaved').onclick = () => copyToFolder([...saved].filter(k => scan.keys.includes(k)));
$('copyAbove').onclick = () => copyToFolder(abovePct());

// The originals are only at hand for a folder chosen in this visit. For one scanned earlier, the user picks the folder again and
// each file is found by the same key the scan gave it (its path, size and date), so a changed file is not copied by mistake.
async function copyToFolder(keys) {
  let missing = keys.filter(k => !liveFiles.has(k));
  if (missing.length) {
    toast(`Choose the folder ${scan.name} again, so the original photos can be copied.`);
    const src = await window.showDirectoryPicker({ id: 'buildings' }).catch(() => null);
    if (!src) return;
    const items = [];
    await walk(src, '', items);
    for (const it of items) liveFiles.set(`${scan.id}\u0000${it.path}|${it.file.size}|${it.file.lastModified}`, it.file);
    missing = keys.filter(k => !liveFiles.has(k));
  }
  const dir = await window.showDirectoryPicker({ id: 'buildings-copy', mode: 'readwrite' }).catch(() => null);
  if (!dir) return;
  toast('Copying…');
  let added = 0, had = 0;
  for (const key of keys) {
    const f = liveFiles.get(key);
    if (!f) continue;
    const name = scan.meta[scan.keys.indexOf(key)].path.replaceAll('/', ' - ');   // photos in subfolders can share a name
    if (await dir.getFileHandle(name).then(() => true, () => false)) { had++; continue; }
    const out = await (await dir.getFileHandle(name, { create: true })).createWritable();
    await f.stream().pipeTo(out);
    added++;
  }
  toast(`Copied ${added} photo${added === 1 ? '' : 's'} to ${dir.name}.`
    + (had ? ` ${had} ${had === 1 ? 'was' : 'were'} already there.` : '')
    + (missing.length ? ` ${missing.length} could not be found in the folder you chose.` : ''));
}

// ---------- example photos ----------
async function addExamples(files) {
  files = [...files].filter(f => EXTS.test(f.name) || f.type.startsWith('image/'));
  if (!files.length) return;
  askToDownload();
  const res = await embedFiles(files, true);
  files.forEach((f, i) => { if (res[i]) examples.push({ id: crypto.randomUUID(), name: f.name, thumb: res[i].thumb, emb: res[i].emb, whole: res[i].emb, file: f, pick: [] }); });
  renderExamples(); refresh(true);
  detectExamples();
  outlineExamples();
}
$('refInput').onchange = e => { addExamples(e.target.files); e.target.value = ''; };
$('drop').ondragover = e => { e.preventDefault(); $('drop').classList.add('over'); };
$('drop').ondragleave = () => $('drop').classList.remove('over');
$('drop').ondrop = e => { e.preventDefault(); $('drop').classList.remove('over'); addExamples(e.dataTransfer.files); };

// ---------- profiles (saved in this browser only) ----------
async function persistProfile() {
  if (!profileName) return;
  await store.put('profiles', profileName, { name: profileName, examples: examples.map(({ detecting, outlining, ...e }) => e), yes: [...marks.yes].map(([k, v]) => [k, v.emb]), no: [...marks.no].map(([k, v]) => [k, v.emb]), updated: Date.now() });
}
async function refreshProfiles(select) {
  const all = await store.all('profiles');
  const sel = $('profileSelect');
  sel.innerHTML = '<option value="">Saved fingerprints…</option>' + [...all.keys()].sort().map(k => `<option>${k.replace(/&/g, '&amp;').replace(/</g, '&lt;')}</option>`).join('');
  if (select) sel.value = select;
  $('deleteProfile').disabled = !sel.value;
}
$('saveProfile').onclick = async () => {
  const name = $('profileName').value.trim();
  if (!name) return toast('Give the fingerprint a name first');
  profileName = name;
  await persistProfile();
  await refreshProfiles(name);
  toast(`Saved “${name}” in this browser`);
};
$('profileSelect').onchange = async e => {
  const name = e.target.value;
  $('deleteProfile').disabled = !name;
  if (!name) return;
  const p = await store.get('profiles', name);
  profileName = name; $('profileName').value = name;
  examples = p.examples; marks = { yes: new Map(p.yes), no: new Map(p.no) };
  [...marks.yes].forEach(([k, v]) => marks.yes.set(k, { emb: v })); [...marks.no].forEach(([k, v]) => marks.no.set(k, { emb: v }));
  renderExamples(); refresh(true);
  if (examples.length) askToDownload();
  detectExamples();   // a fingerprint saved before its examples' details were found
  closePicker(false); outlineExamples();
};
$('deleteProfile').onclick = async () => {
  const name = $('profileSelect').value;
  if (!name) return;
  await store.del('profiles', name);
  if (profileName === name) { profileName = ''; examples = []; closePicker(false); marks = { yes: new Map(), no: new Map() }; $('profileName').value = ''; renderExamples(); refresh(true); }
  await refreshProfiles();
  toast(`Deleted “${name}”`);
};

// ---------- scanning a folder ----------
async function walk(dir, prefix, out) {
  for await (const [name, handle] of dir.entries()) {
    if (handle.kind === 'directory') await walk(handle, prefix + name + '/', out);
    else if (EXTS.test(name)) out.push({ path: prefix + name, file: await handle.getFile() });
  }
}

async function scanFiles(name, items) {
  askToDownload();
  await modelReady;
  scanning = true;
  const scanId = name;
  const prev = new Map();
  for (const [k, v] of await store.all('photos')) if (k.startsWith(scanId + '\u0000')) prev.set(k, v);
  const keyOf = it => `${scanId}\u0000${it.path}|${it.file.size}|${it.file.lastModified}`;
  const todo = items.filter(it => !prev.has(keyOf(it)));
  const t0 = performance.now(), N = todo.length;
  scanRow(1, { state: N ? `Starting on ${N.toLocaleString()} photos. Working out how long this will take.` : '', pct: 0, mode: '' });
  scanRow(2, { state: 'Waiting for the quick scan to finish. Then it looks for each building and its details in every photo.', pct: 0, help: '', mode: 'wait' });
  const show1 = n => { if (n >= N) return; const el = (performance.now() - t0) / 1000;   // every 64 photos, a few seconds apart
    scanRow(1, { state: `Scanned ${n.toLocaleString()} of ${N.toLocaleString()} photos. ${fmtLeft((N - n) * el / n)}`, pct: n / N }); };
  for (let i = 0; i < N; i += 256) {
    const part = todo.slice(i, i + 256);
    const res = await embedFiles(part.map(p => p.file), true, d => show1(i + d));
    for (let j = 0; j < part.length; j++) if (res[j]) await store.put('photos', keyOf(part[j]), { path: part[j].path, size: part[j].file.size, emb: res[j].emb, thumb: res[j].thumb });
  }
  const secs = (performance.now() - t0) / 1000;
  scanRow(1, { state: todo.length ? `Finished ${todo.length.toLocaleString()} photos in ${fmtTook(secs)}. You can search now.` : `All ${items.length.toLocaleString()} photos were scanned on an earlier visit.`, pct: 1, mode: 'done' });
  scanning = false;
  items.forEach(it => liveFiles.set(keyOf(it), it.file));
  const had = await store.get('scans', scanId);   // keep what the user saved when the folder is scanned again
  await store.put('scans', scanId, { id: scanId, name, count: items.length, keys: items.map(keyOf), date: Date.now(), saved: had?.saved || [] });
  await refreshScans(scanId);
  await useScan(scanId, true);
  if (PASS2) pass2(scanId, items.map(it => ({ key: keyOf(it), file: it.file })));
  return { scanned: todo.length, secs };
}

// Pass 2, in the background: each photo of this folder not yet done gets its buildings found and fingerprinted, once (kept in
// IndexedDB). The ranking updates as photos finish; until a photo is reached it is ranked by its whole-photo fingerprint, as in pass 1.
let pass2Run = 0;
async function pass2(scanId, items) {
  const run = ++pass2Run;
  pass2Active = true;   // set at once, so the example outlines (outlineExamples) wait for this scan
  const todo = [];
  for (const it of items) if (!(await store.get('crops', it.key))) todo.push(it);
  window.__pass2 = { done: 0, total: todo.length, secs: 0, finished: !todo.length };
  if (!todo.length) { pass2Active = false; scanRow(2, { state: `All ${items.length.toLocaleString()} photos were checked on an earlier visit.`, pct: 1, help: DONE_HELP, mode: 'done' }); detectExamples(); outlineExamples(); return; }
  scanRow(2, { state: 'Getting ready to start.', pct: 0, help: 'A street photo with one matching building, or a photo with matching column tops, can move up once this scan reaches it. You can search while it runs.', mode: '' });
  pass2Active = true;
  if (!allowed) {   // the user has not agreed to the download yet: wait here, with the same button in this row
    pass2Waiting++;
    scanRow(2, { state: 'Waiting for the building finder download.', pct: 0, help: 'This scan needs the building finder, a 1.2 GB download that this browser keeps for next time. Until it runs, every photo is matched as a whole.', mode: 'wait' });
    consentUI();
    await allowedP;
    pass2Waiting--; consentUI();
    if (run !== pass2Run) return;
    scanRow(2, { state: 'Getting ready to start.', pct: 0, help: 'A street photo with one matching building, or a photo with matching column tops, can move up once this scan reaches it. You can search while it runs.', mode: '' });
  }
  detectExamples();   // called first, so the examples' photos are queued in the worker ahead of the folder's
  try { await startDetector(); } catch { pass2Active = false; outlineExamples(); return; }
  const t0 = performance.now(), N = todo.length;
  scanRow(2, { state: `Starting on ${N.toLocaleString()} photos. Working out how long this will take.`, pct: 0, help: 'The results update as it goes, and you can search and mark photos while it runs. Keep this tab open.', mode: '' });
  // The worker queues what it is sent, so two batches stay in flight and it never waits for this thread. Each photo is saved and
  // counted as it arrives. The time left leaves out the first photo, which also sets up the graphics card and is much slower.
  let done = 0, sinceRank = 0, t1 = 0;
  const finish = async (it, r) => {
    if (!r.failed) {   // an unreadable photo stays ranked by its whole-photo fingerprint and is tried again next visit
      await store.put('crops', it.key, { boxes: r.boxes, embs: r.embs, det: r.det, W: r.W, H: r.H });
      if (scan?.id === scanId) { const at = scan.keys.indexOf(it.key);
        if (at >= 0) { scan.crops[at] = r.embs.length ? r.embs : null; scan.det[at] = r.det.embs.length ? r.det.embs : null; scan.geo[at] = geoOf(r); scan.detN++; mCache.cols.delete(at); } }
    }
    if (run !== pass2Run) return;
    done++; sinceRank++;
    const now = performance.now(), secs = (now - t0) / 1000;
    if (done === 1) t1 = now;
    const rate = done > 1 ? (now - t1) / 1000 / (done - 1) : 0;
    if (done < N) scanRow(2, { state: `Checked ${done.toLocaleString()} of ${N.toLocaleString()} photos. ${done > 8 ? fmtLeft((N - done) * rate) : 'Working out how long the rest will take.'}`, pct: done / N });
    else { scanRow(2, { state: `Finished ${N.toLocaleString()} photos in ${fmtTook(secs)}.`, pct: 1, help: DONE_HELP, mode: 'done' }); pass2Active = false; outlineExamples(); }
    window.__pass2 = { done, total: N, secs, finished: done >= N };
    if (scan?.id === scanId && (sinceRank >= 64 || done >= N)) { sinceRank = 0; refresh(true); }
  };
  const send = part => {
    const jobs = part.map(it => ({ id: ++jobId, file: it.file }));
    const all = Promise.all(jobs.map((j, k) => new Promise(res => detWaiting.set(j.id, r => { detWaiting.delete(j.id); res(finish(part[k], r)); }))));
    detector.postMessage({ type: 'detect', jobs });
    return all;
  };
  let inFlight = send(todo.slice(0, 8));
  for (let i = 8; i < N && run === pass2Run; i += 8) { const next = send(todo.slice(i, i + 8)); await inFlight; inFlight = next; }
  await inFlight;
}

// A photo's boxes for the display: the photo's size, its building boxes and its detail boxes, in the order of their fingerprints
const geoOf = c => c?.W ? { W: c.W, H: c.H, b: c.boxes, d: c.det?.boxes || [] } : null;
const DONE_HELP = 'Every photo is now compared building by building and detail by detail.';
async function useScan(id, live = false) {
  const rec = await store.get('scans', id);
  if (!rec) { scan = null; refresh(true); return; }
  const embs = new Float32Array(rec.keys.length * DIM), meta = [], crops = [], det = [], geo = [];
  let p2done = 0, detN = 0;
  for (let i = 0; i < rec.keys.length; i++) {
    const p = await store.get('photos', rec.keys[i]);
    embs.set(p.emb, i * DIM); meta.push({ path: p.path, size: p.size, thumb: p.thumb });
    const c = await store.get('crops', rec.keys[i]);
    crops.push(c && c.embs.length ? c.embs : null);
    det.push(c?.det?.embs.length ? c.det.embs : null);
    geo.push(geoOf(c));
    if (c) p2done++;
    if (c?.det) detN++;
  }
  if (!live) {   // a folder scanned on an earlier visit: say how far each scan got
    const n = rec.keys.length, all = p2done >= n;
    scanRow(1, { state: `All ${n.toLocaleString()} photos are scanned.`, pct: 1, mode: 'done' });
    scanRow(2, all ? { state: `All ${n.toLocaleString()} photos are checked.`, pct: 1, help: DONE_HELP, mode: 'done' }
      : { state: `Checked ${p2done.toLocaleString()} of ${n.toLocaleString()} photos so far.`, pct: p2done / n, help: 'This scan is paused. Choose this folder again to finish it. Until then, photos it has not reached are ranked by the quick scan.', mode: 'wait' });
  }
  scan = { id, name: rec.name, keys: rec.keys, embs, meta, crops, det, detN, geo };
  saved = new Set(rec.saved || []);
  mCache = { key: '', cols: new Map() };
  $('scanInfo').textContent = `${rec.count.toLocaleString()} photos scanned from ${rec.name}.`;
  $('scanInfo').dataset.count = rec.count;
  refresh(true);
  detectExamples();
}

async function refreshScans(select) {
  const all = await store.all('scans');
  const sel = $('scanSelect');
  sel.innerHTML = '<option value="">Scanned folders…</option>' + [...all.values()].map(s => `<option value="${s.id.replace(/"/g, '&quot;')}">${s.name.replace(/&/g, '&amp;').replace(/</g, '&lt;')} (${s.count})</option>`).join('');
  if (select) sel.value = select;
}
$('scanSelect').onchange = e => e.target.value && useScan(e.target.value);

$('chooseFolder').onclick = async () => {
  if (!canPickFolders) return $('folderInput').click();
  const handle = await window.showDirectoryPicker({ id: 'buildings' }).catch(() => null);
  if (!handle) return;
  const items = [];
  await walk(handle, '', items);
  $('scanInfo').textContent = `Reading ${items.length.toLocaleString()} photos from ${handle.name}…`;
  await scanFiles(handle.name, items);
};
$('folderInput').onchange = async e => {   // browsers without folder access, and the test harness
  const files = [...e.target.files].filter(f => EXTS.test(f.name));
  if (!files.length) return;
  const root = files[0].webkitRelativePath.split('/')[0] || 'Folder';
  const items = files.map(f => ({ path: f.webkitRelativePath.split('/').slice(1).join('/') || f.name, file: f }));
  $('scanInfo').textContent = `Reading ${items.length.toLocaleString()} photos from ${root}…`;
  const r = await scanFiles(root, items);
  window.__lastScan = r;
  e.target.value = '';
};

// ---------- start ----------
(async () => {
  await refreshProfiles();
  await refreshScans();
  const scans = await store.all('scans');
  if (scans.size === 1) { const id = [...scans.keys()][0]; $('scanSelect').value = id; await useScan(id); }
  window.__app = { ready: modelReady, failOutline: k => { outlineFail = k; }, embedFiles: async fs => (await embedFiles(fs, false)).map(r => r && Array.from(r.emb)), crops: names => Object.fromEntries(names.map(n => { const i = scan.meta.findIndex(m => m.path === n || m.path.endsWith('/' + n)); const c = i >= 0 ? scan.crops[i] : null;
    return [n, c ? Array.from({ length: c.length / DIM }, (_, k) => Array.from(c.subarray(k * DIM, (k + 1) * DIM))) : []]; })), boxes: async names => Object.fromEntries(await Promise.all(names.map(async n => { const i = scan.meta.findIndex(m => m.path === n || m.path.endsWith('/' + n)); const c = i >= 0 ? await store.get('crops', scan.keys[i]) : null; return [n, c ? c.boxes : null]; }))), state: () => ({ examples: examples.length, order: order.map(i => scan.meta[i].path), marks: { yes: marks.yes.size, no: marks.no.size }, scan: scan?.name, provider, detail: detailOn,
      exampleDetails: examples.map(e => e.det ? { cap: e.det.cap, share: e.det.share, boxes: e.det.boxes } : null), detN: scan?.detN ?? 0,
      exampleDetailsUsed: examples.map(e => { const d = exDet(e); return d ? { cap: d.cap, share: d.share, n: d.boxes.length } : null; }),
      outlines: examples.map(e => e.outline ? { n: e.outline.boxes.length, boxes: e.outline.boxes, W: e.outline.W, H: e.outline.H, pick: e.pick || [] } : null),
      outlining: examples.some(e => e.outlining), picker: pickFor ? examples.indexOf(pickFor) : -1 }),
    // a point on the screen inside building k of the open chooser (the label pixel nearest the middle of that building's region)
    pickPoint: k => { const cv = $('pickCanvas'), b = cv.getBoundingClientRect(), w = cv.width, h = cv.height; let sx = 0, sy = 0, n = 0;
      for (let i = 0; i < w * h; i++) if (pickLabels[i] === k) { sx += i % w; sy += Math.floor(i / w); n++; }
      if (!n) return null; let best = -1, bd = Infinity; const mx = sx / n, my = sy / n;
      for (let i = 0; i < w * h; i++) if (pickLabels[i] === k && !pickEdges[i]) { const d = (i % w - mx) ** 2 + (Math.floor(i / w) - my) ** 2; if (d < bd) { bd = d; best = i; } }
      return { x: b.left + (best % w + 0.5) / w * b.width, y: b.top + (Math.floor(best / w) + 0.5) / h * b.height }; },
    examples: () => examples.map(e => ({ emb: Array.from(e.emb), whole: Array.from(e.whole || e.emb), pick: e.pick || [], boxes: (e.boxes || []).map(b => b.box) })),
    folder: () => scan.meta.map(m => m.path),
    why: n => order.slice(0, n).map(i => ({ path: scan.meta[i].path, ...matchOf(i) })),
    pct: n => order.slice(0, n).map(i => matchPct.get(i)),
    details: async names => Object.fromEntries(await Promise.all(names.map(async n => { const i = scan.meta.findIndex(m => m.path === n || m.path.endsWith('/' + n)); const c = i >= 0 ? await store.get('crops', scan.keys[i]) : null;
      return [n, c?.det ? { W: c.W, H: c.H, boxes: c.det.boxes, embs: Array.from({ length: c.det.embs.length / DIM }, (_, k) => Array.from(c.det.embs.subarray(k * DIM, (k + 1) * DIM))) } : null]; }))) };
})();
