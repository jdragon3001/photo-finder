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

_orig_scores, _orig_emb = run.scores_for, run.emb


def scores_for(method, Q, X):
    """c- prefix: centre on the folder's own mean first (label-free: the user's folder is known at search time)."""
    if method.startswith("c-"):
        mu = X.mean(0)
        Q, X = run.normalize(Q - mu), run.normalize(X - mu)
        method = method[2:]
    if X.ndim == 3:  # regional descriptors (n, 15, d): 0 CLS, 1 mean, 2-5 2x2 grid, 6-14 3x3 grid
        G = run.normalize(X[:, 0].astype(np.float32))
        base = G @ run.normalize(Q[:, 0].mean(0))
        if method == "glob":
            return base
        qr = Q[:, 2:].reshape(-1, Q.shape[-1]).astype(np.float32)   # every query region
        xr = X[:, 1:].astype(np.float32)                             # every photo region (incl. whole-photo mean)
        S = np.einsum("qd,nrd->nqr", qr, xr).max(2).mean(1)          # chamfer: each query region's best match in the photo
        w = float(method.split("_")[1]) if "_" in method else 0.5
        sc = (1 - w) * base + w * S
        if method.startswith("regdiff"):
            return run.diffuse(G, sc)
        return sc
    if method.startswith(("wh", "whdiff", "whb")):  # folder-whitened (LDA against the user's own folder; label-free)
        tag = "whdiff" if method.startswith("whdiff") else "whb" if method.startswith("whb") else "wh"
        lam = float(method[len(tag):])
        mu = X.mean(0)
        Cv = np.cov((X - mu).T)
        Cv += lam * np.trace(Cv) / Cv.shape[0] * np.eye(Cv.shape[0])
        w = np.linalg.solve(Cv, run.normalize(Q.mean(0)) - mu)
        s = (X - mu) @ w
        if tag == "whb":
            p = X @ run.normalize(Q.mean(0))
            s = (s - s.mean()) / (s.std() + 1e-9) + (p - p.mean()) / (p.std() + 1e-9)
        return run.diffuse(X, s / (np.abs(s).max() + 1e-9)) if tag == "whdiff" else s
    if method.startswith("diff"):  # diff<k>_<top>_<power>
        k, top, power = map(int, method[4:].split("_"))
        return run.diffuse(X, X @ run.normalize(Q.mean(0)), top=top, k=k, power=power)
    return _orig_scores(method, Q, X)


def emb(model):
    if model.startswith("R-"):
        if model not in run._E:
            z = np.load(f"cache/regions_{model[2:]}.npz")
            pos = {k: i for i, k in enumerate(z["ids"].tolist())}
            M = run.manifest()
            run._E[model] = z["reg"][[pos[r["rid"]] for r in M]]
        return run._E[model]
    """a&b: concatenation of each model's normalised embedding, renormalised (an ensemble)."""
    if "&" in model:
        if model not in run._E:
            run._E[model] = run.normalize(np.concatenate([_orig_emb(m) for m in model.split("&")], 1))
        return run._E[model]
    return _orig_emb(model)


run.scores_for, run.emb = scores_for, emb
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
