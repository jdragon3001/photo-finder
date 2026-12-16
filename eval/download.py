"""Step 1c: download the 512 px Commons thumbnails (<= 8 in flight, honour 429 Retry-After)."""
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import wm

listing = json.load(open("data/raw/listing.json"))
jobs = []
for q, d in listing.items():
    for kind in ("exterior", "interior"):
        for f in d.get(kind, []):
            pid = hashlib.sha1(f["title"].encode()).hexdigest()[:14]
            ext = ".png" if f["thumb_url"].lower().endswith(".png") else ".jpg"
            jobs.append({**f, "building": q, "kind": kind, "photo_id": pid, "path": f"data/thumbs/{q.replace(':', '_').replace('/', '_')}/{pid}{ext}"})
# the same file can sit in two buildings' categories: download once, record both rows
seen = set()
uniq = []
for j in jobs:
    key = (j["photo_id"], j["building"])
    if key in seen:
        continue
    seen.add(key)
    uniq.append(j)
json.dump(uniq, open("data/raw/files.json", "w"))
# download round-robin by photo rank inside each building, so an early stop leaves every building with its first photos
rank = {}
for j in uniq:
    j["_rank"] = rank.get(j["building"], 0)
    rank[j["building"]] = j["_rank"] + 1
uniq = sorted(uniq, key=lambda j: (j["_rank"], j["building"]))
print(len(uniq), "rows,", len({j["photo_id"] for j in uniq}), "distinct files", flush=True)
done_paths = {}


def fetch(j):
    p = Path(j["path"])
    if p.exists() and p.stat().st_size > 1000:
        return True
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        r = wm.get(j["thumb_url"], timeout=30, retries=4)
        if r.status_code != 200 or len(r.content) < 1000:
            return False
        p.write_bytes(r.content)
        return True
    except Exception:
        return False


with ThreadPoolExecutor(8) as ex:
    ok = 0
    for i, r in enumerate(ex.map(fetch, uniq)):
        ok += bool(r)
        if i % 500 == 0:
            print(i, ok, flush=True)
print("downloaded ok", ok, "of", len(uniq))
