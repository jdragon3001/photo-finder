"""A percentage match that means the same in any folder (display only; the ranking is untouched). Dev data and the realistic album only.

  uv run match.py collect     per-photo scores for dev searches (with and without the searched style in the folder) and realistic-album
                              searches -> cache/match/rows.npz
  uv run match.py fit         compare album-independent scores, fit the chosen one to a percentage (isotonic, fit trials only), report
                              style-present and style-absent numbers on trials the fit never saw -> results/v2/match_*.json

Album-independent scores (each depends only on the photo and the examples, never on the rest of the folder):
  s0    the page's best-unit score: cosine of the photo's best unit (whole photo or building crop) to the normalised mean of the examples
  s0w   the same with the whole photo only (what the page has before the detailed scan reaches a photo)
  nn    the best cosine of any of the photo's units to any single example
  bgz   s0 in standard deviations above a fixed background of 1,000 random photos (the same background in every search)
Searches: the 15 dev classes, shapes A/B/C, the first 4, 3, 2 or 1 examples; fit on trials 0,10,20,30,40, test on 5,15,25,35,45. A
"style-absent" search is the same search with every photo of the searched style taken out of the folder. Realistic album: the
neo-Gothic tower searches of improve.py, as the owner had them (only the searched tower's other photos) and with the tower's photos
taken out too (no neo-Gothic building left).
"""
import glob
import json
import os
import sys
from collections import defaultdict

import numpy as np

import improve as im
from common import load_trials

OUT = "cache/match"
FIT_T, TEST_T = range(0, 50, 10), range(5, 50, 10)


def units_of(U, paths):
    """whole-photo and building-crop fingerprints of each photo, as the page ranks them after the detailed scan"""
    vecs, owner, whole = [], [], []
    for j, p in enumerate(paths):
        vecs.append(U.whole[p]); owner.append(j); whole.append(True)
        for i in U.kept(p, 0.3, 0.04, 12):
            vecs.append(U.cemb[i]); owner.append(j); whole.append(False)
    return np.stack(vecs).astype(np.float32), np.array(owner), np.array(whole)


def seg_max(v, owner, n):
    out = np.full(n, -9.0, np.float32)
    np.maximum.at(out, owner, v)
    return out


_BG = None


def scores(U, ex, pool):
    global _BG
    if _BG is None:   # a fixed background of photos (the random v2 sample, no spent split), the same for every search
        bg = im.base_album(U)
        _BG = units_of(U, bg) + (len(bg),)
    E = np.stack([U.whole[p] for p in ex]).astype(np.float32)
    q = im.normalize(E.mean(0))
    X, owner, whole = units_of(U, pool)
    sq = X @ q
    s0 = seg_max(sq, owner, len(pool))
    s0w = seg_max(np.where(whole, sq, -9), owner, len(pool))
    nn = seg_max((X @ E.T).max(1), owner, len(pool))
    b = seg_max(_BG[0] @ q, _BG[1], _BG[3])
    bgz = (s0 - b.mean()) / b.std()
    return s0, s0w, nn, bgz


def collect():
    U, D = im.load()
    f = im.scorer(U, D, "page")
    rows = defaultdict(list)

    def add(kind, style, t, shape, k, ex, pool, lab):
        s0, s0w, nn, bgz = scores(U, ex, pool)
        info = {}
        r = f(ex, pool, info)
        assert np.allclose(info["s0"], s0, atol=1e-5), "s0 differs from the scorer's"
        rank = np.empty(len(pool), np.int32); rank[np.argsort(-r, kind="stable")] = np.arange(len(pool))
        n = len(pool)
        for key, v in (("kind", [kind] * n), ("style", [style] * n), ("trial", [t] * n), ("shape", [shape] * n), ("k", [k] * n),
                       ("lab", lab), ("s0", s0), ("s0w", s0w), ("nn", nn), ("bgz", bgz), ("agree", [im.agreement(U, ex) if len(ex) > 1 else np.nan] * n), ("rank", rank)):
            rows[key].append(np.asarray(v))

    for fn in sorted(glob.glob("data/v2/splits/dev/*.json.gz")):
        T = load_trials(fn)
        for ti in sorted(set(FIT_T) | set(TEST_T)):
            t = T["trials"][ti]
            pool = [U.path_v2[i] for i in t["pool"]]
            lab = np.array(t["labels"])
            for shape in "ABC":
                exall = [U.path_v2[i] for i in t[shape]["examples"]]
                for k in (4, 3, 2, 1):
                    ex = exall[:k]
                    add("dev", T["style"], ti, shape, k, ex, pool, lab)
                    if ti in TEST_T:   # the same search with the searched style taken out of the folder
                        keep = lab != 1
                        add("dev_absent", T["style"], ti, shape, k, ex, [p for p, m in zip(pool, keep) if m], lab[keep])
        print(T["style"], flush=True)
    # realistic album: neo-Gothic tower searches (3 examples), labels 1 = a neo-Gothic tower, 0 = anything else
    rr = im.real_rows()
    kind = {r["path"]: r["kind"] for r in rr}
    for j, t in enumerate(im.real_trials(U, rr)):
        g = t["group"]
        own = [p for p in [r["path"] for r in rr if r["kind"] not in ("pos_gothic", "pos_unclear") or r["group"] == g] if p not in set(t["ex"])]
        add("real_owner", g, j, "-", 3, t["ex"], own, np.array([int(kind[p] == "pos_gothic") for p in own]))
        absent = [p for p in own if kind[p] not in ("pos_gothic", "pos_unclear")]
        add("real_absent", g, j, "-", 3, t["ex"], absent, np.zeros(len(absent), int))
    print("realistic", flush=True)
    os.makedirs(OUT, exist_ok=True)
    np.savez_compressed(f"{OUT}/rows.npz", **{k: np.concatenate(v) for k, v in rows.items()})




