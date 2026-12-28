"""Wide-photo set for per-building matching (2026-12-26): street, square, site and skyline photos showing 2 to 10+ buildings, each
photo labelled with the set of styles its buildings show (two blind Opus readers, keep agreement). Independent of the v2 photos
(pHash) and grouped by place, so the dev/test split never puts one place on both sides.

  uv run wide.py search     Commons full-text searches (fixed list below) -> data/v2/wide/found.json
  uv run wide.py links      file categories -> Wikidata items (v2 buildings shown; place groups) -> data/v2/wide/linked.json
  uv run wide.py photos     cap per group, download 1280 px copies, drop near-duplicates of v2 photos and of each other -> data/v2/wide/photos.csv
  uv run wide.py sheets     one photo per image, a separate shuffle per reader -> data/v2/sheets/wa, wb
  uv run wide.py merge      two readers' style sets -> data/v2/wide/labels.csv (per photo: styles both name, styles only one names)
  uv run wide.py split      place groups -> dev / test (seed 0), written before any scoring -> data/v2/wide/split.csv
"""
import csv
import json
import random
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import wm
from list_files import LIC_BAD, LIC_OK, strip_html
from v2_photos import pid_of

D = Path("data/v2/wide")
# Scenes with several buildings, chosen to cover every taxonomy class and every continent; the queries name places and scene types,
# never a style label the readers will judge (the readers decide what each building is).
QUERIES = [
    "old town market square houses", "Marktplatz Fachwerkhäuser", "half-timbered houses street", "Altstadt Gasse Fachwerk",
    "Grand Place Brussels guild houses", "Bruges market square", "Prague Old Town Square view", "Kraków Main Square view",
    "Amsterdam canal houses", "Copenhagen Nyhavn houses", "Riga old town street", "Tallinn old town square", "Gdańsk Long Market",
    "Rome piazza churches view", "Venice Grand Canal palaces", "Florence skyline view", "Siena Piazza del Campo", "Naples street churches",
    "Paris street Haussmann buildings", "Paris rooftops view", "Lyon Vieux Lyon street", "Bordeaux Place de la Bourse view",
    "Vienna Ringstrasse buildings", "Budapest Danube embankment view", "Barcelona Passeig de Gràcia buildings", "Barcelona Eixample street",
    "Riga Alberta iela", "Brussels Art Nouveau street", "Nancy Art Nouveau street", "Helsinki Senate Square view",
    "London Georgian terrace street", "Edinburgh New Town street", "Bath terraces view", "Dublin Georgian street doors",
    "Oxford skyline spires", "Cambridge colleges view", "York Shambles street", "Chester Rows street",
    "San Francisco Victorian houses street", "Queen Anne houses street", "Brooklyn brownstones street", "Boston Beacon Hill street",
    "Charleston historic houses street", "Savannah historic district houses", "New Orleans French Quarter street", "Cape May Victorian houses",
    "Miami Beach Art Deco Ocean Drive", "Napier Art Deco buildings", "Manhattan skyline", "Chicago skyline", "Chicago Loop street buildings",
    "Moscow skyline Stalinist", "Moscow Kremlin cathedrals view", "Moscow Red Square view", "Saint Petersburg embankment buildings",
    "Kyiv churches view", "Sergiev Posad monastery view", "Suzdal churches view", "Belgrade skyline", "Sofia city centre view",
    "Istanbul skyline mosques", "Sultanahmet view mosques", "Cairo skyline minarets", "Edirne view mosques", "Bursa view",
    "Isfahan Naqsh-e Jahan Square", "Samarkand Registan", "Bukhara old town view", "Khiva Itchan Kala view", "Yazd old town view",
    "Agra Fort view", "Fatehpur Sikri buildings", "Delhi Jama Masjid view", "Lahore old city view", "Hyderabad Charminar street",
    "Hampi temples view", "Khajuraho temples group", "Madurai Meenakshi temple gopurams view", "Bhubaneswar temples group",
    "Kathmandu Durbar Square", "Bhaktapur Durbar Square", "Bagan temples view", "Angkor temples view",
    "Forbidden City roofs view", "Beijing hutong street", "Pingyao ancient city street", "Lijiang old town roofs", "Hanoi Old Quarter street",
    "Hue imperial city view", "Seoul Gyeongbokgung palace view", "Kyoto street temples", "Nara temple complex view", "Nikko Toshogu buildings",
    "Hong Kong skyline", "Shanghai Bund buildings", "Singapore skyline", "Kuala Lumpur skyline", "Dubai skyline", "Tokyo skyline",
    "Paestum temples view", "Agrigento Valley of the Temples", "Roman Forum view", "Athens Acropolis view from", "Ephesus ruins street",
    "Palmyra ruins view", "Baalbek temples view", "Pompeii street ruins", "Selinunte temples", "Delphi sanctuary view",
    "Yerevan city view churches", "Armenian monastery complex", "Tbilisi old town view", "Mtskheta view",
    "Seville street view", "Granada Albaicín view", "Córdoba Mezquita surroundings", "Toledo Spain skyline", "Lisbon Alfama view", "Porto Ribeira houses",
    "Mexico colonial street church", "Antigua Guatemala street", "Cartagena colonial street", "Havana Old street buildings", "Cusco Plaza de Armas",
    "Santa Barbara State Street buildings", "Mission plaza church buildings", "San Antonio street", "Santa Fe plaza buildings",
    "Brutalist housing estate", "Barbican Estate towers", "Brasília Esplanada buildings", "concrete buildings university campus",
    "Canary Wharf skyline", "La Défense buildings", "Frankfurt skyline", "Postmodern buildings street", "Houston downtown skyline",
    "Washington DC National Mall buildings view", "state capitol surroundings view", "Gothic Revival university campus", "Princeton campus buildings",
    "Budapest Parliament view", "Quebec City old town street", "Montreal Old Montreal street", "Melbourne Collins Street buildings",
    "Sydney Rocks buildings", "Valparaíso houses hills", "Buenos Aires Avenida de Mayo buildings", "Mumbai Fort buildings", "Kolkata Dalhousie Square buildings",
    "Jaipur Hawa Mahal street", "Udaipur city palace view", "Varanasi ghats buildings", "Zanzibar Stone Town street", "Fez medina view",
    "Marrakesh view minaret", "Jerusalem Old City view", "Valletta street", "Dubrovnik old town view", "Split Diocletian palace street",
]
ROOT_EXTRA = ' filetype:bitmap filew:>1200'


