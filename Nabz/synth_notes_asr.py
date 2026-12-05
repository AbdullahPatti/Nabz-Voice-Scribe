"""Degrade the synthetic note-corpus audio like a phone in an OPD, then transcribe it with the phone ASR pair.

The note writer must learn from the transcripts it will see in deployment, not from clean text. So every item of
data/synth_notes/ is (1) augmented: speed, room reverberation, background noise (white, pink, hum, or babble made
from other synthetic dictations), telephone band-limiting, gain; (2) transcribed by the two whisper.cpp models of
the phone pair, exactly as on the phone: ft-s250-q8 (primary) and stock base-q8 (witness), `-l ur`.

Neither ASR model saw these dictations: synth_notes.py uses a fresh seed and drops any item the ASR fine-tune
trained on. Augmentation strength is checked on a calibration slice against the real dev speaker (Hadi) only.

    python synth_notes_asr.py --calibrate 120 --level 1.5 --level-max 1.5 --batch 20   # sker vs target text
    python synth_notes_asr.py --workers 6         # everything, level per clip from [1.0, 1.8]; resumable
    python synth_notes_asr.py --gpu               # what was used: augment on the CPU, transcribe with PyTorch Whisper

whisper.cpp on the full corpus was too slow on this PC (~10 h): stock base loops on degraded audio and whisper.cpp's
temperature fallback re-decodes every looping window. --gpu runs the same two checkpoints in PyTorch
(checkpoints/synth-full-s250 with beam 5, openai/whisper-base greedy because it loops on degraded audio; -l ur, no
temperature fallback, at most 300 tokens per 30 s window), batched on the GPU. The note writer is therefore trained on PyTorch-runtime transcripts and evaluated
on whisper.cpp transcripts of the real clips: a runtime shift it has to survive.

Writes data/synth_notes/aug/<id>.wav and data/synth_notes/asr/{ft,base}/<id>.txt.
"""
import argparse
import os
import json
import random
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt

from nabzlib import ROOT, levenshtein, load_config, text_skeleton

D = ROOT / os.environ.get("NABZ_NOTES_DIR", "data/synth_notes")  # v2: data/synth_notes_v2
SR = 16000


def pink(n, rng):
    w = np.fft.rfft(rng.standard_normal(n))
    f = np.arange(len(w)) + 1.0
    return np.fft.irfft(w / np.sqrt(f), n)


def rir(rng, rt60):
    n = int(SR * rt60)
    t = np.arange(n) / SR
    h = rng.standard_normal(n) * np.exp(-6.9 * t / rt60)
    h[0] = 1.0
    return h / np.abs(h).max()


def augment(x, rng, level, pool):
    """level scales the noise: SNR drawn from [25 - 20*level, 30 - 10*level] dB."""
    meta = {}
    sp = rng.uniform(0.85, 1.2)
    up, down = int(round(100 / sp)), 100
    x = resample_poly(x, up, down)
    meta["speed"] = round(sp, 3)
    if rng.random() < 0.5:
        rt = rng.uniform(0.15, 0.6)
        x = fftconvolve(x, rir(rng, rt))[: len(x)] * 0.7 + x * 0.3
        meta["rt60"] = round(rt, 2)
    if rng.random() < 0.9:
        kind = rng.choice(["white", "pink", "babble", "babble", "hum"])
        n = len(x)
        if kind == "white":
            z = rng.standard_normal(n)
        elif kind == "pink":
            z = pink(n, rng)
        elif kind == "hum":
            t = np.arange(n) / SR
            z = sum(np.sin(2 * np.pi * 50 * k * t + rng.uniform(0, 6)) / k for k in range(1, 6)) + 0.3 * pink(n, rng)
        else:
            z = np.zeros(n)
            for p in rng.choice(pool, size=rng.integers(3, 7), replace=False):
                y, _ = sf.read(p, dtype="float32")
                off = rng.integers(0, max(1, n - 1))
                y = np.resize(y, n - off)
                z[off:] += y / (np.std(y) + 1e-6)
        snr = rng.uniform(25 - 20 * level, 30 - 10 * level)
        z = z / (np.std(z) + 1e-9) * np.std(x) / (10 ** (snr / 20))
        x = x + z
        meta["noise"], meta["snr"] = str(kind), round(float(snr), 1)
    if rng.random() < 0.3:
        x = sosfilt(butter(4, [300, 3400], btype="band", fs=SR, output="sos"), x)
        meta["band"] = 1
    x = x / (np.abs(x).max() + 1e-9) * rng.uniform(0.2, 0.95)
    return x.astype(np.float32), meta


def whisper(model, wavs, threads):
    cfg = load_config()["whisper"]
    exe = ROOT / cfg["builds"]["avx2"]
    if not exe.exists():
        exe = exe.with_suffix(".exe")
    cmd = [str(exe), "-m", str(ROOT / cfg["models"][model]), "-t", str(threads), "-l", "ur", "-nt", "-otxt"]
    for w in wavs:
        cmd += ["-f", str(w)]
    low = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)  # leave the CPU to a GPU trainer running alongside
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, creationflags=low)


