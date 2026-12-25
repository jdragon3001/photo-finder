"""Attempt 3, step B again (owner go 2026-12-17): gather more candidate buildings for classes that are too thin under the strict key.

  uv run v2_more.py crawl                  Commons category trees named for each class -> data/v2/commons_sources.json
  uv run v2_more.py pick <round> <cls=n>...  n new buildings per class: Commons-tree buildings first, then unused Wikidata
                                           candidates (data/v2/raw_sources.json) -> data/v2/more_<round>.json
  uv run v2_more.py photos <round>         list up to 12 free-licence photos per new building, download 960 px copies,
                                           append to data/v2/photos.csv (photo ids are title hashes, so nothing repeats)

A Commons building is a subcategory whose linked Wikidata item is an architectural structure (P31/P279* Q811979); topic
categories (by country, by city) are walked to depth 3. As before, the source only proposes; the visual label decides, and no reader
ever sees the proposed class.
"""
import csv
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import wm
from v2_photos import fetch, gen_files, path_of, pid_of

ROOTS = {
    "gothic": ["Gothic architecture"], "romanesque": ["Romanesque architecture"], "baroque": ["Baroque architecture"],
    "renaissance": ["Renaissance architecture", "Renaissance architecture in Italy"],
    "byzantine_orthodox": ["Byzantine architecture", "Russian Revival architecture", "Neo-Byzantine architecture"],
    "armenian": ["Armenian churches", "Armenian architecture"], "ottoman_mosque": ["Ottoman mosques", "Mosques in Turkey"],
    "persian_islamic": ["Safavid architecture", "Qajar architecture", "Seljuk architecture", "Mosques in Iran"],
    "mughal": ["Mughal architecture", "Indo-Saracenic Revival architecture"], "hindu_temple": ["Hindu temples", "Dravidian architecture"],
    "east_asian": ["Pagodas", "Chinese architecture", "Hanok"], "japanese": ["Shinto shrines in Japan", "Buddhist temples in Japan", "Castles in Japan"],
    "tudor_timber": ["Tudor Revival architecture", "Half-timbered buildings"],
    "queen_anne": ["Queen Anne architecture in the United States", "Queen Anne Revival architecture", "Queen Anne architecture"],
    "second_empire": ["Second Empire architecture"], "art_nouveau": ["Art Nouveau architecture"], "beaux_arts": ["Beaux-Arts architecture"],
    "art_deco": ["Art Deco architecture"], "stalinist": ["Stalinist architecture"], "intl_modern": ["International style", "Modernist architecture"],
    "brutalist": ["Brutalist architecture"], "postmodern": ["Postmodern architecture"], "georgian": ["Georgian architecture", "Federal architecture"],
    "spanish_mission": ["Spanish Colonial Revival architecture", "Mission Revival Style architecture", "Mission Revival architecture in the United States"],
    "moorish": ["Moorish Revival architecture", "Neo-Mudéjar architecture"],
    "doric": ["Ancient Greek temples"], "ionic": ["Ionic temples", "Ionic order", "Ionic columns", "Ancient Greek temples in Turkey", "Ancient Greek temples in Greece", "Ancient Roman temples in Italy"], "corinthian": ["Corinthian temples", "Ancient Roman temples"],
    "roman_arch": ["Triumphal arches", "Ancient Roman aqueducts", "Ancient Roman amphitheatres"],
    "temple_front": ["Greek Revival architecture", "Porticos"],
}
MAX_DEPTH, MAX_CATS = 3, 2500
PER = 12


def children(cat):
    out, cont = [], {}
    while True:
        j = wm.get(wm.COMMONS, {"action": "query", "generator": "categorymembers", "gcmtitle": "Category:" + cat, "gcmtype": "subcat",
                                "gcmlimit": 500, "prop": "pageprops", "ppprop": "wikibase_item", "format": "json", **cont}).json()
        for p in j.get("query", {}).get("pages", {}).values():
            out.append((p["title"].split(":", 1)[1], p.get("pageprops", {}).get("wikibase_item")))
        if "continue" not in j:
            return out
        cont = j["continue"]


def structures(qids):
    """qid -> countries for items that are architectural structures."""
    out = {}
    qids = sorted(qids)
    for i in range(0, len(qids), 150):
        vals = " ".join("wd:" + q for q in qids[i:i + 150])
        q = f"""SELECT ?b (GROUP_CONCAT(DISTINCT STRAFTER(STR(?co),"entity/");separator=",") AS ?countries) WHERE {{
 VALUES ?b {{ {vals} }} ?b wdt:P31/wdt:P279* wd:Q811979 . OPTIONAL {{ ?b wdt:P17 ?co }} }} GROUP BY ?b"""
        for r in wm.sparql(q):
            out[wm.qid(r["b"]["value"])] = [x for x in r.get("countries", {}).get("value", "").split(",") if x]
    return out


