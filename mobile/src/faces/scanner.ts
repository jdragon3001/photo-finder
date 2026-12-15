// The on-device face models, behind the native FaceScanner module.
import FaceScanner from '../../modules/face-scanner';
import { boxesOf, toFloats, type Box } from './fingerprints';

export type Analysis = { faces: Float32Array; boxes: Box[]; flatBoxes: number[]; width: number; height: number };

let ready: Promise<{ accelerator: string }> | null = null;
export const loadModels = () => (ready ??= FaceScanner.load().catch(e => { ready = null; throw e; }));

export async function analyze(uri: string, reference = false): Promise<Analysis> {
  await loadModels();
  const r = await FaceScanner.analyze(uri, reference);
  // Copy out of the native buffer so it can be kept.
  const faces = toFloats(r.embeddings).slice();
  return { faces, boxes: boxesOf(r.boxes), flatBoxes: r.boxes.map(n => Math.round(n * 10000) / 10000), width: r.width, height: r.height };
}
