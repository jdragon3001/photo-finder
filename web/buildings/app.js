import * as store from './store.js';

const $ = id => document.getElementById(id);
const EXTS = /\.(jpe?g|png|webp|avif|gif|bmp)$/i;
const canPickFolders = 'showDirectoryPicker' in window;
const BETA = 0.5, PAGE = 20, CHUNK = 64;   // the tested ranking: see eval/run.py
const DIM = 768;
const DELTA = 0;   // per-building rule chosen on dev data: eval/results/v2/per-building.md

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

// ---------- pass 2: building finder (SAM 3 + DINOv2 crops), started only after pass 1 so it never slows the first scan ----------
const PASS2 = new URLSearchParams(location.search).get('pass2') !== 'off';   // tests of pass 1 alone turn it off
let detector = null, detReady = null, loadT0 = 0;
const detWaiting = new Map();
function startDetector() {
  if (detector) return detReady;
  detector = new Worker('detect-worker.js', { type: 'module' });
  detReady = new Promise((res, rej) => {
    detector.onmessage = ({ data }) => {
      if (data.type === 'ready') res();
      else if (data.type === 'loading') {
        const p = data.progress, el = (performance.now() - (loadT0 ||= performance.now())) / 1000, mb = n => Math.round(n * 1205).toLocaleString();
        scanRow(2, { state: `Loading the building finder. ${mb(p)} of ${mb(1)} MB are loaded. ${p >= 0.05 && p < 1 ? fmtLeft(el * (1 - p) / p) : ''}`.trim(), pct: p,
          help: 'The first time, this downloads 1.2 GB. After that it loads from this browser in a few seconds. You can search while you wait.', mode: '' });
      }
      else if (data.type === 'preparing') scanRow(2, { state: 'Setting up the building finder on the graphics card. The scan starts in a few seconds.', pct: 0, help: 'This step takes a few seconds on every visit. You can search while you wait.', mode: '' });
      else if (data.type === 'boxes') detWaiting.get(data.id)?.(data);
      else if (data.type === 'error') { scanRow(2, { state: 'The detailed scan could not run.', pct: 0, help: `Something went wrong (${data.message}). The results from the quick scan still work.`, mode: 'wait' }); rej(new Error(data.message)); }
    };
  });
  detector.postMessage({ type: 'load' });
  return detReady;
}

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
let examples = [];      // { id, name, thumb(blob), emb }
let marks = { yes: new Map(), no: new Map() };   // photo key -> { emb }
let profileName = '';
let scan = null;        // { id, name, keys[], embs: Float32Array, meta: [{path, size, thumb}], crops: [Float32Array|null] (pass 2) }
let order = [], shown = 0;
const liveFiles = new Map();   // photo key -> File, only for the folder chosen in this visit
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

function rank() {
  order = [];
  if (!scan || !examples.length) return;
  const q = queryVector();
  const exEmbs = examples.map(e => e.emb);
  const idx = [], rows = [];
  for (let i = 0; i < scan.keys.length; i++) {
    const key = scan.keys[i];
    if (marks.no.has(key)) continue;                                  // marked "no": leaves the results
    const row = scan.embs.subarray(i * DIM, (i + 1) * DIM);
    if (exEmbs.some(e => dot(e, row) >= 0.995)) continue;              // an example photo itself is never a result
    idx.push(i); rows.push(row);
  }
  // First ranking: examples' prototype + diffusion. After marking (mirrors feedback_scores in eval/run.py): half that ranking,
  // half a feedback score (prototype with yes added and no pushed away, plus half of nearest-yes minus nearest-no), each z-scored.
  // Per building (mirrors scorer() in eval/pb_eval.py): a photo's score is its best unit, the whole photo or one of its building crops
  // from pass 2 (a crop counts DELTA less); diffusion then runs on each photo's best unit.
  const p0 = normalize(mean(exEmbs));
  const s0 = new Float32Array(rows.length);
  idx.forEach((i, j) => {
    let best = dot(rows[j], p0);
    const c = scan.crops?.[i];
    if (c) for (let k = 0; k < c.length / DIM; k++) {
      const u = c.subarray(k * DIM, (k + 1) * DIM), v = dot(u, p0) - DELTA;
      if (v > best) { best = v; rows[j] = u; }
    }
    s0[j] = best;
  });
  const d = diffuse(rows, s0);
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
}

