"""Embed every downloaded photo with the given candidate models (cached per model; only missing photos are computed)."""
import json
import sys
from pathlib import Path

import embed

files = json.load(open("data/raw/files.json"))
coco = json.load(open("data/raw/coco_files.json"))
path_of = {}
for f in files:
    if Path(f["path"]).exists():
        path_of[f["photo_id"] + "|" + f["building"]] = f["path"]
for c in coco:
    path_of[c["photo_id"] + "|"] = c["path"]
ids = sorted(path_of)
for name in sys.argv[1:]:
    e = embed.embeddings(name, ids, path_of)
    print(name, e.shape, flush=True)
