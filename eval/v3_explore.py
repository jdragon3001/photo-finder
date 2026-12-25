"""Matcher exploration on development classes only (never held-out or fine). Prints mean top-20 precision per shape.

  uv run v3_explore.py <model[:method]> ...      methods: proto (default), protodiff, max, protoknn
Mean is over dev classes that are not thin; shapes A, B, C averaged equally for the headline.
"""
import glob
import json
import sys

import numpy as np

sys.argv.append("--v2")
import run  # noqa: E402
from common import load_trials  # noqa: E402

FILES = sorted(glob.glob("data/v2/splits/dev/*.json.gz"))
IDX = json.load(open("data/v2/splits/index.json"))


def thin(style):
    for v in (IDX.values() if isinstance(IDX, dict) else IDX):
        if isinstance(v, dict) and v.get("style") == style:
            return v.get("thin", False)
    return False


def headline(out):
    rows = {c: v for c, v in out.items()}
    per = {c: np.mean([v["shapes"][s]["p20"]["mean"] for s in "ABC"]) for c, v in rows.items()}
    return np.mean(list(per.values())), per


if __name__ == "__main__":
    for cfg in [a for a in sys.argv[1:] if a != "--v2"]:
        model, _, method = cfg.partition(":")
        out = run.evaluate("dev", model, method or "proto", files=FILES)
        m, per = headline(out)
        shapes = {s: np.mean([v["shapes"][s]["p20"]["mean"] for v in out.values()]) for s in "ABC"}
        print(f"{cfg:32s} mean {m:.3f}  A {shapes['A']:.3f} B {shapes['B']:.3f} C {shapes['C']:.3f}  |  " +
              " ".join(f"{c[:8]}={p:.2f}" for c, p in sorted(per.items())), flush=True)
