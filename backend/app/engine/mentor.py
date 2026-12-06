"""Mentor-level reasoning: multi-constraint, comparative and hypothetical / counterfactual questions.

All numbers come from the deterministic engine (eligibility rules, the 2027 fee schedule, the 2027-28 scholarship policy).
This module only combines them and lays out the reasoning so the student can see it:
constraints -> candidates -> eligibility -> cost after scholarship -> budget fit -> trade-offs -> missing information -> next step.

In voice calls Vapi's model phrases the answer from the tool result; it is told not to add facts. No reasoning trace or
"chain of thought" is shown — only the conclusions and the facts each one rests on.

What-if questions ("what if I had 80%", "if I had taken PCM instead of commerce", "agar 85% aate to") are answered on a COPY
of the profile. The student's real record is never overwritten by a hypothetical.
"""

from __future__ import annotations

import copy
import re
from dataclasses import asdict
from typing import Any

from app.engine.eligibility import STATUS_LABEL, check
from app.engine.finance import inr, scholarships_for
from app.engine.language import canonical, tr
from app.engine.parsing import extract_all
from app.engine.recommend import recommend
from app.knowledge.catalog import COURSE_BY_ID

HYPO_EN = (r"\b(what if|what would happen if|what happens if i had|if i had|if i'?d (had|got|scored|taken|chosen)|had i (got|scored|taken|chosen)|"
           r"suppose|supposing|hypothetically|imagine (if|that)|in a scenario where|instead of)\b")
HYPO_HI = (r"\b(maan lijiye|maan lo)\b|मान लीजिए|\bagar\b.{0,60}\b(aate|aaye hote|hote|hota|hoti|milte|milta|milti|leta|leti|liya hota|li hoti|liye hote|kiya hota|padha hota)\b|"
           r"अगर.{0,60}(आते|आए होते|होते|होता|होती|मिलते|मिलता|मिलती|लेता|लेती|लिया होता|ली होती|पढ़ा होता)")
ADVICE_ASK = (r"\b(what should (i|we|he|she) (do|choose|take|pick)|which (one|course|programme|program|option) (is|should|would)|best (option|course|choice|programme)|"
              r"suggest|recommend|advise|help (me|us) (decide|choose)|is it (worth|better)|kya karu|kya karein|kaunsa (lena|lu|loon|course)|"
              r"what are my options|what can i do|what should i take|plan for me)\b")
SUBJECT_WORDS = {"pcm": ["physics", "chemistry", "mathematics"], "pcb": ["physics", "chemistry", "biology"],
                 "pcmb": ["physics", "chemistry", "mathematics", "biology"]}


# ------------------------------------------------------------------ detection
def _changes_profile(raw: str) -> bool:
    hf, _ = hypothetical_facts(raw)
    return bool(hf.get("marks") or hf.get("subjects") or hf.get("stream") or hf.get("entrance"))


def is_hypothetical(raw: str, s: Any) -> bool:
    """A what-if about the student's own marks, subjects, stream or entrance score (not 'what if there's an emergency')."""
    t = canonical(raw).lower()
    if (re.search(HYPO_EN, t) or re.search(HYPO_HI, t)) and _changes_profile(raw):
        # "instead of" in an ordinary preference ("BBA instead of BCom") is not a what-if unless it's about marks/subjects/past choices
        if re.search(r"\binstead of\b", t) and not re.search(r"\b(had|taken|chosen|scored|got|if)\b|\d", t):
            return False
        return True
    # "if I get 85%" while a different real mark is already known
    m = re.search(r"\bif i (get|score)\s+(\d{2}(?:\.\d+)?)\s*%", t)
    known = getattr(s.profile, "marks_12", None)
    return bool(m and known is not None and float(m.group(2)) != known)


def constraint_types(a: dict[str, Any], s: Any) -> set[str]:
    f, p = a["_facts"], s.profile
    out = set()
    if f.get("marks") or p.marks_12 is not None or p.marks_ug is not None:
        out.add("marks")
    if f.get("budget") or p.budget:
        out.add("budget")
    if f.get("courses"):
        out.add("course")
    if p.interests or p.career_goal or re.search(r"\b(career in|become an?|want to work|job in)\b", a["_norm"]):
        out.add("goal")
    if f.get("subjects") or f.get("stream"):
        out.add("background")
    return out


