# Detail matching: column tops and other details (2026-12-26)

Problem (per-building.md): upload a Doric or Ionic temple and the top 20 is mostly other classical buildings of any order, because
the whole-photo and whole-building fingerprints see "Greek temple" and the column tops are a tiny part of the photo.

Every number below comes from the shipped model, DINOv2-base at 224 px (`dinov2-b`), and SAM 3 fp16 boxes. The matcher uses no style
or order labels; labels only grade. The fine and held-out v2 splits were not touched. All 36 files in results/v2/frozen.sha256 check OK.

## Method

- Detection, in pass 2 on the same SAM 3 image features the building search already computes: three extra text prompts, run as three
  more detector passes: **capital**, **window**, **architectural detail**. One prompt is for columns, one is a detail every style has,
  and one is a general catch-all (it finds capitals, volutes, metopes, mouldings, windows). Chosen from a 12-prompt probe on 120 photos
  ("ornament" found nothing; "column capital" often boxed the whole column; "dome", "door", "arch", "tower" and "roof" were dropped for
  time: each prompt costs a detector pass).
- Kept boxes: score >= 0.3, area >= 0.2% of the photo, both sides >= 16 px, NMS 0.5, at most 4 per prompt (about 6 per photo).
  Each box is grown to a square (as the building crops) and fingerprinted with the same model and preprocessing.
- Matching, label-free: the query's units are each example's whole photo and its detail crops; a folder photo's units are its whole
  photo and its detail crops. Each query unit is weighted by how well the other examples share it minus how well an average folder
  photo matches it, softmax(20 x (c - b)). So a detail the examples share and the folder does not (volutes, acanthus) counts most.
  The detail score is the weighted best match among the photo's units.
- Ranking: today's ranking (per building + diffusion) is kept; its top 500 is re-ranked by rank(today) + lam x rank(detail score).
  Two settings were frozen before the test: **M1, lam 0.5** (an always-on candidate) and **M2, lam 4** (a "match the detail" switch).
- Harness: details_eval.py (methods `det,P=capital+window+architectural_detail,fuse=post,lam=0.5` and `...lam=4`); detection
  detect_details.mjs + detect_web/details.html; crops details_crops.py; grids details_grid.py.

## Not overfitting: what was done

- Order-dev was split into dev and test by building group **before any score** (details_split.py, committed in d34fdf9 before the
  first detail score): 2,510 groups, about half each. Merging groups by Commons category was tried and rejected (one generic category
  chained 1,774 photos into one group).
- All choices (prompts, weights, fusion, gate) were made on the dev part, the 15 dev classes and the wide dev part. About 25
  configurations were scored on dev. The two methods were frozen and committed (e8bb5ba) before the test part was scored, once,
  on 2026-12-26 23:25-23:27 (every trial).
- A non-column detail query was scored (window crops, below), so the method is not shown on columns alone.

## Results against the bars

| check | bar | today (per building) | M1 lam 0.5 | M2 lam 4 | M1 passes |
|---|---|---|---|---|---|
| 15 dev classes, every 5th trial | drop <= 0.005 | 0.9064 (per-building.md: 0.9063) | 0.9042 (-0.0022) | 0.8806 (-0.026) | yes |
| wide set, dev part | not worse | p20 0.840, ap 0.700, wide hits@20 3.59, recall@100 0.647 | 0.829, 0.697, 3.21, 0.637 | 0.796, 0.666, 3.09, 0.618 | **no** |
| wide set, test part (scored once) | not worse | 0.788, 0.644, 3.27, 0.574 | 0.788, 0.638, 2.91, 0.561 | 0.759, 0.600, 2.54, 0.525 | **no** |
| column orders, test part (once) | rise clearly for Doric/Ionic full and close | see below | Ionic yes, Doric small | yes | partly |
| window-crop queries (non-column), 15 dev classes | report | 0.703 | 0.745 | 0.732 | - |
| pass 1 speed | stays ~34 s / 1,000 | unchanged: everything runs in pass 2 | | | yes |
| pass 2 extra time | report | 27 min / 1,000 | +21 min / 1,000 | same | - |

Column orders, top-20 precision of the asked-for order (shapes averaged):

| query | dev part (every 2nd trial): today / M1 / M2 | **test part, scored once (every trial): today / M1 / M2** |
|---|---|---|
| Doric, full temples | 0.044 / 0.087 / 0.135 | **0.145 / 0.183 / 0.224** |
| Doric, close-ups | 0.022 / 0.032 / 0.126 | **0.101 / 0.103 / 0.160** |
| Ionic, full | 0.209 / 0.412 / 0.501 | **0.207 / 0.313 / 0.409** |
| Ionic, close-ups | 0.218 / 0.251 / 0.343 | **0.114 / 0.217 / 0.375** |
| Corinthian, full | 0.173 / 0.392 / 0.581 | **0.264 / 0.472 / 0.671** |
| Corinthian, close-ups | 0.649 / 0.723 / 0.787 | **0.806 / 0.816 / 0.837** |

Doric close-ups are very thin (4 example groups, shape C only, about 10 right photos per pool in each part); treat that row as noise.

Other things tried on dev and rejected: capital-only prompt (orders about the same as all three, dev classes worse at equal weight),
adding detail before diffusion (dev classes 0.8956 at lam 1), a label-free gate on how strongly the examples share a detail (the signal
does not separate: median 0.54 for broad-class queries vs about 0.45 for order queries, so it never switched off), a lift-only fusion
(protects the wide set a little: hits 3.45 vs 3.59, but order gains mostly vanish at the weights the dev bar allows), and counting
building crops as detail units (wide hits 3.31).

## What the numbers say

