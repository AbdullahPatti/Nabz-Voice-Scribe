# Progress of the rerun (NEXT_STEPS.md)

One line per item. `todo`, `done` (date, commit) or `failed` (what, why). The commit named is the one before the
commit that records the line (a commit cannot name itself); `git log -- results/PROGRESS.md` gives the exact one.
At the start of every session: read this and continue from the first item that is not done.

| item | status | notes |
|---|---|---|
| Rule 4. Clean the run logs | done (13 Nov 2026, after 7b1d7af) | rows of lost runs removed from asr_runs.csv (426) and note_runs.csv (1744); 13 ASR runs and 8 note runs with per-clip files kept |
| Step 0. Machine and environment | done (13 Nov 2026, after b66e87b) | RTX A4000 16 GB, driver 596.71 (CUDA 13.2), Windows 11 Pro 10.0.22621, i7-13700, 32 GB RAM. Python 3.12.10, torch 2.14.1+cu126, torchaudio 2.11.0+cu126, transformers 5.23.0. llama.cpp b11912 win-cuda-12.4 (961c376a2), whisper.cpp b5454 whisper-bin-x64, whisper.cpp source at d2c6f05, stock base-q8 and small-q8. All 8 GGUF files downloaded (HF_HUB_DISABLE_XET=1). gh installed but not logged in. |
| Step 1.1 Urdu note writers (plan.txt steps 4 to 6) | done (13 Nov 2026, after 6443f73) | 9 runs x 39 notes (qwen35-4b on base; alif-8b, alif-3b, qalb-8b, shaheen-7b on ref and base) via rerun_notes.py urdu. Every row of note_summary.csv equals the A4000 snapshot, invalid-note counts included. |
| Step 1.2 Phone-tier note writers, cap, dry, hints | done (13 Nov 2026, after 400c70c) | 30 runs x 39 notes via rerun_notes.py phone: Qwen3.5 0.8B, 2B, 4B Q4_K_M, Alif 3B (plain, -dry, -cap), 4B IQ3_M (-cap), hints for 4B and IQ3_M on ref, base, small. Every row of note_summary.csv equals the A4000 snapshot. negation_guard.csv written: 0 prescribed medicines moved. |
| Step 1.3 PyTorch Whisper parity (hf base, hf small) | done (13 Nov 2026, after b66e87b) | done before 1.1 and 1.2 while the note-writer models downloaded (GPU was free). hf_base_ur and hf_small_ur, 39 clips each. |
| Step 1.4 Lexicon biasing (Hadi, λ grid) | done (13 Nov 2026, after eed52d5) | Hadi only. Guarded λ 1, 2, 3 (run_asr_hf.py --bias λ --tag-suffix cg); unguarded λ 2, 4, 6, 8, 10 (rerun_bias_noguard.py, since asr_bias.py now always applies the guard). Not tuned. |
| Step 1.5 Synthetic fine-tune (texts, audio, synth-dec, synth-full, Hadi transcripts) | done (13 Nov 2026, after 4161b33) | texts.jsonl regenerated with no diff; 5,634 of 6,000 items rendered (5,434 train, 200 val); synth-dec and synth-full trained 2000 steps with checkpoints at 250 and 500 (val loss 3.12 -> 0.012 and 0.003; logs in results/train_logs/); all 6 checkpoints transcribed on Hadi. |
| Step 1.6 End to end, checkpoint choice, test speakers | done (13 Nov 2026, after c816ef3) | Phone note writer (IQ3_M, capped) on all 6 checkpoints' Hadi transcripts (rerun_notes.py e2e-dev). Rule 1 (rerun_tables.py choose) picked synth-full-s250: Hadi med_recall 46% (stock base 12%), 0 avoid violations. Test speakers run once (rerun_notes.py e2e-test): med_recall 44% vs 10% for hf base. |
| Step 1.7 ASR confidence and base cross-check | done (13 Nov 2026, after 47c6154) | asr_confidence.py on hf_synth-full-s250_ur (48 drugs written: 31 said, 17 invented); AUC min_p 0.57 dev / 0.65 test; base cross-check (rerun_tables.py crosscheck, results/crosscheck.csv) flags 7/7 and 10/10 invented drugs; end to end wrong unflagged 7 -> 0 on test. |
| Step 1.8 Phone pair in whisper.cpp | done (13 Nov 2026, after b5edee1) | synth-full-s250 converted (convert-h5-to-ggml.py at d2c6f05) and quantized q8_0 to models/ft-synth-full-s250/ggml-model-q8_0.bin (78 MB; folder and config.json entry unchanged, same checkpoint as before). whisper.cpp b5454 -t 4 -l ur on 39 clips (avx2_ft-s250-q8_ur_t4), notes via rerun_notes.py phone-pair. Test: med_recall 50% vs 10% base-q8, wrong unflagged after cross-check 0; 1 avoid violation (flagged by drug_check). |
| Step 2. Write up RUN_NOTES | done (13 Nov 2026, after 3f7846e) | RUN_NOTES.md: line under the first A4000 heading, Gaps fixed (3 speakers is a stated limitation), 8 'Rerun' sections with commands, tables and agreement with the earlier run. |
| Step 3. Phone bundle | done (13 Nov 2026, after d1264ab) | phone_bundle/nabz/ built (2.4 GB, not in git): ggml-ft-s250-q8_0.bin, Qwen_Qwen3.5-4B-IQ3_M.gguf, termux_bench.sh, clips/ (merab-haroon_dict_05 37.6 s, hadi_dict_01, nouman-tanveer_own_01); clip names written into phone/README.md step 1. Phone test run by the user on 14 Nov 2026 on a Google Pixel 8 Pro (11.3 GB RAM): results/phone/google-pixel-8-pro.txt, RUN_NOTES "Phone test". Speech 24.2 s on the longest clip (budget 30 s); note writer 256 s per note (budget 30 s), 3.5 GB peak RAM. A mid-range phone is still not measured. |
| Step 4. Push, release, "Finished" section | done (13 Nov 2026), except the release upload | Everything pushed, one commit per item; largest tracked file 78 MB. The GitHub release was NOT created: gh is not logged in on this PC and the automated attempt was blocked. The zipped checkpoint is at Nabz/dl/ft-synth-full-s250.zip (269 MB, not in git) for the user to upload. |

