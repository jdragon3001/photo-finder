"""How close each result looks to the examples (display only; the ranking is untouched). Dev data only.

  uv run closeness.py fit      per-photo closeness on dev searches: which scale means the same across searches, and its two lines
  uv run closeness.py check    the chosen lines on the realistic album (owner's case and full) and on the dev searches

A photo's score s is the page's s0: the cosine of its best unit (whole photo or building crop) to the examples' mean.
Scales compared:
  raw    s
  ratio  s / a, a = the examples' agreement (each example's cosine to the mean of the others, averaged; improve.agreement)
  z      (s - mean) / sd over the searched folder
  rel    (s - m) / (a - m), m = the median s over the searched folder: 0 = like a typical photo of this folder, 1 = as alike as
         the examples are to each other
With one example there is no agreement: a = A1, the median agreement over the dev searches (printed by fit).
A scale "means the same across searches" when the value at which 80% of photos above it are right varies little from search to search.
"""
import glob
import json
import sys
from collections import defaultdict

import numpy as np

import improve as im
from common import load_trials
import score

A1 = 0.62          # median agreement of 4 dev examples (fit prints it); used when there is one example
CLOSE, POSSIBLE = 0.8, 0.5   # rel lines, set by fit on dev (round values), never on the realistic album


def rel(s, a):
    m = float(np.median(s))
    return (s - m) / max(1e-6, a - m)


def dev_searches(U, step=5, k=None, start=0):
    """the 15 dev classes, every step-th trial from start, shapes A/B/C; k=1 keeps the first example only"""
    for fn in sorted(glob.glob("data/v2/splits/dev/*.json.gz")):
        T = load_trials(fn)
        for t in T["trials"][start::step]:
            pool = [U.path_v2[i] for i in t["pool"]]
            right = np.array(t["labels"]) == 1
            for s in "ABC":
                ex = [U.path_v2[i] for i in t[s]["examples"]]
                yield T["style"], (ex[:k] if k else ex), pool, right


def fit(U, D):
    f = im.scorer(U, D, "page")
    rows = defaultdict(list)     # scale -> per search (values, right)
    agree = []
    order_ok = []
    for k in (None, 1):
        for style, ex, pool, right in dev_searches(U, k=k):
            info = {}
            o = np.argsort(-f(ex, pool, info), kind="stable")
            s = info["s0"]
            a = im.agreement(U, ex) if len(ex) > 1 else A1
            if len(ex) > 1:
                agree.append(a)
            tag = "k1" if k == 1 else "k4"
            for name, v in (("raw", s), ("ratio", s / a), ("rel", rel(s, a)), ("z", (s - s.mean()) / s.std())):
                rows[(tag, name)].append((v, right, o))
    print(f"agreement of 4 dev examples: median {np.median(agree):.3f}, 10-90% {np.percentile(agree, 10):.3f}-{np.percentile(agree, 90):.3f}")
    out = {}
    for (tag, name), L in sorted(rows.items()):
        # per search: the lowest value whose photos above it are >= 80% right (among the top 100 by that value)
        th = []
        for v, right, _ in L:
            idx = np.argsort(-v)[:100]
            prec = np.cumsum(right[idx]) / np.arange(1, len(idx) + 1)
            ok = np.where(prec >= 0.8)[0]
            th.append(v[idx[ok[-1]]] if len(ok) else np.nan)
        th = np.array(th)
        spread = np.nanpercentile(th, 75) - np.nanpercentile(th, 25)
        scale = np.nanmedian(np.concatenate([v for v, _, _ in L]))
        allv = np.concatenate([v for v, _, _ in L]); allr = np.concatenate([r for _, r, _ in L])
        sd = np.std(allv)
        print(f"{tag} {name:5s}: 80%-right value median {np.nanmedian(th):.3f}, spread (IQR) {spread:.3f} = {spread / sd:.2f} sd of all values; "
              f"{np.isnan(th).mean():.0%} searches never reach 80%")
        if name == "rel":
            bins = [-9, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.2, 9]
            line = []
            for lo, hi in zip(bins[:-1], bins[1:]):
                m = (allv >= lo) & (allv < hi)
                line.append(f"[{lo},{hi}) {allr[m].mean():.2f} n={m.sum()}")
            print(f"   right share by rel: " + "  ".join(line))
            for c in (0.6, 0.7, 0.8, 0.9, 1.0):
                m = allv >= c
                print(f"   rel >= {c}: {allr[m].mean():.3f} right, {m.sum() / len(L):.1f} photos per search")
        out[f"{tag} {name}"] = {"median": float(np.nanmedian(th)), "iqr": float(spread), "iqr_sd": float(spread / sd)}
    json.dump(out, open("results/v2/closeness_fit.json", "w"), indent=1)


