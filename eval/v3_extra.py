"""Stress tests beyond C2/C3, reported beside them (they never decide pass). Same trials, same scorer.

  uv run v3_extra.py detail <model[:method]> <split>     examples replaced by close-ups: the centre 50% x 50% of each example
                                                         photo, as when a user uploads a photo of one column or one window
  uv run v3_extra.py family <model[:method]>             broader examples give broader results: 4 examples from 4 buildings
                                                         spread over a family of classes; right = any class of the family
  uv run v3_extra.py monumai <model[:method]> <split>    examples are 4 MonuMAI photos (another source, expert labels) of the
                                                         trial's class, pool unchanged: does a query from outside Commons work?
"""
import csv
import glob
import json
import random
import sys
from collections import defaultdict

import numpy as np
import torch
from PIL import Image

sys.argv.append("--v2")
import embed  # noqa: E402
import run  # noqa: E402
import v3_explore  # noqa: E402,F401  (patches run.emb and run.scores_for: R- regional models, extra methods)
from common import load_trials  # noqa: E402

FAMILIES = {
    "classical_columns": ["doric", "ionic", "corinthian", "temple_front"],
    "islamic_domes": ["ottoman_mosque", "persian_islamic", "mughal", "moorish"],
    "east_asian_roofs": ["east_asian", "japanese"],
    "medieval_church": ["gothic", "romanesque"],
    "domed_church": ["byzantine_orthodox", "armenian"],
    "ornate_european": ["baroque", "beaux_arts", "renaissance"],
    "modern_plain": ["intl_modern", "brutalist"],
}
MONU = {"baroque": "Baroque", "gothic": "Gothic", "moorish": "Hispanic-Muslim", "renaissance": "Renaissance"}


def l2(x):
    return x / (np.linalg.norm(x, axis=-1, keepdims=True) + 1e-12)


class Embedder:
    def __init__(self, model):
        self.regions = model.startswith("R-")
        if self.regions:
            model = model[2:]
            from transformers import AutoModel
            self.hf = AutoModel.from_pretrained(embed.SPECS[model]["repo"]).eval().to(embed.DEV)
            self.nreg = getattr(self.hf.config, "num_register_tokens", 0)
        base, _, proj = model.partition("+")
        self.spec = embed.SPECS[base]
        self.fn = None if self.regions else embed.load_model(base)
        self.proj = np.load(f"results/v2/{proj}.npz") if proj else None

    @torch.no_grad()
    def __call__(self, images):
        out = []
        for i in range(0, len(images), 32):
            xs = []
            for im in images[i:i + 32]:
                p = "/private/tmp/claude-501/s/652431305237/scratchpad/_x.jpg"
                xs.append(self._prep(im))
            x = torch.stack(xs).to(embed.DEV)
            if self.regions:
                import v3_regions
                h = self.hf(pixel_values=x).last_hidden_state
                cls, tok = h[:, 0], h[:, 1 + self.nreg:]
                v = torch.stack([cls, tok.mean(1)] + v3_regions.regions(tok, 2) + v3_regions.regions(tok, 3), 1).float()
                out.append(torch.nn.functional.normalize(v, dim=-1).cpu().numpy())
                continue
            e = self.fn(x).float()
            out.append(torch.nn.functional.normalize(e, dim=-1).cpu().numpy())
        E = np.concatenate(out)
        if self.proj is not None:
            E = l2((E - self.proj["mu"]) @ self.proj["W"])
        return E

    def _prep(self, im):
        im.save(_TMP := "/private/tmp/claude-501/s/652431305237/scratchpad/_prep.png")
        return embed.preprocess(_TMP, self.spec)


