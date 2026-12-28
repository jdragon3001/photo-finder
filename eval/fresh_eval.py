"""One final score on the fresh test set (data/v2/fresh, built and frozen before any score): today's page, Task A (automatic detail
weight) and Task B (edge-sliver rule), all frozen and committed before this runs.

  uv run fresh_eval.py trials     build the fresh trials from the final labels -> data/v2/fresh/trials.json.gz (before any score)
  uv run fresh_eval.py score      score every method once -> results/v2/fresh.json (refuses to run twice)

Trials (same designs as the dev sets, built only from fresh photos plus already-detected v2 background):
  orders: per order (doric, ionic, corinthian) x view (full = wide view, close): the fresh order photos' groups, 30% give examples,
          the rest go to the pool; shapes A (one group, 4 photos), B (2 groups x 2), C (4 groups x 1) where the groups allow; 30
          trials; pool = the fresh order photos outside the example groups + 1,500 v2 background photos; right = the asked-for order
          (both readers, or the third reader breaking a tie)
  styles: per style with enough fresh photos: examples are fresh single-building photos of the style (shapes B and C) from 40% of its
          groups; the pool is every fresh single and wide photo outside those groups (a photo where the style is contested is left
          out of that style's pool) + the random 1,000 v2 background; right = the style is agreed for the photo
Background v2 photos are dev-class or non-class photos (never fine or held-out) that already have building and detail boxes.
Metrics: top-20 precision (p20) everywhere; for styles also average precision, wide hits@20 (right photos with 2+ buildings for
both readers in the top 20) and wide recall@100, and p20 over single-building photos.
"""
import csv
import gzip
import json
import os
import random
import sys
from collections import Counter, defaultdict

os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "6")
import numpy as np  # noqa: E402

D = "data/v2/fresh"
MULTI = ("2-4", "5-9", "10+")
METHODS = {
    "today": "pb",
    "taskA": "det,P=capital+window+architectural_detail,fuse=post,auto=1",
    "taskB": "pb|sliver=edge=0.01,w=0.15,asp=0.4,keepmain",
    "lam4": "det,P=capital+window+architectural_detail,fuse=post,lam=4",   # the earlier switch setting, for reference
}


def bg_v2(U, Dt, n, seed):
    from v2_split import dev as DEV_CLASSES
    ok = set(DEV_CLASSES) | {"other", "unclear", "interior", "notbuilding"}
    cand = sorted(r["path"] for r in U.M if r["styles"] in ok and r["path"] in U.done and r["path"] in Dt.done and r["path"] in U.whole)
    return random.Random(seed).sample(cand, min(n, len(cand)))


def build(U, Dt):
    rows = {r["photo_id"]: r for r in csv.DictReader(open(f"{D}/photos.csv"))}
    ol = {r["photo_id"]: r for r in csv.DictReader(open(f"{D}/order_labels.csv"))}
    sl = {r["photo_id"]: r for r in csv.DictReader(open(f"{D}/labels.csv"))}
    have = lambda p: rows[p]["path"] in U.whole and rows[p]["path"] in Dt.done and rows[p]["path"] in U.done
    out = {"orders": {}, "styles": {}}
    # orders
    keep = [p for p in ol if p in rows and have(p) and ol[p]["label"] in ("doric", "ionic", "corinthian", "none", "unclear")]
    bg = bg_v2(U, Dt, 1500, "fresh-orders-bg")
    for T in ("doric", "ionic", "corinthian"):
        for K, view in (("full", "wide"), ("close", "close")):
            grp = defaultdict(list)
            for p in keep:
                if ol[p]["label"] == T and ol[p]["view"] == view:
                    grp[rows[p]["group"]].append(p)
            gs = sorted(grp)
            random.Random(f"fresh-orders-{T}-{K}").shuffle(gs)
            n_ex = max(4, round(0.3 * len(gs)))
            exg = gs[:n_ex] if len(gs) >= 8 else []
            pool_o = [rows[p]["path"] for p in keep if rows[p]["group"] not in set(exg)]
            right_set = {rows[p]["path"] for p in keep if ol[p]["label"] == T}
            n_right = sum(rows[p]["path"] in right_set for p in keep if rows[p]["group"] not in set(exg) and ol[p]["view"] == view)
            info = {"groups": len(gs), "example_groups": len(exg), "pool_right_same_view": n_right}
            if not exg or n_right < 5:
                out["orders"][f"{T}|{K}"] = {"info": info, "trials": []}
                continue
            gA = [g for g in exg if len(grp[g]) >= 4]
            gB = [g for g in exg if len(grp[g]) >= 2]
            pool = sorted(set(pool_o) | set(bg))
            tl = []
            for k in range(30):
                rng = random.Random(f"fresh-orders-trial-{T}-{K}-{k}")
                t = {}
                if gA:
                    t["A"] = [rows[p]["path"] for p in rng.sample(sorted(grp[rng.choice(gA)]), 4)]
                if len(gB) >= 2:
                    t["B"] = [rows[p]["path"] for g in rng.sample(gB, 2) for p in rng.sample(sorted(grp[g]), 2)]
                if len(exg) >= 4:
                    t["C"] = [rows[p]["path"] for p in (rng.choice(sorted(grp[g])) for g in rng.sample(exg, 4))]
                tl.append(t)
            out["orders"][f"{T}|{K}"] = {"info": info, "trials": tl, "pool": pool, "right": [int(p in right_set) for p in pool]}
    # styles
    lab = {p: (set(filter(None, sl[p]["agreed"].split("|"))), set(filter(None, sl[p]["contested"].split("|")))) for p in sl if p in rows and have(p)}
    multi = {p for p in lab if sl[p]["buildings"] in MULTI}
    single = {p for p in lab if rows[p]["part"] == "single" and sl[p]["buildings"] == "1"}
    bg = bg_v2(U, Dt, 1000, "fresh-styles-bg")
    cnt = Counter(s for p in lab for s in lab[p][0])
    for st in sorted(cnt):
        grp = defaultdict(list)
        for p in single:
            if st in lab[p][0]:
                grp[rows[p]["group"]].append(p)
        gs = sorted(grp)
        random.Random(f"fresh-style-{st}").shuffle(gs)
        exg = gs[: round(0.4 * len(gs))]
        pool_f = [p for p in lab if rows[p]["group"] not in set(exg) and st not in lab[p][1]]
        n_right = sum(st in lab[p][0] for p in pool_f)
        n_multi = sum(st in lab[p][0] and p in multi for p in pool_f)
        info = {"groups_single": len(gs), "example_groups": len(exg), "pool_right": n_right, "pool_right_multi": n_multi}
        if len(exg) < 4 or n_right < 5:
            out["styles"][st] = {"info": info, "trials": []}
            continue
        gB = [g for g in exg if len(grp[g]) >= 2]
        tl = []
        for k in range(20):
            rng = random.Random(f"fresh-style-trial-{st}-{k}")
            t = {}
            if len(gB) >= 2:
                t["B"] = [rows[p]["path"] for g in rng.sample(gB, 2) for p in rng.sample(sorted(grp[g]), 2)]
            t["C"] = [rows[p]["path"] for p in (rng.choice(sorted(grp[g])) for g in rng.sample(exg, 4))]
            tl.append(t)
        pool = sorted({rows[p]["path"] for p in pool_f} | set(bg))
        rp = {rows[p]["path"]: p for p in pool_f}
        out["styles"][st] = {"info": info, "trials": tl, "pool": pool,
                             "right": [int(p in rp and st in lab[rp[p]][0]) for p in pool],
                             "multi": [int(p in rp and rp[p] in multi) for p in pool],
                             "single": [int(p in rp and rp[p] in single) for p in pool],
                             "fresh": [int(p in rp) for p in pool]}
    return out


