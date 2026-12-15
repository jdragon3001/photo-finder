// Everything the app remembers lives in one SQLite file on the phone; nothing is uploaded.
import * as SQLite from 'expo-sqlite';
import { toFloats } from '../faces/fingerprints';

export type ScannedPhoto = { id: string; modified: number; faces: Float32Array; boxes: number[] };
/** A photo of you. `box` is where your face is in it, as fractions; `aspect` is its width / height. */
export type Reference = { id: string; uri: string; emb: Float32Array; created: number; box: number[]; aspect: number };

let opened: Promise<SQLite.SQLiteDatabase> | null = null;

export function db(): Promise<SQLite.SQLiteDatabase> {
  opened ??= (async () => {
    const d = await SQLite.openDatabaseAsync('photofinder.db');
    await d.execAsync(`
      PRAGMA journal_mode = WAL;
      CREATE TABLE IF NOT EXISTS photos (id TEXT PRIMARY KEY NOT NULL, modified INTEGER NOT NULL, faces BLOB, boxes TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS refs (id TEXT PRIMARY KEY NOT NULL, uri TEXT NOT NULL, emb BLOB NOT NULL, created INTEGER NOT NULL, box TEXT NOT NULL, aspect REAL NOT NULL);
      CREATE TABLE IF NOT EXISTS favorites (id TEXT PRIMARY KEY NOT NULL, added INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY NOT NULL, value TEXT NOT NULL);
    `);
    return d;
  })();
  return opened;
}

// One write at a time: two transactions overlapping on one connection fail.
let writes: Promise<unknown> = Promise.resolve();
function write(job: (d: SQLite.SQLiteDatabase) => Promise<void>): Promise<void> {
  const run = writes.then(async () => job(await db()));
  // The caller gets this job's error through `run`; the queue only needs to keep going.
  writes = run.catch(() => undefined);
  return run;
}

const bytes = (f: Float32Array) => new Uint8Array(f.buffer, f.byteOffset, f.byteLength);

export async function loadPhotos(): Promise<Map<string, ScannedPhoto>> {
  const rows = await (await db()).getAllAsync<{ id: string; modified: number; faces: Uint8Array | null; boxes: string }>(
    'SELECT id, modified, faces, boxes FROM photos');
  const out = new Map<string, ScannedPhoto>();
  for (const r of rows)
    out.set(r.id, { id: r.id, modified: r.modified, faces: r.faces ? toFloats(r.faces).slice() : new Float32Array(0), boxes: JSON.parse(r.boxes) });
  return out;
}

/** Saves a batch of scanned photos in one transaction: thousands of single writes would be slow. */
export async function savePhotos(photos: ScannedPhoto[]): Promise<void> {
  if (!photos.length) return;
  await write(d => d.withTransactionAsync(async () => {
    for (const p of photos)
      await d.runAsync('INSERT OR REPLACE INTO photos (id, modified, faces, boxes) VALUES (?, ?, ?, ?)',
        p.id, p.modified, p.faces.length ? bytes(p.faces) : null, JSON.stringify(p.boxes));
  }));
}

export async function forgetPhotos(ids: string[]): Promise<void> {
  if (!ids.length) return;
  await write(d => d.withTransactionAsync(async () => {
    for (const id of ids) await d.runAsync('DELETE FROM photos WHERE id = ?', id);
  }));
}

export async function loadRefs(): Promise<Reference[]> {
  const rows = await (await db()).getAllAsync<{ id: string; uri: string; emb: Uint8Array; created: number; box: string; aspect: number }>(
    'SELECT id, uri, emb, created, box, aspect FROM refs ORDER BY created');
  return rows.map(r => ({ ...r, emb: toFloats(r.emb).slice(), box: JSON.parse(r.box) }));
}

export async function addRef(r: Reference): Promise<void> {
  await write(async d => void await d.runAsync('INSERT OR REPLACE INTO refs (id, uri, emb, created, box, aspect) VALUES (?, ?, ?, ?, ?, ?)',
    r.id, r.uri, bytes(r.emb), r.created, JSON.stringify(r.box), r.aspect));
}

export async function removeRef(id: string): Promise<void> {
  await write(async d => void await d.runAsync('DELETE FROM refs WHERE id = ?', id));
}

export async function loadFavorites(): Promise<Set<string>> {
  const rows = await (await db()).getAllAsync<{ id: string }>('SELECT id FROM favorites');
  return new Set(rows.map(r => r.id));
}

export async function setFavorite(id: string, on: boolean): Promise<void> {
  await write(async d => {
    if (on) await d.runAsync('INSERT OR REPLACE INTO favorites (id, added) VALUES (?, ?)', id, Date.now());
    else await d.runAsync('DELETE FROM favorites WHERE id = ?', id);
  });
}

export async function getSetting(key: string): Promise<string | null> {
  const r = await (await db()).getFirstAsync<{ value: string }>('SELECT value FROM settings WHERE key = ?', key);
  return r?.value ?? null;
}

export async function setSetting(key: string, value: string): Promise<void> {
  await write(async d => void await d.runAsync('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', key, value));
}

/** Start over: forget every scan, reference and favorite. */
export async function eraseAll(): Promise<void> {
  await write(d => d.execAsync('DELETE FROM photos; DELETE FROM refs; DELETE FROM favorites; DELETE FROM settings;'));
}
