"""Split order-dev into dev and test by group BEFORE any detail-matching score (2026-12-26), then build trials inside each part.

  uv run details_split.py     -> data/v2/orders/split.csv (group -> dev|test) and data/v2/orders/trials_dev.json.gz, trials_test.json.gz

Groups are the order-dev building ids (the Wikidata item nearest the photo's categories, else its Commons category), the same groups
the trials already keep apart. A group goes to test when the first hex digit of sha1("orders-split-" + group) is 8 or above (half).
Inside a part, trials are built exactly as orders_eval.build (30% of each order's groups give examples, 70% go to the pool, shapes
A/B/C, 50 trials per order x view, 1,500 v2 background + 250 COCO), but only from that part's order-dev photos. The background v2
photos are the same kind in both parts (dev broad classes and non-class photos, never fine or held-out).
"""
import csv
import gzip
import hashlib
import json
import random
import sys
from collections import defaultdict

sys.argv.append("--v2")
import run  # noqa: E402
from v2_split import dev as DEV_CLASSES  # noqa: E402

O = "data/v2/orders"
ORDERS = ["doric", "ionic", "corinthian"]
N_TRIALS, BG_N, EVERY_N = 50, 1500, 250


def part_of(g):
    return "test" if int(hashlib.sha1(f"orders-split-{g}".encode()).hexdigest()[0], 16) >= 8 else "dev"


def main():
    rows = list(csv.DictReader(open(f"{O}/photos.csv")))
    n_o = len(rows)
    lr = {r["photo_id"]: r for r in csv.DictReader(open(f"{O}/order_labels.csv"))}
    groups = sorted({r["building_id"] for r in rows})
    with open(f"{O}/split.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["group", "part"])
        for g in groups:
            w.writerow([g, part_of(g)])
    M = run.manifest()
    bg_ok = set(DEV_CLASSES) | {"other", "unclear", "interior", "notbuilding"}
    bg = [n_o + r["i"] for r in M if r["kind"] != "everyday" and r["styles"] in bg_ok]
    ev = [n_o + r["i"] for r in M if r["kind"] == "everyday"]
    kmap = {"close": "close", "wide": "full"}
    for part in ("dev", "test"):
        keep = [i for i, r in enumerate(rows) if part_of(r["building_id"]) == part and r["photo_id"] in lr and lr[r["photo_id"]]["label"] != "contested"]
        L = {i: lr[rows[i]["photo_id"]]["label"] for i in keep}
        grp = {i: rows[i]["building_id"] for i in keep}
        kind = {i: kmap.get(lr[rows[i]["photo_id"]]["view"], "mixed") for i in keep}
        out = {"seed": 0, "part": part, "orders": {}}
        for T in ORDERS:
            gT = sorted({grp[i] for i in keep if L[i] == T})
            random.Random(f"orders-side-{part}-{T}").shuffle(gT)
            n_ex = max(1, round(0.3 * len(gT)))
            tph = defaultdict(lambda: defaultdict(list))
            for i in keep:
                if L[i] == T:
                    tph[grp[i]][kind[i]].append(i)
            ranked = sorted(gT, key=lambda g: -min(4, max(len(v) for v in tph[g].values())))
            ex_g = set(ranked[:n_ex])
            pool_o = [i for i in keep if grp[i] not in ex_g]
            info = {"groups": len(gT), "example_groups": len(ex_g), "pool_positive_full": sum(L[i] == T and kind[i] == "full" for i in pool_o),
                    "pool_positive_close": sum(L[i] == T and kind[i] == "close" for i in pool_o), "pool_orderdev": len(pool_o)}
            trials = {}
            for K in ("full", "close"):
                gk = sorted(g for g in ex_g if tph[g][K])
                gA = [g for g in gk if len(tph[g][K]) >= 4]
                gB = [g for g in gk if len(tph[g][K]) >= 2]
                info[f"example_groups_{K}"] = [len(gk), len(gA), len(gB)]
                tl = []
                for k in range(N_TRIALS):
                    rng = random.Random(f"orders-trial-{part}-{T}-{K}-{k}")
                    t = {}
                    if gA:
                        t["A"] = rng.sample(sorted(tph[rng.choice(gA)][K]), 4)
                    if len(gB) >= 2:
                        t["B"] = [i for g in rng.sample(gB, 2) for i in rng.sample(sorted(tph[g][K]), 2)]
                    if len(gk) >= 4:
                        t["C"] = [rng.choice(sorted(tph[g][K])) for g in rng.sample(gk, 4)]
                    pool = pool_o + rng.sample(bg, BG_N) + rng.sample(ev, EVERY_N)
                    rng.shuffle(pool)
                    t["pool"] = pool
                    t["right"] = [int(i < n_o and L[i] == T) for i in pool]
                    t["full"] = [int(i < n_o and kind[i] == "full") for i in pool]
                    tl.append(t)
                trials[K] = tl
            out["orders"][T] = {"info": info, "trials": trials}
            print(part, T, info, flush=True)
        json.dump(out, gzip.open(f"{O}/trials_{part}.json.gz", "wt"))


if __name__ == "__main__":
    main()
