"""Scores of the hand-cropped example sets as the page ranked them (handcrop_page.mjs).

  uv run handcrop_score.py [ref.json] [page.json] [rule]   -> a table per order or class and crop style, and per-crop numbers

A result is right when its labels hold the set's order (column sets) or class (other details). For every set the page recorded its
own rule choice and the top 20 with detail matching off and on, so any on/off rule is scored by picking one of the two.
rule: "page" (default: the page's own choice) or a Python expression over a set's examples ex = [{cap, share, boxes, W, H}], for
example "mean(cap) >= 0.5 or mean(share) >= 0.3".
"""
import json
import os
import sys
from collections import defaultdict

import numpy as np
from PIL import Image

REF = sys.argv[1] if len(sys.argv) > 1 else "results/v2/handcrop_dev_ref.json"
PAGE = sys.argv[2] if len(sys.argv) > 2 else "results/v2/handcrop_dev_page.json"
RULE = sys.argv[3] if len(sys.argv) > 3 else "page"
PASSED = os.environ.get("PASSED")   # data/v2/handcrop/check_dev/passed.json: keep only sets whose three crops all passed the Opus check
ref = json.load(open(REF))
page = json.load(open(PAGE))["sets"]
COLS = {"doric", "ionic", "corinthian"}
ok = json.load(open(PASSED)) if PASSED else None


def rows():
    for s in ref["sets"]:
        r = page.get(s["name"])
        if not r or r.get("failed"):
            continue
        if ok is not None and not all(ok.get(e["crop"]) == "yes" for e in s["examples"]):
            continue
        ex = []
        for e, d in zip(s["examples"], r["examples"]):
            W, H = Image.open(e["crop"]).size
            ex.append(dict(d, W=W, H=H))
        yield s, r, ex


def p20(top, cell):
    return np.mean([cell in ref["names"][n]["labels"] for n in top])


def decide(r, ex):
    if RULE == "page":
        return r["rule"]
    mean = lambda v: float(np.mean(v))
    cap = [e["cap"] for e in ex]
    share = [e["share"] for e in ex]
    return bool(eval(RULE, {"mean": mean, "cap": cap, "share": share, "ex": ex, "np": np, "max": max, "min": min, "len": len}))


tab = defaultdict(lambda: defaultdict(list))
crop = defaultdict(lambda: defaultdict(list))
for s, r, ex in rows():
    on = decide(r, ex)
    k = (s["cell"], s["style"])
    tab[k]["on"].append(on)
    tab[k]["p_off"].append(p20(r["off"], s["cell"]))
    tab[k]["p_on"].append(p20(r["on"], s["cell"]))
    tab[k]["p_rule"].append(p20(r["on"] if on else r["off"], s["cell"]))
    if RULE == "page":
        tab[k]["p_auto"].append(p20(r["auto"], s["cell"]))
    for e in ex:
        crop[k]["cap"].append(e["cap"]); crop[k]["share"].append(e["share"]); crop[k]["nbox"].append(len(e["boxes"]))

print(f"rule: {RULE}")
print(f"{'cell':13s} {'style':8s} {'sets':>4s} {'on':>5s} | {'off':>5s} {'on':>5s} {'rule':>5s} | crops: {'cap>=.5':>7s} {'share>=.3':>9s} "
      f"{'cap med':>7s} {'share med':>9s} {'boxes':>5s}")
agg = defaultdict(lambda: defaultdict(list))
for k in sorted(tab, key=lambda k: (k[0] not in COLS, k)):
    t, c = tab[k], crop[k]
    grp = "columns" if k[0] in COLS else "other details"
    for x in ("on", "p_off", "p_on", "p_rule"):
        agg[grp][x] += t[x]
    for x in ("cap", "share"):
        agg[grp][x] += c[x]
    print(f"{k[0]:13s} {k[1]:8s} {len(t['on']):4d} {np.mean(t['on']):5.2f} | {np.mean(t['p_off']):5.3f} {np.mean(t['p_on']):5.3f} "
          f"{np.mean(t['p_rule']):5.3f} | {np.mean(np.array(c['cap']) >= 0.5):7.2f} {np.mean(np.array(c['share']) >= 0.3):9.2f} "
          f"{np.median(c['cap']):7.2f} {np.median(c['share']):9.2f} {np.mean(c['nbox']):5.1f}"
          + (f"  (page's own top 20: {np.mean(t['p_auto']):.3f})" if RULE == "page" and abs(np.mean(t['p_auto']) - np.mean(t['p_rule'])) > 1e-9 else ""))
for g, t in agg.items():
    print(f"{g:22s} {len(t['on']):4d} {np.mean(t['on']):5.2f} | {np.mean(t['p_off']):5.3f} {np.mean(t['p_on']):5.3f} {np.mean(t['p_rule']):5.3f} | "
          f"{np.mean(np.array(t['cap']) >= 0.5):7.2f} {np.mean(np.array(t['share']) >= 0.3):9.2f}")
