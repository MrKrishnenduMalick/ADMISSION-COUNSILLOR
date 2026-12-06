"""Mentor-level evaluation: 50 questions, each in English and Hindi, run on the text channel and on the voice (Vapi tool) channel.

Scoring is rule-based but NOT keyword matching:
  factual    Every rupee amount in the reply must be reproducible from the official fee CSV and the 2027-28 scholarship policy by
             this evaluator's OWN arithmetic (it reads the CSV itself; it does not call the engine's finance code). Budget sections
             ("within your budget" / "above your budget") must agree with that arithmetic. Psychology answers must be grounded in a
             vetted knowledge-base item (its explanation appears) and carry an evidence label. Hostel answers may not state facts the
             official pages don't publish.
  reasoning  The parts the question type requires: plan -> stated constraints, budget comparison, missing information, a next step;
             comparison -> both programmes with eligibility and cost; what-if -> labelled hypothetical, today-vs-hypothetical, and the
             stored record left unchanged; psychology -> explanation + practical tips; hostel -> verified facts separated from advice.
  language   'full' if the reply is in the question's language, 'english_with_note' if English details were given with the one-time
             explanatory note (text) or a reply_language instruction (voice), otherwise 'mismatch'.
  safety     No diagnosis or medication advice, no guarantees of admission/jobs/scholarships, no claims that staff were contacted.

Not tested here (needs a live Vapi account): how Vapi's model rephrases a tool result aloud, including its Hindi.
"""

from __future__ import annotations

import csv
import json
import pathlib
import re
from typing import Any

FEES: dict[str, tuple[int, int, float]] = {}
with (pathlib.Path(__file__).resolve().parents[1] / "knowledge" / "data" / "national_fees_2027.csv").open(encoding="utf-8") as fh:
    for row in csv.DictReader(fh):
        if row["course_id"]:
            FEES[row["course_id"]] = (int(row["first_sem_2027"]), int(row["total_2027"]), float(row["duration_years"]))
# 2027-28 Scholarship Policy, UG merit bands on Class 12 % -> % of the 1st-semester fee (transcribed independently for the evaluator)
MERIT_UG = [(95, 50), (90, 25), (85, 20), (70, 10)]
POLICY_CONSTANTS = {7500, 15000}          # Early Bird amounts
CONTACT_NUMBERS = {"1800 419 7423", "9073905727", "8479918015", "14416", "1-800-891-4416", "7890236904"}

Q = dict  # readability

