"""Reference face pipeline: the same steps the phone app runs natively, in numpy.

Used to check the Swift and Kotlin code: run both on the same photos and the
face fingerprints should agree. Usage:
  python reference.py MODELS_DIR OUT.json PHOTO... [--refs REF...]
"""

import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

DET_SIDE = 1024
CROP_FULL_BELOW = 112   # a face narrower than this on the 1024 copy is cut from a sharper copy
FULL_SIDE = 4096
CONF, NMS_IOU = 0.6, 0.4
TEMPLATE = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366],
                     [41.5493, 92.3655], [70.7299, 92.2041]])


def load(path, side):
    img = Image.open(path)
    img.draft("RGB", (side, side))
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((side, side), Image.Resampling.BILINEAR, reducing_gap=None)
    return np.asarray(img)


def priors(h, w):
    out = []
    for step, sizes in [(8, [16, 32]), (16, [64, 128]), (32, [256, 512])]:
        fh, fw = math.ceil(h / step), math.ceil(w / step)
        for i in range(fh):
            for j in range(fw):
                for s in sizes:
                    out.append([(j + 0.5) * step / w, (i + 0.5) * step / h, s / w, s / h])
    return np.array(out, dtype=np.float32)


def iou(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = w * h
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)


class Pipeline:
    def __init__(self, models, square):
        so = ort.SessionOptions()
        so.log_severity_level = 3
        prov = [("CoreMLExecutionProvider", {"ModelFormat": "MLProgram", "MLComputeUnits": "ALL"}),
                "CPUExecutionProvider"] if square else ["CPUExecutionProvider"]
        det = "det1024.onnx" if square else "retinaface_r34.fp16.onnx"
        rec = "rec1.onnx" if square else "tface_ir50.fp16.onnx"
        self.det = ort.InferenceSession(str(Path(models) / det), so, providers=prov)
        self.rec = ort.InferenceSession(str(Path(models) / rec), so, providers=prov)
        self.square = square
        self.priors = {}

    def detect(self, img):
        h, w = img.shape[:2]
        if self.square:
            H = W = DET_SIDE
        else:
            H, W = math.ceil(h / 32) * 32, math.ceil(w / 32) * 32
        x = np.zeros((1, 3, H, W), np.float32)
        x[0, :, :h, :w] = img[:, :, ::-1].transpose(2, 0, 1)
        x[0, 0] -= 104
        x[0, 1] -= 117
        x[0, 2] -= 123
        loc, conf, lm = self.det.run(None, {"input": x})
        loc, conf, lm = loc[0], conf[0], lm[0]
        if (H, W) not in self.priors:
            self.priors[(H, W)] = priors(H, W)
        p = self.priors[(H, W)]
        found = []
        for a in np.nonzero(conf[:, 1] >= CONF)[0]:
            px, py, pw, ph = p[a]
            cx, cy = px + loc[a, 0] * 0.1 * pw, py + loc[a, 1] * 0.1 * ph
            bw, bh = pw * math.exp(loc[a, 2] * 0.2), ph * math.exp(loc[a, 3] * 0.2)
            box = [(cx - bw / 2) * W, (cy - bh / 2) * H, (cx + bw / 2) * W, (cy + bh / 2) * H]
            marks = [[(px + lm[a, m * 2] * 0.1 * pw) * W, (py + lm[a, m * 2 + 1] * 0.1 * ph) * H] for m in range(5)]
            found.append((float(conf[a, 1]), box, marks))
        found.sort(key=lambda f: -f[0])
        kept = []
        for f in found:
            if all(iou(k[1], f[1]) <= NMS_IOU for k in kept):
                kept.append(f)
        return kept

    @staticmethod
    def align(src, marks):
        """112x112 crop: each output pixel averages k*k bilinear samples of the source."""
        m = np.array(marks, np.float64)
        sm, dm = m.mean(0), TEMPLATE.mean(0)
        a_, b_ = m - sm, TEMPLATE - dm
        den = (a_ ** 2).sum()
        a = (a_[:, 0] * b_[:, 0] + a_[:, 1] * b_[:, 1]).sum() / den
        b = (a_[:, 0] * b_[:, 1] - a_[:, 1] * b_[:, 0]).sum() / den
        tx, ty = dm[0] - (a * sm[0] - b * sm[1]), dm[1] - (b * sm[0] + a * sm[1])
        # inverse of [[a,-b,tx],[b,a,ty]]
        s2 = a * a + b * b
        ia, ib = a / s2, -b / s2
        scale = 1 / math.sqrt(s2)  # source pixels per crop pixel
        k = min(8, max(1, math.ceil(scale)))
        h, w = src.shape[:2]
        srcf = src.astype(np.float32)
        out = np.zeros((112, 112, 3), np.float32)
        offs = (np.arange(k) + 0.5) / k
        oy, ox = np.meshgrid(np.arange(112), np.arange(112), indexing="ij")
        for sy in offs:
            for sx in offs:
                u, v = ox + sx - tx, oy + sy - ty
                X, Y = ia * u - ib * v - 0.5, ib * u + ia * v - 0.5
                x0, y0 = np.floor(X).astype(int), np.floor(Y).astype(int)
                fx, fy = (X - x0)[..., None], (Y - y0)[..., None]

                def px(yy, xx):
                    ok = (xx >= 0) & (xx < w) & (yy >= 0) & (yy < h)
                    v_ = srcf[np.clip(yy, 0, h - 1), np.clip(xx, 0, w - 1)]
                    return v_ * ok[..., None]

                out += (px(y0, x0) * (1 - fx) * (1 - fy) + px(y0, x0 + 1) * fx * (1 - fy)
                        + px(y0 + 1, x0) * (1 - fx) * fy + px(y0 + 1, x0 + 1) * fx * fy)
        return out / (k * k)

    def embed(self, crop):
        x = ((crop - 127.5) / 127.5).transpose(2, 0, 1)[None].astype(np.float32)
        e = self.rec.run(None, {"input": x})[0][0]
        return e / np.linalg.norm(e)

    def analyse(self, path, reference=False):
        img = load(path, DET_SIDE)
        faces = self.detect(img)
        src, k = img, 1.0
        if not faces and reference:
            h, w = img.shape[:2]
            pad = round(max(w, h) / 2)
            padded = np.full((h + 2 * pad, w + 2 * pad, 3), 128, np.uint8)
            padded[pad:pad + h, pad:pad + w] = img
            scale = min(1, DET_SIDE / max(padded.shape[:2]))
            small = np.asarray(Image.fromarray(padded).resize(
                (round(padded.shape[1] * scale), round(padded.shape[0] * scale)), Image.Resampling.BILINEAR))
            faces = [(s, [c / scale for c in b], [[c / scale for c in p] for p in m]) for s, b, m in self.detect(small)]
            src = padded
        elif faces and (smallest := min(f[1][2] - f[1][0] for f in faces)) < CROP_FULL_BELOW:
            full = load(path, min(FULL_SIDE, math.ceil(DET_SIDE * CROP_FULL_BELOW / max(smallest, 1))))
            if full.shape[1] > img.shape[1]:
                src, k = full, full.shape[1] / img.shape[1]
        out = []
        for score, box, marks in faces:
            emb = self.embed(self.align(src, [[x * k, y * k] for x, y in marks]))
            w0, h0 = img.shape[1], img.shape[0]
            out.append({"score": score, "box": [float(box[0]) / w0, float(box[1]) / h0, float(box[2]) / w0, float(box[3]) / h0],
                        "emb": emb.round(5).tolist()})
        return out


def main():
    args = sys.argv[1:]
    square = "--android" not in args
    args = [a for a in args if a != "--android"]
    models, out_path, rest = args[0], args[1], args[2:]
    refs = []
    if "--refs" in rest:
        i = rest.index("--refs")
        rest, refs = rest[:i], rest[i + 1:]
    pipe = Pipeline(models, square)
    result = {"photos": {}, "refs": {}}
    for r in refs:
        faces = pipe.analyse(r, reference=True)
        if faces:
            best = max(faces, key=lambda f: (f["box"][2] - f["box"][0]) * (f["box"][3] - f["box"][1]))
            result["refs"][Path(r).name] = best["emb"]
    with ThreadPoolExecutor(4) as ex:
        for n, (p, faces) in enumerate(zip(rest, ex.map(pipe.analyse, rest))):
            result["photos"][Path(p).name] = faces
            if n % 100 == 0:
                print(n, file=sys.stderr)
    Path(out_path).write_text(json.dumps(result))


if __name__ == "__main__":
    main()