def crawl(cls):
    seen, frontier, found = set(), [(c, 0) for c in ROOTS[cls]], {}
    while frontier and len(seen) < MAX_CATS:
        level = [c for c, d in frontier if c not in seen]
        depth = frontier[0][1] if frontier else 0
        seen |= set(level)
        with ThreadPoolExecutor(6) as ex:
            kids = [k for ks in ex.map(children, level) for k in ks]
        kids = [(c, q) for c, q in kids if c not in seen]
        st = structures({q for _, q in kids if q})
        nxt = []
        for c, q in kids:
            if q in st:
                found.setdefault(q, {"cat": c, "countries": st[q], "styles": [], "src": "commons:" + cls})
            elif depth + 1 < MAX_DEPTH and not c.lower().startswith(("interior", "people", "maps", "plans", "drawings")):
                nxt.append((c, depth + 1))
        frontier = nxt
        print(cls, "depth", depth, "visited", len(seen), "buildings", len(found), flush=True)
    return found


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "crawl":
        p = Path("data/v2/commons_sources.json")
        out = json.load(open(p)) if p.exists() else {}
        for cls in ROOTS:
            if cls not in out:
                out[cls] = crawl(cls)
                json.dump(out, open(p, "w"))
        print({k: len(v) for k, v in out.items()})
    elif cmd == "pick":
        rnd = sys.argv[2]
        # cls=n[:wd]  (":wd" = Wikidata candidates first, for classes where round 1 measured a better clear-photo share there)
        want = {a.split("=")[0]: a.split("=")[1] for a in sys.argv[3:]}
        com = json.load(open("data/v2/commons_sources.json"))
        wd = json.load(open("data/v2/raw_sources.json"))
        taken = set(json.load(open("data/v2/candidates.json")))
        for f in sorted(Path("data/v2").glob("more_*.json")):
            taken |= set(json.load(open(f)))
        new = {}
        for cls, spec in want.items():
            n, wd_first = int(spec.split(":")[0]), spec.endswith(":wd")
            got = 0
            order = (("commons", com.get(cls, {})), ("wikidata", wd.get(cls, {})))
            for src, pool in (order[::-1] if wd_first else order):
                ids = sorted(q for q in pool if q not in taken)
                random.Random(f"more-{rnd}-{cls}-{src}").shuffle(ids)
                for q in ids[: n - got]:
                    taken.add(q)
                    new[q] = {"cat": pool[q]["cat"], "countries": pool[q].get("countries", []), "styles": pool[q].get("styles", []),
                              "proposed": cls, "src": src}
                    got += 1
            print(cls, got, "new buildings", flush=True)
        json.dump(new, open(f"data/v2/more_{rnd}.json", "w"), indent=0)
    elif cmd == "extra":
        # more photos of buildings already holding a clear class label but fewer than 5 such photos (the pool takes up to 5 per
        # building): listed up to 16 photos per building in all -> data/v2/more_<round>x.json, then `photos <round>x`
        rnd = sys.argv[2]
        from collections import defaultdict
        from v2_labels import C
        rows = list(csv.DictReader(open("data/v2/photos.csv")))
        bld = {r["photo_id"]: r["building_id"] for r in rows}
        have = defaultdict(int)
        for r in rows:
            have[r["building_id"]] += 1
        T = defaultdict(lambda: defaultdict(int))
        for r in csv.DictReader(open("data/v2/labels.csv")):
            if C(r["label"]) != "none":
                T[bld[r["photo_id"]]][r["label"]] += 1
        cats = json.load(open("data/v2/candidates.json"))
        for f in sorted(Path("data/v2").glob("more_*.json")):
            cats.update(json.load(open(f)))
        new = {b: {**cats[b], "extra": 16 - have[b]} for b, t in T.items() if b in cats and max(t.values()) < 5 and have[b] < 16}
        json.dump(new, open(f"data/v2/more_{rnd}x.json", "w"), indent=0)
        print(len(new), "buildings get more photos")
    elif cmd == "photos":
        rnd = sys.argv[2]
        new = json.load(open(f"data/v2/more_{rnd}.json"))
        old = list(csv.DictReader(open("data/v2/photos.csv")))
        seen = {r["photo_id"] for r in old}

        def lst(item):
            q, v = item
            try:
                fs = gen_files(v["cat"], limit=80)
            except Exception:
                return q, []
            fs = [f for f in fs if not any(w in f["title"].lower() for w in ("interior", "plan", "map", "drawing", "postcard", "logo", ".svg"))]
            random.Random(f"v2more-{q}").shuffle(fs)
            return q, fs[:16 if "extra" in v else PER]  # already-present photos are skipped below, so an extra building gains up to 16 - overlap

        with ThreadPoolExecutor(6) as ex:
            listed = list(ex.map(lst, new.items()))
        rows = []
        for q, fs in listed:
            for f in fs:
                pid = pid_of(f["title"])
                if pid in seen:
                    continue
                seen.add(pid)
                rows.append({"photo_id": pid, "building_id": q, "kind": "exterior", **{k: f[k] for k in ("title", "license", "author", "source_url", "thumb_url")},
                             "path": path_of(q, pid, f["thumb_url"])})
        print(len(rows), "photo rows; downloading", flush=True)
        with ThreadPoolExecutor(8) as ex:
            ok = list(ex.map(fetch, rows))
        rows = [r for r, o in zip(rows, ok) if o]
        with open("data/v2/photos.csv", "a", newline="") as f:
            csv.DictWriter(f, fieldnames=list(old[0])).writerows(rows)
        Path(f"data/v2/more_{rnd}_photos.csv").write_text("photo_id\n" + "".join(r["photo_id"] + "\n" for r in rows))
        print(len(rows), "photos added;", sum(1 for o in ok if not o), "failed")
