"""Order-dev probe (capitals brief): do Doric / Ionic / Corinthian searches rank their own order first, for full temple photos and for
capital close-ups, and what does each method do to the 15 dev broad classes? Never reads the fine or held-out splits.

  uv run orders_eval.py build                      trials -> data/v2/orders/trials.json.gz (seed 0)
  uv run orders_eval.py orders <method> ...        order-dev top-20 precision per order x query kind
  uv run orders_eval.py dev <method> ... [--every k]   dev broad mean (shapes A, B, C), the number that must not drop > 0.005

Order-dev trials: per order, the groups (buildings, or the Commons category of a loose capital) holding that order's photos are split
30% examples / 70% pool, seed 0. Query kinds: `full` takes examples listed from building categories, `close` from capital / column
categories. Shapes as in v2: A = 4 photos of one group, B = 2 + 2, C = 4 groups. The pool is every order-dev photo outside the example
groups (each right only when its own reader label is the order; contested photos left out), plus 1,500 photos of the v2 dev broad
classes and v2 non-class photos and 250 COCO everyday photos as background. Background never includes a v2 fine or held-out class photo.
"""
import csv
import glob
import gzip
import json
import os
import random
import sys
from collections import defaultdict

os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "6")
os.environ.setdefault("OMP_NUM_THREADS", "6")
import numpy as np  # noqa: E402

sys.argv.append("--v2")
import run  # noqa: E402
from common import load_trials  # noqa: E402
from v2_classes import BROAD  # noqa: E402
from v2_split import dev as DEV_CLASSES  # noqa: E402

O = "data/v2/orders"
ORDERS = ["doric", "ionic", "corinthian"]
N_TRIALS = 50
BG_N, EVERY_N = 1500, 250
TRIALS = os.environ.get("ORDERS_TRIALS", f"{O}/trials.json.gz")   # a proxy-label copy is used while the readers work


def normalize(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)


# ---------------------------------------------------------------- features: one store over order-dev photos + v2 manifest rows
class Store:
    def __init__(self):
        self.orders_rows = list(csv.DictReader(open(f"{O}/photos.csv"))) if os.path.exists(f"{O}/photos.csv") and os.path.exists("cache/patch_orders_g16_s448.npz") else []
        self.M = run.manifest()
        self.keys = [r["photo_id"] + "|" + r["building_id"] for r in self.orders_rows] + [r["rid"] for r in self.M]
        self.n_o = len(self.orders_rows)
        self._c = {}

    def offset_v2(self, i):
        return self.n_o + i

    def reg_v2(self):
        z = np.load("cache/regions_dinov2-b-448.npz")
        pos = {k: i for i, k in enumerate(z["ids"].tolist())}
        return z["reg"][[pos[r["rid"]] for r in self.M]]

    def reg(self):
        """n x 15 x d, the shipped regional vectors (order-dev from orders_embed.py, v2 from v3_regions.py)."""
        if "REG" not in self._c:
            parts = [self.reg_v2()]
            if self.n_o:
                zo = np.load("cache/patch_orders_g16_s448.npz")
                pos = {k: i for i, k in enumerate(zo["ids"].tolist())}
                parts.insert(0, zo["reg"][[pos[k] for k in self.keys[:self.n_o]]])
            self._c["REG"] = np.concatenate(parts).astype(np.float32)
        return self._c["REG"]

    def grid(self, g, size=448):
        """n x g^2 x d L2-normalised means of the patch tokens on a g x g grid (from the stored 16 x 16 raw means)."""
        k = ("GRID", g, size)
        if k not in self._c:
            parts = []
            for field in ("orders", "dev"):
                if field == "orders" and not self.n_o:
                    continue
                src = f"cache/patch_{field}_g16_s{size}.npz"
                if not os.path.exists(src):
                    parts.append(None)
                    continue
                want = self.keys[:self.n_o] if field == "orders" else self.keys[self.n_o:]
                cp = f"cache/pgrid_{field}_g{g}_s{size}.npz"   # pooled, normalised, in this store's row order
                if os.path.exists(cp) and os.path.getmtime(cp) > os.path.getmtime(src):
                    zc = np.load(cp)
                    if zc["ids"].tolist() == want:
                        parts.append(zc["grid"])
                        continue
                z = np.load(src)
                pos = {kk: i for i, kk in enumerate(z["ids"].tolist())}
                zg = z["grid"]
                out = []
                for s0 in range(0, len(want), 2000):
                    a = zg[[pos[kk] for kk in want[s0:s0 + 2000]]].astype(np.float32)
                    if g != 16:
                        f = 16 // g
                        a = a.reshape(len(a), g, f, g, f, -1).mean((2, 4)).reshape(len(a), g * g, -1)
                    out.append(normalize(a).astype(np.float16))
                a = np.concatenate(out)
                np.savez(cp, ids=np.array(want), grid=a)
                parts.append(a)
            if parts[-1] is None:  # higher-resolution grids exist for order-dev photos only: background photos keep their 448 grid
                parts[-1] = self.grid(g, 448)[self.n_o:]
            self._c[k] = np.concatenate(parts)
        return self._c[k]


