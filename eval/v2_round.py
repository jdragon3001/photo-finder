"""Attempt 3, extra gathering rounds (owner go 2026-12-17): first pass, two Opus readers, third reader, strict key.

  uv run v2_round.py pregate                 first-pass answers on the gold sheets (reads/pre_gold_*.csv) vs data/v2/gold.csv
  uv run v2_round.py sheets <R> pre          2x2 sheets of round R's new photos -> sheets/pre<R>/ (codes q<R>-0001-1)
  uv run v2_round.py sheets <R> AB           photos the first pass kept, one per image, a shuffle per reader -> sheets/a<R>/, sheets/b<R>/
  uv run v2_round.py merge <R>               A+B -> agreed none kept, class kept when both high, class to the third reader, the rest contested
  uv run v2_round.py sheets <R> third        -> sheets/t<R>/
  uv run v2_round.py final <R>               third reader agrees with high confidence -> kept; labels.csv and excluded.csv grow

Same rule that built data/v2/labels.csv after the first audit: a class label stays only when readers A and B both name it with high
confidence, or when they agree and the third reader (brief C) names it too with high confidence; contested photos are left out of
every pool. The first pass only drops clear "no" (interior, drawing, object, no building); it never sees a class name or a score.
"""
import csv
import glob
import random
import sys
from collections import Counter

from v2_labels import C, merge, write
from v2_sheets import write_set, write_singles


def key(name):
    return {r["code"]: r["photo_id"] for r in csv.DictReader(open(f"data/v2/sheets/{name}/key.csv"))}


def reads(folder, name, field="label"):
    k, out = key(name), {}
    for f in sorted(glob.glob(f"data/v2/reads/{folder}/*.csv")):
        for r in csv.DictReader(open(f)):
            c = (r.get("photo_id") or "").strip()
            if c in k:
                out[k[c]] = ((r.get(field) or "").strip().lower(), (r.get("confidence") or "").strip().lower())
    return out


def ids_of(R):
    return [r["photo_id"] for r in csv.DictReader(open(f"data/v2/more_{R}_photos.csv"))]


