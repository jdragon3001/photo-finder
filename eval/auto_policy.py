"""Score an on/off detail rule on the collected dev trials (cache/auto/*_dev.jsonl from auto_detail.py collect), against the bars in
auto-detail.md. A rule is a Python expression over the trial's label-free features (cap_mean, dmax, dsum, cap_frac, nbld, bmax, ...);
when true the trial gets lam 3, otherwise lam 0 (today's ranking).
  uv run auto_policy.py "cap_mean >= 0.5 or dmax >= 0.3" [...]
"""
import json
import sys
from collections import defaultdict

import numpy as np

rows = {s: [json.loads(l) for l in open(f"cache/auto/{s}_dev.jsonl")] for s in ("orders", "dev", "wide", "detq")}


def score(rule):
    out = {}
    for s, rs in rows.items():
        acc, on = defaultdict(list), []
        per_q = defaultdict(list)
        for r in rs:
            o = bool(eval(rule, {}, dict(r["f"])))
            on.append(o)
            m = r["m"]["3" if o else "0"]
            for k, v in m.items():
                acc[k].append(v)
            per_q[r["q"]].append(m["p20"])
        if s == "wide":   # wide: mean over styles, as eval_wide
            byq = defaultdict(lambda: defaultdict(list))
            for r, o in zip(rs, on):
                for k, v in r["m"]["3" if o else "0"].items():
                    byq[r["q"]][k].append(v)
            out[s] = {k: float(np.mean([np.mean(d[k]) for d in byq.values()])) for k in ("p20", "ap", "wh20", "wr100")}
        elif s == "dev":
            out[s] = {"p20": float(np.mean([np.mean(v) for v in per_q.values()]))}
        else:
            out[s] = {"p20": float(np.mean([np.mean(v) for v in per_q.values()]))}
        out[s]["on"] = float(np.mean(on))
    return out


for rule in sys.argv[1:]:
    print(rule)
    for s, d in score(rule).items():
        print(f"  {s:7s} " + "  ".join(f"{k} {v:.4f}" for k, v in d.items()))
