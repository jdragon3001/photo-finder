"""Contact sheet of the hand-cropped example sets: one row per order or class and crop style, the first six crops of that row's sets.
  uv run handcrop_sheet.py [ref.json] [out.jpg]"""
import json
import sys
from collections import defaultdict

from PIL import Image, ImageDraw

ref = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "results/v2/handcrop_dev_ref.json"))
out = sys.argv[2] if len(sys.argv) > 2 else "results/v2/handcrop_dev_sheet.jpg"
rows = defaultdict(list)
for s in ref["sets"]:
    rows[(s["cell"], s["style"])] += [e["crop"] for e in s["examples"]]
T, N, L = 150, 6, 170
sheet = Image.new("RGB", (L + N * (T + 6), len(rows) * (T + 6)), "white")
d = ImageDraw.Draw(sheet)
for r, ((cell, st), fs) in enumerate(rows.items()):
    y = r * (T + 6)
    d.text((6, y + T // 2 - 6), f"{cell} / {st}", fill="black")
    for k, f in enumerate(fs[:N]):
        im = Image.open(f).convert("RGB")
        im.thumbnail((T, T))
        sheet.paste(im, (L + k * (T + 6) + (T - im.width) // 2, y + (T - im.height) // 2))
sheet.save(out, quality=85)
print(out, sheet.size)
