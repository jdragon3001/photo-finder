# Visual taxonomy, attempt 3 (written 2026-12-16, before any v2 label, embedding or score)

A photo's class is what a trained eye sees in that one photo. Wikidata style labels only propose candidates; they never decide a label. Revival and original are one class where they look alike (Gothic Revival is Gothic to the eye), because age is the later phase the owner named.

Every photo gets exactly one label:

- one class code below, or
- `other`: a clear exterior photo of one main building that fits no class here (for example a plain Neoclassical block with no temple front, an Italianate house, a vernacular barn, a castle),
- `unclear`: a building exterior, but too far, too cropped, too dark, several buildings with different classes, or a class cannot be told from what is visible,
- `interior`: inside a building,
- `notbuilding`: not a photograph of a building (a drawing, plan, map, text, detail of an object, landscape with no building, people, a statue alone).

A photo whose main subject is a detail (one capital, one window) is labelled by that detail when the detail alone shows the class (a Corinthian capital of an ancient temple is `corinthian`); otherwise `unclear`.

## Precedence (when two classes could apply)

1. Fine classes come first. An ancient Greek or Roman building (ruin or preserved ancient temple, no modern windows or doors) showing columns is labelled by its order: `doric`, `ionic` or `corinthian`. If its capitals cannot be seen, `unclear`.
2. An ancient (or revival) structure whose main visible feature is round arches on piers (amphitheatre, aqueduct, triumphal arch, Roman bridge) is `roman_arch`, even if engaged columns show.
3. A post-ancient building whose main visible feature is a full classical temple front (triangular pediment carried on a row of free-standing columns) is `temple_front`, whatever else it shows.
4. Otherwise the broad class that the photo shows most strongly; if two broad classes show equally, `unclear`.

## Fine classes (always held out, scored only by C3)

### doric — Doric order on an ancient building
- Features: fluted columns that stand directly on the platform with no base; plain cushion-shaped capital under a square slab; frieze of alternating triglyphs (grooved blocks) and metopes; thick, tapering columns.
- Look-alikes: Tuscan or Roman Doric columns with a base on later buildings (`temple_front` or a broad class); unfluted or ruined columns whose capitals are gone (`unclear`); Ionic ruins with broken capitals.
- Unclear when: capitals not visible, columns only as stumps, too far to see capitals.

### ionic — Ionic order on an ancient building
- Features: capitals with two spiral scrolls (volutes); columns on moulded bases; slender fluted shafts; continuous frieze.
- Look-alikes: Corinthian (leafy capital, small corner scrolls), Composite (big scrolls on top of leaves; counted as `corinthian`), Doric.
- Unclear when: capitals too small or worn to see the scrolls.

### corinthian — Corinthian or Composite order on an ancient building
- Features: tall bell-shaped capitals covered in acanthus leaves, small scrolls at the corners; slender fluted or smooth shafts on bases.
- Look-alikes: Ionic, Composite (counted here), Egyptian palm capitals.
- Unclear when: capitals too small or worn to see the leaves.

### roman_arch — Roman arched structure
- Features: tiers of round arches on massive piers, in stone or brick; amphitheatres (curved arcaded walls), aqueducts (long rows of arches, often stacked), triumphal arches (free-standing monumental arch with attic and engaged columns), Roman bridges.
- Look-alikes: Romanesque church arcades (a church with towers and windows is `romanesque`), medieval or modern bridges with pointed or flat arches, cloisters.
- Unclear when: only one stone wall or rubble remains with no arch visible.

### temple_front — Classical temple front on an intact later building
- Features: triangular pediment carried on a row of free-standing columns (portico) of any order, on a complete building with windows, doors, roof, often a street or lawn: banks, capitols, courthouses, museums, churches, plantation houses.
- Look-alikes: ancient temples (no windows, ruined: a fine order class); Beaux-Arts or Baroque facades with columns but no full pediment-on-columns portico; a small pediment over a door (Georgian).
- Unclear when: portico only partly in frame, or seen edge-on so the pediment cannot be seen.

