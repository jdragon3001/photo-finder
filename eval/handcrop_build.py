"""Hand-cropped example sets and a scan folder for the page's automatic detail rule, dev data only (2026-12-27).

  uv run handcrop_build.py      -> data/v2/handcrop/dev/<cell>/*.jpg (the crops), data/v2/folders/handcrop_dev (hard links, the folder
                                   the page scans) and results/v2/handcrop_dev_ref.json (sets, labels, how each crop was cut)

Question: does the frozen rule (mean best capital score >= 0.5 or mean largest detail share >= 0.3, auto-detail.md) turn on when a
researcher's examples are crops they cut by hand, and do those searches then rank well? The rule was tuned with a hand crop counted as
one detail filling the photo; in the page SAM 3 boxes the detail inside the crop, so its share and capital score were never measured.

Sources, dev only:
- column orders: order-dev photos whose building group is in the dev part (data/v2/orders/split.csv), labelled doric, ionic or
  corinthian by the order readers;
- other details: v2 photos of five dev classes (art_nouveau, romanesque, mughal, queen_anne, hindu_temple). Gothic is a held-out
  class and is never used.
Inside each order or class the building groups are split once (sha1, 30% give crops, 70% go to the folder), so no crop shows a
building that is in the folder.

How a crop is cut: from a SAM 3 box already stored for the source photo (cache/details/crops.npz, score >= 0.3), widened by set
margins, the way a researcher would frame it:
- columns, from a "capital" box b (w x h):  tight = b + 10%;  column = b + 25% sideways, from 15% above b down 8 w (one column, or to
  the photo's edge);  columns = 2-3 capital boxes on one row (centres within half a box height, sizes within 1.6x), their span + 25%,
  down 6 w;  loose = b + 1 w sideways, 1 h above, 1.5 h below (wall and entablature around the capital).
- other details, from a "window" or "architectural detail" box b:  tight = b + 10%;  group = 2-3 such boxes on one row, their span
  + 10%;  loose = b + 1 w and 1 h on every side.
Crops are cut from a 1920 px copy of the source photo fetched from Commons (data/v2/handcrop/src; the stored photos are 960 px, and a
researcher crops from the full photo), with the stored boxes scaled to it. Every crop is clipped to the photo and must be at least
112 px on its short side and at most 3 times as long as it is wide (7 for one column, which is tall by nature). The source box must
cover at most a quarter of the source photo, so every crop is a real crop and not the photo again. One crop per source photo per style; sets of three crops from three
different building groups, and the sets of one cell share no crop.
"""
import csv
import hashlib
import json
import os
import random
import shutil
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict

import numpy as np
from PIL import Image

import wm

ORDERS = ["doric", "ionic", "corinthian"]
CLASSES = ["art_nouveau", "romanesque", "mughal", "queen_anne", "hindu_temple"]
COL_STYLES = ["tight", "column", "columns", "loose"]
DET_STYLES = ["tight", "group", "loose"]
N_SETS, K, MIN_SIDE = 12, 3, 112
CROPS, FOLDER, REF = "data/v2/handcrop/dev", "data/v2/folders/handcrop_dev", "results/v2/handcrop_dev_ref.json"
POOL_N = {"order": 150, "none": 100, "class": 110, "other": 220}

ex_group = lambda g: int(hashlib.sha1(f"handcrop-{g}".encode()).hexdigest()[:4], 16) < 0.3 * 65536
rng = random.Random("handcrop-dev")          # the crops
prng = random.Random("handcrop-dev-pool")    # the folder, apart, so the folder stays the same when the crop rules change

z = np.load("cache/details/crops.npz")
boxes = defaultdict(list)
for p, pr, b in zip(z["pid"].tolist(), z["prompt"].tolist(), z["box"]):
    if b[4] >= 0.3:
        boxes[p].append((pr, [float(v) for v in b]))

split = {r["group"]: r["part"] for r in csv.DictReader(open("data/v2/orders/split.csv"))}
lab = {r["photo_id"]: r["label"] for r in csv.DictReader(open("data/v2/orders/order_labels.csv"))}
orders = [dict(r, label=lab.get(r["photo_id"])) for r in csv.DictReader(open("data/v2/orders/photos.csv"))
          if split.get(r["building_id"]) == "dev" and os.path.exists(r["path"])]
