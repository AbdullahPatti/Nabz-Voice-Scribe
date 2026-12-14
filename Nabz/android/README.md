# Nabz Scribe for Android

| part | what runs |
|---|---|
| Screens | `app/src/main/assets/web/index.html` in a WebView. Fonts are bundled (SIL OFL). |
| Recording | `MainActivity.java`, Android `AudioRecord`, 16 kHz mono, pause and discard, 3 minute limit |
| Speech | `whisper-cli` from whisper.cpp, run twice: our fine-tuned model, then the original as witness |
| Note writer | `llama-server` from llama.cpp, kept loaded, 4 threads, context 2048 |
| Pipeline and rules | Python 3.12 through Chaquopy. Gradle copies the same `.py` files the PC app uses (`stageNabzPython`). |

The models (about 665 MB) are not inside the APK, because a 700 MB APK stalled the phone's installer. On first launch the app asks
for the three model files, checks their size and copies them into its private storage.

The app asks for the INTERNET permission only to reach its own note writer on `127.0.0.1`. `network_security_config.xml` limits it.

## Install

See [Install the app](../../README.md#install-the-app) in the main README.

## Build

You need JDK 17, the Android SDK (platform 35, build-tools 35), NDK 27.3 and CMake 3.22.1. Put your SDK path in `android/local.properties`.
Put the three model files in place first (see [Run it on a PC](../../README.md#run-it-on-a-pc)), because the build records their sizes.

    bash android/build_native.sh             # whisper.cpp and llama.cpp for arm64, into app/src/main/jniLibs
    cd android && ./gradlew assembleDebug    # app/build/outputs/apk/debug/app-debug.apk, about 20 MB
    ./gradlew modelsForPhone                 # the three model files with the names the app expects

## Look at the screens without a phone

Serve `app/src/main/assets/web/` and open `index.html#home` (or `#live`, `#note`, `#history`, `#profile`). It shows a sample note.
