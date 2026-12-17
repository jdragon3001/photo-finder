"""Attempt 3, step C: combine the two blind readers, measure them against the gold set, and write the label files.

  uv run v2_labels.py goldcheck A|B <reads.csv>   agreement of one brief's reading of the gold sheets with data/v2/gold.csv
  uv run v2_labels.py combine                     data/v2/reads/{A,B}/*.csv -> labels_kept.csv (agreed) + disagreements.csv
  uv run v2_labels.py final                       kept + data/v2/adjudicated.csv -> data/v2/labels.csv (photo_id,label,source)
"""
import csv
import glob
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


def gold():
    return {r["photo_id"]: r["label"] for r in csv.DictReader(open("data/v2/gold.csv"))}


def agreement(a, g):
    common = [p for p in g if p in a]
    agree = sum(a[p] == g[p] for p in common)
    return agree, len(common)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "goldcheck":
        reads, bad = read_csvs(sys.argv[3:], {**key("gold"), **key("gold1")})
        g = gold()
        ag, n = agreement(reads, g)
        print(f"brief {sys.argv[2]}: {ag}/{n} = {ag / max(n, 1):.3f} agreement with gold; missing {len(g) - n}; {dict(bad)}")
        conf = Counter((g[p], reads[p]) for p in g if p in reads and reads[p] != g[p])
        for (x, y), c in conf.most_common(25):
            print(f"  gold {x} -> read {y}: {c}")
    elif cmd == "combine":
        A, ba = read_csvs(sorted(glob.glob("data/v2/reads/A/*.csv")), key("reader1"))
        B, bb = read_csvs(sorted(glob.glob("data/v2/reads/B/*.csv")), key("reader2"))
        photos = [r["photo_id"] for r in csv.DictReader(open("data/v2/photos.csv"))]
        kept, dis, missing = [], [], 0
        for p in photos:
            if p not in A or p not in B:
                missing += 1
                continue
            (kept if A[p] == B[p] else dis).append((p, A[p], B[p]))
        with open("data/v2/labels_kept.csv", "w", newline="") as f:
            w = csv.writer(f); w.writerow(["photo_id", "label"]); w.writerows([(p, a) for p, a, _ in kept])
        with open("data/v2/disagreements.csv", "w", newline="") as f:
            w = csv.writer(f); w.writerow(["photo_id", "label_a", "label_b"]); w.writerows(dis)
        print(f"{len(photos)} photos: {len(kept)} agreed, {len(dis)} disagree, {missing} missing a reading; bad rows A {dict(ba)} B {dict(bb)}")
        print("agreed per label:", dict(Counter(a for _, a, _ in kept).most_common()))
    elif cmd == "final":
        kept = {r["photo_id"]: r["label"] for r in csv.DictReader(open("data/v2/labels_kept.csv"))}
        adj = {}
        try:
            adj = {r["photo_id"]: r["label"] for r in csv.DictReader(open("data/v2/adjudicated.csv"))}
        except FileNotFoundError:
            pass
        with open("data/v2/labels.csv", "w", newline="") as f:
            w = csv.writer(f); w.writerow(["photo_id", "label", "source"])
            for p, l in kept.items():
                w.writerow([p, l, "both readers"])
            for p, l in adj.items():
                w.writerow([p, l, "main agent (readers disagreed)"])
        allv = {**kept, **adj}
        print(len(allv), "labelled photos;", dict(Counter(allv.values()).most_common()))
