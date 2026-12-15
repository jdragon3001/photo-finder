// The app's one source of truth: your reference faces, the scanned camera roll, and the matches.
import { useSyncExternalStore } from 'react';
import { AppState } from 'react-native';
import { File, Directory, Paths } from 'expo-file-system';
import { activateKeepAwakeAsync, deactivateKeepAwake } from 'expo-keep-awake';
import * as store from '../storage/db';
import { analyze, loadModels } from '../faces/scanner';
import { BACKGROUND_FROM, inBackgroundMode, keepScanning, letGo, reportProgress } from './background';
import { DEFAULT_THRESHOLD, DIM, faceAt, pickReferenceFace, similarity, type Box } from '../faces/fingerprints';
import { addReference, scoreAll, type Scores } from '../faces/matching';
import { askAccess, checkAccess, listPhotos, type Access, type LibraryPhoto } from '../library/cameraRoll';

export type Ref = store.Reference;
export type ScanState = {
  running: boolean;
  done: number;
  total: number;
  startedAt: number;
  /** Average milliseconds per photo so far, for the time-left estimate. */
  msPerPhoto: number;
  failed: number;
  /** The photo on the scanner right now, shown with its faces as they are found. */
  current: { id: string; boxes: Box[]; you: number; aspect: number } | null;
  /** The phone keeps this scan going after the app is left. */
  background: boolean;
};

type State = {
  loaded: boolean;
  onboarded: boolean;
  access: Access;
  library: LibraryPhoto[];
  scannedCount: number;
  refs: Ref[];
  favorites: Set<string>;
  threshold: number;
  scores: Scores;
  scoresVersion: number;
  scan: ScanState;
  toast: { text: string; key: number } | null;
};

let state: State = {
  loaded: false, onboarded: false, access: 'undetermined', library: [], scannedCount: 0, refs: [],
  favorites: new Set(), threshold: DEFAULT_THRESHOLD, scores: new Map(), scoresVersion: 0,
  scan: { running: false, done: 0, total: 0, startedAt: 0, msPerPhoto: 0, failed: 0, current: null, background: false }, toast: null,
};
const listeners = new Set<() => void>();
const set = (patch: Partial<State>) => { state = { ...state, ...patch }; listeners.forEach(l => l()); };
const subscribe = (l: () => void) => { listeners.add(l); return () => listeners.delete(l); };

export const getState = () => state;
export function useFinder<T>(select: (s: State) => T): T {
  return useSyncExternalStore(subscribe, () => select(state));
}

// Face fingerprints of every scanned photo. Kept outside `state`: it can hold tens of thousands.
let scanned = new Map<string, store.ScannedPhoto>();
const photoMap = () => new Map(state.library.map(p => [p.id, p]));
const fingerprints = function* (): Generator<[string, Float32Array]> {
  for (const [id, p] of scanned) yield [id, p.faces];
};

export const boxesOf = (id: string): Box[] => flatToBoxes(scanned.get(id)?.boxes ?? []);
const flatToBoxes = (b: number[]): Box[] => {
  const out: Box[] = [];
  for (let i = 0; i + 3 < b.length; i += 4) out.push([b[i], b[i + 1], b[i + 2], b[i + 3]]);
  return out;
};

export function toast(text: string) {
  set({ toast: { text, key: Date.now() } });
}

function rescore() {
  set({ scores: scoreAll(fingerprints(), state.refs.map(r => r.emb)), scoresVersion: state.scoresVersion + 1 });
}

// ---------- start ----------

export async function start() {
  try {
    await load();
  } catch (e) {
    console.warn('start failed', e);
    set({ loaded: true });
    toast("Couldn't open your saved photos. Close and reopen the app to try again.");
  }
}

async function load() {
  const [photos, refs, favorites, thr, onboarded, access] = await Promise.all([
    store.loadPhotos(), store.loadRefs(), store.loadFavorites(), store.getSetting('threshold'),
    store.getSetting('onboarded'), checkAccess(),
  ]);
  scanned = photos;
  set({
    loaded: true, refs, favorites, access, onboarded: onboarded === '1', scannedCount: scanned.size,
    threshold: thr ? Number(thr) : DEFAULT_THRESHOLD,
  });
  rescore();
  // Warm up while people look at the screen. A failure resurfaces, with a message, when the scan loads them.
  loadModels().catch(() => undefined);
  if (access === 'all' || access === 'limited') await refreshLibrary();
}

export async function finishOnboarding() {
  await store.setSetting('onboarded', '1');
  set({ onboarded: true });
}

export async function requestAccess() {
  const access = await askAccess();
  set({ access });
  if (access === 'all' || access === 'limited') await refreshLibrary();
  return access;
}

