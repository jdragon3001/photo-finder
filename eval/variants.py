"""Dev exploration: richer DINOv2 features (patch means, intermediate layers) for the manifest photos. Saved to cache/var_<model>.npz."""
import sys, numpy as np, torch
import embed
from common import *
model = sys.argv[1]
spec = embed.SPECS[model]
from transformers import AutoModel
m = AutoModel.from_pretrained(spec["repo"]).eval().to(embed.DEV)
M = load_manifest()
paths = [r["path"] for r in M]
LAYERS = [4, 6, 8, 10, 12]
feats = {}
from concurrent.futures import ThreadPoolExecutor
def nrm(x): return x / x.norm(dim=-1, keepdim=True)
with torch.no_grad(), ThreadPoolExecutor(8) as ex:
    for i in range(0, len(paths), 64):
        x = torch.stack(list(ex.map(lambda p: embed.preprocess(p, spec), paths[i:i+64]))).to(embed.DEV)
        o = m(pixel_values=x, output_hidden_states=True)
        hs = o.hidden_states  # 0..L
        L = len(hs) - 1
        for l in LAYERS:
            h = hs[min(l, L)] if l < L else o.last_hidden_state
            cls, pm = h[:, 0], h[:, 1:].mean(1)
            gem = h[:, 1:].clamp(min=1e-6).pow(3).mean(1).pow(1/3)
            for nm, v in (("cls", cls), ("pm", pm), ("gem", gem)):
                feats.setdefault(f"{nm}{l}", []).append(nrm(v.float()).cpu().numpy())
        if (i // 64) % 20 == 0: print(i, len(paths), flush=True)
np.savez(f"cache/var_{model}.npz", **{k: np.concatenate(v) for k, v in feats.items()})
