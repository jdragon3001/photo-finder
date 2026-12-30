"""Realistic-album check and no-training fixes (2026-12-28). Every number uses the shipped model (dinov2-b 224 px) and SAM 3 boxes.

  uv run improve.py parity                      the scorer here with no fix must reproduce the page's dev numbers (auto-detail.md)
  uv run improve.py real <method>...            realistic-album check: neo-Gothic tower searches and the 15 dev classes with
                                                 realistic distractors mixed in (data/v2/realistic, dev only)
  uv run improve.py bars <method>...            the existing dev bars: 15 dev classes, wide dev, column orders dev
  uv run improve.py sheet <method> <group>      contact sheet of one neo-Gothic search's top 50 -> results/v2/improve/

A method is "page" (today's page: per-building matching + diffusion + automatic detail weight) plus fixes joined by commas:
  q=crop        the query is the mean of each example's largest building crop (the building, less sky and foreground); q=both: whole + crop
  c=folder      centre every fingerprint on the folder's mean whole-photo fingerprint before comparing (label-free, at search time)
  c=bg          centre on a fixed mean (cache/improve/bg_mean.npy: random v2-pool photos of dev classes or unlabelled ones)
  cg=1          also build the diffusion graph from the centred vectors (default: only the scores)
  dens=k        subtract k x each candidate's mean similarity to its 10 nearest other candidates (a crowd of look-alikes, such as
                many shots of one night street, no longer lifts itself)
  bs=k          after the detailed scan: a photo's whole-photo unit counts k x (1 - building share) less, where building share is the
                part of the photo inside SAM 3 building boxes (score >= 0.3)
  nodiff=1      no diffusion
  wo=1          whole photos only, as the page ranks before the detailed scan reaches any photo
Labels only grade.
"""
import csv
import gzip
import glob
import json
import os
import random
import sys
from collections import defaultdict

os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "6")
os.environ.setdefault("OMP_NUM_THREADS", "6")
import numpy as np  # noqa: E402

import pb_eval  # noqa: E402,F401  (appends --v2)
from pb_eval import Units, order_paths, wide_trials  # noqa: E402
import details_eval as de  # noqa: E402
import run  # noqa: E402
import score  # noqa: E402
from common import load_trials  # noqa: E402
from pb import post  # noqa: E402

normalize = run.normalize
P3 = ("capital", "window", "architectural_detail")
R = "data/v2/realistic"
NEG_KINDS = ("night", "glass", "people", "nightlife", "street")


def load(tags=("improve", "fresh_real")):
    """the shipped caches plus the realistic photos' own (cache/<tag>/: whole.npz, crops_square.npz, det.jsonl, details.npz)"""
    U = Units("square")
    D = de.Details()
    for tag in tags:
        f = f"cache/{tag}/whole.npz"
        if os.path.exists(f):
            z = np.load(f)
            U.whole.update(zip(z["ids"].tolist(), z["emb"]))
        f = f"cache/{tag}/crops_square.npz"
        if os.path.exists(f):   # building crops
            z = np.load(f)
            n0 = len(U.cemb)
            U.cemb = np.concatenate([U.cemb, z["emb"]])
            U.box = np.concatenate([U.box, z["box"]])
            for i, p in enumerate(z["pid"].tolist()):
                U.crops.setdefault(p, []).append(n0 + i)
            U.done |= set(z["done"].tolist())
        f = f"cache/{tag}/det.jsonl"
        if os.path.exists(f):
            for l in open(f):
                r = json.loads(l)
                if "W" in r:
                    U.pool[r["id"]] = {"id": r["id"], "W": r["W"], "H": r["H"], "boxes": r["boxes"].get("building", [])}
                    D.size[r["id"]] = (r["W"], r["H"])
        f = f"cache/{tag}/details.npz"
        if os.path.exists(f):
            z = np.load(f)
            n0 = len(D.emb)
            D.emb = np.concatenate([D.emb, z["emb"].astype(np.float32)])
            D.box = np.concatenate([D.box, z["box"]])
            D.prompt = np.concatenate([D.prompt, z["prompt"]])
            for i, p in enumerate(z["pid"].tolist()):
                D.by[p].append(n0 + i)
            D.done |= set(z["done"].tolist())
    return U, D


