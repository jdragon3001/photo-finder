"""The page's graph cut (cut() in web/buildings/detect-worker.js) against the same cut made with the onnx library, on the SAM 3 files the
page loads: the SAM 3 vision graph cut to features_72, the detector cut to pred_logits, pred_boxes and presence_logits.
  uv run pass2_cut.py
Writes cache/prune/{vision_f72,detector_boxes}.onnx (Python) and *_js.onnx (the page's function run in node) and checks that both have
the same nodes, inputs, outputs, initializers and opsets. The browser check that the cut graphs give bit-identical
outputs is detect_web/p2prune.html (node pass2_prof.mjs <folder> p2prune.html).
"""
import glob
import os
import re
import subprocess

import onnx

SNAP = glob.glob(os.path.expanduser("~/.cache/huggingface/hub/models--wW-Ww--sam3-ONNX/snapshots/*/"))[0]
CUTS = {"vision_f72": ("vision_fp16.onnx", ["features_72"]), "detector_boxes": ("detector.onnx", ["pred_logits", "pred_boxes", "presence_logits"])}
os.makedirs("cache/prune", exist_ok=True)


def py_cut(src, keep):
    m = onnx.load(src, load_external_data=False)
    g = m.graph
    maker = {o: n for n in g.node for o in n.output}
    need, todo = set(), list(keep)
    while todo:
        n = maker.get(todo.pop())
        if n is not None and id(n) not in need:
            need.add(id(n))
            todo.extend(n.input)
    nodes = [n for n in g.node if id(n) in need]
    used = {i for n in nodes for i in n.input}
    outs = [o for o in g.output if o.name in keep]
    ins = [i for i in g.input if i.name in used]
    del g.node[:], g.output[:], g.input[:]
    g.node.extend(nodes), g.output.extend(outs), g.input.extend(ins)
    return m


src = open("../web/buildings/detect-worker.js").read()
fn = re.search(r"^function cut\(model, keep\) \{.*?^\}", src, re.S | re.M).group(0)
ok = True
for name, (file, keep) in CUTS.items():
    m = py_cut(SNAP + file, keep)
    onnx.save(m, f"cache/prune/{name}.onnx")
    js = f"cache/prune/{name}_js.onnx"
    subprocess.run(["node", "-e", fn + f"\nconst fs = require('fs'); fs.writeFileSync({js!r}, cut(new Uint8Array(fs.readFileSync({SNAP + file!r})), {keep!r}));"], check=True)
    j = onnx.load(js, load_external_data=False)
    same = (
        [n.SerializeToString() for n in j.graph.node] == [n.SerializeToString() for n in m.graph.node]
        and [i.SerializeToString() for i in j.graph.input] == [i.SerializeToString() for i in m.graph.input]
        and [o.SerializeToString() for o in j.graph.output] == [o.SerializeToString() for o in m.graph.output]
        and [i.SerializeToString() for i in j.graph.initializer] == [i.SerializeToString() for i in m.graph.initializer]
        and list(j.opset_import) == list(m.opset_import)
    )
    whole = onnx.load(SNAP + file, load_external_data=False)
    print(f"{name}: nodes {len(whole.graph.node)} -> {len(j.graph.node)}, inputs {[i.name for i in j.graph.input]}, outputs {[o.name for o in j.graph.output]}; "
          f"page cut == onnx cut: {same}")
    ok &= same
print("PASS" if ok else "FAIL")
raise SystemExit(0 if ok else 1)
