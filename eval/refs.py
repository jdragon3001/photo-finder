"""Reference numbers from the Python harness for the browser checks C5 and C6 (winner model and method)."""
import glob
import json
import random
from pathlib import Path

import numpy as np

import run
from common import *

model, method = Path("results/winner.txt").read_text().split()[0].split(":")
M = run.manifest()
E = run.emb(model)
name_of = lambda i: f"{i:05d}{Path(M[i]['path']).suffix}"
files = sorted(glob.glob("data/splits/heldout/*.json.gz"))
first = load_trials(files[0])
trials = []
c6 = {}
for t in first["trials"][:3]:
    pool = np.array(t["pool"])
    for s in "ABC":
        Q = E[np.array(t[s]["examples"])]
        sc = run.scores_for(method, Q, E[pool])
        order = run.rank_to_order(sc)
        top = [name_of(int(pool[i])) for i in order[:20]]
        entry = {"style": first["style"], "trial": t["k"], "shape": s, "folder": f"data/folders/{slug(first['style'])}_{t['k']:02d}",
                 "examples": [M[i]["path"] for i in t[s]["examples"]], "top20": top,
                 "labels": {name_of(int(pool[j])): int(t["labels"][j]) for j in range(len(pool))}}
        trials.append(entry)
rng = random.Random(0)
ids = [r["i"] for r in M if r["kind"] == "exterior"]
rng.shuffle(ids)
photos = [{"path": M[i]["path"], "emb": E[i].tolist()} for i in ids[:50]]
json.dump({"model": model, "method": method, "photos": photos, "trials": trials}, open("results/parity_ref.json", "w"))
print("wrote parity_ref.json:", len(photos), "photos,", len(trials), "trial/shape entries")