/** Re-reads the camera roll: new and edited photos get scanned, deleted ones are forgotten. */
export async function refreshLibrary() {
  const library = await listPhotos();
  const ids = new Set(library.map(p => p.id));
  // An empty listing with photos already scanned is more likely a hiccup than an emptied library: keep the scan.
  const gone = library.length ? [...scanned.keys()].filter(id => !ids.has(id)) : [];
  if (gone.length) {
    gone.forEach(id => scanned.delete(id));
    await store.forgetPhotos(gone);
    rescore();
  }
  set({ library, scannedCount: scanned.size });
  if (!paused) void scan();
}

// ---------- scanning ----------

/** Which face in a photo is you at the current setting, or -1. */
function youIn(faces: Float32Array): number {
  let best = -1, bestScore = state.threshold;
  for (let i = 0; i * DIM < faces.length; i++)
    for (const r of state.refs) {
      const sc = similarity(faces, i, r.emb);
      if (sc >= bestScore) { bestScore = sc; best = i; }
    }
  return best;
}

let stopRequested = false;
let paused = false;  // the person tapped Pause: coming back to the app must not quietly resume
const failedThisSession = new Set<string>();
const LANES = 2;  // one photo decodes while another is on the models

export function todo(): LibraryPhoto[] {
  return state.library.filter(p => scanned.get(p.id)?.modified !== p.modified && !failedThisSession.has(p.id));
}

let scanRun: Promise<void> | null = null;

/** Scans every photo not yet scanned. Calling it while a scan runs resumes that scan if it was asked to stop. */
export function scan(): Promise<void> {
  stopRequested = false;
  paused = false;
  if (scanRun) {
    if (!inBackgroundMode()) void holdInBackground();  // resumed after a Stop: keep it going when the app is left
    return scanRun;
  }
  if (!todo().length) return Promise.resolve();
  scanRun = runScan().finally(() => {
    scanRun = null;
    if (!stopRequested && todo().length) void scan();  // photos taken while scanning; background mode carries over
    else letGo(!stopRequested);
  });
  return scanRun;
}

async function runScan() {
  try {
    await loadModels();
  } catch (e) {
    console.warn('Could not load the face models', e);
    stopRequested = true;
    toast("Couldn't load the face models. Close and reopen the app to try again.");
    return;
  }
  const queue = todo();
  const total = queue.length;
  set({ scan: { running: true, done: 0, total, startedAt: Date.now(), msPerPhoto: 0, failed: 0, current: null, background: false } });
  await holdInBackground();
  // Staying awake only speeds the scan up; it resumes when the phone wakes anyway.
  activateKeepAwakeAsync('scan').catch(() => undefined);
  let pending: store.ScannedPhoto[] = [];
  let done = 0, failed = 0, sinceRender = 0;
  const flush = async () => {
    const batch = pending;
    pending = [];
    try {
      await store.savePhotos(batch);
    } catch (e) {
      console.warn('Could not save scanned photos', e);
      pending = batch.concat(pending);  // kept in memory and tried again with the next batch
    }
  };

  const lane = async () => {
    for (let p; !stopRequested && (p = queue.shift());) {
      try {
        const a = await analyze(p.id);
        const photo = { id: p.id, modified: p.modified, faces: a.faces, boxes: a.flatBoxes };
        scanned.set(p.id, photo);
        pending.push(photo);
        state.scores.delete(p.id);  // an edited photo is scored afresh, not kept at its old score
        for (const r of state.refs) addReference(state.scores, [[p.id, a.faces]], r.emb);
        state.scan.current = { id: p.id, boxes: a.boxes, you: youIn(a.faces), aspect: p.width / Math.max(1, p.height) || 1.5 };
      } catch (e) {
        failedThisSession.add(p.id);  // one unreadable photo must not stop the scan; it is retried next time
        failed++;
        console.warn('Could not scan', p.id, e);
      }
      done++;
      sinceRender++;
      reportProgress(done, total);
      if (pending.length >= 25) await flush();
      set({ scan: { ...state.scan, done, failed, msPerPhoto: (Date.now() - state.scan.startedAt) / done }, scannedCount: scanned.size,
        ...(sinceRender >= 10 && { scoresVersion: state.scoresVersion + 1 }) });
      if (sinceRender >= 10) sinceRender = 0;
    }
  };
  try {
    await Promise.all(Array.from({ length: LANES }, lane));
  } finally {
    await flush();
    deactivateKeepAwake('scan');
    set({ scan: { ...state.scan, running: false, current: null }, scannedCount: scanned.size, scoresVersion: state.scoresVersion + 1 });
  }
}

export function stopScan() {
  stopRequested = true;
}

export function pauseScan() {
  paused = true;
  stopScan();
}

