"""Find each building in a wide street photo: run open-licence detectors on data/v2/street/ and draw their boxes.

  uv run detect.py run <model>...   -> cache/detect/<model>.json  {photo_id: [[x0, y0, x1, y1, score], ...]} in pixels of the 1280 px copy,
                                       every box at or above the model's floor score, plus "_secs" (seconds per photo, model load excluded)
  uv run detect.py text              -> cache/detect/sam3_text_building.f32 / sam3_mask_building.i64: SAM 3 text features for the fixed
                                       prompt (wW-Ww/sam3-ONNX text_fp16), a 32 KB constant so the page never ships the text encoder
  uv run detect.py draw <model>...  -> cache/detect/draw/<model>/<photo_id>.jpg and 4x3 sheets cache/detect/sheets/<model>_<n>.jpg

Every model gets the same text: the word "building" (plus "house" where the model takes a list). Users never type anything; the query is fixed.
Shared post-processing (post()): keep boxes at or above the model's working score, class-agnostic NMS at IoU 0.5, drop boxes under 0.3 %
of the photo (too small to fingerprint), then drop any box that holds two or more kept boxes (a box over a whole block is not a building).
"""
import csv
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont

DEV = "mps" if torch.backends.mps.is_available() else "cpu"
OUT = Path("cache/detect")
ROWS = list(csv.DictReader(open("data/v2/street/photos.csv")))
torch.set_num_threads(6)

# model -> (floor score stored, working score used for drawing and grading)
SCORES = {"owlv2-b": (0.05, 0.2), "owlv2-l": (0.05, 0.2), "gdino-t": (0.15, 0.3), "mmgdino-t": (0.15, 0.3), "llmdet-t": (0.15, 0.3),
          "omdet-t": (0.1, 0.3), "florence2-l": (0.0, 0.0), "florence2-l-pg": (0.0, 0.0), "sam3": (0.1, 0.5), "sam3-int8": (0.1, 0.5), "sam3-int4": (0.1, 0.5), "sam3-web": (0.1, 0.5)}


def images():
    import os
    for r in ROWS[:int(os.environ.get("LIMIT", len(ROWS)))]:
        yield r["id"], Image.open(r["path"]).convert("RGB")


def timed(fn):
    """fn(image) -> list of [x0, y0, x1, y1, score]; returns ({id: boxes}, secs per photo) with the first photo as warm-up."""
    res, secs = {}, []
    for i, im in images():
        t = time.time()
        res[i] = [[round(float(v), 4) for v in b] for b in fn(im)]
        secs.append(time.time() - t)
    return res, float(np.mean(secs[1:]))


@torch.no_grad()
def run_owl(name):
    from transformers import Owlv2ForObjectDetection, Owlv2Processor
    repo = {"owlv2-b": "google/owlv2-base-patch16-ensemble", "owlv2-l": "google/owlv2-large-patch14-ensemble"}[name]
    proc = Owlv2Processor.from_pretrained(repo)
    m = Owlv2ForObjectDetection.from_pretrained(repo).eval().to(DEV)
    q = [["a building", "a house", "a facade"]]

    def f(im):
        inp = proc(text=q, images=im, return_tensors="pt").to(DEV)
        out = m(**inp)
        W = max(im.size)  # OWLv2 pads to a square of the longest side
        r = proc.image_processor.post_process_object_detection(out, threshold=SCORES[name][0], target_sizes=torch.tensor([[W, W]]).to(DEV))[0]
        return [[*b.tolist(), s.item()] for b, s in zip(r["boxes"].cpu(), r["scores"].cpu())]
    return timed(f)


@torch.no_grad()
def run_gdino(name):
    from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor
    repo = {"gdino-t": "IDEA-Research/grounding-dino-tiny", "mmgdino-t": "openmmlab-community/mm_grounding_dino_tiny_o365v1_goldg_v3det",
            "llmdet-t": "iSEE-Laboratory/llmdet_tiny"}[name]
    proc = AutoProcessor.from_pretrained(repo)
    m = AutoModelForZeroShotObjectDetection.from_pretrained(repo).eval().to(DEV)
    text = "a building. a house."

    def f(im):
        inp = proc(images=im, text=text, return_tensors="pt").to(DEV)
        out = m(**inp)
        r = proc.post_process_grounded_object_detection(out, inp.input_ids, threshold=SCORES[name][0], text_threshold=0.0,
                                                        target_sizes=[im.size[::-1]])[0]
        return [[*b.tolist(), s.item()] for b, s in zip(r["boxes"].cpu(), r["scores"].cpu())]
    return timed(f)


