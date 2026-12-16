"""Contact sheets for the Haiku cleaning workers: 4 x 4 tiles of 256 px, each tile numbered 1-16 in a red box."""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

TILE, COLS, ROWS = 256, 4, 4
try:
    FONT = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 34)
except Exception:
    FONT = ImageFont.load_default()


def make_sheet(rows, out):
    sheet = Image.new("RGB", (COLS * TILE, ROWS * TILE), (60, 60, 60))
    d = ImageDraw.Draw(sheet)
    for i, r in enumerate(rows):
        im = Image.open(r["path"]).convert("RGB")
        im.thumbnail((TILE - 4, TILE - 4))
        x, y = (i % COLS) * TILE, (i // COLS) * TILE
        sheet.paste(im, (x + (TILE - im.width) // 2, y + (TILE - im.height) // 2))
        d.rectangle([x, y, x + 58, y + 44], fill=(220, 0, 0))
        d.text((x + 6, y + 2), str(i + 1), fill=(255, 255, 255), font=FONT)
    sheet.save(out, quality=88)


def build(rows, outdir, prefix):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    index = []
    for s in range(0, len(rows), COLS * ROWS):
        chunk = rows[s:s + COLS * ROWS]
        name = f"{prefix}_{s // (COLS * ROWS):04d}.jpg"
        make_sheet(chunk, outdir / name)
        index.append({"sheet": str(outdir / name), "photos": [r["key"] for r in chunk]})
    return index
