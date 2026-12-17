"""Attempt 3, step B: list up to PER photos per candidate building (free licences only), add interior candidates, download 960 px copies.

Commons serves thumbnails only at standard widths; 960 px is the bucket nearest the plan's 1024 px labelling copy. The same file is the
embedding input (every model resizes to 224-256 px itself), so labels and embeddings come from one file.
Writes data/v2/photos.csv (photo_id,building_id,kind,title,license,author,source_url,thumb_url,path).
"""
import csv
import hashlib
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import wm
from list_files import LIC_BAD, LIC_OK, strip_html
from v2_classes import FINE

PER = {"fine": 7, "broad": 6}
INTERIOR_N = 250


def gen_files(cat, limit=60):
    j = wm.get(wm.COMMONS, {"action": "query", "generator": "categorymembers", "gcmtitle": "Category:" + cat, "gcmtype": "file", "gcmlimit": limit,
                            "prop": "imageinfo", "iiprop": "url|extmetadata|mime|size", "iiurlwidth": 960,
                            "iiextmetadatafilter": "LicenseShortName|Artist|Credit", "format": "json"}).json()
    res = []
    for p in j.get("query", {}).get("pages", {}).values():
        ii = (p.get("imageinfo") or [None])[0]
        if not ii or not ii.get("thumburl") or ii.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
            continue
        if min(ii.get("width", 0), ii.get("height", 0)) < 400:
            continue
        md = ii.get("extmetadata", {})
        lic = (md.get("LicenseShortName") or {}).get("value", "")
        if not lic or LIC_BAD.search(lic) or not LIC_OK.match(lic.strip()):
            continue
        res.append({"title": p["title"], "license": lic, "author": strip_html((md.get("Artist") or {}).get("value")) or strip_html((md.get("Credit") or {}).get("value")),
                    "source_url": ii["descriptionurl"], "thumb_url": ii["thumburl"]})
    res.sort(key=lambda f: f["title"])
    return res


def pid_of(title):
    return hashlib.sha1(title.encode()).hexdigest()[:14]


def path_of(q, pid, url):
    ext = ".png" if url.lower().split("?")[0].endswith(".png") else ".jpg"
    return f"data/thumbs/{q.replace(':', '_').replace('/', '_')}/{pid}{ext}"


def list_building(item):
    q, v = item
    n = PER["fine"] if v["proposed"] in FINE + ["doric", "ionic", "corinthian"] else PER["broad"]
    try:
        files = OLD[q]["exterior"] if q in OLD and len(OLD[q].get("exterior", [])) >= n else gen_files(v["cat"])
    except Exception as e:
        return q, []
    files = [f for f in files if not any(w in f["title"].lower() for w in ("interior", "plan", "map", "drawing", "postcard", "logo", ".svg"))]
    random.Random(f"v2photos-{q}").shuffle(files)
    return q, files[:n]


def fetch(r):
    p = Path(r["path"])
    if p.exists() and p.stat().st_size > 1000:
        return True
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        x = wm.get(r["thumb_url"], timeout=30, retries=5)
        if x.status_code != 200 or len(x.content) < 1000:
            return False
        p.write_bytes(x.content)
        return True
    except Exception:
        return False


if __name__ == "__main__":
    OLD = json.load(open("data/raw/listing.json"))
    cand = json.load(open("data/v2/candidates.json"))
    lp = Path("data/v2/listing.json")
    listing = json.load(open(lp)) if lp.exists() else {}
    todo = [(q, v) for q, v in cand.items() if q not in listing]
    print(len(todo), "buildings to list", flush=True)
    with ThreadPoolExecutor(6) as ex:
        for i, (q, fs) in enumerate(ex.map(list_building, todo)):
            listing[q] = fs
            if i % 100 == 0:
                print("listed", i, flush=True)
                json.dump(listing, open(lp, "w"))
    json.dump(listing, open(lp, "w"))
    rows, seen = [], set()
    for q, fs in listing.items():
        for f in fs:
            pid = pid_of(f["title"])
            if pid in seen:  # one file in two buildings' categories: keep it once, under the first building
                continue
            seen.add(pid)
            rows.append({"photo_id": pid, "building_id": q, "kind": "exterior", **{k: f[k] for k in ("title", "license", "author", "source_url", "thumb_url")},
                         "path": path_of(q, pid, f["thumb_url"])})
    # interior candidates: attempt 2's interior photos of buildings not in the v2 set (already downloaded)
    old_m = [r for r in csv.DictReader(open("data/manifest.csv")) if r["kind"] == "interior" and r["building_id"] not in cand and r["photo_id"] not in seen]
    random.Random("v2-interiors").shuffle(old_m)
    files_old = {f["photo_id"]: f for f in json.load(open("data/raw/files.json"))}
    for r in old_m[:INTERIOR_N]:
        f = files_old.get(r["photo_id"], {})
        rows.append({"photo_id": r["photo_id"], "building_id": r["building_id"], "kind": "interior", "title": r["title"], "license": r["license"],
                     "author": r["author"], "source_url": r["source_url"], "thumb_url": f.get("thumb_url", ""), "path": r["path"]})
    print(len(rows), "photo rows; downloading", flush=True)
    with ThreadPoolExecutor(8) as ex:
        ok = list(ex.map(fetch, rows))
    rows = [r for r, o in zip(rows, ok) if o]
    with open("data/v2/photos.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(len(rows), "photos downloaded and listed;", sum(1 for o in ok if not o), "failed")
