# Photo Finder

Find every photo you're in.

I came back from a wedding in India with 5,000 photos and wanted the ones with me in them to share with family, so I built this. Give it a few pictures of your face, point it at a folder, and it pulls out every photo you show up in, even when you're way in the background.

**Try it:** [photofinder.dev](https://photofinder.dev)

**On your phone:** [download the Android APK](https://github.com/jdragon3001/photo-finder/releases/latest/download/photo-finder.apk), or build the Android and iPhone apps yourself from [`mobile/`](mobile/README.md).

## How it works

1. Add 5 to 10 photos of yourself (drop them in or paste a snip).
2. Choose the folder of photos you want to search.
3. It finds every face in every photo in that folder and turns each one into a face fingerprint: a list of numbers that comes out nearly the same every time it sees the same person.
4. Faces whose fingerprint is close to yours count as matches. A slider lets you go looser or stricter to match with more confidence.

You can favorite the best ones and save copies into any folder. Favorites go into a `Favorites` folder inside it.

## Your photos stay on your computer

Everything runs in your browser tab, on your own graphics chip. There's no server doing the work, no account, and nothing gets uploaded. The only things downloaded are the page itself and the face models (about 130 MB, once, then cached).

## What it uses

- **Face detection:** RetinaFace ResNet-34 ([yakhyo/retinaface-pytorch](https://github.com/yakhyo/retinaface-pytorch), MIT)
- **Face recognition:** IR-50 from [Tencent TFace](https://github.com/Tencent/TFace) (Apache 2.0)
- **Running the models:** [ONNX Runtime Web](https://onnxruntime.ai) on WebGPU
- **Model hosting:** [Hugging Face](https://huggingface.co/hubber3001/find-me-face-models)
- **Site hosting:** Vercel
- **Icons:** [Lucide](https://lucide.dev)

No framework, no build step. It's plain HTML and JavaScript in `web/`.

Works best in Chrome or Edge. Safari and Firefox can scan but can't save copies into a folder.

## Clone & Run it Yourself

```
cd web
python3 -m http.server 8000
```

Then open http://localhost:8000.

For the phone apps, see [mobile/README.md](mobile/README.md).

There's also an older desktop version (`app.py`) that uses InsightFace in Python. Run it with `uv run app.py`. Note that InsightFace's models are for non-commercial research use only, so the MIT license below does not cover commercial use of that desktop path.

## License

The code is [MIT](LICENSE) licensed. The face models are separate works: RetinaFace (MIT) and TFace IR-50 (Apache 2.0), hosted on Hugging Face and not stored in this repository.