S = None


def store():
    global S
    if S is None:
        S = Store()
    return S


# ---------------------------------------------------------------- methods: (example indices, pool indices) -> scores over the pool
def m_regdiff(Qi, Xi, w=0.5, diff=True):
    R = store().reg()
    Q, X = R[Qi], R[Xi]
    G = normalize(X[:, 0])
    base = G @ normalize(Q[:, 0].mean(0))
    qr = Q[:, 2:].reshape(-1, Q.shape[-1])
    Sm = np.einsum("qd,nrd->nqr", qr, X[:, 1:]).max(2).mean(1)
    sc = (1 - w) * base + w * Sm
    return run.diffuse(G, sc) if diff else sc


def m_ctr(Qi, Xi, k, beta, diff=False):
    """Label-free contrast: the examples' prototype minus beta x the centroid of its k nearest photos in the folder. The neighbours
    are what the folder already holds that looks like the examples in general (every capital close-up, every temple ruin); taking
    their centroid out leaves what sets the examples apart (volutes vs acanthus vs echinus), whatever the subject."""
    R = store().reg()
    G = normalize(R[Xi, 0])
    q = normalize(R[Qi, 0].mean(0))
    s0 = G @ q
    nn = np.argsort(-s0)[:k]
    q2 = normalize(q - beta * normalize(G[nn].mean(0)))
    sc = G @ q2
    return run.diffuse(G, sc) if diff else sc


_OWL = {}


def m_owl(Qi, Xi):
    """Each example capital crop's best match among the photo's capital crops (OWLv2 boxes, dinov2-b CLS), averaged; 0 without crops."""
    if "C" not in _OWL:
        z = np.load("cache/owl_orders.npz")
        pos = {k: i for i, k in enumerate(z["ids"].tolist())}
        st = store()
        C = np.zeros((len(st.keys), z["crops"].shape[1], z["crops"].shape[2]), np.float32)
        for i, k in enumerate(st.keys[:st.n_o]):
            C[i] = z["crops"][pos[k]]
        _OWL["C"] = C
    C = _OWL["C"]
    Qc = C[Qi].reshape(-1, C.shape[-1])
    Qc = Qc[np.abs(Qc).sum(1) > 0]
    if not len(Qc):
        return np.zeros(len(Xi))
    return chamfer(Qc, C[Xi])


