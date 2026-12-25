"""Attempt 3, step D: freeze the v2 splits from the visual labels. Seed 0.

  uv run v2_splits.py phash    perceptual hashes of every v2 photo -> data/v2/phash.csv (no labels needed)
  uv run v2_splits.py build    data/v2/manifest.csv + data/v2/splits/<dev|heldout|fine>/<class>.json.gz + data/v2/splits/index.json

Same rules as attempt 2's build_splits.py (step 3): grouped by building, 30% of a class's buildings give examples and 70% go to
the pool, 3,000-photo pools with the target at 2-5%, same-country other buildings (40%), interiors and 750 COCO everyday photos
as wrong answers, near-duplicates of any example removed. What changed: a building belongs to class T when at least one of its
photos carries the visual label T; examples are drawn only from T-labelled photos; every pool photo is right only when its own
visual label is T, so unclear, interior and other-class photos of a T building stay in the pool as wrong answers.
"""
import csv
import itertools
import json
import random
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import embed
from common import COS_MAX, EVERYDAY_N, EX_FRACTION, INTERIOR_MAX, N_TRIALS, PHASH_MAX, POOL_PER_BUILDING, POOL_SIZE, REF_MODEL, SAME_COUNTRY_SHARE, load_manifest, save_trials
from v2_classes import BROAD, FINE
from v2_split import dev as _DEV, held as _HELD
SPLIT = {**{c: "dev" for c in _DEV}, **{c: "heldout" for c in _HELD}}

V2 = "data/v2"


