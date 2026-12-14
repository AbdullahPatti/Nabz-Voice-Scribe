"""Complaint guard: a symptom the transcript only ever mentions with a negation must not reach the note as a complaint.

The negation guard (negation_guard.py) does this for medicines. Small note writers also flip negated symptoms
("Bukhar nahi, khansi nahi" -> complaints fever, cough). For each complaint in a note, look up the Roman-Urdu words
for that symptom in the synthetic grammar's own table (synth_notes.SYM_EN, plus the English word itself; never the
answer key), find them in transcript A, and if every occurrence is followed by a negation word within 4 tokens in
the same clause, move the complaint to the negatives. No model; meant for the phone app's gate as-is.

It cannot help when ASR dropped the "nahi", or when the note writer names a symptom outside the grammar's table.

    python complaint_guard.py --runs avx2_ft-s250-q8_ur_t4__nn-0.8b-dual ...   # writes results/notes/<run>+cg/
    python complaint_guard.py --selftest
"""
import argparse
import json
import re

from nabzlib import RESULTS
from negation_guard import CLAUSE, NEG

# Copy of synth_notes.SYM_EN, so the phone app needs no grammar code; --selftest checks they are equal.
SYM_EN = {'bukhar': 'fever', 'khansi': 'cough', 'sar dard': 'headache', 'pet dard': 'abdominal pain', 'dast': 'diarrhoea', 'ulti': 'vomiting', 'chakkar': 'dizziness', 'kamzori': 'weakness', 'gala kharab': 'sore throat', 'nazla': 'runny nose', 'zukaam': 'common cold', 'seene mein jalan': 'heartburn', 'kamar dard': 'back pain', 'ghutnon mein dard': 'knee pain', 'saans phoolna': 'shortness of breath', 'kaan dard': 'ear pain', 'aankh lal': 'red eye', 'peshab mein jalan': 'burning urination', 'kharish': 'itching', 'jism par daane': 'skin rash', 'bhook na lagna': 'loss of appetite', 'neend na aana': 'insomnia', 'jodon mein dard': 'joint pain', 'seene mein dard': 'chest pain', 'ghabrahat': 'anxiety', 'sujan': 'swelling', 'balgham': 'sputum', 'qabz': 'constipation', 'khoon aana': 'bleeding', 'thand lagna': 'chills', 'pairon mein sun': 'numbness in feet'}

WINDOW = 4
EN_SYM = {}
for ur, en in SYM_EN.items():
    EN_SYM.setdefault(en.lower(), {en.lower()}).add(ur.lower())


def words_of(text):
    """Lower-case Latin/Urdu word tokens with clause breaks kept as '|'."""
    return re.findall(r"\||[^\W\d_]+", CLAUSE.sub(" | ", (text or "").lower()))


def occurrences(toks, phrase):
    p = phrase.split()
    return [i for i in range(len(toks) - len(p) + 1) if toks[i:i + len(p)] == p], len(p)


def negated_only(transcript, symptom):
    """True if the symptom is said, and every time it is followed by a negation in the same clause."""
    forms = EN_SYM.get(symptom.lower().strip())
    if not forms:
        return False, ""
    toks = words_of(transcript)
    seen = neg = 0
    ev = ""
    for f in forms:
        idx, n = occurrences(toks, f)
        for i in idx:
            seen += 1
            after = []
            for t in toks[i + n:i + n + WINDOW]:
                if t == "|":
                    break
                after.append(t)
            if any(t in NEG for t in after):
                neg += 1
                ev = " ".join(toks[i:i + n] + after)
    return seen > 0 and neg == seen, ev


def guard(note, transcript, unclear=None):
    """unclear(symptom) -> True keeps the complaint (the app passes grounding.ambiguous; the evaluated runs do not)."""
    keep, moved = [], []
    for c in note.get("complaints") or []:
        ok, ev = negated_only(transcript, c.get("symptom") or "")
        if ok and not (unclear and unclear(c.get("symptom") or "")):
            moved.append((c.get("symptom"), ev))
            if len(note["negatives"]) < 10:
                note["negatives"].append("no " + c["symptom"])
        else:
            keep.append(c)
    note["complaints"] = keep
    return note, moved


def recover(note, transcript):
    """Post hoc (added after the test run, README): a grammar symptom the transcript only ever says with a
    negation, and that the note does not mention at all, is added to the negatives."""
    have = " ".join((note.get("negatives") or []) +
                    [c.get("symptom") or "" for c in note.get("complaints") or []]).lower()
    added = []
    for en in EN_SYM:
        if en in have or len(note["negatives"]) >= 10:
            continue
        ok, ev = negated_only(transcript, en)
        if ok:
            note["negatives"].append("no " + en)
            added.append((en, ev))
    return note, added


def selftest():
    n = {"complaints": [{"symptom": "fever", "duration": None}, {"symptom": "cough", "duration": None},
                        {"symptom": "headache", "duration": "2 days"}], "negatives": []}
    out, moved = guard(n, "Bukhar nahi, khansi nahi. Do din se sar dard hai.")
    assert [c["symptom"] for c in out["complaints"]] == ["headache"], out
    assert out["negatives"] == ["no fever", "no cough"], out
    n = {"complaints": [{"symptom": "fever", "duration": None}], "negatives": []}
    assert guard(n, "Bukhar hai. Kal bukhar nahi tha.")[0]["complaints"], "said once without negation: keep"
    assert guard({"complaints": [{"symptom": "dizziness"}], "negatives": []}, "Chakkar nahi aate.")[1]
    n, added = recover({"complaints": [], "negatives": ["no cough"]}, "Bukhar nahi hai, khansi nahi. Sar dard hai.")
    assert n["negatives"] == ["no cough", "no fever"], n
    from synth_notes import SYM_EN as GRAMMAR
    assert SYM_EN == GRAMMAR, "SYM_EN is out of date with synth_notes.py"
    print("selftest ok")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+")
    ap.add_argument("--recover", action="store_true", help="also add unmentioned negated symptoms (post hoc); -> +cgr")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    for run in args.runs:
        total = 0
        for f in sorted((RESULTS / "notes" / run).glob("*/*.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            if not isinstance(d.get("note"), dict):
                continue
            d["note"], moved = guard(d["note"], d.get("transcript") or "")
            d["complaint_guard"] = moved
            total += len(moved)
            if args.recover:
                d["note"], added = recover(d["note"], d.get("transcript") or "")
                d["negatives_recovered"] = added
                total += len(added)
            out = RESULTS / "notes" / (run + ("+cgr" if args.recover else "+cg")) / f.parent.name / f.name
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"{run}: {total} complaints moved / negatives added")


if __name__ == "__main__":
    main()