def m_gate(Qi, Xi, tau, g=8, base=None):
    """Label-free choice per query. Diffusion spreads a query through its neighbourhood: right for a broad style, wrong when the
    neighbourhood mixes look-alikes (every capital close-up, whatever its order). Both rankings' top 20 are compared on the
    examples' fine patches (each example patch's best match in the photo's g x g grid, averaged); the undiffused list is used
    when its top 20 matches the examples' fine detail better by more than tau."""
    R = store().reg()
    G = normalize(R[Xi, 0])
    sc = base() if base else m_regdiff(Qi, Xi, 0.5, diff=False)
    d = run.diffuse(G, sc)
    tb, td = np.argsort(-sc, kind="stable")[:20], np.argsort(-d, kind="stable")[:20]
    Qp = store().grid(g)[Qi].astype(np.float32).reshape(-1, R.shape[-1])
    ids = np.unique(np.concatenate([tb, td]))
    c = dict(zip(ids.tolist(), chamfer(Qp, store().grid(g)[Xi[ids]])))
    cb, cd = np.mean([c[i] for i in tb.tolist()]), np.mean([c[i] for i in td.tolist()])
    return sc if cb - cd > tau else d


def m_dtop(Qi, Xi, N, swap=False):
    R = store().reg()
    G = normalize(R[Xi, 0])
    sc = m_regdiff(Qi, Xi, 0.5, diff=False)
    d = run.diffuse(G, sc)
    first, second = (sc, d) if swap else (d, sc)
    top = np.argsort(-first, kind="stable")[:N]
    out = first - 1e3      # everything outside the top N keeps its order, below
    out[top] = 1e3 + (second[top] - second[top].min())
    return out


def m_regalpha(Qi, Xi, w, alpha):
    R = store().reg()
    G = normalize(R[Xi, 0])
    sc = m_regdiff(Qi, Xi, w, diff=False)
    return run.diffuse(G, sc, alpha=alpha)


def m_regfuse(Qi, Xi, w, lam):
    R = store().reg()
    G = normalize(R[Xi, 0])
    sc = m_regdiff(Qi, Xi, w, diff=False)
    d = run.diffuse(G, sc)
    zs = (sc - sc.mean()) / (sc.std() + 1e-9)
    m = d > -1e8
    zd = np.full_like(sc, zs.min() - 1)
    zd[m] = (d[m] - d[m].mean()) / (d[m].std() + 1e-9)
    return lam * zd + (1 - lam) * zs


def chamfer(Qp, Xp, qw=None, chunk=400):
    """Qp: (m, d) query patches; Xp: (n, p, d) photo patches -> (n,) weighted mean over query patches of the best photo patch."""
    out = np.empty((len(Xp), len(Qp)), np.float32)
    QT = np.ascontiguousarray(Qp.T, dtype=np.float32)
    n, p, d = Xp.shape
    for s in range(0, n, chunk):
        x = Xp[s:s + chunk].astype(np.float32).reshape(-1, d)
        out[s:s + chunk] = (x @ QT).reshape(-1, p, QT.shape[1]).max(1)   # BLAS matmul: far faster than einsum here
    return out if isinstance(qw, str) else (out.mean(1) if qw is None else out @ qw)


def m_patch(Qi, Xi, g=8, w=0.5, qg=None, size=448, fp=0.0, diff=True):
    """(1-w) x CLS prototype + w x patch chamfer (each example patch's best match in the photo's g x g grid; the example side uses a
    qg x qg grid). fp > 0: fingerprint weights, each example patch weighted by exp(fp x (consistency - commonness)): how well it is
    matched in the OTHER examples minus how well it is matched in the folder on average (label-free: the folder is known)."""
    st = store()
    R = st.reg()
    G = normalize(R[Xi, 0])
    base = G @ normalize(R[Qi, 0].mean(0))
    Xp = st.grid(g, size)[Xi]
    Qg = st.grid(qg or g, size)[Qi].astype(np.float32)          # (e, p, d)
    Qp = Qg.reshape(-1, Qg.shape[-1])
    qw = None
    if fp:
        e, p = Qg.shape[:2]
        sims = np.einsum("qd,epd->qep", Qp, Qg).max(2)            # (e*p, e): best match of each example patch in each example
        own = np.repeat(np.arange(e), p)
        sims[np.arange(len(Qp)), own] = np.nan
        cons = np.nanmean(sims, 1)
        rng = np.random.default_rng(0)
        bg = Xp[rng.choice(len(Xp), min(300, len(Xp)), replace=False)]
        common = chamfer(Qp, bg, qw="raw").mean(0)
        z = fp * ((cons - common) - (cons - common).max())
        qw = np.exp(z)
        qw /= qw.sum()
    Sm = chamfer(Qp, Xp, qw)
    sc = (1 - w) * base + w * Sm
    return run.diffuse(G, sc) if diff else sc