## Broad classes (split 60% development / 40% held-out below, scored by C2)

### gothic — Gothic (medieval and revival, including Brick Gothic)
- Features: pointed arches; tracery in large windows; rose windows; flying buttresses; pinnacles and spires; strong vertical emphasis.
- Look-alikes: romanesque (round arches), Victorian houses with a few pointed windows (`queen_anne` or `other`), Tudor.
- Unclear when: only a plain wall or tower with no arch or window shape visible.

### romanesque — Romanesque (medieval, Norman, revival, Richardsonian)
- Features: round arches; thick walls with small windows; blind arcading and Lombard bands; massive square or round towers; heavy rounded portals.
- Look-alikes: gothic, byzantine_orthodox, renaissance, roman_arch.
- Unclear when: a plain stone wall with no arch.

### baroque — Baroque and Rococo (and Baroque revival)
- Features: curved or undulating facades; giant volute scrolls; broken or segmental pediments; stacked columns and pilasters; rich sculpture; domes with lanterns, bulbous tower caps; dramatic contrast of light and shade.
- Look-alikes: renaissance (flat, calm), beaux_arts, temple_front.
- Unclear when: only a plain side wall or roofline.

### renaissance — Renaissance palazzo and Renaissance revival
- Features: flat symmetrical facade in clear horizontal storeys; rusticated ground floor; evenly spaced windows with alternating triangular and segmental pediments; strong projecting top cornice; pilasters; arcaded loggias with round arches on columns.
- Look-alikes: baroque, beaux_arts, Italianate (`other`), georgian.
- Unclear when: too far to see window surrounds.

### byzantine_orthodox — Byzantine and Orthodox domed church (Byzantine, Russian, Serbian, Byzantine revival)
- Features: domes on drums (hemispherical or onion), often several, often gilded or coloured; Orthodox crosses on domes; banded brick and stone; kokoshnik gables; tented spires.
- Look-alikes: ottoman_mosque (minarets), armenian (conical domes), baroque domes.
- Unclear when: domes not visible.

### armenian — Armenian church
- Features: conical or umbrella-shaped dome roof on a tall cylindrical or polygonal drum; blocks of tuff stone (pink, grey, orange); compact cross plan; tall narrow windows; blind arcades and carved crosses (khachkars).
- Look-alikes: byzantine_orthodox (hemispherical/onion domes), Georgian (country) churches (counted here when the same features show).
- Unclear when: the dome is not visible.

### ottoman_mosque — Ottoman mosque
- Features: central lead-grey dome with cascading half-domes; pencil-thin minarets with pointed conical caps and balconies; arcaded courtyard with small domes; cut stone.
- Look-alikes: persian_islamic (tiled iwans, turquoise domes), byzantine_orthodox, mughal.
- Unclear when: neither dome nor minaret visible.

### persian_islamic — Persian Islamic (Seljuk, Timurid, Safavid, Qajar)
- Features: iwan (tall arched portal set in a rectangular frame); glazed tile in blue, turquoise, yellow; muqarnas (honeycomb vaulting); bulbous tiled domes; pointed four-centred arches; brick patterning.
- Look-alikes: mughal, ottoman_mosque, moorish.
- Unclear when: a plain brick wall with no tile, iwan or dome.

### mughal — Mughal and Indo-Islamic
- Features: white marble or red sandstone; bulbous onion domes with finials; chhatris (small domed kiosks on pillars); cusped and pointed arches; jali (pierced stone screens); strict symmetry, corner minarets.
- Look-alikes: persian_islamic, Indo-Saracenic colonial buildings (counted here when the features show), hindu_temple.
- Unclear when: the domes and arches are not visible.

### hindu_temple — Hindu (and Jain) temple
- Features: a tall tower densely carved or tiered: curved beehive shikhara (north India) or stepped pyramidal gopuram gateway covered in painted figures (south India); stone, carved all over; stepped plinths; pillared halls.
- Look-alikes: Buddhist stupas, Khmer prangs, mughal.
- Unclear when: only a wall fragment.

