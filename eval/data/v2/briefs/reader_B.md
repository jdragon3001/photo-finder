# Reader B: identify building photos with a step-by-step key

Each image file holds exactly one photograph. Open it and study it at full size.

Your job: for each photograph, walk the key below from step 1 and stop at the first step that fits. Judge only what the photograph shows. The full feature lists for every code are in `taxonomy_for_readers.md` beside this file; open it whenever the key's short descriptions leave you unsure, and read it once before you start.

## The key

1. Are we inside a built space (ceiling, nave, room, gallery, vault, cellar, inner walls), even with people or art in view? → `interior`.
2. Is the main subject something other than a building (drawing, plan, map, text, plaque, sign, memorial or statue, mosaic, object, people, landscape)? → `notbuilding`.
3. Can you make out the building's form and its key details? If it is very distant, very cropped, blurry, dark, or shows several buildings of different kinds equally → `unclear`.
4. Ancient Greek or Roman ruin or ancient temple (no modern windows or doors)?
   - columns with no base, plain cushion capital, triglyph frieze → `doric`
   - capitals with two spiral scrolls → `ionic`
   - capitals of acanthus leaves (bell-shaped, leafy) → `corinthian`
   - main feature is rows or tiers of round arches on piers (arena, aqueduct, triumphal arch, Roman bridge) → `roman_arch`
   - columns visible but capitals cannot be made out → `unclear`
5. A complete later building (windows, doors, roof) whose front is dominated by a triangular pediment on a row of free-standing columns → `temple_front`.
6. Which building tradition does it belong to? Pick by the strongest visible signs:
   - East Asia: upturned colourful eaves, glazed tiles, red columns, painted brackets, Chinese or Korean pagoda → `east_asian`; plain or vermilion wood, deep gently curved roofs, torii, crossed roof finials, Japanese wooden pagoda → `japanese`.
   - South Asia: tall carved tower or tiered gateway covered in figures → `hindu_temple`; white marble or red sandstone with onion domes, small domed kiosks, cusped arches → `mughal`.
   - Islamic lands: grey lead domes with pencil-thin pointed minarets → `ottoman_mosque`; tiled iwan portals, turquoise and blue tile, honeycomb vaults → `persian_islamic`; horseshoe arches, striped arch stones, dense geometric patterns → `moorish`.
   - Eastern Christian: domes on drums, onion domes, Orthodox crosses → `byzantine_orthodox`; conical pointed dome roof on a drum, tuff stone blocks → `armenian`.
   - Medieval Western: pointed arches, tracery, buttresses, spires → `gothic`; round arches, thick walls, small windows, heavy towers → `romanesque`.
   - Western classical tradition 1400-1900: calm flat facade, storeys of even windows with pediments, rusticated base, big cornice → `renaissance`; curving, dramatic facade, scrolls, broken pediments, rich sculpture → `baroque`; grand public building with paired columns, heavy sculpture, balustrade → `beaux_arts`; plain symmetrical brick block with rows of sash windows and a fanlight door → `georgian`; double-sloped mansard roof with dormers → `second_empire`.
   - Houses and timber: exposed dark timber frame with light infill → `tudor_timber`; asymmetric house with turret, wraparound porch, shingles → `queen_anne`; white stucco, red tile roof, arches, curved parapet → `spanish_mission`.
   - 1890-1950 ornament: flowing plant-like curves, whiplash iron, organic shapes → `art_nouveau`; geometric zigzags, sunbursts, stepped setbacks, vertical piers, streamlined curves → `art_deco`; huge symmetric Soviet-era block or tiered tower with spire and star → `stalinist`.
   - After 1920: flat roof, glass or white planes, no ornament → `intl_modern`; raw heavy concrete blocks → `brutalist`; playful oversized historical pieces, bright colours, odd shapes → `postmodern`.
7. A clear building exterior that none of the above fits → `other`. This includes plain, eclectic, vernacular, industrial or modern-utility buildings that only borrow one sign (a few arches, some columns, a small pediment, a dome): a code needs the building as a whole to belong to the tradition and at least one defining sign plainly visible. If torn between a code and `other` or `unclear`, take `other` or `unclear`.

How sure: write `high` if you saw at least two signs of the code, `medium` for one sign, `low` if you are guessing. When it would be `low`, choose `unclear` instead.

Use only these codes: doric, ionic, corinthian, roman_arch, temple_front, armenian, art_deco, art_nouveau, baroque, beaux_arts, brutalist, byzantine_orthodox, east_asian, georgian, gothic, hindu_temple, intl_modern, japanese, moorish, mughal, ottoman_mosque, persian_islamic, postmodern, queen_anne, renaissance, romanesque, second_empire, spanish_mission, stalinist, tudor_timber, other, unclear, interior, notbuilding.

Answer file: CSV with header `photo_id,label,confidence`; photo_id is the file name without `.jpg`. For example, file p2-00007.jpg, a half-timbered German house:

```
photo_id,label,confidence
p2-00007,tudor_timber,high
```
