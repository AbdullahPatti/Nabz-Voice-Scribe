"""Synthetic dictations WITH their gold notes, for training a small on-phone note writer (Nabz-Note).

Same grammar and vocabulary as synth_dictation.py (imported, not copied), but every fact is recorded as it is
generated, so each item carries the note a perfect scribe would write (capped schema, short clinical English).
A fresh seed and the same 5-word filter against refs/ keep the test scripts out of training. Drugs are drawn
uniformly from all of lexicon.txt, as for the ASR fine-tune.

Additions over synth_dictation.py, all general dictation habits and none taken from the test scripts:
  * filler words ("acha", "theek hai", "haan ji") between sentences
  * sentence order shuffled within blocks (history, then plan)
  * a self-correction on a strength ("Augmentin 375, nahi, 625"); the gold note keeps the corrected value

    python synth_notes.py --n 8000 --seed 29 --out data/synth_notes/items.jsonl
"""
import argparse
import json
import random
import re

from synth_dictation import (ADVICE, ALLERGY, AVOID, COURSE, DOSES, DURATIONS, FOLLOW, FREQ, NEG, READINGS, SEX,
                             STRENGTHS, SYMPTOMS, TESTS, drug_names, ref_ngrams, speak_numbers)
from nabzlib import ROOT

MALE = {"Mard", "Mareez mard", "Bachcha", "Larka"}
SYM_EN = {"bukhar": "fever", "khansi": "cough", "sar dard": "headache", "pet dard": "abdominal pain",
          "dast": "diarrhoea", "ulti": "vomiting", "chakkar": "dizziness", "kamzori": "weakness",
          "gala kharab": "sore throat", "nazla": "runny nose", "zukaam": "common cold",
          "seene mein jalan": "heartburn", "kamar dard": "back pain", "ghutnon mein dard": "knee pain",
          "saans phoolna": "shortness of breath", "kaan dard": "ear pain", "aankh lal": "red eye",
          "peshab mein jalan": "burning urination", "kharish": "itching", "jism par daane": "skin rash",
          "bhook na lagna": "loss of appetite", "neend na aana": "insomnia", "jodon mein dard": "joint pain",
          "seene mein dard": "chest pain", "ghabrahat": "anxiety", "sujan": "swelling", "balgham": "sputum",
          "qabz": "constipation", "khoon aana": "bleeding", "thand lagna": "chills",
          "pairon mein sun": "numbness in feet"}
assert set(SYM_EN) == set(SYMPTOMS)
DUR_EN = {"{n} din se": "{n} days", "ek hafte se": "1 week", "do hafte se": "2 weeks", "{n} mahine se": "{n} months",
          "kal raat se": "since last night", "kal se": "since yesterday", "subah se": "since this morning",
          "kaafi arse se": "long-standing", "{n} saal se": "{n} years"}
DOSE_EN = {"ek goli": "1 tablet", "do goli": "2 tablets", "aadhi goli": "half tablet", "ek chamach": "1 teaspoon",
           "do chamach": "2 teaspoons", "ek capsule": "1 capsule", "ek injection": "1 injection", "das ml": "10 ml",
           "paanch ml": "5 ml", "ek puff": "1 puff", "do puff": "2 puffs", "ek sachet": "1 sachet"}
FREQ_EN = {"din mein ek baar": ("once daily", None), "din mein do baar": ("twice daily", None),
           "din mein teen baar": ("three times daily", None), "rozana": ("daily", None),
           "subah shaam": ("morning and evening", None), "raat ko": ("at night", None),
           "khane ke baad": (None, "after meals"), "khali pait": (None, "on an empty stomach"),
           "subah nahar mun": ("in the morning", "on an empty stomach"), "zaroorat ke waqt": ("as needed", None),
           "har aath ghante baad": ("every 8 hours", None), "jab bukhar ho": ("as needed", "when fever")}
COURSE_EN = {"{n} din": "{n} days", "ek hafta": "1 week", "do hafte": "2 weeks", "ek mahina": "1 month",
             "teen mahine": "3 months", "lagatar": "continuous"}
