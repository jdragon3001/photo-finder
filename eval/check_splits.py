"""C1: no trial's example photos and pool share a building or a near-duplicate photo. Frozen once C1 passes.

  uv run check_splits.py --all          exits 0 when every trial file is clean
  uv run check_splits.py --plant-leak   plants one example photo into a pool; must exit 1 naming it
  add --v2 to check attempt 3's splits (data/v2/manifest.csv, data/v2/splits/) instead of attempt 2's
"""
import copy
import glob
import sys

import numpy as np

import embed
from common import *

V2 = "--v2" in sys.argv
M = load_manifest("data/v2/manifest.csv" if V2 else "data/manifest.csv")
for r in M:
    r["rid"] = r["photo_id"] + "|" + r["building_id"]
REF = embed.embeddings(REF_MODEL, [r["rid"] for r in M], {r["rid"]: r["path"] for r in M})
PH = np.array([int(r["phash"], 16) for r in M], dtype=np.uint64)
POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)
BLD = [r["building_id"] for r in M]
PID = [r["photo_id"] for r in M]


def check_trial(style, t, shape):
    ex = np.array(t[shape]["examples"])
    pool = np.array(t["pool"])
    errs = []
    want = {"A": (1, 4), "B": (2, 4), "C": (4, 4)}[shape]
    if len(t[shape]["buildings"]) != want[0] or len(ex) != want[1]:
        errs.append(f"{style} trial {t['k']} shape {shape}: wrong example shape")
    if len(pool) != POOL_SIZE or len(set(pool.tolist())) != len(pool):
        errs.append(f"{style} trial {t['k']}: pool is not {POOL_SIZE} distinct photos")
    ex_set = set(ex.tolist())
    for i in pool[np.isin(pool, ex)]:
        errs.append(f"LEAK {style} trial {t['k']} shape {shape}: example photo {M[i]['rid']} is in the pool")
    exb = set(t[shape]["buildings"])
    for i in pool:
        if BLD[i] and BLD[i] in exb:
            errs.append(f"LEAK {style} trial {t['k']} shape {shape}: pool photo {M[i]['rid']} is from example building {BLD[i]}")
    pid_ex = {PID[i] for i in ex}
    for i in pool:
        if PID[i] in pid_ex and i not in ex_set:
            errs.append(f"LEAK {style} trial {t['k']} shape {shape}: pool photo {M[i]['rid']} is the same file as an example photo")
    x = (PH[pool][:, None] ^ PH[ex][None, :]).astype(np.uint64)
    ham = POP[x.view(np.uint8).reshape(x.shape + (8,))].sum(-1)
    for a, b in zip(*np.where(ham <= PHASH_MAX)):
        errs.append(f"LEAK {style} trial {t['k']} shape {shape}: pool photo {M[pool[a]]['rid']} has perceptual hash distance {ham[a, b]} to example {M[ex[b]]['rid']}")
    cos = REF[pool] @ REF[ex].T
    for a, b in zip(*np.where(cos >= COS_MAX)):
        errs.append(f"LEAK {style} trial {t['k']} shape {shape}: pool photo {M[pool[a]]['rid']} has embedding cosine {cos[a, b]:.3f} to example {M[ex[b]]['rid']}")
    n_pos = sum(1 for c in t["labels"] if c == 1)
    if not (0.02 * POOL_SIZE <= n_pos <= 0.05 * POOL_SIZE):
        errs.append(f"{style} trial {t['k']}: target share {n_pos}/{POOL_SIZE} outside 2-5%")
    return errs


def run(files, mutate=None):
    errs, n = [], 0
    for f in files:
        o = load_trials(f)
        for t in o["trials"]:
            if mutate:
                t = mutate(t)
            for shape in "ABC":
                errs += check_trial(o["style"], t, shape)
                n += 1
    return errs, n


if __name__ == "__main__":
    files = sorted(glob.glob("data/v2/splits/*/*.json.gz" if V2 else "data/splits/*/*.json.gz"))
    if "--plant-leak" in sys.argv:
        def plant(t):
            if t["k"] != 0:
                return t
            t = copy.deepcopy(t)
            t["pool"][0] = t["A"]["examples"][0]  # one example photo planted into the pool
            return t
        errs, n = run(files[:1], plant)
        for e in errs[:5]:
            print(e)
        print(f"{len(errs)} problems found")
        sys.exit(1 if errs else 0)
    if "--all" in sys.argv:
        errs, n = run(files)
        for e in errs[:50]:
            print(e)
        print(f"checked {n} (trial, shape) pairs in {len(files)} trial files: {len(errs)} problems")
        sys.exit(1 if errs else 0)
    print(__doc__)
    sys.exit(2)
