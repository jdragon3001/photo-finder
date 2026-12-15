import * as store from './store.js';

const $ = id => document.getElementById(id);
const EXTS = /\.(jpe?g|png|webp)$/i;
const canPickFolders = 'showDirectoryPicker' in window;

const worker = new Worker('faces.js', { type: 'module' });
let nextId = 0;
const pending = new Map();
let ready;
const modelsReady = new Promise(r => (ready = r));
worker.onmessage = ({ data }) => {
  if (data.type === 'loading') return showLoading(data.progress);
  if (data.type === 'slow') return void ($('slowNote').hidden = false);
  if (data.type === 'ready') { showLoading(null); return ready(); }
  if (data.id === undefined) return showLoading(null, data.message);
  const p = pending.get(data.id);
  pending.delete(data.id);
  data.type === 'error' ? p.reject(new Error(data.message)) : p.resolve(data.result);
};
worker.postMessage({ type: 'load' });
function analyse(file, opts = {}) {
  const id = nextId++;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    worker.postMessage({ id, file, ...opts });
  });
}

// ---------- state ----------
let settings = { threshold: 0.3, favorites: [] };  // 0.3: no false matches in testing on real wedding photos
let folder = null;         // FileSystemDirectoryHandle, when the browser allows it
let entries = new Map();   // photo key -> { path, file() }
let faces = new Map();     // photo key -> face fingerprints (from IndexedDB)
let refs = new Map();      // reference id -> { name, blob, emb }
let scores = [];           // [{ key, score }] best first
let shown = [], current = -1, scanning = false;

const keyOf = (path, f) => `${path}|${f.size}|${f.lastModified}`;
const saveSettings = () => store.put('settings', 'settings', settings);

async function walk(dir, prefix = '') {
  for await (const [name, handle] of dir.entries()) {
    const path = prefix + name;
    if (handle.kind === 'directory') await walk(handle, path + '/');
    else if (EXTS.test(name)) {
      const f = await handle.getFile();
      entries.set(keyOf(path, f), { path, file: () => handle.getFile() });
    }
  }
}

async function useFolder(handle) {
  folder = handle;
  entries = new Map();
  await walk(handle);
  $('folder').textContent = `${handle.name} · ${entries.size} photos`;
  rescore();
  render();
}

async function chooseFolder() {
  if (!canPickFolders) return $('folderInput').click();
  const handle = await window.showDirectoryPicker({ id: 'photos' }).catch(() => null);
  if (!handle) return;
  await store.put('settings', 'folder', handle);
  await useFolder(handle);
}

$('folderInput').onchange = e => {  // browsers without folder access: read-only file list
  entries = new Map();
  for (const f of e.target.files)
    if (EXTS.test(f.name)) entries.set(keyOf(f.webkitRelativePath, f), { path: f.webkitRelativePath, file: async () => f });
  const root = e.target.files[0]?.webkitRelativePath.split('/')[0] || 'Folder';
  $('folder').textContent = `${root} · ${entries.size} photos`;
  rescore();
  render();
};

async function reconnect() {
  const handle = await store.get('settings', 'folder');
  if (handle && (await handle.requestPermission({ mode: 'read' })) === 'granted') await useFolder(handle);
}

// ---------- scanning ----------
async function scan() {
  if (scanning) return;
  scanning = true;
  const todo = [...entries.keys()].filter(k => !faces.has(k));
  let done = 0;
  const started = performance.now();
  renderScan(done, todo.length);
  await modelsReady;
  const queue = [...todo];
  async function lane() {  // a few photos in flight at once keep the decoder and the GPU both busy
    for (let key; (key = queue.shift()) !== undefined;) {
      let result = [];
      try { result = await analyse(await entries.get(key).file()); }
      catch (err) { console.warn('skipped', entries.get(key).path, err); /* one unreadable photo must not stop the scan: it counts as having no faces */ }
      faces.set(key, result);
      store.put('photos', key, result);
      done++;
      renderScan(done, todo.length, (performance.now() - started) / done);
      if (done % 100 === 0) { rescore(); renderGrid(); }
    }
  }
  await Promise.all([lane(), lane(), lane(), lane()]);
  scanning = false;
  rescore();
  render();
}

// ---------- matching ----------
function rescore() {
  const r = [...refs.values()].map(x => x.emb);
  scores = [];
  if (!r.length) return;
  for (const key of entries.keys()) {
    const fs = faces.get(key);
    if (!fs?.length) continue;
    let best = -1;
    for (const f of fs) for (const e of r) {
      let s = 0;
      for (let i = 0; i < 512; i++) s += f[i] * e[i];
      if (s > best) best = s;
    }
    scores.push({ key, score: best });
  }
  scores.sort((a, b) => b.score - a.score);
}

