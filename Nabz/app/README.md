# Nabz Scribe on a PC or in Termux

The same pipeline as the Android app, with a small web page for recording. How it works is in the [main README](../../README.md).

| file | what it does |
|---|---|
| `pipeline.py` | Whisper A and B, Nabz-Note, grounding and safety rules. Standard-library Python only. |
| `server.py` | Local web server on `127.0.0.1:8765`. Keeps no request log. The WAV is a temporary file, deleted after the run. |
| `static/index.html` | Records in the browser and shows the note, the flags, both transcripts and the time per stage. |
| `config.json`, `config.phone.json` | Paths to the programs and models, for a PC and for Termux. |

Run from the `Nabz` folder:

    llama.cpp/build/bin/llama-server -m models/nabz-note/nn-0.8b-dual-q4_0.gguf -c 2048 --port 8081 -t 4 -ngl 0
    python app/server.py

`config.json` has two options. `note_input` is `dual` (the note writer reads both transcripts, as trained) or `single`.
`lex_grammar` forces medicine names onto `lexicon.txt`. Leave it `false`: in our tests it turned Risek into Risperdal.
