"""Step 2 audit: 300 random kept exterior photos + 100 random dropped exterior-kind photos, shuffled onto contact sheets for my own review."""
import csv, json, random
from pathlib import Path
import makesheets
V = json.load(open("data/raw/photo_verdicts.json"))
inman = {r["photo_id"] + "|" + r["building_id"] for r in csv.DictReader(open("data/manifest.csv")) if r["kind"] == "exterior"}
kept = sorted(k for k in inman)
dropped = sorted(k for k, v in V.items() if v["kind"] == "exterior" and not v["keep"])
rng = random.Random(2026)
K = rng.sample(kept, 300); D = rng.sample(dropped, 100)
rows = [{"key": k, "path": V[k]["path"], "truth": "kept"} for k in K] + [{"key": k, "path": V[k]["path"], "truth": "dropped"} for k in D]
rng.shuffle(rows)
idx = makesheets.build(rows, "clean/audit3", "a")
truth = {}
for s in idx:
    for i, k in enumerate(s["photos"]):
        truth[f"{Path(s['sheet']).name}:{i+1}"] = ("kept" if k in set(K) else "dropped", k)
json.dump(truth, open("clean/audit3/truth.json", "w"))
print(len(kept), "kept pool;", len(dropped), "dropped pool;", len(idx), "sheets")
