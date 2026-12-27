"""Top-40 grids for detail matching: what a researcher would see, today's page (per building) vs a detail method.

  uv run details_grid.py <name> <method> <example path>...   -> results/v2/grids/det_<name>_<pb|det>.jpg
Pool: every order-dev photo of the dev part, every wide photo, and every detected v2 photo (detail crops exist for all of them), minus
the examples and their groups. Each tile: rank and labels (order-dev: agreed order and view; v2: style; wide: agreed styles). For the
detail method, the photo's detail crop that matched the query's top-weighted detail best is drawn in yellow.
An example may be "path@x0,y0,x1,y1": a hand crop of that photo (pixels), fingerprinted as the whole query photo.
"""
import csv
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

name, method, exs = sys.argv[1], sys.argv[2], sys.argv[3:]
import details_eval as E  # noqa: E402

U = E.Units("square")
D = E.Details()
rows = list(csv.DictReader(open("data/v2/orders/photos.csv")))
split = {r["group"]: r["part"] for r in csv.DictReader(open("data/v2/orders/split.csv"))}
olab = {r["photo_id"]: r for r in csv.DictReader(open("data/v2/orders/order_labels.csv"))}
opath = {r["path"]: r for r in rows}
wide = {r["path"]: r for r in csv.DictReader(open("data/v2/wide/photos.csv"))}
wl = {r["photo_id"]: r for r in csv.DictReader(open("data/v2/wide/labels.csv"))}
lab = {r["path"]: r["styles"] for r in U.M}

ex = []
for e in exs:
    if "@" in e:
        p, bb = e.split("@")
        x0, y0, x1, y1 = map(int, bb.split(","))
        import torch
        from embed import load_model, DEV
        from pb import tensor
        fn = load_model("dinov2-b")
        with torch.no_grad():
            v = fn(tensor(Image.open(p).convert("RGB").crop((x0, y0, x1, y1)))[None].to(DEV)).float()
        key = ("crop", p, bb)
        U.whole[key] = (v / v.norm()).cpu().numpy()[0]
        ex.append(key)
    else:
        ex.append(e)
ex_paths = [e[1] if isinstance(e, tuple) else e for e in ex]
ex_groups = {opath[p]["building_id"] for p in ex_paths if p in opath}
pool = [r["path"] for r in rows if split[r["building_id"]] == "dev" and r["building_id"] not in ex_groups and r["path"] in D.done]
pool += [p for p in wide if p in D.done] + [p for p in U.path_v2 if p in D.done and p in U.whole]
pool = [p for p in dict.fromkeys(pool) if p not in set(ex_paths) and p in U.whole]
o = E.parse(method)
sc = E.scorer(U, D, method)(ex, pool)
top = np.argsort(-sc, kind="stable")[:40]

# the query's top-weighted unit, to draw which detail of each photo matched it
qvec = None
if o["det"]:
    Q, qo = [], []
    for j, p in enumerate(ex):
        ks = D.kept(p, o["P"], o["thr"], o["area"], o["max"])
        if o["wq"] or not ks:
            Q.append(U.whole[p])
        Q += [D.emb[i] for i in ks]
    Q = np.stack(Q)
font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 15)
T = 240
sheet = Image.new("RGB", (8 * T, 6 * (T + 36)), "white")
d0 = ImageDraw.Draw(sheet)
for k, e in enumerate(ex[:8]):
    if isinstance(e, tuple) and e[0] == "crop":
        im = Image.open(e[1]).convert("RGB").crop(tuple(map(int, e[2].split(","))))
    else:
        im = Image.open(ex_paths[k]).convert("RGB")
    im.thumbnail((T, T)); sheet.paste(im, (k * T, 0))
lam_txt = ""
if o["det"] and o.get("auto"):
    lam_txt = f"; auto weight {o['alam'] if E.auto_on(U, D, ex, o) else 0}"
d0.text((4, T + 4), f"examples ({name}); {method}{lam_txt}; pool {len(pool)} photos", fill="black", font=font)
right_n = 0
for r, j in enumerate(top):
    p = pool[j]
    im = Image.open(p).convert("RGB")
    W, H = im.size
    if o["det"]:
        ks = D.kept(p, o["P"], o["thr"], o["area"], o["max"])
        if ks:
            m = (D.emb[ks] @ Q.T).max(1)
            b = D.box[ks[int(np.argmax(m))]]
            if m.max() > float((U.whole[p] @ Q.T).max()):
                ImageDraw.Draw(im).rectangle([b[0], b[1], b[2], b[3]], outline=(255, 220, 0), width=max(3, W // 150))
    im.thumbnail((T, T))
    x, y = (r % 8) * T, (1 + r // 8) * (T + 36)
    sheet.paste(im, (x, y))
    if p in opath:
        l = olab.get(opath[p]["photo_id"], {})
        txt = f"{l.get('label', '?')} {l.get('view', '')}"
    elif p in wide:
        txt = "WIDE " + (wl.get(wide[p]["photo_id"], {}).get("agreed") or "-")
    else:
        txt = lab.get(p, "?")
    ImageDraw.Draw(sheet).text((x + 3, y + T + 2), f"#{r + 1} {txt}"[:34], fill="black", font=font)
Path("results/v2/grids").mkdir(parents=True, exist_ok=True)
out = f"results/v2/grids/det_{name}_{('auto' if o.get('auto') else 'lam' + str(o['lam']).rstrip('0').rstrip('.')) if o['det'] else 'pb'}.jpg"
sheet.save(out, quality=85)
print(out)
