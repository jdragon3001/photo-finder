"""Dev-only: how does precision grow with a bigger example set? n photos from distinct example-side buildings; prototype vs examples-vs-pool linear classifier."""
import sys, numpy as np
import run, evalvar
from sklearn.linear_model import LogisticRegression
def l2(x): return x/(np.linalg.norm(x,axis=-1,keepdims=True)+1e-12)
model=sys.argv[1]; E=run.emb(model); M=run.manifest(); TR=evalvar.TR
rng=np.random.default_rng(0)
def run_n(n_ex,method):
    P=[]
    for o in TR:
        st=o["style"]
        for t in o["trials"][::5]:
            pool=np.array(t["pool"]); right=np.array(t["labels"])==1
            pool_b={M[i]["building_id"] for i in pool[right]}
            cand=[r["i"] for r in M if r["kind"]=="exterior" and st in r["styles_set"] and r["building_id"] not in pool_b]
            byb={}
            for i in cand: byb.setdefault(M[i]["building_id"],[]).append(i)
            bl=list(byb); rng.shuffle(bl)
            ex=[]; k=0
            while len(ex)<n_ex and bl:
                b=bl[k%len(bl)]; k+=1
                ex.append(rng.choice(byb[b]))
            Q=l2(E[np.array(ex)]); X=l2(E[pool])
            if method=="proto": sc=X@l2(Q.mean(0))
            else:
                negs=rng.choice(len(X),min(1500,len(X)),replace=False)
                clf=LogisticRegression(C=1.0,max_iter=200,class_weight="balanced").fit(np.concatenate([Q,X[negs]]),np.r_[np.ones(len(Q)),np.zeros(len(negs))]); sc=clf.decision_function(X)
            P.append(right[np.argsort(-sc,kind="stable")[:20]].mean())
    return np.mean(P)
for n in (4,8,16,32):
    print(model,n,"proto %.3f"%run_n(n,"proto"),"classifier %.3f"%run_n(n,"clf"),flush=True)