def scorer_for(U, Dt, method):
    import details_eval as de
    if "|sliver=" in method:
        import slivers
        name, rule = method.split("|sliver=")
        return de.scorer(slivers.Filtered(U, rule), Dt, name)
    return de.scorer(U, Dt, method)


def score_all(U, Dt, T):
    import score
    res = {}
    for mname, method in METHODS.items():
        f = scorer_for(U, Dt, method)
        r = {"orders": {}, "styles": {}}
        for q, v in T["orders"].items():
            if not v["trials"]:
                continue
            right = np.array(v["right"], bool)
            per = defaultdict(list)
            for t in v["trials"]:
                for sh, ex in t.items():
                    o = np.argsort(-f(ex, v["pool"]), kind="stable")
                    per[sh].append(float(right[o[:20]].mean()))
            r["orders"][q] = {sh: float(np.mean(x)) for sh, x in per.items()} | {"mean": float(np.mean([np.mean(x) for x in per.values()]))}
        for st, v in T["styles"].items():
            if not v["trials"]:
                continue
            right, multi, single, fresh = (np.array(v[k], bool) for k in ("right", "multi", "single", "fresh"))
            acc = defaultdict(list)
            for t in v["trials"]:
                for sh, ex in t.items():
                    o = np.argsort(-f(ex, v["pool"]), kind="stable")
                    acc["p20"].append(float(right[o[:20]].mean()))
                    acc["ap"].append(score.average_precision(o, right))
                    acc["wide_hits20"].append(float((right & multi)[o[:20]].sum()))
                    acc["wide_recall100"].append(float((right & multi)[o[:100]].sum() / max(1, (right & multi).sum())))
                    so = [j for j in o if single[j] or not fresh[j]][:20]   # single-building search: fresh single photos among the v2 background
                    acc["single_p20"].append(float(right[so].mean()))
            r["styles"][st] = {k: float(np.mean(x)) for k, x in acc.items()}
        r["orders_mean"] = float(np.mean([v["mean"] for v in r["orders"].values()])) if r["orders"] else None
        ks = ["p20", "ap", "wide_hits20", "wide_recall100", "single_p20"]
        r["styles_mean"] = {k: float(np.mean([v[k] for v in r["styles"].values()])) for k in ks} if r["styles"] else None
        res[mname] = r
        print(mname, "orders", r["orders_mean"], {q: round(v["mean"], 3) for q, v in r["orders"].items()}, "| styles", r["styles_mean"], flush=True)
    return res


if __name__ == "__main__":
    cmd = sys.argv[1]
    import details_eval as de
    U = de.Units("square")
    Dt = de.Details()
    if cmd == "trials":
        T = build(U, Dt)
        json.dump(T, gzip.open(f"{D}/trials.json.gz", "wt"))
        for k in ("orders", "styles"):
            for q, v in T[k].items():
                print(k, q, v["info"], len(v["trials"]), "trials", flush=True)
    elif cmd == "score":
        out = "results/v2/fresh.json"
        if os.path.exists(out):
            sys.exit(f"{out} exists: the fresh test set is scored once only")
        T = json.load(gzip.open(f"{D}/trials.json.gz", "rt"))
        res = score_all(U, Dt, T)
        json.dump(res, open(out, "w"), indent=1)
