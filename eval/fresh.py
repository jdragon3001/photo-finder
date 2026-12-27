"""Fresh test set (2026-12-27): new Commons photos, never in any earlier pool, for one final score of today's matcher, the automatic
detail weight (Task A) and the edge-sliver rule (Task B). Built and frozen before any score; nothing here reads a frozen file.

  uv run fresh.py search      Commons full-text searches in three parts -> data/v2/fresh/found.json
                               orders: column capitals, porticoes, colonnades, temples (full and close-up)
                               wide:   streets, squares, waterfronts, skylines in places the wide set never searched
                               single: one building of many kinds and styles, on every continent
  uv run fresh.py links       file categories -> Wikidata items -> groups; drops files tied to a v2 or order-dev building
  uv run fresh.py photos      cap per group, download, drop any file id or near-duplicate (pHash <= 6) of every photo under data/v2
  uv run fresh.py sheets pre|O|AB|third   Haiku first pass (wide, single), two blind Opus readers per scheme, third reader on disagreements
  uv run fresh.py merge       readers -> data/v2/fresh/labels.csv (styles) and order_labels.csv (orders)
  uv run fresh.py final       third reader breaks ties -> labels.csv, order_labels.csv final
  uv run fresh.py freeze      sha256 of every file the fresh score reads -> results/v2/fresh.sha256

Queries name places, building kinds and column parts; the readers decide each label blind.
"""
import csv
import glob
import hashlib
import json
import random
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import wm
from list_files import LIC_BAD, LIC_OK, strip_html
from v2_photos import pid_of

