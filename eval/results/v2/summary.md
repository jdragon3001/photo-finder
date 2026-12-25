Checks (attempt 3, visual labels)
  C1 splits have no leaks ............ PASS
  C2 held-out styles >= 0.90 ......... FAIL  mean 0.912; 5 of 10 pass every shape (japanese, moorish, ottoman, persian, tudor)
  C3 fine classes >= 0.90 ............ FAIL  doric, roman_arch pass; temple_front fails shape A only (0.89); corinthian 0.63-0.71; ionic 0.08-0.18
  C4 feedback helps .................. PASS  0.837 -> 0.891, worst style -0.001
  C5 page = tested model ............. FAIL  top-20 same in 9/9 trials (19-20 of 20), but one photo's fingerprint cosine is 0.994 (bar 0.995)
  C6 the user's job in the browser ... PASS  film: film/c6-film.webm
  C7 face finder untouched ........... PASS
  C8 1,000 photos in <= 60 s ......... FAIL  110 s (448-px model); the 224-px model took 34 s
  C9 owner reads this page ........... yours

Labels: 400-photo blind audit by four Opus historians: 1.3% disagree (95% interval 0.5-2.9%).

What it does well: whole buildings with a strong look (mosques, pagodas, timber frames, Doric temples,
Roman arches) are found almost perfectly, also from close-up crops and from photos taken from another dataset.
Where it fails: Ionic and Corinthian (it sees "Greek ruin", not the capital), plain modern blocks
(intl_modern: misses are mostly other modern buildings the readers did not tag), and A-shape searches
(4 photos of one building) for art deco, georgian, gothic and renaissance.

Decisions for you:
  1. Speed: keep the 448-px model (110 s per 1,000 photos, held-out 0.912) or go back to 224 px (34 s, 0.911)?
     My pick: 224 px. The gain is within noise and the scan is 3x faster.
  2. Ionic/Corinthian: a capital-aware method is being tested on its own dev set (orders-dev.md when done).
  3. C9 sign-off, then the Hugging Face upload and the deploy are yours.
