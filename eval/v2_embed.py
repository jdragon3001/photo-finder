"""Attempt 3: embed every v2 photo and the COCO everyday photos with the given models (cached per model; only missing ids are computed)."""
import csv
import json
import sys

import embed

path_of = {r["photo_id"] + "|" + r["building_id"]: r["path"] for r in csv.DictReader(open("data/v2/photos.csv"))}
for c in json.load(open("data/raw/coco_files.json")):
    path_of[c["photo_id"] + "|"] = c["path"]
ids = sorted(path_of)
for name in sys.argv[1:]:
    e = embed.embeddings(name, ids, path_of)
    print(name, e.shape, flush=True)
