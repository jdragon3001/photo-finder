# Edge slivers (Task B, 2026-12-27)

The owner: "I definitely want to fix edge slivers but I want to be very careful in doing so. I feel like there's a lot of gotchas and
things that we could fall into there and I want to be very careful not to."

per-building.md noted that some per-building wins come from a thin slice of a neighbouring building cut off at the frame edge (the
Art Deco grid). This study lists the traps first, tests each one on dev data, and looks for the smallest rule that removes slivers
without hurting anything. Every number uses the shipped model (DINOv2-base 224 px) and the browser SAM 3 boxes, with today's
per-building matcher (`pb,mode=square,area=0.04`); the fine and held-out splits were not touched.

## What a sliver is, and why it can win

The page keeps building boxes of at least 4% of the photo and grows each one to a square around its centre before fingerprinting.
A box 8% of the width wide and 80% of the height tall, touching the left edge, becomes a square as tall as the photo, pushed inside
the frame: its crop shows the sliver plus a large piece of whatever stands beside it. So a "sliver win" is often a win by the left
or right part of the photo, and the cut-off neighbour may or may not be the reason.

Census of the 17,206 kept building boxes in 14,515 detected photos: 53% touch a side edge (within 1% of the width), because close-ups
and reference photos fill the frame. Edge boxes: width / photo width p10 0.14, median 0.58; width / height p10 0.27.

## Traps, listed before any change, and the test for each

| # | trap | what could go wrong | test | result |
|---|---|---|---|---|
| 1 | tall, narrow towers | a narrow-box rule drops a whole tower (skyline, campanile) | the rules below need the box to touch the frame edge, so a tower standing inside the frame is never dropped; count dropped boxes with width / height < 0.25 and look at them | an inner tower is never dropped by an edge rule; the blunt width rule drops 763 very tall boxes, the candidate 444; one complete skyscraper touching the edge was seen on the sheet (tile 31) |
| 2 | the real subject is partly cut off at the edge | the main building, cropped by the photographer, is dropped | `keepmain`: a photo's largest box is never dropped; count how often it saves the largest box | the candidate would have dropped the photo's largest box in 139 photos without keepmain |
| 3 | corner buildings in street photos | a corner building seen at an angle looks narrow and is dropped | contact sheet of dropped winning boxes | the narrow edge boxes on the sheet are slices of neighbours; corner buildings wider than 15% of the frame are kept |
| 4 | close-ups and reference photos, where everything touches the edge | every box touches an edge, so an edge-only rule empties them | the width limit (under 15% of the width) plus keepmain; count dropped boxes in photos whose largest box covers half the photo or more | 289 such boxes dropped by the candidate, all side strips (the main box is kept); column orders change by -0.001 |
| 5 | panoramas | a building of normal shape is a small share of a very wide photo | the narrowness limit (width / height < 0.4) on top of the width limit; count dropped boxes in photos wider than 2:1 | blunt width rule 116, the candidate 13 |
| 6 | the whole photo still covers the photo | dropping a crop does not remove the photo: it falls back to its whole photo and its other buildings, which may still carry the neighbour | count photos that leave or enter each trial's top 20 | see below: as many right photos leave as wrong ones |
| 7 | the sliver is a neighbour of the right style | in a street of one style (Miami Beach Art Deco, Haussmann Paris), the cut-off neighbour is the same style, so the "sliver win" is a right match by the labels and by what a researcher wants | top-20 movement split by right and wrong; the Art Deco grids | this is what decides it: on wide dev the candidate removes 113 right and 74 wrong photos from top 20s and brings in 104 right and 83 wrong |

## Candidate rules (dev data only)

A box is dropped only when every condition holds. `edge` = it reaches within 1% of the left or right frame edge; `w` = its width is
under that share of the photo's width; `asp` = width / height under that value; `keepmain` = never the photo's largest box.

Boxes dropped and how often a dropped box was the winning unit of a photo in today's top 100 (photo-trial pairs over every dev trial:
15 dev classes every 5th trial, wide dev, order-dev dev part every 2nd trial):