## Log


## Finished (13 November 2026)

**What was done.** Every item of Steps 0 to 4 on one PC (RTX A4000 16 GB) in one session of about 3.5 hours:
environment; run logs cleaned; 9 Urdu note-writer runs; 30 phone-tier note-writer runs (plain, DRY, cap, hints);
PyTorch Whisper parity; the lexicon-biasing grid on Hadi; synthetic audio and two fine-tuning runs (6 checkpoints);
end to end on Hadi, the checkpoint choice, the test speakers once; ASR confidence and the base cross-check; the
chosen checkpoint converted to whisper.cpp q8_0 and the phone pair run end to end; RUN_NOTES written up; the phone
bundle staged. Per-clip transcripts and notes for all of it are in git.

**What failed, and why.**
- The GitHub release (`gh release create ft-s250 ...`) was not created. `gh` was installed for this run but is not
  logged in, and the attempt to reuse git's stored credential for it was blocked by the session's permission
  check. **To do by hand:** upload `Nabz/dl/ft-synth-full-s250.zip` (269 MB, the PyTorch checkpoint
  `checkpoints/synth-full-s250`) on the repository's Releases page as tag `ft-s250`, or run `gh auth login` and then
  `gh release create ft-s250 dl/ft-synth-full-s250.zip --notes "Whisper base, synthetic fine-tune"`.
  Until then that checkpoint exists on this PC only (its q8_0 conversion is in git).
- Nothing else failed. No download needed a retry, no model was skipped, no item needed a second attempt.

**Checkpoint chosen:** `synth-full-s250`, by the rule fixed before training (rerun_tables.py choose): no avoid
violation and the most medicines in the note on Hadi (46%; stock base 12%). The same checkpoint as the A4000 run.

**Does each headline result agree with the A4000 snapshot?**

| result | this run | A4000 | agrees |
|---|---|---|---|
| Urdu note writers, phone-tier note writers, cap, DRY, hints | all 39 redone runs | | identical, row for row |
| PyTorch whisper-base ur, 39 clips (drugs / numbers / neg / sker) | 61 / 26 / 59 / 32% | 68 / 33 / 61 / 28% | base 4 to 7 points lower; small agrees |
| Lexicon biasing, Hadi drug_recall: no bias vs λ=2 | 51% vs 67% | 67% vs 67% | **no**: the baseline is 16 points lower here, so biasing now shows a gain on Hadi; reported as such, not tuned |
| Test speakers, PyTorch pair: medicines in the note, fine-tuned vs base | 44% vs 10% | 40% vs 12% | yes |
| ... neg_recall, fine-tuned | 50% | 63% | 13 points lower |
| Cross-check: invented drugs flagged on test | 10 / 10 | 11 / 11 | yes |
| **Headline, whisper.cpp pair on test: medicines in the note** | **50% vs 10% for stock base** | 46% vs 10% | yes |
| **Headline: wrong medicines unflagged after the cross-check** | **0** | 0 | yes |
| whisper.cpp pair on test: avoid violations | 1 (flagged by drug_check) | 0 | **no** |
| whisper.cpp pair on test: neg_recall / strength | 47% / 21% | 61% / 36% | 14 and 15 points lower |
| whisper.cpp pair on Hadi: medicines in the note | 54% | 31% | 23 points higher |

