# Nabz Scribe app (on-device)

A doctor records a dictation in the browser; everything else runs on the same device, offline:

```
microphone ─► 16 kHz WAV ─► whisper.cpp, fine-tuned base (A) ─┐
                         └► whisper.cpp, stock base  (B) ─────┼─► Nabz-Note (llama-server) ─► NabzNote lines
                                                              │                                   │
                                                              └──────── safety gate ◄─────────────┘
                                         lexicon + said in A + heard in B + negation guard ─► note on screen
```

- `pipeline.py`: the pipeline above, standard-library Python only (runs in Termux without pip).
- `server.py`: local HTTP server on 127.0.0.1:8765. No request logs; the WAV is a temp file deleted after the run.
- `static/index.html`: recording, WAV encoding at 16 kHz in the browser, the note with a status per medicine
  (`checked` or `confirm` with the reason), the do-not-give list, the two transcripts and per-stage timings.
- `config.json` (PC) / `config.phone.json` (Termux): binary and model paths.

Grounding first (`grounding.py`): anything the note writer wrote that is not heard in A or B is removed (medicines,
complaints, tests, advice, follow-up) and listed under "What Nabz heard"; repeated lines merge; a drug written out in
both transcripts, or a symptom said, that the note missed is added for the doctor to confirm (RUN_NOTES, 14 Dec).

Nothing is auto-accepted: a medicine the gate flags is shown with its reason, and a medicine said with a negation is
moved to "do not give - confirm". A complaint the transcript only ever says with a negation ("bukhar nahi") is moved
to the negatives, labelled "moved from complaints - confirm" (`complaint_guard.py`).

Config options (`config.json`): `note_input` `dual` (default: the note writer reads A and B; for nn-0.8b-dual, the
model of record) or `single` (A only, for single/clean models); `lex_grammar` (default false): constrain medicine
names to `lexicon.txt` with a GBNF grammar. Leave it off: on the dev speaker it lost 11 points of medicines and turned
a garbled "Risac" into Risperdal (RUN_NOTES).

Measured on the PC (CPU-only llama-server, 4 threads, Hadi dict_01): 5.8-6.3 s per dictation in total (both
Whisper models 3.3 s, note 2.8-3.0 s).

## On the phone (Termux)

Needs `termux_bench.sh` to have run once (it builds whisper.cpp and llama.cpp). Put the bundle files in
`Download/nabz/` (the app folder, `nabzlib.py`, `nabznote.py`, `drug_check.py`, `negation_guard.py`, `lexicon.txt`,
the two Whisper models and a Nabz-Note GGUF), then:

    bash ~/storage/downloads/nabz/start_nabz.sh

It builds `llama-server` once, loads the note writer, and opens http://127.0.0.1:8765 in the browser.

## On the PC

    llama.cpp/build/bin/llama-server -m models/nabz-note/nn-0.8b-dual-q4_0.gguf -c 2048 --port 8081 -t 4 -ngl 0
    python app/server.py

## Native Android app (not built yet)

A Kotlin app that ships whisper-cli and llama-server as arm64 executables in `jniLibs/` and shows this same page in
a WebView is the next step. It needs the Android SDK and NDK, whose licences the user has to accept
(`sdkmanager --licenses`); JDK 17 and the command-line tools are already unpacked in `D:\android`.
