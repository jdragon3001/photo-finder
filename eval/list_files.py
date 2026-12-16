"""Step 1c: for each sampled building list photos in its Commons category (and its Interior-of subcategories), keep free licences, record author/licence/source."""
import json
import random
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import wm

PER_BUILDING = 10
PER_BUILDING_INTERIOR = 3
OK_EXT = (".jpg", ".jpeg", ".png", ".webp")
LIC_OK = re.compile(r"^(CC0.*|CC[- ]BY([- ]SA)?([- ]\d\.\d)?( [A-Za-z]{2,3})?|Public domain.*|PD[- ].*|No restrictions.*)$", re.I)
LIC_BAD = re.compile(r"(NC|ND|GFDL|GPL|fair use|copyrighted)", re.I)


def strip_html(s):
    return re.sub(r"<[^>]+>", "", s or "").strip()[:200]


def gen_files(cat, limit=50):
    """One call: first `limit` files of a category with url, size, licence, author."""
    j = wm.get(wm.COMMONS, {"action": "query", "generator": "categorymembers", "gcmtitle": "Category:" + cat, "gcmtype": "file", "gcmlimit": limit,
                            "prop": "imageinfo", "iiprop": "url|extmetadata|mime|size", "iiurlwidth": 512,
                            "iiextmetadatafilter": "LicenseShortName|Artist|Credit", "format": "json"}).json()
    res = []
    for p in j.get("query", {}).get("pages", {}).values():
        ii = (p.get("imageinfo") or [None])[0]
        if not ii or not ii.get("thumburl") or ii.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
            continue
        md = ii.get("extmetadata", {})
        lic = (md.get("LicenseShortName") or {}).get("value", "")
        if not lic or LIC_BAD.search(lic) or not LIC_OK.match(lic.strip()):
            continue
        res.append({"title": p["title"], "license": lic, "author": strip_html((md.get("Artist") or {}).get("value")) or strip_html((md.get("Credit") or {}).get("value")),
                    "source_url": ii["descriptionurl"], "thumb_url": ii["thumburl"], "width": ii["width"], "height": ii["height"]})
    res.sort(key=lambda f: f["title"])
    return res


def subcats_of(cat):
    j = wm.get(wm.COMMONS, {"action": "query", "list": "categorymembers", "cmtitle": "Category:" + cat, "cmtype": "subcat", "cmlimit": 500, "format": "json"}).json()
    return [m["title"][9:] for m in j.get("query", {}).get("categorymembers", [])]


def do_building(args):
    q, cat, subcats_n = args
    rng = random.Random(f"{q}")
    try:
        files = gen_files(cat)
        rng.shuffle(files)
        ext = files[:PER_BUILDING]
        inter = []
        if subcats_n:
            subs = [s for s in subcats_of(cat) if re.search(r"interior", s, re.I)]
            rng.shuffle(subs)
            for s in subs[:2]:
                fs = gen_files(s, 20)
                rng.shuffle(fs)
                inter += fs[:PER_BUILDING_INTERIOR]
                if len(inter) >= PER_BUILDING_INTERIOR:
                    break
            inter = inter[:PER_BUILDING_INTERIOR]
        return q, {"exterior": ext, "interior": inter}
    except Exception as e:
        return q, {"error": repr(e)}


if __name__ == "__main__":
    plan = json.load(open("data/raw/sampled_buildings.json"))  # [{"q","cat","subcats"}]
    rev = len(sys.argv) > 1 and sys.argv[1] == "rev"
    out_p = Path("data/raw/listing_rev.json" if rev else "data/raw/listing.json")
    done = json.load(open(out_p)) if out_p.exists() else {}
    skip = set(json.load(open("data/raw/listing.json")) if rev else json.load(open("data/raw/listing_rev.json")) if Path("data/raw/listing_rev.json").exists() else [])
    todo = [(b["q"], b["cat"], b["subcats"]) for b in (plan[::-1] if rev else plan) if b["q"] not in done and b["q"] not in skip]
    print(len(todo), "to list", flush=True)
    with ThreadPoolExecutor(4) as ex:
        for i, (q, r) in enumerate(ex.map(do_building, todo)):
            done[q] = r
            if i % 50 == 0:
                print(i, flush=True)
                json.dump(done, out_p.open("w"))
    json.dump(done, out_p.open("w"))
    print("done")
