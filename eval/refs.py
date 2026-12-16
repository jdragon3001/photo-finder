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
# C6 trial: the first held-out shape-A trial whose harness top 20 has at least 18 right by the labels (the plan's C6 asks for 18 of 20 right)
c6 = None
for f in files:
    o = load_trials(f)
    for t in o["trials"]:
        pool = np.array(t["pool"])
        sc = run.scores_for(method, E[np.array(t["A"]["examples"])], E[pool])
        order = run.rank_to_order(sc)
        if (np.array(t["labels"])[order[:20]] == 1).sum() >= 18:
            c6 = {}
            for s in "AC":
                sc = run.scores_for(method, E[np.array(t[s]["examples"])], E[pool])
                top = run.rank_to_order(sc)[:20]
                c6[s] = {"style": o["style"], "trial": t["k"], "shape": s, "folder": f"data/folders/{slug(o['style'])}_{t['k']:02d}",
                         "examples": [M[i]["path"] for i in t[s]["examples"]], "top20": [name_of(int(pool[i])) for i in top],
                         "labels": {name_of(int(pool[j])): int(t["labels"][j]) for j in range(len(pool))}}
            break
    if c6:
        break
print("C6 trial:", c6 and (c6["A"]["style"], c6["A"]["trial"]))
json.dump({"model": model, "method": method, "photos": photos, "trials": trials, "c6": c6}, open("results/parity_ref.json", "w"))
print("wrote parity_ref.json:", len(photos), "photos,", len(trials), "trial/shape entries")
