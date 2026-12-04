"""Overlap audit: how close is the Nabz-Note training corpus to the real evaluation clips?

synth_notes.py drops any item sharing a 5-word run with refs/. This measures what remains, per real clip:
  max_run        longest run of words shared with any training dictation
  share3/share4  fraction of the clip's word 3-/4-grams that occur anywhere in the training dictations
  near_j3        highest 3-gram Jaccard similarity to a single training dictation
  med_pairs      answer-key (medicine, strength) pairs that occur as a pair in some training note
A generic grammar shares short phrases with any OPD dictation ("bukhar nahi hai"); the question is whether a whole
clip, or its prescription list, was seen. Reads only; writes results/overlap_nabznote.csv.

    python audit_overlap.py
"""
import json
import re
from collections import defaultdict

from nabzlib import RESULTS, ROOT, read_manifest, read_reference, write_csv

D = ROOT / "data/synth_notes"


def words(t):
    return re.findall(r"[a-z0-9]+", t.lower())


def grams(w, n):
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


def main():
    items = [json.loads(l) for l in (D / "items.jsonl").read_text(encoding="utf-8").splitlines()]
    tw = [words(it["target"]) for it in items]
    g3 = [grams(w, 3) for w in tw]
    all3, all4 = set().union(*g3), set().union(*(grams(w, 4) for w in tw))
    index = defaultdict(set)                      # 3-gram -> training items
    for i, g in enumerate(g3):
        for x in g:
            index[x].add(i)
    pairs = {(m["name"].lower(), str(m.get("strength") or "")) for it in items for m in it["note"]["medications"]}
    key = json.loads((ROOT / "answer_key.json").read_text(encoding="utf-8"))
    rows = []
    for c in read_manifest():
        if c["clip"].startswith("conv_"):
            continue
        ref = read_reference(c["speaker"], c["clip"])
        if not ref:
            continue
        w = words(ref)
        r3, r4 = grams(w, 3), grams(w, 4)
        cand = set().union(*(index.get(x, set()) for x in r3)) if r3 else set()
        near = max((len(r3 & g3[i]) / len(r3 | g3[i]) for i in cand), default=0.0)
        run = 0
        for n in range(3, 12):
            if grams(w, n) & set().union(*(grams(tw[i], n) for i in cand)):
                run = n
            else:
                break
        k = key["clips"].get(c["clip"]) or {}
        mp = [(m["name"].lower(), str(m.get("strength") or "")) for m in k.get("meds", [])]
        rows.append({"speaker": c["speaker"], "clip": c["clip"], "words": len(w), "max_run": run,
                     "share3": f"{len(r3 & all3) / max(1, len(r3)):.2f}", "share4": f"{len(r4 & all4) / max(1, len(r4)):.2f}",
                     "near_j3": f"{near:.2f}", "med_pairs_seen": f"{sum(p in pairs for p in mp)}/{len(mp)}"})
    write_csv(RESULTS / "overlap_nabznote.csv", rows, list(rows[0]))
    for r in rows:
        print(r)
    s3 = [float(r["share3"]) for r in rows]
    print(f"clips {len(rows)}; max_run max {max(r['max_run'] for r in rows)}; share3 mean {sum(s3) / len(s3):.2f}; "
          f"near_j3 max {max(float(r['near_j3']) for r in rows):.2f}")


if __name__ == "__main__":
    main()
