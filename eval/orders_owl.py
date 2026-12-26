"""Idea 3 of the capitals brief: an open-licence detector (OWLv2 base, Apache-2.0) finds column capitals, and each crop is embedded with
the shipped dinov2-b so a search can compare capitals with capitals.

  uv run orders_owl.py <set> [limit]    set = orders | dev  -> cache/owl_<set>.npz
     ids, crops: n x K x d (dinov2-b CLS of the K best capital boxes at 224 px, zero rows when fewer), score: n x K, secs: seconds/photo
The detector's text query is fixed ("a capital of a column"); users never type anything.
"""
import csv
import sys
import time

import numpy as np
import torch
from PIL import Image

import embed

K = 4
QUERIES = ["a capital of a column", "the top of a column"]


@torch.no_grad()
def main(which, limit=None):
    from transformers import AutoModel, Owlv2ForObjectDetection, Owlv2Processor
    rows = list(csv.DictReader(open("data/v2/orders/photos.csv" if which == "orders" else "data/v2/manifest.csv")))
    rows = rows[:limit] if limit else rows
    proc = Owlv2Processor.from_pretrained("google/owlv2-base-patch16-ensemble")
    det = Owlv2ForObjectDetection.from_pretrained("google/owlv2-base-patch16-ensemble").eval().to(embed.DEV)
    dino = AutoModel.from_pretrained("facebook/dinov2-base").eval().to(embed.DEV)
    spec = dict(embed.SPECS["dinov2-b"]) if "dinov2-b" in embed.SPECS else dict(embed.SPECS["dinov2-b-448"], size=224, mode="crop256")
    mean, std = np.array(spec["mean"], np.float32), np.array(spec["std"], np.float32)
    ids, crops, scores = [], [], []
    t0 = time.time()
    for n, r in enumerate(rows):
        im = Image.open(r["path"]).convert("RGB")
        inp = proc(text=[QUERIES], images=im, return_tensors="pt").to(embed.DEV)
        out = det(**inp)
        W = max(im.size)  # OWLv2 pads to a square of the longest side
        res = proc.image_processor.post_process_object_detection(out, threshold=0.05, target_sizes=torch.tensor([[W, W]]).to(embed.DEV))[0]
        order = torch.argsort(res["scores"], descending=True)
        boxes, sc = [], []
        for i in order.tolist():
            b = res["boxes"][i].tolist()
            if any(_iou(b, bb) > 0.5 for bb in boxes):
                continue
            boxes.append(b)
            sc.append(float(res["scores"][i]))
            if len(boxes) == K:
                break
        v = np.zeros((K, 768), np.float16)
        if boxes:
            xs = []
            for b in boxes:
                x0, y0, x1, y1 = b
                pw, ph = 0.15 * (x1 - x0), 0.15 * (y1 - y0)
                c = im.crop((max(0, x0 - pw), max(0, y0 - ph), min(im.width, x1 + pw), min(im.height, y1 + ph))).resize((224, 224), Image.BICUBIC)
                a = (np.asarray(c, np.float32) / 255.0 - mean) / std
                xs.append(torch.from_numpy(a.transpose(2, 0, 1)))
            h = dino(pixel_values=torch.stack(xs).to(embed.DEV)).last_hidden_state[:, 0]
            v[:len(boxes)] = torch.nn.functional.normalize(h, dim=-1).cpu().numpy()
        ids.append(r["photo_id"] + "|" + r["building_id"])
        crops.append(v)
        scores.append(sc + [0.0] * (K - len(sc)))
        if n % 200 == 0:
            print(which, n, len(rows), f"{(time.time() - t0) / (n + 1):.2f} s/photo", flush=True)
    secs = (time.time() - t0) / len(rows)
    np.savez(f"cache/owl_{which}.npz", ids=np.array(ids), crops=np.stack(crops), score=np.array(scores, np.float32), secs=secs)
    print("done", len(rows), f"{secs:.2f} s/photo")


def _iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    i = ix * iy
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i + 1e-9)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else None)
