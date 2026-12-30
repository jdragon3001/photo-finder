"""Is the "what matched" box on a real building or architectural detail? (display only). Dev data and the realistic album only.

  uv run match_box.py collect    the box the page would draw on each top-20 result of dev test searches and realistic-album searches
                                 -> cache/match/boxes.json
  uv run match_box.py sheets     a random sample of distinct boxes, split in two halves (rules / check), drawn on contact sheets for
                                 labelling by eye -> cache/match/sheets/*.jpg and cache/match/sample.json
  uv run match_box.py sheets street   the same for the boxes match_film.mjs recorded on the street-level folder (cache/match/sample_street.json)
  uv run match_box.py score [sample labels]   precision of the box as drawn today and with each candidate rule on each half (rule
                                 chosen on the "rules" half, judged on the "check" half). Labels by a blind reader: results/v2/match_box_labels.csv
                                 (dev and realistic album) and match_box_labels_street.csv (street-level folder); summary in results/v2/match_box.json

The page draws a box when the winning unit is a building crop (the crop beat the whole photo) or, with detail matching on, a detail
crop that most of the examples' weight picked; otherwise "Matched on the whole photo" and no box (app.js matchOf).
"""
import csv
import glob
import json
import os
import random
import sys

import numpy as np

import improve as im
from common import load_trials

OUT = "cache/match"
TEST_T = range(5, 50, 10)


def collect():
    U, D = im.load()
    f = im.scorer(U, D, "page")
    det = im.de.parse("det,P=capital+window+architectural_detail,fuse=post,auto=1")
    out = []

    def add(src, ex, pool):
        info = {}
        r = f(ex, pool, info)
        E = np.stack([U.whole[p] for p in ex]).astype(np.float32)
        q = im.normalize(E.mean(0))
        for rank, j in enumerate(np.argsort(-r, kind="stable")[:20]):
            p = pool[j]
            meta = U.pool.get(p)
            if not meta or p not in U.done:
                continue
            W, H = meta["W"], meta["H"]
            whole = float(U.whole[p] @ q)
            rec = {"src": src, "rank": rank, "path": p, "W": W, "H": H, "whole": whole}
            if "detail" in info:   # app.js matchOf: the unit most of the examples' weight picked
                Q, w = info["detail"]
                ks = D.kept(p, det["P"], det["thr"], det["area"], det["max"])
                units = np.stack([U.whole[p]] + [D.emb[i] for i in ks]).astype(np.float32)
                acc = np.zeros(len(units))
                np.add.at(acc, (Q @ units.T).argmax(1), w)
                top = int(np.argmax(acc))
                if top > 0:
                    i = ks[top - 1]
                    b = D.box[i]
                    out.append({**rec, "kind": "detail", "box": [float(x) for x in b[:4]], "score": float(b[4]), "prompt": str(D.prompt[i]),
                                "unit": float(D.emb[i] @ q)})
                    continue
            k = int(info["win"][j])
            if k >= 0:
                b = U.box[k]
                out.append({**rec, "kind": "building", "box": [float(x) for x in b[:4]], "score": float(b[4]), "unit": float(U.cemb[k] @ q)})
            else:
                out.append({**rec, "kind": "whole"})

    for fn in sorted(glob.glob("data/v2/splits/dev/*.json.gz")):
        T = load_trials(fn)
        for ti in TEST_T:
            t = T["trials"][ti]
            pool = [U.path_v2[i] for i in t["pool"]]
            for shape in "ABC":
                add(f"dev {T['style']} {ti}{shape}", [U.path_v2[i] for i in t[shape]["examples"]], pool)
        print(T["style"], flush=True)
    rr = im.real_rows()
    kind = {r["path"]: r["kind"] for r in rr}
    for j, t in enumerate(im.real_trials(U, rr)):
        g = t["group"]
        own = [p for p in [r["path"] for r in rr if r["kind"] not in ("pos_gothic", "pos_unclear") or r["group"] == g] if p not in set(t["ex"])]
        add(f"real {g} {j}", t["ex"], own)
    os.makedirs(OUT, exist_ok=True)
    json.dump(out, open(f"{OUT}/boxes.json", "w"))
    from collections import Counter
    print(Counter((o["src"].split()[0], o["kind"]) for o in out))




def sheets(n_dev=160, n_real=80, per=20, which=""):
    """which="street": the boxes match_film.mjs recorded on the street-level folder (cache/match/sample_street.json, already sampled)"""
    from PIL import Image, ImageDraw, ImageFont
    if which == "street":
        S = json.load(open(f"{OUT}/sample_street.json"))
        return draw(S, f"{OUT}/sheets_street", per)
    B = json.load(open(f"{OUT}/boxes.json"))
    seen, uniq = set(), []
    for b in B:
        if b["kind"] == "whole":
            continue
        key = (b["path"], tuple(round(x) for x in b["box"]))
        if key not in seen:
            seen.add(key); uniq.append(b)
    rng = random.Random("match-box-sample")
    dev = [b for b in uniq if b["src"].startswith("dev")]
    real = [b for b in uniq if b["src"].startswith("real")]
    S = rng.sample(dev, n_dev) + rng.sample(real, n_real)
    rng.shuffle(S)
    for i, b in enumerate(S):
        b["id"] = i + 1
        b["half"] = "rules" if i % 2 == 0 else "check"
    json.dump(S, open(f"{OUT}/sample.json", "w"), indent=0)
    draw(S, f"{OUT}/sheets", per)


