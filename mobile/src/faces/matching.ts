// Scores every scanned photo against your reference faces, kept up to date as either side changes.
import { DIM } from './fingerprints';

export type Scores = Map<string, number>;

/** Best similarity between any face in the photo and any of the given references. */
export function bestAgainst(faces: Float32Array, refs: Float32Array[]): number {
  let best = -1;
  for (let o = 0; o < faces.length; o += DIM) {
    for (const r of refs) {
      let s = 0;
      for (let j = 0; j < DIM; j++) s += faces[o + j] * r[j];
      if (s > best) best = s;
    }
  }
  return best;
}

/** Adding a reference only ever raises scores, so only the new reference needs checking. */
export function addReference(scores: Scores, photos: Iterable<[string, Float32Array]>, ref: Float32Array): void {
  for (const [id, faces] of photos) {
    if (!faces.length) continue;
    const s = bestAgainst(faces, [ref]);
    if (s > (scores.get(id) ?? -1)) scores.set(id, s);
  }
}

export function scoreAll(photos: Iterable<[string, Float32Array]>, refs: Float32Array[]): Scores {
  const scores: Scores = new Map();
  if (!refs.length) return scores;
  for (const [id, faces] of photos) if (faces.length) scores.set(id, bestAgainst(faces, refs));
  return scores;
}

export type Match = { id: string; score: number };

/** Photos at or above the threshold, best first. */
export function matchesAbove(scores: Scores, threshold: number): Match[] {
  const out: Match[] = [];
  for (const [id, score] of scores) if (score >= threshold) out.push({ id, score });
  return out.sort((a, b) => b.score - a.score || (a.id < b.id ? -1 : 1));
}