def phash():
    import imagehash
    from PIL import Image
    rows = list(csv.DictReader(open(f"{V2}/photos.csv")))
    with ThreadPoolExecutor(8) as ex:
        hs = list(ex.map(lambda r: str(imagehash.phash(Image.open(r["path"]).convert("RGB"))), rows))
    with open(f"{V2}/phash.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["photo_id", "phash"])
        w.writerows((r["photo_id"], h) for r, h in zip(rows, hs))
    print(len(rows), "hashes")


def write_manifest():
    """v2 manifest in the attempt-2 column layout, so check_splits.py can read it: label goes in styles."""
    cand = json.load(open(f"{V2}/candidates.json"))
    lab = {r["photo_id"]: r["label"] for r in csv.DictReader(open(f"{V2}/labels.csv"))}
    ph = {r["photo_id"]: r["phash"] for r in csv.DictReader(open(f"{V2}/phash.csv"))}
    out = []
    for r in csv.DictReader(open(f"{V2}/photos.csv")):
        if r["photo_id"] not in lab:
            continue  # readers disagreed and the disagreement was not adjudicated: truth unknown, left out of every pool
        c = cand.get(r["building_id"], {})
        out.append(dict(photo_id=r["photo_id"], building_id=r["building_id"], kind=r["kind"], path=r["path"], styles=lab[r["photo_id"]],
                        countries="|".join(c.get("countries", [])), phash=ph[r["photo_id"]]))
    for r in load_manifest("data/manifest.csv"):
        if r["kind"] == "everyday":
            out.append(dict(photo_id=r["photo_id"], building_id="", kind="everyday", path=r["path"], styles="everyday", countries="", phash=r["phash"]))
    with open(f"{V2}/manifest.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    return len(out)


def build():
    n = write_manifest()
    M = load_manifest(f"{V2}/manifest.csv")
    for r in M:
        r["rid"] = r["photo_id"] + "|" + r["building_id"]
        r["label"] = r["styles"]
    ref = embed.embeddings(REF_MODEL, [r["rid"] for r in M], {r["rid"]: r["path"] for r in M})
    ph = np.array([int(r["phash"], 16) for r in M], dtype=np.uint64)
    POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)

    def hamming_matrix(a_idx, b_idx):
        x = (ph[a_idx][:, None] ^ ph[b_idx][None, :]).astype(np.uint64)
        return POP[x.view(np.uint8).reshape(x.shape + (8,))].sum(-1)

    B = defaultdict(lambda: {"photos": [], "countries": set()})
    for r in M:
        if r["building_id"]:
            B[r["building_id"]]["photos"].append(r["i"])
            B[r["building_id"]]["countries"] |= r["countries_set"]
    EVERY = [r["i"] for r in M if r["kind"] == "everyday"]
    LBL = [r["label"] for r in M]

    def tphotos(b, T):
        return sorted(i for i in B[b]["photos"] if LBL[i] == T)

    def pool_photos(b, T, cap):
        """T-labelled photos first, then the building's other photos, up to cap: what a real album of that building holds."""
        t = tphotos(b, T)
        o = sorted(i for i in B[b]["photos"] if LBL[i] != T)
        rng = random.Random(f"poolphotos-{b}-{T}")
        rng.shuffle(t)
        rng.shuffle(o)
        return (t + o)[:cap]

    def diverse4(ids):
        best, bs = None, 9
        for combo in itertools.combinations(ids, 4):
            e = ref[list(combo)]
            m = ((e @ e.T).sum() - 4) / 12
            if m < bs:
                best, bs = combo, m
        return list(best)

    def make_set(T, kind):
        mem = sorted(b for b in B if tphotos(b, T))
        random.Random(f"side-{T}").shuffle(mem)
        n_ex = max(1, round(EX_FRACTION * len(mem)))
        # examples come from buildings with enough T photos to fill shapes A (4) and B (2); ties broken by the seeded shuffle
        ranked = sorted(mem, key=lambda b: 0 if len(tphotos(b, T)) >= 4 else 1 if len(tphotos(b, T)) >= 2 else 2)
        ex_b = ranked[:n_ex]
        pl_b = [b for b in mem if b not in set(ex_b)]
        cap = POOL_PER_BUILDING
        npos = lambda bs, c: sum(sum(LBL[i] == T for i in pool_photos(b, T, c)) for b in bs)
        P = npos(pl_b, cap)
        dropped = []
        while P > 150 and cap > 3:
            cap -= 1
            P = npos(pl_b, cap)
        while P > 150:
            dropped.append(pl_b.pop())
            P = npos(pl_b, cap)
        exA = [b for b in ex_b if len(tphotos(b, T)) >= 4]
        exB = [b for b in ex_b if len(tphotos(b, T)) >= 2]
        info = {"name": T, "kind": kind, "n_buildings": len(mem), "n_photos": sum(len(tphotos(b, T)) for b in mem), "example_buildings": len(ex_b),
                "example_buildings_shape_A": len(exA), "example_buildings_shape_B": len(exB), "pool_buildings": len(pl_b), "pool_positive_photos": P,
                "pool_photo_cap": cap, "dropped_for_prevalence": dropped}
        thin = len(pl_b) < 15 or P < 60 or len(ex_b) < 4 or len(exA) < 1 or len(exB) < 2
        info["thin"] = thin
        if thin:
            info["thin_reason"] = (f"{len(pl_b)} pool buildings, {P} pool photos, {len(ex_b)} example buildings, {len(exA)} with 4+ and {len(exB)} with 2+ "
                                   f"{T} photos (need 15, 60, 4, 1, 2)")
            return info, None
        D4 = {b: diverse4(tphotos(b, T)) for b in exA}
        posrows = [i for b in pl_b for i in pool_photos(b, T, cap)]
        cT = set().union(*[B[b]["countries"] for b in pl_b])
        memset = set(mem)
        negb = sorted(b for b in B if b not in memset)
        negrows = [(i, b) for b in negb for i in pool_photos(b, T, POOL_PER_BUILDING) if LBL[i] != "interior"]
        same = [i for i, b in negrows if B[b]["countries"] & cT]
        other = [i for i, b in negrows if not (B[b]["countries"] & cT)]
        introws = sorted(i for b in negb for i in B[b]["photos"] if LBL[i] == "interior")
        trials, n_conf = [], 0
        for k in range(N_TRIALS):
            rng = random.Random(f"trial-{T}-{k}")
            a = rng.choice(exA)
            A = {"buildings": [a], "examples": D4[a]}
            two = rng.sample(exB, 2)
            Bx = {"buildings": two, "examples": [i for b in two for i in rng.sample(tphotos(b, T), 2)]}
            four = rng.sample(ex_b, 4)
            C = {"buildings": four, "examples": [rng.choice(tphotos(b, T)) for b in four]}
            allex = np.array(A["examples"] + Bx["examples"] + C["examples"])
            ints = rng.sample(introws, min(INTERIOR_MAX, len(introws)))
            n_neg = POOL_SIZE - len(posrows) - len(ints) - EVERYDAY_N
            want = n_neg + 80
            n_same = min(len(same), int(SAME_COUNTRY_SHARE * want))
            negs = rng.sample(same, n_same)
            negs += rng.sample(other, min(len(other), want - n_same))
            if len(negs) < want:
                rest = sorted(set(same) - set(negs))
                negs += rng.sample(rest, min(len(rest), want - len(negs)))
            ev = rng.sample(EVERY, EVERYDAY_N)
            cand = [(i, 1) for i in posrows] + [(i, 3) for i in ints] + [(i, 0) for i in negs] + [(i, 4) for i in ev]
            idx = np.array([i for i, _ in cand])
            bad = (hamming_matrix(idx, allex) <= PHASH_MAX).any(1) | ((ref[idx] @ ref[allex].T) >= COS_MAX).any(1)
            pid_ex = {M[i]["photo_id"] for i in allex}
            exbld = set(A["buildings"] + Bx["buildings"] + C["buildings"])
            bad |= np.array([bool(M[i]["photo_id"] in pid_ex or (M[i]["building_id"] and M[i]["building_id"] in exbld)) for i in idx], dtype=bool)
            n_conf += int(bad.sum())
            keep = [(i, c) for (i, c), bd in zip(cand, bad) if not bd]
            negk = [x for x in keep if x[1] == 0]
            others = [x for x in keep if x[1] != 0]
            final = others + negk[: POOL_SIZE - len(others)]
            rng.shuffle(final)
            # label codes: 1 right (visual label is T), 2 lenient only (an exterior photo of a building that has T-labelled
            # photos, whose own label is not T: same building, style not readable in this photo), 0 wrong building photo,
            # 3 interior, 4 everyday. Strict counts only 1; the lenient number (1 or 2) is reported beside it, never gates.
            labels = [1 if LBL[i] == T else (3 if LBL[i] == "interior" else (4 if c == 4 else
                      (2 if M[i]["building_id"] and tphotos(M[i]["building_id"], T) and LBL[i] != "notbuilding" else 0))) for i, c in final]
            trials.append({"k": k, "pool": [i for i, _ in final], "labels": labels, "A": A, "B": Bx, "C": C})
        info["near_duplicate_pool_photos_removed"] = n_conf
        info["same_country_negative_photos_available"] = len(same)
        return info, {"style": T, "kind": kind, **info, "trials": trials}

    index = {"seed": 0, "ref_model": REF_MODEL, "manifest_rows": n, "classes": {}}
    for T in BROAD + FINE:
        kind = "fine" if T in FINE else "broad"
        split = "fine" if T in FINE else SPLIT[T]
        info, obj = make_set(T, kind)
        info["split"] = split
        index["classes"][T] = info
        if obj:
            save_trials(obj, f"{V2}/splits/{split}/{T}.json.gz")
        print(T, split, {k: info[k] for k in ("n_buildings", "n_photos", "example_buildings", "pool_buildings", "pool_positive_photos", "thin")}, flush=True)
    json.dump(index, open(f"{V2}/splits/index.json", "w"), indent=1)


if __name__ == "__main__":
    {"phash": phash, "build": build}[sys.argv[1]]()