def parse(name):
    o = {"q": "", "c": "", "cg": 0, "dens": 0.0, "bs": 0.0, "nodiff": 0, "auto": 1, "wo": 0}
    for kv in name.split(",")[1:]:
        k, v = kv.split("=")
        o[k] = v if k in ("c", "q") else float(v)
    return o


_BG = None


def bg_mean():
    global _BG
    if _BG is None:
        _BG = np.load("cache/improve/bg_mean.npy")
    return _BG


def share_of(U, p):
    """part of the photo inside kept SAM 3 building boxes (score >= 0.3, any size); None when the photo was never detected"""
    r = U.pool.get(p)
    if not r or p not in U.done:
        return None
    W, H = r["W"], r["H"]
    m = np.zeros((64, 64), bool)
    for b in r["boxes"]:
        if b[4] >= 0.3:
            m[int(64 * b[1] / H):max(int(64 * b[1] / H) + 1, int(np.ceil(64 * b[3] / H))), int(64 * b[0] / W):max(int(64 * b[0] / W) + 1, int(np.ceil(64 * b[2] / W)))] = True
    return float(m.mean())


def diffuse(X, s0, dens=0.0, top=500, k=20, power=8, alpha=0.9, iters=10):
    """run.diffuse, with an optional crowd penalty on the seeds"""
    if dens:
        cand = np.argsort(-s0, kind="stable")[:top]
        Xc = X[cand]
        S = Xc @ Xc.T
        np.fill_diagonal(S, -1)
        crowd = np.sort(S, 1)[:, -10:].mean(1)
        s0 = s0.copy()
        s0[cand] = s0[cand] - dens * crowd
    return run.diffuse(X, s0, top, k, power, alpha, iters)


def scorer(U, D, name):
    o = parse(name)
    det = de.parse("det,P=capital+window+architectural_detail,fuse=post,auto=1")

    def T(M, mu):
        return M if mu is None else normalize(M - mu)

    def f(ex, pool, info=None):
        Wp = np.stack([U.whole[p] for p in pool])
        mu = None
        if o["c"] == "folder":
            mu = Wp.mean(0)
        elif o["c"] == "bg":
            mu = bg_mean()
        EX = np.stack([U.whole[p] for p in ex])
        if o["q"] in ("crop", "both"):   # each example's largest building crop instead of (or with) its whole photo
            B = []
            for j, p in enumerate(ex):
                ks = U.kept(p, 0.3, 0.04, 12)
                B.append(U.cemb[max(ks, key=lambda i: (U.box[i][2] - U.box[i][0]) * (U.box[i][3] - U.box[i][1]))] if ks else EX[j])
            EX = np.stack(B) if o["q"] == "crop" else np.concatenate([EX, np.stack(B)])
        q = normalize(T(EX, mu).mean(0))
        Wc = T(Wp, mu)
        s = Wc @ q
        if o["bs"] and not o["wo"]:
            for j, p in enumerate(pool):
                sh = share_of(U, p)
                if sh is not None:
                    s[j] -= o["bs"] * (1 - sh)
        node, nodec = Wp.copy(), Wc.copy()
        win = np.full(len(pool), -1)   # index into U.cemb of the building crop that set the score, -1 = the whole photo
        for j, p in enumerate(pool):
            ks = [] if o["wo"] else U.kept(p, 0.3, 0.04, 12)
            if ks:
                C = U.cemb[ks]
                Cc = T(C, mu)
                cs = Cc @ q
                b = int(np.argmax(cs))
                if cs[b] > s[j]:
                    s[j] = cs[b]; node[j] = C[b]; nodec[j] = Cc[b]; win[j] = ks[b]
        if info is not None:
            info["s0"] = s.copy(); info["win"] = win
        if o["nodiff"]:
            d = s
        else:
            d = diffuse(nodec if o["cg"] else node, s, o["dens"])
        lam = det["alam"] if (o["auto"] and not o["wo"] and de.auto_on(U, D, ex, det)) else 0.0
        if info is not None:
            info["lam"] = lam
        if not lam:
            return d
        Q, qo = units(ex, mu)
        X, xo = units(pool, mu)
        M = de.seg_max(Q @ X.T, xo, len(pool))
        QQ = de.seg_max(Q @ Q.T, qo, len(ex))
        own = np.zeros_like(QQ, bool)
        own[np.arange(len(qo)), qo] = True
        c = np.where(own, 0, QQ).sum(1) / max(1, len(ex) - 1)
        b = M.mean(1)
        z = det["beta"] * (c - b)
        w = np.exp(z - z.max()); w /= w.sum()
        if info is not None:
            info["detail"] = (Q, w)
        sd = w @ M
        cand = np.argsort(-d, kind="stable")[:500]
        rd = np.empty(len(cand)); rd[np.argsort(-d[cand], kind="stable")] = np.arange(len(cand))
        rs = np.empty(len(cand)); rs[np.argsort(-sd[cand], kind="stable")] = np.arange(len(cand))
        out = np.full(len(pool), -1e9)
        out[cand] = -(rd + lam * rs)
        return out

    def units(paths, mu):
        vecs, owner = [], []
        for j, p in enumerate(paths):
            vecs.append(U.whole[p]); owner.append(j)
            for i in D.kept(p, det["P"], det["thr"], det["area"], det["max"]):
                vecs.append(D.emb[i]); owner.append(j)
        return T(np.stack(vecs).astype(np.float32), mu), np.array(owner)
    return f


