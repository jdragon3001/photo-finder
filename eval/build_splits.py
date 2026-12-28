"""Step 3: freeze the splits. Seed 0. Writes data/splits/<set>/<style>.json.gz and data/splits/index.json."""
import itertools
import json
import random
from collections import defaultdict
from pathlib import Path

import numpy as np

import embed
from common import *
from styles_config import STYLES

M = load_manifest()
for r in M:
    r["rid"] = r["photo_id"] + "|" + r["building_id"]
sel = json.load(open("data/raw/selected.json"))
parents = json.load(open("data/raw/style_parents.json"))["parents"]
qid2style = {q: n for n, qs in STYLES.items() for q in qs}
TARGETS = sorted(sel["styles"])

ref = embed.embeddings(REF_MODEL, [r["rid"] for r in M], {r["rid"]: r["path"] for r in M})
ph = np.array([int(r["phash"], 16) for r in M], dtype=np.uint64)
POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)


def hamming_matrix(a_idx, b_idx):
    x = (ph[a_idx][:, None] ^ ph[b_idx][None, :]).astype(np.uint64)
    return POP[x.view(np.uint8).reshape(x.shape + (8,))].sum(-1)


B = defaultdict(lambda: {"ext": [], "int": []})
for r in M:
    if r["building_id"]:
        b = B[r["building_id"]]
        b["ext" if r["kind"] == "exterior" else "int"].append(r["i"])
        b.update(styles=r["styles_set"], countries=r["countries_set"], order=r["order"], culture=r["culture"], role=r["role"])
EVERY = [r["i"] for r in M if r["kind"] == "everyday"]

# lenient neighbours: direct P279 parents and children among the 30 target styles
par = defaultdict(set)
for n, qs in STYLES.items():
    for q in qs:
        for p in parents.get(q, []):
            if p in qid2style and qid2style[p] != n:
                par[n].add(qid2style[p])
NEIGH = {t: {p for p in par[t] if p in TARGETS} | {c for c in TARGETS if t in par[c]} for t in TARGETS}

# which buildings are in the dataset
broad = sorted(b for b, v in B.items() if v["role"] == "broad")
chosen = set()
for t in TARGETS:
    mem = [b for b in broad if t in B[b]["styles"]]
    random.Random(f"pick-{t}").shuffle(mem)
    chosen |= set(mem[:BROAD_N])
fine_b = sorted(b for b, v in B.items() if v["role"] == "fine")
dataset = chosen | set(fine_b)


def pool_photos(b, cap):
    ids = sorted(B[b]["ext"])
    random.Random(f"poolphotos-{b}").shuffle(ids)
    return ids[:cap]


def diverse4(b):
    ids = B[b]["ext"]
    best, bs = None, 9
    for combo in itertools.combinations(ids, 4):
        e = ref[list(combo)]
        s = e @ e.T
        m = (s.sum() - 4) / 12
        if m < bs:
            best, bs = combo, m
    return list(best)


D4 = {}

# dev / held-out over broad styles
order = TARGETS[:]
random.Random(0).shuffle(order)
n_dev = round(0.6 * len(order))
SPLIT = {t: ("dev" if i < n_dev else "heldout") for i, t in enumerate(order)}


