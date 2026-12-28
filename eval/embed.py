"""Image embeddings per candidate model, cached per model in cache/<model>.npz (ids + float32 matrix, L2 normalised)."""
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image

CACHE = Path(__file__).parent / "cache"
CACHE.mkdir(exist_ok=True)
DEV = "mps" if torch.backends.mps.is_available() else "cpu"
CLIP_MEAN, CLIP_STD = (0.48145466, 0.4578275, 0.40821073), (0.26862954, 0.26130258, 0.27577711)
IN_MEAN, IN_STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)

# name -> (loader, size, resize mode, mean, std, licence note)
SPECS = {
    "clip-b32": dict(kind="openclip", arch="ViT-B-32", pretrained="laion2b_s34b_b79k", size=224, mode="crop", mean=CLIP_MEAN, std=CLIP_STD, licence="MIT (code and LAION weights)", shippable=True),
    "clip-b16": dict(kind="openclip", arch="ViT-B-16", pretrained="laion2b_s34b_b88k", size=224, mode="crop", mean=CLIP_MEAN, std=CLIP_STD, licence="MIT", shippable=True),
    "siglip2-b16": dict(kind="hf-siglip", repo="google/siglip2-base-patch16-224", size=224, mode="squash", mean=(0.5,) * 3, std=(0.5,) * 3, licence="Apache-2.0", shippable=True),
    "dinov2-s": dict(kind="hf-dino", repo="facebook/dinov2-small", size=224, mode="crop256", mean=IN_MEAN, std=IN_STD, licence="Apache-2.0", shippable=True),
    "dinov2-l": dict(kind="hf-dino", repo="facebook/dinov2-large", size=224, mode="crop256", mean=IN_MEAN, std=IN_STD, licence="Apache-2.0", shippable=True),
    "dinov2-b": dict(kind="hf-dino", repo="facebook/dinov2-base", size=224, mode="crop256", mean=IN_MEAN, std=IN_STD, licence="Apache-2.0", shippable=True),
    "siglip2-so400m": dict(kind="hf-siglip", repo="google/siglip2-so400m-patch14-384", size=384, mode="squash", mean=(0.5,) * 3, std=(0.5,) * 3, licence="Apache-2.0", shippable=True),
    "dinov2-b-448": dict(kind="hf-dino", repo="facebook/dinov2-base", size=448, mode="crop512", mean=IN_MEAN, std=IN_STD, licence="Apache-2.0", shippable=True),
    "dinov2-l-reg": dict(kind="hf-dino", repo="facebook/dinov2-with-registers-large", size=224, mode="crop256", mean=IN_MEAN, std=IN_STD, licence="Apache-2.0", shippable=True),
    "mobileclip2-s0": dict(kind="openclip", arch="MobileCLIP2-S0", pretrained="dfndr2b", size=256, mode="crop", mean=(0, 0, 0), std=(1, 1, 1), licence="Apple research terms (comparison only)", shippable=False),
    "pe-core-l": dict(kind="openclip-hub", repo="hf-hub:timm/PE-Core-L-14-336", size=336, mode="crop", mean=(0.5,) * 3, std=(0.5,) * 3, licence="Apache-2.0", shippable=True),
    "radio-l": dict(kind="radio", repo="nvidia/C-RADIOv3-L", size=448, mode="crop", mean=(0, 0, 0), std=(1, 1, 1), licence="NVIDIA Open Model License", shippable=True),
    "siglip2-g": dict(kind="hf-siglip", repo="google/siglip2-giant-opt-patch16-384", size=384, mode="squash", mean=(0.5,) * 3, std=(0.5,) * 3, licence="Apache-2.0", shippable=True),
    "dinov3-s": dict(kind="hf-dino", repo="facebook/dinov3-vits16-pretrain-lvd1689m", size=224, mode="crop256", mean=IN_MEAN, std=IN_STD, licence="Meta DINOv3 licence (comparison only)", shippable=False),
}


