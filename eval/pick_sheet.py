"""Numbered sheets for choosing, by eye, the building a researcher would pick in a dev city photo for a style.
  uv run pick_sheet.py <outline.jsonl> <todo.json> <out prefix>      todo.json: [[photo path, style], ...]
Each tile: the photo with every building the page found outlined in its own colour and numbered (the page's own outlines), and the
style asked for. Sixteen tiles per sheet: <out prefix>_<n>.jpg. The answers go in a JSON {"path|style": index or null}."""
import base64
import json
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

src, todo, out = sys.argv[1:4]
O = {}
for l in open(src):
    r = json.loads(l)
    O[r["id"]] = r
items = json.load(open(todo))
T, cols, per = 560, 4, 16
font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 30)
small = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 20)
COL = [(255, 60, 60), (60, 220, 60), (60, 120, 255), (255, 220, 0), (255, 0, 255), (0, 230, 230), (255, 140, 0), (160, 80, 255), (255, 255, 255), (120, 255, 160), (255, 150, 200), (150, 150, 150)]
for s0 in range(0, len(items), per):
    part = items[s0:s0 + per]
    sheet = Image.new("RGB", (cols * T, ((len(part) + cols - 1) // cols) * (T * 3 // 4 + 28)), "white")
    for i, (p, st) in enumerate(part):
        r = O[p]
        W, H = r["W"], r["H"]
        sc = min(T / W, (T * 3 // 4) / H)
        w, h = round(W * sc), round(H * sc)
        im = np.asarray(Image.open(p).convert("RGB").resize((w, h))).astype(float)
        for k, mb in enumerate(r["masks"]):
            m = np.frombuffer(base64.b64decode(mb), np.uint8).reshape(288, 288)
            M = np.asarray(Image.fromarray(m * 255).resize((w, h), Image.BILINEAR)) >= 128
            E = M & ~(np.roll(M, 2, 0) & np.roll(M, -2, 0) & np.roll(M, 2, 1) & np.roll(M, -2, 1))
            im[M] = im[M] * 0.75 + np.array(COL[k % 12]) * 0.25
            im[E] = COL[k % 12]
        tile = Image.fromarray(im.astype(np.uint8))
        d = ImageDraw.Draw(tile)
        for k, (b, mb) in enumerate(zip(r["boxes"], r["masks"])):
            m = np.frombuffer(base64.b64decode(mb), np.uint8).reshape(288, 288)
            ys, xs = np.nonzero(m)
            cx, cy = xs.mean() / 288 * w, ys.mean() / 288 * h
            d.rectangle([cx - 14, cy - 18, cx + 18, cy + 18], fill=(0, 0, 0))
            d.text((cx - 9, cy - 17), str(k), fill=COL[k % 12], font=font)
        x, y = (i % cols) * T, (i // cols) * (T * 3 // 4 + 28)
        sheet.paste(tile, (x, y))
        ImageDraw.Draw(sheet).text((x + 4, y + T * 3 // 4 + 2), f"{s0 + i}: {st}", fill="black", font=small)
    sheet.save(f"{out}_{s0 // per}.jpg", quality=82)
print(len(items), "tiles")
