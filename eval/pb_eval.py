"""Per-building matching vs today's matcher, every number with the shipped model (dinov2-b, 224 px, results/v2/winner.txt).

  uv run pb_eval.py dev <method>... [--every 5]     15 dev broad classes, current trials, shapes A/B/C, strict top-20 precision
  uv run pb_eval.py jump <method>                   random-sample estimate of photos that per-building matching would lift into the
                                                    top 20 from outside the detected candidates (the error of detecting candidates only)
  uv run pb_eval.py orders <method>... [--every 2]  order-dev (results/v2/orders-dev.md trials), today's matcher vs per-building
  uv run pb_eval.py wide <method>... --part dev|test   wide-photo set mixed into pools (data/v2/wide/)

A method is a string: "today" = prototype of the examples' whole-photo fingerprints + diffusion (the shipped protodiff), or
"pb" with options joined by commas, e.g. pb,thr=0.3,area=0.003,max=12,mode=crop,delta=0,q=whole,diff=1:
  each album photo's units = its whole photo + every kept building box (pb.post with thr/area/max); unit score = cosine to the
  prototype; photo score = best unit, a box counting delta less than the whole photo; diffusion runs on each photo's best unit.
  q=whole: prototype from the examples' whole photos (as today); q=crop: from each example's best-scoring building box (its largest
  box when it has one, else the whole photo); q=both: the mean of the two.
Photos with no detection yet use the whole photo alone, exactly as the page does before pass 2 reaches them.
"""
import csv
import glob
import gzip
import json
import os
import sys
from collections import defaultdict

os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "6")
os.environ.setdefault("OMP_NUM_THREADS", "6")
import numpy as np  # noqa: E402

sys.argv.append("--v2")
import run  # noqa: E402
import score  # noqa: E402
from common import load_trials  # noqa: E402
from pb import load_pool, post  # noqa: E402

normalize = run.normalize


class Units:
    """Whole-photo and building-box fingerprints keyed by photo path."""

    def __init__(self, mode="crop"):
        self.M = run.manifest()
        Ev = run.emb("dinov2-b")
        self.path_v2 = [r["path"] for r in self.M]
        self.whole = {p: Ev[i] for i, p in enumerate(self.path_v2)}
        if os.path.exists("cache/pb/whole.npz"):
            z = np.load("cache/pb/whole.npz")
            self.whole.update(zip(z["ids"].tolist(), z["emb"]))
        self.pool = load_pool()
        self.crops = {}
        f = f"cache/pb/crops_{mode}.npz"
        if os.path.exists(f):
            z = np.load(f)
            by = defaultdict(list)
            for i, p in enumerate(z["pid"].tolist()):
                by[p].append(i)
            self.box, self.cemb = z["box"], z["emb"]
            self.crops = dict(by)
            self.done = set(z["done"].tolist())
        else:
            self.done = set()
        self._kept = {}

    def kept(self, p, thr, area, mx):
        """indices into cemb of the boxes the rule keeps for photo p (empty when undetected or none found)."""
        k = (p, thr, area, mx)
        if k not in self._kept:
            r = self.pool.get(p)
            idx = self.crops.get(p, [])
            if not r or not idx or p not in self.done:
                self._kept[k] = []
            else:
                bs = [list(self.box[i]) + [i] for i in idx]
                W, H = r["W"], r["H"]
                keep = post([b[:5] for b in bs], thr, W, H, area, mx)
                ks = {tuple(np.round(b[:5], 3)) for b in keep}
                self._kept[k] = [b[5] for b in bs if tuple(np.round(b[:5], 3)) in ks]
        return self._kept[k]


def parse(name):
    if name == "today":
        return {"pb": 0, "diff": 1}
    o = {"pb": 1, "thr": 0.3, "area": 0.003, "max": 12, "delta": 0.0, "q": "whole", "diff": 1, "mode": "crop"}
    for kv in name.split(",")[1:]:
        k, v = kv.split("=")
        o[k] = v if k in ("q", "mode") else float(v)
    o["max"] = int(o["max"])
    return o


