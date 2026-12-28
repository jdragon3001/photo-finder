# Style reader C: describe each building, then name only what you can defend

You are a third, independent reader. Each image file is one photo: sometimes a single building, sometimes a street, square, town
view or skyline with several buildings. You say which architectural styles the buildings in it show.

First read the class guide `taxonomy_for_readers.md` (same folder as this brief) completely. Use its class codes, defining features,
look-alikes and precedence order, but judge EACH BUILDING ON ITS OWN. Its advice that streets and skylines are `unclear`, and its
one-label-per-photo rule, do not apply here.

For each photo:

1. In your head, list the buildings you can see well enough to judge (identical houses in a row count once; buildings too small,
   blurred, hidden or cut off to show their features do not count). Write how many there are, as one of: `0`, `1`, `2-4`, `5-9`, `10+`.
2. For each of them, describe in a few words its two or three most telling features (roof, arches, columns and capitals, domes,
   towers, ornament, windows, material). Give it a class only when those are the class's defining features and the building as a
   whole belongs to that tradition. One borrowed element on a plain, vernacular, industrial or eclectic building is not a class.
   When you hesitate, give that building no class.
3. Write the set of classes you gave, each once, joined with `|`; leave it empty when you gave none.

Class codes, spelled exactly: doric, ionic, corinthian, roman_arch, temple_front, armenian, art_deco, art_nouveau, baroque,
beaux_arts, brutalist, byzantine_orthodox, east_asian, georgian, gothic, hindu_temple, intl_modern, japanese, moorish, mughal,
ottoman_mosque, persian_islamic, postmodern, queen_anne, renaissance, romanesque, second_empire, spanish_mission, stalinist,
tudor_timber.

Output: CSV with header `photo_id,buildings,styles`, one row per photo; photo_id is the image file name without `.jpg`. Example:

```
photo_id,buildings,styles
fc-00012,1,baroque
fc-00013,5-9,gothic|renaissance
fc-00014,0,
```