| rule | boxes dropped (of 13,663 in the trials' pools) | dev classes: win right / wrong | wide: right / wrong | orders: right / wrong |
|---|---|---|---|---|
| blunt `w=0.15` | 1,496 | 811 / 478 | 2,518 / 3,594 | 55 / 359 |
| `edge, w=0.10` | 243 | 176 / 70 | 296 / 414 | 6 / 30 |
| `edge, w=0.15` | 807 | 634 / 249 | 851 / 1,635 | 54 / 166 |
| `edge, w=0.20` | 1,520 | 1,183 / 495 | 1,926 / 3,367 | 79 / 290 |
| **`edge, w=0.15, asp=0.4, keepmain`** (candidate) | 570 | 455 / 231 | 408 / 886 | 45 / 135 |
| `edge, w=0.20, asp=0.4, keepmain` | 813 | 705 / 336 | 817 / 1,513 | 50 / 204 |

Photos that leave / enter the top 20 when the rule is applied (summed over every dev trial):

| rule | dev classes: right in / out, wrong in / out | wide dev: right in / out, wrong in / out | orders: right in / out, wrong in / out | net right |
|---|---|---|---|---|
| `edge, w=0.10` | 61 / 57, 13 / 17 | 70 / 79, 56 / 47 | 0 / 3, 13 / 10 | dev +4, wide -9, orders -3 |
| **candidate** | 103 / 91, 16 / 28 | 104 / 113, 83 / 74 | 8 / 18, 47 / 37 | dev +12, wide -9, orders -10 |
| `edge, w=0.15` | 127 / 116, 19 / 30 | 219 / 234, 149 / 134 | 8 / 20, 58 / 46 | dev +11, wide -15, orders -12 |
| blunt `w=0.15` | 180 / 163, 42 / 59 | 499 / 538, 249 / 210 | 10 / 22, 81 / 69 | dev +17, wide -39, orders -12 |

Every dev bar with the rule applied:

| rule | 15 dev classes | wide dev p20 / AP / hits@20 / recall@100 | orders dev, mean of 6 |
|---|---|---|---|
| none (today) | 0.9064 | 0.840 / 0.700 / 3.592 / 0.647 | 0.2191 |
| `edge, w=0.10` | 0.9069 | 0.839 / 0.700 / 3.596 / 0.646 | 0.2188 |
| `edge, w=0.15` | 0.9077 | 0.839 / 0.701 / 3.595 / 0.647 | 0.2178 |
| `edge, w=0.20` | 0.9062 | 0.839 / 0.702 / 3.609 / 0.647 | 0.2176 |
| blunt `w=0.15` | 0.9083 | 0.838 / 0.698 / 3.536 / 0.641 | 0.2178 |
| **candidate** | 0.9078 | 0.839 / 0.700 / 3.591 / 0.646 | 0.2180 |
| `edge, w=0.20, asp=0.4, keepmain` | 0.9066 | 0.840 / 0.701 / 3.591 / 0.646 | 0.2180 |
| `edge, w=0.20, keepmain` | 0.9061 | 0.839 / 0.702 / 3.599 / 0.646 | 0.2173 |

## What was seen

- results/v2/grids/slivers/drop_e015_a04_km.jpg: 48 boxes the candidate drops, each the winning unit of a photo in a dev top 100
  (yellow = dropped, red = the photo's other boxes). Nearly all are thin slices of a neighbouring building at the left or right frame
  edge. Tile 31 is the trap case: a complete skyscraper at the right edge of a Dubai marina skyline.
- results/v2/grids/pb_sl_artdeco_pb.jpg vs pb_sl_artdeco_pb_sliver.jpg (wide dev Art Deco trial 0, shape A): with the candidate, two
  sliver wins leave the top 40 (a cut-off strip in a Varanasi riverfront photo; a left-edge strip beside a modern block), and so does
  a right Art Deco street photo whose win was a right-edge strip of an Art Deco neighbour. Wider edge fragments (about a quarter of
  the frame) still win, because the rule only touches very thin boxes.
- results/v2/grids/pb_sl_intlmodern_*.jpg: International Modern trial, same comparison.

## Verdict on dev

The blunt width rule fails (wide hits 3.59 to 3.54, 116 panorama boxes dropped, 763 tall boxes): it is the trap the owner feared.
The edge rules are safe on the bars (every change within 0.002), and the sheet shows they drop the right kind of box. But none of them
passes "without hurting anything": each one removes right street and column photos from top 20s about as often as wrong ones (trap
7), because a sliver is often a slice of a same-style neighbour, which the labels and a researcher count as a match. The small
dev-class gain (+0.0014) is bought with small losses on wide dev and column orders.

**Decision: change nothing in the page.** The candidate `edge=0.01,w=0.15,asp=0.4,keepmain` is frozen and scored once on the fresh
test set for information (below); it is not adopted whatever that score shows, because it failed on dev.

## What would fix the visible problem without the trade

The grids show the real annoyance is a match driven by a fragment the researcher cannot judge. Ideas, not tested here: show the
whole photo instead of the box in the tile when the winning box is an edge sliver (a display change, not a ranking change); or
fingerprint an edge box without growing it into the neighbour (tight crop for boxes that touch the frame edge), so a sliver wins only
on its own content.

## Fresh test (scored once, 2026-12-27, results/v2/fresh.json)

Fresh set: 2,913 new Commons photos frozen in results/v2/fresh.sha256 before the score (see auto-detail.md for how it was built).
The candidate was scored once beside today's ranking, for information only:

| | today | candidate (Task B) |
|---|---|---|
| column orders, mean top-20 precision (5 cells, 150 trials) | 0.2223 | 0.2238 |
| styles, top-20 precision (10 styles, 200 trials) | 0.2829 | 0.2861 |
| styles, average precision | 0.2622 | 0.2622 |
| styles, wide hits@20 | 3.6225 | 3.6225 |
| styles, wide recall@100 | 0.5853 | 0.5864 |
| styles, top-20 precision over single-building photos | 0.1345 | 0.1365 |

Every number moves by less than 0.004; the only visible change is Baroque (p20 0.418 to 0.450). This is in the direction of the dev
classes (+0.0014) and against the dev street and column bars, so it does not settle the trade the dev data showed. **The decision
stays: change nothing.** Changing a decision because of a test score would spend the fresh set the same way the earlier test splits
were spent. If the owner wants the sliver change, the honest route is one of the two ideas above, tuned on dev and checked on a new
test set.
