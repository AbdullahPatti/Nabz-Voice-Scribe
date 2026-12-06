# Nabz Scribe for Android

The phone app: speak a dictation, get a checked note, all on the phone. It ships the same pipeline as the PC app
(`app/pipeline.py`), unchanged, so the phone gives the same notes as the evaluated system.

| part | what runs |
|---|---|
| screens | `app/src/main/assets/web/index.html`, built from `app/design/` (splash, home, dictation, note review, history, profile); fonts bundled (SIL OFL) |
| recording | `MainActivity.java`: Android `AudioRecord`, 16 kHz mono 16-bit, pause, discard, 3 min cap |
| speech | `whisper-cli` (whisper.cpp, same source as the PC) with ASR A = `models/ft-synth-full-s250/ggml-model-q8_0.bin` and ASR B = stock `ggml-base-q8_0.bin` |
| note writer | `llama-server` (llama.cpp b11912, as on the PC) kept loaded with `nn-0.8b-dual-q4_0.gguf`, 4 threads, ctx 2048 |
| pipeline + safety gate | Python 3.12 via Chaquopy: `pipeline.py`, `nabznote.py`, `drug_check.py`, `negation_guard.py`, `complaint_guard.py`, `nabzlib.py` copied in at build time (`stageNabzPython`) |

Models (661 MB) are stored uncompressed in the APK and copied into the app's private folder on first launch (the
splash shows the progress); later launches only load the note writer. The dictation WAV is deleted right after the
note is written. Notes are kept only in the app's own storage (History), never sent anywhere: the only socket is
the loopback one to the note writer on 127.0.0.1 (that is the only reason for the INTERNET permission).

What the doctor sees: every medicine the gate flags (not in the drug list, not in transcript A, or not heard by
witness B) is yellow with the reason and needs Confirm or Remove; medicines said with a negation are under "Do not
give" with Confirm; complaints moved to the negatives also need Confirm. "Approve and save" stays locked until all
of them are done. "What Nabz heard" shows both transcripts and the time of each stage on this phone.

Not in this version: Visit mode (doctor and patient together) needs speaker separation, and the note writer is
trained on dictations; the home screen says so. The transcript is not shown live while recording, because
whisper.cpp here runs on the finished recording.

## Build (Windows, this PC)

    bash android/build_native.sh          # NDK cross-build of whisper-cli and llama-server -> app/src/main/jniLibs
    cd android && ./gradlew assembleDebug # -> app/build/outputs/apk/debug/app-debug.apk (~700 MB)

Needs JDK 17 (`D:\android\jdk-17.0.21.1+2`, set JAVA_HOME), the SDK in `D:\android\sdk` with platform 35,
build-tools 35, NDK 27.3 and CMake 3.22.1. Run sdkmanager and Gradle from Git Bash: the PowerShell sandbox on this PC
resolves dl.google.com to a Fortinet block page.

Look at the screens on the PC without a phone: serve `app/src/main/assets/web/` and open `index.html#home`
(or `#live`, `#note`, `#history`, `#profile`); outside the app the page uses a sample note.

## Install on the phone

USB debugging on, then `D:\android\sdk\platform-tools\adb install -r NabzScribe-0.1.apk`, or copy the APK to the
phone and open it (allow "install unknown apps" for the file manager). First launch takes a minute to unpack.
