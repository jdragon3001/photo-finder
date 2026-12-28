# Grading rubric: does the detector give each building its own box?

Purpose: each box will be cropped and compared with the user's example by architectural style. A good box holds one building (one stretch of facade with one look), whole enough to judge its style.

Reference: `eval/data/v2/street/truth.csv` lists, per photo number n, the distinct buildings left to right (`count`, `buildings`). A uniform terrace of identical houses is ONE unit: one box over the whole uniform terrace is good, and so are boxes over single houses of it.

For each photo, read the drawn boxes (numbered, coloured) and count:

- **found**: how many of the reference buildings have at least one GOOD box. A good box covers most (about two thirds or more) of that building's visible facade and does not spread over a large part (more than about a third of the box) of a neighbour that looks different. Several good boxes on one building still count it once.
- **block**: boxes that span two or more reference buildings of different look (the failure the owner cares most about: one box over a whole block).
- **part**: boxes on a building that cover less than about half of it (cut mid-building) and that are not good for any building.
- **false**: boxes whose main content is not a building: cars, trees, sky, water, reflections, boats, people, street furniture.
- **extra_ok**: boxes on real buildings that are not in the reference list (too small or too far for it) and are not block/part. Not counted against the model.

Every box falls into exactly one of: good (counted through found, duplicates included here), block, part, false, extra_ok. Write `boxes` = the number shown on the photo label so the categories can be checked.

Output CSV columns: `n,model,count,found,boxes,block,part,false,extra_ok,note` (count copied from truth.csv; note = a few words, e.g. "box 3 spans pink+cream houses").
