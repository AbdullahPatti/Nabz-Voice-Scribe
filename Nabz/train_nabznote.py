"""Fine-tune a small Qwen3.5 into Nabz-Note: two noisy ASR transcripts in, a NabzNote out (nabznote.py).

Training data is synthetic only (synth_notes.py → synth_audio.py → synth_notes_asr.py): the inputs are what the
phone ASR pair actually wrote for degraded synthetic audio, the targets are the gold notes. No real clip is used,
so all 39 real clips stay available for evaluation (1 dev speaker, 2 test speakers).

Modes (the --input ablation):
  dual    A = fine-tuned ASR transcript, B = stock base transcript (the proposed setting)
  single  A only (fine-tuned ASR)
  clean   A = the gold dictation text (no ASR noise); tests whether noisy inputs matter

LoRA on every linear layer, loss on the answer tokens only, bf16, greedy-decoding friendly (no thinking block).

    python train_nabznote.py --model models/hf/Qwen3.5-0.8B --input dual --name nn-0.8b-dual
"""
import argparse
import os
import json
import math
import random
import time

import torch
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer

from nabzlib import ROOT
from nabznote import SYSTEM, SYSTEM_SINGLE, from_note, user_message

# v2: data/synth_notes_v2. Several dirs, comma-separated (mix): an equal share of each, same total as one corpus.
DIRS = [ROOT / d for d in os.environ.get("NABZ_NOTES_DIR", "data/synth_notes").split(",")]
D = DIRS[0]


def read_asr(tag, i, d=None):
    p = (d or D) / "asr" / tag / f"{i}.txt"
    return p.read_text(encoding="utf-8", errors="replace").strip() if p.is_file() else None


