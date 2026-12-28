import sys, numpy as np
import run, evalvar
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
def l2(x): return x/(np.linalg.norm(x,axis=-1,keepdims=True)+1e-12)
M=run.manifest(); styles=[o["style"] for o in evalvar.TR]
rows=[r for r in M if r["kind"]=="exterior" and r["role"]=="broad" and len(r["styles_set"]&set(styles))==1]
y=np.array([list(r["styles_set"]&set(styles))[0] for r in rows]); g=np.array([r["building_id"] for r in rows]); idx=[r["i"] for r in rows]
for model in sys.argv[1:]:
    X=l2(run.emb(model)[idx]); acc=[]
    for tr,te in GroupKFold(4).split(X,y,g):
        clf=LogisticRegression(C=10,max_iter=300).fit(X[tr],y[tr]); acc.append(clf.score(X[te],y[te]))
    print(model,len(rows),"16-way building-held-out accuracy",round(np.mean(acc),3),flush=True)
