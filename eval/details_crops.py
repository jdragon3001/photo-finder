"""Detail crops (2026-12-26): SAM 3 detail boxes (cache/detect/<file>.jsonl from detect_details.mjs, one vision pass, one detector run
per prompt) -> one shipped-model fingerprint (dinov2-b, 224 px) per kept detail box.

  uv run details_crops.py <file.jsonl> [<out.npz>] [pad]   -> cache/details/crops.npz (only photos not yet in it); pad > 1 grows each
                                                             box around its centre by that factor before the square crop
  uv run details_crops.py addpool <file.jsonl>        append the "building" boxes of photos missing from cache/detect/pool.jsonl to it

Store rule per prompt (loose; the matcher's own cut is chosen on dev data): score >= 0.2, pb.post (NMS 0.5, drop a box holding two or
more kept boxes) with area >= 0.1% of the photo, both sides >= 16 px, at most 8 boxes per prompt. Each kept box is grown to a square
around its centre (clipped to the photo), exactly as pb.region "square", and goes through the shipped preprocessing (pb.tensor).
"""
import json
import sys
from pathlib import Path

import numpy as np

from pb import post, region, tensor

OUT = Path("cache/details")
STORE_SCORE, STORE_AREA, STORE_MAX, MIN_SIDE = 0.2, 0.001, 8, 16


def keep(boxes, W, H):
    return [b for b in post(boxes, STORE_SCORE, W, H, STORE_AREA, STORE_MAX) if b[2] - b[0] >= MIN_SIDE and b[3] - b[1] >= MIN_SIDE]


def load(fn):
    out = {}
    for l in open(fn):
        r = json.loads(l)
        if "boxes" in r:
            out[r["id"]] = r
    return out


def crops(fn, dst, pad=1.0):
    import torch
    from concurrent.futures import ThreadPoolExecutor
    from PIL import Image
    from embed import load_model, DEV
    f = Path(dst)
    have = dict(np.load(f)) if f.exists() else {"pid": np.zeros(0, "U200"), "prompt": np.zeros(0, "U40"), "box": np.zeros((0, 5), np.float32),
                                                "emb": np.zeros((0, 768), np.float16), "done": np.zeros(0, "U200")}
    done = set(have["done"].tolist())
    todo = [r for k, r in load(fn).items() if k not in done]
    print(len(todo), "photos to fingerprint", flush=True)
    if not todo:
        return
    fn_ = load_model("dinov2-b")

    def prep(r):
        im = Image.open(r["id"]).convert("RGB")
        sx, sy = im.size[0] / r["W"], im.size[1] / r["H"]   # boxes are in the pixels the browser decoded
        W, H = im.size
        items = []
        for p, bs in r["boxes"].items():
            if p == "building":
                continue
            for b in keep(bs, r["W"], r["H"]):
                b = [b[0] * sx, b[1] * sy, b[2] * sx, b[3] * sy, b[4]]
                cx, cy, hw, hh = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2, (b[2] - b[0]) * pad / 2, (b[3] - b[1]) * pad / 2
                x0, y0, x1, y1 = region([cx - hw, cy - hh, cx + hw, cy + hh, b[4]], W, H, "square")
                items.append((p, b, tensor(im.crop((x0, y0, max(x1, x0 + 1), max(y1, y0 + 1))))))
        return r["id"], items
    P, PR, B, E = [], [], [], []
    with ThreadPoolExecutor(6) as ex, torch.no_grad():
        for n0 in range(0, len(todo), 32):
            got = list(ex.map(prep, todo[n0:n0 + 32]))
            ts = [t for _, it in got for _, _, t in it]
            embs = []
            for k in range(0, len(ts), 64):
                e = fn_(torch.stack(ts[k:k + 64]).to(DEV)).float()
                embs.append((e / e.norm(dim=-1, keepdim=True)).cpu().numpy())
            embs = np.concatenate(embs) if embs else np.zeros((0, 768), np.float32)
            j = 0
            for pid, it in got:
                for p, b, _ in it:
                    P.append(pid); PR.append(p); B.append(b); E.append(embs[j]); j += 1
            if n0 % 1600 == 0:
                print(f"  {n0}/{len(todo)}", flush=True)
    np.savez(f, pid=np.concatenate([have["pid"], np.array(P, "U200")]), prompt=np.concatenate([have["prompt"], np.array(PR, "U40")]),
             box=np.concatenate([have["box"], np.array(B, np.float32).reshape(-1, 5)]),
             emb=np.concatenate([have["emb"], np.array(E, np.float16).reshape(-1, 768)]),
             done=np.concatenate([have["done"], np.array([r["id"] for r in todo], "U200")]))
    print("added", len(P), "detail crops", flush=True)


def addpool(fn):
    pool = Path("cache/detect/pool.jsonl")
    have = {json.loads(l)["id"] for l in open(pool)}
    n = 0
    with open(pool, "a") as fh:
        for k, r in load(fn).items():
            if k not in have and "building" in r["boxes"]:
                fh.write(json.dumps({"id": k, "W": r["W"], "H": r["H"], "ms": r["msv"] + r["msd"][0], "boxes": r["boxes"]["building"]}) + "\n")
                n += 1
    print("appended", n, "photos to", pool)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1] == "addpool":
        addpool(sys.argv[2])
    else:
        crops(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else OUT / "crops.npz", float(sys.argv[3]) if len(sys.argv) > 3 else 1.0)
