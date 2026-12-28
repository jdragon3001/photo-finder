"""Step 1a: building candidates per style from Wikidata (item, Commons category, all P149 styles, countries)."""
import json
from pathlib import Path

import wm
from styles_config import STYLES

OUT = Path("data/raw/candidates.json")
cands = {}  # qid -> {cat, styles:set, countries:set}
for name, qids in STYLES.items():
    n0 = len(cands)
    for q in qids:
        query = f"""SELECT ?b ?cat (GROUP_CONCAT(DISTINCT STRAFTER(STR(?sty),"entity/");separator=",") AS ?styles) (GROUP_CONCAT(DISTINCT STRAFTER(STR(?c),"entity/");separator=",") AS ?countries) WHERE {{
 ?b wdt:P149 wd:{q} ; wdt:P373 ?cat ; wdt:P149 ?sty .
 OPTIONAL {{ ?b wdt:P17 ?c }}
}} GROUP BY ?b ?cat LIMIT 1500"""
        try:
            rows = wm.sparql(query)
        except Exception as e:
            print("FAILED", name, q, e)
            continue
        for r in rows:
            b = wm.qid(r["b"]["value"])
            d = cands.setdefault(b, {"cat": r["cat"]["value"], "styles": set(), "countries": set()})
            d["styles"].update(r["styles"]["value"].split(","))
            d["countries"].update(x for x in r.get("countries", {}).get("value", "").split(",") if x)
    print(name, len(cands) - n0, "new,", len(cands), "total", flush=True)
json.dump({k: {"cat": v["cat"], "styles": sorted(v["styles"]), "countries": sorted(v["countries"])} for k, v in cands.items()}, OUT.open("w"))
