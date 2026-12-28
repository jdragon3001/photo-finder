"""Step 9: results/index.html. Per-style tables, example and top-20 grids (wrong ones outlined red), feedback, label error rate, model choice, film."""
import glob, html, json, re
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import run
from common import *

R = Path(run.RES); G = R / "grids"; G.mkdir(exist_ok=True)
model, method = (R / "winner.txt").read_text().strip().split(":")
M = run.manifest(); E = run.emb(model)
C = {"right": "#1a9850", "wrong": "#d73027", "lenient": "#f4a300", "interior": "#d73027", "everyday": "#d73027"}
COL = {1: "#1a9850", 2: "#f4a300"}

def sheet(o, t, shape):
    pool = np.array(t["pool"]); lab = np.array(t["labels"]); ex = t[shape]["examples"]
    top = run.rank_to_order(run.scores_for(method, E[np.array(ex)], E[pool]))[:20]
    S = 160
    im = Image.new("RGB", (5 * (S + 4), 5 * (S + 4) + 8), "white"); d = ImageDraw.Draw(im)
    for k, i in enumerate(ex):
        im.paste(Image.open(M[i]["path"]).convert("RGB").resize((S, S)), (k * (S + 4), 2)); d.rectangle([k * (S + 4), 2, k * (S + 4) + S - 1, S + 1], outline="#2166ac", width=4)
    for k, j in enumerate(top):
        x, y = (k % 5) * (S + 4), (k // 5 + 1) * (S + 4) + 8
        im.paste(Image.open(M[pool[j]]["path"]).convert("RGB").resize((S, S)), (x, y))
        d.rectangle([x, y, x + S - 1, y + S - 1], outline=COL.get(int(lab[j]), "#d73027"), width=5)
    p = G / f"{slug(o['style'])}_{shape}.jpg"; im.save(p, quality=80); return p.name, int((lab[top] == 1).sum())

def table(name):
    d = json.load(open(R / f"{name}.json"))["results"]; rows = []
    for st, v in sorted(d.items()):
        cells = []
        for s in "ABC":
            a, l = v["shapes"][s]["p20"], v["shapes"][s]["p20_len"]
            cells.append(f"<td class='{'ok' if a['mean'] >= .9 else 'miss'}'>{a['mean']:.2f} <small>({a['lo']:.2f}-{a['hi']:.2f})</small></td><td>{l['mean']:.2f}</td>")
        rows.append(f"<tr><td>{html.escape(st)}</td>{''.join(cells)}</tr>")
    return "<table><tr><th rowspan=2>style</th><th colspan=2>A: 4 photos, 1 building</th><th colspan=2>B: 2+2</th><th colspan=2>C: 4 buildings</th></tr><tr>" + "<th>strict (95%)</th><th>lenient</th>" * 3 + "</tr>" + "".join(rows) + "</table>"

def grids(split):
    out = []
    for f in sorted(glob.glob(f"{run.DATA}/splits/{split}/*.json.gz")):
        o = load_trials(f)
        if o.get("thin"): continue
        t = o["trials"][0]
        out.append(f"<h4>{html.escape(o['style'])} (trial 0)</h4><div class=g>" + "".join(
            f"<figure><img src='grids/{n}' loading=lazy><figcaption>shape {s}: {r}/20 right</figcaption></figure>" for s in "ABC" for n, r in [sheet(o, t, s)]) + "</div>")
    return "\n".join(out)

fb = (R / "feedback.md").read_text()
labels = (R / "labels.md").read_text()
sel = (R / "model-selection.md").read_text()
def pre(x): return "<pre>" + html.escape(x) + "</pre>"
logs = sorted((R / "logs").glob("C*.log"))
def opt(name, cut=6000): return pre((R / name).read_text()[:cut]) if (R / name).exists() else ""
extras = "".join(f"<h4>{l.stem}</h4>" + pre(l.read_text()) for l in sorted((R / "logs").glob("extra_*.log")))
LEGEND = ("Strict = two independent Opus readers both gave the photo this class with high confidence (or two agreed and a third confirmed); photos they disputed are in no pool. Lenient also counts other outside photos of a building that has photos of the class."
          if run.V2 else "Strict = the target style is among the building's Wikidata styles; lenient also counts Wikidata parent and child styles.")
page = f"""<!doctype html><meta charset=utf-8><title>Building style finder results</title>
<style>body{{font:14px system-ui;max-width:1200px;margin:2em auto;padding:0 1em}}table{{border-collapse:collapse;margin:1em 0}}td,th{{border:1px solid #ccc;padding:3px 7px;text-align:right}}td:first-child{{text-align:left}}.ok{{background:#d9f0d3}}.miss{{background:#fde0dd}}pre{{background:#f6f6f6;padding:8px;overflow:auto;font-size:12px}}.g{{display:flex;gap:8px;flex-wrap:wrap}}figure{{margin:0}}img{{width:380px}}small{{color:#666}}</style>
<h1>Building style finder: results</h1>
<p>Shipped model: <b>{model}</b>, method <b>{method}</b>. 4 example photos, 3,000-photo pool, 50 trials per style per shape. {LEGEND} Green cell = at least 0.90. Grids: blue = example photos, green = right, amber = lenient-only, red = wrong.</p>
{opt('summary.md')}
<h2>Held-out styles (C2)</h2>{table('heldout_try1' if run.V2 else 'heldout')}
<h2>Fine classes (C3)</h2>{table('fine_try1' if run.V2 else 'fine')}
{"<h2>The 448-px model the owner turned down (held-out, then fine)</h2>" + table('heldout') + table('fine') if run.V2 else ""}
<h2>Feedback (C4)</h2>{pre(fb)}
<h2>Label error rate</h2>{pre(labels)}
<h2>Model choice</h2>{pre(sel)}
<h2>Stress tests (reported only, never used to choose)</h2><p>detail = close-up crops as examples; family = one search for a union of related classes; monumai = examples from a separate public dataset (MonuMAI, Spain) against our pool.</p>{extras}
<h2>Earlier tries</h2>{opt('heldout_try1.md', 2500)}{opt('fine_try1.md', 2500)}{opt('more-examples.md')}{opt('oracle-probe.md')}{opt('heldout_attempt1.md', 3000)}
<h2>Browser run (C6 film and pictures)</h2><video src="film/c6-film.webm" controls width=640></video><p><img src="film/after-search.png" width=500> <img src="film/after-feedback.png" width=500></p>
<h2>Held-out grids</h2>{grids('heldout')}
<h2>Fine-class grids</h2>{grids('fine')}
<h2>Check logs</h2>{''.join(f'<h4>{l.name}</h4>' + pre(l.read_text()[-2500:]) for l in logs)}
"""
(R / "index.html").write_text(page)
print("wrote", R / "index.html")
