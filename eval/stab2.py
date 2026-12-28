import glob, numpy as np
import run, evalvar
from common import *
E=run.emb("dinov2-b"); rng=np.random.default_rng(1)
def l2(x): return x/np.linalg.norm(x,axis=1,keepdims=True)
def noisy(X,cos=0.9988):
    sig=np.sqrt(2*(1-cos)/X.shape[1]); return l2(X+rng.normal(0,sig,X.shape))
def diff(X,s0,top=500,k=3,alpha=0.9,p=1.0,temp=10,iters=10):
    cand=np.argsort(-s0,kind="stable")[:top]; Xc=X[cand]; S=Xc@Xc.T; np.fill_diagonal(S,-1)
    nn=np.argsort(-S,1)[:,:k]; A=np.zeros_like(S); r=np.arange(top)[:,None]; A[r,nn]=np.maximum(S[r,nn],0)**p
    A=(A+A.T)/2; d=A.sum(1)+1e-9; A=A/np.sqrt(d[:,None]*d[None,:])
    y=np.exp((s0[cand]-s0[cand].max())*temp); y/=y.sum(); f=y.copy()
    for _ in range(iters): f=alpha*A@f+(1-alpha)*y
    out=np.full(len(X),-1e9); out[cand]=f+1e-3*s0[cand]; return out
cfgs={"k20 p8":dict(k=20,p=8),"k30 p8":dict(k=30,p=8),"k30 p16":dict(k=30,p=16),"k50 p16":dict(k=50,p=16),"k20 p8 top1000":dict(k=20,p=8,top=1000),"k30 p16 a.95":dict(k=30,p=16,alpha=0.95),"k30 p16 t20":dict(k=30,p=16,temp=20)}
for name,kw in cfgs.items():
    ov=[];acc=[]
    for f in sorted(glob.glob("data/splits/dev/*.json.gz"))[::2]:
        for t in load_trials(f)["trials"][:4]:
            pool=np.array(t["pool"]); X=E[pool]; Xn=noisy(X); right=np.array(t["labels"])==1
            for s in "ABC":
                Q=E[np.array(t[s]["examples"])]; Qn=noisy(Q)
                sc=lambda X_,Q_: X_@l2(Q_.mean(0)[None])[0] if kw is None else diff(X_,X_@l2(Q_.mean(0)[None])[0],**kw)
                a=np.argsort(-sc(X,Q),kind="stable")[:20]; b=np.argsort(-sc(Xn,Qn),kind="stable")[:20]
                ov.append(len(set(a)&set(b))); acc.append(right[a].mean())
    print(f"{name:12s} acc {np.mean(acc):.3f} shared {np.mean(ov):.2f} frac>=19 {np.mean(np.array(ov)>=19):.2f}",flush=True)
