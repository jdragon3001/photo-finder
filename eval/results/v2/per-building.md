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


## Faster detailed scan, same results, and a clearer progress display (2026-12-27)

### Where the time went

Stage profile of pass 2 in the browser, the page's own code and files, 201 photos of the pass2 folder (eval/pass2_prof.mjs with
detect_web/p2prof.html; medians per photo, WebGPU, M2 Max):

| stage | ms |
|---|---|
| decode the photo | 3.6 |
| 1008 px encoder input | 7.7 |
| SAM 3 vision encoder | 1,348 (468 to queue its GPU work, 880 more until done) |
| SAM 3 detector, prompt "building" | 377 |
| full-size image for the crops | 1.6 |
| crop tensors (1.3 buildings per photo) | 12.9 |
| DINOv2 on the crops | 31 |

The GPU models are 97% of the time; everything on the CPU together is about 57 ms. The prompt's text embedding was already computed
once (a 32 KB constant), not per photo.

### What changed (web/buildings/detect-worker.js, app.js)

1. **The masks are no longer computed.** The boxes need only one of the encoder's six outputs (`features_72`) and three of the
   detector's five. The rest of both graphs (34 encoder nodes and 70 detector nodes, including 3x3 convolutions at 288x288) only
   makes masks, which the page never used. The worker now cuts both graphs to what the boxes need when it loads them (`cut()`, 40
   lines that walk the ONNX protobuf); the weights are the same pinned Hugging Face files, nothing new is hosted. eval/pass2_cut.py
   checks the page's cut against the same cut made with the onnx library: identical nodes, inputs, outputs, initializers and opsets.
2. **Photos overlap.** The worker decodes the next photo while the GPU works, queues photo k's encoder and detector before it
   finishes photo k-1's crops, and keeps at most two photos on the GPU. The page keeps the next batch queued in the worker, so the
   GPU no longer waits for the page to save results and re-rank.

Tried and dropped:
- Asking the detector for only the box outputs without cutting the graph: same time (377 vs 378 ms), because onnxruntime runs the
  whole graph anyway.
- onnxruntime graph capture (replaying recorded GPU commands): fails in onnxruntime-web 1.31.1 (createBindGroup error); some nodes
  run on the CPU, which capture does not allow. A different onnxruntime version could change the numbers, so it was not tried.
- Batching the four prompts into one detector call: the detector has 165 reshapes fixed to batch 1, so it would need a re-exported
  model, and batched kernels could change the numbers. Queuing the prompts back to back (below) is what batching would buy without that.
- Sharing decoded photos between pass 1 and pass 2: decoding costs 3.6 ms of about 1,700, and holding decoded photos between the two
  scans would take gigabytes. Batching crop fingerprints across photos: at most about 15 ms per photo.

### Same results

| check | result |
|---|---|
| cut graphs vs whole graphs, same browser, 40 photos | `features_72`, logits, boxes and presence bit-identical on 40/40; largest logit difference 0 |
| old worker vs new worker, same browser, 201 photos (eval/pass2_ab.mjs) | boxes bit-identical 201/201; crop fingerprints bit-identical 201/201 |
| pass2.mjs, new page | street photo rank 34 -> 9; 259/259 harness buildings found; lowest crop cosine 0.9899 (the old page: the same three numbers) |
| detail prompts, page's path (cut graphs, prompts queued) vs today's path, same browser, the 150-photo sample (details_ab.html) | raw boxes identical on every prompt for 150/150 photos; also identical to the stored browser run (cache/detect/repeat.jsonl) for 150/150 |
| C5 page parity (parity.mjs; bars: min cosine >= 0.995, top 20 >= 19/20) | 0.99659; 9 of 9 trials 19-20/20: pass |
| C8 pass 1 speed (speed.mjs; bar <= 60 s per 1,000) | 33.6 s: pass |
| C6 end to end, filmed (buildings.spec.ts, the full spec once) | A 20/20 with the harness, 18 right; after 5 yes and 5 no marks 20/20 right; C 20/20; 0 disallowed hosts: pass |

### Speed

Another session's SAM 3 run used this GPU for most of the afternoon (two browser pages, from about 01:13), and the owner's own Chrome
was also drawing on it, so separate runs disagree by more than the change itself (before 1.96 s per photo, after 1.94 s, run 15
minutes apart; the old page later measured 2.5 s per photo for its last 33 photos of the same run). The speed is therefore measured
by taking turns on the same photos in one browser, which slows both sides alike:

| comparison | old | new | new/old |
|---|---|---|---|
| workers, blocks of 20 photos, first two blocks (before the other run started) | 1.67 s per photo | 1.43 s per photo | 0.86 |
| workers, all 201 photos (the other run started midway) | 2.72 s | 2.22 s | 0.82 |
| pages, 50 photos, steady rate from the 2nd photo, 4 runs each taking turns (eval/page_ab.mjs) | 3.61, 3.73, 4.29, 4.84 s | 3.19, 3.21, 5.02, 3.75 s | 0.92 (0.87 in the first round; the other session changed jobs during the second) |
| **pages, pass2.mjs on the 201 photos, GPU quiet (no other GPU job, 02:53-03:05), one after the other** | **1.62 s (27.1 min per 1,000)** | **1.40 s (23.4 min per 1,000)** | **0.86** |

**Per 1,000 photos with the GPU to itself: 27.1 minutes before, 23.4 minutes after** (the last row; the old page's 1.62 s per photo
matches the 1.62 s measured on 2026-12-26). Pass 1 is untouched.

### What the detail step would cost

Not added to the page (the owner has not decided). Measured with a quiet GPU on 40 photos of the 150-photo sample, encoder plus
prompts, each path with the building prompt alone and with all four, in rotating order (eval/detect_web/details_marg.html):

| path | building only | all four prompts | the three detail prompts add |
|---|---|---|---|
| today's (whole graphs, each prompt awaited) | 1,563 ms | 2,607 ms | 1,044 ms (about 350 ms each) |
| the page's (cut graphs, prompts queued back to back, read once) | 1,359 ms | 2,129 ms | 770 ms (about 255 ms each), 26% less |

