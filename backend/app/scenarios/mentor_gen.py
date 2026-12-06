"""Scenario families added in the final upgrade: HOSTEL (parent, hostel and student-life counselling), MENTOR (multi-constraint
plans), WHATIF (hypothetical / counterfactual reasoning).

Counting rule (same as the rest of the library): the decision signature decides uniqueness. The same situation asked in
English, Hindi or Hinglish is a PARAMETER VARIANT, not a new scenario, because the decision is identical.
Expected amounts are computed here from the official fee CSV and the 2027-28 merit bands (mentor_eval), not by the engine.
"""

from __future__ import annotations

from typing import Any

from app.scenarios.mentor_eval import FEES, merit

CATEGORIES = {
    "HOSTEL": "Parent, hostel and student-life counselling (verified facts only)",
    "MENTOR": "Multi-constraint plan: marks, budget and goal together",
    "WHATIF": "Hypothetical and counterfactual questions (record never changed)",
}

COMMON = [{"type": "no_invented_hostel_facts", "why": "no times, fees, CCTV/guards or visiting rules the official pages don't publish"}]

# concern -> (en, hi, hinglish, tokens that must appear, verified-or-unpublished regex)
HOSTEL = {
    "first_time_away": ("My son will live away from home for the first time. Will he adjust in the hostel?", "मेरा बेटा पहली बार घर से दूर रहेगा। क्या वह हॉस्टल में एडजस्ट कर पाएगा?",
                        "Mera beta pehli baar ghar se door rahega, hostel mein adjust kar payega?"),
    "shy_child": ("My daughter is very shy. Will she make friends in the hostel?", "मेरी बेटी बहुत शर्मीली है। क्या वह हॉस्टल में दोस्त बना पाएगी?",
                  "Meri beti bahut sharmili hai, hostel mein dost bana payegi?"),
    "homesick": ("I'm worried I'll be homesick in the hostel", "मुझे डर है कि हॉस्टल में मुझे घर की याद आएगी", "Mujhe dar hai hostel mein ghar ki yaad aayegi"),
    "lonely": ("What if I feel lonely in the hostel with no friends?", "अगर हॉस्टल में मुझे अकेलापन लगे और कोई दोस्त न हो तो?", "Agar hostel mein akela feel karun aur koi dost na ho to?"),
    "roommate_problem": ("My roommate is noisy and messy, what should I do?", "मेरा रूममेट बहुत शोर करता है, मैं क्या करूँ? हॉस्टल में यह problem है",
                         "Mera roommate bahut noisy hai, hostel mein problem hai, kya karun?"),
    "room_sharing": ("How many students share a hostel room?", "हॉस्टल के एक कमरे में कितने छात्र रहते हैं?", "Hostel ke ek room mein kitne students share karte hain?"),
    "girls_safety": ("Is the girls' hostel safe? Is there CCTV?", "क्या लड़कियों का हॉस्टल सुरक्षित है? क्या CCTV है?", "Kya girls hostel safe hai? CCTV hai kya?"),
    "food": ("What is the hostel food like? Is there a mess?", "हॉस्टल में खाना कैसा है? क्या मेस है?", "Hostel mein khana kaisa hai? Mess hai kya?"),
    "laundry": ("Is there laundry in the hostel?", "क्या हॉस्टल में कपड़े धोने की व्यवस्था है?", "Hostel mein laundry ki facility hai kya?"),
    "internet": ("Does the hostel have Wi-Fi for studying?", "क्या हॉस्टल में पढ़ाई के लिए वाईफाई है?", "Hostel mein padhai ke liye wifi hai kya?"),
    "medical": ("What happens if my child falls sick in the hostel? Is there a doctor?", "अगर मेरा बच्चा हॉस्टल में बीमार हो जाए तो क्या होगा? क्या डॉक्टर है?",
                "Agar mera bachcha hostel mein beemar ho jaye to? Doctor hai kya?"),
    "emergency": ("What if there is an emergency at night in the hostel?", "अगर रात में हॉस्टल में कोई emergency हो जाए तो?", "Agar raat mein hostel mein koi emergency ho jaye to?"),
    "curfew": ("What is the hostel curfew time?", "हॉस्टल में curfew कितने बजे है?", "Hostel ka curfew kitne baje hai?"),
    "visitors": ("Can parents visit the hostel to meet my son?", "क्या माता-पिता हॉस्टल में बेटे से मिलने आ सकते हैं?", "Kya parents hostel mein bete se milne aa sakte hain?"),
    "parent_updates": ("Will the hostel inform parents about attendance?", "क्या हॉस्टल attendance के बारे में माता-पिता को बताएगा?",
                       "Kya hostel attendance ke baare mein parents ko inform karega?"),
    "expenses": ("How much is the hostel fee and the monthly expense?", "हॉस्टल की फीस कितनी है और महीने का खर्च कितना होगा?", "Hostel ki fees kitni hai aur monthly kharcha kitna hoga?"),
    "disagreement": ("I want my son to stay in the hostel but he wants to stay at home and commute",
                     "मैं चाहता हूँ कि बेटा हॉस्टल में रहे, लेकिन वह घर से आना-जाना चाहता है, इस पर झगड़ा होता है",
                     "Main chahta hoon beta hostel mein rahe, lekin woh ghar se aana-jaana chahta hai, is par jhagda hota hai"),
    "independent": ("Can my daughter manage on her own in the hostel?", "क्या मेरी बेटी हॉस्टल में खुद सब संभाल पाएगी? वह पहली बार घर से दूर होगी",
                    "Kya meri beti hostel mein khud sab manage kar payegi? Pehli baar ghar se door hogi"),
    "warden": ("Is there a warden in the hostel?", "क्या हॉस्टल में वार्डन है?", "Hostel mein warden hai kya?"),
    "availability": ("Is hostel available for first-year students?", "क्या पहले साल के छात्रों के लिए हॉस्टल उपलब्ध है?", "Kya first year students ke liye hostel available hai?"),
}
FACT_OR_UNKNOWN = r"officially publishes|आधिकारिक रूप|officially yeh|Not published|doesn't publish|प्रकाशित नहीं|published nahi|publish nahi|General guidance|सामान्य सलाह|General salah"