@torch.no_grad()
def run_omdet(name):
    from transformers import AutoProcessor, OmDetTurboForObjectDetection
    repo = "omlab/omdet-turbo-swin-tiny-hf"
    proc = AutoProcessor.from_pretrained(repo)
    m = OmDetTurboForObjectDetection.from_pretrained(repo).eval().to(DEV)
    classes = ["building", "house"]

    def f(im):
        inp = proc(im, text=classes, return_tensors="pt").to(DEV)
        out = m(**inp)
        r = proc.post_process_grounded_object_detection(out, text_labels=[classes], target_sizes=[im.size[::-1]], threshold=SCORES[name][0],
                                                        nms_threshold=0.5)[0]
        return [[*b.tolist(), s.item()] for b, s in zip(r["boxes"].cpu(), r["scores"].cpu())]
    return timed(f)


@torch.no_grad()
def run_florence(name):
    from transformers import AutoProcessor, Florence2ForConditionalGeneration
    repo = "florence-community/Florence-2-large"
    proc = AutoProcessor.from_pretrained(repo)
    m = Florence2ForConditionalGeneration.from_pretrained(repo, torch_dtype=torch.float16 if DEV != "cpu" else torch.float32).eval().to(DEV)
    task, extra = ("<OD>", "") if name == "florence2-l" else ("<CAPTION_TO_PHRASE_GROUNDING>", "buildings")

    def f(im):
        inp = proc(text=task + extra, images=im, return_tensors="pt").to(DEV, m.dtype)
        ids = m.generate(input_ids=inp["input_ids"], pixel_values=inp["pixel_values"], max_new_tokens=1024, num_beams=3, do_sample=False)
        txt = proc.batch_decode(ids, skip_special_tokens=False)[0]
        r = proc.post_process_generation(txt, task=task, image_size=im.size)[task]
        keep = [b for b, l in zip(r["bboxes"], r["labels"]) if task != "<OD>" or any(w in l.lower() for w in ("build", "house", "tower", "church", "skyscraper"))]
        return [[*b, 1.0] for b in keep]  # Florence-2 gives no scores
    return timed(f)


def run_sam3(name):
    """SAM 3 image model with a text prompt, through the community ONNX export (danilobukvic/sam3-text-onnx, SAM Licence)."""
    import onnxruntime as ort
    from huggingface_hub import snapshot_download
    from tokenizers import Tokenizer
    d = Path(snapshot_download("danilobukvic/sam3-text-onnx", allow_patterns=["*.json"]))
    sfx = {"sam3": "", "sam3-int8": "_int8", "sam3-int4": "_int4"}[name]
    so = ort.SessionOptions()
    so.intra_op_num_threads = 6
    sess = {k: ort.InferenceSession(str(d / f"{k}{'' if k == 'text_encoder' else sfx}.onnx"), so, providers=["CPUExecutionProvider"])
            for k in ("vision_encoder", "text_encoder", "decoder")}
    tok = Tokenizer.from_file(str(d / "tokenizer.json"))
    tok.enable_padding(length=32, pad_id=tok.token_to_id("<|endoftext|>") or 49407)
    tok.enable_truncation(32)
    e = tok.encode("building")
    ids, mask = np.array([e.ids], np.int64), np.array([e.attention_mask], np.int64)
    text = sess["text_encoder"].run(None, {"input_ids": ids, "attention_mask": mask})[0]  # fixed prompt: computed once, could ship as a constant

    def f(im):
        x = np.asarray(im.resize((1008, 1008), Image.BILINEAR), np.float32) / 255.0
        x = ((x - 0.5) / 0.5).transpose(2, 0, 1)[None]
        v = sess["vision_encoder"].run(None, {"pixel_values": x})
        masks, boxes, logits = sess["decoder"].run(None, {"fpn_hidden_state_0": v[0], "fpn_hidden_state_1": v[1], "fpn_hidden_state_2": v[2],
                                                          "fpn_position_encoding_2": v[6], "text_features": text, "attention_mask": mask})
        s = 1 / (1 + np.exp(-logits[0]))
        W, H = im.size
        k = s >= SCORES[name][0]
        return [[b[0] * W, b[1] * H, b[2] * W, b[3] * H, sc] for b, sc in zip(boxes[0][k], s[k])]
    return timed(f)


