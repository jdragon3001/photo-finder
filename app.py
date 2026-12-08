"""Find every photo you're in. Run `uv run app.py`; it opens in your browser."""

import io
import json
import pickle
import shutil
import subprocess
import sys
import threading
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
from insightface.app import FaceAnalysis
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()  # iPhone photos

HERE = Path(__file__).parent
ME = HERE / "me"
CACHE = HERE / "faces.pkl"
SETTINGS = HERE / "settings.json"
EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic"}
MAX_SIDE = 2048
BATCH = 200

ME.mkdir(exist_ok=True)
# CoreML runs the models on the Mac's GPU/Neural Engine: ~3x faster than CPU.
model = FaceAnalysis(name="buffalo_l", allowed_modules=["detection", "recognition"],
                     providers=["CoreMLExecutionProvider", "CPUExecutionProvider"])
model.prepare(ctx_id=0, det_size=(1024, 1024))  # large enough for small faces in group shots
model_lock = threading.Lock()

cache = pickle.loads(CACHE.read_bytes()) if CACHE.exists() else {}
refs = {}  # reference file name -> embedding of the biggest face in it
settings = json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {
    "folder": str((HERE / "../../India Wedding").resolve()), "threshold": 0.4}
settings.setdefault("favorites", [])
status = {"scanning": False, "done": 0, "total": 0}


def load(path, side=MAX_SIDE):
    try:
        img = Image.open(path)
        img.draft("RGB", (side, side))  # decode JPEGs at reduced size: much faster
        img = ImageOps.exif_transpose(img).convert("RGB")
    except OSError as e:
        print(f"skip unreadable {path}: {e}", file=sys.stderr)
        return None
    img.thumbnail((side, side))
    return img


def detect(img):
    if img is None:
        return []
    with model_lock:
        return model.get(np.asarray(img)[:, :, ::-1])  # insightface wants BGR


def images(folder):
    return sorted(p for p in Path(folder).rglob("*") if p.suffix.lower() in EXTS)


def add_ref(path):
    """A photo of you: the biggest face is you. A found group photo: the face most like you is you."""
    img = load(path)
    faces = detect(img)
    if not faces and img is not None:  # a tight snip of a face: the detector needs some margin around it
        w, h = img.size
        faces = detect(ImageOps.expand(img, border=max(w, h) // 2, fill=(128, 128, 128)))
    if not faces:
        return False
    if refs:
        known = np.stack(list(refs.values()))
        you = max(faces, key=lambda f: (known @ f.normed_embedding).max())
    else:
        you = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
    refs[path.name] = you.normed_embedding
    return True


def scan(folder):
    todo = [p for p in images(folder) if str(p) not in cache]
    status.update(scanning=True, done=0, total=len(todo))
    try:
        with ThreadPoolExecutor(4) as pool:  # decode upcoming photos while the current one is analysed
            for start in range(0, len(todo), BATCH):  # batches cap how many decoded photos sit in memory
                batch = todo[start:start + BATCH]
                for p, img in zip(batch, pool.map(load, batch)):
                    cache[str(p)] = [f.normed_embedding.astype(np.float16) for f in detect(img)]
                    status["done"] += 1
                CACHE.write_bytes(pickle.dumps(cache))
    finally:
        status["scanning"] = False


def results():
    """Every scanned photo in the folder with its best match score, best first."""
    folder = Path(settings["folder"])
    if not refs:
        return []
    r = np.stack(list(refs.values()))
    out = [{"path": p, "score": round(float((np.stack(f).astype(np.float32) @ r.T).max()), 3)}
           for p, f in list(cache.items()) if f and Path(p).is_relative_to(folder)]
    return sorted(out, key=lambda x: -x["score"])


def save():
    SETTINGS.write_text(json.dumps(settings))


def choose_folder(prompt, start=None):
    script = f'POSIX path of (choose folder with prompt "{prompt}"'
    if start and Path(start).is_dir():
        script += f' default location (POSIX file {json.dumps(start)})'
    r = subprocess.run(["osascript", "-e", script + ")"], capture_output=True, text=True)
    return r.stdout.strip() or None


def copy_new(paths, dest):
    """Copy only photos not already in dest, so exporting again just adds what's new."""
    dest.mkdir(exist_ok=True)
    new = [p for p in paths if not (dest / Path(p).name).exists()]
    for p in new:
        shutil.copy2(p, dest / Path(p).name)
    return len(new)


def known_photo(path):
    """Only serve files this app scanned or was given, never arbitrary paths."""
    p = Path(path)
    return path in cache or (p.parent == ME and p.exists())


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, ctype="application/json", code=200):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/":
            self.send((HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif url.path == "/api/status":
            self.send(status)
        elif url.path == "/api/state":
            self.send({**settings, **status, "refs": [str(ME / n) for n in sorted(refs)],
                       "photos": results()})
        elif url.path == "/img" and known_photo(q.get("path", "")):
            img = load(q["path"], int(q.get("size", 480)))
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=85)
            self.send(buf.getvalue(), "image/jpeg")
        else:
            self.send({"error": "not found"}, code=404)

    def do_POST(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/api/folder":
            if folder := choose_folder("Choose the folder of photos to search"):
                settings["folder"] = folder
                save()
            self.send(settings)
        elif url.path == "/api/scan":
            if not status["scanning"]:
                threading.Thread(target=scan, args=(settings["folder"],), daemon=True).start()
            self.send(status)
        elif url.path == "/api/threshold":
            settings["threshold"] = float(q["value"])
            save()
            self.send(settings)
        elif url.path == "/api/ref":  # upload a photo of you
            name = Path(q["name"]).name
            dest = ME / name
            dest.write_bytes(self.rfile.read(int(self.headers["Content-Length"])))
            ok = add_ref(dest)
            if not ok:
                dest.unlink()
            self.send({"ok": ok, "name": name})
        elif url.path == "/api/ref/from" and q.get("path") in cache:  # use a found photo as a reference
            src = Path(q["path"])
            dest = ME / src.name
            shutil.copy2(src, dest)
            self.send({"ok": add_ref(dest)})
        elif url.path == "/api/ref/remove":
            name = Path(q["name"]).name
            refs.pop(name, None)
            (ME / name).unlink(missing_ok=True)
            self.send({"ok": True})
        elif url.path == "/api/reveal" and q.get("path") in cache:
            subprocess.run(["open", "-R", q["path"]])
            self.send({"ok": True})
        elif url.path == "/api/favorite" and q.get("path") in cache:
            favs = settings["favorites"]
            favs.remove(q["path"]) if q["path"] in favs else favs.append(q["path"])
            save()
            self.send({"favorite": q["path"] in favs})
        elif url.path == "/api/export":
            dest = choose_folder("Choose where to copy the photos you're in", settings.get("export"))
            if not dest:
                return self.send({"cancelled": True})
            settings["export"] = dest
            save()
            matches = [p["path"] for p in results() if p["score"] >= settings["threshold"]]
            added = copy_new(matches, Path(dest))
            favs = copy_new(settings["favorites"], Path(dest) / "Favorites") if settings["favorites"] else 0
            subprocess.run(["open", dest])
            self.send({"added": added, "favorites": favs})
        else:
            self.send({"error": "not found"}, code=404)


if __name__ == "__main__":
    for p in images(ME):
        add_ref(p)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)  # 0: any free port
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"Find me is open at {url}", flush=True)
    webbrowser.open(url)
    server.serve_forever()