// ---------- references ----------
const adding = new Map();  // reference id -> photo shown dimmed while its face is read
async function addRefs(files, fromMatch = false) {
  const queued = files.map(file => [`${Date.now()}-${Math.random().toString(36).slice(2, 7)}`, file]);
  for (const [id, file] of queued) adding.set(id, file);
  renderRefs();
  await modelsReady;
  for (const [id, file] of queued) {
    const known = fromMatch ? [...refs.values()].map(r => r.emb) : [];
    const emb = await analyse(file, { reference: true, known }).catch(() => null);
    adding.delete(id);
    if (!emb) { toast(`No face found in ${file.name}`); renderRefs(); continue; }
    const ref = { name: file.name, blob: file, emb };
    refs.set(id, ref);
    await store.put('refs', id, ref);
    rescore();
    render();
  }
}

async function removeRef(id) {
  refs.delete(id);
  await store.del('refs', id);
  rescore();
  render();
}

$('file').onchange = e => { addRefs([...e.target.files]); e.target.value = ''; };
if (!/mac|iphone|ipad/i.test(navigator.userAgentData?.platform || navigator.platform)) $('pasteKey').textContent = 'Ctrl+V';
document.onpaste = e => {
  const files = [...e.clipboardData.files].filter(f => f.type.startsWith('image/'));
  if (!files.length) return;
  e.preventDefault();
  addRefs(files.map((f, i) => new File([f], `pasted-${Date.now()}-${i}.png`, { type: f.type })));
};

// ---------- favorites + export ----------
const isFav = key => settings.favorites.includes(key);
function toggleFav(i) {
  const key = shown[i].key;
  settings.favorites = isFav(key) ? settings.favorites.filter(k => k !== key) : [...settings.favorites, key];
  saveSettings();
  const btn = $('grid').children[i]?.querySelector('.fav');
  if (btn) { btn.classList.toggle('on', isFav(key)); btn.textContent = isFav(key) ? '♥' : '♡'; }
  if (current === i) $('lbFav').textContent = isFav(key) ? '♥ Favorited' : '♡ Favorite';
}

async function copyNew(keys, dir) {
  let added = 0;
  for (const key of keys) {
    const entry = entries.get(key);
    if (!entry) continue;
    const name = entry.path.split('/').pop();
    const exists = await dir.getFileHandle(name).then(() => true, () => false);
    if (exists) continue;  // already copied earlier: exporting again only adds what's new
    const out = await (await dir.getFileHandle(name, { create: true })).createWritable();
    await (await entry.file()).stream().pipeTo(out);
    added++;
  }
  return added;
}

async function exportMatches() {
  const startIn = await store.get('settings', 'export');
  const dir = await window.showDirectoryPicker({ id: 'export', mode: 'readwrite', ...(startIn && { startIn }) }).catch(() => null);
  if (!dir) return;
  await store.put('settings', 'export', dir);
  toast('Saving copies…');
  const added = await copyNew(shown.map(s => s.key), dir);
  const favKeys = settings.favorites.filter(k => entries.has(k));
  const favs = favKeys.length ? await copyNew(favKeys, await dir.getDirectoryHandle('Favorites', { create: true })) : 0;
  toast(`Added ${added} new photo${added === 1 ? '' : 's'}${favKeys.length ? `, ${favs} to Favorites` : ''}`);
}

// ---------- rendering ----------
const thumbs = new Map();
async function thumb(key, size = 480) {
  if (!thumbs.has(key)) thumbs.set(key, (async () => {
    const bmp = await createImageBitmap(await entries.get(key).file(), { resizeWidth: size, resizeQuality: 'medium' });
    const c = new OffscreenCanvas(bmp.width, bmp.height);
    c.getContext('2d').drawImage(bmp, 0, 0);
    bmp.close();
    return URL.createObjectURL(await c.convertToBlob({ type: 'image/jpeg', quality: 0.85 }));
  })());
  return thumbs.get(key);
}
const lazy = new IntersectionObserver(items => items.forEach(async it => {
  if (!it.isIntersecting) return;
  lazy.unobserve(it.target);
  it.target.src = await thumb(it.target.dataset.key);
}), { rootMargin: '600px' });

function render() {
  $('thr').value = settings.threshold;
  renderRefs();
  renderGrid();
  if (!scanning) renderScan();
}

function renderRefs() {
  $('refs').innerHTML = '';
  for (const [id, r] of refs) {
    const div = document.createElement('div');
    div.className = 'ref';
    div.innerHTML = `<img alt=""><button title="Remove">✕</button>`;
    div.querySelector('img').src = URL.createObjectURL(r.blob);
    div.querySelector('button').onclick = () => removeRef(id);
    $('refs').append(div);
  }
  for (const file of adding.values()) {
    const div = document.createElement('div');
    div.className = 'ref adding';
    div.title = 'Reading your face…';
    div.innerHTML = `<img alt="">`;
    div.querySelector('img').src = URL.createObjectURL(file);
    $('refs').append(div);
  }
  const drop = document.createElement('div');
  drop.className = 'drop';
  drop.title = 'Add photos of you';
  drop.textContent = '+';
  drop.onclick = () => $('file').click();
  drop.ondragover = e => { e.preventDefault(); drop.classList.add('over'); };
  drop.ondragleave = () => drop.classList.remove('over');
  drop.ondrop = e => { e.preventDefault(); addRefs([...e.dataTransfer.files]); };
  $('refs').append(drop);
}

