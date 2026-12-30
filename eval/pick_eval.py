"""Choosing a building in an example photo, scored on dev data only (wide set, dev part).

  uv run pick_eval.py <outline.jsonl> <labels.json> [--half A|B|all] [--k 1,3]

Example photos are dev city photos (2+ buildings for both readers) with a style both readers agreed on, where the building of that style
was picked by eye among the buildings the page found (labels.json: {"photo|style": building index, or null when that building was not
found or could not be told}; made on pick_sheet.py sheets before any score was seen). Each example is used as:
  whole    the whole photo (what the page does today)
  largest  the square crop of the photo's largest building (a control: choosing without knowing which building is meant)
  rect     the square crop of the picked building, exactly as the folder's building crops
  gray     the same square with everything outside the building's outline set to the model's mean colour
  blur     the same square with everything outside the outline blurred
The folder is scored as the page scores it (pb,mode=square,area=0.04: each photo's best unit, then diffusion). Pool per style: pb_eval's
wide dev pool for that style (its wide dev photos, up to 30 v2 photos of the style, the random 1,000 v2 photos), minus every wide photo
from the example photos' own place groups (the same square from another angle would be found by any method). Right = the style.
k=1: every example photo alone. k=3: 20 sets of three photos per style, drawn with a fixed seed.
--half splits the place groups in two by a hash of the group name: the fill is chosen on half A, then confirmed once on half B.
"""
import csv
import hashlib
import json
import random
import sys
from collections import defaultdict

import base64
import numpy as np

import pb_eval as P
import score

MODES = ["whole", "largest", "rect", "gray", "blur"]


def half_of(group):
    return "A" if int(hashlib.sha256(group.encode()).hexdigest(), 16) % 2 == 0 else "B"


def main():
    args = [a for a in sys.argv[1:] if a != "--v2"]
    opt = {}
    for k in ("--half", "--k", "--out"):
        if k in args:
            i = args.index(k)
            opt[k] = args[i + 1]
            args = args[:i] + args[i + 2:]
    src, orc = args
    half = opt.get("--half", "all")
    ks = [int(x) for x in opt.get("--k", "1,3").split(",")]
    U = P.Units("square")
    o = P.parse("pb,mode=square,area=0.04")
    f = P.scorer(U, o)
    rows = {r["path"]: r for r in csv.DictReader(open("data/v2/wide/photos.csv"))}
    group = {p: r["group"] for p, r in rows.items()}
    oracle = defaultdict(dict)
    for key, k in json.load(open(orc)).items():
        p, st = key.rsplit("|", 1)
        oracle[p][st] = {"pick": k, "ok": k is not None}
    outl = {}
    for line in open(src):
        r = json.loads(line)
        if not r.get("failed"):
            outl[r["id"]] = r
    # example vectors per mode, registered as extra "photos" in U.whole (they are never in a pool, so they have no building crops)
    def vec(p, mode, pick):
        r = outl[p]
        if mode == "whole":
            return U.whole[p]
        if mode == "largest":
            a = [(b[2] - b[0]) * (b[3] - b[1]) for b in r["boxes"]]
            return np.frombuffer(base64.b64decode(r["embs"]["rect"]), np.float32).reshape(-1, 768)[int(np.argmax(a))]
        return np.frombuffer(base64.b64decode(r["embs"][mode]), np.float32).reshape(-1, 768)[pick]
    T = P.wide_trials(U, "dev")
    res = {}
    for st, v in T.items():
        cands = sorted(p for p, rec in oracle.items() if st in rec and rec[st]["ok"] and p in outl and (half == "all" or half_of(group[p]) == half))
        if not cands:
            continue
        for p in cands:
            for m in MODES:
                U.whole[f"{m}:{p}"] = vec(p, m, oracle[p][st]["pick"])
        sets = {1: [[p] for p in cands]}
        rng = random.Random(f"pick-{st}")
        sets[3] = [rng.sample(cands, 3) for _ in range(20)] if len(cands) >= 3 else []
        right_all = dict(zip(v["pool"], v["right"]))
        for k in ks:
            acc = defaultdict(lambda: defaultdict(list))
            for ex in sets[k]:
                gs = {group[p] for p in ex}
                pool = [q for q in v["pool"] if not (q in group and group[q] in gs)]
                right = np.array([right_all[q] for q in pool], bool)
                for m in MODES:
                    sc = f([f"{m}:{p}" for p in ex], pool)
                    order = np.argsort(-sc, kind="stable")
                    acc[m]["p20"].append(right[order[:20]].mean())
                    acc[m]["ap"].append(score.average_precision(order, right))
            if acc:
                res.setdefault(f"k{k}", {})[st] = {m: {k2: float(np.mean(x)) for k2, x in d.items()} | {"n": len(d["p20"]), "sets": [float(x) for x in d["p20"]]} for m, d in acc.items()}
    out = {"half": half, "res": res}
    for kk, per in res.items():
        print(f"\n{kk} ({half}): {len(per)} styles, {sum(next(iter(d.values()))['n'] for d in per.values())} example sets")
        print(f"  {'style':18s} " + " ".join(f"{m:>13s}" for m in MODES))
        for st, d in sorted(per.items()):
            print(f"  {st:18s} " + " ".join(f"{d[m]['p20']:.3f}/{d[m]['ap']:.3f}" for m in MODES) + f"  n={d['whole']['n']}")
        mean = {m: {x: float(np.mean([d[m][x] for d in per.values()])) for x in ("p20", "ap")} for m in MODES}
        print(f"  {'MEAN p20/ap':18s} " + " ".join(f"{mean[m]['p20']:.3f}/{mean[m]['ap']:.3f}" for m in MODES))
        for m in MODES[1:]:
            better = sum(d[m]["p20"] > d["whole"]["p20"] + 1e-9 for d in per.values()); worse = sum(d[m]["p20"] < d["whole"]["p20"] - 1e-9 for d in per.values())
            print(f"  {m} vs whole: p20 better in {better} styles, worse in {worse}")
        out.setdefault("mean", {})[kk] = mean
    # paired bootstrap over example sets, resampled within each style (styles weighted equally, as the means above): 95% interval
    rng = np.random.default_rng(0)
    for kk, per in res.items():
        for a, b in [("rect", "whole"), ("gray", "whole"), ("blur", "whole"), ("largest", "whole"), ("gray", "rect"), ("blur", "rect")]:
            diffs = [np.array(d[a]["sets"]) - np.array(d[b]["sets"]) for d in per.values()]
            bs = [np.mean([x[rng.integers(0, len(x), len(x))].mean() for x in diffs]) for _ in range(2000)]
            m = np.mean([x.mean() for x in diffs])
            print(f"  {kk} {a} - {b}: {m:+.3f} (95% {np.percentile(bs, 2.5):+.3f} to {np.percentile(bs, 97.5):+.3f})")
            out.setdefault("diff", {})[f"{kk} {a}-{b}"] = [float(m), float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))]
    if "--out" in opt:
        json.dump(out, open(opt["--out"], "w"), indent=1)


if __name__ == "__main__":
    main()