def make_set(name, kind, members_of, neg_ok, neighbors, countries_of):
    mem = sorted(b for b in dataset if members_of(b))
    random.Random(f"side-{name}").shuffle(mem)
    n_ex = max(1, round(EX_FRACTION * len(mem)))
    ex_b, pl_b = mem[:n_ex], mem[n_ex:]
    cap = POOL_PER_BUILDING
    P = sum(len(pool_photos(b, cap)) for b in pl_b)
    dropped = []
    if P > 150:
        cap = 4
        P = sum(len(pool_photos(b, cap)) for b in pl_b)
    while P > 150:
        dropped.append(pl_b.pop())
        P = sum(len(pool_photos(b, cap)) for b in pl_b)
    info = {"name": name, "kind": kind, "n_buildings": len(mem), "example_buildings": len(ex_b), "pool_buildings": len(pl_b), "pool_positive_photos": P,
            "pool_photo_cap": cap, "dropped_for_prevalence": dropped}
    thin = len(pl_b) < 15 or P < 60 or len(ex_b) < 4
    info["thin"] = thin
    if thin:
        info["thin_reason"] = f"{len(pl_b)} pool buildings, {P} pool photos, {len(ex_b)} example buildings (need 15, 60, 4)"
        return info, None
    for b in ex_b:
        D4[b] = D4.get(b) or diverse4(b)
    posrows = [i for b in pl_b for i in pool_photos(b, cap)]
    introws = [i for b in pl_b for i in B[b]["int"]]
    cT = set().union(*[B[b]["countries"] for b in pl_b])
    negb = [b for b in dataset if neg_ok(b) and b not in set(mem)]
    negrows = [(i, b) for b in negb for i in pool_photos(b, POOL_PER_BUILDING)]
    same = [i for i, b in negrows if B[b]["countries"] & cT]
    other = [i for i, b in negrows if not (B[b]["countries"] & cT)]
    ex_ids = ex_b
    trials = []
    n_conf = 0
    for k in range(N_TRIALS):
        rng = random.Random(f"trial-{name}-{k}")
        exA_b = rng.choice(ex_ids)
        A = {"buildings": [exA_b], "examples": D4[exA_b]}
        two = rng.sample(ex_ids, 2)
        Bx = {"buildings": two, "examples": [i for b in two for i in rng.sample(B[b]["ext"], 2)]}
        four = rng.sample(ex_ids, 4)
        C = {"buildings": four, "examples": [rng.choice(B[b]["ext"]) for b in four]}
        allex = np.array(A["examples"] + Bx["examples"] + C["examples"])
        ints = rng.sample(introws, min(INTERIOR_MAX, len(introws)))
        n_neg = POOL_SIZE - len(posrows) - len(ints) - EVERYDAY_N
        margin = 80
        want = n_neg + margin
        n_same = min(len(same), int(SAME_COUNTRY_SHARE * want))
        negs = rng.sample(same, n_same) + rng.sample(other, min(len(other), want - n_same))
        if len(negs) < want:
            rest = [i for i in same if i not in set(negs)]
            negs += rng.sample(rest, min(len(rest), want - len(negs)))
        ev = rng.sample(EVERY, EVERYDAY_N)
        cand = [(i, 1) for i in posrows] + [(i, 3) for i in ints] + [(i, 0) for i in negs[:]] + [(i, 4) for i in ev]
        idx = np.array([i for i, _ in cand])
        bad = (hamming_matrix(idx, allex) <= PHASH_MAX).any(1) | ((ref[idx] @ ref[allex].T) >= COS_MAX).any(1)
        pid_ex = {M[i]["photo_id"] for i in allex}
        bad |= np.array([M[i]["photo_id"] in pid_ex for i in idx])
        n_conf += int(bad.sum())
        keep = [(i, c) for (i, c), bd in zip(cand, bad) if not bd]
        # trim negatives (code 0) back to the planned count
        negk = [x for x in keep if x[1] == 0]
        others = [x for x in keep if x[1] != 0]
        negk = negk[: POOL_SIZE - len(others)]
        final = others + negk
        rng.shuffle(final)
        labels = []
        for i, c in final:
            if c == 0:
                bs = M[i]["styles_set"]
                c = 2 if (bs & neighbors) else 0
            labels.append(c)
        trials.append({"k": k, "pool": [i for i, _ in final], "labels": labels, "A": A, "B": Bx, "C": C})
    info["near_duplicate_pool_photos_removed"] = n_conf
    info["same_country_negative_photos_available"] = len(same)
    return info, {"style": name, "kind": kind, "neighbors": sorted(neighbors), **info, "trials": trials}


index = {"seed": 0, "n_dev": n_dev, "styles": {}, "fine": {}, "ref_model": REF_MODEL,
         "dataset": {"buildings": len(dataset), "broad_buildings": len(chosen), "fine_buildings": len(fine_b)}}
for t in TARGETS:
    info, obj = make_set(t, "broad", lambda b, t=t: t in B[b]["styles"] and B[b]["role"] == "broad",
                         lambda b: B[b]["role"] == "broad", NEIGH[t], None)
    info["split"] = SPLIT[t]
    info["neighbors"] = sorted(NEIGH[t])
    index["styles"][t] = info
    if obj:
        save_trials(obj, f"data/splits/{SPLIT[t]}/{slug(t)}.json.gz")
    print(t, SPLIT[t], {k: info[k] for k in ("n_buildings", "example_buildings", "pool_buildings", "pool_positive_photos", "thin")}, flush=True)
ORD = {"doric": "doric", "ionic": "ionic", "corinthian": "corinthian"}
for f in FINE:
    if f in ORD:
        mem = lambda b, f=f: B[b]["role"] == "fine" and B[b]["order"] == f
        neg = lambda b, f=f: (B[b]["role"] == "fine" and B[b]["order"] in ("doric", "ionic", "corinthian") and B[b]["order"] != f) or (B[b]["role"] == "broad" and not (B[b]["styles"] & COLUMNED))
    elif f == "greek":
        mem = lambda b: B[b]["role"] == "fine" and B[b]["culture"] == "greek"
        neg = lambda b: (B[b]["role"] == "fine" and B[b]["culture"] == "roman") or (B[b]["role"] == "broad" and not (B[b]["styles"] & COLUMNED))
    else:
        mem = lambda b: B[b]["role"] == "fine" and B[b]["culture"] == "roman"
        neg = lambda b: (B[b]["role"] == "fine" and B[b]["culture"] == "greek") or (B[b]["role"] == "broad" and not (B[b]["styles"] & COLUMNED))
    info, obj = make_set(FINE_NAMES[f], "fine", mem, neg, set(), None)
    info["split"] = "fine"
    index["fine"][FINE_NAMES[f]] = info
    if obj:
        save_trials(obj, f"data/splits/fine/{slug(FINE_NAMES[f])}.json.gz")
    print(FINE_NAMES[f], {k: info[k] for k in ("n_buildings", "example_buildings", "pool_buildings", "pool_positive_photos", "thin")}, flush=True)
json.dump(index, open("data/splits/index.json", "w"), indent=1)
