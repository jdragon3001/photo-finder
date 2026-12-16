"""Dev-only upper-bound probe: a one-vs-rest linear classifier trained on ALL example-side exterior photos of every dev style (many buildings, with negatives from the other dev styles), scored on trial pools."""
import sys, numpy as np
import run, evalvar
from sklearn.linear_model import LogisticRegression
def l2(x): return x/(np.linalg.norm(x,axis=-1,keepdims=True)+1e-12)
model=sys.argv[1]; E=l2(run.emb(model)); M=run.manifest(); TR=evalvar.TR; styles=[o["style"] for o in TR]
P={}
for o in TR:
    st=o["style"]
    for t in o["trials"][::10]:
        pool=np.array(t["pool"]); right=np.array(t["labels"])==1
        pool_b={M[i]["building_id"] for i in pool if M[i]["building_id"]}
        tr=[r for r in M if r["kind"]=="exterior" and r["role"]=="broad" and r["building_id"] not in pool_b and r["styles_set"]&set(styles)]
        y=np.array([st in r["styles_set"] for r in tr]); X=E[[r["i"] for r in tr]]
        clf=LogisticRegression(C=10,max_iter=300,class_weight="balanced").fit(X,y); sc=clf.decision_function(E[pool])
        P.setdefault(st,[]).append(right[np.argsort(-sc)[:20]].mean())
for s,v in P.items(): print(f"{s:22s} {np.mean(v):.2f}  (train photos pos {y.sum()}/{len(y)})")
print("mean",np.mean([np.mean(v) for v in P.values()]))