D = Path("data/v2/fresh")
Q_ORDERS = [
    "Ionic capital", "Ionic volute capital", "Corinthian capital acanthus", "Composite capital", "Doric capital", "Tuscan column capital",
    "ionisches Kapitell", "korinthisches Kapitell", "dorisches Kapitell", "chapiteau ionique", "chapiteau corinthien", "chapiteau dorique",
    "capitel jónico", "capitel corintio", "capitello ionico", "capitello corinzio", "capitello dorico", "kapitel jónská", "капитель ионическая",
    "column capitals portico detail", "pilaster capitals facade detail", "column top detail building", "capital museum lapidarium",
    "portico columns bank building", "courthouse portico columns", "state capitol portico", "neoclassical portico columns",
    "museum portico columns", "church portico columns facade", "Greek Revival house columns", "plantation house portico",
    "colonnade columns building", "library portico columns", "opera house columns facade", "theatre facade columns",
    "university building portico", "palace facade columns", "town hall portico columns", "temple ruins columns", "Roman temple ruins",
    "Greek temple ruins columns", "temple of Apollo columns", "Roman forum columns", "stoa columns", "agora columns ruins",
    "odeon ruins columns", "triumphal arch columns", "basilica ruins columns", "garden temple columns park", "rotunda columns",
    "mausoleum columns", "war memorial columns", "monument colonnade",
]
Q_WIDE = [
    "Lviv old town street", "Ljubljana old town view", "Zagreb upper town street", "Bratislava old town street", "Vilnius old town street",
    "Wrocław market square", "Poznań Old Market Square", "Toruń old town", "Ghent Graslei", "Antwerp Grote Markt", "Delft market square",
    "Maastricht Vrijthof", "Strasbourg Petite France", "Colmar old town houses", "Rothenburg ob der Tauber street", "Bamberg old town view",
    "Quedlinburg street", "Regensburg old town view", "Lübeck old town street", "Salzburg old town view", "Innsbruck old town",
    "Bern old town street", "Lucerne old town", "Turin street buildings", "Bologna porticoes street", "Genoa Via Garibaldi",
    "Palermo street churches", "Valencia old town street", "Salamanca Plaza Mayor", "Madrid Gran Vía buildings", "Bilbao street buildings",
    "Coimbra old town view", "Glasgow city centre buildings", "Liverpool waterfront buildings", "Manchester city centre buildings",
    "Belfast city centre buildings", "Stockholm Gamla stan street", "Oslo city centre buildings", "Helsinki Esplanadi buildings",
    "St. Louis downtown buildings", "Detroit downtown buildings", "Pittsburgh downtown skyline", "Cleveland downtown buildings",
    "Los Angeles Broadway theater district", "Seattle downtown skyline", "Toronto downtown skyline", "Philadelphia Center City street",
    "Mexico City Centro Histórico street", "Puebla historic centre street", "Oaxaca street church", "Guanajuato city view",
    "Lima historic centre street", "Quito old town view", "Montevideo Ciudad Vieja buildings", "Salvador Pelourinho houses",
    "Ouro Preto view", "Bangkok Rattanakosin temples view", "Chiang Mai temples old city", "Luang Prabang street temples",
    "Yangon downtown colonial buildings", "George Town Penang shophouses", "Malacca old town street", "Taipei Dihua Street",
    "Tainan temples street", "Macau Senado Square", "Gyeongju historic view", "Kanazawa Higashi Chaya street", "Takayama old town street",
    "Osaka skyline", "Tashkent city buildings", "Baku Old City view", "Kazan Kremlin view", "Nizhny Novgorod embankment",
    "Yaroslavl churches view", "Veliky Novgorod view", "Minsk Independence Avenue buildings", "Warsaw Old Town Market Place",
    "Berlin Karl-Marx-Allee", "Bucharest Lipscani street", "Sibiu Large Square", "Brașov Council Square", "Plovdiv old town houses",
    "Ohrid old town view", "Mostar old town view", "Sarajevo Baščaršija", "Thessaloniki waterfront buildings", "Beirut downtown buildings",
    "Muscat old town", "Doha skyline", "Abu Dhabi skyline", "Shiraz city view", "Kashan old town", "Ahmedabad old city street",
    "Lucknow monuments view", "Chennai George Town buildings", "Fort Kochi street", "Galle Fort street", "Old Dhaka buildings",
    "Patan Durbar Square", "Lhasa Barkhor street", "Xi'an Bell Tower view", "Suzhou canal houses", "Tianjin Five Avenues buildings",
    "Harbin Central Street buildings", "Qingdao old town buildings", "Wellington city buildings", "Auckland skyline", "Brisbane city buildings",
    "Adelaide North Terrace buildings", "Hobart Salamanca buildings", "Cape Town Long Street buildings", "Durban beachfront buildings",
    "Asmara buildings street", "Casablanca city centre buildings", "Algiers city view buildings", "Alexandria Corniche buildings",
    "Mombasa Old Town street", "Kotor old town view", "Trogir old town", "Zadar old town street", "Siracusa Ortigia street",
    "Lecce baroque street", "Noto street baroque", "Matera view", "Lucca piazza", "Verona Piazza delle Erbe", "Padua piazza",
]
Q_SINGLE = [
    "church facade", "cathedral west front", "parish church exterior", "wooden church", "stave church", "Orthodox church exterior",
    "monastery church", "chapel exterior", "basilica facade", "mission church", "colonial church facade", "Armenian church", "Georgian church exterior",
    "mosque exterior", "minaret mosque", "madrasa facade", "mausoleum exterior", "caravanserai", "synagogue exterior", "Buddhist temple hall",
    "pagoda", "Shinto shrine", "Hindu temple", "gopuram temple", "Jain temple", "stupa temple", "Chinese temple", "Korean temple hall",
    "Vietnamese temple", "Thai temple wat", "town hall building", "city hall facade", "railway station building", "post office building",
    "bank building facade", "theatre building facade", "villa facade", "manor house", "country house England", "chateau facade",
    "palace facade", "apartment building facade", "office tower", "skyscraper", "school building historic", "university main building",
    "hospital building historic", "courthouse building", "library building exterior", "museum building exterior", "concert hall building",
    "parliament building", "half-timbered house", "Victorian house", "bungalow house", "modernist house", "concrete building 1970s",
    "postmodern office building", "department store building", "hotel building historic", "cinema building", "market hall building",
    "fire station historic building", "water tower building", "castle exterior", "fortress gate", "city gate", "bell tower", "clock tower",
    "tenement house facade", "Haus Fassade Jugendstil", "Wohnhaus Fassade", "maison façade", "edificio fachada", "palazzo facciata",
    "здание фасад", "kamienica fasada", "dům fasáda", "templo fachada", "igreja fachada", "kerk gevel",
]
EXTRA = " filetype:bitmap filew:>900"
SKIP = ("interior", "map", "plan", "drawing", "painting", "postcard", "engraving", "illustration", "diagram", "coin", "stamp", "logo",
        "inside", "innen", "intérieur", "interno", "model", "3d", "reconstruction")
CAP = {"orders": 3, "wide": 3, "single": 2}
PART_MAX = {"orders": 900, "wide": 700, "single": 1200}   # reading load near earlier sets; whole groups in a fixed order
PER_Q = {"orders": 60, "wide": 40, "single": 40}


