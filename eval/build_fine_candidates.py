"""Step 1a (fine classes): temples with a Commons category, from Wikidata instance-of classes and Commons category trees."""
import json
from pathlib import Path

import wm

ORDERS = {"Q192664": "doric", "Q189548": "ionic", "Q54124": "corinthian"}
CLASSES = {  # Wikidata instance-of classes (subclass closure)
    "greek_temple": "Q267596",
    "roman_temple": "Q867143",
}
out = {}


def add(b, cat, source, extra=None):
    d = out.setdefault(b, {"cat": cat, "sources": set(), "orders": set(), "countries": set(), "styles": set()})
    d["sources"].add(source)
    if extra:
        for k, v in extra.items():
            d[k].update(v)


for name, cls in CLASSES.items():
    q = f"""SELECT ?b ?cat (GROUP_CONCAT(DISTINCT STRAFTER(STR(?sty),"entity/");separator=",") AS ?styles) (GROUP_CONCAT(DISTINCT STRAFTER(STR(?c),"entity/");separator=",") AS ?countries) WHERE {{
 ?b wdt:P31/wdt:P279* wd:{cls} ; wdt:P373 ?cat .
 OPTIONAL {{ ?b wdt:P149 ?sty }} OPTIONAL {{ ?b wdt:P17 ?c }}
}} GROUP BY ?b ?cat LIMIT 3000"""
    rows = wm.sparql(q)
    print(name, len(rows), flush=True)
    for r in rows:
        add(wm.qid(r["b"]["value"]), r["cat"]["value"], name, {
            "styles": set(x for x in r.get("styles", {}).get("value", "").split(",") if x),
            "countries": set(x for x in r.get("countries", {}).get("value", "").split(",") if x)})
for o, name in ORDERS.items():
    q = f"""SELECT ?b ?cat (GROUP_CONCAT(DISTINCT STRAFTER(STR(?sty),"entity/");separator=",") AS ?styles) (GROUP_CONCAT(DISTINCT STRAFTER(STR(?c),"entity/");separator=",") AS ?countries) (GROUP_CONCAT(DISTINCT STRAFTER(STR(?t),"entity/");separator=",") AS ?types) WHERE {{
 ?b wdt:P149 wd:{o} ; wdt:P373 ?cat ; wdt:P149 ?sty .
 OPTIONAL {{ ?b wdt:P17 ?c }} OPTIONAL {{ ?b wdt:P31 ?t }}
}} GROUP BY ?b ?cat LIMIT 3000"""
    rows = wm.sparql(q)
    print("order", name, len(rows), flush=True)
    for r in rows:
        add(wm.qid(r["b"]["value"]), r["cat"]["value"], "order_" + name, {
            "styles": set(x for x in r.get("styles", {}).get("value", "").split(",") if x),
            "countries": set(x for x in r.get("countries", {}).get("value", "").split(",") if x),
            "orders": {name}})
json.dump({k: {**v, **{kk: sorted(vv) for kk, vv in v.items() if isinstance(vv, set)}} for k, v in out.items()}, open("data/raw/fine_candidates.json", "w"))
print(len(out))