def scorer(U, o):
    """returns f(example paths, pool paths) -> scores over the pool"""
    def unit_mats(paths):
        W = np.stack([U.whole[p] for p in paths])
        if not o["pb"]:
            return W, None, None
        ci, owner = [], []
        for j, p in enumerate(paths):
            for i in U.kept(p, o["thr"], o["area"], o["max"]):
                ci.append(i)
                owner.append(j)
        C = U.cemb[ci] if ci else np.zeros((0, W.shape[1]), np.float32)
        return W, C, np.array(owner, int)

    def query(ex):
        W = np.stack([U.whole[p] for p in ex])
        if not o["pb"] or o["q"] == "whole":
            return normalize(W.mean(0))
        best = []
        for j, p in enumerate(ex):
            ks = U.kept(p, o["thr"], o["area"], o["max"])
            if ks:
                areas = [(U.box[i][2] - U.box[i][0]) * (U.box[i][3] - U.box[i][1]) for i in ks]
                best.append(U.cemb[ks[int(np.argmax(areas))]])
            else:
                best.append(W[j])
        B = np.stack(best)
        return normalize(B.mean(0)) if o["q"] == "crop" else normalize(normalize(B.mean(0)) + normalize(W.mean(0)))

    def f(ex, pool):
        q = query(ex)
        W, C, owner = unit_mats(pool)
        s = W @ q
        node = W
        if o["pb"] and len(C):
            cs = C @ q - o["delta"]
            best = np.full(len(pool), -9.0)
            np.maximum.at(best, owner, cs)
            win = best > s
            if win.any():
                # each photo's best crop vector
                arg = np.full(len(pool), -1)
                order = np.argsort(cs)
                arg[owner[order]] = order          # last write = largest score
                node = W.copy()
                node[win] = C[arg[win]]
                s = np.where(win, best, s)
        return run.diffuse(node, s) if o["diff"] else s
    return f


def eval_dev(U, name, every=5, classes=None):
    f = scorer(U, parse(name))
    per, n = {}, 0
    for fn in sorted(glob.glob("data/v2/splits/dev/*.json.gz")):
        o = load_trials(fn)
        if classes and o["style"] not in classes:
            continue
        sh = defaultdict(list)
        for t in o["trials"][::every]:
            pool = [U.path_v2[i] for i in t["pool"]]
            right = np.array(t["labels"]) == 1
            for s in "ABC":
                sc = f([U.path_v2[i] for i in t[s]["examples"]], pool)
                sh[s].append(score.topk_precision(np.argsort(-sc, kind="stable"), right))
        per[o["style"]] = {s: float(np.mean(v)) for s, v in sh.items()}
    mean = float(np.mean([v for d in per.values() for v in d.values()]))
    return mean, per


def s0_of(U, o, ex, pool):
    """pre-diffusion per-building scores (the photo's best unit) for a method o."""
    o2 = dict(o, diff=0)
    return scorer(U, o2)(ex, pool)


def eval_jump(U, name, cand_list, sample_list, every=5):
    """For each scored trial: photos of the random sample that were NOT detected as candidates, scored per building; how many
    reach the trial's own per-building top 20 (before diffusion), scaled up to the whole un-detected part of the pool."""
    o = parse(name)
    cand = {l.strip() for l in open(cand_list) if l.strip()}
    samp = {l.strip() for l in open(sample_list) if l.strip()}
    tot = {"trials": 0, "expected_in_top20": 0.0, "expected_right": 0.0, "sample_hits": 0, "sample_seen": 0}
    for fn in sorted(glob.glob("data/v2/splits/dev/*.json.gz")):
        T = load_trials(fn)
        for t in T["trials"][::every]:
            pool = [U.path_v2[i] for i in t["pool"]]
            lab = np.array(t["labels"]) == 1
            for sh in "ABC":
                ex = [U.path_v2[i] for i in t[sh]["examples"]]
                # the evaluated ranking: per-building scores where detected (candidates and sample), whole photo elsewhere
                s = s0_of(U, o, ex, pool)
                th = np.sort(s)[-20]
                rest = [j for j, p in enumerate(pool) if p not in cand]
                rs = [j for j in rest if pool[j] in samp]
                if not rs:
                    continue
                hit = [j for j in rs if s[j] >= th]
                scale = len(rest) / len(rs)
                tot["trials"] += 1
                tot["sample_seen"] += len(rs)
                tot["sample_hits"] += len(hit)
                tot["expected_in_top20"] += len(hit) * scale
                tot["expected_right"] += sum(lab[j] for j in hit) * scale
    tot["per_trial_expected_in_top20"] = tot["expected_in_top20"] / max(1, tot["trials"])
    tot["per_trial_expected_right"] = tot["expected_right"] / max(1, tot["trials"])
    return tot


