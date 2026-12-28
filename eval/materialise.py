"""Step 3 (after the freeze): each held-out trial's pool as a folder of hard links (the browser test needs real files), plus the 1,000-photo folder for the speed check."""
import glob
import os
import random
import shutil
from pathlib import Path

from common import *

M = load_manifest()
root = Path("data/folders")
if root.exists():
    shutil.rmtree(root)
root.mkdir(parents=True)
n = 0
for f in sorted(glob.glob("data/splits/heldout/*.json.gz")):
    o = load_trials(f)
    for t in o["trials"]:
        d = root / f"{slug(o['style'])}_{t['k']:02d}"
        d.mkdir()
        for i in t["pool"]:
            ext = Path(M[i]["path"]).suffix
            os.link(os.path.abspath(M[i]["path"]), d / f"{i:05d}{ext}")
        n += 1
sp = root / "speed-1000"
sp.mkdir()
ext_rows = [r["i"] for r in M if r["kind"] == "exterior"]
random.Random(0).shuffle(ext_rows)
for i in ext_rows[:1000]:
    os.link(os.path.abspath(M[i]["path"]), sp / f"{i:05d}{Path(M[i]['path']).suffix}")
print(n, "trial folders and the speed folder written")
