"""Attempt 3, step C: combine the two blind readers, measure them against the gold set, and write the label files.

  uv run v2_labels.py goldcheck A|B <reads.csv>   agreement of one brief's reading of the gold sheets with data/v2/gold.csv
  uv run v2_labels.py combine     readers A (single1) and B (single2) -> labels_kept.csv + disagreements.csv (for the tie-break reader)
  uv run v2_labels.py tiebreak    + reader C (tiebreak set) -> labels_kept.csv grows; three-way splits -> threeway.csv (main agent)
  uv run v2_labels.py final       kept + data/v2/adjudicated.csv -> data/v2/labels.csv (photo_id,label,source)

Agreement and the gold gate are measured on "which target class, or none" (owner decision, see taxonomy.md):
unclear, other, notbuilding and interior all score as wrong answers. When two readers agree on "none" but not on
the exact non-class label, the kept label is `unclear`.
"""
import csv
import glob
import os
import sys
from collections import Counter

from v2_classes import LABELS


def key(name):
    return {r["code"]: r["photo_id"] for r in csv.DictReader(open(f"data/v2/sheets/{name}/key.csv"))}


def read_csvs(files, k):
    out, bad = {}, Counter()
    for f in files:
        for r in csv.DictReader(open(f)):
            code = (r.get("photo_id") or "").strip()
            lab = (r.get("label") or "").strip().lower()
            if code not in k:
                bad["unknown code"] += 1
                continue
            if lab not in LABELS:
                bad[f"bad label {lab}"] += 1
                lab = "unclear"
            out[k[code]] = lab
    return out, bad


def confidences(dirn, name):
    k, out = key(name), {}
    for f in sorted(glob.glob(f"data/v2/reads/{dirn}/*.csv")):
        for r in csv.DictReader(open(f)):
            if r["photo_id"] in k:
                out[k[r["photo_id"]]] = (r.get("confidence") or "").strip().lower()
    return out


def gold():
    return {r["photo_id"]: r["label"] for r in csv.DictReader(open("data/v2/gold.csv"))}


def agreement(a, g):
    common = [p for p in g if p in a]
    agree = sum(a[p] == g[p] for p in common)
    return agree, len(common)


NONE = {"unclear", "other", "notbuilding", "interior"}


def C(l):
    return "none" if l in NONE else l


def merge(a, b):
    return a if a == b else ("unclear" if C(a) == C(b) == "none" else None)