RUN = {"owlv2-b": run_owl, "owlv2-l": run_owl, "gdino-t": run_gdino, "mmgdino-t": run_gdino, "llmdet-t": run_gdino, "omdet-t": run_omdet,
       "florence2-l": run_florence, "florence2-l-pg": run_florence, "sam3": run_sam3, "sam3-int8": run_sam3, "sam3-int4": run_sam3}


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    i = ix * iy
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i + 1e-9)


def inside(small, big):
    ix = max(0, min(small[2], big[2]) - max(small[0], big[0]))
    iy = max(0, min(small[3], big[3]) - max(small[1], big[1]))
    return ix * iy / ((small[2] - small[0]) * (small[3] - small[1]) + 1e-9)


def post(boxes, thr, W, H):
    bs = sorted([b for b in boxes if b[4] >= thr and (b[2] - b[0]) * (b[3] - b[1]) >= 0.003 * W * H], key=lambda b: -b[4])
    keep = []
    for b in bs:
        if all(iou(b, k) < 0.5 for k in keep):
            keep.append(b)
    return [b for b in keep if sum(inside(o, b) > 0.8 for o in keep if o is not b) < 2]


def draw(name):
    """name may carry a working score other than the default: gdino-t@0.2"""
    base, _, t = name.partition("@")
    thr = float(t) if t else SCORES[base][1]
    res = json.load(open(OUT / f"{base}.json"))
    font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 22)
    big = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 30)
    (OUT / "draw" / name).mkdir(parents=True, exist_ok=True)
    (OUT / "sheets").mkdir(parents=True, exist_ok=True)
    cols = [(255, 40, 40), (40, 220, 40), (40, 120, 255), (255, 200, 0), (255, 0, 255), (0, 230, 230), (255, 130, 0), (160, 80, 255)]
    tiles = []
    for n, r in enumerate(ROWS):
        im = Image.open(r["path"]).convert("RGB")
        bs = post(res[r["id"]], thr, *im.size)
        d = ImageDraw.Draw(im)
        for k, b in enumerate(bs):
            c = cols[k % len(cols)]
            d.rectangle(b[:4], outline=c, width=4)
            d.text((b[0] + 5, b[1] + 3), str(k + 1), fill=c, font=font, stroke_width=2, stroke_fill="black")
        d.rectangle([0, 0, 330, 40], fill="black")
        d.text((6, 4), f"#{n} {name}: {len(bs)} boxes", fill="white", font=big)
        im.save(OUT / "draw" / name / f"{r['id']}.jpg", quality=85)
        tiles.append(im)
    for s in range(0, len(tiles), 6):
        sheet = Image.new("RGB", (2 * 1280, 3 * 960), "white")
        for k, t in enumerate(tiles[s:s + 6]):
            t = t.copy()
            t.thumbnail((1270, 950))
            sheet.paste(t, ((k % 2) * 1280, (k // 2) * 960))
        sheet.save(OUT / "sheets" / f"{name}_{s // 6:02d}.jpg", quality=80)


def text():
    import onnxruntime as ort
    from huggingface_hub import snapshot_download
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(str(Path(snapshot_download("danilobukvic/sam3-text-onnx", allow_patterns=["tokenizer.json"])) / "tokenizer.json"))
    tok.enable_padding(length=32, pad_id=49407)
    tok.enable_truncation(32)
    e = tok.encode("building")
    ids, mask = np.array([e.ids], np.int64), np.array([e.attention_mask], np.int64)
    d = Path(snapshot_download("wW-Ww/sam3-ONNX", allow_patterns=["text_fp16.onnx*"]))
    f = ort.InferenceSession(str(d / "text_fp16.onnx"), providers=["CPUExecutionProvider"]).run(None, {"input_ids": ids, "attention_mask": mask})[0]
    f.astype(np.float32).tofile(OUT / "sam3_text_building.f32")
    mask.tofile(OUT / "sam3_mask_building.i64")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    cmd, names = sys.argv[1], sys.argv[2:]
    if cmd == "text":
        text()
    for nm in names:
        if cmd == "run":
            res, secs = RUN[nm](nm)
            res["_secs"] = secs
            json.dump(res, open(OUT / f"{nm}.json", "w"))
            print(nm, f"{secs:.2f} s/photo", sum(len(v) for k, v in res.items() if k != "_secs"), "raw boxes", flush=True)
        else:
            draw(nm)
