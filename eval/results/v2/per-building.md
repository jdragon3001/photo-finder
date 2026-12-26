# Per-building matching (2026-12-26)

The owner's goal: a researcher uploads a photo of a building and gets photos with buildings of the same style first, then similar
styles, whether a photo shows one building or ten. A photo ranks by its best-matching building, never by its sky or street.

Every number below comes from the shipped model, DINOv2-base at 224 px (`dinov2-b`, results/v2/winner.txt), and the building finder
the page would use, SAM 3 fp16 run in the browser on WebGPU (eval/detect_pool.mjs, the page's own code path). Methods were chosen on
development data only. The fine and held-out splits were not touched. No file in results/v2/frozen.sha256 changed.

## The method

- Pass 1 (today, unchanged): one fingerprint per whole photo; prototype of the examples plus diffusion re-ranking (`protodiff`).
- Pass 2 (new, runs after pass 1): SAM 3 with the fixed prompt "building" finds boxes in each photo, once. Kept boxes: score >= 0.3
  after the harness's loose store rule (score 0.2, area 0.2%, 20 boxes), non-maximum suppression at IoU 0.5, area >= 4% of the photo,
  a box that holds two or more kept boxes dropped, at most 12. Each kept box is grown to a square around its centre (clipped to the
  photo) and fingerprinted with the same model and preprocessing as a whole photo.
- Score: a photo's units are its whole photo plus its building crops; the photo's score is its best unit's cosine to the examples'
  prototype; diffusion runs on each photo's best-unit vector. A photo with no building found, or not yet reached by pass 2, keeps its
  whole-photo score.
- The examples stay whole photos (the researcher's upload is usually one building filling the frame).

Name in the harness: `pb,mode=square,area=0.04` (eval/pb_eval.py).

## Step 2 results against the plan's bars

| check | bar | result | pass |
|---|---|---|---|
| (a) wide set, test split, scored once | per building helps | ap 0.632 -> 0.644, wide photos in top 20 2.90 -> 3.27, wide recall@100 0.526 -> 0.574 | yes |
| (b) 15 dev classes, every 5th trial | drop <= 0.005 | 0.9089 -> 0.9063 (-0.0026) | yes |
| (c) column orders, order-dev | report | Doric full 0.073 -> 0.109, others within 0.005; the order problem remains | - |
| (d) top-40 grids | by eye: same style first, never sky | pagoda, Gothic, Art Deco right; Doric still mixes in Corinthian (see below) | yes, with the Doric caveat |
| (e) pass 1 speed, C8 | <= 60 s / 1,000 (today 34 s) | 33.5 s | yes |
| (e) pass 2 speed, browser | measure | 1.62 s per photo = 27 min per 1,000 photos (WebGPU, GPU not shared) | measured |
| page: C5 parity | min cosine >= 0.995, top 20 >= 19/20 | 0.99659; every trial 19-20/20 | yes |
| page: C6 end to end, filmed | its own bars | passed (A 20/20 with harness, 18 right; C 20/20; 0 disallowed hosts) | yes |
| page: street photo with one matching building | top 20 after pass 2 | rank 34 after pass 1 -> 9 after pass 2 (folder of 201) | yes |
| page: crops equal the harness's | 95% boxes found, same-box crop cosine >= 0.98 | 259/259 found, 257 same box, lowest cosine 0.9899 | yes |

## (a) The wide set

2,299 free-licence Commons photos of streets, squares, sites and skylines in 88 place groups (eval/wide.py), split by group before
any scoring: dev 1,200 photos, test 1,099. Two blind Opus readers with differently worded briefs (briefs/wide_reader_A.md, _B.md) list
each photo's buildings and styles; a style counts only when both name it. 1,706 photos have 2+ buildings for both readers. My own blind
reading of 12 photos agreed exactly with the readers' agreed styles on 10; the 2 differences are both the international-modern border.

Trials (pb_eval.py wide_trials): per style with 5+ agreed multi-building wide photos in the part, the examples are four v2 photos of
the style (shapes A/B/C) from buildings that appear in no wide photo of that part; the pool is the part's wide photos, up to 30 v2
photos of the style and 1,000 random v2 photos; 20 trials per style. `wide hits@20` = wide photos of the style in the top 20.

Method choice on the dev part only (17 styles). Today: p20 0.828, ap 0.687, wide hits@20 2.83, wide recall@100 0.609, false wide@20
1.35. Tried: crop vs square crops (square better), minimum box area 0.3% to 8%, score cut 0.2/0.3/0.4, 6/12/20 boxes, a penalty on
crop scores (0.01 to 0.06: lowers wide hits), diffusion off (p20 0.796: worse). Small areas find the most wide photos (0.3%: 4.44 hits)
but let slivers and postcard fragments win (seen in the grids), and cost the single-building classes most. Area 4%: p20 0.840,
ap 0.700, wide hits 3.59, recall@100 0.647, false wide 1.36.

Test part, scored once on 2026-12-26 05:38 after the method was fixed (15 styles):

| | p20 | ap | wide hits@20 | wide recall@50 | wide recall@100 | false wide@20 |
|---|---|---|---|---|---|---|
| today | 0.785 | 0.632 | 2.90 | 0.322 | 0.526 | 1.74 |
| per building | 0.788 | 0.644 | 3.27 | 0.369 | 0.574 | 1.87 |

Biggest test gains: international modern wide hits 4.5 -> 6.0, temple front 1.7 -> 3.0, Art Deco 3.8 -> 4.8, Gothic 1.3 -> 1.9,
recall@100 for Renaissance 0.24 -> 0.48. Losses are small: Spanish mission p20 0.76 -> 0.73, postmodern false wide 8.0 -> 8.9.
Honest size of the effect: per building helps a researcher find street and skyline photos, by about a tenth more of them in the
top 100, without changing the single-building top 20. It is not a large jump, because DINOv2's whole-photo fingerprint already
carries the main building in most photos.

## (b) Single-building search is not hurt

Today's dev mean over every 5th trial (450 trials) is 0.9089 (all trials 0.9043, as in model-selection.md). Detecting all 37k dev
pool photos would take 16 hours, so I detected the union of each scored trial's top 60 before and after diffusion (4,325 photos) plus
a random 1,000; photos outside both keep their whole-photo score. The random sample estimates what that misses: 0.40 undetected
photos per trial would enter the top 20 per building, 0.33 of them of the right style, so the shortcut if anything understates the
per-building score.

| method | dev mean | change |
|---|---|---|
| today | 0.9089 | |
| per building, area 2% | 0.9038 | -0.0051 (fails the bar) |
| per building, area 3% | 0.9057 | -0.0032 |
| per building, area 4% (chosen) | 0.9063 | -0.0026 |
| per building, area 8% | 0.9090 | +0.0001 |

Chosen 4% over 3%: both pass, 3% finds a little more on wide dev (3.70 vs 3.59 hits) but sits closer to the bar, and the owner asked
for care. Per class at 4%: Spanish +0.05, baroque +0.01, art nouveau +0.01; postmodern -0.056 is the main loss, then brutalist,
Beaux-Arts and Stalinist at -0.013 each (a crop of a plain block or one facade matches many photos of neighbouring styles).

## (c) Column orders

Re-scored with the 224-px model on order-dev (orders-dev.md set and trials, every 2nd trial). Detection: each trial's top 60 under
today's method (3,382 photos) plus a random 300. Top-20 precision of the asked-for order:

| examples | today | per building |
|---|---|---|
| Doric, full temples | 0.073 | 0.109 |
| Doric, close-ups | 0.036 | 0.033 |
| Ionic, full | 0.229 | 0.224 |
| Ionic, close-ups | 0.205 | 0.201 |
| Corinthian, full | 0.283 | 0.279 |
| Corinthian, close-ups | 0.853 | 0.855 |

Per building does not fix column orders, and should not be expected to: a temple is found as one building, and its crop carries the
same weak order signal as the whole photo. So "match the detail" still matters for the owner's column case. orders-dev.md found the
levers: label-free fingerprint patch weighting (dev unchanged, Corinthian close-ups 0.90 -> 0.94) and turning diffusion off for
close-up queries (Ionic close-ups 0.14 -> 0.68 but dev -0.03). Those numbers were from the 448-px model and must be redone with the
224-px model before any decision.

## (d) Grids (results/v2/grids/pb_*_pb.jpg, today's in pb_*_today.jpg)

Pool: every wide photo plus every detected v2 photo (about 8,000). A yellow box marks the building that won; no box means the whole
photo won. I looked at all four.

- Pagoda: all 40 East Asian, multi-storey pagodas first, then pavilions and temple halls; wide river and lake photos found through
  the pagoda in them. The best grid.
- Gothic church (a French parish church): Gothic and Romanesque stone churches throughout, which is the right neighbourhood; a few
  wins come from the tower alone. No sky or street matches.
- Art Deco tower: interwar and early-20th-century masonry towers (Chicago school, Beaux-Arts, a few labelled Art Deco); a couple of
  wins come from a neighbouring building's strip at the frame edge.
- Doric temple (Segesta): classical colonnades and ruins first, but most are Corinthian, as today. Per building does not change this:
  the whole photo wins in nearly every tile. The order problem is a fine-detail problem, not a per-building one (see (c)).

## Speed and the page

Pass 1 is untouched: C8 1,000 photos in 33.5 s. Pass 2 starts only after pass 1 finishes, so the first results arrive as fast as
today, and then re-rank every 64 photos as buildings are matched; a note under the folder says how far it is. It costs a one-time
download of SAM 3 (about 1.2 GB, cached by the browser) and 1.62 s per photo on WebGPU, about 27 minutes per 1,000 photos. Each photo
is detected once: boxes and crop vectors live in IndexedDB, so a rescan of the same folder costs nothing. `?pass2=off` turns it off.
When the GPU is shared (another tab running a model) pass 2 slowed to 2.2-3.5 s per photo in my runs.

SAM 3 in fp16 on WebGPU is not bit-for-bit repeatable between runs: in 201 photos one box edge moved (IoU 0.95), which moves that
crop's fingerprint. The parity test therefore compares crops only where the page found the same box, and requires that 95% of the
harness's buildings are found at all.

## Uncertain

- The dev-class check uses the candidate shortcut described in (b), not full detection of all 37k pool photos.
- The wide labels are reader agreement; my 12-photo check is small.
- The street photo in the page test was picked by the harness as one per building lifts (rank 34 -> 9), so it shows the mechanism
  works in the page, not how often it happens; (a) gives that.


## Models on Hugging Face and the two-scan display (2026-12-26)

The page now loads both models from https://huggingface.co/hubber3001/find-buildings-models (public, free), pinned to commit
c901c5400e9f640e480bc4c8292374b35ed57e93 (`MODELS` in web/buildings/prep.js). The files are byte-identical to the evaluated ones
(dinov2-b.w16.onnx and the seven sam3/ files with Meta's SAM License). Every check below ran with web/buildings/models/ moved away, so
nothing could load from disk.

| check | bar | result | met |
|---|---|---|---|
| C5 parity | min cosine >= 0.995, top 20 >= 19/20 | 0.99659; 9 of 9 trials 19-20/20 | yes |
| C6 end to end, filmed | its own bars | A 20/20 with harness, 18 right; after feedback 20/20; C 20/20; hosts: own, cdn.jsdelivr.net, huggingface.co, us.aws.cdn.hf.co; 0 disallowed | yes |
| C8 pass 1 speed | <= 60 s / 1,000 | 56.7 s, re-timed 47.6 s (another browser was sharing the GPU; 34.1 s earlier the same day with local files) | yes |
| pass2.mjs | street photo top 20 after pass 2; crop parity | rank 34 -> 9; 259/259 boxes found, lowest crop cosine 0.9899 | yes |
| pass 2 speed | measure | 3.84 s per photo while another browser shared the GPU (1.62 s when not shared) | measured |

The scan area shows each scan on its own row with a bar, photos done of the total and the time left, plus the one-time download for
the detailed scan, and a "Why are there two scans?" popover. Screenshots: film/scans-1-quick.png, scans-2-download.png,
scans-2-detailed.png, scans-3-how.png.