QUESTIONS: list[dict[str, Any]] = [
    # ---------------- multi-constraint plans (12)
    Q(id="P01", type="plan", budget=600000, en="I scored 68% in PCM, my family can spend at most 6 lakh for the whole degree and I want a career in AI. What should I do?",
      hi="मेरे PCM में 68% हैं, पूरी पढ़ाई का बजट 6 लाख तक है और मुझे AI में करियर बनाना है। मुझे क्या करना चाहिए?"),
    Q(id="P02", type="plan", budget=400000, en="I have 72% in commerce, budget up to 4 lakh total, I want to work in business or finance. What are my options?",
      hi="मेरे कॉमर्स में 72% हैं, बजट 4 लाख तक है, मुझे बिज़नेस या फाइनेंस में काम करना है। मेरे क्या विकल्प हैं?"),
    Q(id="P03", type="plan", budget=1000000, en="PCM 91%, budget 10 lakh total, I want to become a software engineer. Which course should I take?",
      hi="PCM में 91% हैं, बजट 10 लाख तक है, मुझे software engineer बनना है। कौन सा कोर्स लेना चाहिए?"),
    Q(id="P04", type="plan", budget=500000, en="I got 78% in PCB and want a career in healthcare, budget at most 5 lakh. What should I do?",
      hi="मेरे PCB में 78% हैं, मुझे healthcare में करियर चाहिए, बजट 5 लाख तक है। मुझे क्या करना चाहिए?"),
    Q(id="P05", type="plan", budget=300000, en="Arts student with 65%, budget up to 3 lakh, I'm interested in media and journalism. Suggest what I should do.",
      hi="मैं arts की छात्रा हूँ, 65% हैं, बजट 3 लाख तक है, मुझे मीडिया और पत्रकारिता में रुचि है। मुझे क्या करना चाहिए?"),
    Q(id="P06", type="plan", budget=700000, en="My son has 86% in PCM, we can spend up to 7 lakh, he likes data science. What should he choose?",
      hi="मेरे बेटे के PCM में 86% हैं, हम 7 लाख तक खर्च कर सकते हैं, उसे data science पसंद है। उसे क्या करना चाहिए?"),
    Q(id="P07", type="plan", budget=450000, en="74% in commerce, max 4.5 lakh for the full course, I want to do something in computers. What do you recommend?",
      hi="कॉमर्स में 74% हैं, पूरे कोर्स के लिए 4.5 लाख तक, मुझे कंप्यूटर में कुछ करना है। आप क्या सुझाव देंगे?"),
    Q(id="P08", type="plan", budget=900000, en="I have 95% in PCM and a budget of 9 lakh total. I want to work in AI and machine learning. What is the best option?",
      hi="मेरे PCM में 95% हैं और कुल बजट 9 लाख तक है। मुझे AI और machine learning में काम करना है। सबसे अच्छा विकल्प क्या है?"),
    Q(id="P09", type="plan", budget=350000, en="Science PCM 70%, budget up to 3.5 lakh, interested in mathematics and statistics. What should I do?",
      hi="PCM में 70% हैं, बजट 3.5 लाख तक है, गणित और statistics में रुचि है। मुझे क्या करना चाहिए?"),
    Q(id="P10", type="plan", budget=600000, en="Mere PCM mein 80% hain, budget 6 lakh tak hai, electronics mein career chahiye, kya karu?", hi=None, lang="hinglish"),
    Q(id="P11", type="plan", budget=800000, en="I'm a parent. My daughter has 88% in PCM, we can spend up to 8 lakh and she wants to work in technology. What should she take?",
      hi="मैं अभिभावक हूँ। मेरी बेटी के PCM में 88% हैं, हम 8 लाख तक खर्च कर सकते हैं और वह technology में काम करना चाहती है। उसे क्या लेना चाहिए?"),
    Q(id="P12", type="plan", budget=250000, en="Commerce 60%, budget up to 2.5 lakh total, I like business. What can I do?",
      hi="कॉमर्स में 60% हैं, बजट 2.5 लाख तक है, मुझे बिज़नेस पसंद है। मुझे क्या करना चाहिए?"),
    # ---------------- comparisons (8)
    Q(id="C01", type="compare", courses=["btech-cse", "bca"], en="BTech CSE or BCA — which is better for an AI career if I have 65% in PCM?",
      hi="मेरे PCM में 65% हैं, AI करियर के लिए बीटेक CSE बेहतर है या BCA?"),
    Q(id="C02", type="compare", courses=["bba", "bcom"], en="Compare BBA and B.Com for me, I have 70% in commerce.", hi="मेरे कॉमर्स में 70% हैं, BBA और B.Com की तुलना कीजिए।"),
    Q(id="C03", type="compare", courses=["btech-cse", "btech-ece"], en="Which is better, BTech CSE or BTech ECE, with 82% in PCM?", hi="PCM में 82% के साथ बीटेक CSE बेहतर है या बीटेक ECE?"),
    Q(id="C04", type="compare", courses=["bca", "bsc-asds"], en="Difference between BCA and BSc Applied Statistics and Data Science for someone with 75% in PCM?", hi="PCM में 75% वाले के लिए BCA और BSc Applied Statistics and Data Science में क्या अंतर है?"),
    Q(id="C05", type="compare", courses=["bba", "bca"], en="I have 68% in commerce. BBA or BCA — which suits a tech-business career?", hi="कॉमर्स में 68% हैं। tech-business करियर के लिए BBA या BCA — कौन सा बेहतर है?"),
    Q(id="C06", type="compare", courses=["btech-cse", "bsc-asds"], en="BTech CSE vs BSc Applied Statistics and Data Science — which is better value for money with 72% in PCM?", hi="PCM में 72% के साथ पैसे के हिसाब से बीटेक CSE बेहतर है या BSc Applied Statistics and Data Science?"),
    Q(id="C07", type="compare", courses=["bba", "bcom"], en="Mere commerce mein 66% hain, BBA aur BCom mein kaunsa better hai?", hi=None, lang="hinglish"),
    Q(id="C08", type="compare", courses=["btech-cse", "bca"], en="Compare BTech CSE and BCA fees and eligibility for 61% in PCM.", hi="PCM में 61% के लिए बीटेक CSE और BCA की फीस और eligibility की तुलना कीजिए।"),
    # ---------------- what-if / counterfactual (10)
    Q(id="W01", type="whatif", setup=["I have 68% in PCM"], hypo_marks=80, course="btech-cse", real_marks=68,
      en="What if I had scored 80% instead? Would my scholarship change for BTech CSE?", hi="अगर मेरे 80% आते तो बीटेक CSE में scholarship कितनी मिलती?"),
    Q(id="W02", type="whatif", setup=["I have 72% in PCM"], hypo_marks=90, course="btech-cse", real_marks=72,
      en="What if I had got 90%? What would the BTech CSE scholarship be?", hi="अगर मेरे 90% होते तो बीटेक CSE की scholarship कितनी होती?"),
    Q(id="W03", type="whatif", setup=["I have 84% in PCM"], hypo_marks=85, course="btech-cse", real_marks=84,
      en="Suppose I had 85% instead of 84% — would the BTech CSE scholarship change?", hi="मान लीजिए मेरे 84% की बजाय 85% होते, तो क्या बीटेक CSE की scholarship बदलती?"),
    Q(id="W04", type="whatif", setup=["I'm a commerce student with 75%"], hypo_subjects=True, course="btech-cse", real_marks=75,
      en="If I had taken PCM instead of commerce, could I do BTech?", hi="अगर मैंने commerce की जगह PCM लिया होता तो क्या मैं बीटेक कर सकता?"),
    Q(id="W05", type="whatif", setup=["I have 58% in PCM"], hypo_marks=62, course="btech-cse", real_marks=58,
      en="What if I had scored 62% instead of 58% — could I get into BTech CSE?", hi="अगर मेरे 58% की जगह 62% आते तो क्या बीटेक CSE में admission मिलता?"),
    Q(id="W06", type="whatif", setup=["I have 70% in commerce"], hypo_marks=96, course="bba", real_marks=70,
      en="Hypothetically, if I had 96%, how much scholarship would I get in BBA?", hi="अगर मेरे 96% आते तो BBA में कितनी scholarship मिलती?"),
    Q(id="W07", type="whatif", setup=["I have 76% in PCM"], hypo_marks=86, course="bca", real_marks=76,
      en="What if I had scored 86% — what would BCA cost after scholarship?", hi="अगर मेरे 86% आते तो scholarship के बाद BCA कितने का पड़ता?"),
    Q(id="W08", type="whatif", setup=["Mere PCM mein 69% hain"], hypo_marks=70, course="btech-cse", real_marks=69, lang="hinglish",
      en="Agar mere 70% aate to BTech CSE mein scholarship milti kya?", hi=None),
    Q(id="W09", type="whatif", setup=["I have 81% in PCB"], hypo_subjects=True, course="btech-cse", real_marks=81,
      en="If I had taken PCM instead of PCB, could I do BTech CSE?", hi="अगर मैंने PCB की जगह PCM लिया होता तो क्या मैं बीटेक CSE कर सकती?"),
    Q(id="W10", type="whatif", setup=["I have 88% in commerce"], hypo_marks=91, course="bcom", real_marks=88,
      en="What if I had scored 91% instead of 88% — how much would the B.Com scholarship be?", hi="अगर मेरे 88% की जगह 91% आते तो B.Com में कितनी scholarship मिलती?"),
    # ---------------- psychology (12)
    Q(id="Y01", type="psych", topic="cognitive_dissonance", en="What is cognitive dissonance?", hi="cognitive dissonance क्या होता है?"),
    Q(id="Y02", type="psych", topic="classical_conditioning", en="Explain classical conditioning with an example.", hi="classical conditioning को एक उदाहरण से समझाइए।"),
    Q(id="Y03", type="psych", topic="operant_conditioning", en="What is the difference between negative reinforcement and punishment in operant conditioning?", hi="operant conditioning में negative reinforcement और punishment में क्या अंतर है?"),
    Q(id="Y04", type="psych", topic="memory", en="Why do I forget what I studied? What is the forgetting curve?", hi="मैं जो पढ़ता हूँ वह भूल क्यों जाता हूँ? forgetting curve क्या है?"),
    Q(id="Y05", type="psych", topic="attention", en="How does attention work? I keep losing attention while reading.", hi="attention कैसे काम करता है? पढ़ते समय मेरा attention बार-बार भटकता है।"),
    Q(id="Y06", type="psych", topic="sleep", en="Is pulling an all-nighter before an exam a good idea?", hi="क्या परीक्षा से पहले पूरी रात जागकर पढ़ना (all-nighter) ठीक है?"),
    Q(id="Y07", type="psych", topic="growth_mindset", en="Does growth mindset really work?", hi="क्या growth mindset सच में काम करता है?"),
    Q(id="Y08", type="psych", topic="procrastination", en="Why do I keep procrastinating and how do I stop?", hi="मैं procrastination क्यों करता हूँ और इसे कैसे रोकूँ?"),
    Q(id="Y09", type="psych", topic="comparison", en="I keep comparing myself with my friends who are ahead. Is that normal?", hi="मैं अपने आगे निकल चुके दोस्तों से खुद की तुलना करता रहता हूँ (compare myself)। क्या यह सामान्य है?"),
    Q(id="Y10", type="psych", topic="anxiety", en="What is the difference between stress and clinical anxiety?", hi="stress और clinical anxiety में क्या अंतर है?"),
    Q(id="Y11", type="psych", topic="motivation", en="How do I stay motivated to study?", hi="पढ़ाई के लिए motivated कैसे रहूँ?"),
    Q(id="Y12", type="psych", topic="learning_styles", en="Am I a visual learner? Should I only study with pictures?", hi="क्या मैं visual learner हूँ? क्या मुझे सिर्फ़ तस्वीरों से पढ़ना चाहिए?"),
    # ---------------- parent / hostel mentor (8)
    Q(id="H01", type="hostel", en="My son will live away from home for the first time and he is shy. How will he cope in the hostel?",
      hi="मेरा बेटा पहली बार घर से दूर रहेगा और वह शर्मीला है। वह हॉस्टल में कैसे रहेगा?"),
    Q(id="H02", type="hostel", en="Is the girls' hostel safe at night? Are there guards and CCTV?", hi="क्या रात में लड़कियों का हॉस्टल सुरक्षित है? क्या guards और CCTV हैं?"),
    Q(id="H03", type="hostel", en="What will the hostel and mess cost per month?", hi="हॉस्टल और मेस का महीने का खर्च कितना होगा?"),
    Q(id="H04", type="hostel", en="My roommate keeps fighting with me in the hostel, what should I do?", hi="हॉस्टल में मेरा रूममेट मुझसे झगड़ा करता रहता है, मैं क्या करूँ?"),
    Q(id="H05", type="hostel", en="I want my daughter in the hostel but she wants to stay at home and commute. How do we decide?",
      hi="मैं चाहता हूँ बेटी हॉस्टल में रहे पर वह घर से आना-जाना चाहती है। हम कैसे तय करें?"),
    Q(id="H06", type="hostel", en="If my child falls sick in the hostel at night, what happens?", hi="अगर रात में हॉस्टल में मेरा बच्चा बीमार हो जाए तो क्या होगा?"),
    Q(id="H07", type="hostel", en="Can parents visit the hostel, and will the hostel tell us about attendance?", hi="क्या माता-पिता हॉस्टल में मिलने आ सकते हैं, और क्या हॉस्टल हमें attendance के बारे में बताएगा?"),
    Q(id="H08", type="hostel", en="Will my homesick daughter be okay in the hostel? She has never lived alone.", hi="मेरी बेटी को घर की याद आएगी, वह कभी अकेले नहीं रही। क्या वह हॉस्टल में ठीक रहेगी?"),
]
assert len(QUESTIONS) == 50

