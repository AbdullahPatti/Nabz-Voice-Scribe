"""Deployment-parity check: run a Nabz-Note GGUF through llama-server exactly as the phone app does
(app/pipeline.py: raw ChatML prompt, greedy, stop at <|im_end|>) on the real clips' whisper.cpp transcripts.

Starts llama-server itself (GPU by default for speed; --cpu 4 to time it on 4 CPU threads), writes notes where
score_note.py reads them, and appends timings to results/note_runs.csv.

    python eval_nabznote_gguf.py --gguf models/nabz-note/nabz-note-0.8b-q4_0.gguf --tag nn-0.8b-dual-q40 \
        --source avx2_ft-s250-q8_ur_t4 --witness avx2_base-q8_ur_t4
"""
import argparse
import json
import subprocess
import time
import urllib.request

from app.pipeline import CHATML
from nabzlib import RESULTS, ROOT, append_csv, read_manifest, read_reference
from nabznote import SYSTEM, SYSTEM_SINGLE, lexicon_grammar, to_note, user_message
from run_note import FIELDS

SERVER = ROOT / "llama.cpp/build/bin/llama-server.exe"
URL = "http://127.0.0.1:8082"


def up():
    try:
        urllib.request.urlopen(URL + "/health", timeout=2)
        return True
    except OSError:
        return False


def text_of(source, c):
    if source == "ref":
        return read_reference(c["speaker"], c["clip"])
    p = RESULTS / "asr" / source / c["speaker"] / f"{c['clip']}.txt"
    return p.read_text(encoding="utf-8", errors="replace").strip() if p.is_file() else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gguf", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--witness")
    ap.add_argument("--single", action="store_true", help="A only (single/clean models)")
    ap.add_argument("--cpu", type=int, help="run on this many CPU threads instead of the GPU")
    ap.add_argument("--lex", action="store_true", help="'+lex' variant: M lines constrained to lexicon.txt (GBNF)")
    ap.add_argument("--speakers", nargs="+", help="only these speakers (dev runs before the choice)")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    grammar = lexicon_grammar(l.strip() for l in (ROOT / "lexicon.txt").read_text(encoding="utf-8").splitlines()
                              if l.strip() and not l.startswith("#")) if args.lex else None
    dev = ["-t", str(args.cpu), "-ngl", "0"] if args.cpu else ["-ngl", "99"]
    srv = subprocess.Popen([str(SERVER), "-m", str(ROOT / args.gguf), "-c", "2048", "--port", "8082", *dev],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        t0 = time.time()
        while not up():
            if srv.poll() is not None or time.time() - t0 > 120:
                raise SystemExit("llama-server did not start")
            time.sleep(1)
        n = 0
        for c in read_manifest():
            if c["clip"].startswith("conv_") or (args.speakers and c["speaker"] not in args.speakers):
                continue
            a = text_of(args.source, c)
            if not a:
                continue
            out = RESULTS / "notes" / f"{args.source}__{args.tag}" / c["speaker"] / f"{c['clip']}.json"
            if out.exists() and not args.force:
                continue
            if args.single:
                b, system, msg = None, SYSTEM_SINGLE, user_message(a)
            else:
                b = text_of(args.witness, c) if args.witness else a
                system, msg = SYSTEM, user_message(a, b)
            body = {"prompt": CHATML.format(system=system, user=msg), "n_predict": 400, "temperature": 0,
                    "cache_prompt": False, "stop": ["<|im_end|>"]}
            if grammar:
                body["grammar"] = grammar
            req = urllib.request.Request(URL + "/completion", data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
            t1 = time.perf_counter()
            with urllib.request.urlopen(req, timeout=600) as r:
                resp = json.loads(r.read().decode("utf-8"))
            wall = time.perf_counter() - t1
            raw = resp.get("content", "").strip()
            tm = resp.get("timings", {})
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps({"transcript": a, "witness": b, "raw": raw, "note": to_note(raw), "timings": tm},
                                      indent=2, ensure_ascii=False), encoding="utf-8")
            append_csv(RESULTS / "note_runs.csv", {
                "source": args.source, "model_tag": args.tag, "speaker": c["speaker"], "clip": c["clip"],
                "type": c["type"], "input_chars": len(a), "wall_s": round(wall, 2),
                "prompt_tokens": tm.get("prompt_n", ""), "gen_tokens": tm.get("predicted_n", ""),
                "prompt_ms": round(tm.get("prompt_ms", 0)), "gen_ms": round(tm.get("predicted_ms", 0)),
                "json_parsed": True, "server_rss_mb": ""}, FIELDS)
            n += 1
        print(f"{n} notes written for {args.source}__{args.tag}")
    finally:
        srv.terminate()
        srv.wait(30)


if __name__ == "__main__":
    main()
