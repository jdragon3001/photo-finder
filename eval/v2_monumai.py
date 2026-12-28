"""Attempt 3 reader cross-check: 200 random MonuMAI facades (seed 0), renamed so the file name carries no style, for a blind read.

  uv run v2_monumai.py prep <MonuMAI_dataset dir>    -> data/v2/sheets/monumai/m-001.jpg ... + key.csv (code,expert_style,our_class)
  uv run v2_monumai.py score <reads.csv>...          agreement of a reader with the three-expert labels

MonuMAI (https://github.com/ari-dasci/OD-MonuMAI), CC BY 4.0 per its README; images were gathered from the Internet and an app,
so it is used only to check readers, never added to the splits.
"""
import csv
import glob
import random
import sys
from collections import Counter
from pathlib import Path

from PIL import Image

MAP = {"Hispanic-Muslim": "moorish", "Gothic": "gothic", "Renaissance": "renaissance", "Baroque": "baroque"}
OUT = Path("data/v2/sheets/monumai")

if sys.argv[1] == "prep":
    files = sorted(glob.glob(f"{sys.argv[2]}/*/*.jpg"))
    rng = random.Random(0)
    pick = rng.sample(files, 200)
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for n, f in enumerate(pick):
        code = f"m-{n + 1:03d}"
        im = Image.open(f).convert("RGB")
        im.thumbnail((1024, 1024), Image.LANCZOS)
        im.save(OUT / f"{code}.jpg", quality=90)
        style = Path(f).parent.name
        rows.append((code, style, MAP[style]))
    with open(OUT / "key.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["code", "expert_style", "our_class"]); w.writerows(rows)
    print(Counter(r[1] for r in rows))
else:
    key = {r["code"]: r["our_class"] for r in csv.DictReader(open(OUT / "key.csv"))}
    reads = {r["photo_id"]: r["label"] for f in sys.argv[2:] for r in csv.DictReader(open(f))}
    n = len([c for c in key if c in reads])
    ok = sum(reads[c] == key[c] for c in key if c in reads)
    noncls = sum(reads[c] in ("unclear", "other", "notbuilding", "interior") for c in key if c in reads)
    wrongcls = n - ok - noncls
    print(f"MonuMAI: {ok}/{n} = {ok / max(n, 1):.3f} agree with the experts' style; {noncls} read as no class (unclear/other/...); {wrongcls} read as a different class")
    for k, v in sorted(Counter((key[c], reads[c]) for c in key if c in reads and reads[c] != key[c]).items(), key=lambda x: -x[1]):
        print(f"  expert {k[0]} -> read {k[1]}: {v}")
    for s in sorted(set(key.values())):
        cs = [c for c in key if key[c] == s and c in reads]
        print(f"  {s}: {sum(reads[c] == s for c in cs)}/{len(cs)}")