def order_paths(U):
    """order trial index -> photo path (orders_eval.Store order: order-dev photos first, then the v2 manifest)."""
    rows = list(csv.DictReader(open("data/v2/orders/photos.csv")))
    return [r["path"] for r in rows] + U.path_v2


def eval_orders(U, name, every=2, cand_n=0):
    """top-20 precision per order x query kind (shapes averaged), as orders_eval.eval_orders. cand_n > 0: instead return the
    union of each trial's top cand_n photos (before and after diffusion) for detection."""
    f = scorer(U, parse(name))
    P = order_paths(U)
    o = json.load(gzip.open("data/v2/orders/trials.json.gz", "rt"))
    res, cand = {}, set()
    for T, v in o["orders"].items():
        for K, tl in v["trials"].items():
            per = defaultdict(list)
            for t in tl[::every]:
                pool = [P[i] for i in t["pool"]]
                right = np.array(t["right"], bool)
                for sh in "ABC":
                    if sh not in t:
                        continue
                    ex = [P[i] for i in t[sh]]
                    sc = f(ex, pool)
                    if cand_n:
                        s0 = s0_of(U, parse(name), ex, pool)
                        cand |= {pool[j] for j in np.argsort(-sc)[:cand_n]} | {pool[j] for j in np.argsort(-s0)[:cand_n]} | set(ex)
                        continue
                    per[sh].append(right[np.argsort(-sc, kind="stable")[:20]].mean())
            if per:
                res[f"{T}|{K}"] = {sh: float(np.mean(x)) for sh, x in per.items()} | {"mean": float(np.mean([np.mean(x) for x in per.values()]))}
    return cand if cand_n else res


WIDE = "data/v2/wide"
MULTI = ("2-4", "5-9", "10+")


