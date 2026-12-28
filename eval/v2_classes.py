"""Attempt 3 visual classes (eval/data/v2/taxonomy.md is the definition)."""
FINE = ["doric", "ionic", "corinthian", "roman_arch", "temple_front"]
BROAD = sorted(["gothic", "romanesque", "baroque", "renaissance", "byzantine_orthodox", "armenian", "ottoman_mosque", "persian_islamic",
                "mughal", "hindu_temple", "east_asian", "japanese", "tudor_timber", "queen_anne", "second_empire", "art_nouveau",
                "beaux_arts", "art_deco", "stalinist", "intl_modern", "brutalist", "postmodern", "georgian", "spanish_mission", "moorish"])
OTHER = ["other", "unclear", "interior", "notbuilding"]
LABELS = FINE + BROAD + OTHER