async function holdInBackground() {
  const { total, done } = state.scan;
  if (inBackgroundMode()) {
    reportProgress(done, total);
    set({ scan: { ...state.scan, background: true } });
    return;
  }
  const background = total - done >= BACKGROUND_FROM && await keepScanning(total, () => {
    stopScan();
    set({ scan: { ...state.scan, background: false } });
  });
  if (background) reportProgress(state.scan.done, total);
  set({ scan: { ...state.scan, background } });
}

// Without background mode the phone stops the app soon after it's left: pause there, carry on when it comes back.
AppState.addEventListener('change', s => {
  if (s === 'background' && !inBackgroundMode()) stopScan();
  if (s === 'active' && state.loaded) recheckAccess().catch((e: unknown) => {
    // The screen keeps what it showed, and the next return to the app tries again.
    console.warn('Could not refresh the camera roll', e);
  });
});

/** Access can change in Settings while the app is away, and Android doesn't restart the app when it's turned on. */
async function recheckAccess() {
  const access = await checkAccess();
  if (access !== state.access) set({ access });
  if (access === 'all' || access === 'limited') await refreshLibrary();
}

// ---------- references ----------

const refDir = () => {
  const d = new Directory(Paths.document, 'refs');
  if (!d.exists) d.create();
  return d;
};

const newId = () => `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;

async function saveRef(ref: Ref) {
  state.refs = [...state.refs, ref];
  await store.addRef(ref);
  addReference(state.scores, fingerprints(), ref.emb);
  set({ refs: state.refs, scoresVersion: state.scoresVersion + 1 });
}

/** Photos of you picked from the phone or taken as a selfie. Returns how many had a face. */
export async function addRefsFromFiles(files: { uri: string }[]): Promise<number> {
  let added = 0;
  for (const f of files) {
    const id = newId();
    const copy = new File(refDir(), `${id}.jpg`);
    try {
      await new File(f.uri).copy(copy);
      const a = await analyze(copy.uri, true);
      const i = pickReferenceFace(a.faces, a.boxes, []);
      if (i < 0) { copy.delete(); continue; }
      await saveRef({ id, uri: copy.uri, emb: faceAt(a.faces, i), created: Date.now(), box: a.boxes[i], aspect: a.width / Math.max(1, a.height) });
      added++;
    } catch (e) {
      console.warn('Could not add reference', e);
      if (copy.exists) copy.delete();
    }
  }
  return added;
}

/** "That's me" on a found photo: the face in it most like your other references. */
export async function addRefFromPhoto(photoId: string): Promise<boolean> {
  let photo = scanned.get(photoId);
  if (!photo) {
    const a = await analyze(photoId);
    photo = { id: photoId, modified: 0, faces: a.faces, boxes: a.flatBoxes };
  }
  const boxes = flatToBoxes(photo.boxes);
  const i = pickReferenceFace(photo.faces, boxes, state.refs.map(r => r.emb));
  if (i < 0) return false;
  const lib = photoMap().get(photoId);
  await saveRef({ id: newId(), uri: photoId, emb: faceAt(photo.faces, i), created: Date.now(), box: boxes[i],
    aspect: lib ? lib.width / Math.max(1, lib.height) : 1 });
  return true;
}

export async function removeRef(id: string) {
  const ref = state.refs.find(r => r.id === id);
  state.refs = state.refs.filter(r => r.id !== id);
  await store.removeRef(id);
  if (ref?.uri.startsWith('file:')) { const f = new File(ref.uri); if (f.exists) f.delete(); }
  set({ refs: state.refs });
  rescore();
}

// ---------- favorites + threshold ----------

export async function toggleFavorite(id: string) {
  const favorites = new Set(state.favorites);
  const on = !favorites.has(id);
  if (on) favorites.add(id); else favorites.delete(id);
  set({ favorites });
  await store.setFavorite(id, on);
  return on;
}

let thrTimer: ReturnType<typeof setTimeout> | undefined;
export function setThreshold(threshold: number) {
  set({ threshold });
  clearTimeout(thrTimer);
  thrTimer = setTimeout(() => store.setSetting('threshold', String(threshold)), 300);
}

export async function startOver() {
  stopScan();
  paused = false;
  await scanRun;  // let the scan finish its current photos so nothing is written after the erase
  clearTimeout(thrTimer);
  for (const r of state.refs) if (r.uri.startsWith('file:')) { const f = new File(r.uri); if (f.exists) f.delete(); }
  await store.eraseAll();
  scanned = new Map();
  failedThisSession.clear();
  set({ refs: [], favorites: new Set(), scores: new Map(), scoresVersion: state.scoresVersion + 1, scannedCount: 0,
    threshold: DEFAULT_THRESHOLD, onboarded: false });
}