# ---------- the realistic-album check ----------
def real_rows():
    drop = set()
    if os.path.exists(f"{R}/drop.txt"):
        drop = {l.split()[0] for l in open(f"{R}/drop.txt") if l.strip() and not l.startswith("#")}
    keep = {w for l in open(f"{R}/pos_keep.txt") if not l.startswith("#") for w in l.split()}
    rows = [r for r in csv.DictReader(open(f"{R}/photos.csv")) if os.path.exists(r["path"]) and r["photo_id"] not in drop]
    for r in rows:
        if r["kind"] == "pos_gothic" and r["photo_id"][:6] not in keep:
            r["kind"] = "pos_unclear"
    return rows


def base_album(U):
    """the random 1,000 v2-pool photos (already detected), minus held-out and fine-class photos, so no spent split is used"""
    spent = {s.split("/")[-1][:-8] for s in glob.glob("data/v2/splits/heldout/*.json.gz") + glob.glob("data/v2/splits/fine/*.json.gz")}
    lab = {r["path"]: r["styles"] for r in U.M}
    return [p for p in (l.strip() for l in open("cache/pb/list_random1000.txt")) if p and lab.get(p) not in spent]


def real_trials(U, rows, n=8):
    """neo-Gothic searches: per building group with at least 8 photos, n trials of 3 example photos from that group (the owner used
    three); the album is every other realistic photo plus the base album. right = a neo-Gothic tower (any building, the same one too)."""
    by = defaultdict(list)
    for r in rows:
        if r["kind"] == "pos_gothic":
            by[r["group"]].append(r["path"])
    out = []
    for g in sorted(by):
        if len(by[g]) < 8:
            continue
        for k in range(n):
            rng = random.Random(f"real-{g}-{k}")
            out.append({"group": g, "ex": rng.sample(sorted(by[g]), 3)})
    return out