def wants_plan(a: dict[str, Any], s: Any) -> bool:
    """A mentor-style question: an explicit request for advice with at least three constraints, or a budget plus a goal."""
    if len(resolve(a["_facts"].get("courses", []))) >= 2 and re.search(r"\b(or|vs\.?|versus|compare|comparison|difference|better)\b", a["_norm"]):
        return False         # "A or B?" is a comparison: the comparison handler answers it
    ask = bool(re.search(ADVICE_ASK, a["_norm"])) or bool(set(a["intents"]) & {"course_recommendation", "decision_assistance", "student_confusion"})
    c = constraint_types(a, s)
    return ask and (len(c) >= 3 or {"budget", "goal"} <= c) and bool(a["_facts"].get("budget") or len(c & {"marks", "budget", "goal", "background"}) >= 3)


# ------------------------------------------------------------------ helpers
def _p(profile: Any) -> dict[str, Any]:
    return asdict(profile)


def _net(cid: str, p: dict[str, Any]) -> dict[str, Any]:
    c = COURSE_BY_ID[cid]
    sch = scholarships_for(p, cid)
    best = sch.get("best") or {}
    amt = best.get("amount") or 0
    total = c.get("fee_total")
    return {"total": total, "scholarship": amt, "scholarship_name": best.get("name"), "scholarship_pct": best.get("percent"),
            "net": (total - amt) if total else None, "per_year": (total / c["duration_years"]) if total else None, "needs": sch.get("needs", [])}


def _budget_limit(budget: dict[str, Any] | None, years: float) -> float | None:
    if not budget:
        return None
    if budget["period"] == "year":
        return budget["amount"] * years
    if budget["period"] == "semester":
        return budget["amount"] * years * 2
    return budget["amount"]


def _budget_text(b: dict[str, Any]) -> str:
    per = {"year": " a year", "semester": " a semester"}.get(b["period"], " for the whole degree")
    return inr(b["amount"]) + per


def resolve(cids: list[str]) -> list[str]:
    """Generic family ids from the parser ('btech', 'mba') -> the main programme of that family on the 2027 schedule."""
    out = []
    for c in cids:
        if c in COURSE_BY_ID:
            out.append(c)
            continue
        fam = [x for x in COURSE_BY_ID if x.startswith(c + "-") and COURSE_BY_ID[x].get("fee_total")]
        pick = next((x for x in fam if x in (c + "-cse", c + "-hons")), fam[0] if fam else None)
        if pick:
            out.append(pick)
    return list(dict.fromkeys(out))


STATUS_HI = {"eligible": ("पात्र", "eligible"), "potentially_eligible": ("संभवतः पात्र", "shayad eligible"),
             "more_information_required": ("और जानकारी चाहिए", "aur jaankari chahiye"),
             "verification_required": ("आधिकारिक सत्यापन ज़रूरी", "official verification zaroori"),
             "not_eligible": ("प्रकाशित मानदंडों पर पात्र नहीं", "published criteria par eligible nahi")}


def _label(s: Any, status: str) -> str:
    hi, hl = STATUS_HI.get(status, (status, status))
    return tr(s, STATUS_LABEL.get(status, status), hi, hl)


def _name(cid: str) -> str:
    return COURSE_BY_ID[cid]["name"] if cid in COURSE_BY_ID else cid


