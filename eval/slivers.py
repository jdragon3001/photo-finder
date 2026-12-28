"""Edge slivers (Task B, 2026-12-27): some per-building wins come from a thin slice of a neighbouring building cut off at the photo's
frame edge. Candidate rules drop such building boxes before matching; each is measured on dev data only.

  uv run slivers.py census                       kept building boxes: how many touch a side edge, their widths and shapes
  uv run slivers.py winners <rule>...            per rule, in dev trials (15 classes, wide dev, orders dev): crops removed, and how
                                                 many of them were the winning unit of a right / wrong photo in today's top 100
  uv run slivers.py bars <rule>...               every dev bar with the rule applied (today's per-building matcher otherwise)

A rule is "none" or key=value pairs joined by commas, all of which must hold for a box to be dropped:
  edge=e    the box reaches within e x W of the left or right frame edge (a cut-off box)
  w=f       the box's visible width is under f x the photo's width
  wh=f      the box's visible width is under f x the photo's height (does not depend on panorama width)
  asp=a     the box is narrow for its height: width / height under a
  keepmain  never drop a photo's largest box (the subject of a close-up or reference photo, even when cut off)
"""
import json
import os
import sys
from collections import Counter, defaultdict

os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "6")
import numpy as np  # noqa: E402

import details_eval as de  # noqa: E402
import pb_eval  # noqa: E402
import run  # noqa: E402
import score  # noqa: E402

normalize = run.normalize
BASE = (0.3, 0.04, 12)


def parse(rule):
    if rule == "none":
        return None
    o = {}
    for kv in rule.split(","):
        if "=" in kv:
            k, v = kv.split("=")
            o[k] = float(v)
        else:
            o[kv] = True
    return o


def drops(U, p, o):
    """indices (into U.cemb) of photo p's kept building boxes that rule o drops"""
    ks = U.kept(p, *BASE)
    if not o or not ks:
        return set()
    r = U.pool[p]
    W, H = r["W"], r["H"]
    big = max(ks, key=lambda i: (U.box[i][2] - U.box[i][0]) * (U.box[i][3] - U.box[i][1]))
    out = set()
    for i in ks:
        x0, y0, x1, y1 = U.box[i][:4]
        w, h = x1 - x0, y1 - y0
        ok = True
        if "edge" in o:
            ok &= bool(x0 <= o["edge"] * W or x1 >= W - o["edge"] * W)
        if "w" in o:
            ok &= bool(w < o["w"] * W)
        if "wh" in o:
            ok &= bool(w < o["wh"] * H)
        if "asp" in o:
            ok &= bool(w / max(h, 1) < o["asp"])
        if o.get("keepmain") and i == big:
            ok = False
        if ok:
            out.add(i)
    return out


class Filtered:
    """Units view with a rule applied: kept() leaves out the dropped boxes (the page's rule otherwise)."""

    def __init__(self, U, rule):
        self.U, self.o = U, parse(rule)
        self.whole, self.cemb, self.box, self.pool, self.M, self.path_v2 = U.whole, U.cemb, U.box, U.pool, U.M, U.path_v2
        self._k = {}

    def kept(self, p, thr, area, mx):
        k = (p, thr, area, mx)
        if k not in self._k:
            ks = self.U.kept(p, thr, area, mx)
            d = drops(self.U, p, self.o) if (thr, area, mx) == BASE else set()
            self._k[k] = [i for i in ks if i not in d]
        return self._k[k]


