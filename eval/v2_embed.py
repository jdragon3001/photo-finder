"""Attempt 3: embed every v2 photo and the COCO everyday photos with the given models (cached per model; only missing ids are computed)."""
import csv
import json
import sys

import embed

path_of = {r["photo_id"] + "|" + r["building_id"]: r["path"] for r in csv.DictReader(open("data/v2/photos.csv"))}
for c in json.load(open("data/raw/coco_files.json")):
    path_of[c["photo_id"] + "|"] = c["path"]
import os
want = set()
for f in ("data/v2/labels.csv", "data/v2/more_2_kept.csv", "data/v2/more_2_third.csv"):
    if os.path.exists(f):
        want |= {r["photo_id"] for r in csv.DictReader(open(f))}
# only photos that can carry a label, plus COCO; unlabelled photos never enter a trial
ids = sorted(k for k in path_of if k.endswith("|") or k.split("|")[0] in want) if "--all" not in sys.argv else sorted(path_of)
sys.argv = [a for a in sys.argv if a != "--all"]
for name in sys.argv[1:]:
    e = embed.embeddings(name, ids, path_of)
    print(name, e.shape, flush=True)
