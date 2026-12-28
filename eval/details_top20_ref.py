"""Top-20 agreement of the page's automatic detail matching with details_eval.py (details_top20.mjs), dev data only.

  uv run details_top20_ref.py build             a 700-photo folder (data/v2/folders/details_t20, hard links) drawn from trial 0 of the
                                                 order-dev dev part (Doric, Ionic and Corinthian full views), every photo with the
                                                 harness's whole, building and detail fingerprints; six example sets from the same
                                                 trials, three where the frozen rule turns the detail weight on and three where it does not
                                                 -> results/v2/details_top20_ref.json
  uv run details_top20_ref.py rank <order.json>  the harness top 20 of every query on the folder in the page's own order (ties of
                                                 rank + 3 x detail rank fall to folder order) -> results/v2/details_top20_harness.json
"""
import gzip
import json
import os
import random
import shutil
import sys

import numpy as np

cmd = sys.argv[1]
arg = sys.argv[2] if len(sys.argv) > 2 else None
sys.argv = sys.argv[:1]
from details_eval import Details, Units, order_paths, auto_on, parse, scorer, PB  # noqa: E402

METHOD = "det,P=capital+window+architectural_detail,fuse=post,auto=1"
QUERIES = [("corinthian", "full", "A"), ("ionic", "full", "C"), ("doric", "close", "C"),     # rule on (dev)
           ("doric", "full", "A"), ("ionic", "full", "A"), ("corinthian", "close", "A")]     # rule off (dev)
FOLDER, REF = "data/v2/folders/details_t20", "results/v2/details_top20_ref.json"
U = Units("square")
D = Details()
od = parse(METHOD)


def stats(ex):
    cap, share = [], []
    for p in ex:
        ks = D.kept(p, od["P"], od["thr"], od["area"], od["max"])
        W, H = D.size[p]
        cap.append(max([float(D.box[i][4]) for i in ks if D.prompt[i] == "capital"], default=0.0))
        share.append(max([float((D.box[i][2] - D.box[i][0]) * (D.box[i][3] - D.box[i][1])) / (W * H) for i in ks], default=0.0))
    return float(np.mean(cap)), float(np.mean(share))


if cmd == "build":
    P = order_paths(U)
    o = json.load(gzip.open("data/v2/orders/trials_dev.json.gz", "rt"))
    full = lambda p: p in U.whole and p in U.pool and p in U.done and p in D.done and p in D.size
    qs = []
    for T, K, sh in QUERIES:
        ex = [P[i] for i in o["orders"][T]["trials"][K][0][sh]]
        cap, share = stats(ex)
        qs.append({"name": f"{T} {K} {sh}", "examples": ex, "cap": cap, "share": share, "on": bool(auto_on(U, D, ex, od))})
    exs = {p for q in qs for p in q["examples"]}
    E = np.stack([U.whole[p] for p in exs])
    cand = sorted({P[i] for T in ("doric", "ionic", "corinthian") for i in o["orders"][T]["trials"]["full"][0]["pool"]})
    cand = [p for p in cand if full(p) and p not in exs and float((E @ U.whole[p]).max()) < 0.99]   # the page drops near-copies of an example
    pool = sorted(random.Random("details-t20").sample(cand, 700))
    if os.path.exists(FOLDER):
        shutil.rmtree(FOLDER)
    os.makedirs(FOLDER)
    names = {}
    for k, p in enumerate(pool):
        n = f"{k:03d}_{os.path.basename(p)}"
        os.link(p, os.path.join(FOLDER, n))
        names[n] = p
    json.dump({"folder": FOLDER, "names": names, "queries": qs, "method": METHOD}, open(REF, "w"), indent=1)
    for q in qs:
        print(f"{q['name']:20s} capital score {q['cap']:.3f}  detail share {q['share']:.3f}  rule {'on' if q['on'] else 'off'}")
    print(len(pool), "photos in", FOLDER)
elif cmd == "rank":
    ref = json.load(open(REF))
    order = json.load(open(arg))                       # the page's folder order, as relative names
    pool = [ref["names"][n] for n in order]
    f, f0 = scorer(U, D, METHOD), scorer(U, D, PB)
    out = {}
    for q in ref["queries"]:
        s = f(q["examples"], pool)
        s0 = f0(q["examples"], pool)
        top = [order[j] for j in np.argsort(-s, kind="stable")[:20]]
        top0 = [order[j] for j in np.argsort(-s0, kind="stable")[:20]]
        out[q["name"]] = {"top20": top, "today20": top0}
        print(f"{q['name']:20s} rule {'on ' if q['on'] else 'off'} harness top 20 shares {len(set(top) & set(top0))}/20 with today's")
    json.dump(out, open("results/v2/details_top20_harness.json", "w"), indent=1)
