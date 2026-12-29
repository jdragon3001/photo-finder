"""Which building in a dev city photo is the one a researcher would pick for a style (eval of choosing a building in an example photo).

  uv run pick_oracle.py <outline.jsonl> <out.json>

The pick must not come from the model being tested (DINOv2), or "picking" would be graded by its own judgement. So a different model,
SigLIP 2 so400m (zero-shot, the taxonomy's own class names as text), reads every building box the page found (the same square crop as the
page) and scores it against all 30 style names. For each photo and each style both wide-set readers agreed on, the pick is the box with the
highest score for that style; it is accepted only when that style is also the crop's own first or second choice among the 30, so the
pick looks like the style to a second model, not only "least unlike it". Accepted picks are checked by eye on a sample (pick_sheet).
"""
import json
import re
import sys

import numpy as np
import torch
from PIL import Image

from pb import region

TAX = "data/v2/taxonomy.md"


def styles():
    out = {}
    for l in open(TAX):
        m = re.match(r"^### (\w+) — (.+)$", l.strip())
        if m:
            out[m.group(1)] = m.group(2)
    return out


@torch.no_grad()
def main(src, dst):
    import csv
    from transformers import AutoModel, AutoProcessor
    repo = "google/siglip2-so400m-patch14-384"
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    model = AutoModel.from_pretrained(repo).eval().to(dev)
    proc = AutoProcessor.from_pretrained(repo)
    S = styles()
    names = list(S)
    t = proc(text=[f"a photo of {S[n]}" for n in names], padding="max_length", max_length=64, return_tensors="pt").to(dev)
    tf = model.get_text_features(**t)
    tf = (tf / tf.norm(dim=-1, keepdim=True)).float()
    rows = {r["path"]: r for r in csv.DictReader(open("data/v2/wide/photos.csv"))}
    lab = {r["photo_id"]: r for r in csv.DictReader(open("data/v2/wide/labels.csv"))}
    out = {}
    for line in open(src):
        r = json.loads(line)
        if r.get("failed") or not r["boxes"]:
            continue
        p, W, H = r["id"], r["W"], r["H"]
        im = Image.open(p).convert("RGB")
        if im.size != (W, H):
            im = im.resize((W, H))
        crops = [im.crop(region(b, W, H, "square")) for b in r["boxes"]]
        x = proc(images=crops, return_tensors="pt").to(dev)
        f = model.get_image_features(**x)
        f = (f / f.norm(dim=-1, keepdim=True)).float()
        sim = (f @ tf.T).cpu().numpy()                     # boxes x styles
        agreed = [s for s in lab[rows[p]["photo_id"]]["agreed"].split("|") if s]
        rec = {}
        for s in agreed:
            j = names.index(s)
            k = int(np.argmax(sim[:, j]))
            rank = int((sim[k] > sim[k, j]).sum()) + 1
            rec[s] = {"pick": k, "rank": rank, "ok": rank <= 2, "sim": [round(float(v), 4) for v in sim[:, j]]}
        out[p] = rec
    json.dump(out, open(dst, "w"), indent=0)
    n = sum(len(v) for v in out.values())
    ok = sum(x["ok"] for v in out.values() for x in v.values())
    print(f"{len(out)} photos, {n} photo-style pairs, {ok} accepted picks")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
