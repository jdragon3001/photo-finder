import sys, numpy as np
import run
from common import *
from PIL import Image, ImageDraw
style=sys.argv[1]; model="dinov2-s"; E=run.emb(model); M=run.manifest()
o=load_trials(f"data/splits/heldout/{slug(style)}.json.gz" if len(sys.argv)<3 else sys.argv[2]); t=o["trials"][0]
pool=np.array(t["pool"]); lab=np.array(t["labels"]); Q=E[np.array(t["C"]["examples"])]
sc=run.scores_for("proto",Q,E[pool]); top=np.argsort(-sc)[:20]
sheet=Image.new("RGB",(5*204,4*204+210),"white"); d=ImageDraw.Draw(sheet)
for k,j in enumerate(top):
    r=M[pool[j]]; im=Image.open(r["path"]).convert("RGB").resize((200,200)); sheet.paste(im,((k%5)*204,(k//5)*204))
    d.rectangle([(k%5)*204,(k//5)*204,(k%5)*204+199,(k//5)*204+199],outline="green" if lab[j]==1 else "red",width=4)
    print(k,lab[j],r["building_id"],"|".join(sorted(r["styles_set"])),r["countries"])
for k,i in enumerate(t["C"]["examples"]): sheet.paste(Image.open(M[i]["path"]).convert("RGB").resize((200,200)),(k*204,4*204+5))
sheet.save(f"/tmp/claude-501/look_{slug(style)}.jpg"); print("examples:",[M[i]["styles"] for i in t["C"]["examples"]])
