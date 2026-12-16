"""Export a candidate's vision tower to ONNX (fp32 and fp16, fixed 224 input, dynamic batch) and check it against PyTorch.
usage: export_onnx.py <model-name>"""
import sys
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
import torch
from onnxconverter_common import float16

import embed

name = sys.argv[1]
spec = embed.SPECS[name]
embed.DEV = "cpu"
torch.set_grad_enabled(False)


class Wrap(torch.nn.Module):
    def __init__(self, fn_model):
        super().__init__()
        self.m = fn_model

    def forward(self, x):
        o = self.m(x)
        o = getattr(o, "pooler_output", None) if hasattr(o, "pooler_output") and o.pooler_output is not None else o
        return o


if spec["kind"] == "hf-dino":
    from transformers import AutoModel
    base = AutoModel.from_pretrained(spec["repo"], attn_implementation="eager").eval()

    class W(torch.nn.Module):
        def __init__(s):
            super().__init__(); s.m = base
        def forward(s, x):
            return s.m(pixel_values=x).pooler_output
    model = W()
elif spec["kind"] == "openclip":
    import open_clip
    m, _, _ = open_clip.create_model_and_transforms(spec["arch"], pretrained=spec["pretrained"])
    m.eval()

    class W(torch.nn.Module):
        def __init__(s):
            super().__init__(); s.m = m
        def forward(s, x):
            return s.m.encode_image(x)
    model = W()
elif spec["kind"] == "hf-siglip":
    from transformers import AutoModel
    m = AutoModel.from_pretrained(spec["repo"]).eval()

    class W(torch.nn.Module):
        def __init__(s):
            super().__init__(); s.m = m
        def forward(s, x):
            return s.m.get_image_features(pixel_values=x)
    model = W()
S = spec["size"]
x = torch.randn(2, 3, S, S)
out = Path("models"); out.mkdir(exist_ok=True)
f32 = out / f"{name}.fp32.onnx"
torch.onnx.export(model, x, str(f32), input_names=["pixels"], output_names=["embedding"], dynamic_axes={"pixels": {0: "batch"}, "embedding": {0: "batch"}}, opset_version=17, dynamo=False)
# merge external data if any
m32 = onnx.load(str(f32), load_external_data=True)
onnx.save(m32, str(f32), save_as_external_data=False)
import copy
half = copy.deepcopy(model).half()


class Half(torch.nn.Module):
    def __init__(s):
        super().__init__(); s.m = half
    def forward(s, x):
        return s.m(x.half()).float()


f16 = out / f"{name}.fp16.onnx"
torch.onnx.export(Half(), x, str(f16), input_names=["pixels"], output_names=["embedding"], dynamic_axes={"pixels": {0: "batch"}, "embedding": {0: "batch"}}, opset_version=17, dynamo=False)
m16 = onnx.load(str(f16), load_external_data=True)
onnx.save(m16, str(f16), save_as_external_data=False)
print("sizes MB:", f32.stat().st_size / 1e6, f16.stat().st_size / 1e6)
sess = ort.InferenceSession(str(f32), providers=["CPUExecutionProvider"])
ref = model(x).numpy()
got = sess.run(None, {"pixels": x.numpy()})[0]
cos = (ref * got).sum(1) / np.linalg.norm(ref, axis=1) / np.linalg.norm(got, axis=1)
print("fp32 onnx vs torch cosine:", cos)
