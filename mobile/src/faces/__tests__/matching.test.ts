// Run: npm test
/// <reference types="node" />
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { DIM, pickReferenceFace, toFloats, type Box } from '../fingerprints';
import { addReference, matchesAbove, scoreAll } from '../matching';

const unit = (axis: number, wobble = 0) => {
  const v = new Float32Array(DIM); v[axis] = Math.sqrt(1 - wobble * wobble); v[(axis + 1) % DIM] = wobble; return v;
};
const photo = (...faces: Float32Array[]) => { const out = new Float32Array(faces.length * DIM); faces.forEach((f, i) => out.set(f, i * DIM)); return out; };

test('a photo scores by its best face against its best reference', () => {
  const me = unit(0), other = unit(5);
  const photos: [string, Float32Array][] = [['group', photo(other, unit(0, 0.6))], ['stranger', photo(other)], ['empty', new Float32Array()]];
  const s = scoreAll(photos, [me]);
  assert.ok(Math.abs(s.get('group')! - 0.8) < 1e-6);
  assert.equal(s.get('stranger'), 0);
  assert.equal(s.has('empty'), false);
});

test('adding a reference only raises scores, matching a full rescore', () => {
  const photos: [string, Float32Array][] = [['a', photo(unit(1))], ['b', photo(unit(0, 0.6))]];
  const s = scoreAll(photos, [unit(0)]);
  addReference(s, photos, unit(1));
  assert.deepEqual([...s], [...scoreAll(photos, [unit(0), unit(1)])]);
});

test('matches are at or above the threshold, best first, ties stable', () => {
  const m = matchesAbove(new Map([['x', 0.3], ['y', 0.9], ['z', 0.29], ['w', 0.3]]), 0.3);
  assert.deepEqual(m.map(r => r.id), ['y', 'w', 'x']);
});

test('reference face: biggest without references, most similar with them', () => {
  const faces = photo(unit(3), unit(0, 0.1));
  const boxes: Box[] = [[0, 0, 0.5, 0.5], [0.6, 0.6, 0.7, 0.7]];
  assert.equal(pickReferenceFace(faces, boxes, []), 0);
  assert.equal(pickReferenceFace(faces, boxes, [unit(0)]), 1);
  assert.equal(pickReferenceFace(new Float32Array(), [], []), -1);
});

test('native float bytes read back exactly, even when misaligned', () => {
  const f = new Float32Array([1.5, -2.25]);
  const bytes = new Uint8Array(9); bytes.set(new Uint8Array(f.buffer), 1);
  assert.deepEqual([...toFloats(bytes.subarray(1))], [1.5, -2.25]);
});