def method(name):
    """regdiff_<w> | reg_<w> (no diffusion) | patch_g<g>_w<w>[_q<qg>][_s<size>][_fp<beta>][_nd]"""
    if name.startswith("owl"):       # owl_<lam>: fingerprint score (w0.7 fp20, no diffusion) + lam x detector-crop match
        lam = float(name.split("_")[1])
        return lambda Q, X: m_patch(Q, X, g=8, w=0.7, fp=20, diff=False) + lam * m_owl(Q, X)
    if name.startswith("fpgate"):    # fpgate_<tau>_w<w>_fp<beta>: fingerprint patch score, diffused or not by the gate
        parts = name.split("_")
        tau, w, fp = float(parts[1]), float(parts[2][1:]), float(parts[3][2:])
        return lambda Q, X: m_gate(Q, X, tau, 8, base=lambda: m_patch(Q, X, g=8, w=w, fp=fp, diff=False))
    if name.startswith("gate"):      # gate_<tau>[_g<g>]: diffused or undiffused, whichever top 20 matches the examples' patches better
        parts = name.split("_")
        tau = float(parts[1])
        g = int(parts[2][1:]) if len(parts) > 2 else 8
        return lambda Q, X: m_gate(Q, X, tau, g)
    if name.startswith("dtop"):      # dtop_<N>: the shipped ranking's top N, re-ordered by the undiffused score (rest stays below)
        N = int(name.split("_")[1])
        return lambda Q, X: m_dtop(Q, X, N)
    if name.startswith("btop"):      # btop_<N>: the undiffused top N re-ordered by the shipped (diffused) score
        N = int(name.split("_")[1])
        return lambda Q, X: m_dtop(Q, X, N, swap=True)
    if name.startswith("regalpha"):   # regalpha_<w>_<alpha>: shipped method with a weaker diffusion (alpha 0.9 ships)
        _, w, a = name.split("_")
        return lambda Q, X: m_regalpha(Q, X, float(w), float(a))
    if name.startswith("regfuse"):    # regfuse_<w>_<lam>: lam x diffused rank score + (1-lam) x undiffused, both as z-scores
        _, w, lam = name.split("_")
        return lambda Q, X: m_regfuse(Q, X, float(w), float(lam))
    if name.startswith("regdiff"):
        w = float(name.split("_")[1])
        return lambda Q, X: m_regdiff(Q, X, w)
    if name.startswith("reg_"):
        w = float(name.split("_")[1])
        return lambda Q, X: m_regdiff(Q, X, w, diff=False)
    if name.startswith("ctr"):   # ctr_<k>_<beta>[_d]: contrastive query, minus beta x the mean of its k nearest folder photos
        _, k, beta, *rest = name.split("_")
        return lambda Q, X: m_ctr(Q, X, int(k), float(beta), diff=bool(rest))
    if name.startswith("max"):
        return lambda Q, X: (normalize(store().reg()[X, 0]) @ normalize(store().reg()[Q, 0]).T).max(1)
    if name == "cls":
        return lambda Q, X: normalize(store().reg()[X, 0]) @ normalize(store().reg()[Q, 0].mean(0))
    if name == "clsdiff":
        return lambda Q, X: run.diffuse(normalize(store().reg()[X, 0]), normalize(store().reg()[X, 0]) @ normalize(store().reg()[Q, 0].mean(0)))
    if name.startswith("patch"):
        kw = dict(g=8, w=0.5, qg=None, size=448, fp=0.0, diff=True)
        for part in name.split("_")[1:]:
            if part == "nd":
                kw["diff"] = False
            elif part.startswith("fp"):
                kw["fp"] = float(part[2:])
            elif part[0] == "g":
                kw["g"] = int(part[1:])
            elif part[0] == "w":
                kw["w"] = float(part[1:])
            elif part[0] == "q":
                kw["qg"] = int(part[1:])
            elif part[0] == "s":
                kw["size"] = int(part[1:])
        return lambda Q, X: m_patch(Q, X, **kw)
    raise ValueError(name)


