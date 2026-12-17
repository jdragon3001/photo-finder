"""Blind contact sheets for visual labelling: 2x2 photos per sheet, each cell up to 768 px, numbered 1-4, no names, scores or styles.

  uv run v2_sheets.py gold            300-photo gold set (stratified, seed 0) -> data/v2/sheets/gold/
  uv run v2_sheets.py reader1|reader2 every photo, each reader its own shuffle -> data/v2/sheets/<reader>/
  uv run v2_sheets.py audit           300 random final labels (seed 0), single photos -> data/v2/sheets/audit/
  uv run v2_sheets.py third           A+B class labels not held with high confidence by both readers -> data/v2/sheets/third/
  uv run v2_sheets.py adjudicate      photos the two readers disagree on -> data/v2/sheets/adjudicate/

Each set writes key.csv (code,photo_id) beside the sheets; a code is <sheet>-<cell>, e.g. r1-0042-3.
"""
import csv
import json
import os
import random
import sys
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

CELL = 768
PER_SHEET = 4
FONT = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 44)


def sheet(paths, out):
    im = Image.new("RGB", (2 * CELL, 2 * CELL), (255, 255, 255))
    d = ImageDraw.Draw(im)
    for n, p in enumerate(paths):
        x0, y0 = (n % 2) * CELL, (n // 2) * CELL
        try:
            ph = Image.open(p).convert("RGB")
            ph.thumbnail((CELL - 8, CELL - 8), Image.LANCZOS)
            im.paste(ph, (x0 + (CELL - ph.width) // 2, y0 + (CELL - ph.height) // 2))
        except Exception:
            d.text((x0 + 300, y0 + 350), "missing", fill=(200, 0, 0), font=FONT)
        d.rectangle([x0 + 4, y0 + 4, x0 + 64, y0 + 60], fill=(255, 230, 0), outline=(0, 0, 0), width=3)
        d.text((x0 + 20, y0 + 6), str(n + 1), fill=(0, 0, 0), font=FONT)
    for k in (1,):
        d.line([(k * CELL, 0), (k * CELL, 2 * CELL)], fill=(0, 0, 0), width=4)
        d.line([(0, k * CELL), (2 * CELL, k * CELL)], fill=(0, 0, 0), width=4)
    im.save(out, quality=88)


def write_singles(name, prefix, pids, P):
    """One photo per image, longest side 1024 px: what a reader sees at full detail (2x2 sheets get downscaled by the image reader)."""
    d = Path(f"data/v2/sheets/{name}")
    d.mkdir(parents=True, exist_ok=True)
    key = []
    for n, p in enumerate(pids):
        code = f"{prefix}-{n + 1:05d}"
        dst = d / f"{code}.jpg"
        im = Image.open(P[p])
        if max(im.size) <= 1024 and im.format == "JPEG" and im.mode == "RGB":
            if not dst.exists():
                os.link(P[p], dst)  # already a 960 px labelling copy: a hard link costs no disk
        else:
            im = im.convert("RGB")
            im.thumbnail((1024, 1024), Image.LANCZOS)
            im.save(dst, quality=90)
        key.append((code, p))
    with open(d / "key.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["code", "photo_id"])
        w.writerows(key)
    print(name, len(pids), "single photos")


def write_set(name, prefix, pids, P):
    d = Path(f"data/v2/sheets/{name}")
    d.mkdir(parents=True, exist_ok=True)
    key = []
    for s in range(0, len(pids), PER_SHEET):
        chunk = pids[s:s + PER_SHEET]
        sid = f"{prefix}-{s // PER_SHEET + 1:04d}"
        sheet([P[p] for p in chunk], d / f"{sid}.jpg")
        key += [(f"{sid}-{i + 1}", p) for i, p in enumerate(chunk)]
    with open(d / "key.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["code", "photo_id"])
        w.writerows(key)
    print(name, len(pids), "photos on", (len(pids) + PER_SHEET - 1) // PER_SHEET, "sheets")


if __name__ == "__main__":
    rows = list(csv.DictReader(open("data/v2/photos.csv")))
    P = {r["photo_id"]: r["path"] for r in rows}
    what = sys.argv[1]
    if what == "gold":
        cand = json.load(open("data/v2/candidates.json"))
        by = defaultdict(list)
        for r in rows:
            by["interior" if r["kind"] == "interior" else cand[r["building_id"]]["proposed"]].append(r["photo_id"])
        rng = random.Random(0)
        groups = sorted(by)
        per = 300 // len(groups)
        pick = []
        for g in groups:
            ids = sorted(by[g])
            rng.shuffle(ids)
            pick += ids[:per]
        rest = sorted(set(P) - set(pick))
        rng.shuffle(rest)
        pick += rest[:300 - len(pick)]
        rng.shuffle(pick)
        write_set("gold", "g", pick, P)
    elif what == "gold1":
        write_singles("gold1", "s", [r["photo_id"] for r in csv.DictReader(open("data/v2/sheets/gold/key.csv"))], P)
    elif what in ("single1", "single2"):
        ids = sorted(P)
        random.Random(f"{what}-shuffle").shuffle(ids)
        write_singles(what, "p" + what[-1], ids, P)
    elif what == "tiebreak":
        ids = sorted(r["photo_id"] for r in csv.DictReader(open("data/v2/disagreements.csv")))
        random.Random("tiebreak").shuffle(ids)
        write_singles("tiebreak", "p3", ids, P)
    elif what in ("reader1", "reader2"):
        ids = sorted(P)
        random.Random(f"{what}-shuffle").shuffle(ids)
        write_set(what, "r" + what[-1], ids, P)
    elif what == "audit":
        # audit the final answer key (labels.csv), one photo per image like the readers saw
        kept = [r["photo_id"] for r in csv.DictReader(open("data/v2/labels.csv"))]
        gold = {r["photo_id"] for r in csv.DictReader(open("data/v2/sheets/gold/key.csv"))}
        ids = sorted(set(kept) - gold)
        random.Random(0).shuffle(ids)
        write_singles("audit", "a", ids[:300], P)
    elif what == "audit2":
        # re-audit after the third reading: a fresh 300 from the refined key, none of them in the gold set or the first audit
        kept = [r["photo_id"] for r in csv.DictReader(open("data/v2/labels.csv"))]
        seen = {r["photo_id"] for r in csv.DictReader(open("data/v2/sheets/gold/key.csv"))}
        seen |= {r["photo_id"] for r in csv.DictReader(open("data/v2/sheets/audit/key.csv"))}
        ids = sorted(set(kept) - seen)
        random.Random(1).shuffle(ids)
        write_singles("audit2", "b", ids[:300], P)
    elif what == "third":
        # third blind reading (audit failed): A+B class labels where either reader was not highly confident
        ids = sorted(r["photo_id"] for r in csv.DictReader(open("data/v2/third_ids.csv")))
        random.Random("third").shuffle(ids)
        write_singles("third", "t", ids, P)
    elif what == "adjudicate":
        ids = sorted(r["photo_id"] for r in csv.DictReader(open("data/v2/disagreements.csv")))
        random.Random("adj").shuffle(ids)
        write_set("adjudicate", "j", ids, P)
