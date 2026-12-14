"""Grounding gate: the note may only hold what was actually said. Runs after the note writer, needs no model.

Found on the Pixel 8 Pro (14 Dec 2026, real dictations): the 0.8B note writer invents medicines, repeats the same
medicine line several times, and adds complaints, advice and a follow-up date nobody said. Its training corpus has a
follow-up in 60% of notes and advice in 40%, so it writes them by habit. The old gate only flagged a medicine that
was not heard; the doctor still saw it. This gate removes it instead.

For every item in the note:
  * medicine: kept only if it is heard in transcript A or witness B (same fuzzy match as drug_check.py); duplicates
    are merged. On the 39 recorded clips this kept all 24 right medicines and dropped 29 of 35 wrong ones.
  * a lexicon drug written out in BOTH A and B (strict spelling, nabzlib.written_drugs) that the note lacks is added
    for the doctor to confirm: 12 of 12 such names on the recorded clips were really said (9 prescribed, 3 said
    with "nahi", which the negation guard then moves to "do not give").
  * complaint / negative: kept only if its words (Roman Urdu, Urdu script or English) are in A or B. A complaint
    only ever said with a negation goes to the negatives. Symptoms said and not in the note are added.
  * test, advice, follow-up: kept only if their key words are in A or B.
Everything removed is listed in the review with the reason, so the doctor can see what was left out.

    python grounding.py --selftest
"""
import re

from nabzlib import find_term, skeleton, tokens, written_drugs
from negation_guard import CLAUSE, NEG

