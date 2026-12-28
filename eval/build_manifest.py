"""Step 2/3: merge downloads, cleaning answers and Wikidata labels into data/manifest.csv (one row per photo of a building, plus everyday photos)."""
import csv
import glob
import json
import random
from pathlib import Path

import imagehash
from PIL import Image

from styles_config import STYLES

CAP_PER_BUILDING = 8
import os
MIN_EXT = int(os.environ.get("MIN_EXT", 4))
files = json.load(open("data/raw/files.json"))
coco = json.load(open("data/raw/coco_files.json"))
cands = json.load(open("data/raw/candidates.json"))
fine = json.load(open("data/raw/fine_candidates.json"))
tree = json.load(open("data/raw/commons_order_tree.json"))
plan = {b["q"]: b for b in json.load(open("data/raw/sampled_buildings.json"))}
sel = json.load(open("data/raw/selected.json"))
qid2style = {q: n for n, qs in STYLES.items() for q in qs}
ORDER = {"Q192664": "doric", "Q189548": "ionic", "Q54124": "corinthian"}

# cleaning answers: key "photo_id|building" -> dict. pass 2 (if any) must also say yes.
def load_clean(pattern):
    out = {}
    for f in sorted(glob.glob(pattern)):
        for r in csv.DictReader(open(f)):
            out[r["key"]] = r
    return out
sheet_index = {}
answers = {"1": {}, "2": {}}
for d in sorted(glob.glob("clean/pass*")):
    passno = Path(d).name[4]
    if not Path(d, "index.json").exists():
        continue
    idx = json.load(open(Path(d, "index.json")))
    m = {}
    for s in idx["sheets"]:
        base = Path(s["sheet"]).name
        for i, k in enumerate(s["photos"]):
            m[f"{Path(d).name}/{base}:{i + 1}"] = k
    for f in sorted(glob.glob(f"{d}/out/*.csv")):
        for r in csv.DictReader(open(f)):
            k = m.get(f"{Path(d).name}/{r['key']}")
            if k:
                answers[passno][k] = r


def yes(r, cols):
    return r is not None and all(r[c] == "yes" for c in cols)


def verdict(key, kind):
    b = key.split("|", 1)[1]
    is_fine = b.startswith("C:") or b in fine
    # fine classes (orders, temples): colonnades and ruins are the subject, so the one-building test is not applied to them
    cols = (["exterior", "photograph"] if is_fine else ["exterior", "one_building", "photograph"]) if kind == "exterior" else ["interior", "photograph"]
    a1 = answers["1"].get(key)
    if a1 is None:
        return None  # not yet checked
    ok = yes(a1, cols)
    if ok and answers["2"]:
        a2 = answers["2"].get(key)
        # pass 2 is a strict second look: an explicit "no" vetoes; "unsure" does not (strict mode needs "yes")
        ok = (yes(a2, cols) if os.environ.get("P2_RULE", "veto") == "strict" else all(a2[c] != "no" for c in cols)) if a2 is not None else ok
    return ok


rows_by_b = {}
unchecked = 0
for f in files:
    key = f"{f['photo_id']}|{f['building']}"
    if not Path(f["path"]).exists():
        continue
    v = verdict(key, f["kind"])
    if v is None:
        unchecked += 1
        continue
    a1 = answers["1"][key]
    f = {**f, "exterior": a1["exterior"], "one_building": a1["one_building"], "photograph": a1["photograph"], "interior": a1["interior"], "keep": int(v)}
    rows_by_b.setdefault(f["building"], []).append(f)
print("unchecked photos:", unchecked)
json.dump({f"{r['photo_id']}|{r['building']}": {"keep": r["keep"], "kind": r["kind"], "path": r["path"]} for rs in rows_by_b.values() for r in rs}, open("data/raw/photo_verdicts.json", "w"))

out_rows = []
dropped_buildings = 0
for b, rows in sorted(rows_by_b.items()):
    ext = sorted([r for r in rows if r["kind"] == "exterior" and r["keep"]], key=lambda r: r["photo_id"])
    random.Random(f"cap-{b}").shuffle(ext)
    if len(ext) < MIN_EXT:
        dropped_buildings += 1
        continue
    ext = ext[:CAP_PER_BUILDING]
    inter = [r for r in rows if r["kind"] == "interior" and r["keep"]][:3]
    # labels
    d = cands.get(b)
    f_ = fine.get(b)
    if b.startswith("C:"):
        t = tree[b[2:]]
        styles, countries, order, culture, role = [], [], t["order"], "", "fine"
    else:
        raw = set((d or f_)["styles"])
        countries = (d or f_)["countries"]
        styles = sorted({qid2style[q] for q in raw if q in qid2style} & set(sel["styles"]))
        orders = {ORDER[q] for q in raw if q in ORDER}
        src = set(f_["sources"]) if f_ else set()
        order = "|".join(sorted(orders | {s[6:] for s in src if s.startswith("order_")}))
        culture = "greek" if "greek_temple" in src and "roman_temple" not in src else "roman" if "roman_temple" in src and "greek_temple" not in src else "both" if src & {"greek_temple", "roman_temple"} else ""
        role = "fine" if f_ else "broad"
    for r in ext + inter:
        out_rows.append({"photo_id": r["photo_id"], "building_id": b, "kind": r["kind"], "title": r["title"], "license": r["license"], "author": r["author"],
                         "source_url": r["source_url"], "path": r["path"], "width": r["width"], "height": r["height"], "exterior": r["exterior"],
                         "one_building": r["one_building"], "photograph": r["photograph"], "interior": r["interior"],
                         "styles": "|".join(styles), "countries": "|".join(countries), "order": order, "culture": culture, "role": role})
for c in coco:
    out_rows.append({"photo_id": c["photo_id"], "building_id": "", "kind": "everyday", "title": c["caption"], "license": c["license"], "author": c["author"],
                     "source_url": c["source_url"], "path": c["path"], "width": "", "height": "", "exterior": "", "one_building": "", "photograph": "", "interior": "",
                     "styles": "", "countries": "", "order": "", "culture": "", "role": "everyday"})
print("buildings dropped (<%d clean exterior photos): %d" % (MIN_EXT, dropped_buildings))
for r in out_rows:
    r["phash"] = str(imagehash.phash(Image.open(r["path"]).convert("RGB")))
out_rows.sort(key=lambda r: (r["building_id"], r["photo_id"]))
with open("data/manifest.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out_rows[0].keys()))
    w.writeheader()
    w.writerows(out_rows)
print(len(out_rows), "manifest rows,", len({r["building_id"] for r in out_rows if r["building_id"]}), "buildings")
