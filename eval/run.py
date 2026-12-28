"""Runner: embeds (cached), builds each query from the examples, ranks the pool, scores, and exits 0 only when the check's pass rule holds.

  uv run run.py --split heldout --model dinov2-s:proto                  C2
  uv run run.py --split fine --model dinov2-s:proto                     C3
  uv run run.py --split heldout --feedback --model dinov2-s:proto       C4
  uv run run.py --split dev --model dinov2-s --method proto --select    model selection (never gates)
  add --v2 for attempt 3 (visual labels: data/v2/manifest.csv, data/v2/splits/, results in results/v2/).
  A model written <model>+<proj> ranks with embeddings mapped by the projection results/v2/<proj>.npz (W, fitted on dev classes only).
"""
import argparse
import glob
import json
import sys
from pathlib import Path

import numpy as np

import embed
import score
from common import *

BAR = 0.90
SHAPES = "ABC"
K = 20
_M = None
_E = {}
V2 = "--v2" in sys.argv
DATA = "data/v2" if V2 else "data"
RES = "results/v2" if V2 else "results"


def manifest():
    global _M
    if _M is None:
        _M = load_manifest(f"{DATA}/manifest.csv")
        for r in _M:
            r["rid"] = r["photo_id"] + "|" + r["building_id"]
    return _M


def emb(model):
    if model.startswith("R-"):  # regional descriptors (n, 15, d) from v3_regions.py: CLS, patch mean, 2x2 and 3x3 grid means
        if model not in _E:
            z = np.load(f"cache/regions_{model[2:]}.npz")
            pos = {k: i for i, k in enumerate(z["ids"].tolist())}
            _E[model] = z["reg"][[pos[r["rid"]] for r in manifest()]].astype(np.float32)
        return _E[model]
    if model not in _E:
        M = manifest()
        base, _, proj = model.partition("+")
        E = embed.embeddings(base, [r["rid"] for r in M], {r["rid"]: r["path"] for r in M})
        if proj:
            z = np.load(f"{RES}/{proj}.npz")
            E = normalize((E - z["mu"]) @ z["W"]) if "mu" in z else normalize(E @ z["W"])
        _E[model] = E
    return _E[model]


def normalize(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)


def diffuse(X, s0, top=500, k=20, power=8, alpha=0.9, iters=10):
    cand = np.argsort(-s0, kind="stable")[:top]
    Xc = X[cand]
    S = Xc @ Xc.T
    np.fill_diagonal(S, -1)
    nn = np.argsort(-S, 1)[:, :k]
    A = np.zeros_like(S)
    rows = np.arange(len(cand))[:, None]
    A[rows, nn] = np.maximum(S[rows, nn], 0) ** power
    A = (A + A.T) / 2
    d = A.sum(1) + 1e-9
    A = A / np.sqrt(d[:, None] * d[None, :])
    y = np.exp((s0[cand] - s0[cand].max()) * 10)
    y /= y.sum()
    f = y.copy()
    for _ in range(iters):
        f = alpha * A @ f + (1 - alpha) * y
    out = np.full(len(X), -1e9)
    out[cand] = f + 1e-3 * s0[cand]
    return out


def scores_for(method, Q, X):
    """Q: (n_examples, d) example embeddings, X: (n_pool, d). Higher is better.
    Regional (3-d) inputs: regdiff_<w>: (1-w) x CLS prototype + w x region chamfer (each example region's best match among the
    photo's regions, averaged), then diffusion over the CLS graph. Chosen on dev classes (results/v2/model-selection.md)."""
    if X.ndim == 3:
        G = normalize(X[:, 0])
        base = G @ normalize(Q[:, 0].mean(0))
        w = float(method.split("_")[1])
        qr = Q[:, 2:].reshape(-1, Q.shape[-1])
        S = np.einsum("qd,nrd->nqr", qr, X[:, 1:]).max(2).mean(1)
        return diffuse(G, (1 - w) * base + w * S)
    if method == "proto":
        return X @ normalize(Q.mean(0))
    if method == "protodiff":  # prototype ranking, then smooth scores over the 500 best photos' neighbour graph (diffusion re-ranking)
        return diffuse(X, X @ normalize(Q.mean(0)))
    if method == "protoqe":  # prototype, then add the top-10 photos of that first ranking to the query (pseudo-relevance feedback)
        q = normalize(Q.mean(0))
        top = np.argsort(-(X @ q), kind="stable")[:10]
        return X @ normalize(Q.sum(0) + X[top].sum(0))
    S = X @ Q.T  # (pool, examples)
    if method == "max":
        return S.max(1)
    if method == "protoknn":
        k = min(2, S.shape[1])
        knn = np.sort(S, axis=1)[:, -k:].mean(1)
        return 0.5 * (X @ normalize(Q.mean(0))) + 0.5 * knn
    raise ValueError(method)


