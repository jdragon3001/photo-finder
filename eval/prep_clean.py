"""Step 2: contact sheets + one brief-sized batch per Haiku worker. usage: prep_clean.py <pass> [per_worker_sheets]"""
import json
import os
import random
import sys
from pathlib import Path

import makesheets

passno = sys.argv[1]
per_worker = int(sys.argv[2]) if len(sys.argv) > 2 else 25
files = json.load(open("data/raw/files.json"))
coco = json.load(open("data/raw/coco_files.json"))
rows = []
for f in files:
    if Path(f["path"]).exists():
        rows.append({"key": f"{f['photo_id']}|{f['building']}", "path": f["path"]})
import glob
if passno[0] == "1":
    done = set()
    for f in glob.glob("clean/pass1*/index.json"):
        for sh in json.load(open(f))["sheets"]:
            done.update(sh["photos"])
    rows = [r for r in rows if r["key"] not in done]
elif passno[0] == "2":
    first = {r["key"] for r in json.load(open("data/raw/pass2_keys.json"))} if Path("data/raw/pass2_keys.json").exists() else None
    rows = [r for r in rows if first is None or r["key"] in first]
random.Random(7).shuffle(rows)
out = Path(f"clean/pass{passno}")
idx = makesheets.build(rows, out / "sheets", "s")
batches = []
for b in range(0, len(idx), per_worker):
    chunk = idx[b:b + per_worker]
    bid = f"w{b // per_worker:03d}"
    keys = [f"{os.path.basename(s['sheet'])}:{i + 1}" for s in chunk for i in range(len(s["photos"]))]
    json.dump(keys, open(out / f"{bid}_expected.json", "w"))
    json.dump([s["sheet"] for s in chunk], open(out / f"{bid}_sheets.json", "w"))
    batches.append(bid)
json.dump({"sheets": idx, "batches": batches}, open(out / "index.json", "w"))
print(len(rows), "photos", len(idx), "sheets", len(batches), "batches")