# ---------- fit: the percentage, and how it reads with and without the style in the folder ----------
PRIOR = 0.01            # the folder is assumed to hold 1 photo of the searched style in 100 (dev folders hold about 5 in 100)
GRID = np.round(np.arange(0.00, 0.951, 0.01), 2)   # the page interpolates between these scores


def table(v, y, prior):
    """isotonic fit of 'is the style' on the score, with the style's photos weighted down to the assumed share of the folder; the top
    is capped at the share of the style among fit photos the fit puts at 90% or more, and never above 95%, so a step fitted on a
    handful of photos never shows certainty"""
    from sklearn.isotonic import IsotonicRegression
    prev = y.mean()
    w = np.where(y, prior / prev, (1 - prior) / (1 - prev))
    ir = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(v, y, sample_weight=w)
    p = ir.predict(v)
    hi = p >= 0.9
    cap = min(0.95, float(np.average(y[hi], weights=w[hi])) if hi.sum() >= 50 else 0.9)
    return np.minimum(ir.predict(GRID), cap), cap


def shown(tab, v):
    return np.interp(v, GRID, tab)


def fit():
    z = dict(np.load(f"{OUT}/rows.npz"))
    kind, k, tr, lab, rank, s0 = z["kind"], z["k"], z["trial"], z["lab"], z["rank"], z["s0"]
    y = lab == 1
    isfit = np.isin(tr, list(FIT_T))
    tabs, caps = {}, {}
    for kk in (1, 2, 3, 4):
        m = (kind == "dev") & isfit & (k == kk)
        tabs[kk], caps[kk] = table(s0[m], y[m], PRIOR)
    P = np.zeros(len(s0))
    for kk in tabs:
        P[k == kk] = shown(tabs[kk], s0[k == kk])
    sid = np.unique(np.char.add(np.char.add(kind.astype(str), z["style"].astype(str)),
                                np.char.add(np.char.add(tr.astype(str), z["shape"].astype(str)), k.astype(str))), return_inverse=True)[1]
    res = {"prior": PRIOR, "cap": caps, "kinds": {}}
    pct = lambda a: [round(float(x) * 100, 1) for x in np.percentile(a, [10, 25, 50, 75, 90])] if len(a) else None  # noqa: E731
    for kd in ("dev", "dev_absent", "real_owner", "real_absent"):
        m = (kind == kd) & ~(isfit & (kind == "dev"))
        for kk in ((4, 1) if kd.startswith("dev") else (3,)):
            mk = m & (k == kk)
            top = mk & (rank < 20)
            # shown with the running minimum down the order, as the page shows it
            idx = np.where(top)[0]
            idx = idx[np.lexsort((rank[idx], sid[idx]))]
            runs = np.split(idx, np.where(np.diff(sid[idx]))[0] + 1)
            Pm = np.zeros(len(s0))
            first, rises = [], 0
            for r in runs:
                Pm[r] = np.minimum.accumulate(P[r])
                first.append(Pm[r[0]])
                rises += int((np.diff(np.round(P[r] * 100)) > 0).sum())
            res["kinds"][f"{kd} k={kk}"] = {
                "searches": len(runs),
                "top20 real matches (10/25/50/75/90th pct)": pct(Pm[top & y]),
                "top20 others": pct(Pm[top & ~y]),
                "number 1 result": pct(np.array(first)),
                "share of top-20 photos shown 50% or more": round(float((Pm[top] >= 0.5).mean()), 3),
                "share of top-20 photos shown under 20%": round(float((Pm[top] < 0.2).mean()), 3),
                "adjacent top-20 pairs where the lower one has the higher own number": round(rises / max(1, sum(len(r) - 1 for r in runs)), 3),
            }
    # calibration on the test trials (weighted to the assumed share): shown vs real, by band
    rel = {}
    for kk in (4, 1):
        m = (kind == "dev") & ~isfit & (k == kk)
        prev = y[m].mean(); w = np.where(y[m], PRIOR / prev, (1 - PRIOR) / (1 - prev))
        rows = []
        for lo, hi in ((0, .05), (.05, .1), (.1, .2), (.2, .3), (.3, .5), (.5, .7), (.7, 1.01)):
            b = (P[m] >= lo) & (P[m] < hi)
            if b.sum() >= 20:
                rows.append({"band": f"{lo:.0%}-{min(hi, 1):.0%}", "shown": round(float(np.average(P[m][b], weights=w[b])) * 100, 1),
                             "real": round(float(np.average(y[m][b], weights=w[b])) * 100, 1), "photos": int(b.sum())})
        rel[f"k={kk}"] = rows
    res["calibration on test trials"] = rel
    json.dump(res, open("results/v2/match_fit.json", "w"), indent=1)
    json.dump({"grid": [float(GRID[0]), float(GRID[-1]), 0.01], **{str(kk): [round(float(x) * 100, 1) for x in tabs[kk]] for kk in tabs}},
              open("results/v2/match_table.json", "w"))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    {"collect": collect, "fit": fit}[sys.argv[1]]()