# symptom (as the note writer writes it) -> words that say it. Roman Urdu, Urdu script, English. A form matches a
# run of transcript words; a form word of 4+ letters also matches a longer word it starts ("ulti" -> "ultiyan").
SYMPTOMS = {
    "fever": ["bukhar", "bukhaar", "bokhar", "fever", "بخار"],
    "cough": ["khansi", "khaansi", "khasi", "cough", "کھانسی", "کھانسي"],
    "headache": ["sar dard", "sir dard", "sar mein dard", "headache", "سر درد", "سردرد", "سر میں درد"],
    "abdominal pain": ["pet dard", "pait dard", "pet mein dard", "pait mein dard", "pait me dard", "pet me dard",
                       "stomach", "abdominal", "tummy", "پیٹ درد", "پیٹ میں درد"],
    "diarrhoea": ["dast", "loose motion", "diarrh", "diarr", "دست"],
    "vomiting": ["ulti", "ulty", "qai", "vomit", "الٹی", "الٹیاں", "الٹیوں", "قے", "قئے"],
    "nausea": ["matli", "ji matlana", "nausea", "متلی"],
    "dizziness": ["chakkar", "chakar", "dizz", "چکر"],
    "weakness": ["kamzori", "weakness", "kamzoori", "کمزوری"],
    "sore throat": ["gala kharab", "gala dard", "gale dard", "gale mein dard", "gala mein dard", "gale me dard",
                    "gala me dard", "throat", "گلا خراب", "گلے"],
    "runny nose": ["nazla", "naak beh", "runny", "نزلہ"],
    "common cold": ["zukaam", "zukam", "cold", "flu", "زکام", "نزلہ زکام"],
    "heartburn": ["seene mein jalan", "sene mein jalan", "seene me jalan", "heartburn", "acidity", "tezabiyat",
                  "سینے میں جلن", "تیزابیت"],
    "back pain": ["kamar dard", "kamar mein dard", "back pain", "کمر درد", "کمر میں درد"],
    "knee pain": ["ghutnon", "ghutne", "knee", "گھٹنوں", "گھٹنے"],
    "shortness of breath": ["saans phool", "saans", "sans", "breath", "سانس"],
    "ear pain": ["kaan dard", "kaan mein dard", "ear pain", "earache", "کان درد", "کان میں درد"],
    "red eye": ["aankh lal", "aankhen lal", "aankh surkh", "red eye", "آنکھ لال", "آنکھیں لال", "آنکھیں سرخ"],
    "burning urination": ["peshab mein jalan", "peshab", "urine", "پیشاب"],
    "itching": ["kharish", "khujli", "itch", "خارش", "کھجلی"],
    "skin rash": ["daane", "dane", "rash", "دانے"],
    "loss of appetite": ["bhook", "bhuk", "appetite", "بھوک"],
    "insomnia": ["neend", "nind", "sleep", "insomnia", "نیند"],
    "joint pain": ["jodon", "joron", "joint", "جوڑوں", "جوڑ"],
    "chest pain": ["seene mein dard", "sene mein dard", "chest", "سینے میں درد"],
    "anxiety": ["ghabrahat", "ghabrahat", "anxiety", "گھبراہٹ"],
    "swelling": ["sujan", "soojan", "swelling", "سوجن"],
    "sputum": ["balgham", "sputum", "بلغم"],
    "constipation": ["qabz", "constipation", "قبض"],
    "bleeding": ["khoon aa", "khoon nikal", "bleed", "خون آ", "خون نکل"],
    "chills": ["thand lag", "kapkapi", "chills", "ٹھنڈ لگ", "کپکپی"],
    "numbness in feet": ["pairon mein sun", "pair sun", "numb", "پیروں میں سن"],
    "body ache": ["jism mein dard", "badan dard", "body ache", "جسم میں درد", "بدن درد"],
}
# Tests and advice: the key words in a note item (English, as written) -> words that say them.
TESTS = {
    "cbc": ["cbc", "blood test", "khoon ka test", "سی بی سی"], "x-ray": ["x-ray", "xray", "x ray", "ایکسرے", "ایکس رے"],
    "urine": ["urine", "peshab", "پیشاب"], "sugar": ["sugar", "شوگر"], "hba1c": ["teen mahine", "hba1c", "تین مہینے"],
    "lft": ["lft", "liver", "ایل ایف ٹی"], "ultrasound": ["ultrasound", "الٹراساؤنڈ", "الٹرا ساؤنڈ"],
    "ecg": ["ecg", "ای سی جی"], "typhoid": ["typhoid", "ٹائیفائیڈ", "ٹائفائیڈ"],
}
ADVICE = {
    "water": ["paani", "pani", "water", "پانی"], "rest": ["aaram", "araam", "rest", "آرام"],
    "fried": ["tali", "oily", "fried", "تلی"], "salt": ["namak", "salt", "نمک"],
    "sugar": ["cheeni", "meetha", "sugar", "چینی", "میٹھا"], "exercise": ["warzish", "walk", "sair", "exercise", "ورزش", "سیر"],
    "dairy": ["doodh", "dahi", "milk", "دودھ", "دہی"], "smoking": ["cigarette", "smoking", "سگریٹ"],
    "gargle": ["garare", "gargle", "غرارے"],
}
FOLLOW = ["dobara", "dubara", "dobaara", "wapas", "follow", "check up", "checkup", "dikhayein", "dikhaen", "aayein",
          "ہفتے بعد", "دن بعد", "دوبارہ", "دبارہ", "واپس", "دکھائیں", "آئیں"]

WORD = re.compile(r"[^\W_]+")


def words(text):
    """Lower-case word tokens with clause breaks kept as '|' (Latin and Urdu script)."""
    return re.findall(r"\||[^\W_]+", CLAUSE.sub(" | ", (text or "").lower()))


# endings a form word may take and still count as that word ("ulti" -> "ultiyan", "vomit" -> "vomiting"); any other
# longer word only counts as "maybe said" ("Sar dastra", a misheard "sar dard", must not become diarrhoea)
SUFFIXES = {"", "an", "yan", "iyan", "on", "ein", "en", "ing", "s", "es", "ed", "y", "ies", "oea", "hoea", "hea", "ness"}
# words before a symptom that negate it ("no fever", "na hi bukhar") or make it a condition ("jab bukhar ho": the
# instruction "when there is fever", not a complaint)
PRE_NEG = {"no", "not", "without", "denies", "nor", "na"}
PRE_COND = {"jab", "agar", "if", "when", "جب", "اگر"}


def _match(tok, f):
    return tok == f or (len(f) >= 4 and tok.startswith(f))


def _exact(tok, f):
    return tok[len(f):] in SUFFIXES if tok.startswith(f) else False


