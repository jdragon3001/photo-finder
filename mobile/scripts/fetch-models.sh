#!/usr/bin/env bash
# Downloads the two face models (the same ones photofinder.dev uses) and ONNX Runtime for iOS.
# iOS gets fixed-size copies so Core ML compiles them once; Android uses them as they are.
set -euo pipefail
cd "$(dirname "$0")/../modules/face-scanner"
HF=https://huggingface.co/hubber3001/find-me-face-models/resolve/98931f7c46fdf29ef90abe22e627620cc1e30340
DET=retinaface_r34.fp16.onnx REC=tface_ir50.fp16.onnx
ANDROID=android/src/main/assets IOS=ios/models
mkdir -p "$ANDROID" "$IOS"
for m in $DET $REC; do
  [ -s "$ANDROID/$m" ] || curl -fsSL --retry 3 -o "$ANDROID/$m" "$HF/$m"
done
fix() { uv run --quiet --with onnx --with onnxruntime python -m onnxruntime.tools.make_dynamic_shape_fixed --input_name input --input_shape "$1" "$2" "$3"; }
[ -s "$IOS/det1024.onnx" ] || fix 1,3,1024,1024 "$ANDROID/$DET" "$IOS/det1024.onnx"
[ -s "$IOS/rec1.onnx" ] || fix 1,3,112,112 "$ANDROID/$REC" "$IOS/rec1.onnx"
shasum -a 256 "$ANDROID"/*.onnx "$IOS"/*.onnx

# ONNX Runtime for iOS. Its usual CocoaPods host has been down since Nov 2026, so take the
# same framework from Microsoft's official NuGet package, checked against a pinned hash.
ORT=1.32.0 ORT_SHA=a9150bc2992cbbb6722070da9910e1ffa989a8bfc67bdd5bb8e745ca755641db
if [ ! -d ios/vendor/onnxruntime.xcframework ]; then
  tmp=$(mktemp -d)
  curl -fsSL --retry 3 -o "$tmp/ort.nupkg" "https://api.nuget.org/v3-flatcontainer/microsoft.ml.onnxruntime/$ORT/microsoft.ml.onnxruntime.$ORT.nupkg"
  echo "$ORT_SHA  $tmp/ort.nupkg" | shasum -a 256 -c -
  unzip -q "$tmp/ort.nupkg" 'runtimes/ios/native/onnxruntime.xcframework.zip' -d "$tmp"
  mkdir -p ios/vendor
  unzip -q "$tmp/runtimes/ios/native/onnxruntime.xcframework.zip" -d ios/vendor
  rm -rf "$tmp"
fi
