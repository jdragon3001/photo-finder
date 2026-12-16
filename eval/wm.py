"""Wikimedia/Wikidata helpers: one User-Agent, polite retries, honours 429 Retry-After."""
import threading
import time

import requests

UA = "PhotoFinderEval/0.1 (https://github.com/jdragon3001/photo-finder)"
_s = requests.Session()
_s.headers["User-Agent"] = UA
_lock = threading.Lock()
_sem = threading.Semaphore(8)  # at most 8 requests in flight


def get(url, params=None, retries=8, stream=False, timeout=90):
    for i in range(retries):
        with _sem:
            try:
                r = _s.get(url, params=params, timeout=timeout, stream=stream)
            except requests.RequestException:
                time.sleep(2 + i * 2)
                continue
        if r.status_code == 429 or r.status_code == 503:
            wait = float(r.headers.get("Retry-After", 5 + 5 * i))
            time.sleep(min(wait, 120))
            continue
        if r.status_code >= 500:
            time.sleep(2 + i * 2)
            continue
        return r
    raise RuntimeError(f"giving up on {url} {params}")


def sparql(query):
    r = get("https://query.wikidata.org/sparql", {"query": query, "format": "json"}, timeout=120)
    r.raise_for_status()
    return r.json()["results"]["bindings"]


def qid(uri):
    return uri.rsplit("/", 1)[-1]


COMMONS = "https://commons.wikimedia.org/w/api.php"
WIKIDATA = "https://www.wikidata.org/w/api.php"


def labels(ids, lang="en"):
    out = {}
    ids = list(ids)
    for i in range(0, len(ids), 50):
        r = get(WIKIDATA, {"action": "wbgetentities", "ids": "|".join(ids[i:i + 50]), "props": "labels", "languages": lang, "format": "json"})
        for k, v in r.json().get("entities", {}).items():
            out[k] = v.get("labels", {}).get(lang, {}).get("value", k)
    return out
