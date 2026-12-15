// Development check, opened with photofinder://selftest: scans every photo on the device and
// writes the faces found to selftest.json, to compare with tools/reference.py on the same photos.
import { File, Paths } from 'expo-file-system';
import { listPhotos } from '../library/cameraRoll';
import { analyze, loadModels } from '../faces/scanner';
import { DIM } from '../faces/fingerprints';

export async function runSelftest(onProgress: (msg: string) => void, limit = Infinity): Promise<string> {
  const t0 = Date.now();
  const { accelerator } = await loadModels();
  const loadMs = Date.now() - t0;
  const photos = (await listPhotos()).slice(0, limit);
  const out: Record<string, { boxes: number[]; emb: number[][]; ref?: boolean; created: number }> = {};
  const times: number[] = [];
  let done = 0;
  const queue = [...photos];
  const lane = async () => {
    for (let p; (p = queue.shift());) {
      const t = Date.now();
      let a = await analyze(p.id);
      let ref = false;
      if (!a.boxes.length) { a = await analyze(p.id, true); ref = a.boxes.length > 0; }
      times.push(Date.now() - t);
      const emb: number[][] = [];
      for (let i = 0; i < a.boxes.length; i++) emb.push(Array.from(a.faces.subarray(i * DIM, (i + 1) * DIM), x => Math.round(x * 1e5) / 1e5));
      out[p.filename ?? p.id] = { boxes: a.flatBoxes, emb, ...(ref && { ref }), created: p.created };
      if (++done % 20 === 0) onProgress(`${done} / ${photos.length}`);
    }
  };
  const wall = Date.now();
  await Promise.all([lane(), lane()]);
  const wallMs = Date.now() - wall;
  times.sort((a, b) => a - b);
  const summary = { accelerator, loadMs, photos: photos.length, wallMs, perPhotoMs: Math.round(wallMs / Math.max(1, photos.length)), medianMs: times[times.length >> 1] };
  const file = new File(Paths.document, 'selftest.json');
  await file.write(JSON.stringify({ summary, photos: out }));
  return JSON.stringify(summary);
}
