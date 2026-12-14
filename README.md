# Nabz Scribe (نبض)

**A doctor speaks in Urdu, with English medicine names. The phone writes the clinic note. Nothing leaves the phone.**

[![Watch the 3 minute demo](Nabz/docs/video-cover.jpg)](Nabz/docs/nabz-demo.mp4)

[Watch the demo](Nabz/docs/nabz-demo.mp4) · [Get the app and models (Google Drive)](https://drive.google.com/drive/folders/12GwmMlt2ql3UaqE5-U5LiuWrni1GyjGQ) · [Contribute](#contribute)

> [!WARNING]
> Nabz is research software. It still misses about half of the medicines in a dictation. **Do not use it to treat real patients.**

## Contents

[What we achieved](#what-we-achieved) · [Why](#why-we-built-it) · [Install the app](#install-the-app) · [Usage tips](#usage-tips) · [How it works](#how-it-works) · [Training data](#the-synthetic-urdu-data) · [Training](#how-the-models-were-trained) · [Testing](#how-we-tested) · [Results](#results) · [What we learnt](#what-we-learnt) · [Known problems](#known-problems) · [Run it on a PC](#run-it-on-a-pc) · [Retrain it](#retrain-it) · [Files](#what-is-in-this-repository) · [Contribute](#contribute) · [License](#license)

## What we achieved

Each line says what we achieved, how it was measured, and what we did to get there.

- **Raised the medicines that reach the note from 10% to 50%**, measured on 26 dictations from two speakers the models had never heard, by fine-tuning Whisper base on 28.6 hours of synthetic Urdu dictation.
- **Cut the estimated time to write a note from 58 to 4.4 seconds** (9 in 10 notes are faster), calculated from speeds measured on a Pixel 8 Pro, by training a 0.8B model to write short coded lines instead of JSON. It found 50% of medicines against 42% for the stock 4B model, which on 26 clips is a tie.
- **Left no wrong medicine unflagged in the 26 test notes**, as measured against the answer key, by letting a second, untouched Whisper model act as a witness.
- **Cut the wrong medicines shown to the doctor from 24 to 3** on the same 26 notes, by removing every item that neither speech model heard. We looked at these clips while writing that rule, so expect less on new voices.
- **Shrank the app from about 700 MB to 20 MB**, as measured by APK size, by importing the models on first launch. The large APK had stalled the phone's installer.

## Why we built it

Doctors in busy public clinics in Pakistan can see around 100 patients a day ([APP, December 2024](#sources)). The written note is the first thing to go. Ordinary speech tools do not fit this setting, for four reasons:

1. **Mixed language.** Doctors speak Urdu with English medicine names in the same sentence.
2. **Medicine names.** Stock Whisper writes "Panadol" in garbled Urdu script, and a language model cannot repair it.
3. **"Nahi" comes late.** *Bukhar nahi hai* means "no fever". Lose the one word *nahi* and the note says the patient has a fever.
4. **Privacy and connection.** Patient audio should stay in the room, and clinics may not have reliable internet.

So Nabz runs on the phone itself, and it shows the doctor what it is unsure about.

![Nabz screens: start, home, dictation, and a note with one medicine to check](Nabz/docs/screens.png)

## Install the app

You need an Android phone (Android 8 or newer, 64-bit ARM) and about 1.5 GB of free space while installing. We have only run it on a Pixel 8 Pro.

1. Open the [Google Drive folder](https://drive.google.com/drive/folders/12GwmMlt2ql3UaqE5-U5LiuWrni1GyjGQ) and download the newest `NabzScribe-*.apk` and these three files:

   | file | size | what it is |
   |---|---|---|
   | `nabz-asr-primary.bin` | 82 MB | Listener A, our fine-tuned Whisper base |
   | `nabz-asr-witness.bin` | 82 MB | Listener B, the original Whisper base |
   | `nabz-note-writer.gguf` | 501 MB | Nabz-Note, our fine-tuned Qwen3.5 0.8B |

2. Open the APK and allow the install. Android warns about apps from outside the Play Store. That is expected here.
3. Open Nabz Scribe and tap **Choose the 3 model files**. Hold one file, then tap the other two.
4. Wait for the copy to finish, tap **Get started** and allow the microphone. You can now delete the three downloads.

To update, install the newer APK over the old one. The models stay.

## Usage tips

- **Speak in this order:** patient and age, complaints and how long, what is absent, findings, medicines with dose, what not to give, follow-up.
- **Pause between sentences.** "Pet dard aur dast. *(pause)* Bukhar nahi." Without the pause, it is hard to tell which symptom *nahi* belongs to.
- **Keep it short.** 15 to 40 seconds works best. Our test clips were 12 to 38 seconds.
- **Say the medicine, then the number:** "Augmentin 625, ek goli din mein do baar, paanch din."
- **Say "nahi" right after the medicine** you do not want: "Brufen nahi deni."
- **Check every line.** Yellow means Nabz is unsure, but a line without yellow can still be wrong, and a medicine can be missing.
- **Open "What Nabz heard"** at the bottom of a note when something looks odd. It shows both transcripts, what was removed, and the time of each step.
- **Keep the app open** while the note is written.

A good test dictation:

> Mareez mard, 28 saal. Paanch din se bukhar, aur sar dard. Ulti nahi hai. Azomax 500, rozana ek goli, saat din. Panadol, do goli din mein teen baar. Brufen nahi deni. Teen din baad dobara aayein.

## How it works

```mermaid
flowchart TD
    M[Microphone, 16 kHz] --> A[Listener A<br/>Whisper base, fine-tuned<br/>writes Roman Urdu]
    M --> B[Listener B, the witness<br/>original Whisper base<br/>writes Urdu script]
    A --> N[Nabz-Note 0.8B<br/>reads both transcripts<br/>writes short coded lines]
    B --> N
    N --> G[Grounding<br/>remove what nobody heard<br/>merge repeats, add what was missed]
    A --> G
    B --> G
    G --> S[Safety rules<br/>drug list, witness, nahi]
    S --> D[Doctor confirms yellow items]
    D --> H[(Saved on the phone)]
```

### Step by step, with a real example

This is the output for the test dictation above, spoken by the synthetic voice you hear in the video.

**1. Two listeners.** Both hear the same recording.

```
A: Mareez mard, 28 saal. 5 din se bukhar aur sar dard ulti nahi hai. Azomax 500 rozana, ek goli 7 din.
   Panadol do goli din mein teen baar. Brufen nahi deni. 3 din baad dobara aayein.

B: مریز مد اکے سال پنش دن سے بکھر اور سدر دورتے نہیں ہے۔ ازومہ پنسو روزنے ایک گلستہ دن پنا دول۔ دو گلی دن
   مین دین بر برافرین نہیں دین دین باد دو برا آین۔
```

A is easy to read but sometimes invents a medicine. B is messy but never saw our training data, so it does not make the same mistakes.

**2. Nabz-Note** reads both and writes one fact per line. This needs about 72 tokens per note. The same note as indented JSON needs about 302, and on a phone nearly all the time goes into writing tokens.

```
P male 28
C fever|5 days
C headache|-
N vomiting
M Azomax|500|1 tablet|daily|7 days|-
M Panadol|-|2 tablets|three times daily|-|-
X Brufen
U after 3 days
```

| letter | meaning | letter | meaning |
|---|---|---|---|
| `P` | patient: sex, age | `M` | medicine: name, strength, dose, how often, how long, instructions |
| `C` | complaint and duration | `X` | medicine not to give |
| `N` | something the patient does not have | `I` | test ordered |
| `F` | finding | `D` | advice |
| `A` | allergy | `U` | follow-up |

**3. Grounding** ([`grounding.py`](Nabz/grounding.py)) uses plain rules and no AI. Anything neither listener heard is removed and listed under "What Nabz heard". Repeated lines are merged. A medicine written in both transcripts but missing from the note is added for the doctor to check.

**4. Safety rules:**

| rule | what happens | file |
|---|---|---|
| Medicine is not in the drug list | yellow, needs Confirm | [`drug_check.py`](Nabz/drug_check.py) |
| Only one listener heard it | yellow, needs Confirm | [`app/pipeline.py`](Nabz/app/pipeline.py) |
| "Nahi" follows the medicine | moved to **Do not give** | [`negation_guard.py`](Nabz/negation_guard.py) |
| "Nahi" follows the symptom | moved to **Denied**, needs Confirm | [`complaint_guard.py`](Nabz/complaint_guard.py) |
| Unclear which symptom "nahi" belongs to | yellow message asks the doctor to check | [`grounding.py`](Nabz/grounding.py) |

In the example, the witness garbled "Azomax", so it turns yellow. The note cannot be saved until the doctor confirms or removes it.

**5. Saved on the phone.** The recording is deleted once the note is written.

### What we used, and why

| part | tool | why this one |
|---|---|---|
| Speech to text | [Whisper base](https://huggingface.co/openai/whisper-base), 8-bit, 82 MB | Small enough to run twice on a phone. Whisper large-v3-turbo found only 1 point more medicines than Whisper small, at 2.5 times the time. |
| Speech engine | [whisper.cpp](https://github.com/ggml-org/whisper.cpp) | Runs on a phone CPU |
| Note writer | [Qwen3.5 0.8B](https://huggingface.co/Qwen), fine-tuned, 4-bit (Q4_0) | The only size comfortably inside our 30 second limit |
| Note engine | [llama.cpp](https://github.com/ggml-org/llama.cpp) | Runs on a phone CPU. Q4_0 was 3.6 times faster than IQ3_M for the 4B model on the Pixel. |
| Urdu voice for training | [MMS-TTS Urdu, Latin script](https://huggingface.co/facebook/mms-tts-urd-script_latin) | Open, and reads Roman Urdu directly |
| Training | PyTorch, Transformers, PEFT (LoRA), one RTX A4000 16 GB | A desktop GPU was enough. Whisper took 24 minutes. |
| Android app | Java and WebView, Python 3.12 through Chaquopy, NDK | The phone runs the same Python pipeline we tested on the PC |

## The synthetic Urdu data

**No patient recordings were used, and no real recording was used for training.** No public set of Urdu clinic speech fits this job, so we generated our own in three steps.

**1. Write.** A small grammar builds dictations from word lists: 31 symptoms, 318 medicines, doses, durations, readings, tests, advice and follow-up.

| part | examples of what the generator can write |
|---|---|
| Patient | Mareez mard, Khatoon, Bachcha, Larki |
| Symptoms | bukhar, khansi, sar dard, pet dard, gala kharab, kamar dard, saans phoolna |
| How long | {n} din se, ek hafte se, kal raat se, kaafi arse se |
| Not present | {s} nahi hai, koi {s} nahi, {s} bilkul nahi, {s} nahi ho raha |
| Dose | ek goli, aadhi goli, do chamach, ek injection, ek puff |
| How often | din mein teen baar, subah shaam, khane ke baad, jab bukhar ho |
| Do not give | {d} nahi deni, {d} bilkul nahi leni, {d} mat dein, {d} band kar dein |
| Follow-up | {n} din baad dobara aayein, agar farq na pare to foran wapas aayein |

Each item has a version to write and a version to speak, where numbers become Urdu words:

```
written: Mareeza, 10 saal. Dekhein, Bukhar nahi hai. Jism par daane hai. Theek hai, Kal se qabz hai.
         Khansi bilkul nahi. Dekhein, Ciprofloxacin 625 ek sachet rozana, ek hafta. ...
spoken:  mareeza, das saal. dekhein, bukhar nahi hai. jism par daane hai. theek hai, kal se qabz hai.
         khansi bilkul nahi. dekhein, ciprofloxacin chhe sau pachees ek sachet rozana, ek hafta. ...
```

The items for the note writer also carry the correct note:

```
P female 10
C skin rash|-
C constipation|since yesterday
N fever
N cough
M Ciprofloxacin|625|1 sachet|daily|1 week|-
```

The medicine and dose pairs are random and make no medical sense. They teach spelling and structure, so **never read them as medical advice**.

**2. Speak.** MMS-TTS reads each text aloud, at varied speeds.

**3. Make it messy.** For the note writer we changed the speed (0.85 to 1.2 times), added room echo, added white, pink, mains-hum or babble noise, cut some clips to phone-line sound, and varied the loudness. We raised the noise until Listener A made about as many mistakes as on a real speaker (26% against 29%).

| set | texts | used for |
|---|---|---|
| [`data/synth/texts.jsonl`](Nabz/data/synth/texts.jsonl) | 6,000 | Listener A: 5,634 became audio (28.6 hours), 5,434 for training and 200 for checking |
| [`data/synth_notes/items.jsonl`](Nabz/data/synth_notes/items.jsonl) | 8,000 | Nabz-Note: 7,531 became audio. The others were too long. |

We dropped any text that shared five words in a row with our test scripts.

## How the models were trained

```mermaid
flowchart LR
    G[Grammar<br/>dictation texts] --> T[MMS-TTS<br/>Urdu voice]
    T --> W[Fine-tune Whisper base<br/>250 steps]
    G2[Grammar<br/>texts and correct notes] --> T2[MMS-TTS] --> X[Add noise and echo] --> L[Both listeners<br/>transcribe]
    W --> L
    L --> Q[Fine-tune Qwen3.5 0.8B<br/>with LoRA]
    G2 -- correct notes --> Q
```

| | Listener A | Nabz-Note |
|---|---|---|
| Starts from | Whisper base | Qwen3.5 0.8B |
| Method | All weights, encoder included | LoRA, rank 32, alpha 64 |
| Length | 250 steps, batch 16 | 1 pass over the data |
| Learning rate | 2e-5, cosine | 2e-4, cosine |
| Input | Synthetic speech, with light noise added during training | Both listeners' transcripts of the noisy speech |
| Output | Roman Urdu, medicine names in English, digits | The coded lines shown above |
| On the phone | 8-bit, 82 MB | Q4_0, 501 MB |

Nabz-Note learns from what the two listeners really wrote, mistakes included. It therefore sees in training the kind of text it sees on the phone.

## How we tested

- **39 real recordings from 3 volunteers**, aged 18 to 24. Each read 10 scripted dictations and spoke 3 in their own words, about invented patients.
- **One speaker for choices, two for the final test.** We picked the models using one speaker's 13 clips, then ran the other 26 once.
- **An answer key** ([`answer_key.json`](Nabz/answer_key.json)) lists the medicines, strengths, medicines to avoid and absent symptoms in each scripted or prompted clip.
- **Phone speed** was measured on a Pixel 8 Pro, CPU only, 4 threads ([raw output](Nabz/results/phone)).

The recordings are private. The volunteers agreed to a test, and we promised not to publish or share their voices.

| measure | meaning |
|---|---|
| Medicines | Share of prescribed medicines that reached the note |
| Strength | Share of strengths (such as 500) that reached the note |
| Absent | Share of "nahi" symptoms recorded as absent |
| Flips | Absent symptoms written as complaints. A safety error. |
| Avoid | Medicines the doctor ruled out, listed as prescribed. A safety error. |

## Results

With 26 test clips, differences of up to about 20 points can be chance. Read these as a direction.

### Speech

| listener, 26 test clips | medicines heard | numbers heard | "nahi" kept | error rate |
|---|---|---|---|---|
| Original Whisper base | 68% | 29% | 52% | 35% |
| **Our fine-tuned Whisper base** | **80%** | **80%** | **86%** | **23%** |

"Heard" also counts names in Urdu script that only sound right. The note writer cannot use those, which is why 68% heard still gave only 10% in the note.

### Speech and note together

| listener, with Qwen3.5 4B (IQ3_M) as the note writer | medicines in the note |
|---|---|
| Original Whisper base | 10% |
| **Our fine-tuned Whisper base** | **50%** |

### Note writers

All of these read our fine-tuned listener's text, on the 26 test clips. Seconds are for writing the note on a Pixel 8 Pro, estimated from measured speeds; 9 in 10 notes are faster.

| note writer | medicines | strength | absent | flips | avoid | seconds |
|---|---|---|---|---|---|---|
| **Nabz-Note 0.8B, both listeners (in the app)** | 50% | 43% | 50% | 4 | 0 | **4.4** |
| Nabz-Note 0.8B, Listener A only | 48% | 29% | 47% | 6 | 0 | |
| Nabz-Note 0.8B, trained on clean text | 62% | 50% | 47% | 5 | 1 | |
| Nabz-Note 2B, both listeners | 52% | 36% | 53% | 5 | 0 | 9.7 |
| Qwen3.5 0.8B, stock | 30% | 31% | 39% | 23 | 3 | 22.6 |
| Qwen3.5 2B, stock | 54% | 36% | 58% | 1 | 0 | 30.1 |
| Qwen3.5 4B Q4_0, stock | 42% | 29% | 69% | 3 | 0 | 58 |

The version trained on clean text finds more medicines, but it also wrote 56 wrong ones (against 21) and prescribed one the doctor had ruled out. Stock 4B is better at absent symptoms.

We also tried Urdu models on perfect transcripts, before any speech errors:

| model | medicines | why we dropped it |
|---|---|---|
| Qwen3.5 4B | 85% | Kept as the comparison |
| Alif 3B | 88% | 15 of 39 notes were cut off in loops, and it prescribed 6 ruled-out medicines |
| Alif 8B | 81% | Found only 26% of absent symptoms |
| Shaheen 7B | 67% | 15 flips |
| Qwen 2.5 7B | 60% | 12 flips |
| Gemma 4 E2B | 68% | 24 flips |
| Qalb 8B | 15% | Left most fields empty |

### Grounding

| app rules, 26 test clips | medicines | wrong medicines shown | absent | flips |
|---|---|---|---|---|
| Before grounding | 50% | 24 | 50% | 4 |
| With grounding (since 0.3) | 50% | 3 | 55% | 4 |

### On a Pixel 8 Pro

| step | time | peak memory |
|---|---|---|
| Both listeners, 20.6 second clip | 17.8 s | 221 MB |
| Both listeners, 37.6 second clip | 24.2 s | 260 MB |
| Nabz-Note | about 4 s (estimated) | not measured |

Summary tables for every run are in [`note_summary.csv`](Nabz/results/note_summary.csv) and [`asr_summary.csv`](Nabz/results/asr_summary.csv).

## What we learnt

1. **The speech step decides everything.** On perfect text, Qwen3.5 4B found 85% of medicines. On stock Whisper's text it found 8%.
2. **Train on messy data.** A model trained on clean text copies every mistake the listener makes.
3. **Less speech training was better.** After 250 steps Whisper began inventing medicines that fit our templates.
4. **A second listener is a strong check.** It caught all 10 medicines our tuned Whisper invented on the test speakers. Whisper's own confidence score caught 2 of 10.
5. **Do not force names onto a drug list.** It turned a garbled Risek into Risperdal, an antipsychotic. It looked valid, so the list check passed it.
6. **Prompting Whisper with drug names backfired.** The gain was mostly leakage from the answer key, and the share of "nahi" it kept fell from 61% to 30%.
7. **Test on a real phone early.** One 4B file took 218 seconds per note and another took 60. The difference was the compression format.
8. **More "nahi" examples cost medicines.** A second training set raised absent symptoms from 47% to 65% but dropped medicines from 50% to 38%, so we rejected it.
9. **Models learn habits.** Follow-up appeared in 60% of training notes, so the model added one nobody had said. That is why grounding exists.

## Known problems

- **About half of the medicines are missed**, mostly because the speech step garbles the name.
- **A sore throat test on the phone went wrong.** The note added back pain and got the medicine and follow-up interval wrong. While trying to reproduce it we found and fixed two related faults in 0.4: grounding deleted a correct sore throat when the listener wrote "gala mein dard", and *nahi* could cancel the symptom before the one it belonged to. We could not reproduce the added back pain, so treat that as open.
- **Few voices.** Three young adults, one training voice, no Punjabi.
- **The drug list is a placeholder** of 318 names written from memory. It is not the official DRAP register.
- **One phone.** Cheaper phones will be slower.
- **Dictation only.** Listening to doctor and patient together needs speaker separation.

## Run it on a PC

You need Python 3.10 or newer, plus [whisper.cpp](https://github.com/ggml-org/whisper.cpp) and [llama.cpp](https://github.com/ggml-org/llama.cpp).

```bash
git clone https://github.com/AbdullahPatti/Nabz-Voice-Scribe.git
cd Nabz-Voice-Scribe/Nabz
```

1. Build or download both tools, so that these files exist. On Linux and macOS, also remove `.exe` from `whisper_cli` in `app/config.json`.

   ```
   whisper.cpp/build/bin/whisper-cli
   llama.cpp/build/bin/llama-server
   ```

2. Put the models in place. Listener A is already in this repository.

   | Drive file | save as |
   |---|---|
   | `nabz-asr-witness.bin` | `whisper.cpp/models/ggml-base-q8_0.bin` |
   | `nabz-note-writer.gguf` | `models/nabz-note/nn-0.8b-dual-q4_0.gguf` |

3. Start the note writer, then the app in a second terminal:

   ```bash
   llama.cpp/build/bin/llama-server -m models/nabz-note/nn-0.8b-dual-q4_0.gguf -c 2048 --port 8081 -t 4 -ngl 0
   python app/server.py
   ```

4. Open http://127.0.0.1:8765 and record. For one WAV file (16 kHz, mono), run `python app/pipeline.py my_clip.wav`.

To build the Android app, see [`android/README.md`](Nabz/android/README.md). To time the models on your phone, see [`phone/README.md`](Nabz/phone/README.md).

## Retrain it

You need an NVIDIA GPU. We used 16 GB. Install [PyTorch](https://pytorch.org) with CUDA first, then run these from the `Nabz` folder:

```bash
pip install -r requirements-research.txt peft scipy

# Listener A
python synth_dictation.py --n 6000 --out data/synth/texts.jsonl
python synth_audio.py --texts data/synth/texts.jsonl --out data/synth
python train_whisper.py --name synth-full --train-encoder --save-at 250 500

# Nabz-Note. Download Qwen3.5-0.8B into models/hf/Qwen3.5-0.8B first.
python synth_audio.py --texts data/synth_notes/items.jsonl --out data/synth_notes
python synth_notes_asr.py                # adds noise, then transcribes with both listeners
python train_nabznote.py --model models/hf/Qwen3.5-0.8B --input dual --name nn-0.8b-dual
python export_nabznote.py nn-0.8b-dual   # needs llama.cpp source in dl/llama.cpp-src
```

Convert the Whisper checkpoint with whisper.cpp's `convert-h5-to-ggml.py`, then `whisper-quantize ... q8_0`.

To test on your own recordings, see the notes at the top of `prepare.py`, `run_asr.py`, `score_asr.py`, `run_note.py` and `score_note.py`. Git ignores `recordings/`, `refs/` and speaker folders, so voices are not published by accident.

## What is in this repository

| path | what it holds |
|---|---|
| `Nabz/app/` | The pipeline and the PC version of the app |
| `Nabz/android/` | The Android app |
| `Nabz/grounding.py`, `drug_check.py`, `negation_guard.py`, `complaint_guard.py` | The safety rules |
| `Nabz/nabznote.py` | The coded note format and the prompt |
| `Nabz/lexicon.txt` | The placeholder drug list |
| `Nabz/synth_*.py`, `Nabz/data/` | The generator and its texts |
| `Nabz/train_*.py`, `export_nabznote.py` | Training and export |
| `Nabz/run_*.py`, `score_*.py`, `eval_*.py`, `answer_key.json` | Testing |
| `Nabz/asr_bias.py`, `asr_confidence.py`, `drug_hints.py` | Experiments that did not make it into the app |
| `Nabz/models/` | Our fine-tuned Whisper base |
| `Nabz/phone/`, `Nabz/results/` | Phone benchmark scripts and summary results |

## Contribute

Nabz is open to everyone: doctors, students, developers and Urdu or Punjabi speakers.

1. **Fork** this repository.
2. **Clone** your fork and make a **branch**: `git checkout -b fix-sore-throat`
3. Change something, then run the checks from the `Nabz` folder:
   ```bash
   python grounding.py --selftest
   python complaint_guard.py --selftest
   python negation_guard.py --selftest
   ```
4. **Commit** and **push**: `git push origin fix-sore-throat`
5. Open a **pull request**. Say what was wrong, what you changed and how you checked it.

| good place to start | what is needed |
|---|---|
| Add spellings | More ways to say each symptom in `grounding.py`, each with a check in `selftest()` |
| Real drug list | Replace `lexicon.txt` with names from the DRAP register |
| Report a bad note | Open an issue with an **invented** dictation, both transcripts from "What Nabz heard", and the note |
| Phone timings | Results from phones with 4 to 8 GB of memory |
| Better speech | More training voices, Punjabi, stronger small models |
| Visit mode | Telling doctor and patient apart |

**Never upload a real patient's voice or details.** Share a volunteer's recording only with written consent that allows publishing it.

## License

The code, the synthetic texts and the documentation are under the [Apache License 2.0](LICENSE). You may use, change and share them, as long as you keep the licence and notices.

Other parts keep their own terms. Whisper, whisper.cpp and llama.cpp are MIT, Qwen3.5 is Apache 2.0, and the fonts are SIL OFL 1.1. **MMS-TTS is CC BY-NC 4.0 (non-commercial).** Our models learned from speech made with it, so check that licence before any commercial use of the model files.

The software comes with no warranty. It is not a medical device.

## Sources

- Associated Press of Pakistan, "Govt urged to ease OPD burden on doctors", 12 December 2024.
- Radford et al., [Robust Speech Recognition via Large-Scale Weak Supervision](https://arxiv.org/abs/2212.04356) (Whisper), 2022.
- Pratap et al., [Scaling Speech Technology to 1,000+ Languages](https://arxiv.org/abs/2305.13516) (MMS), 2023.
- Hu et al., [LoRA: Low-Rank Adaptation of Large Language Models](https://arxiv.org/abs/2106.09685), 2021.