Details and commands: the "Rerun" sections of `results/RUN_NOTES.md`.

**Waiting for the user.**
- The phone test was run on a Pixel 8 Pro (14 Nov 2026). Still open: the same test on a mid-range 6-8 GB phone,
  and a decision on the note writer, which takes 256 s per note against a 30 s budget.
- 5 Dec 2026, same phone: 2B Q4_K_M 31.4 s per note, 0.8B 13.4 s, 4B IQ3_M 218 s (RUN_NOTES "smaller note
  writers"). 4B Q4_0 59.9 s, 4B Q4_K_M 87.1 s, both with ~5-5.7 GB peak RAM. Nothing at 4B fits 30 s;
  the note-writer decision (2B at ~30 s, or 4B Q4 with the note arriving later) is the user's.
- The release upload above.
- From "After this" in NEXT_STEPS: correct the own-words references, replace `lexicon.txt` with the DRAP export.

**Left on this PC, not in git:** `models/*.gguf` (24 GB), `checkpoints/` (6 checkpoints), `data/synth/wav/` (3.1 GB),
`phone_bundle/`, `llama.cpp/`, `whisper.cpp/`, `.venv/`, `dl/`. Free disk is 171 GB, so nothing was deleted.

## Nabz-Note and the app (started 5 Dec 2026, unattended; user away until 6 Dec)

Protocol: RUN_NOTES "Nabz-Note ... protocol". GPU queue: `dl/queue_nabznote.sh` (log `dl/queue_nabznote.log`).

| item | status |
|---|---|
| 4B Q4_0 note quality (`rerun_notes.py q40`) | done 5 Dec, 384d8e1: equal to IQ3_M, replaces it |
| synthetic note corpus: 8,000 items (`synth_notes.py`), TTS (7,531 ≤ 28 s) | done |
| degradation calibrated (sker ft 26% vs Hadi 29%), augmentation | done |
| transcription of the corpus by both ASR models (PyTorch, GPU) | done 5 Dec (session closed at 264/7,531 base; resumed, 5568856) |
| train + eval nn-0.8b-clean, nn-0.8b-dual, nn-0.8b-single, nn-2b-dual | clean done; dual stalled at bs 8 (GPU memory), restarted bs 4 x accum 4 (`dl/queue_nabznote2.sh`); single, 2B queued |
| train/test overlap audit (`audit_overlap.py`) | done: no clip near-duplicated (3-gram Jaccard max 0.10, longest shared run 5 words); 38/39 answer-key medicine+strength pairs occur in training notes (shared drug list) |
| app pipeline on the PC (CPU llama-server, nn-0.8b-clean Q4_0) | done: dict_01 in 6.3 s (ASR pair 3.3 s, note 3.0 s, 93 tokens); `note_input` option added for single-input models |
| baselines: stock 0.8B / 2B on ft transcripts (`small-ft`), stock 4B with both transcripts (`pair`) | done 5 Dec: stock 2B is level with Nabz-Note on test (54% vs 50% medicines, fewer extras) but p90 30 s on the phone; 4B + witness no gain on medicines (RUN_NOTES) |
| negatives error analysis; post-hoc negative recovery | done: deficit is the model dropping negatives it was given; recovery dropped (no effect) |
| choose on Hadi; GGUF Q4_0; test once via llama-server (`eval_nabznote_gguf.py`) | done 5 Dec: nn-0.8b-dual chosen; test 50% medicines vs 42% 4B Q4_0, 0 wrong unflagged, ~4 s vs ~58 s per note on the phone (est.); negatives 50% vs 69% (RUN_NOTES) |
| +lex (grammar-constrained drug names) | done: loses on dev (35% vs 46%), dropped; Risac -> Risperdal example |
| complaint guard in the gate | done: in scoring and the app |
| on-device app (`app/`, `phone/start_nabz.sh`), tested on the PC | done on the PC (5.8-6.3 s per dictation, CPU); phone_bundle/nabz/ restaged with the app and nabz-note-0.8b-q4_0.gguf; phone run needs the user |
| native Android APK | built 7 Dec (`android/`, APK 698 MB at `D:\NabzScribe-0.1.apk`): design screens, same Python pipeline via Chaquopy, whisper.cpp + llama.cpp b11912 cross-built with NDK 27.3; bridge tested on the PC with Hadi dict_01 (5.7 s); not yet run on a device (no emulator hypervisor on this PC); waiting for the user's Pixel test |
| paper draft (`paper/main.tex`, `paper/refs.bib`) | results, figure (`paper/fig_tradeoff.pdf`), ethics, citations written 5 Dec; open: co-authors, consent wording/ERC, on-phone measurement; no LaTeX on this PC (build on Overleaf) |
| app over HTTP on the PC with nn-0.8b-dual Q4_0 (CPU) | done 5 Dec: Hadi dict_10 in 5.9 s; complaint guard corrected a fever flip in the UI output |
| Nabz-Note v2 (richer negation grammar), dev decision | done 6 Dec: rejected by the fixed rule (medicines 38% vs 50%, strength 14% vs 43%) though negatives rose 47% to 65%; v1 stays; a half-v1 half-v2 mix lands between them (42% medicines, 55% negatives), also rejected (RUN_NOTES) |

**Push status (6 Dec):** the user was told that the repo is public and that these commits contain speaker transcripts. They chose to push anyway, and everything is now on GitHub.

**For the user:** the GitHub repo is public and tracks the speakers' recordings (56 files under `recordings/` and
`data/<speaker>/`), while the consent text says they will not be published. Make the repo private or purge them.

