"""Step 1b: files/subcategory counts of every candidate's Commons category (50 titles per call)."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import wm

cands = json.load(open("data/raw/candidates.json"))
fine = json.load(open("data/raw/fine_candidates.json"))
sel = json.load(open("data/raw/selected.json"))
keep = set(b for v in sel["candidates"].values() for b in v)
cats = {q: d["cat"] for q, d in cands.items() if q in keep}
for q, d in fine.items():
    cats[q] = d["cat"]
OUT = Path("data/raw/catinfo.json")
done = json.load(open(OUT)) if OUT.exists() else {}
todo = [q for q in cats if q not in done]
batches = [todo[i:i + 50] for i in range(0, len(todo), 50)]


def run(batch):
    titles = "|".join("Category:" + cats[q] for q in batch)
    j = wm.get(wm.COMMONS, {"action": "query", "titles": titles, "prop": "categoryinfo", "format": "json", "redirects": 1}).json()["query"]
    norm = {n["from"]: n["to"] for n in j.get("normalized", [])}
    red = {n["from"]: n["to"] for n in j.get("redirects", [])}
    info = {}
    for p in j["pages"].values():
        ci = p.get("categoryinfo", {})
        info[p["title"]] = {"files": ci.get("files", 0), "subcats": ci.get("subcats", 0), "missing": "missing" in p}
    out = {}
    for q in batch:
        t = "Category:" + cats[q]
        t = norm.get(t, t)
        t = red.get(t, t)
        out[q] = {**info.get(t, {"files": 0, "subcats": 0, "missing": True}), "resolved": t}
    return out


with ThreadPoolExecutor(6) as ex:
    for i, r in enumerate(ex.map(run, batches)):
        done.update(r)
        if i % 20 == 0:
            print(i, len(batches), flush=True)
            json.dump(done, OUT.open("w"))
json.dump(done, OUT.open("w"))
print("done", len(done))
