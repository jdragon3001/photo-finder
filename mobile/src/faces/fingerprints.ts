// Face fingerprints: 512 numbers per face that come out nearly the same every time
// the models see the same person. Pure maths, no I/O.

export const DIM = 512;
/** No false matches at this setting in testing on real wedding photos (same as photofinder.dev). */
export const DEFAULT_THRESHOLD = 0.3;
export const LOOSEST = 0.1;
export const STRICTEST = 0.6;

export type Box = [number, number, number, number];

/** Native code hands back little-endian float32 bytes; this views them as numbers. */
export function toFloats(bytes: Uint8Array): Float32Array {
  if (bytes.byteOffset % 4 === 0) return new Float32Array(bytes.buffer, bytes.byteOffset, bytes.byteLength / 4);
  return new Float32Array(bytes.slice().buffer);
}

export function boxesOf(flat: number[]): Box[] {
  const out: Box[] = [];
  for (let i = 0; i + 3 < flat.length; i += 4) out.push([flat[i], flat[i + 1], flat[i + 2], flat[i + 3]]);
  return out;
}

/** Similarity of face `i` in `faces` to fingerprint `ref` (both unit length, so the dot product). */
export function similarity(faces: Float32Array, i: number, ref: Float32Array): number {
  let s = 0;
  const o = i * DIM;
  for (let j = 0; j < DIM; j++) s += faces[o + j] * ref[j];
  return s;
}

const area = (b: Box) => (b[2] - b[0]) * (b[3] - b[1]);

/**
 * Which face in a reference photo is you. A photo of you: the biggest face.
 * A group photo you marked "this is me": the face most like your other references.
 */
export function pickReferenceFace(faces: Float32Array, boxes: Box[], known: Float32Array[]): number {
  if (!boxes.length) return -1;
  let best = 0;
  if (known.length) {
    let bestSim = -Infinity;
    for (let i = 0; i < boxes.length; i++) {
      const s = Math.max(...known.map(k => similarity(faces, i, k)));
      if (s > bestSim) { bestSim = s; best = i; }
    }
    return best;
  }
  for (let i = 1; i < boxes.length; i++) if (area(boxes[i]) > area(boxes[best])) best = i;
  return best;
}

export function faceAt(faces: Float32Array, i: number): Float32Array {
  return faces.slice(i * DIM, (i + 1) * DIM);
}

/** Shown to people as a percentage, as on the web. */
export const percent = (score: number) => Math.max(0, Math.round(score * 100));
