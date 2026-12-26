"""Per-building matching (2026-12-26): building boxes from SAM 3 (cache/detect/pool.jsonl, made in the browser by detect_pool.mjs),
one shipped-model fingerprint (dinov2-b, 224 px) per building crop, and the photo score = its best building (or the whole photo).

  uv run pb.py crops                 fingerprint every kept box in cache/detect/pool.jsonl -> cache/pb/crops_<mode>.npz (only new photos)
  uv run pb.py whole <list.txt>      whole-photo fingerprints for photos outside the v2 manifest -> cache/pb/whole.npz

Box rule (post): score >= SCORE, class-agnostic NMS at IoU 0.5, drop boxes under MIN_AREA of the photo, drop a box holding two or more
kept boxes, keep the MAX_BOXES best. Crop modes: "crop" = the box itself through the shipped preprocessing (short side 256, centre 224);
"square" = the box grown to a square around its centre (clipped to the photo) first, so a tall tower keeps its top.
"""
import json
import sys
from pathlib import Path

import numpy as np

POOL = Path("cache/detect/pool.jsonl")
OUT = Path("cache/pb")
STORE_SCORE, STORE_AREA, STORE_MAX = 0.2, 0.002, 20   # what is fingerprinted; the matcher's own cut is chosen on dev data


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    i = ix * iy
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i + 1e-9)


def inside(small, big):
    ix = max(0, min(small[2], big[2]) - max(small[0], big[0]))
    iy = max(0, min(small[3], big[3]) - max(small[1], big[1]))
    return ix * iy / ((small[2] - small[0]) * (small[3] - small[1]) + 1e-9)


def post(boxes, thr, W, H, min_area=0.003, max_boxes=12):
    """Same rule as detect.py post(), plus a cap on the number of boxes."""
    bs = sorted([b for b in boxes if b[4] >= thr and (b[2] - b[0]) * (b[3] - b[1]) >= min_area * W * H], key=lambda b: -b[4])
    keep = []
    for b in bs:
        if all(iou(b, k) < 0.5 for k in keep):
            keep.append(b)
    keep = [b for b in keep if sum(inside(o, b) > 0.8 for o in keep if o is not b) < 2]
    return keep[:max_boxes]


def region(b, W, H, mode):
    x0, y0, x1, y1 = b[:4]
    if mode == "square":
        cx, cy, s = (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, y1 - y0)
        x0, x1, y0, y1 = cx - s / 2, cx + s / 2, cy - s / 2, cy + s / 2
        dx = max(0, -x0) - max(0, x1 - W)
        dy = max(0, -y0) - max(0, y1 - H)
        x0, x1, y0, y1 = max(0, x0 + dx), min(W, x1 + dx), max(0, y0 + dy), min(H, y1 + dy)
    return int(round(max(0, x0))), int(round(max(0, y0))), int(round(min(W, x1))), int(round(min(H, y1)))


def load_pool():
    out = {}
    for l in open(POOL):
        r = json.loads(l)
        if "boxes" in r:
            out[r["id"]] = r
    return out


def tensor(im):
    """embed.preprocess for an in-memory image (crop256: short side 256 bicubic, centre crop 224, ImageNet mean/std)."""
    import torch
    from PIL import Image
    from embed import IN_MEAN, IN_STD
    im = im.convert("RGB")
    w, h = im.size
    sc = 256 / min(w, h)
    nw, nh = max(256, round(w * sc)), max(256, round(h * sc))
    im = im.resize((nw, nh), Image.BICUBIC)
    l, t = (nw - 224) // 2, (nh - 224) // 2
    im = im.crop((l, t, l + 224, t + 224))
    a = (np.asarray(im, dtype=np.float32) / 255.0 - np.array(IN_MEAN, np.float32)) / np.array(IN_STD, np.float32)
    return torch.from_numpy(a.transpose(2, 0, 1))


def crops(mode):
    import torch
    from concurrent.futures import ThreadPoolExecutor
    from PIL import Image
    from embed import load_model, DEV
    f = OUT / f"crops_{mode}.npz"
    have = dict(np.load(f)) if f.exists() else {"pid": np.zeros(0, "U200"), "box": np.zeros((0, 5), np.float32), "emb": np.zeros((0, 768), np.float32), "done": np.zeros(0, "U200")}
    done = set(have["done"].tolist())
    pool = load_pool()
    todo = [r for k, r in pool.items() if k not in done and "W" in r]
    print(mode, len(todo), "photos to fingerprint", flush=True)
    if not todo:
        return
    fn = load_model("dinov2-b")

    def prep(r):
        bs = post(r["boxes"], STORE_SCORE, r["W"], r["H"], STORE_AREA, STORE_MAX)
        if not bs:
            return r["id"], [], []
        im = Image.open(r["id"]).convert("RGB")
        if im.size != (r["W"], r["H"]):   # boxes are in the pixels the browser decoded
            sx, sy = im.size[0] / r["W"], im.size[1] / r["H"]
            bs = [[b[0] * sx, b[1] * sy, b[2] * sx, b[3] * sy, b[4]] for b in bs]
        W, H = im.size
        ts = []
        for b in bs:
            x0, y0, x1, y1 = region(b, W, H, mode)
            ts.append(tensor(im.crop((x0, y0, max(x1, x0 + 1), max(y1, y0 + 1)))))
        return r["id"], bs, ts
    P, B, E = [], [], []
    with ThreadPoolExecutor(6) as ex, torch.no_grad():
        for n0 in range(0, len(todo), 64):
            items = list(ex.map(prep, todo[n0:n0 + 64]))
            ts = [t for _, _, tt in items for t in tt]
            if ts:
                embs = []
                for k in range(0, len(ts), 64):
                    e = fn(torch.stack(ts[k:k + 64]).to(DEV)).float()
                    embs.append((e / e.norm(dim=-1, keepdim=True)).cpu().numpy())
                embs = np.concatenate(embs)
            j = 0
            for pid, bs, tt in items:
                for b in bs:
                    P.append(pid); B.append(b); E.append(embs[j]); j += 1
            if n0 % 1280 == 0:
                print(f"  {n0}/{len(todo)}", flush=True)
    np.savez(f, pid=np.concatenate([have["pid"], np.array(P, "U200")]), box=np.concatenate([have["box"], np.array(B, np.float32).reshape(-1, 5)]),
             emb=np.concatenate([have["emb"], np.array(E, np.float32).reshape(-1, 768)]), done=np.concatenate([have["done"], np.array([r["id"] for r in todo], "U200")]))
    print(mode, "added", len(P), "crops", flush=True)


def whole(lst):
    """Kept apart from cache/dinov2-b.npz (the v2 cache the shipped results came from), same model and preprocessing."""
    import embed
    f = OUT / "whole.npz"
    have = dict(zip(*(lambda z: (z["ids"].tolist(), z["emb"]))(np.load(f)))) if f.exists() else {}
    paths = sorted({p.strip() for p in open(lst) if p.strip()} - set(have))
    print(len(paths), "photos to fingerprint", flush=True)
    if paths:
        have.update(zip(paths, embed.embed_paths("dinov2-b", paths)))
        np.savez(f, ids=np.array(list(have), "U200"), emb=np.stack(list(have.values())).astype(np.float32))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[1] == "crops":
        for m in sys.argv[2:] or ["crop", "square"]:
            crops(m)
    elif sys.argv[1] == "whole":
        whole(sys.argv[2])
