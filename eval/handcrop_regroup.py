"""Sets of three made only from crops that passed the blind Opus check (data/v2/handcrop/check_dev/passed.json), three different building
groups per set, no crop used twice in a row (cell x style); the folder is unchanged.
  uv run handcrop_regroup.py   -> results/v2/handcrop_dev_passed_ref.json"""
import json
import random
from collections import defaultdict

ref = json.load(open("results/v2/handcrop_dev_ref.json"))
ok = json.load(open("data/v2/handcrop/check_dev/passed.json"))
rng = random.Random("handcrop-passed")
by = defaultdict(lambda: defaultdict(list))
for s in ref["sets"]:
    for e in s["examples"]:
        if ok.get(e["crop"]) == "yes":
            by[(s["cell"], s["style"])][e["group"]].append(e)
sets = []
for (cell, st), g in by.items():
    pools = {k: v[:] for k, v in g.items()}
    for v in pools.values():
        rng.shuffle(v)
    i = 0
    while True:
        avail = sorted([k for k, v in pools.items() if v], key=lambda k: (-len(pools[k]), k))
        if len(avail) < 3:
            break
        sets.append({"name": f"{cell} {st} p{i:02d}", "cell": cell, "style": st, "examples": [pools[k].pop() for k in avail[:3]]})
        i += 1
json.dump({"folder": ref["folder"], "names": ref["names"], "sets": sets}, open("results/v2/handcrop_dev_passed_ref.json", "w"), indent=1)
print(len(sets), "sets")
