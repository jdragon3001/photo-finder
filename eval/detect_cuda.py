"""SAM 3 detail boxes on a CUDA machine, mirroring detect_web/details.html (the page's browser path) step by step, for long eval runs:
  python detect_cuda.py <list.txt> <out.jsonl> <prompt,prompt,...> [resample]
Same files (wW-Ww/sam3-ONNX vision_fp16 + detector), same 32 KB text constants, same input (photo decoded with its EXIF orientation as
createImageBitmap does, resized to 1008 x 1008, x / 127.5 - 1), same score (sigmoid(logit) x sigmoid(presence) >= 0.1), same rounding.
Writes the same JSON lines as details.html. Resumable: photos already in out.jsonl are skipped. Parity with the browser is checked by
details_parity.py before any of its output is used.
"""
import json
import os
import sys
import time

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

lst, out_fn, prompts = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
RES = {"bilinear": Image.BILINEAR, "bicubic": Image.BICUBIC, "lanczos": Image.LANCZOS, "box": Image.BOX}[sys.argv[4] if len(sys.argv) > 4 else "bilinear"]
here = os.path.dirname(os.path.abspath(__file__))
ort.preload_dlls()   # the CUDA and cuDNN libraries from the onnxruntime-gpu[cuda,cudnn] wheels
prov = [("CUDAExecutionProvider", {"device_id": 0}), "CPUExecutionProvider"]
vs = ort.InferenceSession(f"{here}/w/vision_fp16.onnx", providers=prov)
ds = ort.InferenceSession(f"{here}/w/detector.onnx", providers=prov)
T = {p: (np.fromfile(f"{here}/c/sam3_text_{p}.f32", np.float32).reshape(1, 32, 256), np.fromfile(f"{here}/c/sam3_mask_{p}.i64", np.int64).reshape(1, 32)) for p in prompts}
done = set()
if os.path.exists(out_fn):
    done = {json.loads(l)["id"] for l in open(out_fn) if l.strip()}
todo = [l.strip() for l in open(lst) if l.strip() and l.strip() not in done]
print(len(todo), "photos to detect", flush=True)
sig = lambda x: 1 / (1 + np.exp(-x))
fh = open(out_fn, "a")
t0 = time.time()
for n, pid in enumerate(todo):
    try:
        im = ImageOps.exif_transpose(Image.open(os.path.join(here, "img", pid))).convert("RGB")
    except Exception:
        fh.write(json.dumps({"id": pid, "fail": 1}) + "\n"); continue
    W, H = im.size
    a = np.asarray(im.resize((1008, 1008), RES), dtype=np.float32) / 127.5 - 1
    x = np.ascontiguousarray(a.transpose(2, 0, 1)[None])
    t1 = time.time()
    io = vs.io_binding()
    io.bind_cpu_input("pixel_values", x)
    for o in vs.get_outputs():
        io.bind_output(o.name, "cuda")
    vs.run_with_iobinding(io)
    feats = dict(zip([o.name for o in vs.get_outputs()], io.get_outputs()))
    msv = (time.time() - t1) * 1000
    boxes, msd = {}, []
    for p in prompts:
        t2 = time.time()
        di = ds.io_binding()
        for k in ("features_288", "features_144", "features_72"):
            di.bind_ortvalue_input(k, feats[k])
        di.bind_cpu_input("text_features", T[p][0])
        di.bind_cpu_input("text_mask", T[p][1])
        for o in ("pred_logits", "pred_boxes", "presence_logits"):
            di.bind_output(o, "cpu")
        for o in ("pred_masks", "semantic_seg"):
            di.bind_output(o, "cuda")
        ds.run_with_iobinding(di)
        res = dict(zip([o.name for o in ds.get_outputs()], di.copy_outputs_to_cpu()))
        lg = res["pred_logits"].astype(np.float64).ravel()
        bx = res["pred_boxes"].astype(np.float64).reshape(-1, 4)
        pr = sig(float(res["presence_logits"].ravel()[0]))
        s = sig(lg) * pr
        boxes[p] = [[round(b[0] * W, 1), round(b[1] * H, 1), round(b[2] * W, 1), round(b[3] * H, 1), round(float(sc), 4)] for b, sc in zip(bx, s) if sc >= 0.1]
        msd.append(round((time.time() - t2) * 1000))
    fh.write(json.dumps({"id": pid, "W": W, "H": H, "msv": round(msv), "msd": msd, "boxes": boxes}) + "\n")
    if n % 200 == 0:
        fh.flush()
        print(f"{n}/{len(todo)} {(time.time() - t0) / (n + 1):.3f} s/photo", flush=True)
fh.close()
print("done", len(todo), f"{(time.time() - t0) / max(1, len(todo)):.3f} s/photo", flush=True)
