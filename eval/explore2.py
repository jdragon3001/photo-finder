"""Dev-only exploration: ensembles and pseudo-relevance query expansion."""
import glob, sys, numpy as np
import run
from common import *
models=sys.argv[1].split("+")
Es=[run.emb(m) for m in models]
files=sorted(glob.glob("data/splits/dev/*.json.gz"))
def l2(x): return x/(np.linalg.norm(x,axis=-1,keepdims=True)+1e-12)
def p20(sc,right): return float(right[np.argsort(-sc,kind="stable")[:20]].mean())
def score_ens(idx_q, pool, qe=0, qa=1.0, rounds=1):
    Xs=[l2(E[pool]) for E in Es]; Qs=[l2(E[idx_q]) for E in Es]
    def sc(Qs):
        return sum(X@l2(Q.mean(0)) for X,Q in zip(Xs,Qs))/len(Xs)
    s=sc(Qs)
    for _ in range(rounds):
        if qe:
            top=np.argsort(-s)[:qe]
            Qs=[np.concatenate([Q,qa*X[top]]) if False else (Q.sum(0)+qa*X[top].sum(0))[None] for X,Q in zip(Xs,Qs)]
            Qs=[q/ (np.linalg.norm(q,axis=-1,keepdims=True)) for q in Qs]
            s=sc(Qs)
    return s
cfgs=[("base",dict()),("qe5",dict(qe=5)),("qe10",dict(qe=10)),("qe20",dict(qe=20)),("qe10 a.5",dict(qe=10,qa=0.5)),("qe10 r2",dict(qe=10,rounds=2))]
for name,kw in cfgs:
    R={s:[] for s in "ABC"}
    for f in files:
        o=load_trials(f)
        for t in o["trials"][::2]:
            pool=np.array(t["pool"]); right=np.array(t["labels"])==1
            for s in "ABC":
                R[s].append(p20(score_ens(np.array(t[s]["examples"]),pool,**kw),right))
    m={s:np.mean(v) for s,v in R.items()}
    print(f"{'+'.join(models):28s} {name:10s} A {m['A']:.3f} B {m['B']:.3f} C {m['C']:.3f} mean {np.mean(list(m.values())):.3f}",flush=True)
