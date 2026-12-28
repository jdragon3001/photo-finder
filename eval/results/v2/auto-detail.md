# Automatic detail weight (Task A, 2026-12-27)

The owner: "I want a default for it to be on. But if we feel like it's essential to the scan then I want to keep it on automatically
and not have to switch for it. ... the most important things are accuracy, not speed."

details.md showed that a fixed detail weight that is always on lifts column searches but costs street and skyline searches. This
change lets the weight decide itself for each search, from the examples alone, with no labels at search time.

Every number below comes from the shipped model (DINOv2-base 224 px, `dinov2-b`) and SAM 3 fp16 boxes, through the same matcher as
details.md (`details_eval.py`: prompts capital, window, architectural detail; the diffused top 500 re-ranked by
rank + lam x detail rank). Weight 0 is today's page. The fine and held-out splits were not touched. No file in frozen.sha256 changed.

## The rule (frozen 2026-12-27, before any fresh-test score)

For the researcher's examples, compute two numbers from their own SAM 3 detail boxes (the boxes pass 2 finds anyway):

- **capital score**: for each example, the score of its best "capital" box (0 when none), averaged over the examples;
- **detail share**: for each example, the share of the photo covered by its largest detail box (capital, window or architectural
  detail), averaged over the examples. A hand-cropped detail counts as share 1.

If the capital score is at least 0.5 **or** the detail share is at least 0.3, the detail weight is 3; otherwise it is 0, which is
exactly today's ranking. In words: examples with confidently detected column tops, or examples that are mostly one detail (a
close-up), get detail matching; everything else (whole buildings, streets, skylines) is ranked as today.

Harness name: `det,P=capital+window+architectural_detail,fuse=post,auto=1` (defaults acap 0.5, adet 0.3, alam 3; `auto_on()` in
details_eval.py). Fast tuning harness: `auto_detail.py collect` records, for every dev trial, label-free features of the examples
and the trial's score at weights 0 to 8 (and a lift-only fusion), so a weight rule is scored on dev in seconds.

## How it was chosen (dev data only)

Dev data: the order-dev dev part (every 2nd trial, 400 searches), the 15 dev classes (every 5th trial, 450 searches), the wide set's
dev part (1,020 searches) and window-crop queries on the dev classes (435 searches). The bars were written down before the search:
15-class drop at most 0.005 versus 0.9063; wide dev not worse, read as p20, AP and recall@100 each within 0.005 of today and wide
hits@20 within 0.05; column orders keep at least about three quarters of the weight-4 gain.

