import * as store from './store.js';

const $ = id => document.getElementById(id);
const EXTS = /\.(jpe?g|png|webp|avif|gif|bmp)$/i;
const canPickFolders = 'showDirectoryPicker' in window;
const BETA = 0.5, PAGE = 20, CHUNK = 64;   // the tested ranking: see eval/run.py
const DIM = 768, REG = 15, ROW = DIM * REG;   // each photo: 15 regional vectors (0 whole-photo CLS, 1 patch mean, 2-5 2x2 grid, 6-14 3x3 grid)
const W_REG = 0.5;                            // weight of the region match, chosen on dev classes (eval/results/v2/model-selection.md)
const cls = e => e.subarray(0, DIM);

// ---------- the embedding worker ----------
const worker = new Worker('embed-worker.js', { type: 'module' });
let ready; const modelReady = new Promise(r => (ready = r));
const waiting = new Map();   // photo id -> { resolve }
let chunkResolvers = new Map(), chunkNo = 0, provider = '';
worker.onmessage = ({ data }) => {
  if (data.type === 'loading') $('loadBar').style.width = `${Math.round(data.progress * 100)}%`;
  else if (data.type === 'slow') $('slowNote').hidden = false;
  else if (data.type === 'ready') { provider = data.provider; $('loading').textContent = `Model ready (${provider})`; $('loading').dataset.state = 'ready'; ready(); }
  else if (data.type === 'result') waiting.get(data.id)?.({ emb: data.emb, thumb: data.thumb });
  else if (data.type === 'fail') waiting.get(data.id)?.(null);
  else if (data.type === 'chunkdone') chunkResolvers.get(data.chunk)?.();
  else if (data.type === 'error') { $('loading').textContent = `Model problem: ${data.message}`; $('loading').dataset.state = 'error'; }
};
worker.postMessage({ type: 'load' });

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
let scan = null;        // { id, name, keys[], embs: Float32Array, meta: [{path, size, thumb}] }
let order = [], shown = 0;
const liveFiles = new Map();   // photo key -> File, only for the folder chosen in this visit
const urls = new Map();
const urlOf = b => { if (!urls.has(b)) urls.set(b, URL.createObjectURL(b)); return urls.get(b); };
const toast = msg => { const t = $('toast'); t.textContent = msg; t.classList.add('show'); setTimeout(() => t.classList.remove('show'), 2200); };

// ---------- math (mirrors eval/run.py) ----------
function normalize(v) { let n = 0; for (let i = 0; i < v.length; i++) n += v[i] * v[i]; n = Math.sqrt(n) || 1; const o = new Float32Array(v.length); for (let i = 0; i < v.length; i++) o[i] = v[i] / n; return o; }
function mean(list) { const o = new Float32Array(DIM); for (const v of list) for (let i = 0; i < DIM; i++) o[i] += v[i]; for (let i = 0; i < DIM; i++) o[i] /= list.length; return o; }
const dot = (a, b) => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * b[i]; return s; };

