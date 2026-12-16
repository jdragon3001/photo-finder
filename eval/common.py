"""Shared loading for the manifest, trial files and reference embeddings."""
import csv
import gzip
import json
from pathlib import Path

import numpy as np

BROAD_N = 40          # buildings per style kept in the dataset
EX_FRACTION = 0.30
POOL_SIZE = 3000
N_TRIALS = 50
EVERYDAY_N = 750
INTERIOR_MAX = 100
POOL_PER_BUILDING = 5
SAME_COUNTRY_SHARE = 0.4
PHASH_MAX = 6
COS_MAX = 0.97
REF_MODEL = "clip-b32"
COLUMNED = {"Greek Revival", "Neoclassical", "Federal", "Colonial Revival", "Georgian", "Beaux-Arts", "Empire"}
FINE = ["doric", "ionic", "corinthian", "greek", "roman"]
FINE_NAMES = {"doric": "Doric temples", "ionic": "Ionic temples", "corinthian": "Corinthian temples", "greek": "Ancient Greek temples", "roman": "Ancient Roman temples"}


def load_manifest(path="data/manifest.csv"):
    rows = list(csv.DictReader(open(path)))
    for i, r in enumerate(rows):
        r["i"] = i
        r["styles_set"] = set(filter(None, r["styles"].split("|")))
        r["countries_set"] = set(filter(None, r["countries"].split("|")))
    return rows


def hamming(a, b):
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def load_trials(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def save_trials(obj, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", compresslevel=9) as f:
        json.dump(obj, f, separators=(",", ":"))


def slug(s):
    return "".join(c.lower() if c.isalnum() else "-" for c in s).strip("-")
