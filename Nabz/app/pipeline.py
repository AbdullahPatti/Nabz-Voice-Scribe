"""Nabz Scribe pipeline: one dictation (16 kHz mono WAV) in, a checked clinical note out. Runs on the phone
(Termux) and on a PC with the same code; only the binary and model paths differ (app/config.json).

    1. ASR pair (whisper.cpp): A = Whisper base fine-tuned on synthetic Roman-Urdu dictations, B = stock base,
       the independent witness.
    2. Note writer (llama-server, kept loaded): Nabz-Note reads A and B and writes NabzNote lines, which become
       the JSON note (nabznote.to_note).
    3. Grounding (grounding.py): anything the note writer wrote that is not heard in A or B is removed (medicines,
       complaints, tests, advice, follow-up), repeated lines are merged, and drugs and symptoms that were said but
       left out are added.
    4. Safety gate, no model: every medicine must be a lexicon drug, said in A and heard in B, otherwise it is
       flagged for the doctor; a medicine followed by a negation in the transcript is moved to "avoid - confirm".
       Nothing is auto-accepted that the gate flags.

Standard library only, so it runs in Termux's Python without pip.
"""
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))  # nabzlib, nabznote, drug_check, negation_guard live one level up

from complaint_guard import guard as complaint_guard  # noqa: E402
from drug_check import in_lexicon, load_lexicon  # noqa: E402
from grounding import ambiguous, ground, symptom_forms  # noqa: E402
from nabzlib import find_term  # noqa: E402
from nabznote import SYSTEM, SYSTEM_SINGLE, lexicon_grammar, to_note, user_message  # noqa: E402
from negation_guard import negated  # noqa: E402

CHATML = ("<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\n{user}<|im_end|>\n"
          "<|im_start|>assistant\n<think>\n\n</think>\n\n")


def load_cfg():
    return json.loads((HERE / "config.json").read_text(encoding="utf-8"))


class Pipeline:
    def __init__(self, cfg=None):
        self.cfg = cfg or load_cfg()
        root = (HERE / self.cfg.get("root", "..")).resolve()
        self.p = lambda k: str((root / self.cfg[k]).resolve()) if not Path(self.cfg[k]).is_absolute() else self.cfg[k]
        self.lex = load_lexicon(Path(self.p("lexicon")))
        names = [l.strip() for l in Path(self.p("lexicon")).read_text(encoding="utf-8").splitlines()
                 if l.strip() and not l.startswith("#")]
        self.names = names
        self.grammar = lexicon_grammar(names) if self.cfg.get("lex_grammar") else None

    def asr(self, model_key, wav):
        t0 = time.perf_counter()
        out = subprocess.run([self.p("whisper_cli"), "-m", self.p(model_key), "-f", str(wav), "-t",
                              str(self.cfg.get("threads", 4)), "-l", "ur", "-nt"],
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
        text = " ".join(l.strip() for l in out.stdout.splitlines() if l.strip())
        return text, time.perf_counter() - t0

    def write_note(self, a, b):
        dual = self.cfg.get("note_input", "dual") == "dual"   # "single": the note writer reads A only
        prompt = CHATML.format(system=SYSTEM if dual else SYSTEM_SINGLE, user=user_message(a, b if dual else None))
        body = {"prompt": prompt, "n_predict": 400, "temperature": 0, "cache_prompt": True,
                "stop": ["<|im_end|>"]}
        if self.grammar:
            body["grammar"] = self.grammar
        req = urllib.request.Request(self.cfg["llama_url"].rstrip("/") + "/completion",
                                     data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=600) as r:
            resp = json.loads(r.read().decode("utf-8"))
        return resp.get("content", "").strip(), time.perf_counter() - t0, resp.get("timings", {})

    def gate(self, note, a, b):
        """Returns the note plus a review list: one entry per medicine with ok / reasons, and one per item the
        grounding step removed (not heard) or added (heard, missed by the note writer)."""
        note, grounded = ground(note, a, b, self.names)
        added = {r["name"] for r in grounded if r["status"] == "added"}
        review, keep = [r for r in grounded if r["name"] not in added], []
        for m in note["medications"]:
            name = m.get("name") or ""
            said, neg, evidence = negated(a, name)
            if not neg:
                said, neg, evidence = negated(b, name)
            reasons = ["missing from the note writer's note, heard in both transcripts: add the dose"] if name in added else []
            if not in_lexicon(name, self.lex):
                reasons.append("not in drug list")
            if not find_term(a, [name]):
                reasons.append("not found in transcript")
            if not find_term(b, [name]):
                reasons.append("witness did not hear it")
            if neg:
                note["drugs_to_avoid"].append(f"{name} (said with a negation - confirm)")
                review.append({"name": name, "status": "moved to avoid", "reasons": ["negation: " + evidence]})
                continue
            keep.append(m)
            review.append({"name": name, "status": "flagged" if reasons else "ok", "reasons": reasons})
        note["medications"] = keep
        note, moved = complaint_guard(note, a, lambda sym: ambiguous(a, symptom_forms(sym) or []))
        for sym, ev in moved:   # tell the doctor why it moved, as for medicines
            note["negatives"] = [f"{x} (moved from complaints: \"{ev}\" - confirm)" if x == "no " + sym else x
                                 for x in note["negatives"]]
            review.append({"name": sym, "status": "complaint moved to negatives", "reasons": ["negation: " + ev]})
        note["negatives"] = list(dict.fromkeys(note["negatives"]))
        note["drugs_to_avoid"] = list(dict.fromkeys(note["drugs_to_avoid"]))
        return note, review

    def run(self, wav):
        t0 = time.perf_counter()
        a, ta = self.asr("asr_primary", wav)
        b, tb = self.asr("asr_witness", wav)
        raw, tn, timings = self.write_note(a, b)
        note, review = self.gate(to_note(raw), a, b)
        return {"transcript": a, "witness": b, "raw": raw, "note": note, "review": review,
                "seconds": {"asr_primary": round(ta, 1), "asr_witness": round(tb, 1), "note": round(tn, 1),
                            "total": round(time.perf_counter() - t0, 1)},
                "llm": {k: timings.get(k) for k in ("prompt_n", "prompt_per_second", "predicted_n", "predicted_per_second")}}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(Pipeline().run(sys.argv[1]), indent=2, ensure_ascii=False))
