"""Parity of detect_cuda.py (CUDA machine) against the browser path (detect_web/details.html), on photos both detected:
  uv run details_parity.py <cuda.jsonl> [browser.jsonl=cache/detect/details.jsonl]
Per prompt, under the store rule the matcher reads (details_crops.keep; building: pb.post at the page's rule 0.3 / 4%): share of
browser boxes that the CUDA run also keeps at IoU >= 0.9 and >= 0.5, boxes per photo on each side, and for matched boxes the cosine
between the two square-crop fingerprints (shipped dinov2-b, pb.tensor). The browser is the reference.
"""
import json
import sys

import numpy as np

from details_crops import keep, load
from pb import iou, post, region, tensor

cu = load(sys.argv[1])
br = load(sys.argv[2] if len(sys.argv) > 2 else "cache/detect/details.jsonl")
ids = [k for k in cu if k in br]
prompts = list(next(iter(cu.values()))["boxes"])
pairs = []
print(len(ids), "photos in both")
for p in prompts:
    nb = nc = m9 = m5 = 0
    for k in ids:
        a, b = br[k], cu[k]
        if p not in a["boxes"]:
            continue
        rule = (lambda bs, r: post(bs, 0.3, r["W"], r["H"], 0.04, 12)) if p == "building" else (lambda bs, r: keep(bs, r["W"], r["H"]))
        ka, kb = rule(a["boxes"][p], a), rule(b["boxes"][p], b)
        nb += len(ka); nc += len(kb)
        for x in ka:
            best = max([iou(x, y) for y in kb], default=0)
            m9 += best >= 0.9; m5 += best >= 0.5
            if best >= 0.5 and p != "building":
                y = max(kb, key=lambda y: iou(x, y))
                pairs.append((k, p, x, y, best))
    print(f"{p:22s} browser boxes {nb:5d}  cuda boxes {nc:5d}  matched IoU>=0.9 {m9 / max(1, nb):.3f}  IoU>=0.5 {m5 / max(1, nb):.3f}")

import torch
from PIL import Image
from embed import load_model, DEV
fn = load_model("dinov2-b")
cos = []
with torch.no_grad():
    for s in range(0, len(pairs), 64):
        ts = []
        for k, p, x, y, _ in pairs[s:s + 64]:
            im = Image.open(k).convert("RGB")
            for bb in (x, y):
                x0, y0, x1, y1 = region(bb, im.size[0], im.size[1], "square")
                ts.append(tensor(im.crop((x0, y0, max(x1, x0 + 1), max(y1, y0 + 1)))))
        e = fn(torch.stack(ts).to(DEV)).float()
        e = (e / e.norm(dim=-1, keepdim=True)).cpu().numpy()
        cos += list((e[0::2] * e[1::2]).sum(1))
cos = np.array(cos)
iouv = np.array([q[4] for q in pairs])
print(f"crop fingerprints of matched detail boxes: n={len(cos)} median cosine {np.median(cos):.4f}, 5th pct {np.percentile(cos, 5):.4f}, "
      f"share >= 0.98 {np.mean(cos >= 0.98):.3f}; for IoU>=0.9 pairs median {np.median(cos[iouv >= 0.9]):.4f}")