def examples(mode):
    if len(DIRS) == 1:
        return examples_dir(mode, D, "")
    out = []
    for k, d in enumerate(DIRS):
        ex = sorted(examples_dir(mode, d, f"m{k}_"), key=lambda e: e["id"])
        random.Random(100 + k).shuffle(ex)
        out += ex[: len(ex) // len(DIRS)]
    return out


def examples_dir(mode, d, prefix):
    out = []
    for l in (d / "items.jsonl").read_text(encoding="utf-8").splitlines():
        it = json.loads(l)
        a, b = read_asr("ft", it["id"], d), read_asr("base", it["id"], d)
        if mode == "clean":
            msg, system = user_message(it["target"]), SYSTEM_SINGLE
        elif a is None or b is None:
            continue
        elif mode == "single":
            msg, system = user_message(a), SYSTEM_SINGLE
        else:
            msg, system = user_message(a, b), SYSTEM
        out.append({"id": prefix + it["id"], "system": system, "user": msg, "answer": from_note(it["note"])})
    return out


def prompt_text(tok, system, user):
    return tok.apply_chat_template([{"role": "system", "content": system}, {"role": "user", "content": user}],
                                   tokenize=False, add_generation_prompt=True, enable_thinking=False)


def encode(tok, ex, max_len):
    p = tok(prompt_text(tok, ex["system"], ex["user"]), add_special_tokens=False)["input_ids"]
    a = tok(ex["answer"] + "<|im_end|>\n", add_special_tokens=False)["input_ids"]
    ids = (p + a)[:max_len]
    labels = ([-100] * len(p) + a)[:max_len]
    return ids, labels


def batches(data, bs, pad, shuffle=True):
    idx = list(range(len(data)))
    if shuffle:
        random.shuffle(idx)
    # bucket by length inside chunks of 50 batches to cut padding
    chunks = [idx[i:i + bs * 50] for i in range(0, len(idx), bs * 50)]
    for ch in chunks:
        ch.sort(key=lambda i: len(data[i][0]))
        bl = [ch[i:i + bs] for i in range(0, len(ch), bs)]
        if shuffle:
            random.shuffle(bl)
        for b in bl:
            L = -(-max(len(data[i][0]) for i in b) // 64) * 64  # few distinct shapes: kernels and cache reuse
            ids = torch.full((len(b), L), pad)
            lab = torch.full((len(b), L), -100)
            att = torch.zeros((len(b), L), dtype=torch.long)
            for r, i in enumerate(b):
                x, y = data[i]
                ids[r, :len(x)] = torch.tensor(x)
                lab[r, :len(y)] = torch.tensor(y)
                att[r, :len(x)] = 1
            yield ids, lab, att


def answer_loss(model, ids, lab, att):
    """Cross-entropy on the answer tokens only, computing logits just for the answer span: the 248k-entry
    vocabulary makes full-sequence logits the largest tensor in training."""
    ids, lab, att = ids.cuda(), lab.cuda(), att.cuda()
    first = int((lab != -100).float().argmax(1).min())
    pos = torch.arange(max(first - 1, 0), ids.shape[1] - 1, device=ids.device)
    logits = model(input_ids=ids, attention_mask=att, logits_to_keep=pos).logits
    tgt = lab[:, pos + 1]
    return torch.nn.functional.cross_entropy(logits.float().reshape(-1, logits.shape[-1]), tgt.reshape(-1),
                                             ignore_index=-100, reduction="sum"), int((tgt != -100).sum())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--input", choices=["dual", "single", "clean"], default="dual")
    ap.add_argument("--name", required=True)
    ap.add_argument("--epochs", type=float, default=2)
    ap.add_argument("--bs", type=int, default=8)
    ap.add_argument("--accum", type=int, default=2)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--rank", type=int, default=32)
    ap.add_argument("--max-len", type=int, default=1024)
    ap.add_argument("--val", type=int, default=300)
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()
    random.seed(args.seed)
    torch.manual_seed(args.seed)
    out = ROOT / "checkpoints" / args.name
    out.mkdir(parents=True, exist_ok=True)
    log = open(out / "train_log.txt", "a", encoding="utf-8")

    def say(s):
        print(s, flush=True)
        log.write(s + "\n")
        log.flush()

    tok = AutoTokenizer.from_pretrained(args.model)
    exs = examples(args.input)
    random.Random(0).shuffle(exs)  # the same val split for every mode
    val_ids = {e["id"] for e in sorted(exs, key=lambda e: e["id"])[-args.val:]}
    train = [e for e in exs if e["id"] not in val_ids][: args.limit]
    val = [e for e in exs if e["id"] in val_ids]
    (out / "val_ids.json").write_text(json.dumps(sorted(val_ids)), encoding="utf-8")
    tr = [encode(tok, e, args.max_len) for e in train]
    va = [encode(tok, e, args.max_len) for e in val]
    lens = sorted(len(x) for x, _ in tr)
    say(f"{args.name}: {len(tr)} train, {len(va)} val, input={args.input}; tokens median {lens[len(lens)//2]}, "
        f"max {lens[-1]}; answer tokens median {sorted(sum(1 for t in y if t != -100) for _, y in tr)[len(tr)//2]}")

    # Windows' driver pages GPU memory to system RAM instead of failing, which makes the caching allocator grow
    # until training crawls; a hard cap makes it free and reuse its cache instead.
    torch.cuda.set_per_process_memory_fraction(0.85)
    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=torch.bfloat16).cuda()
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(r=args.rank, lora_alpha=2 * args.rank, lora_dropout=0.05,
                                             target_modules="all-linear", task_type="CAUSAL_LM"))
    ntrain = sum(p.numel() for p in model.parameters() if p.requires_grad)
    say(f"LoRA r={args.rank}: {ntrain / 1e6:.1f}M trainable parameters")
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=args.lr, weight_decay=0.0)
    steps = math.ceil(len(tr) / args.bs * args.epochs / args.accum)
    warm = max(10, steps // 20)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1, (s + 1) / warm) * 0.5 * (1 + math.cos(math.pi * min(1, s / steps))))
    pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id

    def evaluate():
        model.eval()
        tot = n = 0
        with torch.no_grad():
            for ids, lab, att in batches(va, args.bs, pad, shuffle=False):
                l, k = answer_loss(model, ids, lab, att)
                tot += l.item()
                n += k
        model.train()
        return tot / n

    say(f"step 0 val_loss {evaluate():.4f}; {steps} optimizer steps")
    model.train()
    step = micro = 0
    t0 = time.time()
    run = 0.0
    ep = 0
    while step < steps:
        for ids, lab, att in batches(tr, args.bs, pad):
            l, k = answer_loss(model, ids, lab, att)
            loss = l / max(k, 1) / args.accum
            loss.backward()
            run += loss.item()
            micro += 1
            if micro % args.accum:
                continue
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            step += 1
            if step % 25 == 0:
                say(f"step {step}/{steps} loss {run / 25:.4f} lr {sched.get_last_lr()[0]:.2e} {time.time() - t0:.0f}s")
                run = 0.0
            if step % 200 == 0 or step == steps:
                say(f"step {step} val_loss {evaluate():.4f}")
            if step >= steps:
                break
        ep += 1
    model.save_pretrained(out / "adapter")
    merged = model.merge_and_unload()
    merged.save_pretrained(out / "merged", safe_serialization=True)
    tok.save_pretrained(out / "merged")
    (out / "args.json").write_text(json.dumps(vars(args), indent=1), encoding="utf-8")
    say(f"saved {out}; {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
