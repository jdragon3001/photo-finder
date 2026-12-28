# Column orders on an independent order-dev set (capitals brief, 2026-12-25/26)

Question: when the examples are Ionic or Corinthian (full temple photos, or close-ups of capitals, the owner's case), does the search rank
its own order first? And can a method fix it without lowering the dev broad mean (0.916, rule: at most -0.005)?

Nothing here touched the fine or held-out splits, and no file in results/v2/frozen.sha256 changed.

## The order-dev set

- 4,713 free-licence Commons photos in 2,510 groups (eval/data/v2/orders/photos.csv). Sources: the trees under Ionic / Corinthian /
  Doric / Composite capitals, columns, orders and pilasters, plus ancient-temple trees (orders.py crawl, list, photos).
- Independent of v2: a photo was dropped when it, its categories or their parent categories link to any v2 building, when a category
  name holds a v2 building's category name or all its significant words, or when it is a near-duplicate (pHash <= 6) of any v2 photo.
  7,240 listed files were dropped this way.
- Groups: the Wikidata item nearest the photo's own categories (a building, or coarser: a site or city), else its Commons category.
  Trials never put one group in both examples and pool.

Two readings, both blind (contact images carry no names, sources or scores), all readers Opus:

1. The existing style pipeline (reader_A, reader_B, reader_C; no Haiku first pass, so loose capitals could not be dropped as
   "objects"): 3,978 kept, 735 contested (labels.csv). It labels an order only on ancient buildings, so it gives just 19 Doric,
   64 Ionic and 194 Corinthian photos, and almost no full temples: too thin for this question. The owner's case (a column photo,
   any age) needs the order whatever the building's age.
2. A column-order reading made for this probe (briefs/order_reader_A.md, order_reader_B.md, two differently worded briefs, same
   blind sheets): order of the visible capitals (doric incl. Tuscan, ionic, corinthian incl. Composite, none, unclear) and view
   (close = capitals fill about a fifth or more of the frame; wide). An order counts only when both readers name it; a view only when
   both agree. Both readers against 48 photos I labelled blind first: 35/48 and 34/48 exact. Agreed labels: 33/45 exact. Of the 12
   misses, 11 are on the order / unclear / none boundary. 1 is an order swap (readers said Ionic, I said Composite = corinthian).

| order | close-up photos (groups) | wide photos (groups) | all incl. view-split (groups) |
|---|---|---|---|
| doric | 35 (29) | 261 (199) | 301 (224) |
| ionic | 305 (215) | 639 (455) | 965 (642) |
| corinthian | 649 (436) | 650 (411) | 1,352 (801) |
| none / unclear / contested | 179 | 1,779 | 2,095 |

Trials (orders_eval.py build, seed 0, data/v2/orders/trials.json.gz): per order, 30% of its groups give examples, 70% go to the pool.
Query kinds: `full` = examples with the agreed wide view, `close` = agreed close-ups. Shapes A (4 photos of one group), B (2+2), C (4
groups), 50 trials each. Pool: every order-dev photo outside the example groups (right only if its agreed order is the target),
plus 1,500 v2 photos of the 15 dev broad classes and non-class photos, plus 250 COCO photos. About 5,800 photos; the target is
3-10% of the pool. Doric close-ups are thin: 8 example groups, so shape C only, and only 21 pool close-ups.

## Results

Order-dev: mean top-20 precision over shapes, every 2nd trial (25 per kind and shape). Dev: the 15 dev broad classes, all trials,
same scorer as model-selection.md (shipped method reproduces 0.9165).

| method | Doric full | Doric close | Ionic full | Ionic close | Corinthian full | Corinthian close | dev broad mean |
|---|---|---|---|---|---|---|---|
| shipped: regions 0.5 + diffusion | 0.062 | 0.039 | 0.221 | 0.138 | 0.248 | 0.897 | **0.9165** |
| regions 0.9 + diffusion (query-side emphasis) | 0.036 | 0.023 | 0.213 | 0.083 | 0.168 | 0.898 | |
| 8x8 patch chamfer 0.5 + diffusion | 0.059 | 0.040 | 0.219 | 0.137 | 0.248 | 0.898 | 0.919 (every 5th) |
| **fingerprint patches w 0.5, beta 10 + diffusion** | 0.061 | 0.041 | 0.215 | 0.159 | 0.267 | 0.918 | **0.9176** |
| **fingerprint patches w 0.7, beta 20 + diffusion** | 0.051 | 0.048 | 0.210 | 0.191 | 0.265 | 0.939 | **0.9179** |
| CLS prototype, no diffusion | 0.249 | 0.120 | 0.350 | 0.507 | 0.381 | 0.881 | |
| regions 0.5, no diffusion | 0.255 | 0.121 | 0.381 | 0.496 | 0.385 | 0.889 | 0.889 (every 5th) |
| 16x16 patch chamfer, no diffusion | 0.267 | 0.124 | 0.385 | 0.519 | 0.379 | 0.899 | |
| 8x8 patches at 896 px, no diffusion | 0.269 | 0.123 | 0.377 | 0.524 | 0.381 | 0.897 | |
| fingerprint w 0.7, beta 20, no diffusion | 0.309 | 0.148 | 0.417 | 0.630 | 0.424 | 0.954 | 0.8865 |
| fingerprint w 0.9, beta 30, no diffusion | 0.365 | 0.151 | 0.434 | 0.679 | 0.454 | 0.971 | 0.8600 |
| gate: no diffusion when the undiffused top 20 fits the examples' patches better (tau 0.01 / 0.02 / 0.04) | 0.199 / 0.117 / 0.065 | | 0.322 / 0.233 / 0.221 | 0.434 / 0.265 / 0.138 | | | 0.903 / 0.914 / 0.919 (every 5th) |
| contrastive query (minus the centroid of its neighbours) | | | | worse than CLS on every setting | | | |