def find_form(toks, form):
    """Start indices where the words of `form` occur in toks, and the form's length in words."""
    f = WORD.findall(form.lower())
    if not f:
        return [], 0
    return [i for i in range(len(toks) - len(f) + 1) if all(_match(toks[i + j], f[j]) for j in range(len(f)))], len(f)


def heard(text, forms):
    toks = words(text)
    return any(find_form(toks, f)[0] for f in forms)


CONJ = {"aur", "ya", "or", "and", "اور", "یا"}


def starts_symptom(toks, i):
    """True if some symptom of the table starts at word i."""
    for forms in SYMPTOMS.values():
        for f in forms:
            fw = WORD.findall(f.lower())
            if i + len(fw) <= len(toks) and all(_match(toks[i + j], fw[j]) for j in range(len(fw))):
                return True
    return False


def ambiguous(text, forms, window=4):
    """True if the only negation after the symptom comes after another symptom that no "aur"/"ya" joins to it:
    "pet dard aur dast bukhar nahi hai" denies the fever, and the pain is most likely a complaint. The speech step
    often loses the comma there, so the words alone cannot decide; the note writer's reading is kept."""
    toks = words(text)
    for f in forms:
        idx, n = find_form(toks, f)
        for i in idx:
            crossed = False
            for j in range(i + n, min(i + n + window, len(toks))):
                if toks[j] == "|":
                    break
                if toks[j] in NEG:
                    if crossed:
                        return True
                    break
                if starts_symptom(toks, j) and toks[j - 1] not in CONJ:
                    crossed = True
    return False


def symptom_said(text, forms, window=4):
    """(said, plain, negated) over every place a form occurs: plain if once said as a fact (exact word, no negation,
    not a condition), negated if once said with a negation within `window` words after it in the same clause
    ("ulti nahi hai") or just before it ("no cough")."""
    toks = words(text)
    said = plain = neg = False
    for f in forms:
        idx, n = find_form(toks, f)
        fw = WORD.findall(f.lower())
        for i in idx:
            said = True
            after, before = [], []
            for t in toks[i + n:i + n + window]:
                if t == "|":
                    break
                after.append(t)
            for t in reversed(toks[max(0, i - 2):i]):
                if t == "|":
                    break
                before.append(t)
            exact = all(_exact(toks[i + j], fw[j]) for j in range(n))
            negd = any(t in NEG for t in after) or any(t in PRE_NEG for t in before)
            neg = neg or negd
            if exact and not negd and not any(t in PRE_COND for t in before):
                plain = True
    return said, plain, neg


def symptom_forms(symptom):
    s = (symptom or "").lower().strip()
    if s in SYMPTOMS:
        return SYMPTOMS[s] + [s]
    for k, v in SYMPTOMS.items():   # "severe abdominal pain", "fever with chills": use every symptom named
        if k in s:
            return v + [k]
    return None


def keyed_forms(item, table):
    """The words for every table key named in a note item ("CBC and urine test" -> cbc and urine words)."""
    s = (item or "").lower()
    out = [f for k, v in table.items() if k in s for f in v]
    return out or None


def med_key(name):
    return "".join(skeleton(w) for w in tokens(name or ""))