TEST_EN = {"CBC karwa lein": "CBC", "chest X-ray karwa lein": "chest X-ray", "urine test karwana hai": "urine test",
           "sugar test karwa lein": "blood sugar", "LFT karwa lein": "LFT", "ultrasound karwa lein": "ultrasound",
           "ECG karwa lein": "ECG", "typhoid ka test karwa lein": "typhoid test",
           "teen mahine wala sugar test karwana hai": "HbA1c"}
ADVICE_EN = {"paani zyada piyein": "drink plenty of water", "aaram karein": "rest",
             "tali hui cheezein band": "avoid fried food", "namak kam karein": "reduce salt",
             "cheeni band": "no sugar", "halki warzish rozana": "light daily exercise",
             "doodh aur dahi kam": "reduce dairy", "cigarette band karni hai": "stop smoking",
             "garam paani se garare karein": "warm salt-water gargles"}
FOLLOW_EN = {"{n} din baad dobara aayein": "after {n} days", "ek hafte baad dikhayein": "after 1 week",
             "ek mahine baad dikhayein": "after 1 month",
             "agar farq na pare to foran wapas aayein": "return immediately if no improvement",
             "do hafte baad check up": "after 2 weeks"}
READ_EN = {"BP": "BP {a}/{b}", "sugar": "blood sugar {a}", "temperature": "temperature {a} F", "pulse": "pulse {a}",
           "oxygen": "SpO2 {a}%", "weight": "weight {a} kg", "platelets": "platelets {a},000", "HB": "Hb {a}"}
# v2 (RUN_NOTES "Nabz-Note v2"): more negatives per dictation, more phrasings, negatives said as one list
NEG_V2 = NEG + ["{s} ki koi shikayat nahi", "{s} nahi hota", "{s} nahi hua", "{s} wagaira nahi", "na hi {s} hai",
                "{s} ka masla nahi", "no {s}", "{s} nahi aate"]
LIST_V2 = ["{a} nahi, {b} nahi", "na {a} hai na {b}", "{a} aur {b} nahi hai"]
V2 = False
FILLERS = ["acha", "theek hai", "haan ji", "dekhein", "to", "ji", "okay"]


def cap(s):
    return s[0].upper() + s[1:]