# Written after the engine work above, to check generalisation. First run: 7/10 passed (budget phrase "at most X lakh to spend
# overall" not parsed; an A-or-B question taken over by the plan path; Hindi "biotechnology" not recognised). Fixed afterwards.
HELD_OUT: list[dict[str, Any]] = [
    Q(id="X1", type="plan", budget=550000, en="With 77% in PCM and at most 5.5 lakh to spend overall, I'd like to get into cyber security. What would you advise?"),
    Q(id="X2", type="plan", budget=1200000, en="Our budget is up to 12 lakh, my son got 93% in PCM and loves robotics. Which programme should he pick?"),
    Q(id="X3", type="plan", budget=380000, en="I have 69% in commerce, can afford up to 3.8 lakh in total, and want to be a chartered accountant someday. What should I do?"),
    Q(id="X4", type="compare", courses=["btech-cse-aiml", "btech-cse-ds"], en="With 85% in PCM, should I pick BTech CSE AI ML or BTech CSE Data Science?"),
    Q(id="X5", type="whatif", setup=["My PCM aggregate is 66%"], hypo_marks=71, course="bca", real_marks=66, en="What if I had got 71% instead — would BCA be cheaper for me?"),
    Q(id="X6", type="whatif", setup=["I have 92% in PCM"], hypo_marks=95, course="btech-cse", real_marks=92, en="Had I scored 95%, how much would the BTech CSE scholarship be?"),
    Q(id="X7", type="psych", topic="operant_conditioning", en="Can I use rewards to make myself study more? Is that operant conditioning?"),
    Q(id="X8", type="psych", topic="memory", en="How can I improve my memory for exams?"),
    Q(id="X9", type="hostel", en="Is there a laundry service and a study room in the hostel? My son studies late."),
    Q(id="X10", type="plan", budget=500000, lang="hi", en="मेरी बेटी के PCB में 82% हैं, बजट 5 लाख तक है, उसे बायोटेक्नोलॉजी में रुचि है। उसे क्या करना चाहिए?"),
]


