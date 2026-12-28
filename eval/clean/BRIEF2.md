# Labelling brief (read fully, then do exactly this)

You get a batch name BATCH (like w007) and a pass folder PASS (like pass1a). Files:
- sheet list: /Users/jacc/Desktop/Personal/Projects/photo-finder/eval/clean/PASS/BATCH_sheets.json  (JSON list of JPEG paths, about 25 sheets)
- required keys: /Users/jacc/Desktop/Personal/Projects/photo-finder/eval/clean/PASS/BATCH_expected.json
- output: /Users/jacc/Desktop/Personal/Projects/photo-finder/eval/clean/PASS/out/BATCH.csv

Each sheet is a 4x4 grid of photos; every tile has a red box with its number 1-16 in the top-left corner, numbered left-to-right, top-to-bottom. The last sheet may have fewer tiles: only the numbers shown exist. Open each sheet with the Read tool and look at it.

For EVERY tile answer four questions with exactly one of: yes, no, unsure. This is a STRICT second look: use "unsure" whenever you are not sure, and answer "yes" only when it is plainly true. Label each sheet only from looking at it right now; never fill rows from memory.
- exterior: yes only if the photo was taken OUTSIDE and its subject is the outside of a building: walls, roof, facade, tower or dome, seen as a building. A ruin counts only if standing walls or columns make a recognizable structure. no for rooms or any inside space, floors or foundations or piles of stones, landscapes, towns seen from far away, statues, tombs, monuments, signs, vehicles, people, food, objects.
- one_building: yes only if ONE complete building fills most of the frame and its overall shape is visible (roof or top, and the base or ground, or at least three quarters of its height and width). no if the photo is cropped to a door, window, part of a facade, upper floors, a tower top, a dome alone, a corner, a wall; a street or row of buildings; a building tiny in the frame; or hidden behind trees or objects.
- photograph: yes only if it is a real camera photograph (black and white old photographs count). no for drawings, paintings, engravings, postcards that are drawings, stereo pairs, maps, plans, diagrams, text pages, signs, models, renderings.
- interior: yes if it shows the INSIDE of a building (nave, hall, room, ceiling, altar, stair, corridor, market hall, interior columns). no otherwise.

Output CSV, header first, one row per tile in sheet order then tile order. The key is the sheet file name only (no folders), a colon, the tile number. Example (these rows are NOT real answers):
key,exterior,one_building,photograph,interior
s_0000.jpg:1,no,no,yes,yes
s_0000.jpg:2,yes,yes,yes,no

Work in steps so nothing is lost: after every 5 sheets append their rows to the output file with the Bash tool (heredoc and >>; write the header first). You may only finish when this prints OK followed by a number:
cd /Users/jacc/Desktop/Personal/Projects/photo-finder/eval && python3 clean_check.py clean/PASS/out/BATCH.csv clean/PASS/BATCH_expected.json
If it prints an error, fix the CSV and run it again. When it prints OK, reply with just: done.