1. Matching the column tops works. Capital crops carry the order that the whole photo hides: at the switch setting, Corinthian full
   temples rise from 0.26 to 0.67, Ionic full from 0.21 to 0.41, Ionic close-ups from 0.11 to 0.38 on the untouched test part.
2. Doric stays weak (0.15 to 0.22). A Doric capital is a plain cushion; at 20-40 px in a temple photo it looks like any plain
   capital (Tuscan, plain pilasters), and Doric photos are few.
3. It costs street and skyline photos. Ranking by detail favours photos whose details are large and clear (single buildings,
   close-ups) over street photos where every detail is a few pixels. On the wide test part, M1 finds 2.91 wide photos of the style in
   the top 20 instead of 3.27. This fails the "wide must not get worse" bar, so **no setting passes all bars as an always-on default.**
4. It is not column-only. With a window crop as the query, the right style's share of the top 20 rises from 0.70 to 0.75 (M1).
5. A close-up query still finds mostly close-ups, but capitals inside temple photos now match too (the yellow boxes in the grids).

## Grids (results/v2/grids/det_<query>_<pb|lam0.5|lam4>.jpg)

Pool: the dev part's order-dev photos, all wide photos and all detected v2 photos (about 14,500); examples from the dev part (shape C
of dev trial 0); yellow box = the detail that matched. I looked at every grid.

- Ionic temple: today already returns Greek Revival porticoes, with many repeated stereo cards and "unclear" photos. M2 is clearly
  more Ionic, and in nearly every tile the box sits on an Ionic capital. Intruders: two Corinthian capital close-ups (#6, #34).
- Doric temple (a weak, mixed set of examples: an engraving, a market portico, a Baroque facade, a colonnade corridor): today returns
  temple fronts, many Ionic. M2 brings forward plain-capital porticoes and colonnade views, but Ionic still mixes in.
- Ionic close-up: today's top 40 is about half Corinthian. M2 has more volute capitals near the top, but Corinthian capitals remain
  throughout. Some winning boxes are noise (strips of entablature found by "architectural detail").
- Window crops of Art Nouveau buildings (non-column): both are Central European eclectic and Art Nouveau facades. M1 boxes the
  matching windows and puts a few more Art Nouveau photos near the top. A small gain, as measured.

## Speed and size

Measured in the browser on this Mac (WebGPU, page's files): the three extra detector passes take 392 + 372 + 368 ms (medians over
1,478 photos), and fingerprinting about 6 detail crops takes 102 ms (the page's DINOv2, batch of 6). So pass 2 grows by about 1.25 s per
photo: **about 27 to about 48 minutes per 1,000 photos.** Pass 1 does not change, because nothing runs before pass 2. Extra
download: three 32 KB text constants. Storage: about 6 more 768-d vectors per photo in IndexedDB (about 9 KB in fp16).

## Detection on the RTX 3090 (with the owner's approval)

The browser path alone would have taken about a day, so the dev-class and wide photos (10,144) were detected on the RTX 3090 with the
same SAM 3 ONNX files, text constants and box rule, through onnxruntime CUDA (detect_cuda.py, 0.57 s per photo vs 2.7 s in the
browser). The order-dev photos, dev and test, were all detected in the browser, so the column-order numbers come from the page's path.
Parity, browser as the reference, on 150 photos: building boxes 53/53 matched at IoU 0.9; detail boxes matched at IoU 0.9 for
capital 96.3%, window 94.4%, architectural detail 93.8%; matched crops median fingerprint cosine 1.000, 90% at or above 0.98.
The browser repeated itself exactly on the same 150 photos (100%), so the 4-6% is a real offset. Impact check: the dev part's order
scores with all 3,318 photos re-detected on the 3090 differ from the browser's by at most 0.019 (most cells within 0.005).

## Uncertain

- Order labels are two-reader agreement audited on 48 photos (orders-dev.md); Doric close-ups are too few to judge.
- The dev-class check detects only each scored trial's top 60 plus a random 1,000 (as per-building.md); photos outside keep their
  whole photo as their only detail unit.
- Groups are building ids; where Commons links only a site or a generic category, a few same-building pairs may sit across dev and test.
- The window-query test replaces each example by its largest detected window, so it measures automatic crops, not hand crops.
- The extra pass-2 time is computed from browser timings of the parts, not measured end to end in a draft page.

## Proposed page change (if the owner wants it)

M1 fails the wide bar, so do not turn detail matching on by default. Offer it as a switch, off by default, so every number the page
has today stays as it is:

- web/buildings/detect-worker.js: after the "building" detector pass, run the detector three more times on the same image features
  with the constants for "capital", "window" and "architectural detail" (ship sam3/text_capital.f32, text_window.f32,
  text_architectural_detail.f32 and their masks; 32 KB each). Apply the box rule above, square crops as for buildings, fingerprint
  with the same DINOv2, and post them with the building boxes. Store them in IndexedDB beside the building crops (a `details` field),
  so each photo is still processed once.
- The examples: run the same detection on the uploaded examples (a few seconds each, after SAM 3 is loaded), to get their detail crops.
- web/buildings/app.js: a "Match the detail" switch near the examples, with a short note: "Ranks by details such as column tops and
  windows. Best for close-ups and temple orders. Street and skyline photos may rank lower." When on: compute each query unit's weight
  as above, each photo's detail score, and re-rank the diffused top 500 by rank + 4 x detail rank (M2). Photos not yet reached by
  pass 2 keep their place.
- Page checks to add: parity of the page's detail crops with the harness's (as the building-crop check), and the C5/C6/C8 runs.
- If the owner prefers it always on and accepts that street photos find about 10% fewer matches in the top 20, M1 (lam 0.5) is the
  setting that keeps single-building search within the 0.005 bar.
