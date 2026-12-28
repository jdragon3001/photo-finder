"""Reference for the page's detail step (details_page.mjs): the 150-photo sample of the browser path (cache/detect/repeat.jsonl, made by
detect_web/details.html), each photo's detail boxes under the harness's two steps (details_crops.keep, then details_eval kept(): score
0.3, area 0.2%, the 4 best per prompt) and one shipped-model fingerprint (dinov2-b, square crop, pb.tensor) per kept box.

  uv run details_page_ref.py      -> data/v2/folders/details150 (hard links) and cache/details/details_page_ref.json
"""
import json
import os
import shutil

os.environ.setdefault("OMP_NUM_THREADS", "6")
import numpy as np
import torch
from PIL import Image

from details_crops import keep
from embed import load_model, DEV
from pb import region, tensor

P = ["capital", "window", "architectural_detail"]
rows = [json.loads(l) for l in open("cache/detect/repeat.jsonl")]
folder = "data/v2/folders/details150"
if os.path.exists(folder):
    shutil.rmtree(folder)
os.makedirs(folder)
names = {}
for r in rows:
    n = os.path.basename(r["id"])
    if n in names.values():
        n = r["id"].split("/")[-2] + "_" + n
    names[r["id"]] = n
    os.link(r["id"], os.path.join(folder, n))
fn = load_model("dinov2-b")
out = {}
with torch.no_grad():
    for r in rows:
        W, H = r["W"], r["H"]
        kept = []
        for k, p in enumerate(P):
            bs = [b for b in keep(r["boxes"][p], W, H) if b[4] >= 0.3 and (b[2] - b[0]) * (b[3] - b[1]) >= 0.002 * W * H]
            kept += [list(b) + [k] for b in sorted(bs, key=lambda b: -b[4])[:4]]
        im = Image.open(r["id"]).convert("RGB")
        assert im.size == (W, H), (r["id"], im.size, W, H)
        embs = []
        if kept:
            ts = []
            for b in kept:
                x0, y0, x1, y1 = region(b, W, H, "square")
                ts.append(tensor(im.crop((x0, y0, max(x1, x0 + 1), max(y1, y0 + 1)))))
            e = fn(torch.stack(ts).to(DEV)).float()
            embs = (e / e.norm(dim=-1, keepdim=True)).cpu().numpy().round(5).tolist()
        out[names[r["id"]]] = {"id": r["id"], "W": W, "H": H, "boxes": kept, "embs": embs}
json.dump({"folder": folder, "photos": out}, open("cache/details/details_page_ref.json", "w"))
nb = sum(len(v["boxes"]) for v in out.values())
print(f"{len(out)} photos, {nb} kept detail boxes ({sum(1 for v in out.values() if v['boxes'])} photos with at least one)")
