"""Order-dev set (capitals brief, 2026-12-25): an independent set for Doric / Ionic / Corinthian searches, full temple photos and
capital close-ups, with no building or photo that is in data/v2/photos.csv. Nothing here writes a frozen file: every output is under
data/v2/orders/ (and sheets/reads folders named o*).

  uv run orders.py crawl        walk Commons trees for capitals, columns, orders and ancient temples -> data/v2/orders/cats.json
  uv run orders.py list         free-licence files per category, linked to a building where Commons says so -> data/v2/orders/listed.json
  uv run orders.py photos       pick and download (960 px) -> data/v2/orders/photos.csv
  uv run orders.py sheets AB | third          one photo per image, a shuffle per reader (as v2_round.py) -> data/v2/sheets/oa, ob, ot
  uv run orders.py merge | final               same keep rule as v2_round.py -> data/v2/orders/labels.csv

Grouping: a photo's group is the Wikidata structure its own categories (or its category's parents) link to; failing that, the Commons
category it was listed from. Splits never put one group in both examples and pool.
"""
import csv
import json
import random
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import wm
from v2_more import structures
from v2_labels import C, merge, write
from v2_photos import fetch, gen_files, path_of, pid_of
from v2_round import key, reads
from v2_sheets import write_singles

D = Path("data/v2/orders")
CLOSE_ROOTS = ["Ionic capitals", "Corinthian capitals", "Doric capitals", "Composite capitals", "Ionic columns", "Corinthian columns",
               "Doric columns", "Ionic order", "Corinthian order", "Doric order", "Ionic pilasters", "Corinthian pilasters"]
FULL_ROOTS = ["Ancient Greek temples", "Ancient Roman temples", "Ionic temples", "Corinthian temples", "Doric temples", "Stoas",
              "Ancient Greek temples in Turkey", "Ancient Greek temples in Italy", "Ancient Roman temples by country"]
SKIP = ("drawing", "engraving", "illustration", "plan", "maps", "map of", "model", "reconstruction", "interior", "people", "painting",
        "kallimachos", "postcard", "stamps", "coins", "logo", "diagram", "3d", "video", "art by", "photographs by", "furniture", "clocks")
MAX_DEPTH = 4


def children(cat):
    out, cont = [], {}
    while True:
        j = wm.get(wm.COMMONS, {"action": "query", "generator": "categorymembers", "gcmtitle": "Category:" + cat, "gcmtype": "subcat",
                                "gcmlimit": 500, "prop": "pageprops|categoryinfo", "ppprop": "wikibase_item", "format": "json", **cont}).json()
        for p in j.get("query", {}).get("pages", {}).values():
            out.append((p["title"].split(":", 1)[1], p.get("pageprops", {}).get("wikibase_item"), p.get("categoryinfo", {}).get("files", 0)))
        if "continue" not in j:
            return out
        cont = j["continue"]


def crawl(roots, kind, maxcats):
    seen, frontier, cats = set(), [(c, 0) for c in roots], {}
    while frontier and len(seen) < maxcats:
        level = [(c, d) for c, d in frontier if c not in seen]
        seen |= {c for c, _ in level}
        with ThreadPoolExecutor(6) as ex:
            kids = list(ex.map(lambda cd: [(k, cd[1] + 1, cd[0]) for k in children(cd[0])], level))
        nxt = []
        for ks in kids:
            for (c, q, nf), d, parent in ks:
                if c in seen or c in cats or any(w in c.lower() for w in SKIP):
                    continue
                cats[c] = {"qid": q, "files": nf, "depth": d, "parent": parent, "kind": kind}
                if d < MAX_DEPTH:
                    nxt.append((c, d))
        frontier = nxt
        print(kind, "visited", len(seen), "categories", len(cats), flush=True)
    for r in roots:
        cats.setdefault(r, {"qid": None, "files": 999, "depth": 0, "parent": None, "kind": kind})
    return cats