def item(drugs):
    r = random.random
    n = lambda a=2, b=10: random.randint(a, b)
    note = {"patient": {}, "complaints": [], "negatives": [], "findings": [], "allergies": [], "medications": [],
            "drugs_to_avoid": [], "investigations_ordered": [], "advice": [], "follow_up": None}
    sex, _ = random.choice(SEX)
    age = random.randint(1, 85)
    note["patient"] = {"sex": "male" if sex in MALE else "female", "age_years": age}
    history, plan = [], []
    for s in random.sample(SYMPTOMS, random.randint(1, 3)):
        if r() < 0.6:
            d = random.choice(DURATIONS)
            k = n()
            history.append(f"{d.format(n=k)} {s} hai.")
            note["complaints"].append({"symptom": SYM_EN[s], "duration": DUR_EN[d].format(n=k)})
        else:
            history.append(f"{cap(s)} hai.")
            note["complaints"].append({"symptom": SYM_EN[s], "duration": None})
    present = {c["symptom"] for c in note["complaints"]}
    if not V2:
        for s in random.sample([s for s in SYMPTOMS if SYM_EN[s] not in present], random.choice([0, 1, 1, 2])):
            history.append(cap(random.choice(NEG).format(s=s)) + ".")
            note["negatives"].append("no " + SYM_EN[s])
    else:
        negs = random.sample([s for s in SYMPTOMS if SYM_EN[s] not in present], random.choice([0, 1, 1, 2, 2, 3, 3, 4]))
        note["negatives"] += ["no " + SYM_EN[s] for s in negs]
        while negs:
            if len(negs) >= 2 and r() < 0.5:
                a, b = negs.pop(0), negs.pop(0)
                history.append(cap(random.choice(LIST_V2).format(a=a, b=b)) + ".")
            else:
                history.append(cap(random.choice(NEG_V2).format(s=negs.pop(0))) + ".")
    if r() < 0.5:
        t, ra, rb = random.choice(READINGS)
        a, b = random.randint(*ra), (random.randint(*rb) if rb else "")
        history.append(t.format(a=a, b=b).strip() + ".")
        note["findings"].append(READ_EN[t.split()[0]].format(a=a, b=b))
    picked = random.sample(drugs, random.randint(1, 4))
    rx = picked[: max(1, len(picked) - (1 if r() < 0.4 else 0))]
    for d in rx:
        st = random.choice(STRENGTHS) if r() < 0.6 else None
        dose, fq = random.choice(DOSES), random.choice(FREQ)
        course = random.choice(COURSE) if r() < 0.6 else None
        k = n(3, 14)
        st_txt = ""
        if st is not None:
            st_txt = f" {st}"
            if r() < 0.06:  # self-correction: the first strength said is wrong
                wrong = random.choice([x for x in STRENGTHS if x != st])
                st_txt = f" {wrong}, nahi, {st}"
        plan.append(f"{d}{st_txt} {dose} {fq}" + (f", {course.format(n=k)}" if course else "") + ".")
        f_en, instr = FREQ_EN[fq]
        note["medications"].append({"name": d, "strength": str(st) if st is not None else None,
                                    "dose": DOSE_EN[dose], "frequency": f_en,
                                    "duration": COURSE_EN[course].format(n=k) if course else None,
                                    "instructions": instr})
    if len(picked) > len(rx):
        d = picked[-1]
        plan.append(cap(random.choice(AVOID).format(d=d)).replace(cap(d), d) + ".")
        note["drugs_to_avoid"].append(d)
    if r() < 0.15:
        d = random.choice([x for x in drugs if x not in picked])
        plan.append(random.choice(ALLERGY).format(d=d) + ".")
        note["allergies"].append(d)
    if r() < 0.4:
        t = random.choice(TESTS)
        plan.append(cap(t) + ".")
        note["investigations_ordered"].append(TEST_EN[t])
    if r() < 0.4:
        a = random.choice(ADVICE)
        plan.append(cap(a) + ".")
        note["advice"].append(ADVICE_EN[a])
    random.shuffle(history)
    random.shuffle(plan)
    parts = [f"{sex}, {age} saal."] + history + plan
    if r() < 0.6:
        f = random.choice(FOLLOW)
        k = n(3, 15)
        parts.append(cap(f.format(n=k)) + ".")
        note["follow_up"] = FOLLOW_EN[f].format(n=k)
    parts = [cap(p) for p in parts]
    if r() < 0.3:  # fillers: "Acha, bukhar nahi hai."
        for i in sorted(random.sample(range(1, len(parts)), min(len(parts) - 1, random.randint(1, 3))), reverse=True):
            parts[i] = cap(random.choice(FILLERS)) + ", " + parts[i]
    target = " ".join(parts)
    return {"target": target, "spoken": speak_numbers(target).lower(), "note": note}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=8000)
    ap.add_argument("--seed", type=int, default=29)
    ap.add_argument("--out", default="data/synth_notes/items.jsonl")
    ap.add_argument("--v2", action="store_true", help="richer negation (RUN_NOTES, Nabz-Note v2)")
    args = ap.parse_args()
    global V2
    V2 = args.v2
    random.seed(args.seed)
    drugs, grams = drug_names(), ref_ngrams()
    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    old = set()
    p = ROOT / "data/synth/texts.jsonl"
    if p.is_file():  # never reuse a dictation the ASR fine-tune was trained on
        old = {json.loads(l)["target"] for l in p.read_text(encoding="utf-8").splitlines()}
    kept = dropped = dup = 0
    with out.open("w", encoding="utf-8") as f:
        while kept < args.n:
            it = item(drugs)
            toks = re.findall(r"[a-z]+", it["target"].lower())
            if any(tuple(toks[i:i + 5]) in grams for i in range(len(toks) - 4)):
                dropped += 1
                continue
            if it["target"] in old:
                dup += 1
                continue
            it["id"] = f"n{kept:05d}"
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
            kept += 1
    print(f"wrote {kept} items to {out.relative_to(ROOT)}; dropped {dropped} (5-word run with refs/), {dup} (ASR train)")


if __name__ == "__main__":
    main()
