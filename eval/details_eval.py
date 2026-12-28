"""Detail matching on top of per-building matching, every number with the shipped model (dinov2-b, 224 px) and SAM 3 boxes from the
browser path. Labels only grade; the matcher never sees a style or order label.

  uv run details_eval.py orders <method>... --part dev|test [--every 2]   order-dev trials of that part (details_split.py)
  uv run details_eval.py dev <method>... [--every 5]                      15 dev broad classes (same trials and scorer as pb_eval dev)
  uv run details_eval.py wide <method>... --part dev|test                 wide-photo set (pb_eval wide trials)
  uv run details_eval.py detq <method>... [--every 5]                     detail-crop queries: dev-class trials whose examples are
                                                                          replaced by one non-column detail crop each (window, door,
                                                                          arch, dome...), right = the photo's style
  uv run details_eval.py ordercand --part dev|test                        bg photos in each order trial's top 60 (for detection)

A method is "pb" (today's page: pb,mode=square,area=0.04) or "det" with options joined by commas:
  det,P=column_capital+window,thr=0.3,area=0.002,max=4,beta=20,lam=0.5,fuse=pre,wq=1,wx=1
Query units = each example's detail crops (+ the example's whole photo when wq=1). Album units = each photo's detail crops (+ its whole
photo when wx=1, and its building crops when wb=1). M[q, x] = best cosine of query unit q among photo x's units. Each query unit is weighted by
softmax(beta x (c - b)): c = how well the other examples' units match it, b = how well an average folder photo matches it, so a detail
the examples share and the folder does not (volutes, acanthus, a pointed window) counts most. Detail score = weighted sum over q of M.
fuse=pre: today's per-building score + lam x detail score, then diffusion (as today). fuse=post: diffusion's top 500 re-ranked by
rank(diffused) + lam x rank(detail). fuse=boost: diffusion's top 500 re-ranked by rank - lam x max(0, rank - detail rank), so a
detail can only lift a photo. gate=g0: lam is scaled by clip((max(c-b) - g0) / g0, 0, 1), i.e. the detail only counts when the
examples share a detail that is rare in the folder (label-free).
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

import pb_eval  # noqa: E402  (appends --v2 and imports run)
from pb_eval import Units, parse as pb_parse, scorer as pb_scorer, order_paths, wide_trials  # noqa: E402
import run  # noqa: E402
import score  # noqa: E402
from common import load_trials  # noqa: E402
from pb import post  # noqa: E402

normalize = run.normalize
PB = "pb,mode=square,area=0.04"


class Details:
    def __init__(self, fn="cache/details/crops.npz"):
        z = np.load(fn)
        self.emb = z["emb"].astype(np.float32)
        self.box, self.prompt = z["box"], z["prompt"]
        self.by = defaultdict(list)
        for i, p in enumerate(z["pid"].tolist()):
            self.by[p].append(i)
        self.done = set(z["done"].tolist())
        self.size = {}
        for fn in ("cache/detect/pool.jsonl", "cache/detect/details.jsonl"):
            for l in open(fn):
                r = json.loads(l)
                if "W" in r:
                    self.size[r["id"]] = (r["W"], r["H"])
        self._k = {}

    def kept(self, p, prompts, thr, area, mx):
        k = (p, prompts, thr, area, mx)
        if k not in self._k:
            out = []
            idx = self.by.get(p, [])
            if idx:
                im_area = None
                for pr in prompts:
                    ii = [i for i in idx if self.prompt[i] == pr and self.box[i][4] >= thr]
                    if not ii:
                        continue
                    if im_area is None:
                        if p in self.size:
                            im_area = self.size[p][0] * self.size[p][1]
                        else:
                            from PIL import Image
                            w, h = Image.open(p).size
                            im_area = w * h
                    ii = [i for i in ii if (self.box[i][2] - self.box[i][0]) * (self.box[i][3] - self.box[i][1]) >= area * im_area]
                    ii.sort(key=lambda i: -self.box[i][4])
                    out += ii[:mx]
            self._k[k] = out
        return self._k[k]


def parse(name):
    if name.startswith("pb") or name == "today":
        return {"det": 0, "name": PB if name == "pb" else name}
    o = {"det": 1, "P": "column_capital", "thr": 0.3, "area": 0.002, "max": 4, "beta": 20.0, "lam": 0.5, "fuse": "pre", "wq": 1, "wx": 1, "wb": 0, "gate": 0.0,
         "auto": 0, "acap": 0.5, "adet": 0.3, "alam": 3.0}
    for kv in name.split(",")[1:]:
        k, v = kv.split("=")
        o[k] = v if k in ("P", "fuse") else float(v)
    o["max"] = int(o["max"])
    o["P"] = tuple(o["P"].split("+"))
    return o


def auto_on(U, D, ex, o):
    """True when the examples look like a column or close-up search: the mean over examples of the best "capital" box score is at
    least acap, or the mean over examples of the largest kept detail box's share of the photo is at least adet. A detail-crop query
    (a tuple key: the crop is the whole example) counts as share 1. No labels: only SAM 3 boxes of the examples themselves."""
    cap, share = [], []
    for p in ex:
        if isinstance(p, tuple):
            cap.append(0.0); share.append(1.0)
            continue
        ks = D.kept(p, o["P"], o["thr"], o["area"], o["max"])
        W, H = D.size[p] if p in D.size else (U.pool[p]["W"], U.pool[p]["H"]) if p in U.pool else __import__("PIL.Image", fromlist=["Image"]).open(p).size
        cap.append(max([float(D.box[i][4]) for i in ks if D.prompt[i] == "capital"], default=0.0))
        share.append(max([float((D.box[i][2] - D.box[i][0]) * (D.box[i][3] - D.box[i][1])) / (W * H) for i in ks], default=0.0))
    return float(np.mean(cap)) >= o["acap"] or float(np.mean(share)) >= o["adet"]


def seg_max(S, owner, n):
    """S: (q, units) -> (q, n) max over each photo's units (owner sorted ascending, every photo has >= 1 unit)."""
    starts = np.r_[0, np.flatnonzero(np.diff(owner)) + 1]
    out = np.full((S.shape[0], n), -1.0, np.float32)
    out[:, owner[starts]] = np.maximum.reduceat(S, starts, axis=1)
    return out


