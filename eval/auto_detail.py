"""Automatic detail weight (Task A, 2026-12-27): the detail weight lam is set per search from the examples alone (no labels), so
close-up and column searches get a strong weight and street and skyline searches almost none.

  uv run auto_detail.py collect <set> [--part dev] [--every n]   per trial: label-free features of the examples and the trial's score at a
                                                               grid of fixed weights -> cache/auto/<set>_<part>.jsonl
                                                               sets: orders, dev (15 dev classes), wide, detq (window-crop queries)
  uv run auto_detail.py policy <name>...                       score a weight policy on the collected dev trials (fast, no re-ranking)

Every number uses the shipped model (dinov2-b 224 px) and SAM 3 boxes, through details_eval.py's matcher (P=capital+window+architectural
detail, thr 0.3, area 0.2%, 4 per prompt, beta 20, fuse=post: the diffused top 500 re-ranked by rank + lam x detail rank). lam 0 is
today's page. Labels only grade.
"""
import glob
import gzip
import json
import os
import sys
from collections import defaultdict

os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "6")
os.environ.setdefault("OMP_NUM_THREADS", "6")
import numpy as np  # noqa: E402

import details_eval as de  # noqa: E402
import run  # noqa: E402
import score  # noqa: E402
from common import load_trials  # noqa: E402

LAMS = [0, 0.25, 0.5, 1, 2, 3, 4, 6, 8]
BLAMS = [0.25, 0.5, 0.75, 0.9, 1]
P = ("capital", "window", "architectural_detail")
THR, AREA, MX, BETA = 0.3, 0.002, 4, 20.0
OUT = "cache/auto"
normalize = run.normalize


def size_of(U, D, p):
    if isinstance(p, tuple):
        return None
    if p in D.size:
        return D.size[p]
    r = U.pool.get(p)
    if r:
        return r["W"], r["H"]
    from PIL import Image
    return Image.open(p).size


def features(U, D, ex, Q, qo, w, c, b, is_whole):
    """label-free numbers about the examples (and how the folder matches them)"""
    f = {}
    n = len(ex)
    cap_s, dmax, dsum, nbld, bmax = [], [], [], [], []
    for p in ex:
        ks = D.kept(p, P, THR, AREA, MX) if not isinstance(p, tuple) else []
        sz = size_of(U, D, p)
        A = sz[0] * sz[1] if sz else 1
        caps = [D.box[i][4] for i in ks if D.prompt[i] == "capital"]
        cap_s.append(max(caps) if caps else 0.0)
        ar = [(D.box[i][2] - D.box[i][0]) * (D.box[i][3] - D.box[i][1]) / A for i in ks]
        dmax.append(max(ar) if ar else (1.0 if isinstance(p, tuple) else 0.0))
        dsum.append(min(1.0, sum(ar)) if ar else (1.0 if isinstance(p, tuple) else 0.0))
        bs = U.kept(p, 0.3, 0.04, 12) if not isinstance(p, tuple) else []
        nbld.append(len(bs))
        bmax.append(max(((U.box[i][2] - U.box[i][0]) * (U.box[i][3] - U.box[i][1]) / A for i in bs), default=0.0))
    f["cap_frac"] = float(np.mean([s >= 0.5 for s in cap_s]))
    f["cap_mean"] = float(np.mean(cap_s))
    f["dmax"] = float(np.mean(dmax))
    f["dsum"] = float(np.mean(dsum))
    f["nbld"] = float(np.mean(nbld))
    f["bmax"] = float(np.mean(bmax))
    f["g"] = float((c - b).max())
    f["gw"] = float(w @ (c - b))
    f["wdet"] = float(w[~is_whole].sum())               # share of the query weight on detail units (vs whole photos)
    cd = (c - b)[~is_whole]
    cw = (c - b)[is_whole]
    f["gdet"] = float(cd.max()) if len(cd) else 0.0
    f["gwhole"] = float(cw.max()) if len(cw) else 0.0
    f["cwhole"] = float(c[is_whole].mean()) if is_whole.any() else 0.0
    return f


def trial(U, D, ex, pool):
    """-> (ranking per lam as top-500 order arrays + full order for lam 0 / others, features)"""
    s0, node = pb_nodes(U, ex, pool)
    Q, qo, qwhole = units(U, D, ex, True)
    X, xo, _ = units(U, D, pool, True)
    M = de.seg_max(Q @ X.T, xo, len(pool))
    QQ = de.seg_max(Q @ Q.T, qo, len(ex))
    own = np.zeros_like(QQ, bool)
    own[np.arange(len(qo)), qo] = True
    c = np.where(own, 0, QQ).sum(1) / max(1, len(ex) - 1)
    b = M.mean(1)
    z = BETA * (c - b)
    w = np.exp(z - z.max())
    w /= w.sum()
    sd = w @ M
    d = run.diffuse(node, s0)
    cand = np.argsort(-d, kind="stable")[:500]
    rd = np.empty(len(cand)); rd[np.argsort(-d[cand], kind="stable")] = np.arange(len(cand))
    rs = np.empty(len(cand)); rs[np.argsort(-sd[cand], kind="stable")] = np.arange(len(cand))
    feats = features(U, D, ex, Q, qo, w, c, b, qwhole)
    return (cand, rd, rs), feats