def ground(note, a, b, lexicon_names):
    """Returns (note, review). review entries: {"name", "status", "reasons"} with status "removed" (not heard,
    left out of the note) or "added" (heard, the note writer missed it). Repeated lines are merged into one."""
    review = []
    both = a + " | " + b

    # medicines: heard in A or B, one line per drug
    meds, seen = [], {}
    for m in note.get("medications") or []:
        name = (m.get("name") or "").strip()
        k = med_key(name)
        if not k:
            continue
        if k in seen:   # a repeated line (the 0.8B model loops): keep one, with the fullest fields
            prev = seen[k]
            if prev is not None:
                for f, v in m.items():
                    if v and not prev.get(f):
                        prev[f] = v
            continue
        if not (find_term(a, [name]) or find_term(b, [name])):
            seen[k] = None
            review.append({"name": name, "status": "removed", "reasons": ["not heard in the recording"]})
            continue
        seen[k] = m
        meds.append(m)
    for key in ("drugs_to_avoid", "allergies"):   # an invented "do not give X" is wrong too
        keep = []
        for x in note.get(key) or []:
            if find_term(a, [x]) or find_term(b, [x]):
                keep.append(x)
            else:
                review.append({"name": x, "status": "removed", "reasons": ["not heard in the recording"]})
        note[key] = list(dict.fromkeys(keep))
    # drugs the note writer missed: written out in both transcripts
    have = {k for k, m in seen.items() if m is not None}
    have |= {med_key(y) for y in (note.get("drugs_to_avoid") or []) + (note.get("allergies") or [])}
    for name in sorted(written_drugs(a, lexicon_names) & written_drugs(b, lexicon_names)):
        if med_key(name) in have or any(find_term(name, [m["name"]]) for m in meds):
            continue
        meds.append({"name": name, "strength": None, "dose": None, "frequency": None, "duration": None,
                     "instructions": None})
        review.append({"name": name, "status": "added",
                       "reasons": ["heard in both transcripts but missing from the note; add the dose"]})
    note["medications"] = meds[:10]

    # complaints: heard, and said at least once without a negation; otherwise a negative or nothing
    comps, negs = [], []
    for c in note.get("complaints") or []:
        sym = c.get("symptom") or ""
        forms = symptom_forms(sym)
        if forms is None:   # outside the table: keep, the words are the note writer's own
            comps.append(c)
            continue
        if ambiguous(a, forms):
            comps.append(c)
            continue
        _, pa, na = symptom_said(a, forms)
        _, pb, nb = symptom_said(b, forms)
        if (pa and nb and not pb) or (pb and na and not pa):   # the two transcripts disagree: the doctor decides
            negs.append(f"no {sym} (moved from complaints: one transcript has it with a negation - confirm)")
        elif pa or pb:
            comps.append(c)
        elif na or nb:
            negs.append("no " + sym)
        else:
            review.append({"name": sym, "status": "removed", "reasons": ["complaint not heard in the recording"]})
    for x in note.get("negatives") or []:
        sym = re.sub(r"^no\s+", "", x, flags=re.I)
        forms = symptom_forms(sym)
        if forms is not None and not symptom_said(both, forms)[2]:
            review.append({"name": sym, "status": "removed", "reasons": ["not heard in the recording"]})
            continue
        negs.append(x)
    named = " ".join([c.get("symptom") or "" for c in comps] + negs + [c.get("symptom") or "" for c in
                                                                         note.get("complaints") or []]).lower()
    for sym, forms in SYMPTOMS.items():
        if sym in named:
            continue
        if ambiguous(a, forms):   # cannot tell which: leave it to the doctor, do not write "no ..."
            review.append({"name": sym, "status": "unclear", "reasons": ["heard, but unclear whether it is denied"]})
            continue
        said, plain, neg = symptom_said(a, forms)   # A only: B's Urdu script is too loose to add from on its own
        if plain and len(comps) < 10:
            comps.append({"symptom": sym, "duration": None})
            review.append({"name": sym, "status": "added", "reasons": ["heard in the recording, missing from the note"]})
        elif neg and len(negs) < 10:
            negs.append("no " + sym)
            review.append({"name": sym, "status": "added", "reasons": ["said with a negation, missing from the note"]})
    note["complaints"], note["negatives"] = comps, list(dict.fromkeys(negs))[:10]

    # tests, advice, follow-up: only if said
    for key, table, what in (("investigations_ordered", TESTS, "test"), ("advice", ADVICE, "advice")):
        keep = []
        for x in note.get(key) or []:
            forms = keyed_forms(x, table)
            if forms is not None and not heard(both, forms):
                review.append({"name": x, "status": "removed", "reasons": [what + " not heard in the recording"]})
            elif forms is None and not heard(both, WORD.findall(x.lower())):
                review.append({"name": x, "status": "removed", "reasons": [what + " not heard in the recording"]})
            else:
                keep.append(x)
        note[key] = list(dict.fromkeys(keep))
    if note.get("follow_up") and not heard(both, FOLLOW):
        review.append({"name": note["follow_up"], "status": "removed", "reasons": ["follow-up not said in the recording"]})
        note["follow_up"] = None
    return note, review