CITIES = ["Moscow", "New York City", "Chicago", "Istanbul", "Frankfurt", "Singapore", "Dubai", "Shanghai", "Warsaw", "Kyiv", "Cairo", "Riga",
          "Saint Petersburg", "Tbilisi", "Yerevan", "Kraków", "Florence", "Rome", "Oxford", "Cambridge", "Salzburg", "Prague", "Vienna",
          "Budapest", "Brussels", "Toronto", "Melbourne", "Sydney", "Mumbai", "Bangkok", "Hanoi", "Seoul", "Tokyo", "Kyoto", "Beijing",
          "Havana", "Mexico City", "Buenos Aires", "Lima", "Isfahan", "Tehran", "Delhi", "Agra", "Lahore", "Kathmandu", "Lhasa", "Bukhara",
          "Samarkand", "Baku", "Bucharest", "Belgrade", "Sofia", "Minsk", "Tallinn", "Vilnius", "Stockholm", "Copenhagen", "Hamburg",
          "Cologne", "Munich", "Strasbourg", "Lyon", "Paris", "London", "Edinburgh", "Dublin", "Lisbon", "Seville", "Granada", "Barcelona",
          "Madrid", "Valencia", "Marseille", "Genoa", "Naples", "Palermo", "Athens", "Jerusalem", "Damascus", "Baghdad", "Marrakesh", "Fes",
          "Tunis", "Cape Town", "Johannesburg", "Nairobi", "Los Angeles", "San Francisco", "Miami", "Boston", "Philadelphia", "Washington, D.C.",
          "Montreal", "Quebec City", "Vancouver", "Rio de Janeiro", "São Paulo", "Brasília", "Santiago", "Bogotá", "Quito", "Cusco",
          "Hong Kong", "Taipei", "Osaka", "Kolkata", "Chennai", "Jaipur", "Varanasi", "Colombo", "Yangon", "Kuala Lumpur", "Jakarta", "Manila"]