function queryVector() {
  const pos = [...examples.map(e => cls(e.emb)), ...[...marks.yes.values()].map(m => cls(m.emb))];
  let q = normalize(mean(pos));
  if (marks.no.size) {
    const no = normalize(mean([...marks.no.values()].map(m => cls(m.emb))));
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
  const exEmbs = examples.map(e => cls(e.emb));
  const qRegs = examples.flatMap(e => Array.from({ length: REG - 2 }, (_, r) => e.emb.subarray((r + 2) * DIM, (r + 3) * DIM)));
  const idx = [], rows = [];
  for (let i = 0; i < scan.keys.length; i++) {
    const key = scan.keys[i];
    if (marks.no.has(key)) continue;                                  // marked "no": leaves the results
    const row = scan.embs.subarray(i * ROW, i * ROW + DIM);
    if (exEmbs.some(e => dot(e, row) >= 0.995)) continue;              // an example photo itself is never a result
    idx.push(i); rows.push(row);
  }
  // First ranking: examples' prototype + diffusion. After marking (mirrors feedback_scores in eval/run.py): half that ranking,
  // half a feedback score (prototype with yes added and no pushed away, plus half of nearest-yes minus nearest-no), each z-scored.
  // (1 - W_REG) x prototype + W_REG x region match: each example region's best match among the photo's regions 1-14, averaged
  const p0 = normalize(mean(exEmbs));
  const s0 = Float32Array.from(idx, (i, j) => {
    const base = scan.embs.subarray(i * ROW + DIM, (i + 1) * ROW);
    let m = 0;
    for (const q of qRegs) { let best = -2; for (let r = 0; r < REG - 1; r++) { const v = dot(q, base.subarray(r * DIM, (r + 1) * DIM)); if (v > best) best = v; } m += best; }
    return (1 - W_REG) * dot(rows[j], p0) + W_REG * m / qRegs.length;
  });
  const d = diffuse(rows, s0);
  let s = Float32Array.from(s0, (v, j) => d[j] > -1e8 ? d[j] + 10 : v);   // diffused candidates first, the rest by plain score
  if (marks.yes.size || marks.no.size) {
    const yes = [...marks.yes.values()].map(m => cls(m.emb)), no = [...marks.no.values()].map(m => cls(m.emb));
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
  $('markInfo').textContent = ready ? `${marks.yes.size} yes · ${marks.no.size} no` : '';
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
  const emb = scan.embs.slice(i * ROW, (i + 1) * ROW);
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
  $('scanBarWrap').hidden = false;
  const t0 = performance.now();
  for (let i = 0; i < todo.length; i += 256) {
    const part = todo.slice(i, i + 256);
    const res = await embedFiles(part.map(p => p.file), true);
    for (let j = 0; j < part.length; j++) if (res[j]) await store.put('photos', keyOf(part[j]), { path: part[j].path, size: part[j].file.size, emb: res[j].emb, thumb: res[j].thumb });
    $('scanBar').style.width = `${Math.round(Math.min(i + 256, todo.length) / todo.length * 100)}%`;
    $('scanNote').textContent = `Scanned ${Math.min(i + 256, todo.length).toLocaleString()} of ${todo.length.toLocaleString()} new photos`;
  }
  $('scanBarWrap').hidden = true;
  const secs = (performance.now() - t0) / 1000;
  $('scanNote').textContent = todo.length ? `Scanned ${todo.length.toLocaleString()} photos in ${secs.toFixed(1)} s (${(todo.length / secs).toFixed(1)} photos/s).` : 'Every photo in this folder was already scanned.';
  items.forEach(it => liveFiles.set(keyOf(it), it.file));
  await store.put('scans', scanId, { id: scanId, name, count: items.length, keys: items.map(keyOf), date: Date.now() });
  await refreshScans(scanId);
  await useScan(scanId);
  return { scanned: todo.length, secs };
}

async function useScan(id) {
  const rec = await store.get('scans', id);
  if (!rec) { scan = null; refresh(true); return; }
  const embs = new Float32Array(rec.keys.length * ROW), meta = [];
  for (let i = 0; i < rec.keys.length; i++) {
    const p = await store.get('photos', rec.keys[i]);
    embs.set(p.emb, i * ROW); meta.push({ path: p.path, size: p.size, thumb: p.thumb });
  }
  scan = { id, name: rec.name, keys: rec.keys, embs, meta };
  $('scanInfo').textContent = `${rec.name} · ${rec.count.toLocaleString()} photos scanned`;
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
  $('scanInfo').textContent = `${handle.name} · reading ${items.length.toLocaleString()} photos…`;
  await scanFiles(handle.name, items);
};
$('folderInput').onchange = async e => {   // browsers without folder access, and the test harness
  const files = [...e.target.files].filter(f => EXTS.test(f.name));
  if (!files.length) return;
  const root = files[0].webkitRelativePath.split('/')[0] || 'Folder';
  const items = files.map(f => ({ path: f.webkitRelativePath.split('/').slice(1).join('/') || f.name, file: f }));
  $('scanInfo').textContent = `${root} · reading ${items.length.toLocaleString()} photos…`;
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
  window.__app = { ready: modelReady, embedFiles: async fs => (await embedFiles(fs, false)).map(r => r && Array.from(r.emb)), state: () => ({ examples: examples.length, order: order.map(i => scan.meta[i].path), marks: { yes: marks.yes.size, no: marks.no.size }, scan: scan?.name, provider }) };
})();