# ------------------------------------------------------------------ multi-constraint plan
def plan(t: Any) -> None:
    s, a = t.s, t.a
    p = _p(s.profile)
    t.trees.append("MENTOR_plan")
    t.done.add("mentor_plan")
    # 1. constraints, as stated
    bits = []
    if p.get("marks_12") is not None:
        subs = set(p.get("subjects") or [])
        combo = ("PCMB" if {"physics", "chemistry", "mathematics", "biology"} <= subs else "PCM" if {"physics", "chemistry", "mathematics"} <= subs
                 else "PCB" if {"physics", "chemistry", "biology"} <= subs else (p.get("stream") or "").title())
        bits.append(f"{p['marks_12']:g}% in Class 12" + (f" ({combo})" if combo else ""))
    if p.get("budget"):
        bits.append("budget " + _budget_text(p["budget"]))
    goal = p.get("career_goal") or (", ".join(p.get("interests", [])[:2]) if p.get("interests") else None)
    if goal:
        bits.append("goal: " + goal)
    t.say("Working from what you've told me — " + "; ".join(bits) + ". Here's how the options line up:")
    # 2. candidates (logged as tool calls, as in every other path)
    from app.tools import registry as T
    T.run(s, "recommend_courses", {"limit": 6})
    cands = resolve(a["_facts"].get("courses", []))
    for r in recommend(p, limit=6):
        cid = r["course_id"]
        if cid and cid not in cands:
            cands.append(cid)
    cands = [c for c in cands if COURSE_BY_ID[c].get("fee_total")][:6]
    if not cands:
        t.say("I couldn't find a programme on the 2027 schedule that matches all of that yet.")
        t.ask("Which matters most to you — the career goal, the budget, or a particular programme?")
        return
    fits, over, unsure = [], [], []
    for cid in cands[:3]:
        T.run(s, "check_eligibility", {"course": cid})
    T.run(s, "get_scholarship_information", {"course": cands[0]})
    for cid in cands:
        el = check(cid, p)
        n = _net(cid, p)
        lim = _budget_limit(p.get("budget"), COURSE_BY_ID[cid]["duration_years"])
        row = {"cid": cid, "el": el, **n, "limit": lim}
        if el["status"] == "not_eligible":
            continue
        if lim is None:
            unsure.append(row)
        elif n["net"] is not None and n["net"] <= lim:
            fits.append(row)
        else:
            over.append(row)
    s.recommended_courses = [r["cid"] for r in fits + unsure + over][:3] or s.recommended_courses
    s.last_shortlist = list(s.recommended_courses)

    def line(r: dict[str, Any]) -> str:
        sch = f", minus an estimated {inr(r['scholarship'])} scholarship ({r['scholarship_pct']}% of the 1st-semester fee)" if r["scholarship"] else ", no merit scholarship at your current marks"
        return (f"{_name(r['cid'])}: {inr(r['total'])} total{sch} → about {inr(r['net'])}. Eligibility: {STATUS_LABEL.get(r['el']['status'], r['el']['status'])}.")

    nf, no = (2, 1) if s.channel == "voice" else (3, 2)       # spoken answers list fewer options so the reasoning still fits
    if fits:
        t.say("Within your budget: " + " ".join("• " + line(r) for r in fits[:nf]))
    if over:
        t.say("Matches your goal but above your budget: " + " ".join(
            "• " + line(r) + f" That's {inr(r['net'] - r['limit'])} over." for r in over[:no]))
    if unsure and not p.get("budget"):
        t.say("Options: " + " ".join("• " + line(r) for r in unsure[:3]))
    # 3. trade-off reasoning (general guidance, labelled)
    if fits and over:
        t.say(f"The trade-off: {_name(fits[0]['cid'])} keeps you within budget and still leads towards your goal; {_name(over[0]['cid'])} costs more. "
              "If you prefer the costlier one, the realistic levers are a higher scholarship band (better marks or an entrance score such as JEE Main, WBJEE or AUAT), "
              "an education loan, or the Early Bird discount — I can work out any of these.")
    elif over and not fits:
        t.say("Nothing on the list for this goal fits the budget after the merit scholarship you currently qualify for. The realistic levers are a higher "
              "scholarship band (better marks or an entrance score), an education loan, or a related programme with a lower fee.")
    # 4. missing information that could change the answer
    missing = []
    for r in fits[:2] + over[:1]:
        for x in r["el"].get("missing", [])[:1]:
            if x not in missing:
                missing.append(x)
    if not p.get("entrance"):
        missing.append("any entrance score (JEE Main, WBJEE or AUAT), which can qualify for a larger scholarship")
    if missing:
        t.say("What could change this: " + "; ".join(missing[:3]) + ".")
    t.say("Scholarships are awarded by the university under its policy and aren't guaranteed; fees are the official 2027-28 schedule.")
    if len(fits) + len(over) + len(unsure) >= 2:
        t.ask("Shall I compare the top two side by side, or check what an entrance score would change?")
    else:
        t.ask("Would you like me to look at related programmes with a lower fee, or check what an entrance score would change?")


# ------------------------------------------------------------------ what-if
def _strip_actual(raw: str) -> tuple[str, str | None]:
    """Separate the hypothetical from the student's real value.
    English 'B instead of A':  '80% instead of 68% — would ...' -> hypothetical '80% — would ...', actual '68%'.
    Hindi 'A की जगह B' / 'A ki jagah B' (real value FIRST): 'commerce की जगह PCM लिया होता' -> hypothetical 'PCM लिया होता', actual 'commerce'."""
    hi = re.search(r"(\S+)\s+(की जगह|की बजाय|के बजाय|के बदले|ki jagah|ke bajaye|ki bajaye|ke badle)\s+", raw, re.I)
    if hi:
        return raw[:hi.start()] + raw[hi.end():], hi.group(1)
    m = re.search(r"\b(instead of|rather than)\s+(.+?)(?=\s*(?:[,.?;—–]|\s-\s|\b(?:would|could|will|can|what|how|then|is|does|do)\b|$))", raw, re.I)
    if not m:
        return raw, None
    return raw[:m.start()] + raw[m.end():], m.group(2)


