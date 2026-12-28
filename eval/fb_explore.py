"""Dev-only: feedback variants. before = ranks 21-40 of the first ranking; after = top 20 of the re-scored unjudged photos."""
import sys, glob, numpy as np
import run, evalvar
from common import *
from sklearn.linear_model import LogisticRegression
model=sys.argv[1]; E=run.emb(model); n=run.normalize
def fb(kind,Q,X,top,right_top,base_method):
    yes=X[top[right_top]]; no=X[top[~right_top]]
    P=np.concatenate([Q,yes]) if len(yes) else Q
    if kind.startswith("rocchio"):
        q=n(P.mean(0)); 
        if len(no): q=n(q-0.5*n(no.mean(0)))
        s=X@q
    elif kind.startswith("lr"):
        rng=np.random.default_rng(0); bg=X[rng.choice(len(X),300,replace=False)]
        Xt=np.concatenate([P,no,bg]); y=np.r_[np.ones(len(P)),np.zeros(len(no)+len(bg))]
        w=np.r_[np.ones(len(P))*3,np.ones(len(no))*3,np.ones(len(bg))*0.3]
        C=float(kind.split("C")[1].split("_")[0]) if "C" in kind else 1.0
        clf=LogisticRegression(C=C,max_iter=300).fit(Xt,y,sample_weight=w); s=clf.decision_function(X)
        s=(s-s.mean())/s.std()*0.1+X@n(P.mean(0))  # blend with prototype for stability
    if kind.endswith("diff"): s=run.diffuse(X,s)
    return s
res={}
for f in sorted(glob.glob("data/splits/dev/*.json.gz"))[::1]:
    o=load_trials(f)
    for t in o["trials"][::4]:
        pool=np.array(t["pool"]); right=np.array(t["labels"])==1; X=E[pool]
        for s in "ABC":
            Q=E[np.array(t[s]["examples"])]
            order=run.rank_to_order(run.scores_for("protodiff" if "diff" in sys.argv[2] else "proto",Q,X)); top=order[:20]
            res.setdefault("before",[]).append(right[order[20:40]].mean())
            for kind in ("rocchio","rocchio_diff","lr C1_diff","lr C10_diff","lr C1"):
                s2=fb(kind,Q,X,top,right[top],None); s2[top]=-9e9; o2=run.rank_to_order(s2)
                res.setdefault(kind,[]).append(right[o2[:20]].mean())
for k,v in res.items(): print(model,k,round(float(np.mean(v)),3))
