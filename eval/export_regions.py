"""Export dinov2-b at 448 px with the 15 regional descriptors of v3_regions.py computed inside the graph (CLS, patch mean, 2x2
and 3x3 grid means, each L2-normalised) -> models/dinov2-b-448-reg.fp32.onnx, then check it against PyTorch.
usage: export_regions.py   (then: uv run weights_fp16.py dinov2-b-448-reg)"""
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
import torch
from transformers import AutoModel

torch.set_grad_enabled(False)
base = AutoModel.from_pretrained("facebook/dinov2-base", attn_implementation="eager").eval()
N = 32  # 448 / 14


class W(torch.nn.Module):
    def __init__(s):
        super().__init__()
        s.m = base

    def forward(s, x):
        h = s.m(pixel_values=x).last_hidden_state
        cls, tok = h[:, 0], h[:, 1:]
        t = tok.reshape(tok.shape[0], N, N, -1)
        out = [cls, tok.mean(1)]
        for g in (2, 3):
            for i in range(g):
                for j in range(g):
                    out.append(t[:, i * N // g:(i + 1) * N // g, j * N // g:(j + 1) * N // g].mean((1, 2)))
        v = torch.stack(out, 1)
        return v / v.norm(dim=-1, keepdim=True)


model = W()
x = torch.randn(2, 3, 448, 448)
Path("models").mkdir(exist_ok=True)
f = "models/dinov2-b-448-reg.fp32.onnx"
torch.onnx.export(model, x, f, input_names=["pixels"], output_names=["regions"], dynamic_axes={"pixels": {0: "batch"}, "regions": {0: "batch"}}, opset_version=17, dynamo=False)
m = onnx.load(f, load_external_data=True)
onnx.save(m, f, save_as_external_data=False)
ref = model(x).numpy()
got = ort.InferenceSession(f, providers=["CPUExecutionProvider"]).run(None, {"pixels": x.numpy()})[0]
print("shape", got.shape, "min cosine vs torch", float((ref * got).sum(-1).min()))