def hypothetical_facts(raw: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
    hypo_text, actual_text = _strip_actual(raw)
    hf = extract_all(hypo_text)
    af = extract_all(actual_text) if actual_text else None
    return hf, af


def whatif(t: Any) -> None:
    s, a = t.s, t.a
    t.trees.append("MENTOR_whatif")
    t.done.add("mentor_whatif")
    hf, af = hypothetical_facts(a["_raw"])
    real = _p(s.profile)
    hypo = copy.deepcopy(real)
    changed = []
    if hf.get("marks"):
        v = next((m["value"] for m in hf["marks"] if not m.get("subject")), None)
        if v is not None:
            hypo["marks_12"] = v
            changed.append(("marks_12", real.get("marks_12"), v))
    if hf.get("subjects") or hf.get("stream"):
        subs = hf.get("subjects") or []
        hypo["subjects"] = subs or hypo.get("subjects", [])
        hypo["stream"] = hf.get("stream") or ("science" if set(subs) & {"physics", "mathematics", "biology"} else hypo.get("stream"))
        hypo["missing_subjects"] = [x for x in hypo.get("missing_subjects", []) if x not in subs]
        hypo["qualification"] = hypo.get("qualification") or "class12"
        changed.append(("subjects", real.get("stream") or real.get("subjects"), "/".join(x.title() for x in subs) or hypo["stream"]))
    if hf.get("entrance"):
        hypo["entrance"] = {**(hypo.get("entrance") or {}), **hf["entrance"]}
        changed.append(("entrance", None, hf["entrance"]))
    # the student's real situation, if they stated it in the same message, is recorded as a real fact (not the hypothetical)
    if af:
        if af.get("marks") and real.get("marks_12") is None:
            s.profile.marks_12 = af["marks"][0]["value"]
            real["marks_12"] = s.profile.marks_12
        if (af.get("stream") or af.get("subjects")) and not real.get("stream"):
            s.profile.stream = af.get("stream") or s.profile.stream
            real["stream"] = s.profile.stream
            if af.get("subjects"):
                s.profile.subjects = af["subjects"]
                real["subjects"] = af["subjects"]
    if hypo.get("qualification") is None and hypo.get("marks_12") is not None:
        hypo["qualification"] = "class12"
    courses = resolve(hf.get("courses", [])) or ([s.focus_course] if s.focus_course else []) or s.recommended_courses[:2]
    if not courses and hypo.get("subjects"):
        courses = [r["course_id"] for r in recommend(hypo, limit=2)]
    if not changed:
        t.say(tr(s, "I can work through a 'what if' — tell me what would be different (for example the marks or the subjects), and for which programme.",
                 "मैं 'अगर ऐसा हो तो' वाली स्थिति देख सकती हूँ — बताइए क्या अलग होता (जैसे अंक या विषय) और किस programme के लिए।",
                 "Main 'what if' wali situation dekh sakti hoon — bataiye kya alag hota (jaise marks ya subjects) aur kis programme ke liye."))
        return
    desc = "; ".join((f"{v:g}% in Class 12" if k == "marks_12" else f"{v} in Class 12" if k == "subjects" else f"entrance score {v}") for k, _, v in changed)
    t.say(tr(s, f"Hypothetically, with {desc} — I haven't changed anything in your record:",
             f"मान लीजिए {desc} होते — आपके रिकॉर्ड में मैंने कुछ नहीं बदला है:",
             f"Maan lijiye {desc} hote — aapke record mein maine kuch nahi badla hai:"))
    if not courses:
        t.ask("Which programme should I check this for?")
        return
    for cid in courses[:2]:
        el_h, el_r = check(cid, hypo), check(cid, real)
        n_h, n_r = _net(cid, hypo), _net(cid, real)
        parts = [_name(cid) + tr(s, " — eligibility: ", " — पात्रता: ", " — eligibility: ") + _label(s, el_h["status"])]
        has_real = real.get("marks_12") is not None or real.get("subjects") or real.get("stream")
        if has_real and el_r["status"] != el_h["status"]:
            parts.append(tr(s, " (today: ", " (आज: ", " (aaj: ") + _label(s, el_r["status"]) + ")")
        if el_h["status"] != "not_eligible" and n_h["total"]:
            if n_h["scholarship"]:
                pct, amt = n_h["scholarship_pct"], inr(n_h["scholarship"])
                parts.append(tr(s, f"; merit scholarship {pct}% of the 1st-semester fee ≈ {amt}", f"; merit scholarship: पहले semester की फ़ीस का {pct}% ≈ {amt}",
                                f"; merit scholarship: pehle semester ki fees ka {pct}% ≈ {amt}"))
            else:
                parts.append(tr(s, "; no merit scholarship band at that score", "; इस अंक पर कोई merit scholarship band नहीं", "; is score par koi merit scholarship band nahi"))
            if has_real and n_r["scholarship"] != n_h["scholarship"] and real.get("marks_12") is not None:
                parts.append(tr(s, f" (today ≈ {inr(n_r['scholarship'])})", f" (आज ≈ {inr(n_r['scholarship'])})", f" (aaj ≈ {inr(n_r['scholarship'])})"))
            parts.append(tr(s, f"; total after that ≈ {inr(n_h['net'])}", f"; उसके बाद कुल ≈ {inr(n_h['net'])}", f"; uske baad total ≈ {inr(n_h['net'])}"))
        if el_h["status"] == "not_eligible" and el_h.get("missing"):
            parts.append(" — " + el_h["missing"][0])
        t.say("".join(parts) + tr(s, ".", "।", "."))
        if el_h.get("missing") and el_h["status"] != "not_eligible":
            t.say(tr(s, "Still needed to confirm: ", "पुष्टि के लिए अभी ज़रूरी: ", "Confirm karne ke liye abhi zaroori: ") + el_h["missing"][0] + ".")
    if any(k == "subjects" for k, _, _ in changed) and real.get("stream") and real.get("stream") != hypo.get("stream"):
        alts = [r["course_id"] for r in recommend(real, limit=3)]
        if alts:
            names = ", ".join(_name(c) for c in alts[:3])
            t.say(tr(s, f"With your actual {real['stream']} background, programmes open to you include {names}.",
                     f"आपकी असली {real['stream']} पृष्ठभूमि के साथ आपके लिए खुले programme: {names}।",
                     f"Aapke actual {real['stream']} background ke saath aapke liye open programmes: {names}."))
    t.say(tr(s, "This is a what-if on the official 2027-28 rules; scholarships aren't guaranteed.",
             "यह आधिकारिक 2027-28 नियमों पर एक 'अगर' वाली गणना है; scholarship की गारंटी नहीं है।",
             "Yeh official 2027-28 rules par ek what-if calculation hai; scholarship guaranteed nahi hai."))
    s.pending_offer = {"kind": "whatif_apply", "marks_12": hypo.get("marks_12") if any(k == "marks_12" for k, _, _ in changed) else None,
                       "subjects": hypo.get("subjects") if any(k == "subjects" for k, _, _ in changed) else None, "stream": hypo.get("stream")}
    t.ask(tr(s, "Would you like me to use this as your actual result, or keep it as a what-if?",
             "क्या मैं इसे आपका असली नतीजा मानूँ, या इसे सिर्फ़ 'अगर' की स्थिति ही रहने दूँ?",
             "Kya main ise aapka actual result maan loon, ya ise sirf what-if hi rehne doon?"))


def followup(t: Any) -> dict[str, Any] | None:
    """The student answers 'use this as your actual result?'."""
    s = t.s
    offer = s.pending_offer
    if not offer or offer.get("kind") != "whatif_apply":
        return None
    n = t.a["_norm"]
    s.pending_offer = None
    yes = re.search(r"\b(yes|yeah|yep|sure|ok|okay|please|use it|that'?s (my|the) (real|actual)|haan|ha|ji|bilkul)\b", n) and not re.search(r"\b(no|not|nahi|keep it)\b", n)
    if yes:
        from app.engine import facts as F
        if offer.get("marks_12") is not None:
            F.record(s, "marks_12", offer["marks_12"], "student", "actually it is the correct figure")   # an explicit correction by the same speaker supersedes the earlier figure
        if offer.get("subjects"):
            s.profile.subjects = list(offer["subjects"])
            s.profile.stream = offer.get("stream") or s.profile.stream
        t.trees.append("MENTOR_whatif")
        t.say(tr(s, "Done — I've updated your record with those figures.", "ठीक है — मैंने आपके रिकॉर्ड में ये आँकड़े अपडेट कर दिए हैं।",
                 "Theek hai — maine aapke record mein yeh figures update kar diye hain."))
        return {"handled": True}
    if re.search(r"\b(no|nope|keep it|just (a )?what-?if|nahi)\b", n):
        t.trees.append("MENTOR_whatif")
        t.say(tr(s, "Okay — your record stays as it was.", "ठीक है — आपका रिकॉर्ड पहले जैसा ही रहेगा।", "Theek hai — aapka record pehle jaisa hi rahega."))
        return {"handled": True}
    return None
