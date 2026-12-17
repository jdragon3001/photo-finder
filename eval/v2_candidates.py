"""Attempt 3, step B: gather candidate buildings per visual class. Wikidata only proposes; the visual label decides.

Writes data/v2/candidates.json: {qid: {cat, countries, styles, proposed}} with up to N_BROAD / N_FINE buildings per proposed class,
sampled deterministically (seed 0) from the Wikidata sources below. Buildings already listed in attempt 2 are reused first.
"""
import json
import random
from pathlib import Path

import wm
from styles_config import STYLES
from v2_classes import BROAD, FINE

N_BROAD = 38
N_FINE = 55

S = lambda *qs: ("style", list(qs))
I = lambda cls, country=None: ("inst", cls, country)
SOURCES = {
    "gothic": [S(*STYLES["Gothic"], *STYLES["Gothic Revival"])],
    "romanesque": [S(*STYLES["Romanesque"], *STYLES["Romanesque Revival"])],
    "baroque": [S(*STYLES["Baroque"], *STYLES["Rococo"])],
    "renaissance": [S(*STYLES["Renaissance"], *STYLES["Renaissance Revival"])],
    "byzantine_orthodox": [S(*STYLES["Byzantine"], *STYLES["Byzantine Revival"], *STYLES["Russian Revival"])],
    "armenian": [S(*STYLES["Armenian"])],
    "ottoman_mosque": [I("Q32815", "Q43"), S(*STYLES["Ottoman"])],
    "persian_islamic": [S(*STYLES["Safavid"], *STYLES["Qajar"], *STYLES["Seljuk"], "Q16047695"), I("Q32815", "Q794")],
    "mughal": [S("Q542261", "Q3374557"), I("Q32815", "Q668")],
    "hindu_temple": [I("Q842402"), I("Q2613100"), S("Q171309")],
    "east_asian": [I("Q2680845"), I("Q1566035"), I("Q5393308", "Q148"), I("Q5393308", "Q884"), I("Q5393308", "Q881"), I("Q44539", "Q148"), I("Q199451", "Q148")],
    "japanese": [I("Q845945", "Q17"), I("Q5393308", "Q17")],
    "tudor_timber": [S(*STYLES["Tudor Revival"]), I("Q12020836"), I("Q1231491")],
    "queen_anne": [S(*STYLES["Queen Anne (US)"], "Q7616244", "Q5673292")],
    "second_empire": [S(*STYLES["Second Empire"])],
    "art_nouveau": [S(*STYLES["Art Nouveau"])],
    "beaux_arts": [S(*STYLES["Beaux-Arts"])],
    "art_deco": [S(*STYLES["Art Deco"])],
    "stalinist": [S(*STYLES["Stalinist"])],
    "intl_modern": [S(*STYLES["International Style"], *STYLES["Modern"])],
    "brutalist": [S(*STYLES["Brutalist"])],
    "postmodern": [S(*STYLES["Postmodern"])],
    "georgian": [S(*STYLES["Georgian"], *STYLES["Federal"], *STYLES["Colonial Revival"])],
    "spanish_mission": [S(*STYLES["Spanish Colonial Revival"], *STYLES["Mediterranean Revival"], "Q2700522")],
    "moorish": [S(*STYLES["Moorish Revival"], "Q2860353")],
    "roman_arch": [I("Q7362268"), I("Q143912"), I("Q13218676"), I("Q1223230")],
    "temple_front": [S(*STYLES["Greek Revival"])],
    # doric / ionic / corinthian come from attempt 2's ancient-temple candidates (data/raw/fine_candidates.json)
}


def fetch(src):
    if src[0] == "style":
        where = "VALUES ?s { " + " ".join("wd:" + q for q in src[1]) + " } ?b wdt:P149 ?s ."
    else:
        where = f"?b wdt:P31/wdt:P279* wd:{src[1]} ." + (f" ?b wdt:P17 wd:{src[2]} ." if src[2] else "")
    q = f"""SELECT ?b (SAMPLE(?c0) AS ?cat) (GROUP_CONCAT(DISTINCT STRAFTER(STR(?sty),"entity/");separator=",") AS ?styles)
 (GROUP_CONCAT(DISTINCT STRAFTER(STR(?co),"entity/");separator=",") AS ?countries) WHERE {{
 {where} ?b wdt:P373 ?c0 . OPTIONAL {{ ?b wdt:P149 ?sty }} OPTIONAL {{ ?b wdt:P17 ?co }}
}} GROUP BY ?b LIMIT 6000"""
    out = {}
    for r in wm.sparql(q):
        out[wm.qid(r["b"]["value"])] = {"cat": r["cat"]["value"], "styles": [x for x in r.get("styles", {}).get("value", "").split(",") if x],
                                        "countries": [x for x in r.get("countries", {}).get("value", "").split(",") if x]}
    return out


if __name__ == "__main__":
    Path("data/v2").mkdir(parents=True, exist_ok=True)
    raw_p = Path("data/v2/raw_sources.json")
    raw = json.load(open(raw_p)) if raw_p.exists() else {}
    for cls, srcs in SOURCES.items():
        if cls in raw:
            continue
        pool = {}
        for s in srcs:
            got = fetch(s)
            print(cls, s[:2] if s[0] == "inst" else "styles", len(got), flush=True)
            for k, v in got.items():
                pool.setdefault(k, v)
        raw[cls] = pool
        json.dump(raw, open(raw_p, "w"))
    fine = json.load(open("data/raw/fine_candidates.json"))
    for o in ("doric", "ionic", "corinthian"):
        raw[o] = {k: {"cat": v["cat"], "styles": v["styles"], "countries": v["countries"]} for k, v in fine.items() if o in v["orders"]}
    # ancient temples with no order on Wikidata: proposed for all three orders (the readers decide which order shows)
    raw["ancient_temple"] = {k: {"cat": v["cat"], "styles": v["styles"], "countries": v["countries"]} for k, v in fine.items() if not v["orders"]}
    # Commons category trees of Ionic and Corinthian temples (each subcategory is one building), from attempt 2
    for name, v in json.load(open("data/raw/commons_order_tree.json")).items():
        raw[v["order"]]["C_" + name] = {"cat": name, "styles": [], "countries": []}
    old = set(json.load(open("data/raw/listing.json")))
    taken, cand, counts = set(), {}, {}
    order = ["doric", "ionic", "corinthian", "ancient_temple", "roman_arch", "temple_front"] + BROAD
    for cls in order:
        n = {"ancient_temple": 400}.get(cls, N_FINE if cls in FINE else N_BROAD)
        ids = sorted(k for k in raw.get(cls, {}) if k not in taken)
        random.Random(f"v2-{cls}").shuffle(ids)
        ids.sort(key=lambda k: k not in old)  # attempt-2 buildings (already downloaded) first, order otherwise random
        pick = ids[:n]
        for k in pick:
            taken.add(k)
            cand[k] = {**raw[cls][k], "proposed": cls}
        counts[cls] = (len(pick), len(raw.get(cls, {})))
    json.dump(cand, open("data/v2/candidates.json", "w"), indent=0)
    for k, v in counts.items():
        print(f"{k}: {v[0]} sampled of {v[1]} available")
    print(len(cand), "candidate buildings")