def cat_files(cat, n=25):
    j = wm.get(wm.COMMONS, {"action": "query", "generator": "categorymembers", "gcmtitle": "Category:" + cat, "gcmtype": "file", "gcmlimit": 200,
                            "prop": "imageinfo|coordinates", "iiprop": "url|extmetadata|mime|size", "iiurlwidth": 1280,
                            "iiextmetadatafilter": "LicenseShortName|Artist|Credit", "format": "json"}).json()
    return [f for f in (keep(p, "cat:" + cat) for p in j.get("query", {}).get("pages", {}).values()) if f][:n]


def keep(p, q):
    ii = (p.get("imageinfo") or [None])[0]
    if not ii or not ii.get("thumburl") or ii.get("mime") != "image/jpeg":
        return None
    w, h = ii.get("width", 0), ii.get("height", 0)
    if w < 1200 or w < h * 1.15:   # landscape only: wide scenes
        return None
    md = ii.get("extmetadata", {})
    lic = (md.get("LicenseShortName") or {}).get("value", "")
    if not lic or LIC_BAD.search(lic) or not LIC_OK.match(lic.strip()):
        return None
    t = p["title"].lower()
    if any(w_ in t for w_ in ("interior", "map", "plan", "drawing", "painting", "postcard", "night", "panorama", "aerial", "engraving")):
        return None
    c = (p.get("coordinates") or [None])[0]
    return {"title": p["title"], "license": lic, "author": strip_html((md.get("Artist") or {}).get("value")) or strip_html((md.get("Credit") or {}).get("value")),
            "source_url": ii["descriptionurl"], "thumb_url": ii["thumburl"], "lat": c and c["lat"], "lon": c and c["lon"], "query": q}


def search(q, n=120):
    out, cont = [], {}
    import time
    tries = 0
    while len(out) < n:
        j = wm.get(wm.COMMONS, {"action": "query", "generator": "search", "gsrsearch": q + ROOT_EXTRA, "gsrnamespace": 6, "gsrlimit": 50,
                                "prop": "imageinfo|coordinates", "iiprop": "url|extmetadata|mime|size", "iiurlwidth": 1280,
                                "iiextmetadatafilter": "LicenseShortName|Artist|Credit", "format": "json", **cont}).json()
        if "error" in j:   # cirrussearch-too-busy: wait and ask again
            tries += 1
            if tries > 12:
                raise RuntimeError(q + ": " + j["error"]["code"])
            time.sleep(10 * tries)
            continue
        for p in j.get("query", {}).get("pages", {}).values():
            ii = (p.get("imageinfo") or [None])[0]
            if not ii or not ii.get("thumburl") or ii.get("mime") != "image/jpeg":
                continue
            w, h = ii.get("width", 0), ii.get("height", 0)
            if w < 1200 or w < h * 1.15:   # landscape only: wide scenes
                continue
            md = ii.get("extmetadata", {})
            lic = (md.get("LicenseShortName") or {}).get("value", "")
            if not lic or LIC_BAD.search(lic) or not LIC_OK.match(lic.strip()):
                continue
            t = p["title"].lower()
            if any(w_ in t for w_ in ("interior", "map", "plan", "drawing", "painting", "postcard", "night", "panorama", "aerial", "engraving")):
                continue
            c = (p.get("coordinates") or [None])[0]
            out.append({"title": p["title"], "license": lic, "author": strip_html((md.get("Artist") or {}).get("value")) or strip_html((md.get("Credit") or {}).get("value")),
                        "source_url": ii["descriptionurl"], "thumb_url": ii["thumburl"], "lat": c and c["lat"], "lon": c and c["lon"], "query": q})
        if "continue" not in j:
            break
        cont = j["continue"]
    return out