man = [r for r in csv.DictReader(open("data/v2/manifest.csv")) if os.path.exists(r["path"])]
dev_classes = ["armenian", "art_nouveau", "baroque", "beaux_arts", "brutalist", "byzantine_orthodox", "east_asian", "hindu_temple",
               "mughal", "postmodern", "queen_anne", "romanesque", "second_empire", "spanish_mission", "stalinist"]


def clip(c, W, H, aspect=3):
    x0, y0, x1, y1 = max(0, c[0]), max(0, c[1]), min(W, c[2]), min(H, c[3])
    a, b = sorted((x1 - x0, y1 - y0))
    return [round(x0), round(y0), round(x1), round(y1)] if a >= MIN_SIDE and b <= aspect * a else None


def row(bs):
    """2-3 boxes on one row with similar sizes, widest span first, or None."""
    bs = sorted(bs, key=lambda b: b[0])
    best = None
    for i, a in enumerate(bs):
        grp = [a] + [b for b in bs[i + 1:] if abs((b[1] + b[3]) - (a[1] + a[3])) / 2 < 0.5 * (a[3] - a[1])
                     and 1 / 1.6 < (b[2] - b[0]) * (b[3] - b[1]) / ((a[2] - a[0]) * (a[3] - a[1])) < 1.6][:2]
        if len(grp) >= 2 and (best is None or grp[-1][2] - grp[0][0] > best[-1][2] - best[0][0]):
            best = grp
    return best


def cut(style, bs, W, H, col):
    bs = [b for b in bs if (b[2] - b[0]) * (b[3] - b[1]) <= 0.25 * W * H]   # a detail, not most of the photo
    if not bs:
        return None
    b = max(bs, key=lambda b: b[4])
    w, h = b[2] - b[0], b[3] - b[1]
    if style == "tight":
        return clip([b[0] - 0.1 * w, b[1] - 0.1 * h, b[2] + 0.1 * w, b[3] + 0.1 * h], W, H)
    if style == "column":
        return clip([b[0] - 0.25 * w, b[1] - 0.15 * h, b[2] + 0.25 * w, b[1] + 8 * w], W, H, 7)
    if style == "loose":
        return clip([b[0] - w, b[1] - h, b[2] + w, b[3] + (1.5 if col else 1) * h], W, H)
    r = row(bs)
    if not r:
        return None
    x0, x1, y0 = min(a[0] for a in r), max(a[2] for a in r), min(a[1] for a in r)
    w0 = np.mean([a[2] - a[0] for a in r])
    if style == "columns":
        return clip([x0 - 0.25 * w0, y0 - 0.15 * (r[0][3] - r[0][1]), x1 + 0.25 * w0, y0 + 6 * w0], W, H)
    if style == "group":
        y1 = max(a[3] for a in r)
        return clip([x0 - 0.1 * (x1 - x0), y0 - 0.1 * (y1 - y0), x1 + 0.1 * (x1 - x0), y1 + 0.1 * (y1 - y0)], W, H)


SRC = "data/v2/handcrop/src"
url = {r["path"]: r["thumb_url"] for fn in ("data/v2/photos.csv", "data/v2/orders/photos.csv") for r in csv.DictReader(open(fn))}


def fetch(p):
    """The 1920 px copy of photo p (the stored 960 px photo when Commons has no larger one)."""
    q = os.path.join(SRC, p.replace("/", "__"))
    if not os.path.exists(q):
        try:
            r = wm.get(url[p].replace("/960px-", "/1920px-"), timeout=60, retries=4)
            ok = r.status_code == 200 and len(r.content) > 1000
        except Exception:
            ok = False
        if ok:
            open(q, "wb").write(r.content)
        else:
            shutil.copyfile(p, q)
    return q


def hires(cands):
    os.makedirs(SRC, exist_ok=True)
    with ThreadPoolExecutor(4) as ex:
        qs = list(ex.map(fetch, [p for _, p, _ in cands]))
    out = []
    for (g, p, bs), q in zip(cands, qs):
        s = Image.open(q).size[0] / Image.open(p).size[0]
        out.append((g, q, [[v * s for v in b[:4]] + [b[4]] for b in bs], p))
    return out