def centre(path):
    im = Image.open(path).convert("RGB")
    w, h = im.size
    return im.crop((w // 4, h // 4, w - w // 4, h - h // 4))


def p20(sc, right):
    return float(right[np.argsort(-sc, kind="stable")[:20]].mean())


def detail(cfg, split):
    model, _, method = cfg.partition(":")
    E, M, emb = run.emb(model), run.manifest(), Embedder(model)
    res = {}
    for f in sorted(glob.glob(f"data/v2/splits/{split}/*.json.gz")):
        o = load_trials(f)
        R = defaultdict(list)
        for t in o["trials"][::5]:
            pool, right = np.array(t["pool"]), np.array(t["labels"]) == 1
            for s in "ABC":
                ex = t[s]["examples"]
                Q = emb([centre(M[i]["path"]) for i in ex])
                R[s].append(p20(run.scores_for(method or "proto", Q, E[pool]), right))
                R[s + "_full"].append(p20(run.scores_for(method or "proto", E[np.array(ex)], E[pool]), right))
        res[o["style"]] = {k: float(np.mean(v)) for k, v in R.items()}
        r = res[o["style"]]
        print(f"{o['style']:20s} close-up A {r['A']:.2f} B {r['B']:.2f} C {r['C']:.2f}   full photos A {r['A_full']:.2f} B {r['B_full']:.2f} C {r['C_full']:.2f}", flush=True)
    m = lambda k: np.mean([r[k] for r in res.values()])
    print(f"MEAN close-up {np.mean([m(s) for s in 'ABC']):.3f}  full {np.mean([m(s + '_full') for s in 'ABC']):.3f}")
    return res


def family(cfg, trials=10):
    model, _, method = cfg.partition(":")
    E, M = run.emb(model), run.manifest()
    lab = np.array([r["styles"] for r in M])
    bld = np.array([r["building_id"] for r in M])
    ok = np.array([r["kind"] in ("exterior", "interior", "everyday") for r in M])
    for fam, cls in FAMILIES.items():
        rng = random.Random(f"family-{fam}")
        by = defaultdict(list)
        for i in np.where(np.isin(lab, cls))[0]:
            by[(lab[i], bld[i])].append(i)
        keys = sorted(by)
        vals = []
        for _ in range(trials):
            picks = []
            for c in rng.sample(cls, min(4, len(cls))) if len(cls) >= 4 else [cls[k % len(cls)] for k in range(4)]:
                cand = [k for k in keys if k[0] == c and k[1] not in {bld[p] for p in picks}]
                if cand:
                    picks.append(rng.choice(by[rng.choice(cand)]))
            exb = {bld[p] for p in picks}
            pool = np.where(ok & ~np.isin(bld, list(exb)))[0]
            right = np.isin(lab[pool], cls)
            vals.append(p20(run.scores_for(method or "proto", E[picks], E[pool]), right))
        print(f"{fam:18s} {'+'.join(cls):45s} P@20 {np.mean(vals):.3f}  (pool {len(pool)}, right {right.mean():.1%})", flush=True)


def monumai(cfg, split, root="data/ext/monumai/MonuMAI_dataset"):
    model, _, method = cfg.partition(":")
    E, emb = run.emb(model), Embedder(model)
    for c, d in MONU.items():
        f = f"data/v2/splits/{split}/{c}.json.gz"
        try:
            o = load_trials(f)
        except FileNotFoundError:
            continue
        files = sorted(glob.glob(f"{root}/{d}/*.jpg"))
        Qall = emb([Image.open(p).convert("RGB") for p in files])
        rng = random.Random(f"monumai-{c}")
        vals = []
        for t in o["trials"]:
            pool, right = np.array(t["pool"]), np.array(t["labels"]) == 1
            q = Qall[rng.sample(range(len(files)), 4)]
            vals.append(p20(run.scores_for(method or "proto", q, E[pool]), right))
        print(f"{c:12s} MonuMAI examples -> Commons pool P@20 {np.mean(vals):.3f} over {len(vals)} trials ({len(files)} MonuMAI photos)", flush=True)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if x != "--v2"]
    {"detail": lambda: detail(a[1], a[2]), "family": lambda: family(a[1]), "monumai": lambda: monumai(a[1], a[2])}[a[0]]()
