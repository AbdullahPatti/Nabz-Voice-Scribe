"""Run a Nabz-Note checkpoint on the real clips and write notes where score_note.py and rerun_tables.py read them.

Inputs per clip, as on the phone:
  --source avx2_ft-s250-q8_ur_t4 --witness avx2_base-q8_ur_t4     A = fine-tuned ASR, B = stock base (dual models)
  --source avx2_ft-s250-q8_ur_t4                                  A only (single and clean models)
  --source ref                                                    A = (B =) the reference transcript

Greedy decoding, no thinking block, at most 400 new tokens. The NabzNote output is converted to the JSON note
(nabznote.to_note), so every note is schema-valid by construction; the raw text is kept in the file.

    python eval_nabznote.py --ckpt checkpoints/nn-0.8b-dual/merged --tag nn-0.8b-dual --source avx2_ft-s250-q8_ur_t4 --witness avx2_base-q8_ur_t4
"""
import argparse
import json
import time

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from nabzlib import RESULTS, read_manifest, read_reference
from nabznote import SYSTEM, SYSTEM_SINGLE, to_note, user_message


def transcript(source, c):
    if source == "ref":
        return read_reference(c["speaker"], c["clip"])
    p = RESULTS / "asr" / source / c["speaker"] / f"{c['clip']}.txt"
    return p.read_text(encoding="utf-8", errors="replace").strip() if p.is_file() else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--witness")
    ap.add_argument("--speakers", nargs="+")
    ap.add_argument("--bs", type=int, default=8)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    tok = AutoTokenizer.from_pretrained(args.ckpt)
    tok.padding_side = "left"
    model = AutoModelForCausalLM.from_pretrained(args.ckpt, dtype=torch.bfloat16).cuda().eval()
    dual = args.witness is not None or (args.source == "ref" and "dual" in args.tag)
    jobs = []
    for c in read_manifest():
        if c["clip"].startswith("conv_") or (args.speakers and c["speaker"] not in args.speakers):
            continue
        a = transcript(args.source, c)
        if not a:
            continue
        b = transcript(args.witness, c) if args.witness else (a if dual else None)
        out = RESULTS / "notes" / f"{args.source}__{args.tag}" / c["speaker"] / f"{c['clip']}.json"
        if out.exists() and not args.force:
            continue
        msg = user_message(a, b if dual else None)
        prompt = tok.apply_chat_template([{"role": "system", "content": SYSTEM if dual else SYSTEM_SINGLE},
                                          {"role": "user", "content": msg}],
                                         tokenize=False, add_generation_prompt=True, enable_thinking=False)
        jobs.append((out, a, b, prompt))
    end = tok.convert_tokens_to_ids("<|im_end|>")
    for i in range(0, len(jobs), args.bs):
        chunk = jobs[i:i + args.bs]
        enc = tok([j[3] for j in chunk], return_tensors="pt", padding=True, add_special_tokens=False).to("cuda")
        t0 = time.perf_counter()
        with torch.no_grad():
            gen = model.generate(**enc, max_new_tokens=400, do_sample=False, eos_token_id=end, pad_token_id=tok.pad_token_id)
        wall = (time.perf_counter() - t0) / len(chunk)
        for (out, a, b, prompt), g in zip(chunk, gen[:, enc["input_ids"].shape[1]:]):
            ids = [t for t in g.tolist() if t not in (end, tok.pad_token_id)]
            raw = tok.decode(ids, skip_special_tokens=True).strip()
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps({"transcript": a, "witness": b, "raw": raw, "note": to_note(raw),
                                       "timings": {"prompt_n": len(tok(prompt, add_special_tokens=False)["input_ids"]),
                                                   "predicted_n": len(ids), "gpu_wall_s": round(wall, 2)}},
                                      indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{len(jobs)} notes written for {args.source}__{args.tag}")


if __name__ == "__main__":
    main()
