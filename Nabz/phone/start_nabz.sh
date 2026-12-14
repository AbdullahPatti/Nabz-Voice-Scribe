#!/data/data/com.termux/files/usr/bin/bash
# Nabz Scribe on the phone: start the note writer (llama-server, kept loaded) and the local app, then open it.
# Needs termux_bench.sh to have run once (it builds whisper.cpp and llama.cpp in ~/nabz-bench).
#
#   bash ~/storage/downloads/nabz/start_nabz.sh            # Ctrl+C stops both
#   NOTE_MODEL=nabz-note-0.8b-q4_0.gguf bash ...           # another GGUF from the bundle
set -euo pipefail

B=~/storage/downloads/nabz
W=~/nabz-bench
T=${THREADS:-4}
NOTE_MODEL=${NOTE_MODEL:-nabz-note-0.8b-q4_0.gguf}

pkg install -y python >/dev/null 2>&1 || true
if [ ! -x "$W/llama.cpp/build/bin/llama-server" ]; then
  echo "Building llama-server (once, a few minutes)..."
  cmake --build "$W/llama.cpp/build" -j"$T" --target llama-server
fi
[ -f "$B/$NOTE_MODEL" ] || { echo "Missing $B/$NOTE_MODEL"; exit 1; }

# The app code runs from Termux's home: shared storage cannot hold executable bits and is slow for Python.
APP=~/nabz-app
rm -rf "$APP" && mkdir -p "$APP/app/static"
cp "$B"/app/*.py "$APP/app/" && cp "$B/app/static/index.html" "$APP/app/static/"
cp "$B/app/config.phone.json" "$APP/app/config.json"
cp "$B"/nabzlib.py "$B"/nabznote.py "$B"/complaint_guard.py "$B"/drug_check.py "$B"/negation_guard.py "$B"/grounding.py "$B"/lexicon.txt "$APP/"
ln -sf "$B/ggml-ft-s250-q8_0.bin" "$APP/ggml-ft-s250-q8_0.bin"
ln -sf "$B/ggml-base-q8_0.bin" "$APP/ggml-base-q8_0.bin"

"$W/llama.cpp/build/bin/llama-server" -m "$B/$NOTE_MODEL" -t "$T" -c 2048 --port 8081 --host 127.0.0.1 \
  > "$APP/llama.log" 2>&1 &
LLAMA=$!
trap 'kill $LLAMA 2>/dev/null' EXIT
until curl -s http://127.0.0.1:8081/health | grep -q ok; do sleep 1; done
echo "Note writer loaded: $NOTE_MODEL"
termux-open-url http://127.0.0.1:8765 2>/dev/null || echo "Open http://127.0.0.1:8765 in Chrome"
python "$APP/app/server.py"