def divider_at(lv, gap=5):
    """after the last 'very similar' result before the first run of gap results in a row that are not (app.js dividerAt)"""
    last, run = -1, 0
    for r, v in enumerate(lv):
        if v == 2:
            last, run = r, 0
        else:
            run += 1
            if run >= gap:
                break
    return last + 1


def zs(s):
    return (s - s.mean()) / max(1e-6, s.std())


RULES = {   # level 2 = close, 1 = possible, 0 = weak
    "z": lambda s, a: np.where(zs(s) >= 3.3, 2, np.where(zs(s) >= 2.3, 1, 0)),
    "rel": lambda s, a: np.where(rel(s, a) >= CLOSE, 2, np.where(rel(s, a) >= POSSIBLE, 1, 0)),
    "z+rel": lambda s, a: np.where((zs(s) >= 3.3) & (rel(s, a) >= CLOSE), 2, np.where((zs(s) >= 2.3) & (rel(s, a) >= POSSIBLE), 1, 0)),
}


def check(U, D, rule="z"):
    label = lambda v: v   # noqa: E731
    f = im.scorer(U, D, "page")
    rows = im.real_rows()
    kind = {r["path"]: r["kind"] for r in rows}
    res = defaultdict(list)

    def add(tag, ex, pool, right, dis):
        info = {}
        o = np.argsort(-f(ex, pool, info), kind="stable")
        a = im.agreement(U, ex) if len(ex) > 1 else A1
        L = RULES[rule](info["s0"], a)
        top = o[:20]
        for lv, nm in ((2, "close"), (1, "possible"), (0, "less")):
            m = L[o] == lv
            res[(tag, nm + "_n")].append(m.sum())
            res[(tag, nm + "_right")].append((right[o] & m).sum())
            res[(tag, nm + "_dis")].append((dis[o] & m).sum())
            t = L[top] == lv   # the same, in the top 50 (what a researcher looks at)
            res[(tag, nm + "_top50_n")].append((L[o[:50]] == lv).sum())
            res[(tag, nm + "_top50_right")].append(((L[o[:50]] == lv) & right[o[:50]]).sum())
            res[(tag, nm + "_top50_dis")].append(((L[o[:50]] == lv) & dis[o[:50]]).sum())
        res[(tag, "top20_close")].append((L[top] == 2).sum())
        res[(tag, "top20_dis_close")].append(((L[top] == 2) & dis[top]).sum())
        res[(tag, "top20_dis_not_close")].append(((L[top] < 2) & dis[top]).sum())
        res[(tag, "top20_right_not_close")].append(((L[top] < 2) & right[top]).sum())
        lead = divider_at(L[o])   # the divider, as the page places it
        res[(tag, "divider_at")].append(lead)
        res[(tag, "close_below_divider")].append(int((L[o][lead:] == 2).sum()))
        res[(tag, "no_close")].append(int((L == 2).sum() == 0))

    for t in im.real_trials(U, rows):
        g = t["group"]
        pool = [p for p in [r["path"] for r in rows if r["kind"] not in ("pos_gothic", "pos_unclear") or r["group"] == g] if p not in set(t["ex"])]
        right = np.array([kind[p] == "pos_gothic" for p in pool]); dis = np.array([kind[p] in im.NEG_KINDS for p in pool])
        add("owner3", t["ex"], pool, right, dis)
        add("owner1", t["ex"][:1], pool, right, dis)
        none = [p for p in pool if kind[p] not in ("pos_gothic", "pos_unclear")]   # nothing of the style at all: only look-alikes
        add("none3", t["ex"], none, np.zeros(len(none), bool), np.array([kind[p] in im.NEG_KINDS for p in none]))
    album = im.base_album(U) + [r["path"] for r in rows]
    for t in im.real_trials(U, rows):
        pool = [p for p in album if p not in set(t["ex"])]
        add("full3", t["ex"], pool, np.array([kind.get(p) == "pos_gothic" for p in pool]), np.array([kind.get(p) in im.NEG_KINDS for p in pool]))
    for k, tag in ((None, "dev4"), (1, "dev1")):
        for style, ex, pool, right in dev_searches(U, step=10, k=k):
            add(tag, ex, pool, right, np.zeros(len(pool), bool))
    out = defaultdict(dict)
    for (tag, m), v in sorted(res.items()):
        out[tag][m] = float(np.mean(v))
    for tag, d in out.items():
        print(f"{rule} {tag:7s} " + " ".join(f"{m}={x:.2f}" for m, x in d.items()))
    json.dump(out, open(f"results/v2/closeness_check_{rule}.json", "w"), indent=1)