if __name__ == "__main__":
    cmd = sys.argv[1]
    P = {r["photo_id"]: r["path"] for r in csv.DictReader(open("data/v2/photos.csv"))}
    if cmd == "pregate":
        k = key("gold")
        ans = {}
        for f in sorted(glob.glob("data/v2/reads/pre_gold_*.csv")):
            for r in csv.DictReader(open(f)):
                if r["photo_id"] in k:
                    ans[k[r["photo_id"]]] = r["answer"].strip().lower()
        g = {r["photo_id"]: r["label"] for r in csv.DictReader(open("data/v2/gold.csv"))}
        cls = [p for p in g if C(g[p]) != "none" and p in ans]
        drop = [p for p in cls if ans[p] == "no"]
        n_no = sum(a == "no" for a in ans.values())
        print(f"first pass on gold: {len(ans)}/{len(g)} answered; class-labelled gold photos wrongly dropped {len(drop)}/{len(cls)} = "
              f"{len(drop) / max(len(cls), 1):.3f} (bar < 0.05: {'PASS' if len(drop) / max(len(cls), 1) < 0.05 else 'FAIL'}); "
              f"dropped overall {n_no}; dropped by gold label {dict(Counter(g[p] for p, a in ans.items() if a == 'no'))}")
    elif cmd == "sheets":
        R, what = sys.argv[2], sys.argv[3]
        if what == "pre":
            ids = sorted(ids_of(R))
            random.Random(f"pre-{R}").shuffle(ids)
            write_set(f"pre{R}", f"q{R}", ids, P)
        elif what == "AB":
            k = key(f"pre{R}")
            ans = {}
            for f in sorted(glob.glob(f"data/v2/reads/pre{R}/*.csv")):
                for r in csv.DictReader(open(f)):
                    if r["photo_id"] in k:
                        ans[k[r["photo_id"]]] = r["answer"].strip().lower()
            ids = ids_of(R)
            keep = sorted(p for p in ids if ans.get(p, "unsure") != "no")
            print(f"first pass: {len(ids)} photos, {len(ids) - len(keep)} dropped as clear no, {sum(p not in ans for p in ids)} unanswered (kept)")
            write("data/v2/more_%s_dropped.csv" % R, ["photo_id"], [(p,) for p in ids if p not in set(keep)])
            for rd in ("a", "b"):
                x = list(keep)
                random.Random(f"{rd}{R}-shuffle").shuffle(x)
                write_singles(f"{rd}{R}", f"{rd}{R}", x, P)
        elif what == "third":
            ids = sorted(r["photo_id"] for r in csv.DictReader(open(f"data/v2/more_{R}_third.csv")))
            random.Random(f"t{R}").shuffle(ids)
            write_singles(f"t{R}", f"t{R}", ids, P)
    elif cmd == "merge":
        R = sys.argv[2]
        A, B = reads(f"a{R}", f"a{R}"), reads(f"b{R}", f"b{R}")
        kept, third, out = [], [], []
        for p in sorted(set(A) | set(B)):
            if p not in A or p not in B:
                out.append((p, "", "a reading missing"))
                continue
            (la, ca), (lb, cb) = A[p], B[p]
            m = merge(la, lb)
            if m is None:
                out.append((p, f"{la}/{lb}", "contested: readers A and B disagree"))
            elif C(m) == "none":
                kept.append((p, m, "readers A+B"))
            elif ca == cb == "high":
                kept.append((p, m, "readers A+B"))
            else:
                third.append((p, m))
        write(f"data/v2/more_{R}_kept.csv", ["photo_id", "label", "source"], kept)
        write(f"data/v2/more_{R}_third.csv", ["photo_id", "label"], third)
        write(f"data/v2/more_{R}_out.csv", ["photo_id", "first_label", "reason"], out)
        print(f"round {R}: {len(A)} A, {len(B)} B; kept {len(kept)} ({sum(C(l) != 'none' for _, l, _ in kept)} class); "
              f"third reading {len(third)}; contested or missing {len(out)}")
    elif cmd == "status":
        # thin rule as v2_splits.make_set applies it (15 pool buildings, 60 pool photos, 4 example buildings, 1 with 4+, 2 with 2+)
        import random as _r
        from collections import defaultdict
        from v2_classes import BROAD, FINE
        bld = {r["photo_id"]: r["building_id"] for r in csv.DictReader(open("data/v2/photos.csv"))}
        T = defaultdict(lambda: defaultdict(int))
        for r in csv.DictReader(open("data/v2/labels.csv")):
            if C(r["label"]) != "none":
                T[r["label"]][bld[r["photo_id"]]] += 1
        for c in FINE + BROAD:
            mem = sorted(T[c])
            _r.Random(f"side-{c}").shuffle(mem)
            n_ex = max(1, round(0.3 * len(mem)))
            ranked = sorted(mem, key=lambda b: 0 if T[c][b] >= 4 else 1 if T[c][b] >= 2 else 2)
            ex, pl = ranked[:n_ex], ranked[n_ex:]
            P = sum(min(5, T[c][b]) for b in pl)
            ok = len(pl) >= 15 and P >= 60 and len(ex) >= 4 and sum(T[c][b] >= 4 for b in ex) >= 1 and sum(T[c][b] >= 2 for b in ex) >= 2
            print(f"{c:20s} buildings {len(mem):3d} photos {sum(T[c].values()):4d} pool buildings {len(pl):3d} pool photos {P:4d} {'ok' if ok else 'THIN'}")
    elif cmd == "final":
        R = sys.argv[2]
        T = reads(f"t{R}", f"t{R}")
        kept = [tuple(r.values()) for r in csv.DictReader(open(f"data/v2/more_{R}_kept.csv"))]
        out = [tuple(r.values()) for r in csv.DictReader(open(f"data/v2/more_{R}_out.csv"))]
        for r in csv.DictReader(open(f"data/v2/more_{R}_third.csv")):
            p, l = r["photo_id"], r["label"]
            t = T.get(p)
            if t and t[0] == l and t[1] == "high":
                kept.append((p, l, "readers A+B+C"))
            else:
                out.append((p, l, f"third reader said {t[0] if t else 'nothing'} ({t[1] if t else ''})"))
        have = {r["photo_id"] for r in csv.DictReader(open("data/v2/labels.csv"))}
        with open("data/v2/labels.csv", "a", newline="") as f:
            csv.writer(f).writerows(x for x in kept if x[0] not in have)
        with open("data/v2/excluded.csv", "a", newline="") as f:
            csv.writer(f).writerows(out)
        print(f"round {R}: kept {len(kept)}, left out {len(out)}; new class labels", dict(Counter(l for _, l, _ in kept if C(l) != "none").most_common()))