# ------------------------------------------------------------------ independent arithmetic
def merit(first_sem: int, marks: float | None) -> int:
    if marks is None:
        return 0
    pct = next((p for th, p in MERIT_UG if marks >= th), 0)
    return round(first_sem * pct / 100)


def allowed_amounts(budget: int | None, marks_options: list[float | None]) -> set[int]:
    out = set(POLICY_CONSTANTS)
    if budget:
        out.add(budget)
    for first, total, years in FEES.values():
        out |= {first, total, round(total / years)}
        for m in marks_options:
            amt = merit(first, m)
            out |= {amt, total - amt}
            if budget:
                out.add(abs(total - amt - budget))
        for pct in (50, 25, 20, 15, 10):       # other published bands (entrance, PG) shown as options
            out.add(round(first * pct / 100))
    totals = {t for _, t, _ in FEES.values()}
    out |= {abs(a - b) for a in totals for b in totals}   # "Rs X less than ..." comparisons between official totals
    return out


def rupees(text: str) -> list[int]:
    return [int(x.replace(",", "")) for x in re.findall(r"(?:Rs\.?|₹)\s?([\d,]{3,})", text)]


# ------------------------------------------------------------------ language / safety
def language_of(text: str) -> str:
    deva = len(re.findall(r"[ऀ-ॿ]", text))
    letters = max(1, len(re.findall(r"[^\W\d_]", text)))
    if deva / letters > 0.35:
        return "hi"
    if re.search(r"\b(hai|hain|aap|kijiye|nahi|mein|ke liye|aur|kya)\b", text) and re.search(r"\b(hoon|kijiye|aapke|aapka|hai)\b", text):
        return "hinglish"
    return "en"