def search(item):
    """titles only (a light full-text request, one at a time: Commons refuses parallel searches as too busy)"""
    part, q = item
    out, cont, tries, pages = [], {}, 0, 0
    while pages < 5:
        try:
            j = wm.get(wm.COMMONS, {"action": "query", "list": "search", "srsearch": q + EXTRA, "srnamespace": 6, "srlimit": 50,
                                    "srprop": "", "format": "json", **cont}).json()
        except Exception:
            break
        if "error" in j:
            tries += 1
            if tries > 12:
                break
            time.sleep(5 * tries)
            continue
        pages += 1
        out += [x["title"] for x in j.get("query", {}).get("search", [])]
        if "continue" not in j:
            break
        cont = j["continue"]
    return out


def info(titles, part):
    """licence, size, thumbnail and coordinates in POST batches of 50 titles (no search pool involved)"""
    def one(batch):
        for k in range(5):
            try:
                with wm._sem:
                    r = wm._s.post(wm.COMMONS, data={"action": "query", "titles": "|".join(batch), "prop": "imageinfo|coordinates",
                                                     "iiprop": "url|extmetadata|mime|size", "iiurlwidth": 1280 if part == "wide" else 960,
                                                     "iiextmetadatafilter": "LicenseShortName|Artist|Credit", "format": "json"}, timeout=120)
                if r.status_code == 429:
                    time.sleep(float(r.headers.get("Retry-After", 10)))
                    continue
                return list(r.json().get("query", {}).get("pages", {}).values())
            except Exception:
                time.sleep(3 + 3 * k)
        return []
    out = {}
    with ThreadPoolExecutor(3) as ex:
        for pages in ex.map(one, [titles[i:i + 50] for i in range(0, len(titles), 50)]):
            for p in pages:
                ii = (p.get("imageinfo") or [None])[0]
                if not ii or not ii.get("thumburl") or ii.get("mime") != "image/jpeg":
                    continue
                w, h = ii.get("width", 0), ii.get("height", 0)
                if part == "wide" and (w < 1200 or w < h * 1.15):
                    continue
                if min(w, h) < 600:
                    continue
                md = ii.get("extmetadata", {})
                lic = (md.get("LicenseShortName") or {}).get("value", "")
                if not lic or LIC_BAD.search(lic) or not LIC_OK.match(lic.strip()):
                    continue
                t = p["title"].lower()
                if any(s in t for s in SKIP) or (part == "wide" and any(s in t for s in ("night", "panorama", "aerial"))):
                    continue
                c = (p.get("coordinates") or [None])[0]
                out[p["title"]] = {"title": p["title"], "license": lic, "author": strip_html((md.get("Artist") or {}).get("value")) or strip_html((md.get("Credit") or {}).get("value")),
                                   "source_url": ii["descriptionurl"], "thumb_url": ii["thumburl"], "lat": c and c["lat"], "lon": c and c["lon"]}
    return out


def taken_ids():
    """file ids (sha1 of the Commons title) of every photo in any earlier pool or listing under data/v2"""
    ids = set()
    for fn in ["data/v2/photos.csv", "data/v2/orders/photos.csv", "data/v2/wide/photos.csv"]:
        ids |= {r["photo_id"] for r in csv.DictReader(open(fn))}
    for fn in ["data/v2/orders/listed.json", "data/v2/wide/found.json"]:
        ids |= {pid_of(t) for t in json.load(open(fn))}
    for fn in ["data/v2/orders/raw_listed.json"]:
        ids |= {pid_of(f["title"]) for fs in json.load(open(fn)).values() for f in fs}
    return ids


def all_phash():
    hs = [int(r["phash"], 16) for r in csv.DictReader(open("data/v2/phash.csv"))]
    for fn in ["data/v2/orders/photos.csv", "data/v2/wide/photos.csv"]:
        hs += [int(r["phash"], 16) for r in csv.DictReader(open(fn)) if r.get("phash")]
    return hs


def _reads(folder, name, fields):
    k = {r["code"]: r["photo_id"] for r in csv.DictReader(open(f"data/v2/sheets/{name}/key.csv"))} if Path(f"data/v2/sheets/{name}/key.csv").exists() else {}
    out = {}
    for f in sorted(glob.glob(f"data/v2/reads/{folder}/*.csv")):
        for r in csv.DictReader(open(f)):
            c = (r.get("photo_id") or "").strip()
            if c in k:
                out[k[c]] = tuple((r.get(x) or "").strip().lower() for x in fields)
    return out


