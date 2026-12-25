Shipped: dinov2-b at 224 px, prototype + diffusion (owner's choice, 2026-12-25: same accuracy as 448 px, 3x faster).

Checks
  C1 splits have no leaks ............ PASS
  C2 held-out styles >= 0.90 ......... FAIL  mean 0.911; strong looks pass, art deco / georgian / gothic / intl_modern / renaissance do not in every shape
  C3 fine classes >= 0.90 ............ FAIL  doric, roman_arch pass; temple_front close; corinthian ~0.65; ionic ~0.1
  C4 feedback helps .................. new method on dev 0.839 -> 0.889 (held-out had used its two looks; with 448 px it passed held-out)
  C5 page = tested model ............. PASS  cosine min 0.9966, top 20 shares 19-20 of 20 in all 9 trials
  C6 the user's job in the browser ... PASS  film: film/c6-film.webm
  C7 face finder untouched ........... PASS
  C8 1,000 photos in <= 60 s ......... PASS  34 s
  C9 owner reads this page ........... yours

Labels: 400-photo blind audit by four Opus historians: 1.3% disagree (95% interval 0.5-2.9%).

Strong: mosques, pagodas, timber frames, Doric temples, Roman arches, also from close-up examples and from another dataset's photos.
Weak: Ionic and Corinthian (it sees "Greek ruin", not the capital), plain modern blocks, and 4 photos of one building for
art deco, georgian, gothic and renaissance. A capital-aware method is being tested on its own dev set (orders-dev.md when done).