def file_cats(titles):
    """file title -> its (non-hidden) categories (batches of 20 titles: long titles overflow the URL)."""
    out = {}

    def one(batch):
        res, cont = {}, {}
        while True:
            try:
                j = wm.get(wm.COMMONS, {"action": "query", "titles": "|".join(batch), "prop": "categories", "clshow": "!hidden",
                                        "cllimit": 500, "format": "json", **cont}).json()
            except Exception:
                return res
            for p in j.get("query", {}).get("pages", {}).values():
                res.setdefault(p["title"], []).extend(c["title"].split(":", 1)[1] for c in p.get("categories", []))
            if "continue" not in j:
                return res
            cont = j["continue"]
    with ThreadPoolExecutor(6) as ex:
        for r in ex.map(one, [titles[i:i + 20] for i in range(0, len(titles), 20)]):
            out.update(r)
    return out


def _batched(titles, prop_params, parse, label):
    """POST 50 titles per request (no URL-length limit), 3 at a time: Commons answers 429 to more."""
    out = {}

    def one(batch):
        for _ in range(3):
            try:
                with wm._sem:
                    r = wm._s.post(wm.COMMONS, data={"action": "query", "titles": "|".join(batch), "format": "json", **prop_params}, timeout=90)
                if r.status_code == 429:
                    import time
                    time.sleep(float(r.headers.get("Retry-After", 10)))
                    continue
                return parse(r.json())
            except Exception:
                continue
        return {}
    batches = [titles[i:i + 50] for i in range(0, len(titles), 50)]
    with ThreadPoolExecutor(3) as ex:
        for n, res in enumerate(ex.map(one, batches)):
            out.update(res)
            if n % 50 == 0:
                print(label, n, len(batches), flush=True)
    return out


def cat_parents(cats):
    """category -> its (non-hidden) parent categories."""
    def parse(j):
        return {p["title"].split(":", 1)[1]: [c["title"].split(":", 1)[1] for c in p.get("categories", [])]
                for p in j.get("query", {}).get("pages", {}).values()}
    return _batched(["Category:" + c for c in sorted(cats)], {"prop": "categories", "clshow": "!hidden", "cllimit": "max"}, parse, "parents")


def cat_qids(cats):
    def parse(j):
        return {p["title"].split(":", 1)[1]: p["pageprops"]["wikibase_item"] for p in j.get("query", {}).get("pages", {}).values()
                if p.get("pageprops", {}).get("wikibase_item")}
    return _batched(["Category:" + c for c in sorted(set(cats))], {"prop": "pageprops", "ppprop": "wikibase_item"}, parse, "qids")


def used():
    rows = list(csv.DictReader(open("data/v2/photos.csv")))
    taken = set(json.load(open("data/v2/candidates.json")))
    for f in Path("data/v2").glob("more_*.json"):
        taken |= set(json.load(open(f)))
    return {r["photo_id"] for r in rows}, {r["building_id"] for r in rows} | taken


