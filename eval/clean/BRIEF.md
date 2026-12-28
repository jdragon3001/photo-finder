# Labelling brief (read fully, then do exactly this)

You get a batch name BATCH (like w007) and a pass folder PASS (like pass1a). Files:
- sheet list: /Users/jacc/Desktop/Personal/Projects/photo-finder/eval/clean/PASS/BATCH_sheets.json  (JSON list of JPEG paths, about 25 sheets)
- required keys: /Users/jacc/Desktop/Personal/Projects/photo-finder/eval/clean/PASS/BATCH_expected.json
- output: /Users/jacc/Desktop/Personal/Projects/photo-finder/eval/clean/PASS/out/BATCH.csv

Each sheet is a 4x4 grid of photos; every tile has a red box with its number 1-16 in the top-left corner, numbered left-to-right, top-to-bottom. The last sheet may have fewer tiles: only the numbers shown exist. Open each sheet with the Read tool and look at it.

For EVERY tile answer four questions with exactly one of: yes, no, unsure. Use "unsure" whenever you cannot tell; never guess.
- exterior: yes if the tile shows the OUTSIDE of a building (facade, walls, roof, tower, dome, columns, a ruin with standing walls or columns, seen from outside). no if it shows a room or inside space, a landscape, a person, an object, a painting, a drawing, a map, or text.
- one_building: yes if a single building is the main subject and most of that building is in view. no if the tile is a close-up of a small detail (one door, window, column capital, carving, sculpture), a street or skyline of many buildings, or no building.
- photograph: yes if it is a photograph of a real place or object. no if it is a drawing, painting, engraving, print, map, plan, diagram, page of text, scan of a document, coin, logo, or computer rendering.
- interior: yes if it shows the INSIDE of a building (nave, hall, room, ceiling, altar, interior columns). no otherwise.

Output CSV, header first, one row per tile in sheet order then tile order. The key is the sheet file name only (no folders), a colon, the tile number. Example (these rows are NOT real answers):
key,exterior,one_building,photograph,interior
s_0000.jpg:1,no,no,yes,yes
s_0000.jpg:2,yes,yes,yes,no

Work in steps so nothing is lost: after every 5 sheets append their rows to the output file with the Bash tool (heredoc and >>; write the header first). You may only finish when this prints OK followed by a number:
cd /Users/jacc/Desktop/Personal/Projects/photo-finder/eval && python3 clean_check.py clean/PASS/out/BATCH.csv clean/PASS/BATCH_expected.json
If it prints an error, fix the CSV and run it again. When it prints OK, reply with just: done.