def eval_real(U, D, name, rows=None, verbose=True):
    rows = rows or real_rows()
    f = scorer(U, D, name)
    kind = {r["path"]: r["kind"] for r in rows}
    album = base_album(U) + [r["path"] for r in rows]
    res = defaultdict(list)
    per = defaultdict(lambda: defaultdict(list))
    for t in real_trials(U, rows):
        pool = [p for p in album if p not in set(t["ex"])]
        right = np.array([kind.get(p) == "pos_gothic" for p in pool])
        dis = np.array([kind.get(p) in NEG_KINDS for p in pool])
        o = np.argsort(-f(t["ex"], pool), kind="stable")
        for k in (20, 50):
            res[f"dis@{k}"].append(dis[o[:k]].sum())
            res[f"right@{k}"].append(right[o[:k]].sum())
        for kd in NEG_KINDS:
            res[f"{kd}@50"].append(sum(kind.get(pool[j]) == kd for j in o[:50]))
        res["ap"].append(score.average_precision(o, right))
        per[t["group"]]["dis@20"].append(dis[o[:20]].sum())
    # the owner's situation: no other neo-Gothic building in the album, only the searched building's other photos, and an album of
    # personal-style photos only (no clean Commons building photos to fill the top 20)
    grp = {r["path"]: r["group"] for r in rows}
    for t in real_trials(U, rows):
        g = t["group"]
        pool = [p for p in [r["path"] for r in rows if r["kind"] not in ("pos_gothic", "pos_unclear") or r["group"] == g] if p not in set(t["ex"])]
        dis = np.array([kind[p] in NEG_KINDS for p in pool])
        same = np.array([kind[p] == "pos_gothic" for p in pool])
        o = np.argsort(-f(t["ex"], pool), kind="stable")
        for k in (20, 50):
            res[f"own_dis@{k}"].append(dis[o[:k]].sum())
            res[f"own_same@{k}"].append(same[o[:k]].sum())
        for kd in ("night", "people", "nightlife"):
            res[f"own_{kd}@50"].append(sum(kind[pool[j]] == kd for j in o[:50]))
        res["own_ap"].append(score.average_precision(o, same))
    m = {k: float(np.mean(v)) for k, v in res.items()}
    m["per_group_dis20"] = {g: float(np.mean(v["dis@20"])) for g, v in per.items()}
    # the 15 dev classes, every 10th trial, with every realistic photo added to the pool as a wrong answer
    extra = [r["path"] for r in rows]
    acc = defaultdict(list)
    fpool = scorer(U, D, name)
    for fn in sorted(glob.glob("data/v2/splits/dev/*.json.gz")):
        T = load_trials(fn)
        for t in T["trials"][::10]:
            pool = [U.path_v2[i] for i in t["pool"]] + extra
            right = np.r_[np.array(t["labels"]) == 1, np.zeros(len(extra), bool)]
            dis = np.r_[np.zeros(len(t["pool"]), bool), np.array([kind[p] in NEG_KINDS for p in extra])]
            for s in "ABC":
                o = np.argsort(-fpool([U.path_v2[i] for i in t[s]["examples"]], pool), kind="stable")
                acc["p20"].append(right[o[:20]].mean())
                acc["dis@20"].append(dis[o[:20]].sum())
                acc["ap"].append(score.average_precision(o, right))
    m["dev15"] = {k: float(np.mean(v)) for k, v in acc.items()}
    if verbose:
        print(f"real {name:40s} gothic: dis@20={m['dis@20']:.2f} dis@50={m['dis@50']:.2f} right@20={m['right@20']:.2f} ap={m['ap']:.3f} | "
              + " ".join(f"{kd}={m[kd + '@50']:.1f}" for kd in NEG_KINDS)
              + f" | owner: dis@20={m['own_dis@20']:.2f} dis@50={m['own_dis@50']:.2f} same@20={m['own_same@20']:.2f} ap={m['own_ap']:.3f} night/people/nightlife@50="
              + "/".join(f"{m['own_' + kd + '@50']:.1f}" for kd in ("night", "people", "nightlife"))
              + f" | dev15+real p20={m['dev15']['p20']:.4f} ap={m['dev15']['ap']:.4f} dis@20={m['dev15']['dis@20']:.2f}", flush=True)
    return m


# ---------- a "close matches end here" line (display only: the ranking is untouched) ----------
def agreement(U, ex):
    """how alike the examples are to each other: each example's cosine to the mean of the others, averaged"""
    E = np.stack([U.whole[p] for p in ex])
    return float(np.mean([E[i] @ normalize(np.delete(E, i, 0).mean(0)) for i in range(len(E))]))