def wide_trials(U, part, n_trials=20, min_photos=5):
    """Trials for the wide set. Per style with at least min_photos agreed wide photos (2+ buildings for both readers) in this part:
    examples are v2 photos of that style (4 per shape, as v2: A one building, B 2+2, C four buildings) from 40% of its v2 buildings,
    never a building any wide photo of the part shows; the pool is every wide photo of the part (photos where only one reader saw the
    style are left out of that style's pool), up to 30 v2 photos of the style (2 per building) from its other buildings, and the random 1,000 v2-pool
    sample (with its COCO photos) as background. Right = the photo contains a building of the style (wide: both readers; v2: its label)."""
    import random
    rows = {r["photo_id"]: r for r in csv.DictReader(open(f"{WIDE}/photos.csv"))}
    split = {r["group"]: r["part"] for r in csv.DictReader(open(f"{WIDE}/split.csv"))}
    lab = {r["photo_id"]: r for r in csv.DictReader(open(f"{WIDE}/labels.csv"))}
    wide = [p for p in sorted(lab) if split[rows[p]["group"]] == part]
    shown = {b for p in wide for b in rows[p]["v2_buildings"].split("|") if b}
    agreed = {p: set(filter(None, lab[p]["agreed"].split("|"))) for p in wide}
    contested = {p: set(filter(None, lab[p]["contested"].split("|"))) for p in wide}
    multi = {p for p in wide if lab[p]["buildings_a"] in MULTI and lab[p]["buildings_b"] in MULTI}
    bg = [l.strip() for l in open("cache/pb/list_random1000.txt") if l.strip()]
    lab_v2 = {r["path"]: r["styles"] for r in U.M}
    bld_v2 = {r["path"]: r["building_id"] for r in U.M}
    from collections import Counter
    cnt = Counter(s for p in multi for s in agreed[p])
    out = {}
    for st in sorted(s for s, n in cnt.items() if n >= min_photos):
        by = defaultdict(list)
        for r in U.M:
            if r["styles"] == st:
                by[r["building_id"]].append(r["path"])
        bs = sorted(by)
        random.Random(f"wide-{part}-{st}").shuffle(bs)
        exb = [b for b in bs[: round(0.4 * len(bs))] if b not in shown]
        plb = [b for b in bs if b not in set(bs[: round(0.4 * len(bs))])]
        pos = [p for b in plb for p in sorted(by[b])[:2]][:30]
        exset = set(exb)
        back = [p for p in bg if bld_v2.get(p) not in exset]
        trials = []
        for k in range(n_trials):
            rng = random.Random(f"wide-trial-{part}-{st}-{k}")
            t = {}
            gA = [b for b in exb if len(by[b]) >= 4]
            gB = [b for b in exb if len(by[b]) >= 2]
            if gA:
                t["A"] = rng.sample(sorted(by[rng.choice(gA)]), 4)
            if len(gB) >= 2:
                t["B"] = [p for b in rng.sample(gB, 2) for p in rng.sample(sorted(by[b]), 2)]
            if len(exb) >= 4:
                t["C"] = [rng.choice(sorted(by[b])) for b in rng.sample(exb, 4)]
            trials.append(t)
        pool_w = [rows[p]["path"] for p in wide if st not in contested[p]]
        right_w = {rows[p]["path"] for p in wide if st in agreed[p]}
        multi_paths = {rows[p]["path"] for p in multi}
        pool = sorted(set(pool_w) | set(pos) | set(back))
        out[st] = {"trials": trials, "pool": pool, "right": [int(p in right_w or lab_v2.get(p) == st) for p in pool],
                   "wide": [int(p in set(pool_w)) for p in pool], "multi": [int(p in multi_paths) for p in pool],
                   "n_wide_right": len(right_w), "n_wide_right_multi": len(right_w & multi_paths), "n_pool": len(pool)}
    return out


def eval_wide(U, name, part):
    f = scorer(U, parse(name))
    T = wide_trials(U, part)
    res = {}
    for st, v in T.items():
        pool = v["pool"]
        right = np.array(v["right"], bool)
        wide = np.array(v["wide"], bool)
        multi = np.array(v["multi"], bool)
        acc = defaultdict(list)
        for t in v["trials"]:
            for sh in "ABC":
                if sh not in t:
                    continue
                o = np.argsort(-f(t[sh], pool), kind="stable")
                acc["p20"].append(right[o[:20]].mean())
                acc["wide_hits20"].append((right & multi)[o[:20]].sum())
                acc["wide_recall50"].append((right & multi)[o[:50]].sum() / max(1, (right & multi).sum()))
                acc["wide_recall100"].append((right & multi)[o[:100]].sum() / max(1, (right & multi).sum()))
                acc["false_wide20"].append((~right & wide)[o[:20]].sum())
                acc["ap"].append(score.average_precision(o, right))
        res[st] = {k: float(np.mean(x)) for k, x in acc.items()} | {"n_wide_right_multi": v["n_wide_right_multi"], "n_pool": v["n_pool"]}
    keys = ["p20", "ap", "wide_hits20", "wide_recall50", "wide_recall100", "false_wide20"]
    res["_mean"] = {k: float(np.mean([r[k] for s, r in res.items() if not s.startswith("_")])) for k in keys}
    return res