def batch_job(items, level, level_max, pool, threads, seed):
    aug_dir = D / "aug"
    wavs = []
    for it in items:
        out = aug_dir / f"{it['id']}.wav"
        if not out.exists():
            rng = np.random.default_rng([seed, int(it["id"][1:])])
            x, _ = sf.read(ROOT / it["audio"], dtype="float32")
            lv = rng.uniform(level, max(level, level_max))
            y, meta = augment(x, rng, lv, pool)
            meta["level"] = round(float(lv), 2)
            sf.write(out, y, SR)
            (aug_dir / f"{it['id']}.json").write_text(json.dumps(meta), encoding="utf-8")
        wavs.append(out)
    for tag, model in (("ft", "ft-s250-q8"), ("base", "base-q8")):
        todo = [w for w in wavs if not (D / "asr" / tag / (w.stem + ".txt")).exists()]
        if not todo:
            continue
        whisper(model, todo, threads)
        for w in todo:
            src = w.with_suffix(".wav.txt")
            if src.exists():
                shutil.move(src, D / "asr" / tag / (w.stem + ".txt"))
    return len(items)


def augment_one(job):
    it, level, level_max, pool, seed = job
    out = D / "aug" / f"{it['id']}.wav"
    if out.exists():
        return
    rng = np.random.default_rng([seed, int(it["id"][1:])])
    x, _ = sf.read(ROOT / it["audio"], dtype="float32")
    lv = rng.uniform(level, max(level, level_max))
    y, meta = augment(x, rng, lv, pool)
    meta["level"] = round(float(lv), 2)
    sf.write(out, y, SR)
    (D / "aug" / f"{it['id']}.json").write_text(json.dumps(meta), encoding="utf-8")


def gpu_transcribe(man, bs=24):
    import torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor
    for tag, name in (("ft", str(ROOT / "checkpoints/synth-full-s250")), ("base", "openai/whisper-base")):
        todo = [m for m in man if not (D / "asr" / tag / f"{m['id']}.txt").exists()]
        if not todo:
            continue
        proc = WhisperProcessor.from_pretrained(name if tag == "base" else "openai/whisper-base")
        model = WhisperForConditionalGeneration.from_pretrained(name, dtype=torch.float16).cuda().eval()
        todo.sort(key=lambda m: m["duration"])
        for i in range(0, len(todo), bs):
            chunk = todo[i:i + bs]
            audio = [sf.read(D / "aug" / f"{m['id']}.wav", dtype="float32")[0][: SR * 30] for m in chunk]
            feats = proc.feature_extractor(audio, sampling_rate=SR, return_tensors="pt").input_features.cuda().half()
            with torch.no_grad():
                ids = model.generate(feats, task="transcribe", language="ur", num_beams=5 if tag == "ft" else 1,
                                     max_new_tokens=300)
            for m, t in zip(chunk, proc.batch_decode(ids, skip_special_tokens=True)):
                (D / "asr" / tag / f"{m['id']}.txt").write_text(t.strip(), encoding="utf-8")
            if i % (bs * 40) == 0:
                print(f"{tag} {i + len(chunk)}/{len(todo)}", flush=True)
        del model
        torch.cuda.empty_cache()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=float, default=1.0)
    ap.add_argument("--level-max", type=float, default=1.8, help="per-clip level drawn uniformly from [level, level-max]")
    ap.add_argument("--calibrate", type=int, help="only the first N items, into a separate folder, then report sker")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--batch", type=int, default=40)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--gpu", action="store_true", help="augment in a process pool, transcribe with PyTorch on the GPU")
    args = ap.parse_args()
    global D
    texts = {json.loads(l)["id"]: json.loads(l) for l in (D / "items.jsonl").read_text(encoding="utf-8").splitlines()}
    man = [json.loads(l) for l in (D / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    for m in man:
        m["id"] = "n" + Path(m["audio"]).stem[-5:]
    pool = [ROOT / m["audio"] for m in man[-400:]]  # babble sources: the last 400 clips
    if args.calibrate:
        man = man[: args.calibrate]
        D = D / f"calib_{args.level}_{args.level_max}"
    for sub in ("aug", "asr/ft", "asr/base"):
        (D / sub).mkdir(parents=True, exist_ok=True)
    if args.gpu:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(args.workers) as ex:
            for k, _ in enumerate(ex.map(augment_one, [(m, args.level, args.level_max, pool, args.seed) for m in man],
                                         chunksize=50)):
                if k % 1000 == 0:
                    print(f"augmented {k}/{len(man)}", flush=True)
        gpu_transcribe(man)
        return
    batches = [man[i:i + args.batch] for i in range(0, len(man), args.batch)]
    done = 0
    with ThreadPoolExecutor(args.workers) as ex:
        for n in ex.map(lambda b: batch_job(b, args.level, args.level_max, pool, args.threads, args.seed), batches):
            done += n
            if done % 400 < args.batch:
                print(f"{done}/{len(man)}", flush=True)
    if args.calibrate:
        for tag in ("ft", "base"):
            ss = []
            for m in man:
                p = D / "asr" / tag / f"{m['id']}.txt"
                if p.exists():
                    rs, hs = text_skeleton(m["text"]), text_skeleton(p.read_text(encoding="utf-8", errors="replace"))
                    ss.append(levenshtein(rs, hs) / max(len(rs), 1))

            print(f"level {args.level} {tag}: mean sker {sum(ss) / max(len(ss), 1):.1%} over {len(ss)} clips")


if __name__ == "__main__":
    main()