def eval_line(U, D, name, rs=(0.6, 0.7, 0.8, 0.9)):
    """For each search: the photos whose best-unit score s0 is at least r x the examples' agreement are 'close matches'. Reports, per r,
    how many of the top 20 fall above the line, and how many of those are right / realistic distractors. Gothic searches in the owner's
    situation (no other neo-Gothic building in the album) and the 15 dev classes with the realistic photos added."""
    rows = real_rows()
    kind = {r["path"]: r["kind"] for r in rows}
    grp = {r["path"]: r["group"] for r in rows}
    f = scorer(U, D, name)
    res = defaultdict(lambda: defaultdict(list))
    def add(tag, ex, pool, right, dis):
        info = {}
        o = np.argsort(-f(ex, pool, info), kind="stable")[:20]
        a = agreement(U, ex)
        for r in rs:
            above = info["s0"][o] >= r * a
            res[(tag, r)]["above"].append(above.sum())
            res[(tag, r)]["right_above"].append((right[o] & above).sum())
            res[(tag, r)]["dis_above"].append((dis[o] & above).sum())
            res[(tag, r)]["right_below"].append((right[o] & ~above).sum())
    for t in real_trials(U, rows):
        g = t["group"]
        pool = [p for p in [r["path"] for r in rows if r["kind"] not in ("pos_gothic", "pos_unclear") or r["group"] == g] if p not in set(t["ex"])]
        add("gothic-owner", t["ex"], pool, np.array([kind[p] == "pos_gothic" for p in pool]), np.array([kind[p] in NEG_KINDS for p in pool]))
    extra = [r["path"] for r in rows]
    for fn in sorted(glob.glob("data/v2/splits/dev/*.json.gz")):
        T = load_trials(fn)
        for t in T["trials"][::10]:
            pool = [U.path_v2[i] for i in t["pool"]] + extra
            right = np.r_[np.array(t["labels"]) == 1, np.zeros(len(extra), bool)]
            dis = np.r_[np.zeros(len(t["pool"]), bool), np.array([kind[p] in NEG_KINDS for p in extra])]
            for s in "ABC":
                add("dev15+real", [U.path_v2[i] for i in t[s]["examples"]], pool, right, dis)
    out = {f"{k[0]} r={k[1]}": {m: float(np.mean(v)) for m, v in d.items()} for k, d in res.items()}
    for k, v in out.items():
        print(f"line {name} {k:22s} " + " ".join(f"{m}={x:.2f}" for m, x in v.items()), flush=True)
    return out


# ---------- the existing dev bars ----------
def eval_bars(U, D, name):
    f = scorer(U, D, name)
    out = {}
    acc = defaultdict(list)
    for fn in sorted(glob.glob("data/v2/splits/dev/*.json.gz")):
        T = load_trials(fn)
        for t in T["trials"][::5]:
            pool = [U.path_v2[i] for i in t["pool"]]
            right = np.array(t["labels"]) == 1
            for s in "ABC":
                o = np.argsort(-f([U.path_v2[i] for i in t[s]["examples"]], pool), kind="stable")
                acc["p20"].append(right[o[:20]].mean())
                acc["ap"].append(score.average_precision(o, right))
    out["dev15"] = {k: float(np.mean(v)) for k, v in acc.items()}
    W = wide_trials(U, "dev")
    per = {}
    for st, v in W.items():
        pool = v["pool"]
        right, multi = np.array(v["right"], bool), np.array(v["multi"], bool)
        a = defaultdict(list)
        for t in v["trials"]:
            for sh in "ABC":
                if sh in t:
                    o = np.argsort(-f(t[sh], pool), kind="stable")
                    a["p20"].append(right[o[:20]].mean())
                    a["ap"].append(score.average_precision(o, right))
                    a["hits20"].append((right & multi)[o[:20]].sum())
                    a["rec100"].append((right & multi)[o[:100]].sum() / max(1, (right & multi).sum()))
        per[st] = {k: float(np.mean(x)) for k, x in a.items()}
    out["wide"] = {k: float(np.mean([r[k] for r in per.values()])) for k in ("p20", "ap", "hits20", "rec100")}
    P = order_paths(U)
    od = json.load(gzip.open("data/v2/orders/trials_dev.json.gz", "rt"))
    res = {}
    for Tn, v in od["orders"].items():
        for K, tl in v["trials"].items():
            pr = defaultdict(list)
            for t in tl[::2]:
                pool = [P[i] for i in t["pool"]]
                right = np.array(t["right"], bool)
                for sh in "ABC":
                    if sh in t:
                        pr[sh].append(right[np.argsort(-f([P[i] for i in t[sh]], pool), kind="stable")[:20]].mean())
            if pr:
                res[f"{Tn}|{K}"] = float(np.mean([np.mean(x) for x in pr.values()]))
    out["orders"] = float(np.mean(list(res.values())))
    out["orders_per"] = res
    print(f"bars {name:40s} dev15 p20={out['dev15']['p20']:.4f} ap={out['dev15']['ap']:.4f} | wide p20={out['wide']['p20']:.3f} "
          f"ap={out['wide']['ap']:.3f} hits20={out['wide']['hits20']:.3f} rec100={out['wide']['rec100']:.3f} | orders={out['orders']:.3f}", flush=True)
    return out


