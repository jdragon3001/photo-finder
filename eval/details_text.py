"""SAM 3 text features for detail prompts (same tokenizer, padding and text_fp16 encoder as detect.py text()):
  uv run details_text.py "column capital" window ...   -> cache/detect/sam3_text_<slug>.f32 and sam3_mask_<slug>.i64
Each is a 32 KB constant, so a page that uses a prompt ships the constant, never the text encoder."""
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
from huggingface_hub import snapshot_download
from tokenizers import Tokenizer

OUT = Path("cache/detect")
tok = Tokenizer.from_file(str(Path(snapshot_download("danilobukvic/sam3-text-onnx", allow_patterns=["tokenizer.json"])) / "tokenizer.json"))
tok.enable_padding(length=32, pad_id=49407)
tok.enable_truncation(32)
d = Path(snapshot_download("wW-Ww/sam3-ONNX", allow_patterns=["text_fp16.onnx*"]))
sess = ort.InferenceSession(str(d / "text_fp16.onnx"), providers=["CPUExecutionProvider"])
for p in sys.argv[1:]:
    e = tok.encode(p)
    ids, mask = np.array([e.ids], np.int64), np.array([e.attention_mask], np.int64)
    f = sess.run(None, {"input_ids": ids, "attention_mask": mask})[0]
    slug = p.replace(" ", "_")
    f.astype(np.float32).tofile(OUT / f"sam3_text_{slug}.f32")
    mask.tofile(OUT / f"sam3_mask_{slug}.i64")
    print(slug, f.shape)