# ---------- labels that follow the ranking (2026-12-29) ----------
# The page labels the first N results of its own order "Looks very similar", N = how many photos of the folder have a best-unit score
# at least T standard deviations above the folder's mean. Because the label goes to a prefix of the order, a labelled photo can never sit
# below an unlabelled one. fit2 picks T on dev; check2 measures the labelled prefix on dev and on the realistic album.
TS = (2.5, 2.8, 3.0, 3.3, 3.6, 4.0)


def prefix_stats(f, ex, pool, right, dis, a=None):
    info = {}
    o = np.argsort(-f(ex, pool, info), kind="stable")
    z = zs(info["s0"])
    out = {}
    for T in TS:
        n = int((z >= T).sum())
        lab = o[:n]
        out[T] = (n, int(right[lab].sum()), int(dis[lab].sum()), int(right[o[n:n + 20]].sum()))
    return out


def fit2(U, D, step=5):
    f = im.scorer(U, D, "page")
    acc = defaultdict(lambda: np.zeros(4))
    for k, tag in ((None, "dev4"), (1, "dev1")):
        for style, ex, pool, right in dev_searches(U, step=step, k=k):
            for T, v in prefix_stats(f, ex, pool, right, np.zeros(len(pool), bool)).items():
                acc[(tag, T)] += v
    res = {}
    for (tag, T), (n, r, d, after) in sorted(acc.items()):
        print(f"fit2 {tag} T={T}: labelled {n}, right {r / max(1, n):.3f}")
        res[f"{tag} T={T}"] = {"labelled": float(n), "right": float(r / max(1, n))}
    json.dump(res, open("results/v2/closeness_fit2.json", "w"), indent=1)


def check2(U, D, T):
    f = im.scorer(U, D, "page")
    rows = im.real_rows()
    kind = {r["path"]: r["kind"] for r in rows}
    acc = defaultdict(lambda: np.zeros(5))
    def add(tag, ex, pool, right, dis):
        n, r, d, _ = prefix_stats(f, ex, pool, right, dis)[T]
        acc[tag] += (n, r, d, 1, int(n == 0))
    for t in im.real_trials(U, rows):
        g = t["group"]
        pool = [p for p in [r["path"] for r in rows if r["kind"] not in ("pos_gothic", "pos_unclear") or r["group"] == g] if p not in set(t["ex"])]
        right = np.array([kind[p] == "pos_gothic" for p in pool]); dis = np.array([kind[p] in im.NEG_KINDS for p in pool])
        unclear = np.array([kind[p] == "pos_unclear" for p in pool])
        add("owner3", t["ex"], pool, right, dis)
        add("owner3 counting views of the same tower as right", t["ex"], pool, right | unclear, dis)
        add("owner1", t["ex"][:1], pool, right, dis)
        none = [p for p in pool if kind[p] not in ("pos_gothic", "pos_unclear")]
        add("none3", t["ex"], none, np.zeros(len(none), bool), np.array([kind[p] in im.NEG_KINDS for p in none]))
    album = im.base_album(U) + [r["path"] for r in rows]
    for t in im.real_trials(U, rows):
        pool = [p for p in album if p not in set(t["ex"])]
        add("full3", t["ex"], pool, np.array([kind.get(p) == "pos_gothic" for p in pool]), np.array([kind.get(p) in im.NEG_KINDS for p in pool]))
    for k, tag in ((None, "dev4"), (1, "dev1")):
        for style, ex, pool, right in dev_searches(U, step=10, k=k, start=1):   # trials the fit (every 5th from 0) never saw
            add(tag + " (other trials)", ex, pool, right, np.zeros(len(pool), bool))
    out = {}
    for tag, (n, r, d, s, z0) in acc.items():
        out[tag] = {"labelled_per_search": n / s, "right": r / max(1, n), "lookalike": d / max(1, n), "searches_with_none": z0 / s}
        print(f"check2 T={T} {tag:52s} labelled {n / s:5.1f} per search, right {r / max(1, n):.2f}, look-alikes {d / max(1, n):.2f}, no label in {z0 / s:.0%}")
    json.dump(out, open(f"results/v2/closeness_check2_T{T}.json", "w"), indent=1)


if __name__ == "__main__":
    U, D = im.load()
    args = [a for a in sys.argv[2:] if a != "--v2"]
    if sys.argv[1] == "fit2":
        fit2(U, D)
    elif sys.argv[1] == "check2":
        check2(U, D, float(args[0]))
    elif sys.argv[1] == "fit":
        fit(U, D)
    else:
        for r in [a for a in sys.argv[2:] if a != "--v2"] or ["z"]:
            check(U, D, r)
