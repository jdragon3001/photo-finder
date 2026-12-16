"""Step 5: choose the model on DEVELOPMENT styles only. Runs every model x method through run.py --select, writes results/model-selection.md.

Rule (from the plan): the best mean strict top-20 precision on dev styles, averaged over shapes A, B, C wins; within 0.01 the smaller fp16 ONNX wins;
the model must fit the browser size limit (fp16 ONNX <= 150 MB). Models above the limit are scored and reported, not eligible.
winner.txt is written as one token `model:method`.
"""
import json
import numpy as np
import run

MODELS = ["clip-b32", "clip-b16", "siglip2-b16", "dinov2-s", "dinov2-b", "mobileclip2-s0"]
METHODS = ["proto", "max", "protoknn"]
FP16_MB = {"dinov2-s": 44, "clip-b32": 176, "clip-b16": 172, "siglip2-b16": 186, "dinov2-b": 172, "mobileclip2-s0": 60}
LIMIT = 150

rows = []
for m in MODELS:
    for me in METHODS:
        out = run.evaluate("dev", m, me)
        per = {s: float(np.mean([out[st]["shapes"][s]["p20"]["mean"] for st in out])) for s in "ABC"}
        worst = min(out[st]["shapes"][s]["p20"]["mean"] for st in out for s in "ABC")
        rows.append(dict(model=m, method=me, mean=float(np.mean(list(per.values()))), per=per, worst=float(worst), mb=FP16_MB[m]))
        print(rows[-1], flush=True)
rows.sort(key=lambda r: -r["mean"])
elig = [r for r in rows if r["mb"] <= LIMIT]
best = elig[0]
close = [r for r in elig if best["mean"] - r["mean"] <= 0.01]
win = sorted(close, key=lambda r: (r["mb"], -r["mean"]))[0]
open("results/winner.txt", "w").write(f"{win['model']}:{win['method']}")
L = ["# Model selection (development styles only)", "",
     f"Winner: **{win['model']}:{win['method']}** (fp16 ONNX about {win['mb']} MB). Rule: best mean strict top-20 precision over shapes A, B, C among models whose fp16 ONNX is at most {LIMIT} MB; within 0.01 the smaller model wins.", "",
     "| model | method | fp16 MB | eligible | mean P@20 | A | B | C | worst style/shape |", "|---|---|---|---|---|---|---|---|---|"]
for r in rows:
    L.append(f"| {r['model']} | {r['method']} | {r['mb']} | {'yes' if r['mb'] <= LIMIT else 'no (over limit)'} | {r['mean']:.4f} | {r['per']['A']:.3f} | {r['per']['B']:.3f} | {r['per']['C']:.3f} | {r['worst']:.3f} |")
open("results/model-selection.md", "w").write("\n".join(L) + "\n")
json.dump(rows, open("results/model-selection.json", "w"), indent=1)
print("winner", win)