def write(path, header, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "goldcheck":
        reads, bad = read_csvs(sys.argv[3:], {**key("gold"), **key("gold1")})
        g = gold()
        common = [p for p in g if p in reads]
        ex = sum(reads[p] == g[p] for p in common)
        co = sum(C(reads[p]) == C(g[p]) for p in common)
        n = len(common)
        print(f"brief {sys.argv[2]}: target-class-or-none {co}/{n} = {co / max(n, 1):.3f} (gate 0.90: {'PASS' if co / max(n, 1) >= 0.9 else 'FAIL'}); "
              f"exact label {ex}/{n} = {ex / max(n, 1):.3f}; missing {len(g) - n}; {dict(bad)}")
        conf = Counter((C(g[p]), C(reads[p])) for p in common if C(reads[p]) != C(g[p]))
        for (x, y), c in conf.most_common(25):
            print(f"  gold {x} -> read {y}: {c}")
    elif cmd == "combine":
        A, ba = read_csvs(sorted(glob.glob("data/v2/reads/A/*.csv")), key("single1"))
        B, bb = read_csvs(sorted(glob.glob("data/v2/reads/B/*.csv")), key("single2"))
        photos = [r["photo_id"] for r in csv.DictReader(open("data/v2/photos.csv"))]
        kept, dis, missing = [], [], []
        for p in photos:
            if p not in A or p not in B:
                missing.append(p)
                continue
            m = merge(A[p], B[p])
            (kept.append((p, m, "readers A+B")) if m else dis.append((p, A[p], B[p])))
        write("data/v2/labels_kept.csv", ["photo_id", "label", "source"], kept)
        write("data/v2/disagreements.csv", ["photo_id", "label_a", "label_b"], dis)
        write("data/v2/missing_reads.csv", ["photo_id"], [(p,) for p in missing])
        print(f"{len(photos)} photos: {len(kept)} agreed, {len(dis)} disagree, {len(missing)} missing a reading; bad rows A {dict(ba)} B {dict(bb)}")
        print("agreed per label:", dict(Counter(l for _, l, _ in kept).most_common()))
    elif cmd == "tiebreak":
        Cr, bc = read_csvs(sorted(glob.glob("data/v2/reads/C/*.csv")), key("tiebreak"))
        kept = [tuple(r.values()) for r in csv.DictReader(open("data/v2/labels_kept.csv")) if r["source"] == "readers A+B"]
        three, miss = [], 0
        for r in csv.DictReader(open("data/v2/disagreements.csv")):
            p, a, b = r["photo_id"], r["label_a"], r["label_b"]
            if p not in Cr:
                miss += 1
                continue
            c = Cr[p]
            m = merge(a, c) or merge(b, c)
            (kept.append((p, m, "tie-break reader C")) if m else three.append((p, a, b, c)))
        write("data/v2/labels_kept.csv", ["photo_id", "label", "source"], kept)
        write("data/v2/threeway.csv", ["photo_id", "label_a", "label_b", "label_c"], three)
        print(f"kept {len(kept)}; three-way splits {len(three)}; tie-break reads missing {miss}; bad rows {dict(bc)}")
    elif cmd == "final":
        kept = {r["photo_id"]: (r["label"], r["source"]) for r in csv.DictReader(open("data/v2/labels_kept.csv"))}
        try:
            for r in csv.DictReader(open("data/v2/adjudicated.csv")):
                kept[r["photo_id"]] = (r["label"], "main agent (three readers split)")
        except FileNotFoundError:
            pass
        write("data/v2/labels.csv", ["photo_id", "label", "source"], [(p, l, s) for p, (l, s) in kept.items()])
        print(len(kept), "labelled photos;", dict(Counter(l for l, _ in kept.values()).most_common()))
    elif cmd == "thirdset":
        # the first audit failed; in it every A+B class label both readers held with high confidence was right (33/33),
        # and 12 of 39 others were wrong. Those others get a third blind reading (brief C).
        ca, cb = confidences("A", "single1"), confidences("B", "single2")
        ids = [r["photo_id"] for r in csv.DictReader(open("data/v2/labels.csv"))
               if r["source"] == "readers A+B" and C(r["label"]) != "none"
               and not (ca.get(r["photo_id"]) == cb.get(r["photo_id"]) == "high")]
        write("data/v2/third_ids.csv", ["photo_id"], [(p,) for p in ids])
        print(len(ids), "photos for the third reading")
    elif cmd == "refine":
        # after the failed first audit: keep A+B labels except class labels not held with high confidence by both readers,
        # which stay only if the third reader (brief C) names the same class; contested photos (tie-break, three-way) are
        # left out of every pool. The first key is kept as labels_first.csv.
        import shutil
        if not os.path.exists("data/v2/labels_first.csv"):
            shutil.copy("data/v2/labels.csv", "data/v2/labels_first.csv")
        first = list(csv.DictReader(open("data/v2/labels_first.csv")))
        third = {r["photo_id"] for r in csv.DictReader(open("data/v2/third_ids.csv"))}
        T, bt = read_csvs(sorted(glob.glob("data/v2/reads/T/*.csv")), key("third"))
        tconf = confidences("T", "third")
        need_high = len(sys.argv) > 2 and sys.argv[2] == "high"
        kept, out = [], []
        for r in first:
            p, l, s = r["photo_id"], r["label"], r["source"]
            if s != "readers A+B":
                out.append((p, l, "contested: " + s))
            elif p in third:
                if p not in T:
                    out.append((p, l, "third reading missing"))
                elif T[p] == l and (tconf.get(p) == "high" or not need_high):
                    kept.append((p, l, "readers A+B+C"))
                else:
                    out.append((p, l, f"third reader said {T[p]} ({tconf.get(p)})"))
            else:
                kept.append((p, l, s))
        write("data/v2/labels.csv", ["photo_id", "label", "source"], kept)
        write("data/v2/excluded.csv", ["photo_id", "first_label", "reason"], out)
        print(f"kept {len(kept)}, left out {len(out)}; bad rows {dict(bt)}; third reads {len(T)}/{len(third)}")
        print("left out by reason:", dict(Counter(x[2].split(" (")[0] if x[2].startswith("third") else x[2] for x in out).most_common(8)))
        print("class counts:", dict(Counter(l for _, l, _ in kept if C(l) != "none").most_common()))
    elif cmd == "audit":
        # blind audit: the main agent's labels of 300 random final-key photos vs data/v2/labels.csv
        # uv run v2_labels.py audit [set raw.csv]   (default: first audit, sheets/audit + audit_raw.csv)
        import math
        aset, araw = (sys.argv[2], sys.argv[3]) if len(sys.argv) > 3 else ("audit", "data/v2/audit_raw.csv")
        reads, bad = read_csvs([araw], key(aset))
        final = {r["photo_id"]: (r["label"], r["source"]) for r in csv.DictReader(open("data/v2/labels.csv"))}
        common = [p for p in reads if p in final]
        wrong = [p for p in common if C(reads[p]) != C(final[p][0])]
        n, k = len(common), len(wrong)
        z, ph = 1.96, k / n
        den = 1 + z * z / n
        mid, half = (ph + z * z / (2 * n)) / den, z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
        lo, hi = max(0.0, mid - half), mid + half
        print(f"audit: {n} photos, {k} disagree on target-class-or-none = {ph:.3f}; Wilson 95% [{lo:.3f}, {hi:.3f}] "
              f"(bar: upper end <= 0.05: {'PASS' if hi <= 0.05 else 'FAIL'}); exact-label agreement "
              f"{sum(reads[p] == final[p][0] for p in common)}/{n}; {dict(bad)}")
        print("  by key source:", dict(Counter(final[p][1] for p in wrong)))
        print("  key class -> audit:", dict(Counter((C(final[p][0]), C(reads[p])) for p in wrong).most_common()))
        cls = [p for p in common if C(final[p][0]) != "none"]
        print(f"  precision of the key's class labels: {sum(C(reads[p]) == final[p][0] for p in cls)}/{len(cls)}")
        write(f"data/v2/{aset}_disagreements.csv", ["photo_id", "key_label", "audit_label", "key_source"],
              [(p, final[p][0], reads[p], final[p][1]) for p in wrong])
