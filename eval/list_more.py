"""Round 2 of step 1c: buildings that kept only 2 or 3 clean exterior photos get the next 10 files of the same (seeded) shuffle of their Commons category."""
import json, random, shutil
from concurrent.futures import ThreadPoolExecutor
import list_files as lf

V = json.load(open("data/raw/photo_verdicts.json"))
L = json.load(open("data/raw/listing.json"))
plan = {b["q"]: b for b in json.load(open("data/raw/sampled_buildings.json"))}
kept = {}
for k, v in V.items():
    if v["kind"] == "exterior":
        b = k.split("|", 1)[1]
        kept[b] = kept.get(b, 0) + v["keep"]
todo = [b for b, n in kept.items() if n in (2, 3) and b in plan]
print(len(todo), "buildings get more photos", flush=True)


def more(q):
    p = plan[q]
    rng = random.Random(f"{q}")
    try:
        files = lf.gen_files(p["cat"])
        rng.shuffle(files)
        used = {f["title"] for f in L[q]["exterior"]}
        return q, [f for f in files[10:20] if f["title"] not in used]
    except Exception as e:
        return q, []

shutil.copy("data/raw/listing.json", "data/raw/listing_round1.json")
add = {}
with ThreadPoolExecutor(4) as ex:
    for i, (q, fs) in enumerate(ex.map(more, todo)):
        add[q] = fs
        if i % 100 == 0: print(i, flush=True)
for q, fs in add.items():
    L[q]["exterior"] = L[q]["exterior"] + fs
json.dump(add, open("data/raw/listing_more.json", "w"))
json.dump(L, open("data/raw/listing.json", "w"))
print("added", sum(len(v) for v in add.values()), "photos")
