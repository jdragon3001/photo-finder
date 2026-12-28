# Finding each building in an album photo (dev study, 2026-12-25)

**Question.** Can the page pick out every individual building in a wide album photo (3 in a close shot, 10+ in a far one) so each building gets its own fingerprint, and a block photo matches when one of its buildings matches?

**Answer.** Yes for most photos, with one model: **SAM 3** (Meta, Nov 2025), asked for the fixed word "building". Running in the browser on WebGPU, it gave 85 % of the 264 reference buildings their own clean box, and every building in 40 of the 64 photos. A box over a whole block was rare: 27 of 617 boxes. It still fails on one kind of photo: two or three look-alike row houses that touch, seen front-on (#3, #19, #40). There it sometimes draws one box over the row. No other free detector did better on that case; the other models fail it more often.

The cost is large. The detector adds about 1.6 s per photo on this M2 Max, so a 1,000-photo scan grows from 34 s to about 30 minutes, and the page has to download a further ~1 GB once. The scan-time bar of 60 s per 1,000 photos (C8) cannot be met with detection switched on. Section 5 sets out how to live with that.

## 1. Test set

- 64 wide, free-licence Commons photos in `data/v2/street/photos.csv`: terraces, canal fronts, squares, skylines and city views. Each row has its source URL, licence and author. 17 are close shots (2–4 buildings), 22 mid, 25 far (10+). The photos are on disk only and are not committed, like the other eval photos.
- Reference list: `data/v2/street/truth.csv`, written by an Opus reader who looked at every photo. One unit is "one stretch of facade with one look": a new unit starts wherever colour, design, material, height or roofline changes, and a uniform terrace of identical houses counts as one unit. Only buildings big enough to judge their style count. That gives 264 buildings, 4.1 per photo. In the 8 wide city views the reader relaxed the size rule to 1–2 % of the photo; those rows are the least certain.
- Rubric: `detect/rubric.md`. Every box is put in one class: good (one building, about ⅔ or more of its facade, little of a different-looking neighbour), **block** (spans two different-looking buildings, the owner's failure case), part (under about half a building), false (car, tree, sky, water, reflection), or extra_ok (a real building too small for the list).
- One Opus grader per model graded every photo, from the drawn boxes, against the same list and rubric. I checked photos 18–23 for SAM 3, OWLv2-L and GDINO myself. The graders' calls matched mine except one: on SAM 3 #18 I would give 2 found, not 3. The 24-photo subset rows come from two other graders. For OWLv2-L, one grader scored the subset (62/75) and another scored all 64; they agreed on the subset photos.

## 2. Candidates

| model | version | weights licence | browser | tested |
|---|---|---|---|---|
| **SAM 3** (text prompt) | facebook/sam3, Nov 2025; ONNX exports danilobukvic/sam3-text-onnx (fp32) and wW-Ww/sam3-ONNX (fp16) | SAM License: royalty-free, commercial use allowed; not Apache/MIT (see §4) | onnxruntime-web WebGPU, **measured** | all 64 |
| OWLv2 large / base | google/owlv2-*-ensemble (2023) | Apache-2.0 | transformers.js, onnx-community exports, **measured** | L: all 64; B: 24 |
| Grounding DINO tiny | IDEA-Research/grounding-dino-tiny | Apache-2.0 | onnx-community ONNX exists, but the transformers.js 3.8.1 pipeline errors on it | all 64 |
| LLMDet tiny (CVPR 2025) | iSEE-Laboratory/llmdet_tiny | Apache-2.0 | no export | 24 |
| MM-Grounding-DINO tiny | openmmlab-community/…o365v1_goldg_v3det | Apache-2.0 | no export | 24 |
| OmDet-Turbo tiny | omlab/omdet-turbo-swin-tiny-hf | Apache-2.0 | no export | 24 |
| Florence-2 large (`<OD>` and phrase grounding) | florence-community/Florence-2-large | MIT | transformers.js has Florence-2 | 24 |
| *Excluded, licence:* YOLO-World, YOLOE / YOLOE-26 (GPL / AGPL), WeDetect (GPL-3.0), OV-DEIM (weights CC BY-NC) | | | | — |
| *Excluded, no weights:* Grounding DINO 1.5/1.6, DINO-X (API only) | | | | — |

Every model got the same fixed text ("building", plus "house" and "facade" where the model takes a list) and the same post-processing (`detect.py post()`): score cut, NMS at IoU 0.5, drop boxes under 0.3 % of the photo, and drop any box that holds two or more kept boxes. The score cut was set per model after looking at its drawn boxes. The grounding models were blind at their default 0.3, so they got 0.15–0.2. SAM 3 was graded at both 0.3 and 0.5.

## 3. Results

All 64 photos (264 reference buildings):

| model | found | of close / mid / far | photos with every building found | boxes | **block** | part | false | browser s/photo |
|---|---|---|---|---|---|---|---|---|
| **SAM 3 fp16, in the browser, @0.3** | **225 (85 %)** | 80 / 85 / 87 % | **40** | 617 | **27** | 40 | 10 | **1.59** |
| SAM 3 fp32 (Python ONNX) @0.3 | 230 (87 %) | 80 / 87 / 90 % | 41 | 664 | 28 | 36 | 12 | 2.9 (fp32) |
| SAM 3 fp32 @0.5 | 214 (81 %) | 76 / 81 / 83 % | 42 | 457 | 22 | 19 | 3 | — |
| OWLv2-L @0.12 | 220 (83 %) | 64 / 85 / 90 % | 33 | 678 | 21 | **144** | 16 | 3.25 |
| Grounding DINO tiny @0.15 | 198 (75 %) | 65 / 69 / 82 % | 31 | 397 | 26 | 14 | 2 | not run (see §2) |

24-photo subset (photos 0–5, 18–23, 30–35, 42–47; 75 buildings):

| model | found | block | part | false |
|---|---|---|---|---|
| SAM 3 @0.3 | 58 (77 %) | 12 | 6 | 9 |
| OWLv2-L @0.12 | 62 (83 %) | 10 | 30 | 14 |
| OWLv2-B @0.12 | 59 (79 %) | 13 | 58 | 29 |
| Grounding DINO tiny @0.15 | 48 (64 %) | 11 | 4 | 1 |
| LLMDet tiny @0.15 | 44 (59 %) | 23 | 7 | 0 |
| MM-GDINO tiny @0.2 | 40 (53 %) | 14 | 8 | 0 |
| OmDet-Turbo @0.15 | 29 (39 %) | 10 | 12 | 22 |
| Florence-2 L `<OD>` | 25 (33 %) | 14 | 0 | 5 |
| Florence-2 L phrase grounding | 14 (19 %) | 19 | 0 | 0 |

What the drawn boxes show (sheets under `detect/`):

- **SAM 3** gives one box per house even in far, dense rows: about 15–20 separate boxes along Nyhavn or a London terrace (`sam3-web_far.jpg`, `sam3-web_far2.jpg`). In close shots it separates differently painted touching houses, such as the Painted Ladies and the Bristol row (`sam3-web_close.jpg`). It fails on near-identical touching houses seen front-on (#3, #19, #40). It also failed on #7, where neither house got a good box (one box held only the roof, another half a house plus its neighbour), and on #23, where the almshouse terrace got no box at all. Its false boxes are trees and canal reflections. Its ~10 boxes per far photo are mostly real buildings too small for the reference list.
- **OWLv2-L** finds as many buildings in mid and far shots. In close shots, though, it cuts buildings into floors, roofs and cornices: 144 part boxes, 3.6 times as many as SAM 3 (`owlv2-l_slicing.jpg`). It is also the slowest in the browser.
- **The Grounding DINO family** (GDINO, LLMDet, MM-GDINO) put their highest scores on one box over the whole row. In close shots of 2–4 houses GDINO's best box is often the block (`gdino-t_close.jpg`): it found nothing in 9 photos.
- **Florence-2** mostly draws one box over the street (`florence2-pg_far.jpg`).

The browser run in the first row is the shippable path end to end: the page reads each photo, stretches it to 1008 px, and runs the fp16 vision and detector graphs on WebGPU with fixed "building" text features (`detect_web/run.html`). It reproduces 87 % of the fp32 Python boxes at IoU ≥ 0.7 (88 % at a 0.5 cut), and its grade is within 2 points of fp32.

## 4. The pick: SAM 3, fp16, prompt "building", score ≥ 0.3

- It has the highest share of buildings found and the most photos with every building found. It is the only model that both separates touching houses in far shots and gives whole-building boxes in close shots, and it is the fastest of the good models in the browser.
- **Licence: SAM License** ([text](https://github.com/facebookresearch/sam3/blob/main/LICENSE)). It is royalty-free and allows commercial use and redistribution of the weights, including converted ones. It is **not Apache or MIT**. Conditions: ship a copy of the licence with the weights; no military, weapons, ITAR or sanctioned-party use; no reverse engineering; Meta can change the terms, and continued use means accepting them. The brief asked for "free for commercial use, e.g. Apache/MIT". SAM 3 meets the first half but is a custom licence, so **the owner should decide** whether it is acceptable. The facebook/sam3 repo is gated; this machine's Hugging Face account has not been granted access. The test used two community ONNX exports of the same weights, both shipped under the SAM License. Shipping should use our own export from Meta's weights once access is granted.
- **If the SAM License is not acceptable**, the best Apache-2.0 model is OWLv2-L: 83 % found, but it cuts buildings into pieces (144 part boxes) and takes 3.25 s per photo in the browser. OWLv2-B is 0.60 s per photo but finds fewer buildings and produces more fragments and false boxes (subset: 58 part and 29 false boxes on 24 photos). Both are clearly worse than SAM 3.
- **The case nothing fixes yet:** look-alike row houses that touch, seen front-on. Facade-parsing models trained on ECP/CMP/LabelMeFacade split by window and door, not by building, so they would not fix it. Fixing it would take a detector trained on per-building boxes, such as fine-tuning SAM 3 or OWLv2 on a few hundred labelled street photos. That is about 1–2 days of labelling and ~1 day of training, for a gain on maybe 1 photo in 15.

## 5. How it would plug in, and what it costs

Flow per album photo: stretch it to 1008×1008 → SAM 3 vision graph → detector graph with the stored "building" text features → keep boxes with score ≥ 0.3 after `post()`, at most 12 → crop each box from the full-size photo → DINOv2-b 224 px fingerprint for each crop and for the whole photo (as today) → store all vectors for the photo. **Photo score = the best of the whole photo and each of its crops**, ranked against the mean of the user's examples (protodiff), exactly as now. Reference photos stay as they are; the user crops them.

Measured on this M2 Max (Chromium, WebGPU, model already loaded):

| step | per photo |
|---|---|
| SAM 3 fp16 vision + detector, including reading and resizing the photo | 1.59 s (64 real photos) |
| DINOv2-b fingerprint per crop, batch of 8 | 16 ms → ~0.2 s for ~10 crops plus the whole photo |
| **total** | **~1.8 s, so 1,000 photos ≈ 30 min** (today: 34 s) |

Python on the same machine: SAM 3 fp32 through onnxruntime on CPU (6 threads) took 14 s per photo, and int4 took 10.7 s. PyTorch on the GPU needs the gated weights. The browser on WebGPU is the fastest path measured. A laptop with integrated graphics would likely be 3–5 times slower: 1.5–2.5 hours per 1,000 photos (estimate, not measured).

Download: 921 MB (fp16 vision) + 102 MB (detector) ≈ **1.0 GB once**, on top of today's 173 MB. The text encoder is not shipped: the prompt is fixed, so its output is a 32 KB constant (`uv run detect.py text` makes it). The fp32 graphs run at 2.9 s per photo and would be 1.9 GB. The int4 export falls back to the CPU in onnxruntime-web and is slower (12.9 s per photo), so it is not an option.

The C8 bar (1,000 photos in ≤ 60 s) fails with detection on, and lowering the bar is not proposed. To keep the fast scan, run two passes. The first pass is today's whole-photo scan, so results appear in 34 s. A second background pass then adds building crops, about 30 minutes per 1,000 photos, and updates the ranking as it goes. Fingerprints already persist in IndexedDB, so the second pass happens once per photo, not on every visit.

## 6. Not yet tested

This study proves the detection step only. It has not yet been tested whether "best crop or whole photo" ranks block photos higher without pulling in wrong photos. Extra crops of real buildings that are not the target could raise scores of unrelated photos. The next step is a held-out check: put block photos that contain one target-style building into the v2 folders, score them with and without crops, and gate it on the existing C4–C7 bars.

## Files

- `street.py`: builds the test set (`data/v2/street/photos.csv`, `truth.csv`).
- `detect.py`: runs each model (`run`) and draws boxes and sheets (`draw`, `model@score`).
- `detect_speed.mjs` with `detect_web/`: browser speed for each model, the full 64-photo SAM 3 run in the page (`run`), and the DINOv2 crop cost (`dino`).
- `results/v2/detect/`: rubric, one grades CSV per model, and example sheets.
