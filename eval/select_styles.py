"""Step 1b: pick the 30 largest broad styles and list each one's candidate buildings."""
import json
from styles_config import STYLES

counts = {l.split("\t")[0]: int(l.split("\t")[2]) for l in open("data/raw/styles_labelled.tsv")}
size = {name: sum(counts.get(q, 0) for q in qids) for name, qids in STYLES.items()}
top = sorted(size, key=size.get, reverse=True)[:30]
cands = json.load(open("data/raw/candidates.json"))
out = {}
for name in top:
    members = set(STYLES[name])
    out[name] = [b for b, d in cands.items() if members & set(d["styles"])]
json.dump({"styles": top, "wikidata_counts": {n: size[n] for n in top}, "candidates": out}, open("data/raw/selected.json", "w"), indent=1)
for n in top: print(n, size[n], len(out[n]))