# ---------------------------------------------------------------- order-dev trials
def build():
    st = store()
    rows = st.orders_rows
    lf = os.environ.get("ORDERS_LABELS", f"{O}/order_labels.csv")
    lr = list(csv.DictReader(open(lf)))
    lab = {r["photo_id"]: r["label"] for r in lr if r["label"] != "contested"}
    view = {r["photo_id"]: r.get("view", "") for r in lr}
    keep = [i for i, r in enumerate(rows) if r["photo_id"] in lab]   # contested photos: truth unknown, in no pool
    L = {i: lab[rows[i]["photo_id"]] for i in keep}
    grp = {i: rows[i]["building_id"] for i in keep}
    # query kind: the readers' agreed view when the label file has one (close-up of capitals vs wide view of a building); else the
    # source category kind. Photos whose view the readers split on ("mixed") stay in the pool but are never examples.
    kmap = {"close": "close", "wide": "full"}
    kind = {i: (kmap.get(view[rows[i]["photo_id"]], "mixed") if view.get(rows[i]["photo_id"]) else rows[i]["kind"]) for i in keep}
    M = st.M
    bg_ok = set(DEV_CLASSES) | {"other", "unclear", "interior", "notbuilding"}
    bg = [st.offset_v2(r["i"]) for r in M if r["kind"] != "everyday" and r["styles"] in bg_ok]
    ev = [st.offset_v2(r["i"]) for r in M if r["kind"] == "everyday"]
    out = {"seed": 0, "orders": {}}
    for T in ORDERS:
        gT = sorted({grp[i] for i in keep if L[i] == T})
        random.Random(f"orders-side-{T}").shuffle(gT)
        n_ex = max(1, round(0.3 * len(gT)))
        tph = defaultdict(lambda: defaultdict(list))
        for i in keep:
            if L[i] == T:
                tph[grp[i]][kind[i]].append(i)
        # example groups: prefer groups that can fill shape A in some kind, so shapes A and B exist; the seeded shuffle breaks ties
        ranked = sorted(gT, key=lambda g: -min(4, max(len(v) for v in tph[g].values())))
        ex_g = set(ranked[:n_ex])
        pool_o = [i for i in keep if grp[i] not in ex_g]
        info = {"groups": len(gT), "example_groups": len(ex_g), "pool_positive": sum(L[i] == T for i in pool_o),
                "pool_positive_full": sum(L[i] == T and kind[i] == "full" for i in pool_o),
                "pool_positive_close": sum(L[i] == T and kind[i] == "close" for i in pool_o), "pool_orderdev": len(pool_o)}
        trials = {}
        for K in ("full", "close"):
            gk = sorted(g for g in ex_g if tph[g][K])
            gA = [g for g in gk if len(tph[g][K]) >= 4]
            gB = [g for g in gk if len(tph[g][K]) >= 2]
            info[f"example_groups_{K}"] = [len(gk), len(gA), len(gB)]
            tl = []
            for k in range(N_TRIALS):
                rng = random.Random(f"orders-trial-{T}-{K}-{k}")
                t = {}
                if gA:
                    a = rng.choice(gA)
                    t["A"] = rng.sample(sorted(tph[a][K]), 4)
                if len(gB) >= 2:
                    t["B"] = [i for g in rng.sample(gB, 2) for i in rng.sample(sorted(tph[g][K]), 2)]
                if len(gk) >= 4:
                    t["C"] = [rng.choice(sorted(tph[g][K])) for g in rng.sample(gk, 4)]
                pool = pool_o + rng.sample(bg, BG_N) + rng.sample(ev, EVERY_N)
                rng.shuffle(pool)
                t["pool"] = pool
                t["right"] = [int(i < st.n_o and L[i] == T) for i in pool]
                t["full"] = [int(i < st.n_o and kind[i] == "full") for i in pool]
                tl.append(t)
            trials[K] = tl
        out["orders"][T] = {"info": info, "trials": trials}
        print(T, info, flush=True)
    json.dump(out, gzip.open(TRIALS, "wt"))