def make_sets(cell, cands, styles, col):
    """cands: [(group, path, [boxes])] from example groups. Returns {style: [sets]} with crops written to disk."""
    out = {}
    for st in styles:
        by_g = defaultdict(list)
        for g, q, bs, p in cands:
            W, H = Image.open(q).size
            c = cut(st, bs, W, H, col)
            if c:
                by_g[g].append((p, c, q))
        groups = sorted(by_g)
        rng.shuffle(groups)
        for g in groups:
            rng.shuffle(by_g[g])
        sets, used = [], set()
        # round robin over groups so every set holds three different buildings and no crop repeats
        while len(sets) < N_SETS:
            avail = [g for g in groups if any(pc[0] not in used for pc in by_g[g])]
            if len(avail) < K:
                break
            avail.sort(key=lambda g: sum(1 for pc in by_g[g] if pc[0] in used))
            pick = avail[:K]
            s = []
            for g in pick:
                p, c, q = next(pc for pc in by_g[g] if pc[0] not in used)
                used.add(p)
                d = os.path.join(CROPS, f"{cell}_{st}")
                os.makedirs(d, exist_ok=True)
                fn = os.path.join(d, f"{len(sets):02d}_{len(s)}_{os.path.basename(p)}")
                Image.open(q).convert("RGB").crop(c).save(fn, quality=95)
                s.append({"crop": fn, "source": p, "group": g, "box_1920": c})
            sets.append(s)
            groups = groups[K:] + groups[:K]
        out[st] = sets
    return out


if os.path.exists(CROPS):
    shutil.rmtree(CROPS)
cells, pool, labels = {}, [], {}
for T in ORDERS:
    rows = [r for r in orders if r["label"] == T]
    exs = [(r["building_id"], r["path"], [b for pr, b in boxes[r["path"]] if pr == "capital"]) for r in rows if ex_group(r["building_id"])]
    exs = hires([e for e in exs if e[2]])
    cells[T] = make_sets(T, exs, COL_STYLES, True)
    pr_ = [r["path"] for r in rows if not ex_group(r["building_id"])]
    for p in prng.sample(sorted(pr_), min(POOL_N["order"], len(pr_))):
        pool.append(p); labels[p] = [T]
nn = sorted(r["path"] for r in orders if r["label"] == "none")
for p in prng.sample(nn, POOL_N["none"]):
    pool.append(p); labels[p] = ["none"]
for C in CLASSES:
    rows = [r for r in man if C in r["styles"].split("|")]
    exs = [(r["building_id"], r["path"], [b for pr, b in boxes[r["path"]] if pr in ("window", "architectural_detail") and b[4] >= 0.5])
           for r in rows if ex_group(r["building_id"])]
    exs = hires([e for e in exs if e[2]])
    cells[C] = make_sets(C, exs, DET_STYLES, False)
    pr_ = sorted(r["path"] for r in rows if not ex_group(r["building_id"]))
    for p in prng.sample(pr_, min(POOL_N["class"], len(pr_))):
        if p not in labels:
            pool.append(p); labels[p] = [C]
others = sorted({r["path"] for r in man if r["path"] not in labels and any(s in dev_classes for s in r["styles"].split("|"))
                 and not any(s in CLASSES for s in r["styles"].split("|"))})
sty = {r["path"]: r["styles"].split("|") for r in man}
for p in prng.sample(others, POOL_N["other"]):
    pool.append(p); labels[p] = sty[p]
for p in pool:   # v2 labels for every pool photo that is also a v2 photo
    if p in sty:
        labels[p] = sorted(set(labels[p]) | set(sty[p]))

if os.path.exists(FOLDER):
    shutil.rmtree(FOLDER)
os.makedirs(FOLDER)
names = {}
for k, p in enumerate(sorted(set(pool))):
    n = f"{k:04d}_{os.path.basename(p)}"
    os.link(p, os.path.join(FOLDER, n))
    names[n] = {"path": p, "labels": labels[p]}
sets = []
for cell, d in cells.items():
    for st, ss in d.items():
        for i, s in enumerate(ss):
            sets.append({"name": f"{cell} {st} {i:02d}", "cell": cell, "style": st, "examples": s})
json.dump({"folder": FOLDER, "names": names, "sets": sets}, open(REF, "w"), indent=1)
print(len(names), "photos in", FOLDER)
for cell, d in cells.items():
    print(cell, {st: len(ss) for st, ss in d.items()})
print(len(sets), "sets,", len({e["crop"] for s in sets for e in s["examples"]}), "crops")