Features tried (all label-free, from the examples and how the folder matches them): capital score, share of examples with a capital
at score 0.5, detail share (largest and summed), number and size of building boxes, the strength of the shared detail (max and
weighted c - b, as details.md's rejected gate), and the share of the query weight that sits on detail units. Their spread on dev
(10th / 50th / 90th percentile):

| feature | column searches | 15 dev classes | wide dev | window crops |
|---|---|---|---|---|
| capital score | 0.14 / 0.53 / 0.84 | 0 / 0 / 0.20 | 0 / 0 / 0.23 | 0 |
| detail share | 0.02 / 0.09 / 0.33 | 0.01 / 0.04 / 0.15 | 0.02 / 0.05 / 0.20 | 0.51 / 1.0 / 1.0 |
| shared-detail strength (max c - b) | 0.27 / 0.45 / 0.72 | 0.33 / 0.53 / 0.76 | 0.26 / 0.54 / 0.76 | 0.17 / 0.31 / 0.48 |
| weight on detail units | 0.46 / 0.81 / 0.99 | 0.15 / 0.54 / 0.93 | 0.07 / 0.48 / 0.89 | 0 / 0 / 0.58 |

The shared-detail strength does not separate (broad styles share windows strongly), as details.md found. The capital score separates
full temple searches; close-ups have a low capital score (SAM 3 rarely boxes a capital that fills the frame) and need the detail share.

Rule families scored on dev: thresholds on one or two features with weights 1 to 8; graded weights (lam = L x clip((e - lo)/(hi - lo)),
e = max(capital score, k x detail share)); and the lift-only fusion (a detail can only lift a photo) under the same gates. Graded
weights did no better than a threshold (best 0.76 of the gain kept); the lift-only fusion kept at most 0.30 of the gain at the
weights the bars allow. The threshold rule above was taken over its neighbours because it passes every bar with margin; the variant
with capital 0.4 keeps a little more of the gain (0.79) but sits exactly on the wide-hits tolerance.

## Dev results against the bars

| check | bar | today | fixed lam 0.5 | fixed lam 4 | **automatic** | passes |
|---|---|---|---|---|---|---|
| 15 dev classes (every 5th trial) | drop <= 0.005 vs 0.9063 | 0.9064 | 0.9041 | 0.8782 | **0.9052** (-0.0011) | yes |
| wide dev p20 | within 0.005 | 0.840 | 0.829 | 0.796 | **0.846** | yes |
| wide dev AP | within 0.005 | 0.700 | 0.697 | 0.666 | **0.707** | yes |
| wide dev hits@20 | within 0.05 | 3.592 | 3.209 | 3.085 | **3.552** (-0.040) | yes |
| wide dev recall@100 | within 0.005 | 0.647 | 0.637 | 0.618 | **0.645** | yes |
| column orders, mean of 6 queries | keep most of the lam-4 gain | 0.219 | 0.300 | 0.412 | **0.362** (74% of the gain) | yes |
| window-crop queries | report | 0.703 | 0.745 | 0.732 | **0.737** | - |

Column orders, dev part, top-20 precision of the asked-for order (shapes averaged), and how often the rule turned the weight on:

| query | today | lam 4 | automatic | on in |
|---|---|---|---|---|
| Doric, full | 0.044 | 0.134 | 0.078 | 39% |
| Doric, close | 0.022 | 0.128 | 0.124 | 100% |
| Ionic, full | 0.209 | 0.498 | 0.458 | 71% |
| Ionic, close | 0.218 | 0.338 | 0.243 | 39% |
| Corinthian, full | 0.173 | 0.579 | 0.547 | 89% |
| Corinthian, close | 0.649 | 0.784 | 0.724 | 53% |

Where it turns on outside column searches: 3.8% of dev-class searches (postmodern 23%, Stalinist 13%, brutalist and Hindu temples 7%:
modern facades whose big windows count as large details) and 10.6% of wide searches. In the wide set it fires mostly for Corinthian
examples (83%): there top-20 precision rises from 0.78 to 0.91 while wide hits@20 fall from 3.38 to 2.53, because detail matching
prefers photos where capitals are large over street views where they are a few pixels. That one style accounts for almost all of the
-0.040 in wide hits.

## Grids (results/v2/grids/det_auto_<query>_<pb|auto>.jpg)

Each query was drawn with today's ranking (`_pb`) and with the automatic rule (`_auto`), top 40, on dev data.

| query | weight chosen | what the grid shows |
|---|---|---|
| Ionic, full views | 3 | Clearly more Ionic than today; boxes land on Ionic capitals; the stereo-card repeats of today's grid are gone. Intruders: Corinthian at #6 and #33, and one shopfront with Ionic pilasters three times. |
| Ionic, close-ups | 0 | Same as today: mostly Ionic and Corinthian capitals together. This is the 61% of Ionic close-up searches the rule leaves off. |
| Doric, full views | 0 | Same as today: temple fronts and porticos, many of them Ionic. Doric stays the weakest order with or without detail matching. |
| Corinthian, full views | 3 | Almost all 40 are Corinthian (Roman temples, tholoi, Beaux-Arts banks with Corinthian orders); boxes on the capitals; one Ionic close-up (#29). |
| Gothic, street/wide | 0 | Identical to today (Gothic, then Romanesque). |
| East Asian, street/wide | 0 | Identical to today; 40 of 40 East Asian temples. |
| Art Nouveau, window crops | 3 | Central European and Art Nouveau facades with matching windows boxed. One automatic example crop is a thin sliver of the facade. |

What a researcher would see: column searches the rule recognises get visibly purer; street and style searches are untouched; the
searches the rule misses look exactly like today, never worse.

## Not overfitting

- Tuned only on dev data: the order-dev dev part, the 15 dev classes, the wide dev part and window crops of dev-class photos.
- Two numbers and one weight, each a round value, chosen with margin to every bar rather than at the best point.
- The features are generic detector outputs of the examples (a detail's confidence and size), not style labels; the rule is the same
  for every style, and it is checked on non-column searches (dev classes, wide, window crops).
- Scored once on a fresh test set built after the rule was frozen (below).

## Uncertain

- The rule is a switch with a cliff: one more example can move the averages across a threshold and change the ranking at once.
- Ionic close-ups get the weight only 39% of the time (their capital boxes are weak and their detail share is often under 0.3).
- A hand-cropped detail counts as share 1 in the harness; in the page, SAM 3 would box the detail inside the crop, which should give a
  large share but was not measured here.
- The dev-class check detects only each scored trial's top 60 plus a random 1,000 (as details.md).
- Fresh test limits: Doric close-ups had too few photos to score; the fresh Ionic close-up cell has 15 groups and Task A left it
  unchanged (0.150), so the rule's weak spot on Ionic close-ups seen on dev is neither confirmed nor ruled out; 58% of fresh photos
  were detected on the 3090 (parity-checked) rather than the browser; the fresh styles are the 10 with enough photos, not all 25.

## Fresh test set (built after the rule was frozen, scored once)

**How it was built** (eval/fresh.py, committed fdf97d8 before any score, frozen b70fe4d):
- 2,913 new Wikimedia Commons photos. Commons full-text search answered "too busy" to every request from this machine, so the photos
  come from category listings and Wikidata:
  - column orders: per-country capital, column, colonnade and portico categories that order-dev never listed (1,019 photos,
    including a 121-photo close-up top-up from unlisted capital categories);
  - streets and skylines: new "Skylines of ..." categories and Wikidata squares, streets, old towns and historic districts (701);
  - single buildings: Wikidata buildings of every v2 class that v2 never used (1,193).
- Nothing already in eval/data/v2: file ids checked against every v2 pool, files linked to a v2 or order-dev building dropped (818),
  phash within 6 bits of any earlier photo or of each other dropped (4).
- Labels with the existing pipeline: a Haiku first pass on street and single photos (190 clear "no" dropped), two blind Opus readers
  per scheme (style: wide_task.md with wide_reader_A/B; order: order_task.md with order_reader_A/B; the order readers agreed on 87%),
  and a third Opus reader on disagreements (181 style photos, 132 order photos; new briefs wide_reader_C.md and order_reader_C.md).
- Detections: the browser path (detect_details.mjs) for 1,216 photos; the RTX 3090 with the same SAM 3 files for the other 1,697,
  after a parity check on the 1,152 photos both ran (browser as reference; boxes matched at IoU 0.9: building 96.4%, capital 95.6%,
  window 92.6%, architectural detail 93.5%; matched crop fingerprints median cosine 0.9991). This is the level details.md accepted.
  The browser alone ran at about 10 photos a minute while another program shared the GPU.
- Trials (fresh_eval.py, same designs as dev): column orders 5 cells x 30 trials (Doric close-ups: only 8 groups, too few right
  photos left once examples are taken, so no trials); styles 10 styles x 20 trials (baroque, Byzantine, Gothic, International Modern,
  Japanese, Mughal, Queen Anne, Romanesque, Second Empire, Spanish Mission; the other styles had under 10 single-building groups).
  Pools add 1,500 (orders) or 1,000 (styles) already-detected v2 background photos.

**Results** (top-20 precision unless named; results/v2/fresh.json):

| | today | Task A (auto) | lam 4 (fixed) |
|---|---|---|---|
| column orders, mean of 5 cells | 0.222 | **0.284** | 0.288 |
| Doric full | 0.319 | 0.325 | 0.356 |
| Ionic full | 0.063 | 0.096 | 0.170 |
| Ionic close | 0.150 | 0.150 | 0.087 |
| Corinthian full | 0.288 | 0.548 | 0.580 |
| Corinthian close | 0.291 | 0.302 | 0.245 |
| styles p20 (10 styles) | 0.2829 | 0.2824 | 0.3143 |
| styles average precision | 0.2622 | 0.2617 | 0.2719 |
| styles wide hits@20 | 3.6225 | 3.6175 | 3.6200 |
| styles wide recall@100 | 0.5853 | 0.5841 | 0.5807 |
| styles p20 over single-building photos | 0.1345 | 0.1335 | 0.1523 |

**Against the bars:**
- Column orders keep most of the lam-4 gain: Task A keeps 95% (0.062 of 0.065) and, unlike lam 4, does not lower either close-up
  cell. Pass.
- Street and style searches not worse: every style metric within 0.005 of today; nine of ten styles are identical, Romanesque moves
  0.300 to 0.295. Pass.
- The 15-class bar is a dev bar (the fresh set has no 15-class design); it passed on dev (0.9052 vs 0.9063).

**What lam 4 shows here.** On the fresh styles the fixed weight looks better (p20 +0.031), but almost all of it is one style: Gothic
goes from 0 to 0.35. Without Gothic, lam 4 averages about -0.004 per style and lowers wide hits for Romanesque (2.95 to 1.23), Queen
Anne and Spanish Mission, which is the dev pattern. Today's Gothic score of exactly 0 is most likely a strict-label effect (not checked
photo by photo): the background v2 photos (dev classes, Romanesque churches among them) never count as right and probably fill today's
top 20 for Gothic queries, while detail matching on windows pulls fresh Gothic photos up past them. This is worth a look in a future dev study; it does not change Task A.

**Verdict:** the automatic weight passes on a fresh, untouched set: column searches gain almost as much as with the fixed weight,
style and street searches are unchanged. Proposed for the page.

## 2026-12-27 (later): hand-cropped examples in the page

**Question.** The core use case is a researcher uploading crops of a column or a few columns. The rule above was tuned with a hand crop
counted as one detail filling the photo (share 1). In the page, SAM 3 draws its own boxes inside the crop, so the share and capital score
of real crops were never measured. Does the rule turn on for them, and are the results then good?

**How it was tested (dev data only).**
- Crops (handcrop_build.py): 744 crops in 248 sets of three, cut from 1920 px Commons copies of dev photos at stored SAM 3 boxes widened by
  set margins. Columns (Doric, Ionic, Corinthian order-dev photos, dev part): tight capital, one column, two or three columns, loose with
  wall. Other details (Art Nouveau, Romanesque, Mughal, Queen Anne, Hindu temple; Gothic is a held-out class and was not used): tight,
  a row of two or three, loose. Short side at least 112 px, no slivers, the source box at most a quarter of its photo, three different
  buildings per set. Contact sheet: results/v2/handcrop_dev_sheet.jpg.
- Folder: 1,293 dev photos (order-dev photos of the three orders and "no order", the five classes, other dev classes). No building in the
  folder gave a crop.
- Blind check of every crop (handcrop_check.py, asked by the owner's side after looking at the sheet): some crops took their label from the
  source photo but showed no style (a pole, bare wall, plain modern windows, a clock). An Opus reader saw numbered grids of six crops and
  answered per crop "does this crop show a detail that is distinctive of <style>?". 537 of 744 passed (Ionic and Corinthian 94-100%;
  Doric 35 of 60; Art Nouveau, Queen Anne and Romanesque tight crops under a third: plain windows). Results are given both ways; the
  decision rests on the passing crops, regrouped into 168 new sets (handcrop_regroup.py). results/v2/handcrop_dev_opus_check.json.
- Measured in the real page (handcrop_page.mjs): the page scanned the folder and ran pass 2 (57 min), then each set was added as the
  examples. The page's own capital score, detail share and rule choice were recorded, and the top 20 three ways: the page's choice, detail
  matching forced off, forced on. The force was a patch to app.js made only inside the test browser; web/buildings is unchanged.
  results/v2/handcrop_dev_page.json, handcrop_dev_passed_page.json; scores by handcrop_score.py.

**What SAM 3 sees in a hand crop.** The share is far from 1: median largest-detail share 0.73 for tight Corinthian capitals, 0.32 for
tight Ionic, about 0.1 for column, columns and loose crops. Capital score: median 0.75-0.86 when the crop shows the capital with some
context (column, columns, loose), but only 0.32 for a tight capital crop (SAM 3 rarely calls a frame-filling capital a "capital", as on
dev close-ups). So tight crops trigger through the share, wider crops through the capital score.

**Trigger rate and top-20 precision** (top-20 precision of the asked-for order or class in this folder; mean over sets):

| | sets | rule on | off | always on | rule |
|---|---|---|---|---|---|
| columns, all crops | 116 | 85% | 0.506 | 0.669 | 0.640 |
| columns, passing crops | 95 | 89% | 0.539 | 0.721 | **0.708** |
| other details, all crops | 132 | 23% | 0.883 | 0.892 | 0.893 |
| other details, passing crops | 73 | 14% | 0.926 | 0.919 | **0.929** |

Passing crops by column crop style (rule on / off / always on / rule): tight 88% 0.565 0.688 0.679; one column 87% 0.487 0.661 0.652;
two or three columns 100% 0.560 0.819 0.819; loose 85% 0.546 0.726 0.694. Per order: Corinthian and Ionic two-or-three-column and Corinthian tight
sets are on in every set. The misses: Ionic tight (on in 75% of sets, 0.554 vs 0.571 always on), Ionic one column (70%), Doric loose
(60%; Doric has few sets). One crop alone (a researcher uploading a single example) turns the rule on for 78% of passing column crops,
but only 61% of tight capital crops: the weak spot the earlier section named for Ionic close-ups is real, and it is the tight single crop.

For the other details, detail matching does not help (always on 0.919 vs off 0.926 on passing crops), so the rule staying off for loose
and row crops is the right call; it turns on for tight window crops through the share.

**Is a fix worth it?** The rule keeps 93% of the always-on gain on passing column crops (0.708 of 0.721; 82% with all crops). Simple
changes that would turn it on more often, scored on the page outputs and on the dev bars (auto_policy.py, which reproduces the dev table
above exactly):

| rule | hand-crop columns (passing) | other details | dev 15-class | wide hits@20 (bar: within 0.05 of 3.592) |
|---|---|---|---|---|
| shipped (mean capital >= 0.5 or mean share >= 0.3) | 0.708 | 0.929 | 0.9052 | 3.552 |
| mean capital >= 0.4 | 0.716 | 0.929 | 0.9052 | 3.542 (on the bar) |
| half the examples with capital >= 0.5 | 0.710 | 0.929 | 0.9039 | 3.533 (fails) |
| any example with capital >= 0.5 | 0.716 | 0.929 | 0.8986 | 3.479 (fails) |
| mean share >= 0.2 | - | - | 0.9047 | 3.538 (fails) |

The best change buys +0.008 on hand-cropped columns and costs street searches up to or past the bar. **No rule change**, so nothing in
web/buildings changed and no new test set was needed (the spent splits were not scored).

**Not overfitting.** Dev photos only; Gothic (held out) not used; crops cut by fixed margins written down before any score; the blind
Opus check removed crops that do not show their style, decided per crop without seeing any score; no threshold was tuned on these crops.

**Uncertain.** Crops start from SAM 3's own boxes, which may favour crops SAM 3 re-detects (a researcher's framing may differ). Doric has
only 10 passing sets. The folder is easier than the trial pools (precision for other details is near 1), so small differences there mean
little. Strict labels undercount: right buildings with unclear labels count as wrong for every variant alike.