def preprocess(path, spec):
    im = Image.open(path)
    im = im.convert("RGB")
    s = spec["size"]
    mode = spec["mode"]
    if mode == "squash":
        im = im.resize((s, s), Image.BICUBIC)
    else:
        short = 256 if mode == "crop256" else 512 if mode == "crop512" else s
        w, h = im.size
        scale = short / min(w, h)
        nw, nh = max(short, round(w * scale)), max(short, round(h * scale))
        im = im.resize((nw, nh), Image.BICUBIC)
        l, t = (nw - s) // 2, (nh - s) // 2
        im = im.crop((l, t, l + s, t + s))
    a = np.asarray(im, dtype=np.float32) / 255.0
    a = (a - np.array(spec["mean"], dtype=np.float32)) / np.array(spec["std"], dtype=np.float32)
    return torch.from_numpy(a.transpose(2, 0, 1))


def load_model(name):
    spec = SPECS[name]
    k = spec["kind"]
    if k == "openclip":
        import open_clip
        if spec["arch"].startswith("MobileCLIP2"):
            m, _, _ = open_clip.create_model_and_transforms(spec["arch"], pretrained=spec["pretrained"])
        else:
            m, _, _ = open_clip.create_model_and_transforms(spec["arch"], pretrained=spec["pretrained"])
        m = m.eval().to(DEV)
        return lambda x: m.encode_image(x)
    if k == "openclip-hub":
        import open_clip
        m, _, _ = open_clip.create_model_and_transforms(spec["repo"])
        m = m.eval().to(DEV)
        return lambda x: m.encode_image(x)
    if k == "radio":
        from transformers import AutoModel
        m = AutoModel.from_pretrained(spec["repo"], trust_remote_code=True).eval().to(DEV)
        return lambda x: m(x)[0]
    if k == "hf-siglip":
        from transformers import AutoModel
        m = AutoModel.from_pretrained(spec["repo"]).eval().to(DEV)
        return lambda x: m.get_image_features(pixel_values=x)
    if k == "hf-dino":
        from transformers import AutoModel
        m = AutoModel.from_pretrained(spec["repo"]).eval().to(DEV)

        def f(x):
            o = m(pixel_values=x)
            return o.pooler_output if getattr(o, "pooler_output", None) is not None else o.last_hidden_state[:, 0]
        return f
    raise ValueError(k)


@torch.no_grad()
def embed_paths(name, paths, bs=64, workers=8):
    from concurrent.futures import ThreadPoolExecutor
    spec = SPECS[name]
    fn = load_model(name)
    out = []
    with ThreadPoolExecutor(workers) as ex:
        for i in range(0, len(paths), bs):
            batch = list(ex.map(lambda p: preprocess(p, spec), paths[i:i + bs]))
            x = torch.stack(batch).to(DEV)
            e = fn(x)
            if hasattr(e, "pooler_output"):
                e = e.pooler_output
            e = e.float()
            e = e / e.norm(dim=-1, keepdim=True)
            out.append(e.cpu().numpy())
            if (i // bs) % 20 == 0:
                print(f"  {name} {i}/{len(paths)}", file=sys.stderr, flush=True)
    return np.concatenate(out)


def embeddings(name, ids, path_of):
    """Return (len(ids), d) matrix for photo ids, computing and caching what is missing."""
    f = CACHE / f"{name}.npz"
    have = {}
    if f.exists():
        z = np.load(f, allow_pickle=False)
        have = dict(zip(z["ids"].tolist(), z["emb"]))
    miss = [i for i in ids if i not in have]
    if miss:
        emb = embed_paths(name, [path_of[i] for i in miss])
        have.update(dict(zip(miss, emb)))
        np.savez(f, ids=np.array(list(have.keys())), emb=np.stack(list(have.values())))
    return np.stack([have[i] for i in ids])
