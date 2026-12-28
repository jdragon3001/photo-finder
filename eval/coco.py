"""Step 1d: everyday distractors from COCO val2017: CC BY / CC BY-SA only, captions mention no building words."""
import io
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from PIL import Image

BAN = re.compile(r"\b(building|buildings|house|houses|church|tower|temple|city|street|architecture|castle|bridge|ruin|ruins)\b", re.I)
inst = json.load(open("data/coco/annotations/instances_val2017.json"))
caps = json.load(open("data/coco/annotations/captions_val2017.json"))
lic = {l["id"]: l["name"] for l in inst["licenses"]}
captions = {}
for a in caps["annotations"]:
    captions.setdefault(a["image_id"], []).append(a["caption"])
keep = []
for im in inst["images"]:
    if im["license"] not in (4, 5):  # 4 = Attribution, 5 = Attribution-ShareAlike
        continue
    if any(BAN.search(c) for c in captions.get(im["id"], [])):
        continue
    keep.append(im)
print("licensed:", sum(i["license"] in (4, 5) for i in inst["images"]), "kept after caption filter:", len(keep))
out = Path("data/thumbs/coco")
out.mkdir(parents=True, exist_ok=True)


def fetch(im):
    p = out / f"{im['id']}.jpg"
    if not p.exists():
        r = requests.get(im["coco_url"], timeout=60)
        r.raise_for_status()
        img = Image.open(io.BytesIO(r.content)).convert("RGB")
        img.thumbnail((512, 512))
        img.save(p, quality=90)
    return {"photo_id": f"coco_{im['id']}", "path": str(p), "license": lic[im["license"]], "source_url": im["flickr_url"], "author": "Flickr user (see source URL)", "caption": captions[im["id"]][0]}


with ThreadPoolExecutor(8) as ex:
    rows = list(ex.map(fetch, keep))
json.dump(rows, open("data/raw/coco_files.json", "w"))
print("downloaded", len(rows))