With about 100 ms for the detail crops' fingerprints (details.md), pass 2 with the detail step would take about 2.27 s per photo,
**about 38 minutes per 1,000 photos** (on today's path about 2.76 s, 46 minutes). The boxes of the two paths are identical on every
prompt for 150/150 photos (table above).

### Progress display

Checked by eye in a real scan of 201 photos (eval/progress_film.mjs; film/progress-film.webm, the first 75 s at normal speed and the
rest at 16x; screenshots film/progress-1-quick-scan.png to progress-7-finished.png). Changes:
- Quick scan: the count and time left update every 64 photos (they updated only every 256, so a folder of a few hundred went
  straight from "Starting" to "Finished").
- Detailed scan: the count updates after every photo (it updated every 8, about 15 s apart). The time left leaves out the first
  photo, which also sets up the graphics card and takes several times longer, so the first estimate is no longer too high.
- The download says how much is loaded and how long is left ("Loading the building finder. 176 of 1,205 MB are loaded. Less than a
  minute to go."), and the setup step that follows has its own line ("Setting up the building finder on the graphics card. The
  scan starts in a few seconds.") instead of sitting at 100%.
- Before the hand-off the detailed row says what it will do ("Waiting for the quick scan to finish. Then it looks for the buildings
  in each photo."), and each starting line says the estimate is coming ("Working out how long this will take.").
- Under 90 s the time left reads "About a minute to go." instead of "About 61 seconds to go."

How steady and how right the time left was in that scan (the GPU was shared, so the scan took 12 minutes): 173 updates, it went up
once, and every shown value was within about 10% of the time really left (shown 12 minutes at photo 9 with 11 minutes left; 6 minutes
at photo 100 with 5.7 left; 2 minutes at photo 168 with 1.9 left). The quick scan showed three counts and never went up.

### Not identical

Nothing that the page computes changed. The one difference is between runs, not between versions: SAM 3 in fp16 on WebGPU can move a
box edge between two separate browser runs (one photo of 201, IoU 0.95, in both the old and the new page's pass2.mjs run), as noted
above; within one browser the old and new paths agree bit for bit.


## Automatic detail matching in the page (2026-12-27)

The owner: "I want a default for it to be on. But if we feel like it's essential to the scan then I want to keep it on automatically
and not have to switch for it." Decision: automatic, no switch. The page now does exactly what auto-detail.md froze and tested
(details_eval.py `det,P=capital+window+architectural_detail,fuse=post,auto=1`); nothing was retuned.

### What the page does (web/buildings/detect-worker.js, app.js, index.html, prep.js)

- Pass 2, same SAM 3 vision pass: after the "building" prompt, the detector runs three more times on the same `features_72` with the
  stored text constants for "capital", "window" and "architectural detail", queued back to back on the cut graphs and read once.
  The three constants (32 KB each, plus 256-byte masks) are the harness's own files (cache/detect/sam3_text_*.f32), served beside
  the page in web/buildings/sam3/; the hosted "building" constant is byte-identical to the harness's, so they come from the same export.
- Detail boxes follow the harness in its own two steps, not the one-line summary: details_crops.keep (pb.post at score 0.2, area
  0.1%, NMS 0.5, drop a box holding two kept boxes, at most 8, both sides >= 16 px), then details_eval kept() (score 0.3, area 0.2%,
  the 4 best per prompt). The order matters: the containment rule and the 8-box cap act on boxes the second step later drops.
- Each kept box: one square-crop DINOv2-224 fingerprint, in its own batch after the building crops (so building crops are computed
  exactly as before), stored in IndexedDB beside the building crops (`det: {boxes, embs}` plus the photo's W and H).
- The examples go through the same worker when the detector is up (pass 2, or a folder that already has detail crops); in pass 2
  they are queued ahead of the folder's photos. Their detail summary (best capital score, largest detail share, fingerprints) is
  saved with a saved fingerprint, and so is the example photo itself, so a fingerprint saved before its details were found gets
  them on a later visit.
- Search: when every example has its details and the folder has detail crops, the page computes the mean best capital score and
  the mean largest-detail share. At 0.5 or 0.3 or more, the diffused top 500 is re-ranked by rank + 3 x detail rank (units = the
  whole photo plus the kept detail crops on both sides, query-unit weights softmax(20 (c - b)), ties by folder order as the harness's
  stable sort). Otherwise the ranking is computed exactly as before. With yes/no marks, the re-ranked order hands out the same
  diffusion values in its new order, so the feedback blend sees the same spread of values as before (not covered by the harness).
- No switch. A folder checked before this change has no detail crops, so it ranks exactly as before.

### Two page-wide differences from the harness found and fixed

The first 150-photo parity run gave identical detail boxes on 140 of 150 photos; the other 10 all carried a non-sRGB colour
profile (Display P3 and similar), and no matching photo did. Both harness detection pages (detect_web/pool.html for buildings,
details.html for details) decode with the browser's default colour conversion; the worker decoded with `colorSpaceConversion:
'none'`. Now SAM 3 gets the default decode and the crops keep the unconverted pixels, which equal PIL's exactly (checked pixel for
pixel). This also applied to the building boxes all along (pass2.mjs tolerated it as "boxes that moved").

After that, one detail fingerprint of 883 was at cosine 0.929: a 16 px edge sliver grown to an 86 px square, nearly featureless.
The browser model was not the cause (the page's fingerprint equals PyTorch's on the page's own tensor, 0.999997); the resize was.
prep.js rounded with float weights, Pillow 13 resamples in fixed point (weights x 2^22, rounded away from zero, sum started at
2^21, shifted right 22 bits, clipped). prep.js now does the same integer arithmetic; on 109 crops and whole photos the page's
tensors equal Python's to float rounding (largest difference 4.8e-7, before up to 0.035). prep.js is shared by both scans, so the
quick scan's fingerprints now also equal the harness's (C5 below).

### Same results as the harness

| check | bar | result | met |
|---|---|---|---|
| detail boxes, 150-photo sample (details_page.mjs vs cache/detect/repeat.jsonl through the harness rule; details_page_ref.py) | equal | 150/150 photos identical, 883/883 boxes (coordinates, score, prompt) | yes |
| detail crop fingerprints of those boxes | cosine >= 0.98 | 883/883; lowest 1.0000 (rounded), median 1.00000 | yes |
| top 20, 700-photo dev folder, 6 dev example sets (details_top20.mjs, details_top20_ref.py; harness on the page's folder order) | 19-20/20, rule as the harness | rule on and off as the harness for 6/6, capital score and detail share equal to 3 decimals; top 20 shared 20, 19, 20 (rule on) and 20, 20, 20 (rule off) | yes |
| C5 page parity (parity.mjs, RES=results/v2) | min cosine >= 0.995, top 20 >= 19/20 | min cosine 1.00000 (was 0.99659); 9/9 trials 20/20 | yes |
| pass2.mjs | street photo in top 20; crop parity | rank 34 -> 9; 259/259 harness buildings with the same box (IoU >= 0.98; before, one box moved, IoU 0.95); lowest crop cosine 1.0000 (was 0.9899) | yes |
| C8 pass 1 speed (speed.mjs) | <= 60 s / 1,000 | 34.5 s | yes |
| C6 end to end, filmed (buildings.spec.ts, the full spec once, last) | its own bars | A 20/20 with the harness, 18 right; after 5 yes and 5 no marks 20/20 right; C 20/20; hosts: own, cdn.jsdelivr.net, huggingface.co, us.aws.cdn.hf.co; 0 disallowed | yes |

The six dev example sets (trial 0 of the order-dev dev part; the folder is 700 photos of the same trials' full-view pools, examples
and their near-copies left out): rule on for Corinthian full A (capital score 0.846), Ionic full C (0.803), Doric close C (0.617);
off for Doric full A (0.163, share 0.018), Ionic full A (0.368, 0.040), Corinthian close A (0.115, 0.208). Where the rule is on the
ranking really moves: the harness's top 20 shares only 16, 8 and 7 photos with its ranking without details. Where it is off, the
page's top 20 equals the ranking without details, 20/20. No fresh, held-out or fine data was used.

### Speed

GPU quiet (checked with ps before the chain; the checks ran one after another):

| run | before (2026-12-27, no details) | after (with details) |
|---|---|---|
| pass2.mjs, 201 photos | 1.40 s per photo, 23.4 min per 1,000 | **2.33 s per photo, 38.8 min per 1,000** |
| details_top20.mjs, 700 photos | - | 2.28 s per photo, 38.0 min per 1,000 |
| details_page.mjs, 150 photos | - | 2.28-2.30 s per photo |

The speed work's estimate was 2.27 s (38 minutes). The second decode for SAM 3 costs about 4 ms. The popover now says about 40
minutes per 1,000 photos. Pass 1 is unchanged (34.5 s per 1,000).

### Progress display

Filmed in a real 201-photo scan with four examples (progress_film.mjs; film/progress-film.webm, progress-0 to progress-8):
- The detailed-scan row says what it now does: "Finds each building and its details, such as column tops and windows, in every
  photo. It runs in the background after the quick scan." Before the hand-off: "Waiting for the quick scan to finish. Then it looks
  for each building and its details in every photo." When done: "Every photo is now compared building by building and detail by
  detail."
- The "Why are there two scans?" popover gains: "It also finds details in each photo and in your examples, such as column tops and
  windows. When your examples show clear column tops, or are close-ups of one detail, the results are also matched detail by detail.
  Other searches are ranked by whole buildings." and the time is about 40 minutes per 1,000 photos.
- A new line under the examples says what happens to them: "Looking for details in your examples, such as column tops and windows.
  The results may change a little when this is done." (from 7 s in the film), then one of "Your examples show clear details, such as
  column tops, so the results are also matched detail by detail.", "Your examples are matched building by building. Close-ups of one
  detail, or photos with clear column tops, are also matched detail by detail." (35 s in the film, before the folder's first photo
  was checked), or, while a folder has no detail crops yet, "...The results are matched detail by detail once the detailed scan has
  checked this folder." When the finder loads only for the examples, its download and setup lines go there instead of the scan row.
- The time left reflects the new speed by itself (it is measured): shown 7 minutes at photo 9 with 7.3 left, 4 at photo 100 with
  3.8 left, 2 at photo 150 with 1.9 left; 172 updates, it went up twice.

### Not identical to the harness

- Marks (yes/no feedback) together with the detail weight: the harness has no feedback for details, so this combination is the
  page's own choice (above), untested against a harness.
- The page's examples are always detected by SAM 3, while the harness counted a hand-cropped detail as share 1 (auto-detail.md,
  Uncertain); the page boxes the detail inside the crop.
- Examples from a fingerprint saved before this change have no photo stored, so their details cannot be found: such a search ranks
  as before until the examples are added again.
- A folder that pass 2 has only partly reached: photos not yet reached have only their whole photo as a unit, which is the harness's
  rule for undetected photos, so the re-rank applies to a partial folder as the harness would.
- Run-to-run: SAM 3 fp16 on WebGPU can still move a box between separate browser runs; in these runs no box moved (150/150, 259/259).

## What caused the match, shown on each result (2026-12-27)

The owner asked for the display-only answer to edge slivers (slivers.md): instead of changing the ranking, show the researcher which
part of the photo caused the match.

### What the researcher sees (web/buildings/app.js, index.html)

- On each result, once the detailed scan has checked that photo, the part that won is outlined in amber and the rest of the photo is
  dimmed a little: the building box that set the photo's score, or, when detail matching is on, the detail box (a column top, a
  window or another detail) that carried most of the detail score. A label in the corner says "Matched on this building", "Matched
  on this detail" or, in a quieter style with no outline, "Matched on the whole photo". Hovering gives the full sentence.
- When the box is mostly cropped out of the square-ish preview, the label says "Open to see what matched" and the tooltip says so.
- Opening a result shows the photo whole with the same outline and a sentence under it, for example "Matched on the outlined detail.
  The finder took it for a column top, and it looks like the details in your examples." or "Matched on the whole photo. No single
  building or detail in it matched your examples better than the photo as a whole."
- Before the detailed scan has reached a photo, its tile shows nothing (no outline, no label), because the answer could still change.
  The opened view then says "The detailed scan has not checked this photo yet, so for now it is matched on the whole photo."

How the winning part is chosen, from numbers the ranking already computes (nothing is recomputed differently): per building, the unit
whose fingerprint scored highest against the examples' prototype (whole photo or a building crop; this is s0 in rank()). With detail
matching on, each of the examples' units (whole examples and their detail crops) picks its best unit in the photo; those picks are
weighted by the detail step's own weights, and if the heaviest is a detail crop, that detail is shown. Otherwise the building rule
applies. The boxes are the detector's own boxes (the fingerprinted crop is a square around each box; the box is clearer to read).

### Ranking unchanged

| check | bar | result | met |
|---|---|---|---|
| explain_ab.mjs: 10 example sets x (no marks, 2 yes + 1 no), saved with their detail crops once, then ranked by app.js before this change and after, in fresh browsers on the 1,293-photo dev folder (pass 2 done) | every photo in the same place | 20 of 20 rankings identical over all 1,292-1,293 photos (3 with detail matching on, 7 off); the old page ranked the same twice | yes |
| pass2.mjs | street photo in top 20; crop parity | rank 34 -> 9; 259/259 harness buildings with the same box; lowest crop cosine 1.0000 (2.53 s per photo) | yes |
| details_top20.mjs, 700-photo dev folder, 6 dev example sets | 19-20/20, rule as the harness | rule on and off as the harness 6/6; top 20 shared 20, 19, 20 (on) and 20, 20, 20 (off), as before; pass 2 39.4 min per 1,000 | yes |
| C5 page parity (parity.mjs, RES=results/v2) | min cosine >= 0.995, top 20 >= 19/20 | min cosine 1.00000; 9/9 trials 20/20 | yes |
| C8 pass 1 speed (speed.mjs) | <= 60 s / 1,000 | 35.0 s | yes |
| C6 end to end, filmed (buildings.spec.ts, the full spec once, last) | its own bars | A 20/20 with the harness, 20 right; after 5 yes and 5 no marks 20/20 right; C 20/20 with the harness; 0 disallowed hosts | yes |
| frozen.sha256 | all OK | all OK | yes |

### Seen by eye (film/why-*.png, device pixel ratio 2, desktop 1280 px and narrow 390 px)

- Building won: why-building-*.png (doric search, #1), and a tall photo cropped in the tile: why-building-portrait-*.png.
- Detail won: why-detail-*.png (ionic column crops; the outline sits exactly on one capital) and why-detail-portrait-*.png.
- Edge sliver won: why-sliver-*.png (Art Nouveau search, #9: a thin slice of a pale green neighbour at the left edge wins, not the pink
  facade), why-sliver2-*.png (#12). The grid shows several more (#4, #8, #13).
- Whole photo won: why-whole-*.png.
- Before the detailed scan: why-pending-desktop.png (no outline, no label on any tile).
- EXIF orientation: why-exif-*.png. Three photos stored rotated with an orientation tag (6, 8, 3) beside upright copies: the boxes
  agree to within a pixel in shown coordinates (for example 269.1,156.8,623.5,642 upright and 270,156.7,622.6,641.6 tagged 8) and the
  outlines sit on the same building in the tiles and the opened view.
- Alignment holds under object-fit: cover in the 3:2 tiles (wide and tall photos), in the uncropped opened view, at both widths.

### Also fixed: the building finder sometimes failed to load

While testing, the detailed scan failed to start in most fresh visits with "The requested file could not be read". The model loader
(prep.js readAll) joined the downloaded 1.2 GB through a Blob, which Chrome can page to disk and then fail to read back. It now joins
the bytes in an array; the bytes are the same (pass2.mjs and the checks above load through it). In a test with the old loader it
failed 4 of 5 starts, with the new one 0 of 2, then 0 in every run since.

### Seen in the screenshots

- With column crops as examples and detail matching on, almost every top result is "Matched on this detail" (36-39 of the top 40); for
  street and building searches about half are a building and half the whole photo (top 40 of 10 sets: cache/explain/why.json).
- Edge slivers are now easy to spot: an outline hugging the photo's edge around a thin slice of a neighbouring building.

## The building finder downloads only after the user agrees (2026-12-28)

The owner asked that the 1.2 GB building finder (SAM 3 and the crop model) never download on its own. Now the first example photo or
folder of a visit opens a question: what the building finder is, why it makes the results more accurate, its size, and the buttons
"Download the building finder (1.2 GB)" and "Not now". After "Not now" the quick scan and search work as before; a banner (before a
folder is scanned) or the detailed scan row ("Waiting for the building finder download.") holds the same button. A browser whose model
cache already holds all seven files (prep.js cached(); fetchModel stores a file only after its whole download) is never asked. If a
download is cut off, the next visit asks again and fetches only the files still missing. A click during a quick scan starts the
download when that scan ends, so the quick scan is never slowed. The style model (170 MB, needed for every search) still loads by
itself; its banner now says it downloads about 170 MB once. Only the start of the download changed; the ranking code did not.

| check | bar | result | met |
|---|---|---|---|
| consent.mjs, fresh browser | question on the first example; no Hugging Face request for SAM 3 files before the click; after "Not now" search works and the detailed scan waits with the button; the click starts the download | all 12 checks pass | yes |
| consent.mjs, cached browser (copy of cache/handcrop_profile, port 61365) | no question after examples or a folder; detailed scan runs; no request to Hugging Face | all 4 checks pass, 0 requests to Hugging Face | yes |
| pass2.mjs (agrees through launch.mjs allowDownloads) | street photo in top 20; crop parity | rank 34 -> 9; 259/259 same box; lowest crop cosine 1.0000 | yes |
| C5 page parity (parity.mjs) | min cosine >= 0.995, top 20 >= 19/20 | min cosine 1.00000; 9/9 trials 20/20 | yes |
| C8 pass 1 speed (speed.mjs) | <= 60 s / 1,000 | 35.6 s | yes |
| C6 end to end, filmed (buildings.spec.ts; asserts the question and 0 SAM 3 requests before the click) | its own bars | A 20/20 with the harness, 18 right; after 5 yes and 5 no marks 20/20 right; C 20/20; 0 disallowed hosts | yes |

Screenshots (pixel ratio 2, 1280 px and 390 px): film/consent-ask-*, consent-declined-*, consent-declined-folder-*,
consent-downloading-*, consent-cached-*.

## Choosing the building meant in an example photo (2026-12-28, branch buildings-pick-example)

The owner asked that an example photo of a city block be searched for the one building he means, cut out by its shape and not a
rectangle, so the rest of the photo does not pollute the search. Now, once the building finder is in the browser, every example photo
is outlined building by building. A photo with two or more buildings opens a chooser by itself (once): the buildings are drawn by their
outlines, the user taps one or several, and the example becomes those buildings with everything outside their shape filled with a
neutral gray. "Use the whole photo" goes back to the photo as it was. A photo with one building, or none, stays a whole photo, and so
does every example while the building finder is not downloaded; the existing download question still decides that. The example's
thumbnail shows the cut-out and a tag ("One building", "2 buildings", "Whole photo", "No buildings"); clicking it reopens the chooser.

How the outlines are made: the folder scan's worker is untouched (it still cuts SAM 3 down to boxes for speed). A second copy of the
same worker file is started only for examples; it loads the encoder with its three feature maps and the detector with its mask output
(pred_masks, a 288 x 288 grid per box), keeps exactly the folder scan's boxes (same score, area and count rules), and returns a 0/1
grid for each. It is closed 20 seconds after the last example. Cost, measured in the page (pick_film.mjs, one browser): the first
example takes 9.6 s including loading the finder from the browser's store, a further one 4.9 s; the browser's GPU process grows from
0.5 GB to 7.0 GB while the outliner is loaded and falls back to 3.4 GB after it closes (the detailed scan alone: 0.6 to 5.7 GB).
The detailed scan is never slowed: outlining waits while a scan runs.

Fill outside the building: neutral gray (124,116,104, the image mean), a blur of the photo, or the plain rectangle around the building
(the folder scan's own square crop). On dev data the three tie (below), so gray stays: it is what the owner asked for, a true cut-out,
and it is what the thumbnail shows. Switching to the rectangle is one word (FILL in app.js).

Benefit on dev data only (pick_eval.py; never held-out, fine, order-test, wide-test or fresh photos). The 499 dev photos of the wide
pools were outlined by the page's own worker (pick_outline.mjs); I marked the target building by eye on numbered outline sheets
(pick_sheet.py) for 149 photo-style pairs, before seeing any result: 90 photos have a target among two or more buildings, 40 had no
building under the 4% rule, the rest were skipped as ambiguous (results/v2/pick/labels_eye.json). Each example set searches the dev pool
with the example's own place excluded, ranked by the page's per-building rule. Top-20 precision (share of the top 20 that is the right
style), paired bootstrap 95% intervals:

| examples | whole photo | largest building | rectangle | gray cut-out | blur cut-out |
|---|---|---|---|---|---|
| 1 example (90 sets, 15 styles) | 0.551 | 0.600 | 0.672 | 0.666 | 0.670 |
| 3 examples (20 sets per style, 12 styles) | 0.632 | 0.683 | 0.685 | 0.686 | 0.676 |

- With one example, choosing the building beats the whole photo by +0.114 (gray, +0.074 to +0.156) and +0.121 (rectangle, +0.080 to
  +0.163); simply taking the largest building gains only +0.049 (-0.001 to +0.098), so the user's choice matters.
- With three examples every way of cutting gains about +0.05 (gray +0.053, +0.038 to +0.070), and choosing is no better than the largest
  building: three examples already outvote the noise of any one.
- Gray against rectangle: -0.007 (-0.030 to +0.015) with one example, 0.000 with three. Split by place into two halves, the halves
  disagree (half A favours the rectangle with three examples, half B favours gray), so the data cannot choose the fill.
- Per style, gray helps most where neighbours differ in style (baroque 0.16 -> 0.63, gothic 0.50 -> 0.68, renaissance) and hurts Spanish
  mission, whose white walls look like the gray fill (0.86 -> 0.36 with one example; rectangle 0.71). Brutalist is low in every mode.

How overfitting was avoided: no number was tuned. The boxes, the score and area rules, the ranking and the detail rule are the folder
scan's own; the only choice made from data was the fill, and the data did not decide it. The targets were marked by eye before any
result was seen (except a first debug run on 40 sets, which found a bug in my script, not in the labels). An automatic oracle
(SigLIP text matching) was tried first and dropped: it chose the wrong building in about half the sampled photos. The two place halves
were checked separately and the conclusions above hold in both, except the fill choice, reported as a tie.

The automatic detail rule with chosen buildings (pick_detail.mjs): details count only when their centre lies inside a chosen
building, and the detail share is measured against the chosen building. On the six dev detail sets of details_top20_ref.json, with the
largest building chosen in every example that has two or more, the rule stayed on for all three "on" sets and off for all three "off"
sets, with the same plain note to the user.

Nothing changes for users who do not choose: before any choice, and after "Use the whole photo", the example's fingerprint equals the
whole-photo fingerprint bit for bit (pick_film.mjs), and the folder scan's code path is unchanged.

Checks run once on the final code (rebased on main with scroll-to-load, both features in), GPU shared with other work:

| check | bar | result | met |
|---|---|---|---|
| frozen hashes (frozen.sha256) | all OK | 36/36 OK | yes |
| ranking A/B against main (explain_ab.mjs ab origin/main, 20 saved searches) | every photo in the same place | 20/20 identical order | yes |
| C5 page parity (parity.mjs, RES=results/v2) | min cosine >= 0.995, top 20 >= 19/20 | min cosine 1.00000; 9/9 trials 20/20 | yes |
| C8 pass 1 speed (speed.mjs) | <= 60 s / 1,000 | 34.8 s | yes |
| pass2.mjs | street photo moves up; crop parity | rank 34 -> 9; 259/259 same box; lowest crop cosine 1.0000 | yes |
| details_top20.mjs | rule and top 20 as the harness | 6/6 rules match; top 20 20,19,20,20,20,20 of 20 | yes |
| C6 end to end (buildings.spec.ts) | its own bars | A 20/20 with the harness, 18 right; after marks 20/20 right; C 20/20; 0 disallowed hosts | yes |
| pick_film.mjs | chooser, bit-for-bit whole photo before choosing and after "Use the whole photo", no errors | all pass | yes |
| pick_detail.mjs | detail rule unchanged with chosen buildings | 6/6 | yes |

Pass 2 ran at 4.0-4.6 s per photo in these runs, against 1.6-1.9 s alone: the GPU was at 96-100% use from other work before my runs
started. A first run also showed that outlining could start between the quick scan and the detailed scan and load the building finder
twice; fixed (outlining now waits for both scans).

Screenshots (pixel ratio 2, 1280 px and 390 px): film/pick-1-outlines-* (the chooser on a Prague city block with three buildings
outlined), film/pick-2-chosen-* (one building chosen: the rest dimmed, the cut-out shown), film/pick-3-examples-* and
film/pick-4-results-* (the example tagged "One building" and the results of a dev folder search).

## How closely each result looks like the examples (2026-12-28, branch buildings-pick-example)

The owner asked to see how close each match is, and where the strong matches end, with no change to the ranking. In an album with no
other building of the searched style the top 20 still fills up with look-alikes (improve.md on branch buildings-improve: glass towers
seen from below score up to 0.69 against Tribune Tower examples, real neo-Gothic towers average 0.44 and reach 0.80), so the raw score
is not a scale a researcher can read.

What the page shows: each result carries "Looks very similar", "Looks somewhat similar" or "Looks less similar", and a dashed line
marks where the very similar results end ("Above this line, 14 of the 16 photos look very similar to your examples. Below it, few
photos do.", or "No photo in this folder looks very similar to your examples. The closest ones come first."). The words say how alike
photos look, never that they share the style.

The scale (closeness.py fit, dev searches only: the 15 dev classes, every 5th trial, shapes A/B/C, with four examples and with one): a
photo's best-unit score (the same number the ranking starts from) in standard deviations above the mean of the searched folder. A scale
"means the same across searches" when the value at which 80% of the photos above it are the searched style varies little from search to
search. Spread of that value between searches (interquartile range, in standard deviations of all values):

| scale | 4 examples | 1 example |
|---|---|---|
| raw score | 1.29 | 1.58 |
| score / the examples' agreement with each other | 1.24 | 1.58 |
| (score - folder median) / (agreement - folder median) | 1.19 | 1.58 |
| standard deviations above the folder mean (chosen) | **0.56** | **0.89** |

The chosen scale also lands at the same place with one example and with four (median 3.30 and 3.35). The lines are round values from
it: 3.3 or more is "very similar" (on dev 85% of those photos were the searched style), 2.3 to 3.3 "somewhat similar" (51%). The divider
goes after the last very similar result before five results in a row that are not, so a single somewhat similar photo does not cut the
list short.

Checked once on the realistic album of improve.md (closeness.py check; nothing tuned on it), three Tribune-like examples per search:

| search | very similar per search | of them right / look-alikes | look-alikes labelled very similar in the top 20 | divider at |
|---|---|---|---|---|
| owner's case: the tower's own photos plus night streets, glass towers, people, streets | 15.7 | 10.5 / 1.5 | 1.4 of the 4.0 look-alikes there | 17.2 |
| the same with one example | 14.9 | 9.7 / 1.7 | 1.3 | 16.1 |
| full album (other neo-Gothic towers too) | 22.2 | 17.5 / 0.5 | 0.35 | 24.9 |
| nothing of the style at all, look-alikes only | 7.3 | 0 / 7.3 | 6.4 | 7.7 |
| dev searches, 4 examples | 70.2 | 59.8 / - | - | 74.2 |

Honest limits: the labels separate most look-alikes (in the owner's case 1.4 of 4.0 in the top 20 stay "very similar", against 2.8 with
the examples-agreement scale), but not all, and an album with nothing of the style still shows a handful of very similar look-alikes,
because to the model a glass tower seen from below does look like a Gothic tower seen from below. No scale tried fixes that; it is why
the words say "looks", and why "No photo looks very similar" appears only when the folder truly has nothing standing out.

Ranking untouched: explain_ab.mjs ranked 20 saved searches (10 example sets, each with and without yes/no marks, 1,293 dev photos)
with the page before and after: every photo in the same place (closeness_ab.json).

Screenshots (pixel ratio 2, 1280 px and 390 px): film/near-1-top-* and film/near-2-divider-* (closeness_film.mjs: three photos of the
Tribune Tower against the owner-like album, quick scan only).

## Follow-ups: graphics memory, the divider, and how far to trust the labels (2026-12-29)

**Graphics memory** (pick_memory.mjs: the browser's GPU process sampled every half second, models served locally):

| | peak |
|---|---|
| before: the example outliner beside the loaded detector | 7.75 GB |
| low-memory mode: they take turns (the idle detector is closed first) | 6.43 GB |
| the detailed scan of a folder, for comparison | 7.36 GB |

The owner does not want the fast path slowed for small machines, so both stay loaded where there is memory (nothing reloads). Only
when the browser reports under 8 GB of memory (navigator.deviceMemory, or ?lowmem=1) do they take turns, which costs a few seconds of
reloading the finder later. Failures fall back gracefully, tested by forcing them: with the graphics card destroyed inside the outliner,
and with the outliner failing to start, the example stays the whole photo (fingerprint equal bit for bit), the page says "The buildings
in one example photo could not be outlined on this computer, so it is searched as a whole photo.", and a folder scanned afterwards
finishes its detailed scan. A job with no answer in two minutes counts as failed too.

**The divider** now sits only between full rows, at the row end nearest to where the very similar results end, and moves when the
number of columns changes; it says "The photos above look most like your examples. Below this line they look less alike."

**How far to trust the labels** (closeness.py check; "right" = the searched style by the dataset's labels):

| searches | "very similar" right (top 50) | "somewhat similar" right (top 50) | "less similar" right (all) |
|---|---|---|---|
| dev, 4 examples | 85% (89%) | 51% (74%) | 1% |
| dev, 1 example | 80% (86%) | 49% (68%) | 1% |
| realistic, owner's case, 3 examples | 67%, 10% look-alikes, the rest unlabelled views such as skylines with the tower | 6% | 0% |

"Very similar" and "less similar" are reliable as statements about how alike photos look; "somewhat similar" is close to a coin toss,
which is what the words say. The skyline views marked "very similar" in the Tribune screenshot are photos from the tower's own Commons
category that show it among other towers, so they do look like the examples; a neo-Gothic tower marked "somewhat" is a real miss of the
look-based scale. The labels never claim a style.

Checks re-run once on this code: frozen 36/36 OK; ranking against main identical in 20/20 saved searches; C5 min cosine 1.00000,
9/9 trials 20/20; C8 39.2 s per 1,000; pass2.mjs rank 34 -> 9, 259/259 same box; details_top20 6/6 rules, top 20 20,19,20,20,20,20;
C6 passes (A 20/20 with the harness, 18 right, 20 right after marks, C 20/20, 0 disallowed hosts); pick_film and pick_memory pass;
closeness_film: one divider at a full-row end. Screenshots: film/near-1-top-*, film/near-2-divider-*, film/pick-*.

## Drawing a box, and one label read from the ranking itself (2026-12-29)

**A box for any building.** The finder outlines only what it recognises as a building, so a researcher could not choose a building it
missed, such as one cut off at the edge of the photo. Now they can drag a box around any part of an example photo, with the mouse or a
finger. The chooser always ends with "To choose any other building, drag a box around it." A box that frames an outlined building
(overlap 0.6 or more) chooses that outline; any other box is fingerprinted from its own rectangle, cut out the same way as a building
(gray around it, the same crop and size rules). Boxes and outlines can be combined; tapping a box removes it; "Use the whole photo"
brings back the original fingerprint bit for bit. Choosing stays optional: nothing chosen means the whole photo, as before. Details
(column tops) inside a box count for the auto detail rule just as inside a chosen outline.

pick_box.mjs (Old Town Square photo, three buildings outlined, the Old Town Hall tower in the middle not outlined) passes: a mouse box
around the tower becomes its own building (fingerprint changes, tag "One building"), a box framing an outlined building chooses that
outline, a tap removes the box, a touch drag at 390 px draws a box around a house cut off at the right edge and a touch tap removes it,
the whole photo comes back bit for bit, no page errors. Screenshots: film/box-0-dragging-desktop.png, film/box-1-drawn-desktop.png,
film/box-2-outline-and-box-desktop.png, film/box-3-touch-narrow.png.

**Why a "somewhat similar" result could sit above a "very similar" one.** The labels were read from each photo's own first score
(its best unit against the examples), while the order also uses the neighbour step (diffusion), the detail matching and the yes/no
marks. Two photos could therefore swap places without their labels swapping. Now the label is read from the order itself: the page
counts N, the photos whose first score is at least 3.3 standard deviations above the folder's mean, and labels the first N results of
the final order. A label can never sit below a result without one, also after marking. The divider sits after the row that holds the
last labelled result, so no label is ever below it. The ranking is untouched.

**One label, not three.** The threshold was refit on dev searches (closeness.py fit2, every 5th trial) for this prefix rule; the share
of labelled photos that are the searched style:

| threshold (sd above the folder mean) | 2.5 | 2.8 | 3.0 | **3.3** | 3.6 | 4.0 |
|---|---|---|---|---|---|---|
| dev, 1 example | 70% | 76% | 79.5% | **84%** | 87% | 89% |
| dev, 4 examples | 73% | 79% | 83% | **88%** | 91% | 94% |

3.3 is the lowest threshold at 80% or more for both; it is unchanged from before. Checked on searches the fit never saw (closeness.py
check2 3.3, dev trials offset by one):

| searches | photos labelled per search | labelled photos that are the style |
|---|---|---|
| dev, 4 examples | 70.7 | 87% |
| dev, 1 example | 64.9 | 82% |
| realistic album, owner's case (3 Tribune photos) | 15.7 | 68% (91% counting the tower's own skyline views), 9% look-alikes |
| realistic album, 1 Tribune photo | 14.9 | 66%; 3% of searches label nothing |
| realistic album, the style well represented | 22.2 | 79% |
| realistic album, nothing of the style in it | 7.3 | 0%: all look-alikes |

"Very similar" is right at least 80% of the time on dev, so it stays, and "somewhat similar" (close to a coin toss before) and "less
similar" are gone; the divider remains. The last row is the honest limit: when the folder holds nothing of the style, the closest
look-alikes are still labelled, which is why the words say "looks", never "is the style".

Avoiding overfitting: one number was chosen (the threshold), from a fixed grid, on dev trials only, and the choice was checked on dev
trials the fit did not use and on the realistic album; no held-out, fine, order-test, wide-test or fresh split was touched.

A fresh review of the diff found, and this round fixed: (1) drawing or removing a box did not reset the detail cache, so after the
detailed scan the detail step could use stale numbers; the cache key now changes with every change of the chosen buildings. (2) A box
still being read when the chooser was closed crashed quietly and left the results stale, and one read when "Use the whole photo" was
pressed came back afterwards; a box is now dropped when the choice changed meanwhile, kept when only the chooser closed, and the
chooser says "Reading the box you drew…" meanwhile (pick_box steps 6 and 7). (3) A box decoded the whole photo at full size; now only
its square is decoded, made opaque. (4) A second finger no longer takes over a drag. Not changed: on a phone a swipe on the photo
draws a box rather than scrolling the page (the text and margins still scroll); a box needs the chooser, which opens only when the
finder outlined the photo.

Checks on this code: frozen 36/36 OK; C5 min cosine 1.00000; C8 35.8 s per 1,000; pass2.mjs rank 9, 259/259 same box; details_top20
6/6 rules, top 20 20,19,20,20,20,20; C6 passes (A 20/20 with the harness, 18 right, 20 right after marks, C 20/20, 0 disallowed
hosts); pick_memory passes (forced failures fall back; peak 9.0 GB while outlining with other test browsers running, 7.2 GB in the
detailed scan); see the final lines for the box, ranking A/B, pick and label checks.
Final lines, rerun after the fixes: pick_box 11/11 checks pass (including both new steps); ranking against main identical in 20/20
saved searches (closeness_ab.json); pick_film and closeness_film (labels a prefix of the order before and after one yes and one no,
divider after the last labelled row) pass.

## A percentage match on every result, and a box only where it holds (2026-12-30, branch buildings-label-off)

**Why the label went.** The owner searched a 2,600-photo city album with four Tudor house photos; the first 25 results were labelled
"Looks very similar" (brick alleys, rowhouses, a taxi). The label counted photos 3.3 standard deviations above the folder's own mean,
so it said "stands out in this folder", never "looks like the examples". A folder with none of the style was never tested. It is
switched off (6cc381c) and replaced.

**The number.** Each result shows "N% match", computed from its best-unit score s0 alone (the cosine of its best unit, whole photo or
building, to the examples' mean). s0 depends only on the photo and the examples, never on the rest of the folder. Album-independent
alternatives compared on dev searches (whole photo only, nearest single example, s0 against a fixed background of 1,000 photos)
separate matches from non-matches about equally (pooled AUC 0.953-0.977); the background version was slightly better but would need
a background shipped with the page, so s0 was kept. eval/match.py maps s0 to "of 100 photos with this score, this many were the
searched style": an isotonic fit on dev trials 0, 10, 20, 30, 40 (15 classes, shapes A/B/C), one table each for 1, 2, 3 and 4 or more
examples, with the style weighted to 1 photo in 100 of the folder (dev folders hold about 5 in 100; a researcher's own album usually
fewer). Every number below comes from tables fitted without the searched style (leave one style out), because a review found that the
test trials share every true-match photo of a style with the fit trials. The top is capped at the share of real matches seen there on
unseen styles: 67% with four examples, 70-72% with fewer. (A second isotonic step on out-of-style predictions was tried and was worse
at the top.)

Calibration on unseen styles, test trials (shown vs real share): four examples 15 vs 15, 24 vs 23, 38 vs 39, 63 vs 61; one example
14 vs 15, 23 vs 22, 38 vs 39, but 60 vs 41 in the 50-70% band and 72 vs 66 above. So with one example, numbers between 50 and 70 are
too high by about 20 points.

**With and without the style in the folder** (top 20 of each search, as shown; 10th / 50th / 90th percentile):

| searches | real matches | other photos | the number 1 result | top-20 photos at 50% or more |
|---|---|---|---|---|
| dev, 4 examples (225 searches) | 14 / 45 / 67% | 5 / 23 / 58% | 28 / 63 / 67% | 41% |
| dev with the style taken out of the folder | - | 2 / 14 / 48% | 15 / 37 / 67% | 9% |
| dev, 1 example | 10 / 34 / 72% | 4 / 16 / 46% | 26 / 52 / 72% | 27% |
| dev, 1 example, style taken out | - | 2 / 11 / 43% | 13 / 33 / 72% | 8% |
| realistic album, owner's case (3 Tribune photos) | 36 / 71 / 71% | 15 / 46 / 71% | 71 / 71 / 71% | 67% |
| realistic album, no neo-Gothic building left | - | 0 / 10 / 52% | 9 / 52 / 71% | 10% |

**On the page** (match_film.mjs, the real page with the real models):

- Style present: 450 street photos plus 16 Tudor houses downloaded from Flickr through Openverse (not Wikimedia Commons), searched
  with 4 other Tudor photos as examples. The 11 top results are Tudor houses at 67% (the most any result can show with 4 examples),
  the 12th Tudor house shows 32%, and every street photo shows 0 or 1%. Four Tudor houses ranked lower and show 0 to 1%.
- Style absent: the same 4 Tudor examples against the 450 street photos alone, after the detailed scan. All of the top 20 show 0%.
- The owner's own album (numbers only, run locally; no photo was looked at or sent anywhere): 23%, 23%, 3%, 2%, 2%, then 1% and below.
- Marking a photo yes keeps its own number and does not lower the numbers above it; a yes on the 30th result left the top 10
  unchanged. The numbers never rise down the list in any of the three searches.

**Every check rerun on this branch:** ranking A/B against main 20 of 20 searches identical; frozen check 0 failures; C5 lowest
cosine 1.00000; C8 1,000 photos in 34.9 s; pass2 259 of 259 boxes the same; C6 passes (18 right, 20 after feedback, no outside
hosts); details_top20 all 6 match the harness; pick_film, pick_box and pick_memory pass (peak graphics memory 9,046 MB while
outlining, 7,276 MB in the detailed scan); match_film present, absent and album pass. A fresh review of the diff found no ranking or
missing-number bug; its one wording fix (the tooltip now says a photo marked yes shows its own number) is in.

Limits, plainly: the number is low in most folders without the style, but not always. With the style removed from dev folders the
top result still showed 55% or more in a quarter of searches; in the realistic album without any neo-Gothic building, half the
searches showed 52% or more at the top (night skylines and glass towers that look alike to the model). The number says how often
photos that look this alike were the style in our tests, not that this photo is. Not measured: a chosen building or drawn box as the
example (dev examples are whole buildings whose largest crop is nearly the whole photo, so the check moved nothing), more than four
examples, and the numbers before the detailed scan (whole photos only, so they read a little lower until it has checked a photo).

**Rank and number can disagree.** The order also uses neighbours (diffusion), details and marks, so in 31% of neighbouring pairs in a
dev top 20 the lower photo's own number was higher (38% with the style removed). Rounding to 10 still left about a quarter. The page
shows a running minimum down the order: a number never rises, it is never above the photo's own number, and it is lowered by about
4-5 points on average; the tooltip says some show less than their own. A photo marked yes keeps its own number and lowers no other,
because a yes can lift a low photo to the top (a review caught that it would otherwise pull every number below it down). The ranking
is unchanged: 20/20 saved searches identical to main (match_ab.json).

**The box.** A blind reader labelled what 240 boxes from dev and realistic searches show, and 133 building boxes from the street-level
folder searched with 15 dev example sets. Building boxes from dev and realistic: 220 of 221 on a building as drawn today (the 19
detail boxes: 18 right). Street: 118 of 133 (trees, walls, blurred edge strips, one sign). Rules were compared on one half of each
sample and judged on the other. Chosen: draw a building box only when it covers at least 5% of the photo and is not a strip under 15%
wide along the edge. Street: 101 of the 107 kept are on a building (94%; check half 50 of 53, against 58 of 66 before); the 26 dropped
held 9 wrong and 17 right boxes. Dev and realistic: all 206 kept are right. The counts of wrong boxes are small (3 against 8 on the
street check half), so the 94% is a rough figure. A dropped box says "Matched on a small part" ("too small or too close to the edge
to outline reliably"), not "the whole photo", which would be untrue. Detail boxes are small by nature and stay as they are. Remaining
misses on street photos: trees and walls that fill a large box. Screenshots: film/match-present-*, film/match-absent-*.