def scorer(U, D, name, info=None):
    o = parse(name)
    if not o["det"]:
        return pb_scorer(U, pb_parse(o["name"]))

    def units(paths, whole, bld=False):
        vecs, owner = [], []
        for j, p in enumerate(paths):
            ks = D.kept(p, o["P"], o["thr"], o["area"], o["max"])
            if whole or not ks:
                vecs.append(U.whole[p]); owner.append(j)
            for i in ks:
                vecs.append(D.emb[i]); owner.append(j)
            if bld:   # wb=1: the photo's building crops (today's page rule) count as units too
                for i in U.kept(p, 0.3, 0.04, 12):
                    vecs.append(U.cemb[i]); owner.append(j)
        return np.stack(vecs).astype(np.float32), np.array(owner)

    # best-unit node vectors for diffusion, exactly as pb_eval.scorer builds them
    def pb_nodes(ex, pool):
        q = normalize(np.stack([U.whole[p] for p in ex]).mean(0))
        W = np.stack([U.whole[p] for p in pool])
        s = W @ q
        node = W.copy()
        for j, p in enumerate(pool):
            ks = U.kept(p, 0.3, 0.04, 12)
            if ks:
                cs = U.cemb[ks] @ q
                b = int(np.argmax(cs))
                if cs[b] > s[j]:
                    s[j] = cs[b]; node[j] = U.cemb[ks[b]]
        return s, node

    def f(ex, pool):
        s0, node = pb_nodes(ex, pool)
        Q, qo = units(ex, o["wq"])
        X, xo = units(pool, o["wx"], bool(o["wb"]))
        M = seg_max(Q @ X.T, xo, len(pool))                       # (q, pool)
        QQ = seg_max(Q @ Q.T, qo, len(ex))                         # (q, examples)
        own = np.zeros_like(QQ, bool)
        own[np.arange(len(qo)), qo] = True
        c = np.where(own, 0, QQ).sum(1) / max(1, len(ex) - 1)
        b = M.mean(1)
        z = o["beta"] * (c - b)
        w = np.exp(z - z.max()); w /= w.sum()
        sd = w @ M
        lam = o["lam"]
        if o["auto"]:   # Task A: the weight decides itself from the examples alone (auto_detail.py, results/v2/auto-detail.md)
            lam = o["alam"] if auto_on(U, D, ex, o) else 0.0
        if o["gate"] > 0:
            g = float((c - b).max())
            lam *= float(np.clip((g - o["gate"]) / o["gate"], 0, 1))
        if info is not None:
            info.append({"g": float((c - b).max()), "lam": lam})
        if o["fuse"] == "pre":
            return run.diffuse(node, s0 + lam * sd)
        d = run.diffuse(node, s0)
        cand = np.argsort(-d, kind="stable")[:500]
        rd = np.empty(len(cand)); rd[np.argsort(-d[cand], kind="stable")] = np.arange(len(cand))
        rs = np.empty(len(cand)); rs[np.argsort(-sd[cand], kind="stable")] = np.arange(len(cand))
        out = np.full(len(pool), -1e9)
        if o["fuse"] == "boost":   # only lift: a photo whose detail rank beats its rank moves up by lam x the gap; none moves down
            out[cand] = -(rd - lam * np.maximum(0, rd - rs))
        else:
            out[cand] = -(rd + lam * rs)
        return out
    return f


