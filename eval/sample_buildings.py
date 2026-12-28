"""Step 1b: sample the buildings to download (seed 0) and list the fine-class temples."""
import json
import random

import wm

ci = json.load(open("data/raw/catinfo.json"))
sel = json.load(open("data/raw/selected.json"))
cands = json.load(open("data/raw/candidates.json"))
fine = json.load(open("data/raw/fine_candidates.json"))
PER_STYLE = 55
chosen = {}
for style in sel["styles"]:
    pool = [b for b in sel["candidates"][style] if b in ci and not ci[b]["missing"] and ci[b]["files"] >= 8]
    pool.sort()
    random.Random(f"sample-{style}").shuffle(pool)
    for b in pool[:PER_STYLE]:
        chosen.setdefault(b, {"q": b, "cat": ci[b]["resolved"][9:], "subcats": ci[b]["subcats"], "kind": "broad", "sampled_for": []})["sampled_for"].append(style)
n_broad = len(chosen)
for b, d in fine.items():
    if b in ci and not ci[b]["missing"] and ci[b]["files"] >= 6 and b not in chosen:
        chosen[b] = {"q": b, "cat": ci[b]["resolved"][9:], "subcats": ci[b]["subcats"], "kind": "fine", "sampled_for": []}
# Commons category trees: each subcategory of Ionic temples / Corinthian temples is one building
def subcats(cat):
    out, cont = [], {}
    while True:
        j = wm.get(wm.COMMONS, {"action": "query", "list": "categorymembers", "cmtitle": "Category:" + cat, "cmtype": "subcat", "cmlimit": 500, "format": "json", **cont}).json()
        out += [m["title"][9:] for m in j["query"]["categorymembers"]]
        if "continue" in j: cont = j["continue"]
        else: return out
tree = {}
for root, label in (("Ionic temples", "ionic"), ("Corinthian temples", "corinthian")):
    for s in subcats(root):
        j = wm.get(wm.COMMONS, {"action": "query", "titles": "Category:" + s, "prop": "categoryinfo", "format": "json"}).json()["query"]["pages"]
        p = next(iter(j.values())); info = p.get("categoryinfo", {})
        tree[s] = {"order": label, "files": info.get("files", 0), "subcats": info.get("subcats", 0)}
        if info.get("files", 0) >= 6 and not any(k in s.lower() for k in ("interior", "detail", "plan", "model")):
            chosen.setdefault("C:" + s, {"q": "C:" + s, "cat": s, "subcats": info.get("subcats", 0), "kind": "fine", "sampled_for": []})
json.dump(tree, open("data/raw/commons_order_tree.json", "w"), indent=1)
plan = list(chosen.values())
json.dump(plan, open("data/raw/sampled_buildings.json", "w"))
print("broad", n_broad, "total", len(plan), "tree", {k: v["files"] for k, v in tree.items()})
