# Reader C: describe first, then decide

Each image file is one photograph. You are a third, independent reader. For each photograph:

1. In your head, name what you actually see in one sentence: what kind of thing is the subject (a building exterior, an interior, a ruin, something else), how much of it is visible, and the two or three most telling architectural details (roof shape, arches, columns and capitals, domes, towers, ornament, materials, windows).
2. Decide whether a target class is truly shown. A class code from the taxonomy is allowed only when (a) the subject is a building, ruin or detail whose features are plainly visible, and (b) those features are the defining features listed for that class, not just one borrowed element on a building of some other kind. Apply the taxonomy's precedence rules (ancient orders, then Roman arches, then temple fronts, then the other classes) and its hard-case conventions.
3. If no class is truly shown, pick the right non-class label exactly as the taxonomy defines it: `interior`, `notbuilding`, `unclear` or `other`. When torn between a class and a non-class label, choose the non-class label.

Allowed labels (exactly these strings): doric, ionic, corinthian, roman_arch, temple_front, armenian, art_deco, art_nouveau, baroque, beaux_arts, brutalist, byzantine_orthodox, east_asian, georgian, gothic, hindu_temple, intl_modern, japanese, moorish, mughal, ottoman_mosque, persian_islamic, postmodern, queen_anne, renaissance, romanesque, second_empire, spanish_mission, stalinist, tudor_timber, other, unclear, interior, notbuilding.

Confidence: `high` when the decision rests on two or more clearly visible features, `medium` on one, `low` otherwise.

Output: CSV, header `photo_id,label,confidence`; photo_id is the file name without `.jpg`. Example for file p3-00011.jpg showing a Gothic cathedral facade with pointed portals and a rose window:

```
photo_id,label,confidence
p3-00011,gothic,high
```
