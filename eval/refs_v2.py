"""v2 reference numbers for the browser checks C5 and C6 (winner in results/v2/winner.txt), and the folders they scan.

  uv run refs_v2.py   -> results/v2/parity_ref.json; data/v2/folders/<style>_<k>/ (hard links) for the trials used, and
                         data/v2/folders/speed-1000 for C8
Same selection rules as refs.py: C5 uses trials 0-2 of the first held-out style; C6 the first held-out shape-A trial whose harness
top 20 holds at least 18 right.
"""
import glob
import json
import os
import random
import shutil
import sys
from pathlib import Path

import numpy as np

sys.argv.append("--v2")
import run  # noqa: E402
from common import load_trials, slug  # noqa: E402

model, method = Path("results/v2/winner.txt").read_text().split()[0].split(":")
M = run.manifest()
E = run.emb(model)
root = Path("data/v2/folders")
if root.exists():
    shutil.rmtree(root)
root.mkdir(parents=True)
name_of = lambda i: f"{i:05d}{Path(M[i]['path']).suffix}"


def folder(style, t):
    d = root / f"{slug(style)}_{t['k']:02d}"
    if not d.exists():
        d.mkdir()
        for i in t["pool"]:
            os.link(os.path.abspath(M[i]["path"]), d / name_of(i))
    return str(d)


def entry(style, t, s, pool):
    order = run.rank_to_order(run.scores_for(method, E[np.array(t[s]["examples"])], E[pool]))
    return {"style": style, "trial": t["k"], "shape": s, "folder": folder(style, t),
            "examples": [M[i]["path"] for i in t[s]["examples"]], "top20": [name_of(int(pool[i])) for i in order[:20]],
            "labels": {name_of(int(pool[j])): int(t["labels"][j]) for j in range(len(pool))}}


files = sorted(glob.glob("data/v2/splits/heldout/*.json.gz"))
first = load_trials(files[0])
trials = [entry(first["style"], t, s, np.array(t["pool"])) for t in first["trials"][:3] for s in "ABC"]
rng = random.Random(0)
ids = [r["i"] for r in M if r["kind"] == "exterior"]
rng.shuffle(ids)
photos = [{"path": M[i]["path"], "emb": E[i].reshape(-1).tolist()} for i in ids[:50]]
c6 = None
for f in files:
    o = load_trials(f)
    for t in o["trials"]:
        pool = np.array(t["pool"])
        order = run.rank_to_order(run.scores_for(method, E[np.array(t["A"]["examples"])], E[pool]))
        if (np.array(t["labels"])[order[:20]] == 1).sum() >= 18:
            c6 = {s: entry(o["style"], t, s, pool) for s in "AC"}
            break
    if c6:
        break
sp = root / "speed-1000"
sp.mkdir()
for i in ids[:1000]:
    os.link(os.path.abspath(M[i]["path"]), sp / name_of(i))
json.dump({"model": model, "method": method, "photos": photos, "trials": trials, "c6": c6}, open("results/v2/parity_ref.json", "w"))
print("C6 trial:", c6 and (c6["A"]["style"], c6["A"]["trial"]), "| wrote results/v2/parity_ref.json:", len(photos), "photos,", len(trials), "entries")
