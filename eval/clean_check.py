"""Check one Haiku worker's CSV: every expected tile answered once, every answer in yes/no/unsure."""
import csv
import json
import sys

out, expected = sys.argv[1], sys.argv[2]  # expected: json list of keys
exp = json.load(open(expected))
rows = list(csv.DictReader(open(out)))
cols = ["exterior", "one_building", "photograph", "interior"]
assert rows, "empty csv"
assert all(r["key"] for r in rows), "missing key"
assert all(all(r[c] in ("yes", "no", "unsure") for c in cols) for r in rows), "answer not yes/no/unsure"
assert [r["key"] for r in rows] == exp, f"keys differ: got {len(rows)} rows, expected {len(exp)}"
print("OK", len(rows))