def order_for(cr, lam, n, boost=False):
    """fuse=post: rank + lam x detail rank; boost: rank - lam x max(0, rank - detail rank) (a detail can only lift a photo)"""
    cand, rd, rs = cr
    out = np.full(n, -1e9)
    out[cand] = -(rd - lam * np.maximum(0, rd - rs)) if boost else -(rd + lam * rs)
    return np.argsort(-out, kind="stable")


def pb_nodes(U, ex, pool):
    q = normalize(np.stack([U.whole[p] for p in ex]).mean(0))
    W = np.stack([U.whole[p] for p in pool])
    s = W @ q
    node = W.copy()
    for j, p in enumerate(pool):
        ks = U.kept(p, 0.3, 0.04, 12)
        if ks:
            cs = U.cemb[ks] @ q
            k = int(np.argmax(cs))
            if cs[k] > s[j]:
                s[j] = cs[k]; node[j] = U.cemb[ks[k]]
    return s, node


def units(U, D, paths, whole):
    vecs, owner, isw = [], [], []
    for j, p in enumerate(paths):
        ks = D.kept(p, P, THR, AREA, MX) if not isinstance(p, tuple) else []
        if whole or not ks:
            vecs.append(U.whole[p]); owner.append(j); isw.append(True)
        for i in ks:
            vecs.append(D.emb[i]); owner.append(j); isw.append(False)
    return np.stack(vecs).astype(np.float32), np.array(owner), np.array(isw)


def metrics(o, right, multi=None):
    m = {"p20": float(right[o[:20]].mean())}
    if multi is not None:
        m["ap"] = score.average_precision(o, right)
        m["wh20"] = float((right & multi)[o[:20]].sum())
        m["wr100"] = float((right & multi)[o[:100]].sum() / max(1, (right & multi).sum()))
    return m


def collect(U, D, what, part, every):
    os.makedirs(OUT, exist_ok=True)
    fo = open(f"{OUT}/{what}_{part}.jsonl", "w")

    def emit(meta, ex, pool, right, multi=None):
        cr, feats = trial(U, D, ex, pool)
        res = {str(l): metrics(order_for(cr, l, len(pool)), right, multi) for l in LAMS}
        res.update({f"b{l}": metrics(order_for(cr, l, len(pool), True), right, multi) for l in BLAMS})
        fo.write(json.dumps({**meta, "f": feats, "m": res}) + "\n")
        fo.flush()
    if what == "orders":
        Pth = de.order_paths(U)
        o = json.load(gzip.open(f"data/v2/orders/trials_{part}.json.gz", "rt"))
        for T, v in o["orders"].items():
            for K, tl in v["trials"].items():
                for k, t in enumerate(tl[::every]):
                    pool = [Pth[i] for i in t["pool"]]
                    right = np.array(t["right"], bool)
                    for sh in "ABC":
                        if sh in t:
                            emit({"set": "orders", "q": f"{T}|{K}", "sh": sh, "k": k}, [Pth[i] for i in t[sh]], pool, right)
    elif what in ("dev", "detq"):
        for fn in sorted(glob.glob("data/v2/splits/dev/*.json.gz")):
            ob = load_trials(fn)
            for k, t in enumerate(ob["trials"][::every]):
                pool = [U.path_v2[i] for i in t["pool"]]
                right = np.array(t["labels"]) == 1
                for sh in "ABC":
                    ex = [U.path_v2[i] for i in t[sh]["examples"]]
                    if what == "detq":
                        ex = [de.detail_query(U, D, p) for p in ex]
                        if not any(isinstance(e, tuple) for e in ex):
                            continue
                    emit({"set": what, "q": ob["style"], "sh": sh, "k": k}, ex, pool, right)
    elif what == "wide":
        T = de.wide_trials(U, part)
        for st, v in T.items():
            pool = v["pool"]
            right, multi = np.array(v["right"], bool), np.array(v["multi"], bool)
            for k, t in enumerate(v["trials"]):
                for sh in "ABC":
                    if sh in t:
                        emit({"set": "wide", "q": st, "sh": sh, "k": k}, t[sh], pool, right, multi)
    fo.close()


if __name__ == "__main__":
    cmd = sys.argv[1]
    args = [a for a in sys.argv[2:] if a != "--v2"]
    opt = {}
    for k in ("--every", "--part"):
        if k in args:
            i = args.index(k)
            opt[k] = args[i + 1]
            args = args[:i] + args[i + 2:]
    if cmd == "collect":
        U = de.Units("square")
        D = de.Details()
        every = {"orders": 2, "dev": 5, "detq": 5, "wide": 1}
        for what in args:
            collect(U, D, what, opt.get("--part", "dev"), int(opt.get("--every", every[what])))
            print("done", what, flush=True)
