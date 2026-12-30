# Building Style Finder: how it was built

A running log, kept for writing about this work. Newest entries at the bottom. Numbers come from the files in this folder.

## The goal

A researcher (the request came from a Yale art historian) gives the page a few photos of a building, or a close-up of its columns. The page searches a folder of photos and lists the ones with the same architecture first, then the similar ones, the way Photo Finder finds a face. Everything runs in the browser. No photo leaves the computer, and no AI service is called.

## 1. How matching works (no training)

- **Fingerprints.** A vision model, DINOv2-base from Meta, turns each image into 768 numbers. It learned this by looking at millions of unlabelled images, so it was never taught style names. Photos that look alike get nearby numbers.
- **Query.** The example photos' fingerprints are averaged into one point, the prototype. Every photo in the folder is ranked by how close it is to that point (cosine similarity).
- **Diffusion re-ranking.** Photos that sit close to several of the top results move up. This pulls in near-misses. It is why mosques, pagodas and timber-framed houses score near 100%.
- **Feedback.** The user marks results yes or no, and the query moves toward the yeses and away from the nos (Rocchio, plus nearest-yes minus nearest-no, mixed half and half with the first ranking). On the dev classes, precision at ranks 21–40 went from 0.839 to 0.889.

No model was trained or fine-tuned. A trained head was tried (a linear map with a contrastive loss, trained on some styles and tested on others). It made unseen styles worse every time: DINOv2-base went from 0.877 to 0.845. It learned the training styles, not style in general, so it was dropped. That is the first anti-overfitting decision.

## 2. Building an answer key you can trust

Nobody sells labelled photos of building styles, and Wikipedia's style tags were wrong too often (an apartment block tagged "Neoclassical").

- **Photos:** about 52,000 free-licence photos from Wikimedia Commons, each tied to one building through Wikidata.
- **Labels:** each photo was read by two blind AI readers (Claude Opus), each with a differently worded brief. Only labels both readers agreed on count. A third reader breaks ties.
- **Model choice:** Claude Haiku was tried as a cheaper reader. It failed the gold test against hand-labelled photos, so it only runs a first-pass "is this even a building exterior?" filter.
- **Audit:** four Opus "historian" checkers re-read 400 random photos. They disagreed with the labels on 1.3% (95% interval 0.5–2.9%).
- **Taxonomy:** 25 broad style classes, from Art Deco to pagodas, plus 5 fine classes: Doric, Ionic, Corinthian, Roman arch and temple front.

The labels are only an answer key, used for grading. The finder never sees them.

## 3. Anti-overfitting: how the tests were built

- **Splits by style.** With a fixed seed, 15 styles went to development (free to use for choosing methods) and 10 to held-out. The 5 fine classes were kept apart. Held-out and fine were each scored a fixed, small number of times at the end, then counted as spent and never scored again.
- **Splits by building.** In every trial, the example photos and the photos being searched share no building. A near-duplicate check (perceptual hash) makes sure the same photo can't sit on both sides.
- **Trial design.** Each trial gives 4 example photos, hides the target style's photos in a pool of 3,000, and counts how many of the top 20 are right. Three shapes: one building × 4 photos, 2 × 2, and 4 different buildings × 1.
- **Stress tests.** The tests also tried close-up crops as examples, families of similar styles, and examples from a different dataset (MonuMAI, Spanish monuments).
- **Same model everywhere.** Every number comes from the model the page ships. A parity test checks that the browser computes the same fingerprints as the test harness: lowest cosine 0.9966, and the same top 20 (19–20 of 20).
- **Rules for any new method:** tune on dev only, score the test part once, and never lower the dev score by more than 0.005.

## 4. Choosing the model