def selftest():
    lex = ["Panadol", "Brufen", "Azomax", "Augmentin", "Risek"]
    note = {"patient": {"sex": "male", "age_years": 30},
            "complaints": [{"symptom": "abdominal pain", "duration": None}, {"symptom": "fever", "duration": None},
                           {"symptom": "heartburn", "duration": None}],
            "negatives": [], "findings": [], "allergies": [],
            "medications": [{"name": "Augmentin"}, {"name": "Risek"}, {"name": "Risek", "dose": "1 capsule"},
                            {"name": "Risek"}, {"name": "Panadol"}],
            "drugs_to_avoid": [], "investigations_ordered": ["CBC"], "advice": ["drink plenty of water"],
            "follow_up": "after 1 week"}
    a = "Mareez ko pet mein dard hai aur ulti ho rahi hai. Bukhar nahi hai. Panadol do goli, Brufen ka injection."
    b = "مریض کو پیٹ میں درد ہے اور الٹی ہو رہی ہے بخار نہیں ہے پینا ڈول دو گولی Brufen کا انجیکشن"
    out, rev = ground(note, a, b, lex)
    meds = [m["name"] for m in out["medications"]]
    assert meds == ["Panadol", "Brufen"], meds              # Augmentin, Risek x3 not said; Brufen added
    assert [c["symptom"] for c in out["complaints"]] == ["abdominal pain", "vomiting"], out["complaints"]
    assert out["negatives"] == ["no fever"], out["negatives"]  # "bukhar nahi"; heartburn never said
    assert out["investigations_ordered"] == [] and out["advice"] == [] and out["follow_up"] is None, out
    assert [r["name"] for r in rev if r["status"] == "removed"][:2] == ["Augmentin", "Risek"], rev
    # said things stay
    n2 = {"complaints": [{"symptom": "fever", "duration": "3 days"}], "negatives": ["no vomiting"],
          "medications": [{"name": "Panadol"}], "drugs_to_avoid": [], "allergies": [],
          "investigations_ordered": ["CBC"], "advice": ["drink plenty of water"], "follow_up": "after 3 days"}
    out, _ = ground(n2, "3 din se bukhar. Ulti nahi. Panadol do goli. CBC karwa lein. Paani zyada piyein. "
                        "3 din baad dobara aayein.", "", lex)
    assert out["medications"] and out["complaints"] and out["negatives"] == ["no vomiting"], out
    assert out["investigations_ordered"] == ["CBC"] and out["advice"] and out["follow_up"], out
    assert symptom_said("No cough. No breathing problems.", SYMPTOMS["cough"]) == (True, False, True)
    assert symptom_said("Panadol do goli jab bukhar ho", SYMPTOMS["fever"]) == (True, False, False)
    assert symptom_said("Sar dastra kamzori. Dastry nahi.", SYMPTOMS["diarrhoea"]) == (True, False, True)
    assert symptom_said("Do din se ultiyan ho rahi hain", SYMPTOMS["vomiting"]) == (True, True, False)
    # 15 Dec: "gala mein dard" (the speech step's spelling) was not in the table, so a right sore throat was removed;
    # and "nahi" reached back over the next symptom, so a complaint became "no ..."
    n3 = {"complaints": [{"symptom": "sore throat", "duration": "3 days"}], "negatives": [], "medications": []}
    out, _ = ground(n3, "3 din se gala mein dard hai.", "", lex)
    assert [c["symptom"] for c in out["complaints"]] == ["sore throat"], out
    n4 = {"complaints": [{"symptom": "abdominal pain", "duration": "2 days"}], "negatives": ["no fever"], "medications": []}
    out, rev = ground(n4, "2 din se pet dard aur dast bukhar nahi hai.", "", lex)
    assert [c["symptom"] for c in out["complaints"]] == ["abdominal pain"] and out["negatives"] == ["no fever"], out
    assert [r["name"] for r in rev if r["status"] == "unclear"] == ["diarrhoea"], rev
    assert not ambiguous("bukhar aur khansi nahi hai", SYMPTOMS["fever"])   # joined: both denied
    print("selftest ok")


if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv:
        selftest()