if __name__ == "__main__":
    cmd = sys.argv[1]
    args = [a for a in sys.argv[2:] if a != "--v2"]
    opt = {}
    for k in ("--every", "--part", "--mode", "--out"):
        if k in args:
            i = args.index(k)
            opt[k] = args[i + 1]
            args = args[:i] + args[i + 2:]
    U = Units(opt.get("--mode", "crop"))
    if cmd == "dev":
        for name in args:
            m, per = eval_dev(U, name, int(opt.get("--every", 5)))
            print(f"{name:50s} dev mean {m:.4f} | " + " ".join(f"{c[:8]}={np.mean(list(p.values())):.3f}" for c, p in sorted(per.items())), flush=True)
    elif cmd == "orders":
        for name in args:
            r = eval_orders(U, name, int(opt.get("--every", 2)))
            print(f"{name:50s} " + "  ".join(f"{k}={v['mean']:.3f}" for k, v in r.items()), flush=True)
            json.dump(r, open(f"cache/pb/orders_{name.replace(',', '_')}.json", "w"), indent=1)
    elif cmd == "ordercand":
        c = eval_orders(U, "today", int(opt.get("--every", 2)), cand_n=int(args[0]))
        open("cache/pb/list_ordercand.txt", "w").write("\n".join(sorted(c)) + "\n")
        print(len(c), "order-dev candidate photos")
    elif cmd == "wide":
        part = opt["--part"]
        for name in args:
            r = eval_wide(U, name, part)
            m = r["_mean"]
            print(f"{part} {name:46s} " + " ".join(f"{k}={v:.3f}" for k, v in m.items()), flush=True)
            json.dump(r, open(f"cache/pb/wide_{part}_{name.replace(',', '_')}.json", "w"), indent=1)
    elif cmd == "widelist":
        need = set()
        for part in ("dev", "test"):
            for st, v in wide_trials(U, part).items():
                need |= {p for p, w in zip(v["pool"], v["wide"]) if not w}
        open("cache/pb/list_widev2.txt", "w").write("\n".join(sorted(need)) + "\n")
        print(len(need), "v2 photos used by the wide trials")
    elif cmd == "pass2ref":
        # browser check of pass 2: a folder of n random v2-pool photos plus one wide photo of the style (dev part, 2+ buildings,
        # both readers), 4 example photos of the style; the harness's crop vectors for every folder photo under the chosen rule
        import os, random, shutil
        n, st, method, folder = int(args[0]), args[1], args[2], args[3]
        o = parse(method)
        T = wide_trials(U, "dev")[st]
        wide_right = [p for p, r, m in zip(T["pool"], T["right"], T["multi"]) if r and m]
        bg = [l.strip() for l in open("cache/pb/list_random1000.txt") if l.strip()]
        lab = {r["path"]: r["styles"] for r in U.M}
        rng = random.Random(f"pass2-{st}")
        f_ = scorer(U, o)
        ex = T["trials"][0]["A"]
        cand = []
        for street in sorted(wide_right):   # the street photo: one that per-building matching lifts into the top 20 of this folder
            pool = sorted(set(rng.sample([p for p in bg if lab.get(p) != st], n)) | {street})
            s_t = scorer(U, parse("today"))(ex, pool); s_p = f_(ex, pool)
            rt = int((s_t > s_t[pool.index(street)]).sum()) + 1; rp = int((s_p > s_p[pool.index(street)]).sum()) + 1
            cand.append((rp <= 10 and rt > 20, -rt, street, pool, rt, rp))
        cand.sort(reverse=True)
        _, _, street, pool, rt, rp = cand[0]
        print(f"street photo {street}: harness rank today {rt}, per building {rp} of {len(pool)}")
        if os.path.exists(folder):
            shutil.rmtree(folder)
        os.makedirs(folder)
        for p in pool:
            os.link(p, os.path.join(folder, os.path.basename(p)))
        crops, boxes = {}, {}
        for p in pool:
            ks = U.kept(p, o["thr"], o["area"], o["max"])
            crops[os.path.basename(p)] = [U.cemb[i].round(5).tolist() for i in ks]
            boxes[os.path.basename(p)] = [U.box[i][:4].round(1).tolist() for i in ks]
        json.dump({"folder": folder, "examples": ex, "street": os.path.basename(street), "n": len(pool), "harness_rank_today": rt,
                   "harness_rank_pb": rp, "method": method, "crops": crops, "boxes": boxes}, open(opt.get("--out", "results/v2/pass2_ref.json"), "w"))
    elif cmd == "jump":
        for name in args:
            print(name, json.dumps(eval_jump(U, name, "cache/pb/list_devcand60.txt", "cache/pb/list_random1000.txt", int(opt.get("--every", 5)))), flush=True)
