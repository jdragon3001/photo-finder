// Everything the app remembers lives in this browser's IndexedDB; nothing is uploaded.
const DB = 'find-buildings-3', VERSION = 2;   // -3: one 768-d vector per photo (224 px); version 2 adds 'crops' (pass 2: building boxes and their vectors)
const STORES = ['photos', 'scans', 'profiles', 'settings', 'crops'];

const open = new Promise((resolve, reject) => {
  const req = indexedDB.open(DB, VERSION);
  req.onupgradeneeded = () => STORES.forEach(s => req.result.objectStoreNames.contains(s) || req.result.createObjectStore(s));
  req.onsuccess = () => resolve(req.result);
  req.onerror = () => reject(req.error);
});

async function tx(store, mode, fn) {
  const db = await open;
  return new Promise((resolve, reject) => {
    const t = db.transaction(store, mode);
    const req = fn(t.objectStore(store));
    t.oncomplete = () => resolve(req?.result);
    t.onerror = () => reject(t.error);
  });
}

export const get = (store, key) => tx(store, 'readonly', s => s.get(key));
export const put = (store, key, value) => tx(store, 'readwrite', s => s.put(value, key));
export const del = (store, key) => tx(store, 'readwrite', s => s.delete(key));

export async function all(store) {
  const db = await open;
  return new Promise((resolve, reject) => {
    const out = new Map();
    const req = db.transaction(store).objectStore(store).openCursor();
    req.onsuccess = () => {
      const c = req.result;
      if (!c) return resolve(out);
      out.set(c.key, c.value);
      c.continue();
    };
    req.onerror = () => reject(req.error);
  });
}