def eval_orders(name, every=1):
    f = method(name)
    o = json.load(gzip.open(TRIALS, "rt"))
    res = {}
    for T, v in o["orders"].items():
        for K, tl in v["trials"].items():
            per = defaultdict(list)
            fullhits = []
            for t in tl[::every]:
                X = np.array(t["pool"])
                right = np.array(t["right"], bool)
                full = np.array(t["full"], bool)
                if os.environ.get("ORDERS_NOBG"):   # order-dev photos only (detector crops exist for these alone)
                    m = X < store().n_o
                    X, right, full = X[m], right[m], full[m]
                for s in "ABC":
                    if s not in t:
                        continue
                    sc = f(np.array(t[s]), X)
                    top = np.argsort(-sc, kind="stable")[:20]
                    per[s].append(right[top].mean())
                    fullhits.append((right[top] & full[top]).sum() / max(1, right[top].sum()))
            if not per:
                continue
            res[(T, K)] = {s: float(np.mean(x)) for s, x in per.items()} | {"mean": float(np.mean([np.mean(x) for x in per.values()])),
                                                                            "full_share_of_hits": float(np.mean(fullhits))}
    return res


def eval_dev(name, every=1):
    f = method(name)
    st = store()
    per = {}
    for fn in sorted(glob.glob("data/v2/splits/dev/*.json.gz")):
        o = load_trials(fn)
        sh = defaultdict(list)
        for t in o["trials"][::every]:
            X = np.array([st.offset_v2(i) for i in t["pool"]])
            right = np.array(t["labels"]) == 1
            for s in "ABC":
                sc = f(np.array([st.offset_v2(i) for i in t[s]["examples"]]), X)
                sh[s].append(right[np.argsort(-sc, kind="stable")[:20]].mean())
        per[o["style"]] = float(np.mean([np.mean(v) for v in sh.values()]))
    return float(np.mean(list(per.values()))), per


if __name__ == "__main__":
    cmd = sys.argv[1]
    args = [a for a in sys.argv[2:] if a != "--v2"]
    every = 1
    if "--every" in args:
        every = int(args[args.index("--every") + 1])
        args = args[:args.index("--every")] + args[args.index("--every") + 2:]
    if cmd == "build":
        build()
    elif cmd == "orders":
        for name in args:
            r = eval_orders(name, every)
            line = "  ".join(f"{T[:4]}-{K}={v['mean']:.3f}" for (T, K), v in r.items())
            ion_cor = np.mean([r[(T, K)]["mean"] for T in ("ionic", "corinthian") for K in ("full", "close") if (T, K) in r])
            print(f"{name:34s} ionic+corinthian {ion_cor:.3f} | {line}", flush=True)
            if "ORDERS_TRIALS" not in os.environ:
                json.dump({f"{T}|{K}": v for (T, K), v in r.items()}, open(f"{O}/res_{name}.json", "w"), indent=1)
    elif cmd == "dev":
        for name in args:
            m, per = eval_dev(name, every)
            print(f"{name:34s} dev mean {m:.4f} | " + " ".join(f"{c[:8]}={p:.2f}" for c, p in sorted(per.items())), flush=True)
