"""Step 5/10 exploration on DEV styles only (held-out never touched). Supervised transforms are trained on one half of the dev styles and scored on the other half."""
import glob, sys, numpy as np
import run
from common import *
split="dev"
model=sys.argv[1]
E=run.emb(model); M=run.manifest()
files=sorted(glob.glob(f"data/splits/{split}/*.json.gz"))
trials={f:load_trials(f) for f in files}
styles=[trials[f]["style"] for f in files]
# photos per style for training (exterior photos of buildings carrying that style)
by={s:[] for s in styles}
for r in M:
    if r["kind"]=="exterior" and r["role"]=="broad":
        for s in r["styles_set"]:
            pass
import json
sel=json.load(open("data/raw/selected.json"))
from styles_config import STYLES
q2s={q:n for n,qs in STYLES.items() for q in qs}
for r in M:
    if r["kind"]=="exterior":
        for s in r["styles_set"] & set(styles):
            by[s].append(r["i"])
def l2(x): return x/(np.linalg.norm(x,axis=-1,keepdims=True)+1e-12)
def fit(train_styles, alpha, mode):
    idx=[i for s in train_styles for i in by[s]]; lab=np.array([s for s in train_styles for i in by[s]])
    X=l2(E[idx]); mu=X.mean(0)
    Xc=X-mu
    d=X.shape[1]
    Sw=np.zeros((d,d)); Sb=np.zeros((d,d))
    for s in train_styles:
        Xs=Xc[lab==s]; m=Xs.mean(0)
        Sw+=(Xs-m).T@(Xs-m); Sb+=len(Xs)*np.outer(m,m)
    Sw/=len(Xc); Sb/=len(Xc)
    Sw+=alpha*np.trace(Sw)/d*np.eye(d)
    w,V=np.linalg.eigh(Sw); Wi=V@np.diag(w**-0.5)@V.T
    if mode=="wccn": return mu,Wi
    # lda: after whitening by Sw, top-k eigen of Sb
    A=Wi@Sb@Wi; w2,V2=np.linalg.eigh(A); k=int(mode[3:]) if mode.startswith("lda") else d
    P=V2[:,::-1][:,:k]
    return mu,Wi@P
def evalset(fs, T, method="proto"):
    res={s:[] for s in "ABC"}
    for f in fs:
        o=trials[f]
        for t in o["trials"]:
            pool=np.array(t["pool"]); right=np.array(t["labels"])==1
            X=T(E[pool],pool)
            for s in "ABC":
                Q=T(E[np.array(t[s]["examples"])],None)
                res[s].append(score_p20(run.scores_for(method,Q,X),right))
    return {s:float(np.mean(v)) for s,v in res.items()}
def score_p20(sc,right):
    return float(right[np.argsort(-sc,kind="stable")[:20]].mean())
def base(X,p): return X
def center(X,p): return l2(X-CENTER[0])
def mk(mu,W):
    return lambda X,p: l2((l2(X)-mu)@W)
halves=[[i for i in range(len(styles)) if i%2==k] for k in (0,1)]
def run_cfg(name,make):
    out={"A":[],"B":[],"C":[]}
    for k in (0,1):
        tr=[styles[i] for i in halves[k]]; te=[files[i] for i in halves[1-k]]
        T=make(tr,te)
        r=evalset(te,T)
        for s in "ABC": out[s].append(r[s])
    m={s:np.mean(v) for s,v in out.items()}
    print(f"{model:10s} {name:22s} A {m['A']:.3f} B {m['B']:.3f} C {m['C']:.3f} mean {np.mean(list(m.values())):.3f}",flush=True)
    return m
if __name__=="__main__":
    run_cfg("base",lambda tr,te: base)
    allidx=np.concatenate([np.array(by[s]) for s in styles])
    CENTER=[l2(E[allidx]).mean(0)]
    run_cfg("center(all dev mean)",lambda tr,te: (lambda X,p: l2(l2(X)-CENTER[0])))
    for a in (0.01,0.1,1.0):
        run_cfg(f"wccn a={a}",lambda tr,te,a=a: mk(*fit(tr,a,"wccn")))
    for k in (8,16,32,64):
        run_cfg(f"lda{k} a=0.1",lambda tr,te,k=k: mk(*fit(tr,0.1,f"lda{k}")))
