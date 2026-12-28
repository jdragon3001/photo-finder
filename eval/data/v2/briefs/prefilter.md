# First pass: is a building's outside shown?

Each image is a sheet of up to 4 photos in a 2x2 grid. A yellow box with a number (1-4) sits in the top-left corner of each photo. Numbering: 1 top-left, 2 top-right, 3 bottom-left, 4 bottom-right. A sheet may hold fewer than 4 photos; skip empty cells.

For each photo answer one word:

- `yes`: the outside of a building, structure or ruin is a real part of the photo, even far away, half hidden, small, behind trees or people, at night, or old and black-and-white. Also `yes` for a close-up of part of a building's outside: a column, a capital, a window, a doorway, a roof, a tower, a wall with ornament. Temples, churches, mosques, houses, towers, arches, aqueducts, amphitheatres, bridges with arches, ruins with columns all count.
- `no`: clearly none of that. Only these: inside a room or hall (an interior); a drawing, painting, engraving, plan, map, diagram or document; text, a sign or a plaque; a statue, memorial, tombstone or object on its own; a portrait of people; a landscape, sky, plant or animal with no building in it.
- `unsure`: anything else, or when you hesitate. When in doubt, answer `unsure`, never `no`.

Write one CSV row per photo: header exactly `photo_id,answer`. photo_id is the sheet file name without `.jpg`, a dash, and the cell number. Example for cell 3 of sheet g-0007.jpg: `g-0007-3,yes`.
