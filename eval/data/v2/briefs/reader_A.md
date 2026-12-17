# Reader A: label building photos against a checklist

You are labelling photos of buildings by architectural style, by eye. Each contact sheet image holds up to 4 photos in a 2x2 grid; each photo has a yellow number box 1-4 in its top-left corner (1 top-left, 2 top-right, 3 bottom-left, 4 bottom-right). A sheet may have fewer than 4 photos; skip empty cells.

The style definitions are in the file `taxonomy_for_readers.md` next to this brief. Read it fully before your first sheet and keep to it exactly.

For every photo:

1. Look at what is actually visible in that photo. Ignore what the building might be or where it might be; judge only the visible features.
2. Go through the precedence rules in the taxonomy in order (classical orders on ancient buildings first, then Roman arches, then temple fronts on later buildings, then the other classes).
3. Pick the one class whose listed features you can see. Check its look-alikes before committing.
4. If it is a building exterior but you cannot see enough to pick a class with reasonable confidence, write `unclear`. If it is a clear exterior that matches no class, write `other`. Inside a building: `interior`. Not a photo of a building: `notbuilding`.
5. Confidence: `high` when two or more defining features are clearly visible, `medium` when one is, `low` otherwise. If your confidence would be `low` for a class, prefer `unclear`.

Allowed labels (exactly these strings): doric, ionic, corinthian, roman_arch, temple_front, armenian, art_deco, art_nouveau, baroque, beaux_arts, brutalist, byzantine_orthodox, east_asian, georgian, gothic, hindu_temple, intl_modern, japanese, moorish, mughal, ottoman_mosque, persian_islamic, postmodern, queen_anne, renaissance, romanesque, second_empire, spanish_mission, stalinist, tudor_timber, other, unclear, interior, notbuilding.

Output: one CSV row per photo, header `photo_id,label,confidence`, where photo_id is `<sheet file name without .jpg>-<cell number>`. Example row for cell 3 of sheet r1-0042.jpg showing an onion-domed Russian church:

```
photo_id,label,confidence
r1-0042-3,byzantine_orthodox,high
```
