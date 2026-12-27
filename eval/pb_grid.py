"""Top-40 grids for the per-building matcher: what a researcher would see.

  uv run pb_grid.py <name> <method> <example path>...   -> results/v2/grids/pb_<name>_<method tag>.jpg
Pool: every wide photo (both parts) + the random 1,000 v2-pool photos + every other detected v2 photo. Each tile shows the photo with
the unit that won drawn in yellow (no box = the whole photo won), its rank, and its labels (v2 label, or the wide readers' agreed styles).
"""
import csv
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

name, method, ex = sys.argv[1], sys.argv[2], sys.argv[3:]
import pb_eval as E  # noqa: E402

import os
U = E.Units(E.parse(method).get("mode", "crop"))
SLIVER = os.environ.get("SLIVER")   # an edge-sliver rule (slivers.py) applied to the building boxes, e.g. edge=0.01,w=0.15
if SLIVER:
    import slivers
    U = slivers.Filtered(U, SLIVER)
    U.done = U.U.done
o = E.parse(method)
wide = {r["path"]: r for r in csv.DictReader(open("data/v2/wide/photos.csv"))}
wl = {r["photo_id"]: r for r in csv.DictReader(open("data/v2/wide/labels.csv"))}
lab = {r["path"]: r["styles"] for r in U.M}
pool = sorted((set(wide) | {p for p in U.done if p in U.whole}) - set(ex))
pool = [p for p in pool if p in U.whole]
sc = E.scorer(U, o)(ex, pool)
q = E.normalize(np.stack([U.whole[p] for p in ex]).mean(0))
top = np.argsort(-sc, kind="stable")[:40]
font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 15)
T = 240
sheet = Image.new("RGB", (8 * T, 6 * (T + 36)), "white")
d0 = ImageDraw.Draw(sheet)
for k, p in enumerate(ex[:8]):
    im = Image.open(p).convert("RGB"); im.thumbnail((T, T)); sheet.paste(im, (k * T, 0))
d0.text((4, T + 4), f"examples ({name}); method {method}; pool {len(pool)} photos", fill="black", font=font)
for r, j in enumerate(top):
    p = pool[j]
    im = Image.open(p).convert("RGB")
    W, H = im.size
    d = ImageDraw.Draw(im)
    if o["pb"]:
        ks = U.kept(p, o["thr"], o["area"], o["max"])
        if ks:
            cs = U.cemb[ks] @ q - o["delta"]
            if cs.max() > U.whole[p] @ q:
                b = U.box[ks[int(np.argmax(cs))]]
                rw = U.pool[p]["W"]
                s = W / rw
                d.rectangle([b[0] * s, b[1] * s, b[2] * s, b[3] * s], outline=(255, 220, 0), width=max(3, W // 150))
    im.thumbnail((T, T))
    x, y = (r % 8) * T, (1 + r // 8) * (T + 36)
    sheet.paste(im, (x, y))
    if p in wide:
        l = wl.get(wide[p]["photo_id"], {})
        txt = "WIDE " + (l.get("agreed") or "-")
    else:
        txt = lab.get(p, "?")
    ImageDraw.Draw(sheet).text((x + 3, y + T + 2), f"#{r + 1} {txt}"[:34], fill="black", font=font)
Path("results/v2/grids").mkdir(parents=True, exist_ok=True)
out = f"results/v2/grids/pb_{name}_{'today' if method == 'today' else 'pb'}{'_sliver' if SLIVER else ''}.jpg"
sheet.save(out, quality=85)
print(out)