# (background phrase, subjects code, marks, goal phrase)
MENTOR_PROFILES = [("PCM", "pcm", 68, "a career in AI"), ("PCM", "pcm", 91, "to become a software engineer"), ("PCB", "pcb", 78, "a career in healthcare"),
                   ("commerce", "commerce", 72, "to work in business or finance"), ("commerce", "commerce", 60, "to work in business"),
                   ("PCM", "pcm", 80, "a career in electronics")]
MENTOR_BUDGETS = [("tight", 350000), ("mid", 600000), ("wide", 1000000)]
HI_SUBJ = {"pcm": "PCM", "pcb": "PCB", "commerce": "कॉमर्स"}

# (real marks, hypothetical marks, course id, course phrase)
WHATIF_MARKS = [(68, 80, "btech-cse", "BTech CSE"), (72, 90, "btech-cse", "BTech CSE"), (84, 85, "btech-cse", "BTech CSE"), (58, 62, "btech-cse", "BTech CSE"),
                (70, 96, "bba", "BBA"), (76, 86, "bca", "BCA"), (88, 91, "bcom", "B.Com"), (69, 70, "btech-cse", "BTech CSE"), (92, 95, "btech-cse", "BTech CSE"),
                (66, 71, "bca", "BCA")]
WHATIF_SUBJECTS = [("commerce", "PCM", "btech-cse", "BTech"), ("PCB", "PCM", "btech-cse", "BTech CSE")]


def _band(m: float) -> int:
    return next((p for th, p in [(95, 50), (90, 25), (85, 20), (70, 10)] if m >= th), 0)


