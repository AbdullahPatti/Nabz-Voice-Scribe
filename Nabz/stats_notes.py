"""Paired comparison of two note runs on the same clips, with clip-level bootstrap confidence intervals.

With 13 or 26 clips, a difference of a few medicines can be noise. For each metric this prints both means, the
difference, a 95% CI from 10,000 paired bootstrap resamples of clips, and an exact two-sided sign test on the clips
where the runs differ. Reads results/note_scores.csv (run score_note.py first).

    python stats_notes.py --a avx2_ft-s250-q8_ur_t4__nn-0.8b-dual --b avx2_ft-s250-q8_ur_t4__qwen35-4b-q40-cap --group test
"""
import argparse
import random
from math import comb

from nabzlib import RESULTS, read_csv

GROUPS = {"dev": ["hadi"], "test": ["merab-haroon", "nouman-tanveer"], "all": ["hadi", "merab-haroon", "nouman-tanveer"]}
METRICS = ["med_recall", "strength_recall", "neg_recall", "extra_meds", "avoid_violations", "neg_flips"]


def sign_test(wins, losses):
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def compare(a, b, group, metrics=METRICS, n_boot=10000, seed=0):
    rows = read_csv(RESULTS / "note_scores.csv")
    sp = GROUPS[group]
    ra = {(r["speaker"], r["clip"]): r for r in rows if r["run"] == a and r["speaker"] in sp}
    rb = {(r["speaker"], r["clip"]): r for r in rows if r["run"] == b and r["speaker"] in sp}
    keys = sorted(set(ra) & set(rb))
    out = []
    rng = random.Random(seed)
    for m in metrics:
        pairs = [(float(ra[k][m]), float(rb[k][m])) for k in keys if ra[k][m] not in ("", None) and rb[k][m] not in ("", None)]
        if not pairs:
            continue
        agg = (lambda xs: sum(xs) / len(xs)) if m.endswith("recall") else sum
        da = [x - y for x, y in pairs]
        boots = sorted(agg([da[rng.randrange(len(da))] for _ in da]) for _ in range(n_boot))
        out.append({"metric": m, "clips": len(pairs), "a": agg([x for x, _ in pairs]), "b": agg([y for _, y in pairs]),
                    "diff": agg(da), "lo": boots[int(0.025 * n_boot)], "hi": boots[int(0.975 * n_boot) - 1],
                    "a_better": sum(d > 0 for d in da), "b_better": sum(d < 0 for d in da),
                    "p_sign": sign_test(sum(d > 0 for d in da), sum(d < 0 for d in da))})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--group", default="test", choices=list(GROUPS))
    args = ap.parse_args()
    print(f"A = {args.a}\nB = {args.b}\n{args.group} speakers; recall metrics are clip means, counts are sums\n")
    print("| metric | clips | A | B | A - B | 95% CI | clips A better / B better | sign test p |")
    print("|---|---|---|---|---|---|---|---|")
    for r in compare(args.a, args.b, args.group):
        f = (lambda v: f"{v:.0%}") if r["metric"].endswith("recall") else (lambda v: f"{v:g}")
        print(f"| {r['metric']} | {r['clips']} | {f(r['a'])} | {f(r['b'])} | {f(r['diff'])} | [{f(r['lo'])}, {f(r['hi'])}] "
              f"| {r['a_better']} / {r['b_better']} | {r['p_sign']:.3f} |")


if __name__ == "__main__":
    main()