def census(U):
    n, edge, rows = 0, 0, []
    for p in U.done:
        if p not in U.pool:
            continue
        r = U.pool[p]
        W, H = r["W"], r["H"]
        for i in U.kept(p, *BASE):
            x0, y0, x1, y1 = U.box[i][:4]
            n += 1
            e = x0 <= 0.01 * W or x1 >= 0.99 * W
            edge += e
            rows.append((e, (x1 - x0) / W, (x1 - x0) / H, (x1 - x0) / max(1, y1 - y0), W / H))
    a = np.array(rows, float)
    print(f"{n} kept building boxes in {len(U.done)} photos; {edge} ({edge / n:.0%}) touch a side edge (1%)")
    for lab, m in (("edge", a[:, 0] == 1), ("inner", a[:, 0] == 0)):
        print(lab, "width/W p10/50/90", np.percentile(a[m, 1], [10, 50, 90]).round(3), "width/H", np.percentile(a[m, 2], [10, 50, 90]).round(3),
              "w/h", np.percentile(a[m, 3], [10, 50, 90]).round(3))
    print("photos wider than 2:1 (panoramas):", int((a[:, 4] > 2).sum()), "boxes")


def trial_sets(U):
    """(name, examples, pool, right, multi or None) for every dev trial the bars use"""
    import glob
    import gzip
    from common import load_trials
    for fn in sorted(glob.glob("data/v2/splits/dev/*.json.gz")):
        o = load_trials(fn)
        for t in o["trials"][::5]:
            pool = [U.path_v2[i] for i in t["pool"]]
            right = np.array(t["labels"]) == 1
            for s in "ABC":
                yield "dev", o["style"], s, [U.path_v2[i] for i in t[s]["examples"]], pool, right, None
    for st, v in pb_eval.wide_trials(U, "dev").items():
        right, multi = np.array(v["right"], bool), np.array(v["multi"], bool)
        for t in v["trials"]:
            for s in "ABC":
                if s in t:
                    yield "wide", st, s, t[s], v["pool"], right, multi
    P = pb_eval.order_paths(U)
    o = json.load(gzip.open("data/v2/orders/trials_dev.json.gz", "rt"))
    for T, v in o["orders"].items():
        for K, tl in v["trials"].items():
            for t in tl[::2]:
                pool = [P[i] for i in t["pool"]]
                right = np.array(t["right"], bool)
                for s in "ABC":
                    if s in t:
                        yield "orders", f"{T}|{K}", s, [P[i] for i in t[s]], pool, right, None


def winners(U, rules):
    """per rule: boxes dropped among every pool photo of every dev trial, and how often a dropped box was the winning unit (beat the
    whole photo and every other box) of a photo in today's top 100, split by right / wrong."""
    f0 = pb_eval.scorer(U, pb_eval.parse("pb,mode=square,area=0.04"))
    D = {r: parse(r) for r in rules}
    acc = {r: Counter() for r in rules}
    seen = {r: set() for r in rules}
    for kind, q, sh, ex, pool, right, multi in trial_sets(U):
        sc = f0(ex, pool)
        top = np.argsort(-sc, kind="stable")[:100]
        qv = normalize(np.stack([U.whole[p] for p in ex]).mean(0))
        for j in top:
            p = pool[j]
            ks = U.kept(p, *BASE)
            if not ks:
                continue
            cs = U.cemb[ks] @ qv
            b = int(np.argmax(cs))
            win = ks[b] if cs[b] > float(U.whole[p] @ qv) else None
            for r in rules:
                d = drops(U, p, D[r])
                if win is not None and win in d:
                    acc[r][f"{kind}_win_{'right' if right[j] else 'wrong'}"] += 1
                    if multi is not None and multi[j] and right[j]:
                        acc[r]["wide_win_right_multi"] += 1
        for r in rules:
            for p in pool:
                if p not in seen[r]:
                    seen[r].add(p)
                    acc[r]["boxes_dropped"] += len(drops(U, p, D[r]))
                    acc[r]["boxes"] += len(U.kept(p, *BASE))
    return acc


def bars(U, rule):
    F = Filtered(U, rule)
    m, per = pb_eval.eval_dev(F, "pb,mode=square,area=0.04")
    w = pb_eval.eval_wide(F, "pb,mode=square,area=0.04", "dev")["_mean"]
    o = pb_eval.eval_orders_part(F, "pb,mode=square,area=0.04") if hasattr(pb_eval, "eval_orders_part") else None
    return m, per, w, o