def grid(paths, labels, out, cols=10, size=180):
    from PIL import Image, ImageDraw, ImageOps
    rows_ = (len(paths) + cols - 1) // cols
    G = Image.new("RGB", (cols * size, rows_ * (size + 16)), "white")
    d = ImageDraw.Draw(G)
    for i, (p, lb) in enumerate(zip(paths, labels)):
        try:
            im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
            im.thumbnail((size, size))
        except Exception:
            continue
        x, y = (i % cols) * size, (i // cols) * (size + 16)
        G.paste(im, (x + (size - im.width) // 2, y + (size - im.height) // 2))
        d.text((x + 3, y + size + 2), lb[:30], fill="black")
    G.save(out, quality=85)


if __name__ == "__main__":
    cmd, args = sys.argv[1], [a for a in sys.argv[2:] if a != "--v2"]
    U, D = load()
    os.makedirs("results/v2/improve", exist_ok=True)
    tag = lambda n: n.replace(",", "_").replace("=", "")
    if cmd == "real":
        for name in args:
            json.dump(eval_real(U, D, name), open(f"results/v2/improve/real_{tag(name)}.json", "w"), indent=1)
    elif cmd == "sheet":   # one search's examples and top 50
        name, g, k = args[0], args[1], int(args[2]) if len(args) > 2 else 0
        rows = real_rows()
        kind = {r["path"]: r["kind"] for r in rows}
        t = [t for t in real_trials(U, rows) if t["group"] == g][k]
        album = [p for p in base_album(U) + [r["path"] for r in rows] if p not in set(t["ex"])]
        info = {}
        sc = scorer(U, D, name)(t["ex"], album, info)
        o = np.argsort(-sc, kind="stable")[:50]
        lab = {r["path"]: r["styles"] for r in U.M}
        grid(t["ex"] + [album[j] for j in o], ["EXAMPLE"] * len(t["ex"]) + [f"{r+1} {kind.get(album[j]) or lab.get(album[j], '')} {info['s0'][j]:.2f}" for r, j in enumerate(o)],
             f"results/v2/improve/sheet_{g}{k}_{tag(name)}.jpg")
    elif cmd == "cats":    # every realistic photo by group, to drop wrong ones by hand
        rows = real_rows()
        by = defaultdict(list)
        for r in rows:
            by[r["kind"]].append(r)
        for kd, rs in by.items():
            for n0 in range(0, len(rs), 100):
                grid([r["path"] for r in rs[n0:n0 + 100]], [f"{r['photo_id'][:6]} {r['group'][:20]}" for r in rs[n0:n0 + 100]],
                     f"{os.environ.get('SHEETS', 'results/v2/improve')}/cat_{kd}_{n0 // 100}.jpg")
    elif cmd == "line":
        for name in args:
            json.dump(eval_line(U, D, name), open(f"results/v2/improve/line_{tag(name)}.json", "w"), indent=1)
    elif cmd == "bars":
        for name in args:
            json.dump(eval_bars(U, D, name), open(f"results/v2/improve/bars_{tag(name)}.json", "w"), indent=1)