// ---------- rendering ----------
function renderExamples() {
  const box = $('refs');
  [...box.querySelectorAll('.ref')].forEach(n => n.remove());
  examples.forEach(e => {
    const d = document.createElement('div');
    d.className = 'ref'; d.dataset.testid = 'example';
    d.innerHTML = `<img alt=""><button title="Remove" data-testid="example-remove">×</button>`;
    d.querySelector('img').src = urlOf(e.thumb);
    d.querySelector('button').onclick = () => { examples = examples.filter(x => x !== e); renderExamples(); refresh(true); };
    box.insertBefore(d, $('drop'));
  });
  $('saveProfile').disabled = !examples.length;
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
    t.className = 'tile' + (marks.yes.has(key) ? ' yes' : '');
    t.dataset.testid = 'result'; t.dataset.key = key; t.dataset.name = meta.path; t.dataset.rank = r + 1;
    t.innerHTML = `<img alt=""><span class="rank">#${r + 1}</span><div class="mark"><button class="y ${marks.yes.has(key) ? 'on' : ''}" data-testid="mark-yes" title="Yes, this is the style">✓</button><button class="n" data-testid="mark-no" title="No, not this style">✗</button></div>`;
    t.querySelector('img').src = urlOf(meta.thumb);
    t.onclick = () => openLight(key);
    t.querySelector('.y').onclick = e => { e.stopPropagation(); mark(key, i, 'yes'); };
    t.querySelector('.n').onclick = e => { e.stopPropagation(); mark(key, i, 'no'); };
    grid.append(t);
  }
  shown = end;
  $('more').hidden = !(ready && shown < order.length);
}

function refresh(reset = true) { rank(); renderResults(reset); }

function mark(key, i, kind) {
  const emb = scan.embs.slice(i * DIM, (i + 1) * DIM);
  const other = kind === 'yes' ? 'no' : 'yes';
  marks[other].delete(key);
  if (marks[kind].has(key)) marks[kind].delete(key); else marks[kind].set(key, { emb });
  refresh(true);
  persistProfile();
}

$('more').onclick = () => renderResults(false);

// ---------- lightbox ----------
async function openLight(key) {
  const i = scan.keys.indexOf(key);
  let src = urlOf(scan.meta[i].thumb);
  const f = liveFiles.get(key);
  if (f) src = URL.createObjectURL(f);
  $('lightImg').src = src; $('lightbox').classList.add('open');
}
$('lightbox').onclick = () => $('lightbox').classList.remove('open');

// ---------- example photos ----------
async function addExamples(files) {
  files = [...files].filter(f => EXTS.test(f.name) || f.type.startsWith('image/'));
  if (!files.length) return;
  const res = await embedFiles(files, true);
  files.forEach((f, i) => { if (res[i]) examples.push({ id: crypto.randomUUID(), name: f.name, thumb: res[i].thumb, emb: res[i].emb }); });
  renderExamples(); refresh(true);
}
$('refInput').onchange = e => { addExamples(e.target.files); e.target.value = ''; };
$('drop').ondragover = e => { e.preventDefault(); $('drop').classList.add('over'); };
$('drop').ondragleave = () => $('drop').classList.remove('over');
$('drop').ondrop = e => { e.preventDefault(); $('drop').classList.remove('over'); addExamples(e.dataTransfer.files); };