def rank_to_order(s):
    return np.argsort(-s, kind="stable")


def zscore(s):
    m = s > -1e8
    o = np.full_like(s, -1e9, dtype=np.float64)
    o[m] = (s[m] - s[m].mean()) / (s[m].std() + 1e-9)
    return o


def feedback_scores(method, Q, X, marked_idx, marked_right, beta):
    """After the user marks the top 20: half the first ranking (examples only), half a feedback score: the prototype with yes
    marks added and no marks pushed away (Rocchio), plus half of (nearest yes photo minus nearest no photo). Chosen on dev
    classes (eval/v3 feedback probe): ranks 21-40 rose 0.839 -> 0.889 with no class dropping more than 0.028."""
    base = scores_for(method, Q, X)
    if X.ndim == 3:  # feedback works on the CLS vectors
        X, Q = normalize(X[:, 0]), normalize(Q[:, 0])
    yes = X[marked_idx[marked_right]]
    no = X[marked_idx[~marked_right]]
    P = np.concatenate([Q, yes]) if len(yes) else Q
    q = normalize(P.mean(0))
    if len(no):
        q = normalize(q - beta * normalize(no.mean(0)))
    fb = X @ q
    if len(yes):
        fb = fb + 0.5 * (X @ yes.T).max(1)
    if len(no):
        fb = fb - 0.5 * (X @ no.T).max(1)
    zf = zscore(fb)
    zb = np.where(base > -1e8, zscore(base), zf.min() - 1)
    return 0.5 * zf + 0.5 * zb


def evaluate(split, model, method, feedback=False, beta=0.5, files=None):
    M = manifest()
    E = emb(model)
    out = {}
    for f in files or sorted(glob.glob(f"{DATA}/splits/{split}/*.json.gz")):
        o = load_trials(f)
        res = {s: {"p20": [], "p20_len": [], "ap": [], "before": [], "after": []} for s in SHAPES}
        for t in o["trials"]:
            pool = np.array(t["pool"])
            lab = np.array(t["labels"])
            right = lab == 1
            lenient = (lab == 1) | (lab == 2)
            X = E[pool]
            for s in SHAPES:
                Q = E[np.array(t[s]["examples"])]
                sc = scores_for(method, Q, X)
                order = rank_to_order(sc)
                r = res[s]
                r["p20"].append(score.topk_precision(order, right))
                r["p20_len"].append(score.topk_precision(order, lenient))
                r["ap"].append(score.average_precision(order, right))
                if feedback:
                    top = order[:K]
                    marked_right = right[top]
                    sc2 = feedback_scores(method, Q, X, top, marked_right, beta)
                    sc2[top] = -9  # judged photos leave the list
                    order2 = rank_to_order(sc2)
                    r["before"].append(float(right[order[K:2 * K]].mean()))
                    r["after"].append(float(right[order2[:K]].mean()))
        out[o["style"]] = {"split": o["split"] if "split" in o else split, "shapes": {s: {k: score.summarize(v) for k, v in res[s].items() if v} for s in SHAPES}}
    return out


