import glob, numpy as np
import run
from common import *
E=run.emb("dinov2-b"); rng=np.random.default_rng(1)
def noisy(X,cos=0.9988):
    sig=np.sqrt(2*(1-cos)/X.shape[1]); Y=X+rng.normal(0,sig,X.shape); return Y/np.linalg.norm(Y,axis=1,keepdims=True)
for method in ("proto","protodiff"):
    ov=[]
    for f in sorted(glob.glob("data/splits/heldout/*.json.gz"))[:3]:
        for t in load_trials(f)["trials"][:3]:
            pool=np.array(t["pool"]); X=E[pool]; Xn=noisy(X)
            for s in "ABC":
                ex=np.array(t[s]["examples"]); Q=E[ex]; Qn=noisy(Q)
                a=set(run.rank_to_order(run.scores_for(method,Q,X))[:20]); b=set(run.rank_to_order(run.scores_for(method,Qn,Xn))[:20]); ov.append(len(a&b))
    print(method,"mean shared",np.mean(ov),"min",min(ov),"frac>=19",np.mean(np.array(ov)>=19))
