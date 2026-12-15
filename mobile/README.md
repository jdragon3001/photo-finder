# Photo Finder for phones

The same face search as [photofinder.dev](https://photofinder.dev), run on your phone. Your photos never leave it.

The apps aren't in the App Store or Google Play. On Android you can install the APK directly. On iPhone you build it yourself with Xcode.

## Android: install the APK

1. On your phone, download [photo-finder.apk](https://github.com/jdragon3001/photo-finder/releases/latest/download/photo-finder.apk).
2. Open it. Android asks you to allow installs from your browser or file app; allow it.
3. Open Photo Finder.

Needs Android 10 or newer.

## Build it yourself

You need Node 22 or newer and [uv](https://docs.astral.sh/uv/) (the model script uses it to prepare the iPhone copies of the models).

```
cd mobile
npm install
bash scripts/fetch-models.sh
```

`fetch-models.sh` downloads the two face models (about 130 MB) and ONNX Runtime for iOS. They aren't stored in the repo.

### Android

Needs Android Studio (for the Android SDK) and Java 17, with `ANDROID_HOME` pointing at the SDK (on a Mac, `export ANDROID_HOME=$HOME/Library/Android/sdk`). Plug in your phone with USB debugging on, then:

```
npx expo run:android --variant release
```

Or build the APK file to copy over yourself:

```
npx expo prebuild
cd android && ./gradlew assembleRelease
```

The APK lands in `android/app/build/outputs/apk/release/`.

### iPhone

Needs a Mac with Xcode 26.3 or newer and an iPhone on iOS 16.4 or newer. A free Apple ID is enough.

```
npx expo prebuild
open ios/PhotoFinder.xcworkspace
```

In Xcode:

1. Select the **PhotoFinder** target, open **Signing & Capabilities**, and pick your Apple ID under **Team**.
2. Change the **Bundle Identifier** to something unique, such as `com.yourname.photofinder`.
3. Plug in your iPhone, pick it at the top, and press Run.
4. The first time, on the iPhone go to **Settings → General → VPN & Device Management**, trust your Apple ID, and open the app again. iOS also asks you to turn on **Developer Mode** (Settings → Privacy & Security).

With a free Apple ID the app stops opening after 7 days; press Run in Xcode again to renew it. A paid Apple Developer account makes it last a year.
