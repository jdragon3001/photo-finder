"""Blind Opus check of the hand crops (asked by the owner's coordinator, 2026-12-27): many crops take their label from the source photo
and may not show the style at all. Each crop goes on a numbered grid of six crops of one style; an Opus reader answers per crop "does
this crop show a detail that is distinctive of <style>? yes/no", seeing only the grid and the style name.
  uv run handcrop_check.py grids [ref.json] [dir]    -> <dir>/grid_NNN.jpg and <dir>/grids.json (grid -> style, crops)
  uv run handcrop_check.py merge [ref.json] [dir]    <dir>/answers_*.csv (grid,n,answer) -> <dir>/passed.json (crop -> yes/no)
"""
import csv
import glob
import json
import os
import sys
from collections import defaultdict

from PIL import Image, ImageDraw, ImageFont

cmd = sys.argv[1]
ref = json.load(open(sys.argv[2] if len(sys.argv) > 2 else "results/v2/handcrop_dev_ref.json"))
D = sys.argv[3] if len(sys.argv) > 3 else "data/v2/handcrop/check_dev"
NAME = {"doric": "the Doric order", "ionic": "the Ionic order", "corinthian": "the Corinthian order", "art_nouveau": "Art Nouveau",
        "romanesque": "Romanesque architecture", "mughal": "Mughal architecture", "queen_anne": "Queen Anne style architecture",
        "hindu_temple": "Hindu temple architecture"}
if cmd == "grids":
    os.makedirs(D, exist_ok=True)
    by = defaultdict(list)
    for s in ref["sets"]:
        by[s["cell"]] += [e["crop"] for e in s["examples"]]
    grids, T = [], 360
    font = ImageFont.load_default(size=40)
    for cell, cs in by.items():
        for i in range(0, len(cs), 6):
            part = cs[i:i + 6]
            g = Image.new("RGB", (3 * (T + 10), 2 * (T + 10)), "white")
            d = ImageDraw.Draw(g)
            for k, f in enumerate(part):
                im = Image.open(f).convert("RGB"); im.thumbnail((T, T))
                x, y = (k % 3) * (T + 10), (k // 3) * (T + 10)
                g.paste(im, (x + (T - im.width) // 2, y + (T - im.height) // 2))
                d.rectangle([x, y, x + 52, y + 50], fill="yellow"); d.text((x + 12, y + 2), str(k + 1), fill="black", font=font)
            fn = f"{D}/grid_{len(grids):03d}.jpg"
            g.save(fn, quality=88)
            grids.append({"grid": os.path.basename(fn), "style": cell, "question": NAME[cell], "crops": part})
    json.dump(grids, open(f"{D}/grids.json", "w"), indent=1)
    print(len(grids), "grids")
elif cmd == "merge":
    grids = {g["grid"]: g for g in json.load(open(f"{D}/grids.json"))}
    out = {}
    for fn in glob.glob(f"{D}/answers_*.csv"):
        for r in csv.DictReader(open(fn)):
            g = grids[r["grid"].strip()]
            n = int(r["n"]) - 1
            if n < len(g["crops"]):
                out[g["crops"][n]] = r["answer"].strip().lower()
    missing = [c for g in grids.values() for c in g["crops"] if c not in out]
    json.dump(out, open(f"{D}/passed.json", "w"), indent=1)
    print(len(out), "answers,", sum(v == "yes" for v in out.values()), "yes,", len(missing), "missing")