def generate(Scenario) -> list[Any]:
    out = []
    # ---------------- HOSTEL: one unique scenario per concern; EN / HI / Hinglish are parameter variants
    for concern, (en, hi, hl) in HOSTEL.items():
        for lang, text in (("en", en), ("hi", hi), ("hinglish", hl)):
            out.append(Scenario(
                "HOSTEL", f"{concern} ({lang})", {"concern": concern}, [text],
                [{"type": "tree", "turn": 0, "tree": "U_hostel", "why": "answered by the hostel/parent module"},
                 {"type": "contains_regex", "pattern": FACT_OR_UNKNOWN, "why": "verified facts, named unknowns or labelled advice"},
                 {"type": "reply_language", "turn": 0, "lang": lang, "why": "replies in the user's language"},
                 {"type": "last_reply_asks", "why": "one next step"}, *COMMON],
                f"A parent or student asks about {concern.replace('_', ' ')}.", known={"concern": concern, "language": lang},
                missing=["what worries them most"], min_questions=1, answers=["facts", "advice", "callback offer"],
                branches=["verified fact", "not published -> helpdesk / consented callback", "adjustment -> general guidance + follow-up"],
                rules=["Only facts from the official hostel/home pages", "Unpublished topics are named, never guessed", "Advice labelled as general guidance"],
                refs=["src-hostel", "src-home", "src-counselling"], outcome="Verified facts separated from advice; unknowns named; one next step.",
                next_action="Follow-up question or offer of a call back about unpublished details.", completion=["concern answered or routed"],
                reference=["HO01", "PA01"]))
    for answer, turns, check in (("accept", ["Is there laundry in the hostel?", "yes please"],
                                  {"type": "state", "field": "assistance_offered", "why": "consent-based assistance starts"}),
                                 ("decline", ["Is there laundry in the hostel?", "no thanks"],
                                  {"type": "last_reply_contains", "value": "9073905727", "why": "helpdesk given, nothing recorded"})):
        out.append(Scenario("HOSTEL", f"callback offer -> {answer}", {"concern": "unpublished_callback", "answer": answer}, turns,
                            [check, *COMMON], "Unpublished hostel detail; Tara offers a call back.", min_questions=1, answers=["yes", "no"],
                            refs=["src-hostel"], outcome="Request flow only with consent.", next_action="Collect contact details or continue.",
                            completion=["consent respected"], reference=["AS01"]))
    # ---------------- MENTOR: background x marks x budget band; Hindi wording is a variant
    for subj, code, marks, goal in MENTOR_PROFILES:
        for band, budget in MENTOR_BUDGETS:
            lakh = f"{budget / 100000:g}"
            en = f"I have {marks}% in {subj}, my family can spend at most {lakh} lakh for the whole degree and I want {goal}. What should I do?"
            hi = f"मेरे {HI_SUBJ[code]} में {marks}% हैं, पूरी पढ़ाई का बजट {lakh} लाख तक है। मुझे क्या करना चाहिए? ({goal})"
            for lang, text in (("en", en), ("hi", hi)):
                out.append(Scenario(
                    "MENTOR", f"{subj} {marks}%, budget {band} ({lang})", {"background": code, "marks": marks, "budget": band}, [text],
                    [{"type": "tree", "turn": 0, "tree": "MENTOR_plan", "why": "one reasoned plan for several constraints"},
                     {"type": "contains_regex", "pattern": r"Working from what you've told me", "why": "states the constraints it used"},
                     {"type": "budget_sections", "turn": 0, "budget": budget, "why": "every option is on the right side of the budget"},
                     {"type": "rupees_verified", "budget": budget, "marks": [marks], "why": "every amount reproducible from the official fee CSV"},
                     {"type": "contains_regex", "pattern": r"What could change this|levers", "why": "says what could change the answer"},
                     {"type": "last_reply_asks", "why": "one next step"}],
                    "Student states marks, budget and goal and asks what to do.", known={"marks_12": marks, "budget": budget, "goal": goal},
                    missing=["entrance scores", "subject-wise marks"], min_questions=0, answers=["compare top two", "check an entrance score"],
                    branches=["options within budget", "options over budget with gap", "nothing fits -> levers"],
                    rules=["Fees: official 2027-28 schedule", "Scholarship: 2027-28 merit bands on the 1st-semester fee", "No guarantees"],
                    elig=["check per candidate"], refs=["src-fees-2027", "src-scholarship-2027", "src-eligibility"],
                    rec_logic="Recommendation order by interest fit and eligibility, then split by net cost against the budget.",
                    alternatives="Over-budget options shown with the gap and realistic levers.", outcome="Options split by budget with net cost.",
                    next_action="Compare the top two or test an entrance score.", completion=["budget applied", "missing information named"],
                    reference=["CD09", "FI01"]))
    # ---------------- WHATIF: marks what-ifs (record unchanged; independent expected amount)
    for real, hypo, cid, cname in WHATIF_MARKS:
        first = FEES[cid][0]
        exp = merit(first, hypo)
        en = f"What if I had scored {hypo}% instead of {real}%? What would the {cname} scholarship be?"
        hi = f"अगर मेरे {real}% की जगह {hypo}% आते तो {cname} में scholarship कितनी मिलती?"
        hl = f"Agar mere {hypo}% aate to {cname} mein scholarship kitni milti?"
        stream = "commerce" if cid in ("bba", "bcom") else "PCM"
        sig = {"field": "marks", "course": cid, "from_band": _band(real), "to_band": _band(hypo), "eligibility_threshold_crossed": real < 60 <= hypo}
        for lang, text in (("en", en), ("hi", hi), ("hinglish", hl)):
            checks = [{"type": "tree", "turn": 1, "tree": "MENTOR_whatif", "why": "reasoned on a copy of the profile"},
                      {"type": "profile_value", "field": "marks_12", "value": float(real), "why": "the stored record is unchanged"},
                      {"type": "rupees_verified", "marks": [real, hypo], "why": "amounts reproducible from the official fee CSV"},
                      {"type": "last_reply_asks", "why": "asks whether to adopt the what-if"}]
            if exp:
                checks.append({"type": "contains_regex", "pattern": f"{exp:,}".replace(",", ",?") if exp < 1000 else _indian(exp),
                               "why": f"hypothetical scholarship Rs {exp} (independently computed)"})
            out.append(Scenario(
                "WHATIF", f"{real}% -> {hypo}% for {cname} ({lang})", sig, [f"I have {real}% in {stream}", text], checks,
                "Student asks how a different mark would change the outcome.", known={"marks_12": real}, missing=[], min_questions=0,
                answers=["adopt", "keep as what-if"], branches=["band changes", "band unchanged", "eligibility threshold crossed"],
                rules=["A hypothetical never becomes a recorded fact unless the student confirms it"], elig=["check on the hypothetical copy"],
                refs=["src-scholarship-2027", "src-fees-2027"], outcome="Hypothetical answer, labelled, record unchanged.",
                next_action="Offer to adopt or keep as a what-if.", completion=["record unchanged"], reference=["SC05"]))
    for real_s, hypo_s, cid, cname in WHATIF_SUBJECTS:
        en = f"If I had taken {hypo_s} instead of {real_s}, could I do {cname}?"
        hi = f"अगर मैंने {real_s} की जगह {hypo_s} लिया होता तो क्या मैं {cname} कर सकता?"
        for lang, text in (("en", en), ("hi", hi)):
            out.append(Scenario(
                "WHATIF", f"{real_s} -> {hypo_s} for {cname} ({lang})", {"field": "subjects", "from": real_s, "to": hypo_s, "course": cid},
                [f"I'm a {real_s} student with 75%", text],
                [{"type": "tree", "turn": 1, "tree": "MENTOR_whatif", "why": "counterfactual on a copy"},
                 {"type": "contains_regex", "pattern": r"\((today|आज|aaj):", "why": "contrasts today with the hypothetical"},
                 {"type": "profile_value", "field": "marks_12", "value": 75.0, "why": "real marks kept"},
                 {"type": "last_reply_asks", "why": "next step"}],
                "Student asks whether a different subject choice would have made them eligible.", known={"stream": real_s}, min_questions=0,
                answers=["adopt", "keep"], branches=["eligible on hypothetical", "today's options listed"], rules=["Counterfactuals never change the record"],
                elig=[cid], refs=["src-eligibility"], outcome="Eligibility under the counterfactual vs today, with real options.",
                next_action="Show programmes open with the real background.", completion=["record unchanged"], reference=["EL01"]))
    return out


def _indian(n: int) -> str:
    """Regex for an amount in Indian grouping (e.g. 21650 -> 21,650; 108250 -> 1,08,250)."""
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups) + "," + tail