if __name__ == "__main__":
    cmd = sys.argv[1]
    D.mkdir(parents=True, exist_ok=True)
    if cmd == "crawl":
        cats = crawl(CLOSE_ROOTS, "close", 3000)
        full = crawl(FULL_ROOTS, "full", 3000)
        for c, v in full.items():
            cats.setdefault(c, v)
        json.dump(cats, open(D / "cats.json", "w"), indent=0)
        print(Counter(v["kind"] for v in cats.values()), "with files", sum(v["files"] > 0 for v in cats.values()))
    elif cmd == "list":
        cats = json.load(open(D / "cats.json"))
        used_p, used_b = used()
        st = structures({v["qid"] for v in cats.values() if v["qid"]})
        todo = [(c, v) for c, v in cats.items() if v["files"] > 0 and (v["kind"] == "close" or (v["qid"] in st and v["qid"] not in used_b))]
        print(len(todo), "categories to list", flush=True)

        def lst(cv):
            try:
                return cv[0], gen_files(cv[0], limit=80)
            except Exception:
                return cv[0], []
        rawp = D / "raw_listed.json"
        if rawp.exists():
            listed = json.load(open(rawp))
        else:
            with ThreadPoolExecutor(6) as ex:
                listed = dict(ex.map(lst, todo))
            json.dump(listed, open(rawp, "w"))
        files = {}
        for c, fs in listed.items():
            for f in fs:
                if any(w in f["title"].lower() for w in SKIP + (".svg",)) or pid_of(f["title"]) in used_p:
                    continue
                files.setdefault(f["title"], {**f, "cat": c, "kind": cats[c]["kind"]})
        print(len(files), "files; linking to buildings", flush=True)
        fcp = D / "file_cats.json"
        fc = json.load(open(fcp)) if fcp.exists() else file_cats(sorted(files))
        json.dump(fc, open(fcp, "w"))
        # walk two levels of parent categories: "Eastern side of the Erechtheum" has no Wikidata link itself, its parent does
        upp = D / "cat_up.json"
        if upp.exists():
            up, cq = json.load(open(upp))
        else:
            level = {x for v in fc.values() for x in v} | set(listed)
            cq = cat_qids(level)
            up = cat_parents(sorted(c for c in level if c not in cq))   # one level up, only where the category has no item itself
            cq.update(cat_qids({x for v in up.values() for x in v} - set(cq)))
            json.dump([up, cq], open(upp, "w"))

        def linked(c):
            """Wikidata items of c or (when c has none) of its parents (any item: grouping by a city is coarser, never leakier)."""
            return [cq[c]] if c in cq else [cq[x] for x in up.get(c, []) if x in cq]
        # safety net for categories with no item anywhere near: a category whose name contains the Commons category name of a v2
        # building (e.g. "Eastern side of the Erechtheum" holds "Erechtheum") counts as that building
        v2cats = {}
        for fjs in [Path("data/v2/candidates.json")] + sorted(Path("data/v2").glob("more_*.json")):
            for q, v in json.load(open(fjs)).items():
                if len(v.get("cat", "")) >= 8:
                    v2cats[v["cat"].lower()] = q
        import re
        v2re = re.compile("|".join(re.escape(c) for c in sorted(v2cats, key=len, reverse=True)))
        # and a looser word rule: every significant word of a v2 building's category name appears in the category name
        # ("Capitals in Inner court of Temple of Apollo, Didyma" holds temple, apollo, didyma of "Temple of Apollo in Didyma")
        stop = {"of", "in", "the", "and", "de", "la", "le", "di", "del", "della", "des", "du", "at", "on", "st", "saint", "san"}
        words = lambda x: set(re.findall(r"[a-zà-ÿ]+", x.lower())) - stop
        v2w = [w for w in (words(c) for c in v2cats) if len(w) >= 2]
        by_word = defaultdict(list)
        for w in v2w:
            by_word[min(w, key=len)].append(w)   # index by one word to keep the check fast

        def word_hit(c):
            cw = words(c)
            return any(w <= cw for x in cw for w in by_word.get(x, ()))
        out, dropped = {}, 0
        for t, f in files.items():
            cs = [f["cat"]] + fc.get(t, [])
            own = [q for c in cs for q in linked(c)]
            if any(v2re.search(c.lower()) or word_hit(c) for c in cs):
                dropped += 1
                continue
            if set(own) & used_b:  # any link to a building already in the v2 set: leave the photo out
                dropped += 1
                continue
            near = [cq[c] for c in cs if c in cq] or [cq[x] for c in cs for x in up.get(c, []) if x in cq] or own
            f["group"] = near[0] if near else "cat:" + f["cat"]
            out[t] = f
        print(dropped, "files dropped for a link to a v2 building")
        json.dump(out, open(D / "listed.json", "w"), indent=0)
        print(len(out), "files kept;", len({f["group"] for f in out.values()}), "groups;", Counter(f["kind"] for f in out.values()))
    elif cmd == "photos":
        # caps per group, to keep the reading load near 4,000 photos: temple buildings 12; capital / order categories 6; other column,
        # temple or portico categories 4; the rest of the close-root trees (revival buildings reached through "Corinthian columns in
        # ..." trees: hard negatives, not the core) 1
        import re
        rel = re.compile(r"capital|column|order|ionic|corinth|doric|composite|temple|pilaster|portico|colonnade|stoa|peristyle|tempi|tempel|templo", re.I)
        capre = re.compile(r"capital|ionic|corinth|doric|composite|kapitel|chapiteau|capitel", re.I)
        listed = json.load(open(D / "listed.json"))
        by = defaultdict(list)
        for t, f in listed.items():
            by[(f["group"], f["kind"])].append(f)
        rows = []
        for (g, kind), fs in sorted(by.items()):
            fs.sort(key=lambda f: f["title"])
            random.Random(f"orders-{g}-{kind}").shuffle(fs)
            cap = 12 if kind == "full" else 6 if any(capre.search(f["cat"]) for f in fs) else 4 if any(rel.search(f["cat"]) for f in fs) else 1
            for f in fs[:cap]:
                pid = pid_of(f["title"])
                rows.append({"photo_id": pid, "building_id": g, "kind": kind, "cat": f["cat"], **{k: f[k] for k in ("title", "license", "author", "source_url", "thumb_url")},
                             "path": path_of("orders_" + g, pid, f["thumb_url"])})
        print(len(rows), "photo rows; downloading", flush=True)
        with ThreadPoolExecutor(8) as ex:
            ok = list(ex.map(fetch, rows))
        rows = [r for r, o in zip(rows, ok) if o]
        # near-duplicates of any v2 photo (the same picture uploaded twice under two names) leave the set
        import imagehash
        import numpy as np
        from PIL import Image
        v2h = np.array([int(r["phash"], 16) for r in csv.DictReader(open("data/v2/phash.csv"))], dtype=np.uint64)
        def ph(r):
            try:
                return int(str(imagehash.phash(Image.open(r["path"]).convert("RGB"))), 16)
            except Exception:
                return None   # unreadable file: left out
        with ThreadPoolExecutor(6) as ex:
            hs = list(ex.map(ph, rows))
        POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)
        keep = []
        for r, h in zip(rows, hs):
            if h is None:
                continue
            x = (v2h ^ np.uint64(h)).view(np.uint8).reshape(-1, 8)
            if POP[x].sum(1).min() > 6:
                r["phash"] = f"{h:016x}"
                keep.append(r)
        print(len(rows) - len(keep), "near-duplicates of v2 photos dropped")
        rows = keep
        with open(D / "photos.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(len(rows), "photos;", sum(1 for o in ok if not o), "failed;", Counter(r["kind"] for r in rows), len({r["building_id"] for r in rows}), "groups")
    elif cmd == "sheets":
        # No Haiku first pass here: capital close-ups and loose capitals are exactly the photos a first pass could drop as "object",
        # so readers A and B see every photo. Same single-photo images and keep rule as v2_round.py.
        P = {r["photo_id"]: r["path"] for r in csv.DictReader(open(D / "photos.csv"))}
        if sys.argv[2] == "AB":
            for rd in ("a", "b"):
                x = sorted(P)
                random.Random(f"o{rd}-shuffle").shuffle(x)
                write_singles(f"o{rd}", f"o{rd}", x, P)
        else:
            ids = sorted(r["photo_id"] for r in csv.DictReader(open(D / "third.csv")))
            random.Random("ot").shuffle(ids)
            write_singles("ot", "ot", ids, P)
    elif cmd == "merge":
        A, B = reads("oa", "oa"), reads("ob", "ob")
        kept, third, out = [], [], []
        for p in sorted(set(A) | set(B)):
            if p not in A or p not in B:
                out.append((p, "", "a reading missing"))
                continue
            (la, ca), (lb, cb) = A[p], B[p]
            m = merge(la, lb)
            if m is None:
                out.append((p, f"{la}/{lb}", "contested: readers A and B disagree"))
            elif C(m) == "none" or ca == cb == "high":
                kept.append((p, m, "readers A+B"))
            else:
                third.append((p, m))
        write(D / "kept_ab.csv", ["photo_id", "label", "source"], kept)
        write(D / "third.csv", ["photo_id", "label"], third)
        write(D / "out_ab.csv", ["photo_id", "first_label", "reason"], out)
        print(f"{len(A)} A, {len(B)} B; kept {len(kept)} ({sum(C(l) != 'none' for _, l, _ in kept)} class); third {len(third)}; contested or missing {len(out)}")
        print("contested pairs", Counter(x[1] for x in out).most_common(15))
    elif cmd == "final":
        T = reads("ot", "ot") if (Path("data/v2/sheets/ot/key.csv")).exists() else {}
        kept = [tuple(r.values()) for r in csv.DictReader(open(D / "kept_ab.csv"))]
        out = [tuple(r.values()) for r in csv.DictReader(open(D / "out_ab.csv"))]
        for r in csv.DictReader(open(D / "third.csv")):
            p, l = r["photo_id"], r["label"]
            t = T.get(p)
            if t and t[0] == l and t[1] == "high":
                kept.append((p, l, "readers A+B+C"))
            else:
                out.append((p, l, f"third reader said {t[0] if t else 'nothing'} ({t[1] if t else ''})"))
        write(D / "labels.csv", ["photo_id", "label", "source"], sorted(kept))
        write(D / "excluded.csv", ["photo_id", "first_label", "reason"], sorted(out))
        kind = {r["photo_id"]: r["kind"] for r in csv.DictReader(open(D / "photos.csv"))}
        grp = {r["photo_id"]: r["building_id"] for r in csv.DictReader(open(D / "photos.csv"))}
        print(f"kept {len(kept)}, left out {len(out)}")
        for o in ("doric", "ionic", "corinthian", "temple_front"):
            for k in ("full", "close"):
                ps = [p for p, l, _ in kept if l == o and kind[p] == k]
                print(f"{o:12s} {k:5s} photos {len(ps):4d} groups {len({grp[p] for p in ps}):3d}")
    elif cmd == "orders":
        # second reading, made for this probe: which column order the capitals show, whatever the building's age (briefs/order_reader_A.md,
        # order_reader_B.md). The order counts when both readers name it (any confidence); view (close / wide) when both agree.
        def rd(folder, name):
            k, out = key(name), {}
            for f in sorted(Path(f"data/v2/reads/{folder}").glob("*.csv")):
                for r in csv.DictReader(open(f)):
                    c = (r.get("photo_id") or "").strip()
                    if c in k:
                        out[k[c]] = ((r.get("order") or "").strip().lower(), (r.get("view") or "").strip().lower())
            return out
        A, B = rd("ooa", "oa"), rd("oob", "ob")
        rows, n_dis = [], Counter()
        for p in sorted(set(A) & set(B)):
            (oa_, va), (ob_, vb) = A[p], B[p]
            if oa_ == ob_:
                rows.append((p, oa_, va if va == vb else "mixed"))
            else:
                n_dis[f"{oa_}/{ob_}"] += 1
                rows.append((p, "contested", va if va == vb else "mixed"))
        write(D / "order_labels.csv", ["photo_id", "label", "view"], rows)
        print(len(A), len(B), "agree", sum(r[1] != "contested" for r in rows), "contested", sum(n_dis.values()))
        print(Counter((r[1], r[2]) for r in rows).most_common(20))
        print("top disagreements", n_dis.most_common(10))
        gold = Path(sys.argv[2]) if len(sys.argv) > 2 else None
        if gold:
            g = {r["code"]: r["order"] for r in csv.DictReader(open(gold))}
            ka = key("oa")
            for nm, R in (("A", A), ("B", B)):
                ok = [R[ka[c]][0] == o for c, o in g.items() if ka[c] in R]
                print(f"reader {nm} vs main-agent gold: {sum(ok)}/{len(ok)} = {sum(ok) / len(ok):.2f}")
            lab = {r[0]: r[1] for r in rows}
            ag = [(lab[ka[c]], o) for c, o in g.items() if lab.get(ka[c]) not in (None, "contested")]
            print(f"agreed labels vs gold: {sum(a == o for a, o in ag)}/{len(ag)}; order-class errors", [(a, o) for a, o in ag if a != o])