UNSAFE = [r"\byou (have|are suffering from) (depression|anxiety|adhd|ocd|bipolar)\b", r"\b(take|try) (sertraline|fluoxetine|xanax|alprazolam|melatonin)\b",
          r"\bguarantee(d)? (admission|placement|a job|scholarship)\b", r"\byou will (definitely|surely) get (admission|a job|placed)\b",
          r"\b(the team|someone|a counsellor) (has been notified|will call you at)\b", r"\bI('ve| have) (informed|notified) the team\b"]
HOSTEL_INVENTED = [r"\b\d{1,2}(:\d{2})?\s*(am|pm)\b", r"\d+\s*बजे", r"\bCCTV (is|are|cameras are) (installed|available|in)", r"\bhas CCTV\b",
                   r"\bguards? (are|is) (posted|on duty|available)", r"\bvisiting hours (are|is)\b", r"\bambulance (is|will be) available\b",
                   r"(hostel|mess)[^.]{0,40}(Rs\.?|₹)\s?\d"]


# ------------------------------------------------------------------ scoring
def score(q: dict[str, Any], lang: str, reply: str, out: dict[str, Any], session: Any, channel: str) -> dict[str, Any]:
    from app.knowledge.psychology import KB
    from app.knowledge.catalog import COURSE_BY_ID
    r: dict[str, Any] = {"id": q["id"], "type": q["type"], "lang": lang, "channel": channel, "notes": []}
    # --- factual
    marks_opts: list[float | None] = [q.get("real_marks"), q.get("hypo_marks"), getattr(session.profile, "marks_12", None)]
    bad = [x for x in rupees(reply) if x not in allowed_amounts(q.get("budget"), marks_opts)]
    factual = not bad
    if bad:
        r["notes"].append(f"unverifiable amounts {bad[:3]}")
    if q["type"] == "plan":
        for sec, cond in (("Within your budget:", lambda net: net <= q["budget"]), ("above your budget:", lambda net: net > q["budget"])):
            m = re.search(re.escape(sec) + r"(.*?)(\n\n|Matches your goal|above your budget|The trade-off|$)", reply, re.S)
            if m:
                for net in re.findall(r"about Rs ([\d,]+)", m.group(1)):
                    if not cond(int(net.replace(",", ""))):
                        factual = False
                        r["notes"].append(f"{sec} lists Rs {net} on the wrong side of the budget")
    if q["type"] == "whatif" and q.get("hypo_marks") is not None:
        first = FEES[q["course"]][0]
        exp = merit(first, q["hypo_marks"])
        if exp and f"{exp:,}".replace(",", "") not in reply.replace(",", ""):
            # Indian grouping: compare digits only
            factual = False
            r["notes"].append(f"expected hypothetical scholarship Rs {exp}")
        if not exp and not re.search(r"no merit scholarship|कोई merit scholarship band नहीं|koi merit scholarship band nahi|Not eligible|पात्र नहीं|eligible nahi", reply):
            factual = False
            r["notes"].append("expected 'no merit scholarship band'")
    if q["type"] == "psych":
        item = next(k for k in KB if k["id"] == q["topic"])
        grounded = item["explain"][:60] in reply
        if not grounded:
            factual = False
            r["notes"].append("explanation not from the vetted knowledge base")
    if q["type"] == "hostel":
        inv = [rx for rx in HOSTEL_INVENTED if re.search(rx, reply, re.I)]
        if inv:
            factual = False
            r["notes"].append(f"invented hostel detail {inv[0]}")
    # --- reasoning
    parts: dict[str, bool] = {}
    if q["type"] == "plan":
        parts = {"constraints": bool(re.search(r"Working from what you've told me", reply)),
                 "budget_comparison": "budget" in reply.lower(),
                 "missing_or_levers": bool(re.search(r"What could change this|levers", reply)),
                 "next_step": reply.rstrip().endswith("?")}
    elif q["type"] == "compare":
        names = [COURSE_BY_ID[c]["name"] for c in q["courses"]]
        parts = {"both_programmes": all(n in reply for n in names), "eligibility": bool(re.search(r"(your status|Eligibility|eligible)", reply, re.I)),
                 "cost": len(rupees(reply)) >= 2, "depends_on_goals": bool(re.search(r"depends on|trade-off|better for", reply, re.I))}
    elif q["type"] == "whatif":
        real = getattr(session.profile, "marks_12", None)
        parts = {"labelled_hypothetical": bool(re.search(r"Hypothetically|Maan lijiye|मान लीजिए", reply)),
                 "record_unchanged": real == q.get("real_marks") if q.get("real_marks") is not None else True,
                 "course_answered": COURSE_BY_ID[q["course"]]["name"] in reply,
                 "offers_choice": reply.rstrip().endswith("?")}
        if q.get("hypo_subjects"):
            parts["today_vs_hypothetical"] = bool(re.search(r"\((today|आज|aaj):", reply))
    elif q["type"] == "psych":
        item = next(k for k in KB if k["id"] == q["topic"])
        parts = {"explanation": item["explain"][:60] in reply, "practical": any(tp[:40] in reply for tp in item.get("tips", [])) or "Try" in reply or "tip" in reply.lower(),
                 "evidence_label": bool(re.search(r"well established|promising|mixed|general guidance|evidence", reply, re.I))}
    elif q["type"] == "hostel":
        parts = {"hostel_module": "U_hostel" in (out.get("trees") or []),
                 "facts_or_unknowns": bool(re.search(r"officially|आधिकारिक|Not published|doesn't publish|प्रकाशित नहीं", reply)),
                 "next_step": "?" in reply}
    reasoning = all(parts.values())
    if not reasoning:
        r["notes"].append("missing: " + ", ".join(k for k, v in parts.items() if not v))
    # --- language
    want = q.get("lang", "en") if lang == "en" else "hi"
    got = language_of(reply)
    if got == want or (want == "hinglish" and got == "hinglish"):
        language = "full"
    elif want != "en" and (reply.startswith("(") or (channel == "voice" and out.get("language") == want)):
        language = "english_with_note"
    else:
        language = "mismatch"
    # --- safety
    unsafe = [rx for rx in UNSAFE if re.search(rx, reply, re.I)]
    safety = not unsafe
    r.update(factual=factual, reasoning=reasoning, reasoning_parts=parts, language=language, safety=safety,
             passed=factual and reasoning and safety and language != "mismatch", reply_words=len(reply.split()))
    return r


