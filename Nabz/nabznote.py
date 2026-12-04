"""NabzNote: a compact line format for the clinical note, and its exact conversion to the capped JSON schema.

On a phone the note writer's time is almost all generation (RUN_NOTES, phone sections), and JSON spends most of its
tokens on keys, quotes and braces. NabzNote writes one fact per line with a one-letter tag:

    P female 34                 patient: sex, age (or -)
    C fever|3 days              complaint|duration (duration may be -)
    N bleeding                  negative (the note gets "no bleeding")
    F platelets 95,000          finding
    A penicillin                allergy
    M Panadol|-|2 tablets|three times daily|-|-     name|strength|dose|frequency|duration|instructions
    X Brufen                    drug to avoid
    I CBC                       investigation
    D drink plenty of water     advice
    U after 1 week              follow-up

to_note() turns it into the JSON note that score_note.py and the app read; from_note() is the inverse for training
targets. Both are tested in the __main__ block on the synthetic corpus (round trip must be exact).

The system prompt and user message used for training and inference are here too, so both sides use the same text.
"""
import json
import re

SYSTEM = ("You are Nabz, a clinical scribe for Pakistani OPDs. Two speech recognisers transcribed the same Roman-Urdu "
          "dictation. A is usually better at drug names and numbers but sometimes invents them; B is independent. "
          "Write the note in NabzNote lines. Only facts that were said.")
SYSTEM_SINGLE = ("You are Nabz, a clinical scribe for Pakistani OPDs. A speech recogniser transcribed a Roman-Urdu "
                 "dictation. Write the note in NabzNote lines. Only facts that were said.")

LIST_TAGS = {"N": "negatives", "F": "findings", "A": "allergies", "X": "drugs_to_avoid",
             "I": "investigations_ordered", "D": "advice"}
MED_FIELDS = ["name", "strength", "dose", "frequency", "duration", "instructions"]
CAP = 10


def user_message(a, b=None):
    a = " ".join((a or "").split())
    if b is None:
        return "A: " + a
    return "A: " + a + "\nB: " + " ".join((b or "").split())


def _v(x):
    return "-" if x in (None, "") else str(x).replace("|", "/").replace("\n", " ").strip()


def _n(x):
    x = (x or "").strip()
    return None if x in ("", "-") else x


def from_note(note):
    pt = note.get("patient") or {}
    lines = [f"P {pt.get('sex') or 'unknown'} {_v(pt.get('age_years'))}"]
    for c in note.get("complaints") or []:
        lines.append(f"C {_v(c.get('symptom'))}|{_v(c.get('duration'))}")
    for x in note.get("negatives") or []:
        lines.append("N " + _v(re.sub(r"^no\s+", "", x, flags=re.I)))
    for tag in ("F", "A"):
        for x in note.get(LIST_TAGS[tag]) or []:
            lines.append(f"{tag} {_v(x)}")
    for m in note.get("medications") or []:
        lines.append("M " + "|".join(_v(m.get(k)) for k in MED_FIELDS))
    for tag in ("X", "I", "D"):
        for x in note.get(LIST_TAGS[tag]) or []:
            lines.append(f"{tag} {_v(x)}")
    if note.get("follow_up"):
        lines.append("U " + _v(note["follow_up"]))
    return "\n".join(lines)


def to_note(text):
    """Never raises: unknown lines are dropped, lists are capped at 10, so the result always fits the schema."""
    note = {"patient": {"sex": "unknown", "age_years": None}, "complaints": [], "negatives": [], "findings": [],
            "allergies": [], "medications": [], "drugs_to_avoid": [], "investigations_ordered": [], "advice": [],
            "follow_up": None}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if len(line) < 2 or line[1] != " ":
            continue
        tag, body = line[0], line[2:].strip()
        if not body:
            continue
        if tag == "P":
            parts = body.split()
            sex = parts[0].lower() if parts else "unknown"
            note["patient"]["sex"] = sex if sex in ("male", "female") else "unknown"
            if len(parts) > 1 and parts[1].isdigit():
                note["patient"]["age_years"] = int(parts[1])
        elif tag == "C" and len(note["complaints"]) < CAP:
            s, _, d = body.partition("|")
            if _n(s):
                note["complaints"].append({"symptom": s.strip(), "duration": _n(d)})
        elif tag == "N" and len(note["negatives"]) < CAP:
            note["negatives"].append("no " + body)
        elif tag == "M" and len(note["medications"]) < CAP:
            f = (body.split("|") + ["-"] * 6)[:6]
            if _n(f[0]):
                note["medications"].append({k: _n(v) for k, v in zip(MED_FIELDS, f)})
        elif tag in LIST_TAGS and len(note[LIST_TAGS[tag]]) < CAP:
            note[LIST_TAGS[tag]].append(body)
        elif tag == "U":
            note["follow_up"] = body
    return note


def lexicon_grammar(names):
    """GBNF for llama.cpp: NabzNote lines where an M line can only name a drug from the lexicon. Every other line is
    free text. Used by the '+lex' variant (RUN_NOTES, Nabz-Note protocol addendum)."""
    def q(x):
        return '"' + x.replace("\\", "\\\\").replace('"', '\\"') + '"'
    drugs = " | ".join(q(n) for n in sorted(set(names), key=lambda n: (-len(n), n)))
    return "\n".join([
        r'root  ::= line ("\n" line)* "\n"?',
        r'line  ::= mline | oline',
        r'mline ::= "M " drug "|" fld "|" fld "|" fld "|" fld "|" fld',
        r'oline ::= [PCNFAXIDU] " " [^\n]*',
        r'fld   ::= [^|\n]*',
        "drug  ::= " + drugs])


if __name__ == "__main__":
    from nabzlib import ROOT
    n = 0
    for l in (ROOT / "data/synth_notes/items.jsonl").read_text(encoding="utf-8").splitlines():
        note = json.loads(l)["note"]
        back = to_note(from_note(note))
        assert back == note, (note, from_note(note), back)
        n += 1
    print(f"round trip exact on {n} notes")
    print(from_note(note))