if __name__ == "__main__":
    cmd = sys.argv[1]
    D.mkdir(parents=True, exist_ok=True)
    if cmd == "search":
        fp = D / "found.json"
        found = json.load(open(fp)) if fp.exists() else {}
        done = {f["query"] for f in found.values()}
        todo = [q for q in QUERIES if q not in done]
        with ThreadPoolExecutor(2) as ex:
            for q, r in zip(todo, ex.map(search, todo)):
                print(f"{len(r):4d} {q}", flush=True)
                for f in r:
                    found.setdefault(f["title"], f)
                json.dump(found, open(fp, "w"), indent=0)
        json.dump(found, open(D / "found.json", "w"), indent=0)
        print(len(found), "files")
    elif cmd == "cats":
        from orders import children
        have = {c for c, _, nf in children("Skylines by city") + children("Cityscapes by city") if nf >= 3}
        todo = [f"{k} of {c}" for c in CITIES for k in ("Skylines", "Cityscapes") if f"{k} of {c}" in have]
        fp = D / "found.json"
        found = json.load(open(fp))
        with ThreadPoolExecutor(3) as ex:
            for c, r in zip(todo, ex.map(cat_files, todo)):
                print(f"{len(r):4d} {c}", flush=True)
                for f in r:
                    found.setdefault(f["title"], f)
        json.dump(found, open(fp, "w"), indent=0)
        print(len(found), "files")
    elif cmd == "links":
        from orders import cat_parents, cat_qids, file_cats, used
        found = json.load(open(D / "found.json"))
        fc = file_cats(sorted(found))
        level = {x for v in fc.values() for x in v}
        cq = cat_qids(level)
        up = cat_parents(sorted(c for c in level if c not in cq))
        cq.update(cat_qids({x for v in up.values() for x in v} - set(cq)))
        _, used_b = used()
        for t, f in found.items():
            cs = fc.get(t, [])
            items = {cq[c] for c in cs if c in cq} | {cq[x] for c in cs for x in up.get(c, []) if x in cq}
            f["cats"] = cs
            f["v2_buildings"] = sorted(items & used_b)   # v2 buildings this photo shows: never an example in a trial with this photo
        json.dump(found, open(D / "linked.json", "w"), indent=0)
        print(len(found), "files;", sum(bool(f["v2_buildings"]) for f in found.values()), "show a v2 building")
    elif cmd == "photos":
        import imagehash
        import numpy as np
        from PIL import Image
        from v2_photos import fetch
        found = json.load(open(D / "linked.json"))
        # place groups: one query is one group; photos with coordinates within ~1 km of each other join the same group
        par = {}
        def f_(x):
            while par.setdefault(x, x) != x:
                par[x] = par[par[x]]
                x = par[x]
            return x
        def u_(a, b):
            par[f_(a)] = f_(b)
        geo = []
        for t, f in found.items():
            u_("t:" + t, "q:" + f["query"])
            if f.get("lat") is not None:
                geo.append((t, f["lat"], f["lon"]))
        for i in range(len(geo)):
            for j in range(i + 1, len(geo)):
                if abs(geo[i][1] - geo[j][1]) < 0.009 and abs(geo[i][2] - geo[j][2]) < 0.012:
                    u_("t:" + geo[i][0], "t:" + geo[j][0])
        roots = {}
        rows = []
        for t, f in sorted(found.items()):
            g = roots.setdefault(f_("t:" + t), f"g{len(roots):03d}")
            pid = pid_of(t)
            rows.append({"photo_id": pid, "group": g, "query": f["query"], "v2_buildings": "|".join(f["v2_buildings"]),
                         **{k: f[k] for k in ("title", "license", "author", "source_url", "thumb_url")}, "path": f"data/v2/wide/img/{pid}.jpg"})
        print(len(rows), "rows in", len(roots), "groups; downloading", flush=True)
        with ThreadPoolExecutor(8) as ex:
            ok = list(ex.map(fetch, rows))
        rows = [r for r, o in zip(rows, ok) if o]
        v2h = np.array([int(r["phash"], 16) for r in csv.DictReader(open("data/v2/phash.csv"))], dtype=np.uint64)
        POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)
        def ph(r):
            try:
                return int(str(imagehash.phash(Image.open(r["path"]).convert("RGB"))), 16)
            except Exception:
                return None
        with ThreadPoolExecutor(6) as ex:
            hs = list(ex.map(ph, rows))
        keep, mine = [], []
        for r, h in zip(rows, hs):
            if h is None:
                continue
            x = (v2h ^ np.uint64(h)).view(np.uint8).reshape(-1, 8)
            if POP[x].sum(1).min() <= 6 or any(bin(h ^ m).count("1") <= 6 for m in mine):
                continue
            mine.append(h)
            r["phash"] = f"{h:016x}"
            keep.append(r)
        print(len(rows) - len(keep), "near-duplicates dropped")
        with open(D / "photos.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(keep[0]))
            w.writeheader()
            w.writerows(keep)
        print(len(keep), "photos in", len({r["group"] for r in keep}), "groups")
    elif cmd == "sheets":
        from v2_sheets import write_singles
        P = {r["photo_id"]: r["path"] for r in csv.DictReader(open(D / "photos.csv"))}
        for rd in ("a", "b"):
            x = sorted(P)
            random.Random(f"w{rd}-shuffle").shuffle(x)
            write_singles(f"w{rd}", f"w{rd}", x, P)
    elif cmd == "merge":
        def rd(folder, name):
            k = {r["code"]: r["photo_id"] for r in csv.DictReader(open(f"data/v2/sheets/{name}/key.csv"))}
            out = {}
            for f in sorted(Path(f"data/v2/reads/{folder}").glob("*.csv")):
                for r in csv.DictReader(open(f)):
                    c = (r.get("photo_id") or "").strip()
                    if c in k:
                        out[k[c]] = ((r.get("buildings") or "").strip(), set(filter(None, (r.get("styles") or "").strip().split("|"))))
            return out
        A, B = rd("wa", "wa"), rd("wb", "wb")
        rows = []
        for p in sorted(set(A) & set(B)):
            (na, sa), (nb, sb) = A[p], B[p]
            rows.append({"photo_id": p, "buildings_a": na, "buildings_b": nb, "agreed": "|".join(sorted(sa & sb)), "contested": "|".join(sorted(sa ^ sb))})
        with open(D / "labels.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        multi = [r for r in rows if r["buildings_a"] in ("2-4", "5-9", "10+") and r["buildings_b"] in ("2-4", "5-9", "10+")]
        print(len(A), "A", len(B), "B", len(rows), "both;", len(multi), "with 2+ buildings for both readers")
        ca = Counter(s for r in multi for s in r["agreed"].split("|") if s)
        cc = Counter(s for r in multi for s in r["contested"].split("|") if s)
        print("agreed per style (2+ building photos):", ca.most_common())
        print("contested per style:", cc.most_common())
        sa = sum(len(A[p][1]) for p in A) ; sb = sum(len(B[p][1]) for p in B); s2 = sum(len(A[p][1] & B[p][1]) for p in set(A) & set(B))
        print(f"style mentions A {sa}, B {sb}, both {s2}")
    elif cmd == "split":
        # place groups -> dev / test, seed 0, before any scoring of the wide set
        rows = list(csv.DictReader(open(D / "photos.csv")))
        gs = sorted({r["group"] for r in rows})
        random.Random("wide-split-0").shuffle(gs)
        dev = set(gs[: len(gs) // 2])
        with open(D / "split.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["group", "part"])
            for g in sorted(gs):
                w.writerow([g, "dev" if g in dev else "test"])
        n = Counter("dev" if r["group"] in dev else "test" for r in rows)
        print(len(gs), "groups;", dict(n))