function renderGrid() {
  const t = +$('thr').value;
  shown = scores.filter(s => s.score >= t);
  $('count').textContent = refs.size ? `${shown.length} photo${shown.length === 1 ? '' : 's'} of you` : '';
  $('exportBtn').disabled = !shown.length || !canPickFolders;
  $('empty').textContent = !entries.size ? 'Choose the folder of photos to search.'
    : !refs.size ? 'Add photos of you above to see your matches.'
    : !scores.length ? 'Scan your folder to see your matches.'
    : !shown.length ? 'No matches at this setting. Slide toward Loose.' : '';
  $('grid').innerHTML = shown.map((s, i) => `
    <div class="tile" data-i="${i}">
      <img alt="" data-key="${s.key.replace(/"/g, '&quot;')}">
      <span class="score">${Math.round(s.score * 100)}%</span>
      <button class="fav ${isFav(s.key) ? 'on' : ''}" title="Favorite (F)">${isFav(s.key) ? '♥' : '♡'}</button></div>`).join('');
  $('grid').querySelectorAll('img').forEach(img => lazy.observe(img));
}

$('grid').onclick = e => {
  const tile = e.target.closest('.tile');
  if (!tile) return;
  const i = +tile.dataset.i;
  e.target.classList.contains('fav') ? toggleFav(i) : openLb(i);
};

function renderScan(done, total, msPer) {
  const todo = [...entries.keys()].filter(k => !faces.has(k)).length;
  $('scanBtn').disabled = scanning || !entries.size || (!todo && !scanning);
  $('scanBtn').textContent = todo || scanning ? 'Scan' : 'Scanned';
  $('bar').hidden = !scanning;
  if (scanning) {
    $('bar').firstElementChild.style.width = total ? `${(100 * done) / total}%` : '0';
    const left = msPer ? ` · about ${Math.ceil(((total - done) * msPer) / 60000)} min left` : '';
    $('scanNote').textContent = `Scanning ${done} of ${total} photos${left}`;
  } else {
    $('scanNote').textContent = entries.size && !todo ? 'All photos scanned. New photos are picked up the next time you scan.' : '';
  }
}

function showLoading(progress, error) {
  $('loading').hidden = progress === null && !error;
  if (error) $('loading').textContent = `The face model couldn't load: ${error}. Reload the page to try again.`;
  else if (progress !== null) $('loading').textContent = `Downloading the face model, one time only… ${Math.round(progress * 100)}%`;
}

let saveTimer;
$('thr').oninput = () => {
  renderGrid();
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => { settings.threshold = +$('thr').value; saveSettings(); }, 300);
};

function toast(msg) {
  $('toast').textContent = msg;
  $('toast').classList.add('show');
  clearTimeout(toast.t);
  toast.t = setTimeout(() => $('toast').classList.remove('show'), 2500);
}

// ---------- lightbox ----------
let fullUrl;
async function openLb(i) {
  current = i;
  const s = shown[i], entry = entries.get(s.key);
  if (fullUrl) URL.revokeObjectURL(fullUrl);
  $('lbImg').src = await thumb(s.key);
  fullUrl = URL.createObjectURL(await entry.file());
  if (current === i) $('lbImg').src = fullUrl;
  $('lbScore').textContent = `${Math.round(s.score * 100)}% match · ${entry.path.split('/').pop()}`;
  $('lbFav').textContent = isFav(s.key) ? '♥ Favorited' : '♡ Favorite';
  $('lb').classList.add('open');
}
function closeLb() { $('lb').classList.remove('open'); current = -1; }
function step(d) { if (current >= 0) openLb((current + d + shown.length) % shown.length); }
async function useAsRef() {
  const file = await entries.get(shown[current].key).file();
  closeLb();
  await addRefs([file], true);
  toast('Added as a reference');
}
document.onkeydown = e => {
  if (current < 0) return;
  if (e.key === 'Escape') closeLb();
  if (e.key === 'ArrowLeft') step(-1);
  if (e.key === 'ArrowRight') step(1);
  if (e.key === 'f') toggleFav(current);
};

Object.assign(window, { chooseFolder, reconnect, scan, exportMatches, closeLb, step, useAsRef,
  toggleFavCurrent: () => toggleFav(current) });

// ---------- start ----------
(async () => {
  if (!canPickFolders) $('browserNote').hidden = false;
  settings = { ...settings, ...(await store.get('settings', 'settings')) };
  [faces, refs] = await Promise.all([store.all('photos'), store.all('refs')]);
  const handle = canPickFolders && (await store.get('settings', 'folder'));
  if (handle) {
    if ((await handle.queryPermission({ mode: 'read' })) === 'granted') await useFolder(handle);
    else { $('folder').textContent = `${handle.name} · click Reconnect to continue`; $('reconnectBtn').hidden = false; }
  }
  rescore();
  render();
})();
