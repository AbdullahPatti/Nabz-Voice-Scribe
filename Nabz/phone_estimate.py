"""Estimated seconds per note on the Pixel 8 Pro, from each note's own token counts and the throughput measured on
that phone (RUN_NOTES "Phone test" sections, llama-bench -p 400 -n 360 -t 4):

    seconds = prompt_tokens / prompt_tps + generated_tokens / gen_tps        (cold start, no prompt cache)

This is an estimate, not a phone measurement: llama-bench throughput at 400/360 tokens is applied to shorter or
longer prompts, and Q4_K_M throughput stands in for Q4_0 at 0.8B/2B (at 4B, Q4_0 was 1.5x faster than Q4_K_M, so
this errs slow). Token counts come from the note files (llama-server 'timings', or the HF tokenizer for
eval_nabznote.py runs, which use the same tokenizer).

    python phone_estimate.py --runs avx2_ft-s250-q8_ur_t4__nn-0.8b-dual:0.8b avx2_ft-s250-q8_ur_t4__qwen35-4b-q40-cap:4b-q40
"""
import argparse
import json

from nabzlib import RESULTS

# prompt t/s, generation t/s on the Pixel 8 Pro, 4 threads (results/phone/google-pixel-8-pro-llm.txt)
PHONE = {"0.8b": (141.4, 34.1), "2b": (69.4, 14.1), "4b-q40": (37.9, 7.3), "4b-q4km": (20.7, 5.3),
         "4b-iq3m": (4.6, 2.8)}


def pct(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True, help="run_dir:size, size one of " + ", ".join(PHONE))
    ap.add_argument("--budget", type=float, default=30.0)
    args = ap.parse_args()
    print("| run | phone model | notes | prompt tok (median) | generated tok (median / p90) | est. s per note (median / p90) | within 30 s |")
    print("|---|---|---|---|---|---|---|")
    for spec in args.runs:
        run, size = spec.rsplit(":", 1)
        pp, tg = PHONE[size]
        rows = []
        for f in sorted((RESULTS / "notes" / run).glob("*/*.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            t = d.get("timings") or {}
            pn, gn = t.get("prompt_n"), t.get("predicted_n")
            if pn is None or gn is None:
                continue
            rows.append((pn, gn, pn / pp + gn / tg))
        if not rows:
            print(f"| {run} | {size} | 0 | | | | |")
            continue
        s = [r[2] for r in rows]
        print(f"| {run} | {size} | {len(rows)} | {pct([r[0] for r in rows], 50)} | {pct([r[1] for r in rows], 50)} / "
              f"{pct([r[1] for r in rows], 90)} | {pct(s, 50):.1f} / {pct(s, 90):.1f} | "
              f"{sum(x <= args.budget for x in s)}/{len(s)} |")


if __name__ == "__main__":
    main()