def sheet(U, rule, out, n=48, seed=0):
    """contact sheet: n boxes the rule drops, each drawn in yellow on its photo (red = the photo's other kept boxes), from photos
    whose dropped box won a top-100 place in a dev trial (the boxes that matter), sampled with a fixed seed"""
    import random
    from PIL import Image, ImageDraw
    f0 = pb_eval.scorer(U, pb_eval.parse("pb,mode=square,area=0.04"))
    o = parse(rule)
    cand = {}
    for kind, q, sh, ex, pool, right, multi in trial_sets(U):
        if len(cand) > 3000:
            break
        sc = f0(ex, pool)
        qv = normalize(np.stack([U.whole[p] for p in ex]).mean(0))
        for j in np.argsort(-sc, kind="stable")[:100]:
            p = pool[j]
            ks = U.kept(p, *BASE)
            d = drops(U, p, o)
            if not d:
                continue
            cs = U.cemb[ks] @ qv
            b = ks[int(np.argmax(cs))]
            if b in d and cs.max() > float(U.whole[p] @ qv):
                cand[(p, int(b))] = (kind, bool(right[j]))
    keys = sorted(cand)
    random.Random(seed).shuffle(keys)
    keys = keys[:n]
    T = 256
    im = Image.new("RGB", (8 * T, ((len(keys) + 7) // 8) * T), "white")
    for k, (p, b) in enumerate(keys):
        ph = Image.open(p).convert("RGB")
        r = U.pool[p]
        sx, sy = ph.size[0] / r["W"], ph.size[1] / r["H"]
        dr = ImageDraw.Draw(ph)
        for i in U.kept(p, *BASE):
            x0, y0, x1, y1 = U.box[i][:4]
            dr.rectangle([x0 * sx, y0 * sy, x1 * sx, y1 * sy], outline=(255, 230, 0) if i == b else (230, 0, 0), width=max(3, ph.size[0] // 120))
        ph.thumbnail((T - 6, T - 6))
        im.paste(ph, ((k % 8) * T + 3, (k // 8) * T + 3))
        ImageDraw.Draw(im).text(((k % 8) * T + 6, (k // 8) * T + 6), f"{k + 1} {cand[(p, b)][0][0]}{'+' if cand[(p, b)][1] else '-'}", fill=(255, 0, 255))
    im.save(out, quality=85)
    json.dump([[p, b] + list(cand[(p, b)]) for p, b in keys], open(out.replace(".jpg", ".json"), "w"))
    print(len(cand), "dropped winning boxes;", len(keys), "drawn ->", out)


if __name__ == "__main__":
    cmd = sys.argv[1]
    args = [a for a in sys.argv[2:] if a != "--v2"]
    U = pb_eval.Units("square")
    if cmd == "census":
        census(U)
    elif cmd == "sheet":
        sheet(U, args[0], args[1], int(args[2]) if len(args) > 2 else 48)
    elif cmd == "winners":
        for r, c in winners(U, args).items():
            print(r, dict(sorted(c.items())), flush=True)
    elif cmd == "bars":
        for r in args:
            F = Filtered(U, r)
            m, per = pb_eval.eval_dev(F, "pb,mode=square,area=0.04")
            w = pb_eval.eval_wide(F, "pb,mode=square,area=0.04", "dev")
            od = de.eval_orders(F, None, "pb", "dev")
            om = float(np.mean([v["mean"] for v in od.values()]))
            print(f"{r:40s} orders dev mean {om:.4f} " + " ".join(f"{k}={v['mean']:.3f}" for k, v in od.items()), flush=True)
            json.dump({"dev": m, "dev_per": per, "wide": w, "orders": od}, open(f"cache/pb/sliver_{r.replace(',', '_').replace('=', '')}.json", "w"), indent=1)
            print(f"{r:40s} dev {m:.4f} | wide " + " ".join(f"{k}={v:.3f}" for k, v in w["_mean"].items()), flush=True)
