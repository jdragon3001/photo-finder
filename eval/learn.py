"""Dev-only: does a learned linear metric on frozen features transfer to unseen styles? Train on half of the dev styles, score on the other half (and vice versa)."""
import sys, glob, numpy as np, torch
import run, evalvar
from common import *
def l2(x): return x/(np.linalg.norm(x,axis=-1,keepdims=True)+1e-12)
model=sys.argv[1]; E=run.emb(model); M=run.manifest()
files=evalvar.files; TR=evalvar.TR; styles=[o["style"] for o in TR]
by={s:[] for s in styles}; bld={}
for r in M:
    if r["kind"]=="exterior" and r["role"]=="broad":
        for s in r["styles_set"]&set(styles): by[s].append(r["i"]); bld[r["i"]]=r["building_id"]
def train(tr_styles, epochs=300, lam=1.0, dim=None, temp=0.07, seed=0):
    torch.manual_seed(seed)
    idx=[i for s in tr_styles for i in by[s]]; y=torch.tensor([tr_styles.index(s) for s in tr_styles for i in by[s]])
    X=torch.tensor(l2(E[idx]),dtype=torch.float32); d=X.shape[1]
    W=torch.nn.Parameter(torch.eye(d)); opt=torch.optim.Adam([W],lr=1e-3)
    for ep in range(epochs):
        b=torch.randperm(len(X))[:512]; Z=torch.nn.functional.normalize(X[b]@W,dim=1); yy=y[b]
        S=Z@Z.T/temp; eye=torch.eye(len(b),dtype=torch.bool); S=S.masked_fill(eye,-1e9)
        pos=(yy[:,None]==yy[None,:])&~eye
        logp=S-torch.logsumexp(S,1,keepdim=True)
        loss=-(logp*pos).sum(1)/pos.sum(1).clamp(min=1)
        loss=loss.mean()+lam*((W-torch.eye(d))**2).sum()/d
        opt.zero_grad(); loss.backward(); opt.step()
    return W.detach().numpy()
def score_with(W, trials):
    R={s:[] for s in "ABC"}
    for o in trials:
        for t in o["trials"][::2]:
            pool=np.array(t["pool"]); right=np.array(t["labels"])==1; X=l2(E[pool]@W)
            for s in "ABC":
                sc=run.scores_for("proto",l2(E[np.array(t[s]["examples"])]@W),X)
                R[s].append(right[np.argsort(-sc,kind="stable")[:20]].mean())
    return {s:float(np.mean(v)) for s,v in R.items()}
if __name__=="__main__":
    halves=[[i for i in range(len(styles)) if i%2==k] for k in (0,1)]
    for lam in (0.0,0.1,1.0):
      for ep in (100,400):
        out={s:[] for s in "ABC"}
        for k in (0,1):
            W=train([styles[i] for i in halves[k]],epochs=ep,lam=lam)
            r=score_with(W,[TR[i] for i in halves[1-k]])
            for s in "ABC": out[s].append(r[s])
        m={s:np.mean(v) for s,v in out.items()}
        print(f"{model} lam {lam} ep {ep} A {m['A']:.3f} B {m['B']:.3f} C {m['C']:.3f} mean {np.mean(list(m.values())):.3f}",flush=True)
