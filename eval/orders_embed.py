"""Patch-grid descriptors for the order-dev probe (capitals brief). dinov2-b, the shipped weights.

  uv run orders_embed.py <set> <grid> [size]
     set  = orders  : every photo in data/v2/orders/photos.csv
            dev     : every photo in data/v2/manifest.csv (the dev trials draw their pools from it) + COCO everyday
     grid = side of the pooled patch grid (8 -> 64 vectors, 16 -> 256)
     size = input side in px (448 default; 896 = the same 512-short-side crop seen at twice the pixels)
  -> cache/patch_<set>_g<grid>_s<size>.npz  (ids = photo_id|building_id, cls: n x d, grid: n x grid^2 x d, float16; cls L2-normalised, grid raw means so coarser grids pool exactly; reg: n x 15 x d, the shipped regional vectors of v3_regions.py)
Same preprocessing as embed.SPECS["dinov2-b-448"] (short side to size*8/7, centre square crop).
"""
import csv
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import torch
from PIL import Image

import embed
from v3_regions import regions


def prep(path, s):
    spec = dict(embed.SPECS["dinov2-b-448"])
    if s == 448:
        return embed.preprocess(path, spec)
    im = Image.open(path).convert("RGB")
    short = round(s * 512 / 448)
    w, h = im.size
    sc = short / min(w, h)
    nw, nh = max(short, round(w * sc)), max(short, round(h * sc))
    im = im.resize((nw, nh), Image.BICUBIC)
    l, t = (nw - s) // 2, (nh - s) // 2
    a = (np.asarray(im.crop((l, t, l + s, t + s)), dtype=np.float32) / 255.0 - np.array(spec["mean"], np.float32)) / np.array(spec["std"], np.float32)
    return torch.from_numpy(a.transpose(2, 0, 1))


@torch.no_grad()
def main(which, g, s):
    if which == "orders":
        items = [(r["photo_id"] + "|" + r["building_id"], r["path"]) for r in csv.DictReader(open("data/v2/orders/photos.csv"))]
    else:
        items = [(r["photo_id"] + "|" + r["building_id"], r["path"]) for r in csv.DictReader(open("data/v2/manifest.csv"))]
    from transformers import AutoModel
    m = AutoModel.from_pretrained("facebook/dinov2-base").eval().to(embed.DEV)
    torch.set_num_threads(4)
    cls_out, grid_out, reg_out = [], [], []
    bs = 32 if s <= 448 else 8
    with ThreadPoolExecutor(4) as ex:
        for i in range(0, len(items), bs):
            x = torch.stack(list(ex.map(lambda it: prep(it[1], s), items[i:i + bs]))).to(embed.DEV)
            h = m(pixel_values=x).last_hidden_state
            n = int(round((h.shape[1] - 1) ** 0.5))
            tok = h[:, 1:].reshape(h.shape[0], n, n, -1).permute(0, 3, 1, 2)
            grid = torch.nn.functional.adaptive_avg_pool2d(tok, g).flatten(2).transpose(1, 2)
            t = h[:, 1:]
            reg = torch.stack([h[:, 0], t.mean(1)] + regions(t, 2) + regions(t, 3), 1)
            reg_out.append(torch.nn.functional.normalize(reg, dim=-1).cpu().numpy().astype(np.float16))
            cls_out.append(torch.nn.functional.normalize(h[:, 0], dim=-1).cpu().numpy().astype(np.float16))
            grid_out.append(grid.cpu().numpy().astype(np.float16))
            if (i // bs) % 100 == 0:
                print(which, g, s, i, len(items), flush=True)
    np.savez(f"cache/patch_{which}_g{g}_s{s}.npz", ids=np.array([k for k, _ in items]), cls=np.concatenate(cls_out), grid=np.concatenate(grid_out), reg=np.concatenate(reg_out))
    print("done", len(items))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 448)
