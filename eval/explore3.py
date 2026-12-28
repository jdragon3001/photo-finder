"""Dev-only: pool-whitened scoring, pool-as-negatives classifier, and graph diffusion rerank."""
import sys, numpy as np
import run, evalvar
from common import *
def l2(x): return x/(np.linalg.norm(x,axis=-1,keepdims=True)+1e-12)
model=sys.argv[1]; E=run.emb(model); TR=evalvar.TR
def whiten_score(Xp,Q,lam):
    mu=Xp.mean(0); C=np.cov((Xp-mu).T); d=C.shape[0]
    C=C+lam*np.trace(C)/d*np.eye(d)
    w=np.linalg.solve(C,(l2(Q.mean(0))-mu)); return (Xp-mu)@w
def lr_score(Xp,Q,lam,steps=60):
    # ridge-LDA == linear classifier examples vs pool; closed form
    mu=Xp.mean(0); C=np.cov((Xp-mu).T); d=C.shape[0]; C=C+lam*np.trace(C)/d*np.eye(d)
    # positives: examples individually (n small) -> direction = C^-1 (mean_q - mu)
    return whiten_score(Xp,Q,lam)
def diffuse(X,s0,top=300,k=10,alpha=0.8,iters=10):
    cand=np.argsort(-s0)[:top]; Xc=X[cand]; S=Xc@Xc.T; np.fill_diagonal(S,-1)
    nn=np.argsort(-S,1)[:,:k]; A=np.zeros_like(S)
    rows=np.arange(top)[:,None]; A[rows,nn]=np.maximum(S[rows,nn],0)
    A=(A+A.T)/2; dgn=A.sum(1)+1e-9; A=A/np.sqrt(dgn[:,None]*dgn[None,:])
    y=np.exp((s0[cand]-s0[cand].max())*10) ; y/=y.sum(); f=y.copy()
    for _ in range(iters): f=alpha*A@f+(1-alpha)*y
    out=np.full(len(X),-1e9); out[cand]=f+1e-3*s0[cand]; return out
def run_cfg(name,fn,step=3):
    R={s:[] for s in "ABC"}
    for o in TR:
        for t in o["trials"][::step]:
            pool=np.array(t["pool"]); right=np.array(t["labels"])==1; Xp=l2(E[pool])
            for s in "ABC":
                Q=l2(E[np.array(t[s]["examples"])]); sc=fn(Xp,Q)
                R[s].append(right[np.argsort(-sc,kind="stable")[:20]].mean())
    m={s:np.mean(v) for s,v in R.items()}
    print(f"{model} {name:28s} A {m['A']:.3f} B {m['B']:.3f} C {m['C']:.3f} mean {np.mean(list(m.values())):.3f}",flush=True)
proto=lambda Xp,Q: Xp@l2(Q.mean(0))
run_cfg("proto",proto)
for lam in (0.01,0.1,1.0): run_cfg(f"poolwhiten lam={lam}",lambda Xp,Q,lam=lam: whiten_score(Xp,Q,lam))
for k,a in ((10,0.8),(10,0.5),(5,0.8),(20,0.9)):
    run_cfg(f"diffuse k={k} a={a}",lambda Xp,Q,k=k,a=a: diffuse(Xp,proto(Xp,Q),k=k,alpha=a))