### east_asian — Chinese, Korean and Vietnamese temple, hall or pagoda
- Features: sweeping roofs with strongly upturned eaves corners; glazed roof tiles (yellow, green, grey); red-lacquered columns; colourful painted brackets (dougong); multi-tiered pagodas; raised stone platforms.
- Look-alikes: japanese (restrained, unpainted or vermilion, deeper plainer roofs).
- Unclear when: only a gate or wall with no roof shape.

### japanese — Japanese temple or shrine
- Features: wooden structure, often unpainted or vermilion; deep overhanging roofs of bark, thatch or grey tile with gentle curves; torii gates; raised wooden floors and verandas; crossed roof finials (chigi) and logs on the ridge (katsuogi); multi-storey wooden pagodas.
- Look-alikes: east_asian.
- Unclear when: a torii alone with no building (count as `japanese` only if the shrine building also shows).

### tudor_timber — Tudor and half-timbered (Tudor revival, German Fachwerk, Norman half-timbering)
- Features: exposed dark timber frame with light plaster or brick infill; steep gables; jettied (overhanging) upper floors; tall decorative chimneys; leaded casement windows.
- Look-alikes: queen_anne (shingles, turret, porch), Swiss chalets (`other`).
- Unclear when: timbering not visible.

### queen_anne — Queen Anne and late Victorian house
- Features: asymmetrical house with a corner turret or tower; wraparound porch with turned spindles; patterned wood shingles; bay windows; several steep gables; varied textures and colours.
- Look-alikes: second_empire, tudor_timber, Stick or Shingle style (counted here when the features show).
- Unclear when: only a porch or a corner.

### second_empire — Second Empire
- Features: mansard roof (double slope, steep lower slope) with dormer windows, often a central or corner tower with its own mansard; iron cresting; bracketed cornices; tall paired windows.
- Look-alikes: beaux_arts (mansard on a grand public building, counted here only when the mansard dominates), French Renaissance chateaux.
- Unclear when: the roof is not visible.

### art_nouveau — Art Nouveau, Jugendstil, Secession, Catalan modernisme
- Features: flowing organic curves and whiplash lines; plant and flower ornament; curved wrought-iron balconies; asymmetric windows with curved tops; coloured tiles and mosaic; sculpted faces.
- Look-alikes: art_deco (geometric), baroque (symmetric scrolls).
- Unclear when: a plain facade with only one small ornament.

### beaux_arts — Beaux-Arts
- Features: grand symmetrical public building; paired columns; rusticated base; heavy sculpture and cartouches; monumental arched windows; balustraded roofline; flat or low roofs, sometimes a dome.
- Look-alikes: baroque, renaissance, temple_front, stalinist.
- Unclear when: too far to see ornament.

### art_deco — Art Deco and Streamline Moderne
- Features: geometric stylised ornament (zigzags, chevrons, sunbursts); strong vertical piers; stepped setbacks (ziggurat tops); smooth stone or stucco; rounded streamline corners with horizontal bands; decorative metal.
- Look-alikes: stalinist (massive classical), art_nouveau, intl_modern.
- Unclear when: a plain block with no ornament or setbacks.

### stalinist — Stalinist (socialist classicism)
- Features: massive symmetrical blocks; tiered wedding-cake towers topped by spires and stars; classical columns and cornices at huge scale; heavy stone, sculpture of workers, coats of arms.
- Look-alikes: art_deco, beaux_arts.
- Unclear when: plain apartment block with no tower or ornament.

### intl_modern — International Style and modernist
- Features: flat roof; no ornament; smooth white planes or glass curtain walls; ribbon windows; box or slab forms; pilotis; steel and glass grids.
- Look-alikes: brutalist (raw heavy concrete), postmodern (ornament, colour, odd shapes).
- Unclear when: only part of a facade.

### brutalist — Brutalist
- Features: raw exposed concrete (board-marked or rough); massive blocky or sculptural forms; repeated modular windows set deep; heavy cantilevers; fortress-like appearance.
- Look-alikes: intl_modern.
- Unclear when: concrete painted or clad so the material cannot be seen.