def md_table(name, out, thin):
    lines = [f"# {name}", ""]
    under = [(st, s, v["shapes"][s]["p20"]["mean"]) for st, v in out.items() for s in SHAPES if v["shapes"][s]["p20"]["mean"] < BAR]
    if under:
        names = sorted({u[0] for u in under})
        lines.append(f"**Styles under {BAR:.2f} top-20 precision (strict) in at least one shape: {len(names)} of {len(out)}**: " + ", ".join(names))
    else:
        lines.append(f"Every style meets {BAR:.2f} strict top-20 precision in every shape.")
    if thin:
        lines += ["", "Too thin to score (listed, not scored): " + "; ".join(f"{k} ({v})" for k, v in thin.items())]
    lines += ["", "| style | shape | strict P@20 | 95% interval | lenient P@20 | 95% interval | AP | trials |", "|---|---|---|---|---|---|---|---|"]
    for st, v in sorted(out.items()):
        for s in SHAPES:
            d = v["shapes"][s]
            a, l, ap = d["p20"], d["p20_len"], d["ap"]
            flag = " **below bar**" if a["mean"] < BAR else ""
            lines.append(f"| {st} | {s} | {a['mean']:.3f}{flag} | {a['lo']:.3f}-{a['hi']:.3f} | {l['mean']:.3f} | {l['lo']:.3f}-{l['hi']:.3f} | {ap['mean']:.3f} | {a['n']} |")
    return "\n".join(lines) + "\n"


def md_feedback(out):
    lines = ["# Feedback (C4): precision of ranks 21-40 before vs after the user marks the top 20", "",
             "| style | shape | before | after | change |", "|---|---|---|---|---|"]
    allb, alla, worst = [], [], 0
    for st, v in sorted(out.items()):
        for s in SHAPES:
            d = v["shapes"][s]
            b, a = d["before"]["mean"], d["after"]["mean"]
            allb.append(b); alla.append(a); worst = min(worst, a - b)
            lines.append(f"| {st} | {s} | {b:.3f} | {a:.3f} | {a - b:+.3f} |")
    lines += ["", f"Average before {np.mean(allb):.3f}, after {np.mean(alla):.3f}; largest single drop {worst:+.3f}."]
    return "\n".join(lines) + "\n", float(np.mean(allb)), float(np.mean(alla)), worst


def thin_list(split):
    idx = json.load(open(f"{DATA}/splits/index.json"))
    if V2:
        pool = {k: v for k, v in idx["classes"].items() if v["split"] == split}
    else:
        pool = idx["fine"] if split == "fine" else {k: v for k, v in idx["styles"].items() if v["split"] == split}
    return {k: v.get("thin_reason", "") for k, v in pool.items() if v["thin"]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True, choices=["dev", "heldout", "fine"])
    ap.add_argument("--model", required=True)
    ap.add_argument("--method", default=None)
    ap.add_argument("--feedback", action="store_true")
    ap.add_argument("--beta", type=float, default=0.5)
    ap.add_argument("--select", action="store_true", help="model selection run: write results but never gate")
    ap.add_argument("--tag", default="")
    ap.add_argument("--v2", action="store_true")
    a = ap.parse_args()
    model, method = (a.model.split(":") + [a.method])[:2] if ":" in a.model else (a.model, a.method or "proto")
    out = evaluate(a.split, model, method, feedback=a.feedback, beta=a.beta)
    Path(RES).mkdir(parents=True, exist_ok=True)
    stem = ("feedback" if a.feedback else a.split) if not a.select else f"select-{a.split}-{model}-{method}{a.tag}"
    json.dump({"model": model, "method": method, "split": a.split, "results": out}, open(f"{RES}/{stem}.json", "w"), indent=1)
    if a.feedback:
        text, b, af, worst = md_feedback(out)
        Path(f"{RES}/{stem}.md").write_text(f"Model {model}, method {method}, beta {a.beta}\n\n" + text)
        print(text.splitlines()[-1])
        ok = af > b and worst >= -0.05
        print("PASS" if ok else "FAIL", f"(after {af:.3f} vs before {b:.3f}, worst style drop {worst:+.3f})")
        sys.exit(0 if ok else 1)
    text = md_table(f"{a.split} results: {model} / {method}", out, thin_list(a.split))
    Path(f"{RES}/{stem}.md").write_text(text)
    means = [out[st]["shapes"][s]["p20"]["mean"] for st in out for s in SHAPES]
    print(text.split("\n")[2])
    print(f"mean strict P@20 over {len(out)} styles x 3 shapes: {np.mean(means):.4f}; per-shape:", {s: round(float(np.mean([out[st]['shapes'][s]['p20']['mean'] for st in out])), 4) for s in SHAPES})
    if a.select:
        sys.exit(0)
    ok = all(m >= BAR for m in means)
    print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)
