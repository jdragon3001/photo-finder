"""Seed-0 development / held-out split of the attempt-3 broad classes; writes it into data/v2/taxonomy.md."""
import random
from pathlib import Path
from v2_classes import BROAD

order = BROAD[:]
random.Random(0).shuffle(order)
n_dev = round(0.6 * len(order))
dev, held = sorted(order[:n_dev]), sorted(order[n_dev:])
text = f"- development ({len(dev)}): {', '.join(dev)}\n- held-out ({len(held)}): {', '.join(held)}\n- fine (always held out, C3): doric, ionic, corinthian, roman_arch, temple_front"
p = Path("data/v2/taxonomy.md")
t = p.read_text()
if "SPLIT_PLACEHOLDER" in t:
    p.write_text(t.replace("SPLIT_PLACEHOLDER", text))
print(text)