### postmodern — Postmodern
- Features: playful or ironic historical references (oversized arches, pediments, columns as decoration); bright colours or contrasting materials; unusual geometric shapes; mirrored glass with decorative tops.
- Look-alikes: art_deco, intl_modern.
- Unclear when: a plain glass tower with no distinctive top or ornament.

### georgian — Georgian, Federal and Colonial revival
- Features: symmetrical brick or stone block; multi-pane sash windows in even rows; central door with fanlight, sidelights or small pediment; hipped or gable roof with end chimneys; little ornament.
- Look-alikes: temple_front (a full columned portico wins), renaissance, `other` plain houses.
- Unclear when: only a door.

### spanish_mission — Spanish Colonial, Mission and Mediterranean revival
- Features: white or cream stucco walls; red clay barrel-tile roofs; round-arched arcades; curvilinear (Mission) parapets; bell towers or bell gables; wrought-iron grilles and balconies.
- Look-alikes: moorish, Italianate (`other`).
- Unclear when: roof and arches not visible.

### moorish — Moorish, Mudéjar and Moorish revival
- Features: horseshoe arches; striped red-and-white voussoirs; intricate geometric and arabesque carved or tiled patterns; slender columns; crenellations; decorative brickwork towers (Mudéjar).
- Look-alikes: persian_islamic, spanish_mission, ottoman_mosque.
- Unclear when: no arch or pattern visible.

## Classes considered and left out, and why (decided before labelling)

- Neoclassical as a broad class: to the eye it is either a temple front (`temple_front`) or a plain symmetric block that experts cannot tell from Georgian, Beaux-Arts or Renaissance revival; attempt 2's grids showed its Wikidata label covers tenements, hotels and Soviet offices. Left out; such photos are `temple_front` or `other`.
- Greek Revival, Federal, Colonial Revival, Empire: not separable on sight from `temple_front` and `georgian`; merged into those by precedence.
- Italianate, NPS Rustic, Pahlavi, Prairie School, Constructivist, Chicago School: either not reliably told apart on sight from neighbours (Italianate vs Renaissance revival; Pahlavi vs Persian or modern; Constructivist vs modern) or too few distinct buildings; photos of them are `other` or whichever class their features show.
- Romanesque Revival, Gothic Revival, Renaissance Revival, Byzantine Revival, Russian Revival, Baroque revival, Rococo: merged into their original classes, because revival and original look alike and age is a later phase.
- Ancient Greek temple vs ancient Roman temple (attempt 1-2 fine classes): the eye tells them apart mainly by order (Greek Doric vs Roman Corinthian) and podium; the order classes cover what is visible, so the culture classes are replaced by the three order classes plus `roman_arch` and `temple_front`, as the owner's go specifies.

## Development / held-out split (seed 0)

Broad classes sorted by code, shuffled with Python `random.Random(0).shuffle`, first 60% (round(0.6 x 25) = 15) development, the remaining 10 held out. Computed by eval/v2_split.py and pasted here before any labelling.

- development (15): armenian, art_nouveau, baroque, beaux_arts, brutalist, byzantine_orthodox, east_asian, hindu_temple, mughal, postmodern, queen_anne, romanesque, second_empire, spanish_mission, stalinist
- held-out (10): art_deco, georgian, gothic, intl_modern, japanese, moorish, ottoman_mosque, persian_islamic, renaissance, tudor_timber
- fine (always held out, C3): doric, ionic, corinthian, roman_arch, temple_front


## Gold gate measure (owner decision, 2026-12-16, made after reader tests and before any model score)

The 90% reader-vs-gold gate is measured on "which target class, or none": `unclear`, `other`, `notbuilding` and `interior` count as one answer, "none". Reason: every one of them scores as a wrong answer in every pool, so the difference between them never changes the test. Exact-label agreement is still reported. No class changed; the bar stays 90%. The label audit is measured the same way (bar: Wilson 95% upper end 5% or less).