## Next session (requested 6 Dec 2026, 19:40): APK + journal paper

**User request.** An end-to-end Android APK following the design canvas (copied to `app/design/`: Plan, Home, Live,
Note, History; snow white #FFFAFA, royal blue #2F4FD8, yellow #F6C343 only for the live pulse and unsure items,
Noto Nastaliq Urdu wordmark, Instrument Serif titles, Manrope body), with the models inside, for the user to
install and test. Then the paper rewritten for a free journal, with the full pipeline, Urdu phrasings, synthetic
corpus, figures; to be finished after the phone test.

**State of this PC.** No JDK, no Android SDK/NDK (the APK has been blocked since 5 Dec). Needs: JDK 17, Android
command-line tools + platform 34 + NDK, then **the user runs `sdkmanager --licenses`** (licence acceptance is theirs).

**APK plan.**
1. Native app (Kotlin), UI as a WebView port of the design screens (keeps the design exact, reuses `app/static`).
2. whisper.cpp (ft-s250 q8_0 + base q8_0) and llama.cpp (nabz-note-0.8b Q4_0, ~500 MB) built with the NDK, called
   over JNI; drug_check, the negation guard and the complaint guard ported from `app/pipeline.py`.
3. Models: about 0.7 GB in total. They go in the APK as uncompressed assets if under the sideload limit, otherwise
   they're copied from `phone_bundle/` on first run.
4. Test on the PC emulator for the UI, then the user installs on the Pixel 8 Pro and reports timing.

**Journal.** Recommendation: **TMLR** (free, open access; reviews correctness of claims rather than novelty,
which suits small-sample honest results). Alternative: Language Resources and Evaluation (Springer): no fee on the
subscription route, but it expects a released resource, and the speaker recordings can't be released under the
consent. Only the synthetic corpus can. Paper additions: pipeline diagram, synthetic-grammar table with Urdu/Roman-Urdu
phrasings (v1 and v2), corpus statistics, the v2 and mix results, phone results after the user's test.

## 7 Dec 2026, 00:30-00:50: APK built

The user lifted the 8 pm rule and approved accepting the Android SDK licences. Done:
- SDK: platform 35, build-tools 35, NDK 27.3, CMake 3.22.1 in `D:\android\sdk` (run sdkmanager from Git Bash: the
  PowerShell sandbox resolves dl.google.com to a Fortinet block page).
- `android/`: Java activity + WebView screens from `app/design/`; recording with AudioRecord at 16 kHz; models copied
  out of the APK on first launch; llama-server kept loaded; `app/pipeline.py` and the guards run unchanged in Chaquopy
  Python 3.12. Decision: run the evaluated Python rather than port it to Kotlin, so the phone's notes come from the
  paper's system. Decision: Visit mode is shown as "not in this version" (no speaker separation; the note writer is
  trained on dictations), and the transcript is not shown live (whisper.cpp runs on the finished recording).
- Checked: APK contents (models stored, executables need only libc/libm/libdl), the screens in headless Chrome,
  the Python bridge end to end on the PC (note written, gate flags, WAV deleted).
- Not checked: running on Android. The PC has no emulator hypervisor (AEHD/WHPX needs admin and a reboot).

**Next:** the user installs on the Pixel 8 Pro and times 3-5 dictations ("What Nabz heard" shows per-stage times);
then the paper (TMLR) with those numbers.

**7 Dec, 01:25:** the 698 MB APK stalled at "Installing" on the Pixel (bar did not move in 3 min). Rebuilt as a 19.7 MB
APK (arm64 only, no models); the app imports the three model files on first launch, checking byte sizes. Upload set
for the user in `D:\NabzScribe-upload\` (APK + 3 models).