def draw(S, folder, per):
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    os.makedirs(folder, exist_ok=True)
    cw, ch, cols = 400, 300, 5
    font = ImageFont.load_default(size=22)
    for s in range(0, len(S), per):
        part = S[s:s + per]
        sheet = Image.new("RGB", (cw * cols, ch * ((len(part) + cols - 1) // cols)), "white")
        for j, b in enumerate(part):
            im_ = ImageOps.exif_transpose(Image.open(b["path"])).convert("RGB")   # boxes are in the upright photo, as the page sees it
            k = min(cw / im_.width, (ch - 4) / im_.height)
            t = im_.resize((max(1, int(im_.width * k)), max(1, int(im_.height * k))))
            sx, sy = t.width / b["W"], t.height / b["H"]
            d = ImageDraw.Draw(t)
            x0, y0, x1, y1 = b["box"]
            d.rectangle([x0 * sx, y0 * sy, x1 * sx, y1 * sy], outline=(255, 30, 30), width=3)
            X, Y = (j % cols) * cw, (j // cols) * ch
            sheet.paste(t, (X + (cw - t.width) // 2, Y))
            ImageDraw.Draw(sheet).text((X + 6, Y + 4), str(b["id"]), fill=(255, 255, 0), font=font, stroke_width=3, stroke_fill=(0, 0, 0))
        sheet.save(f"{folder}/sheet{s // per + 1:02d}.jpg", quality=88)
    print(len(S), "boxes on", (len(S) + per - 1) // per, "sheets")


def feats(b):
    W, H = b["W"], b["H"]
    x0, y0, x1, y1 = b["box"][:4]
    w, h = (x1 - x0) / W, (y1 - y0) / H
    edge = min(x0 / W, y0 / H, 1 - x1 / W, 1 - y1 / H) < 0.01
    return {"area": w * h, "thin": min(w, h), "edge": edge, "score": b.get("score", b["box"][4] if len(b["box"]) > 4 else 1.0)}


RULES = {
    "today": lambda f: True,
    "area>=2%": lambda f: f["area"] >= 0.02,
    "area>=5%": lambda f: f["area"] >= 0.05,
    "area>=10%": lambda f: f["area"] >= 0.10,
    "no thin edge strip (<15% wide at the border)": lambda f: not (f["edge"] and f["thin"] < 0.15),
    "score>=0.5": lambda f: f["score"] >= 0.5,
    "score>=0.7": lambda f: f["score"] >= 0.7,
    "area>=5% and no thin edge strip": lambda f: f["area"] >= 0.05 and not (f["edge"] and f["thin"] < 0.15),
    "area>=5%, no thin edge strip, score>=0.5": lambda f: f["area"] >= 0.05 and not (f["edge"] and f["thin"] < 0.15) and f["score"] >= 0.5,
    "area>=10%, no thin edge strip, score>=0.5": lambda f: f["area"] >= 0.10 and not (f["edge"] and f["thin"] < 0.15) and f["score"] >= 0.5,
}


def score(sample="cache/match/sample.json", labels="results/v2/match_box_labels.csv"):
    """precision (box on a building or architectural detail) and how many boxes stay, per rule, on each half"""
    S = {b["id"]: b for b in json.load(open(sample))}
    L = {int(r["id"]): r["label"] for r in csv.DictReader(open(labels))}
    det = [i for i, b in S.items() if b["kind"] == "detail"]
    res = {"detail boxes (the rule does not apply to them)": {"boxes": len(det), "on a building or detail": sum(L[i] in ("B", "D") for i in det)}}
    S = {i: b for i, b in S.items() if b["kind"] == "building"}   # the rule applies to building boxes only, as in app.js boxShown
    for name, rule in RULES.items():
        row = {}
        for half in ("rules", "check"):
            ids = [i for i, b in S.items() if b["half"] == half and i in L]
            kept = [i for i in ids if rule(feats(S[i]))]
            good = sum(L[i] in ("B", "D") for i in kept)
            row[half] = {"boxes": len(ids), "kept": len(kept), "on a building or detail": good, "wrong kept": len(kept) - good,
                         "precision": round(good / max(1, len(kept)), 3)}
        res[name] = row
        print(f"{name:45s} rules half: {row['rules']['precision']:.3f} of {row['rules']['kept']}/{row['rules']['boxes']} kept | "
              f"check half: {row['check']['precision']:.3f} of {row['check']['kept']}/{row['check']['boxes']} kept")
    return res


if __name__ == "__main__":
    {"collect": collect, "sheets": lambda: sheets(which=next((a for a in sys.argv[2:] if not a.startswith("--")), "")), "score": lambda: score(*[a for a in sys.argv[2:] if not a.startswith("--")])}[sys.argv[1]]()
