# Measure Nabz on an Android phone (Termux)

These scripts measure speed and peak memory on the phone's CPU. Results from a Pixel 8 Pro are in `results/phone/`.
Results from cheaper phones are very welcome.

1. Make a folder `nabz` in the phone's Download folder. Put in `termux_bench.sh`, `ggml-ft-s250-q8_0.bin` (a renamed copy of
   `models/ft-synth-full-s250/ggml-model-q8_0.bin`), `Qwen_Qwen3.5-4B-IQ3_M.gguf` (the note writer it measures), and a `clips/` folder with a few 16 kHz WAV files of your own voice.
2. Install Termux from F-Droid. The Play Store version is outdated.
3. In Termux:

       termux-setup-storage
       pkg upgrade -y
       bash ~/storage/downloads/nabz/termux_bench.sh

   Compiling takes 15 to 30 minutes the first time. Keep the phone plugged in and the screen on.
4. Read `Download/nabz/nabz-phone-results.txt`. It holds timings, memory and the phone model, and no transcripts.

`termux_bench_llm.sh` measures only the note writer, for every GGUF you name. `start_nabz.sh` runs the whole app in Termux and opens
it in the browser. It also needs `app/`, the `.py` files it copies, `lexicon.txt`, and the note writer named `nabz-note-0.8b-q4_0.gguf`.
