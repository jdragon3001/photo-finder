"""Regional descriptors: CLS, mean of patches, and the means of a 2x2 and 3x3 grid of patch tokens (15 vectors per photo).

  uv run v3_regions.py embed <hf-dino model>     -> cache/regions_<model>.npz (ids, reg: n x 15 x d float16), labelled photos + COCO
Matching by regions lets a close-up of one column find buildings that carry such columns somewhere in the frame.
"""
import csv
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import torch

import embed


def regions(tok, g):
    n = int(round(tok.shape[1] ** 0.5))
    t = tok.reshape(tok.shape[0], n, n, -1)
    out = []
    for gi in range(g):
        for gj in range(g):
            out.append(t[:, gi * n // g:(gi + 1) * n // g, gj * n // g:(gj + 1) * n // g].mean((1, 2)))
    return out


@torch.no_grad()
def run_embed(name):
    path_of = {r["photo_id"] + "|" + r["building_id"]: r["path"] for r in csv.DictReader(open("data/v2/photos.csv"))}
    for c in json.load(open("data/raw/coco_files.json")):
        path_of[c["photo_id"] + "|"] = c["path"]
    want = set()
    for f in ("data/v2/labels.csv",):
        want |= {r["photo_id"] for r in csv.DictReader(open(f))}
    ids = sorted(k for k in path_of if k.endswith("|") or k.split("|")[0] in want)
    spec = embed.SPECS[name]
    from transformers import AutoModel
    m = AutoModel.from_pretrained(spec["repo"]).eval().to(embed.DEV)
    nreg = getattr(m.config, "num_register_tokens", 0)
    out = []
    with ThreadPoolExecutor(8) as ex:
        for i in range(0, len(ids), 64):
            x = torch.stack(list(ex.map(lambda k: embed.preprocess(path_of[k], spec), ids[i:i + 64]))).to(embed.DEV)
            h = m(pixel_values=x).last_hidden_state
            cls, tok = h[:, 0], h[:, 1 + nreg:]
            v = torch.stack([cls, tok.mean(1)] + regions(tok, 2) + regions(tok, 3), 1).float()
            v = torch.nn.functional.normalize(v, dim=-1)
            out.append(v.cpu().numpy().astype(np.float16))
            if (i // 64) % 50 == 0:
                print(name, i, len(ids), flush=True)
    np.savez(f"cache/regions_{name}.npz", ids=np.array(ids), reg=np.concatenate(out))


if __name__ == "__main__":
    run_embed(sys.argv[2])
