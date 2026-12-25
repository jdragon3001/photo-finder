"""Does a learned linear map on frozen embeddings help on styles it never trained on? Development classes only.

  uv run v3_learn.py cv <model> [dim] [epochs] [lam]   3-fold by class over the non-thin dev classes: train on 2/3 of the
                                                       dev classes, score the trials of the other 1/3, report raw vs mapped
  uv run v3_learn.py fit <model> <name> [dim] [epochs] [lam]  train on every dev class -> results/v2/<name>.npz (W, mu)

Training never sees a photo that sits in any scored trial pool (the left-out classes' pools in cv; every held-out and fine pool
in fit), so a better score cannot come from having learned the pool photos themselves. Positives are photos of the same class
from different buildings, so the map learns style, not building identity.
"""
import glob
import json
import sys

import numpy as np
import torch

sys.argv.append("--v2")
import run  # noqa: E402
from common import load_trials  # noqa: E402


def l2(x):
    return x / (np.linalg.norm(x, axis=-1, keepdims=True) + 1e-12)


IDX = json.load(open("data/v2/splits/index.json"))["classes"]
DEV = sorted(c for c, v in IDX.items() if v.get("split") == "dev" and not v.get("thin"))
DEVALL = sorted(c for c, v in IDX.items() if v.get("split") == "dev")


def pools(classes, split):
    s = set()
    for c in classes:
        f = f"data/v2/splits/{split}/{c}.json.gz"
        try:
            for t in load_trials(f)["trials"]:
                s.update(t["pool"])
        except FileNotFoundError:
            pass
    return s


def train(E, M, classes, banned, dim, epochs, lam, temp=0.07, seed=0):
    torch.manual_seed(seed)
    idx = [r["i"] for r in M if r["styles"] in classes and r["i"] not in banned]
    y = torch.tensor([classes.index(M[i]["styles"]) for i in idx])
    b = np.array([M[i]["building_id"] for i in idx])
    _, bid = np.unique(b, return_inverse=True)
    bid = torch.tensor(bid)
    X = torch.tensor(l2(E[idx]), dtype=torch.float32)
    mu = X.mean(0, keepdim=True)
    X = X - mu
    d = X.shape[1]
    dim = dim or d
    W0 = torch.linalg.svd(X, full_matrices=False)[2][:dim].T.contiguous()  # PCA start
    W = torch.nn.Parameter(W0.clone())
    opt = torch.optim.Adam([W], lr=1e-3)
    for _ in range(epochs):
        bt = torch.randperm(len(X))[:1024]
        Z = torch.nn.functional.normalize(X[bt] @ W, dim=1)
        yy, bb = y[bt], bid[bt]
        S = Z @ Z.T / temp
        eye = torch.eye(len(bt), dtype=torch.bool)
        same_b = bb[:, None] == bb[None, :]
        S = S.masked_fill(same_b, -1e9)  # same building is neither positive nor negative
        pos = (yy[:, None] == yy[None, :]) & ~same_b
        logp = S - torch.logsumexp(S, 1, keepdim=True)
        loss = -(logp * pos).sum(1) / pos.sum(1).clamp(min=1)
        loss = loss[pos.any(1)].mean() + lam * ((W - W0) ** 2).sum() / dim
        opt.zero_grad()
        loss.backward()
        opt.step()
    return W.detach().numpy(), mu.numpy()


def score(E, classes, method="proto"):
    R = {s: [] for s in "ABC"}
    for c in classes:
        for t in load_trials(f"data/v2/splits/dev/{c}.json.gz")["trials"]:
            pool, right = np.array(t["pool"]), np.array(t["labels"]) == 1
            X = E[pool]
            for s in "ABC":
                sc = run.scores_for(method, E[np.array(t[s]["examples"])], X)
                R[s].append(right[np.argsort(-sc, kind="stable")[:20]].mean())
    return {s: float(np.mean(v)) for s, v in R.items()}


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if x != "--v2"]
    mode, model = a[0], a[1]
    E = run.emb(model)
    M = run.manifest()
    if mode == "cv":
        dim, ep, lam = (int(a[2]) if len(a) > 2 else 0), (int(a[3]) if len(a) > 3 else 400), (float(a[4]) if len(a) > 4 else 0.1)
        folds = [DEV[k::3] for k in range(3)]
        raw, mp = {s: [] for s in "ABC"}, {s: [] for s in "ABC"}
        for k in range(3):
            test = folds[k]
            trn = [c for c in DEVALL if c not in test]
            W, mu = train(E, M, trn, pools(test, "dev"), dim, ep, lam)
            Em = l2((E - mu) @ W)
            r0, r1 = score(E, test), score(Em, test)
            for s in "ABC":
                raw[s].append(r0[s])
                mp[s].append(r1[s])
        f = lambda d: np.mean([np.mean(v) for v in d.values()])
        print(f"{model} dim {dim} ep {ep} lam {lam}: raw {f(raw):.3f} mapped {f(mp):.3f}  "
              f"(A {np.mean(raw['A']):.3f}->{np.mean(mp['A']):.3f} B {np.mean(raw['B']):.3f}->{np.mean(mp['B']):.3f} "
              f"C {np.mean(raw['C']):.3f}->{np.mean(mp['C']):.3f})", flush=True)
    elif mode == "fit":
        name = a[2]
        dim, ep, lam = (int(a[3]) if len(a) > 3 else 0), (int(a[4]) if len(a) > 4 else 400), (float(a[5]) if len(a) > 5 else 0.1)
        held = sorted(c for c, v in IDX.items() if v.get("split") in ("heldout", "fine"))
        banned = pools([c for c in held if IDX[c]["split"] == "heldout"], "heldout") | pools([c for c in held if IDX[c]["split"] == "fine"], "fine")
        W, mu = train(E, M, DEVALL, banned, dim, ep, lam)
        np.savez(f"results/v2/{name}.npz", W=W, mu=mu)
        print("wrote", name, W.shape)
