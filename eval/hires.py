"""Dev exploration: DINOv2 at a larger input size. Saved to cache/hires_<model>_<size>.npz (CLS, same pooling as the shipped model)."""
import sys, numpy as np, torch
import embed
from common import *
model, size = sys.argv[1], int(sys.argv[2])
spec = dict(embed.SPECS[model]); spec["size"] = size
import copy
from PIL import Image
short = round(size * 256 / 224)
def prep(path):
    im = Image.open(path).convert("RGB"); w, h = im.size; sc = short / min(w, h)
    nw, nh = max(short, round(w*sc)), max(short, round(h*sc)); im = im.resize((nw, nh), Image.BICUBIC)
    l, t = (nw-size)//2, (nh-size)//2; im = im.crop((l, t, l+size, t+size))
    a = (np.asarray(im, dtype=np.float32)/255 - np.array(spec["mean"], dtype=np.float32)) / np.array(spec["std"], dtype=np.float32)
    return torch.from_numpy(a.transpose(2,0,1))
from transformers import AutoModel
m = AutoModel.from_pretrained(spec["repo"]).eval().to(embed.DEV)
M = load_manifest(); paths = [r["path"] for r in M]; out = []
from concurrent.futures import ThreadPoolExecutor
with torch.no_grad(), ThreadPoolExecutor(8) as ex:
    for i in range(0, len(paths), 32):
        x = torch.stack(list(ex.map(prep, paths[i:i+32]))).to(embed.DEV)
        e = m(pixel_values=x).pooler_output.float(); out.append((e/e.norm(dim=-1,keepdim=True)).cpu().numpy())
        if (i//32) % 40 == 0: print(i, flush=True)
np.savez(f"cache/hires_{model}_{size}.npz", cls12=np.concatenate(out))
