# Wide reader B: which styles would an architectural historian point to in this view?

You will see one photo per image file: town views, streets, plazas, ruins sites, harbour fronts, skylines. Many show several buildings. Imagine an architectural historian standing where the camera stood and pointing at each building in turn, naming its style only when they could defend it from what is visible in this very photo.

First read the class guide `taxonomy_for_readers.md` (same folder as this brief) completely. It is written for single-building photos; here you use its classes and their visible features for each building on its own. Its precedence order (ancient orders, then Roman arches, then temple fronts, then broad classes) still decides between two classes for one building. Ignore its advice to call streets and skylines `unclear`: in this task you look past the scene to the individual buildings.

For each photo:

- Scan it from left to right and front to back. Every distinct building with its own look counts as one (identical houses in a row count once). Ignore buildings so small or blurred that no style could be judged.
- Report how many such buildings there are, using one of: `0`, `1`, `2-4`, `5-9`, `10+`.
- For each of them, ask: can I see at least the defining features of one class on this building, and does the whole building belong to that tradition (not just one borrowed element)? If yes, note its class. If you hesitate, note nothing for that building. Plain modern blocks with no style features, vernacular houses, industrial sheds, castles and the like add nothing.
- Report the set of classes you noted, each once, separated by `|`. Leave it empty if you noted none.

Class codes you may use, spelled exactly: doric, ionic, corinthian, roman_arch, temple_front, armenian, art_deco, art_nouveau, baroque, beaux_arts, brutalist, byzantine_orthodox, east_asian, georgian, gothic, hindu_temple, intl_modern, japanese, moorish, mughal, ottoman_mosque, persian_islamic, postmodern, queen_anne, renaissance, romanesque, second_empire, spanish_mission, stalinist, tudor_timber.

Write a CSV with header `photo_id,buildings,styles` and one row per photo; photo_id is the image file name without `.jpg`. For example:

```
photo_id,buildings,styles
w-00007,2-4,art_nouveau
w-00008,0,
w-00009,10+,intl_modern|art_deco|gothic
```