def eval_orders(U, D, name, part, every=2, cand_n=0):
    f = scorer(U, D, name)
    P = order_paths(U)
    o = json.load(gzip.open(f"data/v2/orders/trials_{part}.json.gz", "rt"))
    n_o = len(P) - len(U.path_v2)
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
                        s0 = pb_scorer(U, dict(pb_parse(PB), diff=0))(ex, pool)
                        top = set(np.argsort(-sc)[:cand_n]) | set(np.argsort(-s0)[:cand_n])
                        cand |= {pool[j] for j in top if t["pool"][j] >= n_o}
                        continue
                    per[sh].append(right[np.argsort(-sc, kind="stable")[:20]].mean())
            if per:
                res[f"{T}|{K}"] = {sh: float(np.mean(x)) for sh, x in per.items()} | {"mean": float(np.mean([np.mean(x) for x in per.values()]))}
    return cand if cand_n else res


def eval_dev(U, D, name, every=5, detq=False):
    """detq: each example is replaced by its own best non-column detail crop (largest kept box of the detail prompts), so the query is a
    hand-cropped detail, as a researcher would upload; examples without such a crop keep their whole photo."""
    f = scorer(U, D, name)
    per = {}
    for fn in sorted(glob.glob("data/v2/splits/dev/*.json.gz")):
        o = load_trials(fn)
        sh = defaultdict(list)
        for t in o["trials"][::every]:
            pool = [U.path_v2[i] for i in t["pool"]]
            right = np.array(t["labels"]) == 1
            for s in "ABC":
                ex = [U.path_v2[i] for i in t[s]["examples"]]
                if detq:
                    ex = [detail_query(U, D, p) for p in ex]
                    if not any(isinstance(e, tuple) for e in ex):
                        continue
                sc = f(ex, pool)
                sh[s].append(score.topk_precision(np.argsort(-sc, kind="stable"), right))
        if sh:
            per[o["style"]] = {s: float(np.mean(v)) for s, v in sh.items()}
    return float(np.mean([v for d in per.values() for v in d.values()])), per


DETQ_PROMPTS = ("window", "door", "arch", "dome", "tower", "roof")


