import glob,sys,numpy as np
import run
from common import *
model=sys.argv[1]; E=run.emb(model)
tot=np.zeros(5); n=0; by={}
for f in sorted(glob.glob("data/splits/dev/*.json.gz")):
    o=load_trials(f); st=o["style"]; c=np.zeros(5); m=0
    for t in o["trials"]:
        pool=np.array(t["pool"]); lab=np.array(t["labels"]); X=E[pool]
        Q=E[np.array(t["C"]["examples"])]
        order=run.rank_to_order(run.scores_for("proto",Q,X))[:20]
        for l in lab[order]: c[l]+=1
        m+=20
        # pool composition
    comp=np.bincount(lab,minlength=5)
    print(f"{st:22s} top20 mix wrong/right/len/int/everyday:",np.round(c/m,2),"pool:",comp)
    tot+=c; n+=m
print("ALL",np.round(tot/n,3))
