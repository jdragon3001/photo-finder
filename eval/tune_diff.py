import sys, numpy as np
import run, evalvar, explore3_lib as L
from common import *
E=run.emb("dinov2-s"); L.E=E
def l2(x): return x/(np.linalg.norm(x,axis=-1,keepdims=True)+1e-12)
proto=lambda Xp,Q: Xp@l2(Q.mean(0))
def cfg(name,fn):
    R={s:[] for s in "ABC"}
    for o in evalvar.TR:
        for t in o["trials"][::3]:
            pool=np.array(t["pool"]); right=np.array(t["labels"])==1; Xp=l2(E[pool])
            for s in "ABC":
                sc=fn(Xp,l2(E[np.array(t[s]["examples"])])); R[s].append(right[np.argsort(-sc,kind="stable")[:20]].mean())
    m={s:np.mean(v) for s,v in R.items()}; print(f"{name:32s} A {m['A']:.3f} B {m['B']:.3f} C {m['C']:.3f} mean {np.mean(list(m.values())):.3f}",flush=True)
for top in (200,500,1000):
  for k in (3,5,8):
    for a in (0.8,0.9):
      cfg(f"diff top={top} k={k} a={a}",lambda Xp,Q,top=top,k=k,a=a: L.diffuse(Xp,proto(Xp,Q),top=top,k=k,alpha=a))