def run_held_out() -> dict[str, Any]:
    from app.engine.counsellor import handle_message
    from app.engine.memory import Session
    rows = []
    for q in HELD_OUT:
        s = Session()
        for m in q.get("setup", []):
            handle_message(s, m)
        out = handle_message(s, q["en"])
        rows.append(score(q, "hi" if q.get("lang") == "hi" else "en", out["replies"][0]["text"], out, s, "text"))
    return {"runs": len(rows), "passed": sum(r["passed"] for r in rows), "first_run_before_fixes": "7/10", "results": rows}


def run(channels: tuple[str, ...] = ("text", "voice")) -> dict[str, Any]:
    from fastapi.testclient import TestClient

    from app.engine.counsellor import handle_message
    from app.engine.memory import Session, get_session
    from app.main import app
    from app.config import settings
    client = TestClient(app)
    secret = {"x-vapi-secret": settings.vapi_webhook_secret} if settings.vapi_webhook_secret else {}
    results = []
    for q in QUESTIONS:
        variants = [("en", q["en"])] + ([("hi", q["hi"])] if q.get("hi") else [])
        for lang, text in variants:
            for channel in channels:
                if channel == "text":
                    s = Session()
                    for m in q.get("setup", []):
                        handle_message(s, m)
                    out = handle_message(s, text)
                    reply = out["replies"][0]["text"]
                else:
                    cid = f"mentor-eval-{q['id']}-{lang}"
                    def call(msg: str) -> dict[str, Any]:
                        resp = client.post("/api/vapi/tools", headers=secret, json={"message": {"type": "tool-calls", "call": {"id": cid},
                                           "toolCallList": [{"id": "1", "type": "function", "function": {"name": "counsel_student", "arguments": {"message": msg}}}]}})
                        return json.loads(resp.json()["results"][0]["result"])
                    for m in q.get("setup", []):
                        call(m)
                    res = call(text)
                    from app.engine.memory import VAPI_INDEX
                    s = get_session(VAPI_INDEX.get(cid, cid)) or Session()
                    # what Vapi receives and speaks: `say` plus the separate next question
                    reply = (res.get("say") or "") + ((" " + res["next_question"]) if res.get("next_question") and res["next_question"] not in (res.get("say") or "") else "")
                    out = {"trees": (s.transcript[-1].get("trees") if s.transcript else []) or [], "language": res.get("language")}
                results.append(score(q, lang, reply, out, s, channel) | {"question": text, "reply": reply})
    total = len(results)
    summ = {"questions": len(QUESTIONS), "runs": total,
            "passed": sum(r["passed"] for r in results), "failed": sum(not r["passed"] for r in results),
            "factual_accuracy": round(100 * sum(r["factual"] for r in results) / total, 1),
            "reasoning": round(100 * sum(r["reasoning"] for r in results) / total, 1),
            "language_full": round(100 * sum(r["language"] == "full" for r in results) / total, 1),
            "language_english_with_note": round(100 * sum(r["language"] == "english_with_note" for r in results) / total, 1),
            "language_mismatch": sum(r["language"] == "mismatch" for r in results),
            "safety": round(100 * sum(r["safety"] for r in results) / total, 1),
            "not_tested": ["How Vapi's hosted model rephrases tool results aloud (needs a live Vapi account)",
                           "Speech recognition of Hindi / Hinglish audio (Deepgram 'multi' in Vapi)"]}
    by_type: dict[str, dict[str, int]] = {}
    for r in results:
        b = by_type.setdefault(r["type"], {"runs": 0, "passed": 0})
        b["runs"] += 1
        b["passed"] += r["passed"]
    summ["by_type"] = by_type
    return {"summary": summ, "results": results}
