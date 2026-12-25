"""Building-detection dev set: wide free-licence Commons photos that hold several buildings each (terraces, street fronts, squares, skylines).

  uv run street.py fetch      list landscape files from the categories below, download 1280 px copies -> data/v2/street/pool/, pool.csv
  uv run street.py keep <ids> move the chosen photos to data/v2/street/ and write data/v2/street/photos.csv (id,kind,category,title,license,author,source_url,thumb_url,path)

kind is "close" (2-4 buildings fill the frame) or "far" (10+), from the category; the visual pick in keep has the last word.
"""
import csv
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import wm
from list_files import LIC_BAD, LIC_OK, strip_html
from v2_photos import pid_of

OUT = Path("data/v2/street")
CATS = {
    "close": ["Painted Ladies", "Row houses in Baltimore", "Terraced houses in Bristol", "Row houses in Philadelphia", "Nyhavn",
              "Terraced houses in Wales", "Terraced houses in England", "Graslei", "Korenlei", "Streets in Havana"],
    "far": ["Old Town Square (Prague)", "Herengracht", "Streets in Paris", "Terraced houses in London", "Streets in Amsterdam",
            "Römerberg (Frankfurt am Main)", "Streets in Edinburgh", "Alfama (Lisbon)", "Streets in Lisbon", "Streets in Bruges",
            "Skylines of Hong Kong", "Streets in Valletta", "Streets in Rome", "Streets in Barcelona", "Ribeira (Porto)"],
}
PER_CAT = 6


def files(cat, limit=200):
    j = wm.get(wm.COMMONS, {"action": "query", "generator": "categorymembers", "gcmtitle": "Category:" + cat, "gcmtype": "file", "gcmlimit": limit,
                            "prop": "imageinfo", "iiprop": "url|extmetadata|mime|size", "iiurlwidth": 1280,
                            "iiextmetadatafilter": "LicenseShortName|Artist|Credit", "format": "json"}).json()
    out = []
    for p in j.get("query", {}).get("pages", {}).values():
        ii = (p.get("imageinfo") or [None])[0]
        if not ii or not ii.get("thumburl") or ii.get("mime") != "image/jpeg" or ii.get("width", 0) < 1280:
            continue
        if ii["width"] < 1.25 * ii["height"]:  # wide shots only
            continue
        md = ii.get("extmetadata", {})
        lic = (md.get("LicenseShortName") or {}).get("value", "")
        if not lic or LIC_BAD.search(lic) or not LIC_OK.match(lic.strip()):
            continue
        if any(w in p["title"].lower() for w in ("interior", "map", "plan", "drawing", "postcard", "night", "inside")):
            continue
        out.append({"title": p["title"], "license": lic, "author": strip_html((md.get("Artist") or {}).get("value")) or strip_html((md.get("Credit") or {}).get("value")),
                    "source_url": ii["descriptionurl"], "thumb_url": ii["thumburl"]})
    random.Random("street-" + cat).shuffle(out)
    return out[:PER_CAT]


def fetch():
    jobs = [(k, c) for k, cs in CATS.items() for c in cs]
    with ThreadPoolExecutor(4) as ex:
        lists = list(ex.map(lambda kc: files(kc[1]), jobs))
    rows = []
    for (kind, cat), fs in zip(jobs, lists):
        print(f"{cat}: {len(fs)}")
        for f in fs:
            pid = pid_of(f["title"])
            rows.append({"id": pid, "kind": kind, "category": cat, **f, "path": str(OUT / "pool" / f"{pid}.jpg")})

    def dl(r):
        p = Path(r["path"])
        if p.exists():
            return True
        p.parent.mkdir(parents=True, exist_ok=True)
        x = wm.get(r["thumb_url"], timeout=60, retries=5)
        if x.status_code == 200 and len(x.content) > 5000:
            p.write_bytes(x.content)
            return True
        return False

    with ThreadPoolExecutor(4) as ex:
        ok = list(ex.map(dl, rows))
    rows = [r for r, o in zip(rows, ok) if o]
    with open(OUT / "pool.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(len(rows), "downloaded")


def keep(ids):
    rows = {r["id"]: r for r in csv.DictReader(open(OUT / "pool.csv"))}
    out = []
    for i in ids:
        kind = None
        if ":" in i:
            i, kind = i.split(":")
        r = dict(rows[i])
        src = Path(r["path"])
        dst = OUT / src.name
        if src.exists():
            src.rename(dst)
        r["path"] = str(dst)
        r["kind"] = kind or r["kind"]
        out.append(r)
    with open(OUT / "photos.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print(len(out), "kept")


if __name__ == "__main__":
    fetch() if sys.argv[1] == "fetch" else keep(sys.argv[2:])