Fingerprint patches (label-free, generic): each photo keeps an 8x8 grid of DINOv2 patch means. Each example patch is weighted by
exp(beta x (how well the other examples match it - how well an average photo in the folder matches it)), so patches that all examples
share and the folder does not (volutes, acanthus) count most, and sky or plain stone count least. Score = (1-w) x CLS prototype + w x the
weighted mean of each example patch's best match in the photo.

OWLv2 detector (idea 3), scored on order-dev photos only, because crops exist only for those (fingerprint w 0.7 beta 20, no diffusion,
plus lam x capital-crop match): Ionic full 0.406 -> 0.456 (lam 0.5), Ionic close 0.625 -> 0.604, Corinthian full 0.395 -> 0.439,
Corinthian close 0.953 -> 0.942. A small, mixed gain for a second large model.

## What the numbers say

1. Diffusion is the cause. Diffusion is the step that lifts the broad styles (+0.03 on dev). It spreads a query through its
   neighbourhood, and for an order query that neighbourhood is every capital or every temple ruin, whatever the order. Removing it
   triples Ionic close-up precision (0.14 -> 0.50) and quadruples Doric full (0.06 -> 0.26), but it costs the dev mean 0.03. That breaks
   the 0.005 rule.
2. Under the rule, the best is the fingerprint score with diffusion: dev 0.9179 (+0.001), Corinthian close 0.897 -> 0.939, Ionic close
   0.138 -> 0.191. Ionic, Doric and full-photo queries stay far below 0.90.
3. No label-free switch was found that turns diffusion off only for fine queries. The gate keeps dev only when it almost never
   fires, and then the order gain is gone.
4. A close-up query finds close-ups only. In every method, none of the top-20 hits of an Ionic close-up query is a wide building photo.
   A capital photo does not yet find temples carrying that capital.
5. More pixels (896 px) and finer grids (16x16) add about 0.01: resolution is not the limit.

## Cost to the page

- Fingerprint patches: no new model and no extra embedding time, because the 8x8 grid comes from the same forward pass. Storage is 64
  vectors per photo instead of 15: about 98 KB instead of 23 KB in fp16, so +75 MB per 1,000 photos. Search adds a matrix product of
  about 13 GFLOP per query over 1,000 photos, plus weights from a 300-photo sample. That is an estimate, not measured in the browser.
- 896 px: about 4x the 448 embedding time, for no gain.
- OWLv2 base: 155 M parameters (about 310 MB fp16 download), 0.26 s per photo on this Mac's GPU. That is about 4-5 minutes per 1,000
  photos before the crop embeddings, and likely several times slower in a browser (not measured).

## Recommendation

- Ship the fingerprint score with diffusion (w 0.7, beta 20) as the default only if the owner wants the small gain: dev +0.001,
  Corinthian close-ups 0.90 -> 0.94, Ionic close-ups 0.14 -> 0.19. It costs storage, not time. Re-run the page checks (C5-C8) first.
- For the owner's case (upload a few capital photos), offer a "match the detail" option that the user turns on. It uses the fingerprint
  score without diffusion (w 0.9, beta 30): Ionic close-ups 0.68, Corinthian close-ups 0.97, Doric full 0.37, Ionic full 0.43. Off by
  default, so the broad-style numbers do not change. This is a product decision for the owner. It still misses 0.90 for Ionic and Doric.
- Do not add OWLv2 or 896 px.

## Still uncertain

- The order labels are two-reader agreement, checked against only 48 of my own blind calls (33/45 agreed exact, 1 order swap). That is
  far less audit than v2's 300-photo audit.
- Doric close-ups are thin (35 photos, 8 example groups). Their numbers are rough.
- Order-dev precision is over every 2nd trial; the dev numbers marked "every 5th" are on a fifth of the trials, where the shipped method
  scores 0.919 instead of 0.9165.
- Groups are coarser than buildings where Commons links only a site or city, and some loose capitals are grouped by their Commons
  category. A few same-building pairs may sit across example and pool.
- The cost figures for search time and OWLv2 in the browser are estimates; nothing was run in the page (web/ untouched).

Files: eval/orders.py (gather, read, merge), eval/orders_eval.py (trials, methods, scores), eval/orders_embed.py (patch grids),
eval/orders_owl.py (detector crops), eval/data/v2/briefs/order_*.md, eval/data/v2/orders/ (photos, labels, trials, per-method
results res_*.json, logs).