// ---------- profiles (saved in this browser only) ----------
async function persistProfile() {
  if (!profileName) return;
  await store.put('profiles', profileName, { name: profileName, examples, yes: [...marks.yes].map(([k, v]) => [k, v.emb]), no: [...marks.no].map(([k, v]) => [k, v.emb]), updated: Date.now() });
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
};
$('deleteProfile').onclick = async () => {
  const name = $('profileSelect').value;
  if (!name) return;
  await store.del('profiles', name);
  if (profileName === name) { profileName = ''; examples = []; marks = { yes: new Map(), no: new Map() }; $('profileName').value = ''; renderExamples(); refresh(true); }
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
  await modelReady;
  const scanId = name;
  const prev = new Map();
  for (const [k, v] of await store.all('photos')) if (k.startsWith(scanId + '\u0000')) prev.set(k, v);
  const keyOf = it => `${scanId}\u0000${it.path}|${it.file.size}|${it.file.lastModified}`;
  const todo = items.filter(it => !prev.has(keyOf(it)));
  const t0 = performance.now(), N = todo.length;
  scanRow(1, { state: N ? `Starting on ${N.toLocaleString()} photos. Working out how long this will take.` : '', pct: 0, mode: '' });
  scanRow(2, { state: 'Waiting for the quick scan to finish. Then it looks for the buildings in each photo.', pct: 0, help: '', mode: 'wait' });
  const show1 = n => { if (n >= N) return; const el = (performance.now() - t0) / 1000;   // every 64 photos, a few seconds apart
    scanRow(1, { state: `Scanned ${n.toLocaleString()} of ${N.toLocaleString()} photos. ${fmtLeft((N - n) * el / n)}`, pct: n / N }); };
  for (let i = 0; i < N; i += 256) {
    const part = todo.slice(i, i + 256);
    const res = await embedFiles(part.map(p => p.file), true, d => show1(i + d));
    for (let j = 0; j < part.length; j++) if (res[j]) await store.put('photos', keyOf(part[j]), { path: part[j].path, size: part[j].file.size, emb: res[j].emb, thumb: res[j].thumb });
  }
  const secs = (performance.now() - t0) / 1000;
  scanRow(1, { state: todo.length ? `Finished ${todo.length.toLocaleString()} photos in ${fmtTook(secs)}. You can search now.` : `All ${items.length.toLocaleString()} photos were scanned on an earlier visit.`, pct: 1, mode: 'done' });
  items.forEach(it => liveFiles.set(keyOf(it), it.file));
  await store.put('scans', scanId, { id: scanId, name, count: items.length, keys: items.map(keyOf), date: Date.now() });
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
  const todo = [];
  for (const it of items) if (!(await store.get('crops', it.key))) todo.push(it);
  window.__pass2 = { done: 0, total: todo.length, secs: 0, finished: !todo.length };
  if (!todo.length) { scanRow(2, { state: `All ${items.length.toLocaleString()} photos were checked on an earlier visit.`, pct: 1, help: 'Every photo is ranked building by building.', mode: 'done' }); return; }
  scanRow(2, { state: 'Getting ready to start.', pct: 0, help: 'A street or skyline photo with one matching building can move up once this scan reaches it. You can search while it runs.', mode: '' });
  try { await startDetector(); } catch { return; }
  const t0 = performance.now(), N = todo.length;
  scanRow(2, { state: `Starting on ${N.toLocaleString()} photos. Working out how long this will take.`, pct: 0, help: 'The results update as it goes, and you can search and mark photos while it runs. Keep this tab open.', mode: '' });
  // The worker queues what it is sent, so two batches stay in flight and it never waits for this thread. Each photo is saved and
  // counted as it arrives. The time left leaves out the first photo, which also sets up the graphics card and is much slower.
  let done = 0, sinceRank = 0, t1 = 0;
  const finish = async (it, r) => {
    if (!r.failed) {   // an unreadable photo stays ranked by its whole-photo fingerprint and is tried again next visit
      await store.put('crops', it.key, { boxes: r.boxes, embs: r.embs });
      if (scan?.id === scanId) { const at = scan.keys.indexOf(it.key); if (at >= 0) scan.crops[at] = r.embs.length ? r.embs : null; }
    }
    if (run !== pass2Run) return;
    done++; sinceRank++;
    const now = performance.now(), secs = (now - t0) / 1000;
    if (done === 1) t1 = now;
    const rate = done > 1 ? (now - t1) / 1000 / (done - 1) : 0;
    if (done < N) scanRow(2, { state: `Checked ${done.toLocaleString()} of ${N.toLocaleString()} photos. ${done > 8 ? fmtLeft((N - done) * rate) : 'Working out how long the rest will take.'}`, pct: done / N });
    else scanRow(2, { state: `Finished ${N.toLocaleString()} photos in ${fmtTook(secs)}.`, pct: 1, help: 'Every photo is now ranked building by building.', mode: 'done' });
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

async function useScan(id, live = false) {
  const rec = await store.get('scans', id);
  if (!rec) { scan = null; refresh(true); return; }
  const embs = new Float32Array(rec.keys.length * DIM), meta = [], crops = [];
  let p2done = 0;
  for (let i = 0; i < rec.keys.length; i++) {
    const p = await store.get('photos', rec.keys[i]);
    embs.set(p.emb, i * DIM); meta.push({ path: p.path, size: p.size, thumb: p.thumb });
    const c = await store.get('crops', rec.keys[i]);
    crops.push(c && c.embs.length ? c.embs : null);
    if (c) p2done++;
  }
  if (!live) {   // a folder scanned on an earlier visit: say how far each scan got
    const n = rec.keys.length, all = p2done >= n;
    scanRow(1, { state: `All ${n.toLocaleString()} photos are scanned.`, pct: 1, mode: 'done' });
    scanRow(2, all ? { state: `All ${n.toLocaleString()} photos are checked.`, pct: 1, help: 'Every photo is ranked building by building.', mode: 'done' }
      : { state: `Checked ${p2done.toLocaleString()} of ${n.toLocaleString()} photos so far.`, pct: p2done / n, help: 'This scan is paused. Choose this folder again to finish it. Until then, photos it has not reached are ranked by the quick scan.', mode: 'wait' });
  }
  scan = { id, name: rec.name, keys: rec.keys, embs, meta, crops };
  $('scanInfo').textContent = `${rec.count.toLocaleString()} photos scanned from ${rec.name}.`;
  $('scanInfo').dataset.count = rec.count;
  refresh(true);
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
  window.__app = { ready: modelReady, embedFiles: async fs => (await embedFiles(fs, false)).map(r => r && Array.from(r.emb)), crops: names => Object.fromEntries(names.map(n => { const i = scan.meta.findIndex(m => m.path === n || m.path.endsWith('/' + n)); const c = i >= 0 ? scan.crops[i] : null;
    return [n, c ? Array.from({ length: c.length / DIM }, (_, k) => Array.from(c.subarray(k * DIM, (k + 1) * DIM))) : []]; })), boxes: async names => Object.fromEntries(await Promise.all(names.map(async n => { const i = scan.meta.findIndex(m => m.path === n || m.path.endsWith('/' + n)); const c = i >= 0 ? await store.get('crops', scan.keys[i]) : null; return [n, c ? c.boxes : null]; }))), state: () => ({ examples: examples.length, order: order.map(i => scan.meta[i].path), marks: { yes: marks.yes.size, no: marks.no.size }, scan: scan?.name, provider }) };
})();