- **Candidates:** DINOv2 (small, base, large), CLIP, SigLIP 2, Perception Encoder, and ensembles of two models.
- **Result:** DINOv2 beat the text-image models (CLIP and SigLIP 2 scored about 0.81, DINOv2 about 0.90). A likely reason is that DINOv2 learns from images alone, so it keeps shape and texture detail. Text-trained models compress a photo toward what a caption would say.
- **Rule:** within 0.01 of the best, the smaller model wins, because it runs in a browser.
- **Choice:** DINOv2-base at 224 px. A 448-px version with regional fingerprints scored almost the same on held-out (0.912 vs 0.911) but scanned 3× slower, so the owner picked 224 px: 34 s per 1,000 photos.

## 5. Building by building, not photo by photo

**Problem:** one fingerprint per photo blends everything in the frame. A street photo with one Gothic church among nine other buildings looks "mostly not Gothic".

**Rejected:** cutting each photo into fixed halves or thirds. It is arbitrary, and it cuts buildings apart.

**Built:**
- **Finding buildings.** SAM 3 (Meta's Segment Anything 3) finds every building in a photo from the text prompt "building".
  - The detector study compared it with OWLv2 and Grounding DINO on 64 hand-checked street photos. SAM 3 found 85% of buildings; OWLv2 tended to cut buildings into floors and roofs.
  - SAM 3 runs in the browser with WebGPU.
- **Fingerprinting each building.** Each building box (score ≥ 0.3, at least 4% of the photo, at most 12 per photo) is grown to a square, cropped and fingerprinted with the same DINOv2.
- **Score.** A photo's score is its best building's score or its whole-photo score, whichever is higher.
- **Two scans.** The quick scan (whole photos, 34 s per 1,000) makes the folder searchable at once. The detailed scan (buildings) runs in the background at about 27 minutes per 1,000 photos and re-ranks as it goes.

**Testing it:**
- **New test set.** 2,299 street, square, site and skyline photos in 88 place groups, split dev/test by place before any score. Each photo was labelled building by building by two blind readers.
- **Result.** On the test split, scored once: average precision went from 0.632 to 0.644, and about a tenth more of the multi-building photos reached the top 100. Single-building searches dropped 0.0026, inside the 0.005 bar.
- **Box-size rule.** The minimum box size was chosen on dev only: 2% failed the bar, 3% passed and 4% passed with more margin.
- **Browser test.** In a folder of 201 photos, a street photo with one matching building went from rank 34 to rank 9.

**Engineering traps:**
- Moving a crop edge by one pixel changes a fingerprint by up to 0.03. The page therefore rounds boxes exactly like the Python harness (half-to-even), and its crops match the harness's: 257 of 259 boxes identical.
- SAM 3 in fp16 on WebGPU is not bit-for-bit repeatable between runs, so the parity test compares crops only where the boxes match.

## 6. Columns: Doric vs Ionic vs Corinthian

**Problem:** with a Doric temple as the example, only about 1 in 10 of the top 20 were Doric. The model sees "Greek temple ruin". The capital (the carved top of each column) is what tells the three orders apart, and it is a tiny part of the photo. Diffusion made it worse by spreading the search to every ruin.

**A mistake and its fix:** the first column study was scored with the 448-px model after the owner had chosen 224 px, so its numbers were thrown out. Rule since then: every number comes from the shipped model.

**Approach** (the same idea as buildings, one level down):
- SAM 3 finds details (prompts: "capital", "window", "architectural detail").
- Each detail is cropped and fingerprinted, and detail-to-detail matches count in the ranking.
- The general prompts are there so the method is not column-only, and it must also help a non-column detail search.

**Anti-overfitting setup:**
- A separate column set of 4,713 photos, with no building shared with the main set, labelled blind.
- Split into dev and test by building group before any score.
- Tuned on dev; the test part is scored once.

**Dev results so far** (share of the top 20 that are the right order, before → after):

| Search | Before | After |
|---|---|---|
| Ionic temples | 0.21 | 0.50 |
| Corinthian temples | 0.17 | 0.58 |
| Ionic close-ups | 0.22 | 0.34 |
| Corinthian close-ups | 0.65 | 0.79 |
| Doric temples | 0.04 | 0.14 |

**Still to check:** the single-building bar (0.005), the street photos, and the one-time test score.

**Compute:** detection moved to an RTX 3090 (0.58 s per photo vs 2.9 s on the Mac). Its boxes and fingerprints were checked against the browser path on 150 photos: building boxes 53 of 53, detail boxes 94–96% at IoU 0.9, median crop cosine 1.000. The final test numbers still come from the browser path.

## 7. Shipping

- **Hosting.** The models are hosted free on Hugging Face (hubber3001/find-buildings-models, pinned to one commit), with Meta's SAM licence included as it requires.
- **Page.** The page shows both scans with their own progress, plus a plain-words "Why are there two scans?" note.

## Open items

- The column detail result on the test split.
- Doric is still weak.
- Thin slivers of neighbouring buildings at the frame edge sometimes win a match. A minimum-width rule for crops is next.

## Post notes (owner's framing, 2026-12-26)

- **Arc:** Photo Finder combined off-the-shelf parts. This project went roots-first: find a model, build an answer key, measure every choice, then tune the method.
- **What "tuning" means here.** No model weights changed. The work was choosing the model, designing how its fingerprints are compared (prototype, diffusion, feedback, building crops, detail crops) and measuring each choice against the answer key. Trained add-ons were tried and rejected because they overfit.
- **Three challenges and the answer to each:**
  1. *No architecture expertise, so only a sniff test is possible.* Blind AI readers must agree, and four AI "historians" audited 400 photos (1.3% disagreement). Picture grids were checked by eye.
  2. *No reputable expert-labelled photos.* The answer key was built from Wikidata buildings and Commons photos, labelled blind and audited.
  3. *Token cost.* Haiku was tested for labelling and kept only as a cheap first-pass filter. Opus does the readings that need judgement. Fingerprints are cached, so re-scoring a method takes seconds instead of new AI calls. Heavy detection ran on a local RTX 3090.

### How to explain "no training" (analogy for the post)

It's like hiring a sommelier with a great nose instead of training one from scratch. The nose is DINOv2: it learned from millions of unlabelled images. Our work was:

1. **Building the blind tasting test.** This is the answer key: AI-labelled photos, audited, split so that no building appears on both sides.
2. **Deciding how the sommelier compares wines:**
   - blend the samples into one taste (the prototype);
   - taste the neighbours of the best matches too (diffusion);
   - taste building by building (building crops);
   - focus on the column tops (detail crops).

Each change stayed only if it scored better on wines the sommelier had never tasted. That is the anti-overfitting rule.

Training our own taster was tried once. It got better at the wines it practised on and worse at new ones, so it was dropped.

## 2026-12-27 Column result (test split, scored once)

Detail matching: SAM 3 finds column tops ("capital"), windows and "architectural detail" inside each photo; each detail gets its own DINOv2 fingerprint; photos whose details match the examples' shared details move up.

Top-20 precision, today -> detail matching (strong setting), on photos never tuned on:
- Corinthian temples 0.26 -> 0.67; Ionic temples 0.21 -> 0.41; Ionic close-ups 0.11 -> 0.38
- Corinthian close-ups 0.81 -> 0.84; Doric 0.15 -> 0.22 (still weak: a plain capital looks like any plain capital)
- Window queries (non-column) 0.70 -> 0.75

The catch, and why it is not on by default: always on, it costs street and skyline searches (wide-set top-20 drops 0.79 -> 0.76 strong, AP 0.644 -> 0.638 even at the light setting). The wide bar says "must not get worse", so it fails as a default. Proposed: a "Match the detail" switch, off by default. Extra cost when on: about 1.25 s per photo in the detailed scan (27 -> 48 min per 1,000).

Anti-overfitting: order photos split by building before any score; ~25 settings tried on dev only; both settings frozen and committed before the test; test scored once. The RTX 3090 ran 10,144 photos 5x faster than the browser after a 150-photo parity check (boxes 53/53).

## 2026-12-27 Automatic detail weight and edge slivers (fresh test set, scored once)

The owner wanted detail matching on without a switch, and the slivers fixed only if it could be done safely.

Automatic weight: the search looks at its own example photos. If SAM 3 sees a confident column top in them (mean best "capital" score at least 0.5), or a detail fills a large part of them (mean largest detail at least 30% of the photo), detail matching gets weight 3; otherwise the ranking is exactly today's. Two round numbers, chosen on dev data only, frozen before the test.

To test it honestly a new set was built, because the earlier test parts were already used: 2,913 new Commons photos, none from any earlier pool, labelled by the same Haiku first pass and two blind Opus readers with a third on disagreements, frozen by hash, scored once. Results, top-20 precision:
- Column searches: 0.22 today -> 0.28 automatic (the fixed strong setting gets 0.29). Corinthian temples 0.29 -> 0.55. Close-ups do not get worse, while the fixed setting lowered them.
- Style and street searches: unchanged (nine of ten styles identical, the tenth within 0.005).

Edge slivers: seven traps listed and tested on dev (tall towers, cut-off subjects, corner buildings, close-ups, panoramas, the whole-photo score, ...). Every edge rule removed right photos about as often as wrong ones, because a sliver is often a slice of a same-style neighbour. The fresh score of the best candidate moved every number by under 0.004. Decision: no ranking change; the better fix is a display one (show the whole photo when the match came from an edge sliver).

## 2026-12-27 Detailed scan 14% faster, same results, clearer progress

The owner asked for less waiting without losing any accuracy, and above all a progress display that says plainly what is happening.

Where the time went: 97% of the detailed scan is the two SAM 3 models on the graphics card; decoding, cropping and the fingerprints of the crops together are about 57 ms of 1.7 s per photo. So the CPU tricks that sound good (overlapping, sharing decoded photos) could only save a few percent.

The real waste: SAM 3 also draws a mask around every building it finds, and the page never used the masks. Cutting the mask part out of both models when the page loads them (same weights, same files) makes every number it does use come out bit for bit the same, and pass 2 goes from 1.62 to 1.40 s per photo: 27 to 23 minutes per 1,000 photos. Checked three ways: the cut models against the whole ones on the same photos, the old page's worker against the new one on 201 photos (every box and every crop fingerprint identical), and the page's own end-to-end checks.

A lesson in measuring: another session was running SAM 3 on the same graphics card for most of the afternoon, and two runs fifteen minutes apart disagreed by more than the change itself. Taking turns on the same photos in one browser gave a steady answer, and a final run on a quiet card confirmed it.

Progress display: the detailed scan now counts every photo instead of every eighth, its time left ignores the slow first photo, the 1.2 GB download says how much is loaded and how long is left, and the graphics-card setup has its own sentence instead of sitting at 100%. In a real 201-photo scan the time left stepped down one minute at a time, rose once in 173 updates, and was within about 10% of the truth.

If the detail matching is added, its three extra prompts cost 0.77 s per photo on the faster path instead of 1.04 s: about 38 minutes per 1,000 photos instead of 46.

## 2026-12-27 Detail matching is in the page, on by itself

The owner wanted detail matching without a switch. The page now does exactly the frozen rule: the detailed scan also looks for
column tops, windows and other details in every photo and in the examples, on the same SAM 3 pass, and when the examples show
confident column tops or are close-ups of one detail, the top 500 is re-ranked with the details. Other searches rank exactly as
before.

Proving the page computes the same thing as the test harness found two old, small differences that had nothing to do with details:
- Photos with a wide-gamut colour profile (an iPhone's Display P3, for example) were decoded differently from the harness, so SAM 3 saw
  slightly different colours and drew slightly different boxes on 10 of 150 photos.
- The page's image resize rounded a little differently from Python's Pillow, which on one featureless edge crop moved its
  fingerprint a lot.

Both are fixed. Now every detail box on the 150-photo sample is identical to the harness's (883 of 883), every crop and photo
fingerprint matches to four decimals, and the existing page checks went from "close enough" (0.9966, 0.9899) to 1.0000. On six dev
searches the page's top 20 agrees with the harness's 19 or 20 of 20, and where the rule turns on it really changes the results
(only 7 to 16 of the top 20 stay the same).

Cost: the detailed scan goes from 23 to about 39 minutes per 1,000 photos; the quick scan is unchanged at 35 seconds. The
progress display says what the detailed scan now does, a new line under the examples says whether they are matched by their
details, and the time left (measured, so it follows the new speed) stayed within about 5% of the truth in a filmed scan.

## 2026-12-27 Hand-cropped columns: does the automatic detail matching switch on?

The core use case is a researcher uploading a crop of a column or a few columns. The automatic rule had been tuned as if such a crop were
one detail filling the whole photo, but in the page the detector draws its own boxes inside the crop. So we tested real crops in the
real page.

What was tested: 744 crops cut from dev photos the way a researcher would (a tight capital, one column, two or three columns, a loose crop
with some wall; and windows and ornament for Art Nouveau, Romanesque, Mughal, Queen Anne and Hindu temples), scored in the page against a
1,293-photo folder with no building in common. An Opus reader then checked every crop blind ("does it show a detail typical of the
style?"), because some crops showed only a pole or a plain window; 537 passed and the decision rests on those.

What was found: the detector sees a tight capital as filling a third to three quarters of the crop, not all of it, and rarely calls a
frame-filling capital a "capital". Even so, the rule switched on for 89% of the column searches, and their top-20 precision rose from 0.54
to 0.71 (detail matching always on: 0.72). For the other styles detail matching did not help, and the rule mostly stayed off, which is
right. The weak spot is one tight capital crop on its own: it switches the rule on only 61% of the time.

Looser rules would catch a few more column searches (+0.008 at best) but cost street searches at or past the agreed limit, so the rule
stays as it is and the page did not change.

How overfitting was avoided: dev photos only, held-out styles untouched, crop margins fixed before any score, the blind check made without
seeing results, and no threshold tuned on these crops.

## 2026-12-27 Showing what caused each match

A search result used to be just a photo and a rank. Now each result shows why it is there. Once the detailed scan has checked a photo,
the part that matched is outlined and the rest is dimmed a little: a building, or a detail such as one column top. A small label says
"Matched on this building", "Matched on this detail" or "Matched on the whole photo", and opening the photo explains it in a sentence.
Until the detailed scan reaches a photo, nothing is shown, so the page never claims something that could still change.

Why it matters: earlier tests found that a thin slice of a neighbouring building at the edge of a photo sometimes wins the match.
Every attempt to fix that in the ranking made other searches worse, so the ranking stayed. Now the researcher can see it at a glance:
an outline hugging the edge around a sliver of the wrong building. With column crops as examples, the outline lands on the exact
capital that matched, which is also a nice check that the page is looking at what the researcher meant.

The display changes nothing in the ranking. Ten searches, each with and without yes/no marks, were ranked by the page before and
after the change: all 20 rankings were identical, photo for photo, over 1,293 photos. The outlines were checked by eye on wide and
tall photos, on a desktop and a phone-sized screen, and on photos whose camera stored them sideways.

Along the way a real bug turned up: in fresh visits the detailed scan often failed to start ("the requested file could not be read").
The way the page assembled the 1.2 GB model let Chrome park it on disk and then fail to read it back. A five-line change fixed it.

## 2026-12-28 Asking before the big download

The detailed scan needs a 1.2 GB model, the building finder, and until now the page simply started downloading it. That is a lot to
take without asking, so now the page asks. As soon as you add your first example photo, or choose a folder, a short box explains what
the building finder does (it finds each building and details like column tops, which makes the results much more accurate), that it
is 1.2 GB, and that it downloads once and then stays in the browser. You choose "Download the building finder" or "Not now".

Saying "Not now" costs nothing but accuracy: the quick scan and search work as before, matching each photo as a whole, and the
detailed scan says plainly that it is waiting, with the same download button right there. Anyone who already downloaded it on an
earlier visit is never asked; the page checks the browser's own model store first. The smaller style model (170 MB), which every
search needs, still loads by itself, and its banner now says what it is downloading.

Tested in a fresh browser (no download request until the click) and in one with the model saved (no question and not a single
request to the model host). The results are the same as before: every earlier check still passes.

## 2026-12-28 Choosing the building you mean in an example photo

An example photo of a street often holds several buildings, and only one of them is the style you are looking for. Until now the
whole photo went into the search, neighbours and all. Now, once the building finder is downloaded, the page outlines each building in
an example photo by its actual shape. If there are two or more, a box opens showing the outlines; you tap the building you mean (or
several), and from then on only that building is used, with everything around it grayed out. "Use the whole photo" puts it back. The
example's thumbnail shows the cut-out so you can see what is being searched for.

On our own test photos (never the ones kept aside for final checks), with one example photo, choosing the right building raised the
share of correct photos in the top 20 from 55% to 67%. Just taking the biggest building got only 60%, so your choice is what helps.
With three example photos the gain is smaller (63% to 69%), because three photos already outvote each other's clutter. Graying out the
surroundings and keeping the rectangle around the building did equally well; gray was kept because it is a true cut-out. One style
suffers: Spanish mission buildings, whose white walls look like the gray.

If you do not choose a building, nothing changes: the same fingerprints and the same results, checked bit for bit. The folder scan is
exactly as before; the outlining runs separately and only for example photos, taking about 5 seconds each. It does need a lot of
graphics memory while it runs (about 6.5 GB), which it gives back 20 seconds after the last example. This work is on its own branch,
so the page as it is now stays one step away.

## 2026-12-28 How close is each match?

When your folder holds only a few photos of the style you search for, the rest of the top results are still filled with whatever comes
nearest, such as glass towers seen from below when you search for a Gothic tower. Now each result says how alike it looks: "Looks very
similar", "Looks somewhat similar" or "Looks less similar", and a dashed line shows where the very similar ones end. If nothing in the
folder stands out, the page says so at the top.

The labels compare each photo with the rest of your folder, which turned out to mean the same thing from one search to the next far
better than the raw score. On our test searches 85% of the photos marked "very similar" were the right style. In a test album built to
look like a personal photo library, the labels took most of the glass towers and night streets out of the "very similar" group, though
not all: to the model some of them really do look alike, which is why the words say "looks similar" and never "same style". The order of
the results did not change at all; 20 saved searches came out photo for photo the same.

## 2026-12-29 Any building can be chosen, and one label you can trust

The building finder sometimes misses a building, for example one cut off at the edge of the photo. You can now drag a box around any
building in an example photo, with the mouse or a finger, and the search uses only what is inside the box. Boxes and outlined
buildings can be mixed, a tap removes a box, and choosing nothing still searches the whole photo.

A result marked "somewhat similar" could appear above one marked "very similar", because the labels were worked out before the final
order. Now the label is read from the order itself, so it can never be out of place. We also kept only one label: "Looks very
similar" was right more than 8 times in 10 on our test searches, while "somewhat similar" was close to a coin toss, so it and "less
similar" are gone. The line under the very similar results stays. The order of the results did not change.

## 2026-12-30 A number instead of a label

A search with four Tudor houses in a city album with no Tudor house marked brick alleys and a taxi "Looks very similar". The label only
compared photos with the rest of the folder, so something always looked "very similar". Now every result shows a percentage match
worked out from that photo and your examples alone: of 100 photos that look this alike, how many were the style in our tests. In the
same city album the Tudor search now shows 23% for the closest two and 3% or less for everything else; in a test folder with real Tudor houses, 11 of them show
67% (the most a search with four examples can show) and the street photos 0 or 1%. The numbers never go up as you scroll down. We also stopped drawing the "matched on this building" box on tiny or edge-of-photo
boxes, which on street photos were often trees or blurred strips.
