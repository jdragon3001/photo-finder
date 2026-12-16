"""Dev-only: score feature variants (and concatenations) with the prototype method."""
import glob, sys, numpy as np
import run
from common import *
def l2(x): return x/(np.linalg.norm(x,axis=-1,keepdims=True)+1e-12)
files=sorted(glob.glob("data/splits/dev/*.json.gz")); TR=[load_trials(f) for f in files]
def score(E, trials_step=2):
    R={s:[] for s in "ABC"}
    for o in TR:
        for t in o["trials"][::trials_step]:
            pool=np.array(t["pool"]); right=np.array(t["labels"])==1; X=E[pool]
            for s in "ABC":
                sc=run.scores_for("proto",E[np.array(t[s]["examples"])],X)
                R[s].append(right[np.argsort(-sc,kind="stable")[:20]].mean())
    return {s:float(np.mean(v)) for s,v in R.items()}
if __name__=="__main__":
    for model in sys.argv[1:]:
        V=np.load(f"cache/var_{model}.npz")
        for k in V.files:
            r=score(V[k]); print(f"{model} {k:6s} A {r['A']:.3f} B {r['B']:.3f} C {r['C']:.3f} mean {np.mean(list(r.values())):.3f}",flush=True)