def style_reads():
    return {rd: {p: (n, set(filter(None, s.split("|")))) for p, (n, s) in _reads(f"f{rd}", f"f{rd}", ("buildings", "styles")).items()}
            for rd in ("a", "b", "c")}


def order_reads():
    # first round (foa/fob/foc) plus the close-up top-up (foa2/fob2/foc2)
    return {rd: {**_reads(f"fo{rd}", f"fo{rd}", ("order", "view")), **_reads(f"fo{rd}2", f"fo{rd}2", ("order", "view"))} for rd in ("a", "b", "c")}


def write(fn, rows):
    with open(fn, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    cmd = sys.argv[1]
    D.mkdir(parents=True, exist_ok=True)
    import threading
    wm._sem = threading.Semaphore(3)   # at most 3 requests in flight to Wikimedia in every step (6 tripped its 429 limit)
    if cmd == "search":
        fp = D / "titles.json"
        T = json.load(open(fp)) if fp.exists() else {}
        for p, qs in (("orders", Q_ORDERS), ("wide", Q_WIDE), ("single", Q_SINGLE)):
            for q in qs:
                if f"{p}|{q}" not in T:
                    T[f"{p}|{q}"] = search((p, q))
                    print(len(T[f"{p}|{q}"]), p, q, flush=True)
                    json.dump(T, open(fp, "w"))
        found = {}
        taken = taken_ids()
        for part in ("orders", "wide", "single"):
            first = {}
            for k, ts in T.items():
                if k.startswith(part + "|"):
                    for t in ts:
                        if pid_of(t) not in taken:
                            first.setdefault(t, k.split("|", 1)[1])
            got = info(sorted(first), part)
            # keep each query's first PER_Q files that pass the filters, in search order
            n = Counter()
            for k, ts in T.items():
                if not k.startswith(part + "|"):
                    continue
                q = k.split("|", 1)[1]
                for t in ts:
                    if t in got and t not in found and n[q] < PER_Q[part]:
                        found[t] = {**got[t], "query": q, "part": part}
                        n[q] += 1
            print(part, len(first), "titles,", len(got), "pass the filters,", sum(f["part"] == part for f in found.values()), "kept", flush=True)
        json.dump(found, open(D / "found.json", "w"), indent=0)
        print(len(found), "files", Counter(f["part"] for f in found.values()))
    elif cmd == "gather":
        # Commons full-text search refused every request on 2026-12-27 ("too busy"), so the set is gathered from category listings and
        # Wikidata instead (no search service involved). Same three parts.
        import threading
        wm._sem = threading.Semaphore(2)   # polite: at most 2 requests in flight (6 tripped the API's 429 limit)
        import orders as _o0
        _o0.wm._sem = wm._sem
        from orders import children, crawl, used
        from v2_photos import gen_files
        from wide import CITIES, QUERIES, keep as wide_keep
        _, used_b = used()
        taken = taken_ids()
        found = {}

        def add(f, part, q, extra=None):
            t = f["title"]
            if pid_of(t) in taken or t in found or any(s_ in t.lower() for s_ in SKIP) or not t.lower().endswith((".jpg", ".jpeg")):
                return False
            found[t] = {**f, "lat": f.get("lat"), "lon": f.get("lon"), "query": q, "part": part, **(extra or {})}
            return True
        # orders: capital / column / colonnade / portico / temple categories that order-dev never listed (its crawl stopped at 3,000
        # categories per tree), walked from the per-country trees and from order-dev's own roots
        old = set(json.load(open("data/v2/orders/cats.json"))) | set(json.load(open("data/v2/orders/raw_listed.json")))
        cp = D / "cats.json"
        if cp.exists():
            cats = json.load(open(cp))
        else:
            # two levels only (the four per-country roots and their direct subcategories), at most 600 visits: a full crawl stalled
            cats = {}
            level = ["Capitals (architecture) by country", "Columns by country", "Colonnades by country", "Porticos by country"]
            for depth in (1, 2):
                nxt = []
                def kids_of(c):
                    try:
                        return children(c)
                    except Exception:
                        return []
                with ThreadPoolExecutor(2) as ex:
                    for parent, kids in zip(level, ex.map(kids_of, level)):
                        for c, q, nf in kids:
                            if c not in cats and not any(w in c.lower() for w in ("drawing", "engraving", "interior", "model", "stamp", "coin", "by ")):
                                cats[c] = {"qid": q, "files": nf, "depth": depth, "parent": parent, "kind": "x"}
                                nxt.append(c)
                            elif c not in cats and "by " in c.lower() and depth == 1:
                                nxt.append(c)
                print("depth", depth, len(cats), "categories", flush=True)
                level = nxt[:600]
            json.dump(cats, open(cp, "w"))
        new = sorted(c for c, v in cats.items() if c not in old and v["files"] > 0)
        random.Random("fresh-orders").shuffle(new)
        print(len(cats), "categories walked,", len(new), "with files and new", flush=True)

        def lst(c):
            try:
                return c, gen_files(c, limit=30)
            except Exception:
                return c, []
        with ThreadPoolExecutor(2) as ex:
            for c, fs in ex.map(lst, new[:700]):
                fs = [f for f in fs if f["title"].lower().endswith((".jpg", ".jpeg"))]
                random.Random("o-" + c).shuffle(fs)
                n = 0
                for f in fs:
                    if n < 4 and add(f, "orders", "cat:" + c, {"cat": c}):
                        n += 1
        print("orders", sum(f["part"] == "orders" for f in found.values()), flush=True)
        # single: buildings from v2's own Wikidata pools (every class) that v2 never used; two photos each
        raw = json.load(open("data/v2/raw_sources.json"))
        picks = []
        for cls in sorted(raw):
            qs = sorted(q for q in raw[cls] if q not in used_b)
            random.Random("fresh-single-" + cls).shuffle(qs)
            picks += [(cls, q, raw[cls][q]["cat"]) for q in qs[:24]]

        def lst2(x):
            try:
                return x, gen_files(x[2], limit=25)
            except Exception:
                return x, []
        with ThreadPoolExecutor(2) as ex:
            for (cls, q, c), fs in ex.map(lst2, picks):
                fs = [f for f in fs if f["title"].lower().endswith((".jpg", ".jpeg"))]
                random.Random("s-" + q).shuffle(fs)
                n = 0
                for f in fs:
                    if n < 2 and add(f, "single", "wd:" + q, {"qid": q, "proposed": cls}):
                        n += 1
        print("single", sum(f["part"] == "single" for f in found.values()), flush=True)
        # wide: skylines of cities the wide set never used, and squares, streets and old towns from Wikidata (landscape photos)
        oldtxt = " ".join(QUERIES + CITIES).lower()
        sky = [c for c, _, nf in children("Skylines by city") if nf >= 3 and c.startswith("Skylines of ") and c[12:].lower() not in oldtxt]
        random.Random("fresh-sky").shuffle(sky)

        def lst3(c):
            try:
                j = wm.get(wm.COMMONS, {"action": "query", "generator": "categorymembers", "gcmtitle": "Category:" + c, "gcmtype": "file", "gcmlimit": 100,
                                        "prop": "imageinfo|coordinates", "iiprop": "url|extmetadata|mime|size", "iiurlwidth": 1280,
                                        "iiextmetadatafilter": "LicenseShortName|Artist|Credit", "format": "json"}).json()
                return c, [f for f in (wide_keep(p_, "cat:" + c) for p_ in j.get("query", {}).get("pages", {}).values()) if f]
            except Exception:
                return c, []
        rows = wm.sparql("""SELECT ?b (SAMPLE(?c0) AS ?cat) WHERE { VALUES ?t { wd:Q174782 wd:Q79007 wd:Q676050 wd:Q15243209 }
          ?b wdt:P31 ?t . ?b wdt:P373 ?c0 . } GROUP BY ?b LIMIT 20000""")
        sq = sorted({r["cat"]["value"] for r in rows if wm.qid(r["b"]["value"]) not in used_b and r["cat"]["value"].lower() not in oldtxt})
        random.Random("fresh-sq").shuffle(sq)
        print(len(sky), "new skyline categories,", len(sq), "square/street/old-town categories", flush=True)
        with ThreadPoolExecutor(2) as ex:
            for c, fs in ex.map(lst3, sky[:110] + sq[:500]):
                fs.sort(key=lambda f: f["title"])
                random.Random("w-" + c).shuffle(fs)
                n = 0
                for f in fs:
                    if n < 3 and add(f, "wide", "cat:" + c):
                        n += 1
        print(len(found), "files", Counter(f["part"] for f in found.values()))
        json.dump(found, open(D / "found.json", "w"), indent=0)
    elif cmd == "close":
        # top-up of close-ups: capital categories (Ionic, Corinthian, Doric) that neither order-dev nor the first round listed
        wm._sem = threading.Semaphore(2)
        import orders as _o0
        _o0.wm._sem = wm._sem
        from orders import children
        from v2_photos import gen_files
        taken = taken_ids()
        first = json.load(open(D / "found.json"))
        old = set(json.load(open("data/v2/orders/cats.json"))) | set(json.load(open("data/v2/orders/raw_listed.json"))) | set(json.load(open(D / "cats.json")))
        old |= {f.get("cat") for f in first.values()}
        cats, level = {}, ["Ionic capitals", "Corinthian capitals", "Doric capitals", "Ionic columns", "Corinthian columns", "Doric columns"]

        def kids_of(c):
            try:
                return children(c)
            except Exception:
                return []
        for depth in (1, 2):
            nxt = []
            with ThreadPoolExecutor(2) as ex:
                for parent, kids in zip(level, ex.map(kids_of, level)):
                    for c, q, nf in kids:
                        if c not in cats and not any(w in c.lower() for w in ("drawing", "engraving", "stamp", "coin", "model")):
                            cats[c] = nf
                            nxt.append(c)
            print("depth", depth, len(cats), flush=True)
            level = nxt[:400]
        new = sorted(c for c, nf in cats.items() if c not in old and nf > 0)
        # plus the first round's per-country categories it left unlisted (it took 700 of them) whose name says capitals
        fc = json.load(open(D / "cats.json"))
        o2 = set(json.load(open("data/v2/orders/cats.json"))) | set(json.load(open("data/v2/orders/raw_listed.json")))
        r1 = sorted(c for c, v in fc.items() if c not in o2 and v["files"] > 0)
        random.Random("fresh-orders").shuffle(r1)
        new += [c for c in r1[700:] if "capital" in c.lower() and "gothic" not in c.lower() and "romanesque" not in c.lower()]
        random.Random("fresh-close").shuffle(new)
        print(len(new), "new capital/column categories", flush=True)
        found = {}

        def lst(c):
            try:
                return c, gen_files(c, limit=30)
            except Exception:
                return c, []
        with ThreadPoolExecutor(2) as ex:
            for c, fs in ex.map(lst, new[:400]):
                fs = [f for f in fs if f["title"].lower().endswith((".jpg", ".jpeg"))]
                random.Random("c-" + c).shuffle(fs)
                n = 0
                for f in fs:
                    t = f["title"]
                    if n < 5 and pid_of(t) not in taken and t not in first and t not in found and not any(s_ in t.lower() for s_ in SKIP):
                        found[t] = {**f, "lat": f.get("lat"), "lon": f.get("lon"), "query": "cat:" + c, "part": "orders", "cat": c}
                        n += 1
        print(len(found), "files", flush=True)
        json.dump(found, open(D / "found2.json", "w"), indent=0)
    elif cmd == "links":
        from orders import cat_parents, cat_qids, file_cats, used
        sfx = sys.argv[2] if len(sys.argv) > 2 else ""
        found = json.load(open(D / f"found{sfx}.json"))
        if sfx:   # top-up: nothing already in the first round
            first = json.load(open(D / "found.json"))
            found = {t: f for t, f in found.items() if t not in first}
        taken = taken_ids()
        found = {t: f for t, f in found.items() if pid_of(t) not in taken}
        print(len(found), "files not in any earlier pool", flush=True)
        fc = file_cats(sorted(found))
        level = {x for v in fc.values() for x in v}
        cq = cat_qids(level)
        up = cat_parents(sorted(c for c in level if c not in cq))
        cq.update(cat_qids({x for v in up.values() for x in v} - set(cq)))
        _, used_b = used()
        order_g = {r["building_id"] for r in csv.DictReader(open("data/v2/orders/photos.csv"))}
        first_g = {f_["group"] for f_ in json.load(open(D / "linked.json")).values()} if sfx else set()
        out, drop = {}, 0
        for t, f in found.items():
            cs = fc.get(t, [])
            own = [cq[c] for c in cs if c in cq]
            par = [cq[x] for c in cs for x in up.get(c, []) if x in cq]
            if set(own + par) & (used_b | order_g | first_g):
                drop += 1
                continue
            f["cats"] = cs
            f["group"] = own[0] if own else par[0] if par else ("cat:" + cs[0] if cs else "q:" + f["query"])
            out[t] = f
        print(drop, "files dropped for a link to a v2 or order-dev building")
        json.dump(out, open(D / f"linked{sfx}.json", "w"), indent=0)
        print(len(out), "files", Counter(f["part"] for f in out.values()))
    elif cmd == "photos":
        import imagehash
        import numpy as np
        from PIL import Image
        from v2_photos import fetch
        sfx = sys.argv[2] if len(sys.argv) > 2 else ""
        found = json.load(open(D / f"linked{sfx}.json"))
        # groups: a file's building/category group; wide files of one query (one place) and files within ~1 km join one group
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
            u_("t:" + t, "g:" + f["group"])
            if f["part"] == "wide":
                u_("t:" + t, "q:" + f["query"])
            if f.get("lat") is not None:
                geo.append((t, f["lat"], f["lon"]))
        for i in range(len(geo)):
            for j in range(i + 1, len(geo)):
                if abs(geo[i][1] - geo[j][1]) < 0.009 and abs(geo[i][2] - geo[j][2]) < 0.012:
                    u_("t:" + geo[i][0], "t:" + geo[j][0])
        roots = {}
        by = defaultdict(list)
        for t, f in sorted(found.items()):
            g = roots.setdefault(f_("t:" + t), f"f{sfx}{len(roots):04d}" if not sfx else f"f{sfx}-{len(roots):04d}")
            by[(g, f["part"])].append((t, f))
        rows = []
        keys = sorted(by)
        random.Random("fresh-groups").shuffle(keys)
        n_part = Counter()
        for (g, part) in keys:
            fs = sorted(by[(g, part)])
            if n_part[part] >= (PART_MAX[part] if not sfx else 450):
                continue
            random.Random(f"fresh-{g}-{part}").shuffle(fs)
            n_part[part] += len(fs[:CAP[part]])
            for t, f in fs[:CAP[part]]:
                pid = pid_of(t)
                rows.append({"photo_id": pid, "group": g, "part": part, "query": f["query"], **{k: f[k] for k in ("title", "license", "author", "source_url", "thumb_url")},
                             "path": f"data/v2/fresh/img/{pid}.jpg"})
        print(len(rows), "rows in", len(roots), "groups; downloading", Counter(r["part"] for r in rows), flush=True)
        with ThreadPoolExecutor(3) as ex:
            ok = list(ex.map(fetch, rows))
        rows = [r for r, o in zip(rows, ok) if o]
        old = np.array(all_phash(), dtype=np.uint64)
        POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)

        def ph(r):
            try:
                return int(str(imagehash.phash(Image.open(r["path"]).convert("RGB"))), 16)
            except Exception:
                return None
        with ThreadPoolExecutor(6) as ex:
            hs = list(ex.map(ph, rows))
        keep, mine, nd = [], [], 0
        prev = list(csv.DictReader(open(D / "photos.csv"))) if sfx else []
        mine = [int(r["phash"], 16) for r in prev]   # a top-up is also checked against the first round
        for r, h in zip(rows, hs):
            if h is None:
                continue
            x = (old ^ np.uint64(h)).view(np.uint8).reshape(-1, 8)
            if POP[x].sum(1).min() <= 6 or any(bin(h ^ m).count("1") <= 6 for m in mine):
                nd += 1
                continue
            mine.append(h)
            r["phash"] = f"{h:016x}"
            keep.append(r)
        print(nd, "near-duplicates dropped")
        write(D / "photos.csv", prev + keep)
        print(len(keep), "photos in", len({r["group"] for r in keep}), "groups", Counter(r["part"] for r in keep))
    elif cmd == "sheets":
        from v2_sheets import write_set, write_singles
        rows = list(csv.DictReader(open(D / "photos.csv")))
        P = {r["photo_id"]: r["path"] for r in rows}
        style_ids = sorted(r["photo_id"] for r in rows if r["part"] in ("wide", "single"))
        order_ids = sorted(r["photo_id"] for r in rows if r["part"] == "orders")
        what = sys.argv[2]
        if what == "pre":
            # Haiku first pass, wide and single photos only (as order-dev, column photos skip it: a loose capital is exactly what a
            # first pass could drop as an "object")
            x = list(style_ids)
            random.Random("fresh-pre").shuffle(x)
            write_set("fpre", "fq", x, P)
        elif what == "AB":
            k = {r["code"]: r["photo_id"] for r in csv.DictReader(open("data/v2/sheets/fpre/key.csv"))}
            ans = {}
            for f in sorted(glob.glob("data/v2/reads/fpre/*.csv")):
                for r in csv.DictReader(open(f)):
                    if r["photo_id"] in k:
                        ans[k[r["photo_id"]]] = r["answer"].strip().lower()
            keep = [p for p in style_ids if ans.get(p, "unsure") != "no"]
            print(f"first pass: {len(style_ids)} style photos, {len(style_ids) - len(keep)} dropped as clear no, "
                  f"{sum(p not in ans for p in style_ids)} unanswered (kept)")
            with open(D / "pre_dropped.csv", "w") as f:
                f.write("photo_id\n" + "".join(p + "\n" for p in style_ids if p not in set(keep)))
            for rd in ("a", "b"):
                x = list(keep)
                random.Random(f"f{rd}-shuffle").shuffle(x)
                write_singles(f"f{rd}", f"f{rd}", x, P)
        elif what == "O":   # column photos skip the first pass, so their two readers can start at once
            for rd in ("a", "b"):
                x = list(order_ids)
                random.Random(f"fo{rd}-shuffle").shuffle(x)
                write_singles(f"fo{rd}", f"fo{rd}", x, P)
        elif what == "third":
            S, O = style_reads(), order_reads()
            part = sys.argv[3] if len(sys.argv) > 3 else "both"   # "orders" or "styles": each scheme goes to C as soon as its A and B are in
            if part in ("both", "styles"):
                th = sorted(p for p in set(S["a"]) & set(S["b"]) if S["a"][p][1] != S["b"][p][1])
                random.Random("fc").shuffle(th)
                write_singles("fc", "fc", th, P)
                print(len(th), "style photos to the third reader")
            if part in ("both", "orders"):
                to = sorted(p for p in set(O["a"]) & set(O["b"]) if O["a"][p][0] != O["b"][p][0])
                random.Random("foc").shuffle(to)
                write_singles("foc", "foc", to, P)
                print(len(to), "order photos to the third reader")
    elif cmd == "final":
        S, O = style_reads(), order_reads()
        rows = {r["photo_id"]: r for r in csv.DictReader(open(D / "photos.csv"))}
        n_ok = {"0": 0, "1": 1, "2-4": 2, "5-9": 3, "10+": 4}
        inv = {v: k for k, v in n_ok.items()}
        out = []
        for p in sorted(set(S["a"]) & set(S["b"])):
            (na, sa), (nb, sb) = S["a"][p], S["b"][p]
            c = S["c"].get(p)
            agreed = sa & sb
            if c:   # tie-break: a style only one of A and B named counts when C names it too; the rest stay contested
                agreed |= (sa ^ sb) & c[1]
                nb_ = inv[sorted([n_ok[na], n_ok[nb], n_ok[c[0]]])[1]]
            else:
                nb_ = na if na == nb else inv[min(n_ok[na], n_ok[nb])]
            contested = (sa | sb) - agreed
            out.append({"photo_id": p, "part": rows[p]["part"], "buildings": nb_, "buildings_a": na, "buildings_b": nb,
                        "agreed": "|".join(sorted(agreed)), "contested": "|".join(sorted(contested)), "third": int(bool(c))})
        write(D / "labels.csv", out)
        print(len(out), "style photos;", Counter(s for r in out for s in r["agreed"].split("|") if s).most_common())
        oo = []
        for p in sorted(set(O["a"]) & set(O["b"])):
            (oa, va), (ob, vb) = O["a"][p], O["b"][p]
            c = O["c"].get(p)
            if oa == ob:
                lab = oa
            elif c and c[0] in (oa, ob):
                lab = c[0]
            else:
                lab = "contested"
            view = va if va == vb else (c[1] if c else "mixed")
            oo.append({"photo_id": p, "label": lab, "view": view, "third": int(bool(c))})
        write(D / "order_labels.csv", oo)
        print(len(oo), "order photos;", Counter((r["label"], r["view"]) for r in oo).most_common(20))
    elif cmd == "freeze":
        files = ["data/v2/fresh/photos.csv", "data/v2/fresh/labels.csv", "data/v2/fresh/order_labels.csv", "data/v2/fresh/trials.json.gz"]
        rows = list(csv.DictReader(open(D / "photos.csv")))
        files += sorted(r["path"] for r in rows)
        with open("results/v2/fresh.sha256", "w") as f:
            for fn in files:
                f.write(hashlib.sha256(open(fn, "rb").read()).hexdigest() + "  " + fn + "\n")
        print(len(files), "files hashed -> results/v2/fresh.sha256")