def detail_query(U, D, p):
    """The example photo p replaced by a virtual photo: its largest non-column detail crop (score >= 0.5), registered in U and D under
    a tuple key, with that crop as its whole photo and no detail units of its own. Returns the key (or p when it has none)."""
    ks = [i for i in D.by.get(p, []) if D.prompt[i] in DETQ_PROMPTS and D.box[i][4] >= 0.5]
    if not ks:
        return p
    i = max(ks, key=lambda i: (D.box[i][2] - D.box[i][0]) * (D.box[i][3] - D.box[i][1]))
    key = ("detq", p, int(i))
    U.whole[key] = D.emb[i]
    return key


def eval_wide(U, D, name, part):
    f = scorer(U, D, name)
    T = wide_trials(U, part)
    res = {}
    for st, v in T.items():
        pool = v["pool"]
        right, wide, multi = (np.array(v[k], bool) for k in ("right", "wide", "multi"))
        acc = defaultdict(list)
        for t in v["trials"]:
            for sh in "ABC":
                if sh not in t:
                    continue
                o = np.argsort(-f(t[sh], pool), kind="stable")
                acc["p20"].append(right[o[:20]].mean())
                acc["ap"].append(score.average_precision(o, right))
                acc["wide_hits20"].append((right & multi)[o[:20]].sum())
                acc["wide_recall100"].append((right & multi)[o[:100]].sum() / max(1, (right & multi).sum()))
        res[st] = {k: float(np.mean(x)) for k, x in acc.items()}
    keys = ["p20", "ap", "wide_hits20", "wide_recall100"]
    res["_mean"] = {k: float(np.mean([r[k] for s, r in res.items() if not s.startswith("_")])) for k in keys}
    return res


if __name__ == "__main__":
    cmd = sys.argv[1]
    args = [a for a in sys.argv[2:] if a != "--v2"]
    opt = {}
    for k in ("--every", "--part", "--crops"):
        if k in args:
            i = args.index(k)
            opt[k] = args[i + 1]
            args = args[:i] + args[i + 2:]
    U = Units("square")
    D = Details(opt.get("--crops", "cache/details/crops.npz")) if cmd != "ordercand" else None
    os.makedirs("cache/details/res", exist_ok=True)
    tag = lambda n: n.replace(",", "_").replace("=", "")
    if cmd == "orders":
        for name in args:
            r = eval_orders(U, D, name, opt["--part"], int(opt.get("--every", 2)))
            print(f"{opt['--part']} {name:60s} " + "  ".join(f"{k}={v['mean']:.3f}" for k, v in r.items()), flush=True)
            json.dump(r, open(f"cache/details/res/orders_{opt['--part']}_{tag(name)}.json", "w"), indent=1)
    elif cmd in ("dev", "detq"):
        for name in args:
            m, per = eval_dev(U, D, name, int(opt.get("--every", 5)), detq=cmd == "detq")
            print(f"{cmd} {name:60s} mean {m:.4f} | " + " ".join(f"{c[:8]}={np.mean(list(p.values())):.3f}" for c, p in sorted(per.items())), flush=True)
            json.dump({"mean": m, "per": per}, open(f"cache/details/res/{cmd}_{tag(name)}.json", "w"), indent=1)
    elif cmd == "wide":
        for name in args:
            r = eval_wide(U, D, name, opt["--part"])
            print(f"wide {opt['--part']} {name:55s} " + " ".join(f"{k}={v:.3f}" for k, v in r["_mean"].items()), flush=True)
            json.dump(r, open(f"cache/details/res/wide_{opt['--part']}_{tag(name)}.json", "w"), indent=1)
    elif cmd == "ordercand":
        c = eval_orders(U, None, PB, opt["--part"], int(opt.get("--every", 2)), cand_n=60)
        open(f"cache/details/list_ordercand_{opt['--part']}.txt", "w").write("\n".join(sorted(c)) + "\n")
        print(len(c), "background candidate photos")
