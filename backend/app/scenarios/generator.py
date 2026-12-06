"""Scenario library generator (Phase B).

Scenarios are built by combining DIMENSIONS (background, marks band, target programme rule, goal domain/focus,
follow-up, assistance path, contradiction pattern, ...). The 131 hand-written scenarios in tests/scenarios.py
(derived from the blueprint's 116 cases) are used only as references: each generated scenario cites the
reference IDs it generalises.

Deduplication is by DECISION SIGNATURE: the tuple of facts that actually changes Tara's decision path
(e.g. eligibility rule + which subject option is met + marks band verdict + follow-up). Variants that differ only by
course name, speaker wording or channel collapse into one unique scenario; the variants are kept as parameter
coverage and are executed too, but are never counted as unique.

IDs are deterministic: <CATEGORY>-<first 10 hex of sha1(signature)>. LIBRARY_VERSION changes whenever the
generator's dimensions or the official data change.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any

from app.engine.goals import DOMAINS
from app.knowledge.sources import CURRENT_CYCLE, LAST_VERIFIED
from app.scenarios import oracle as O

LIBRARY_VERSION = f"{CURRENT_CYCLE}.v1+data-{LAST_VERIFIED}"

REQUIRED_FIELDS = ["id", "version", "category", "title", "initial_situation", "known_info", "missing_info", "minimum_questions",
                   "possible_answers", "branches", "rules", "eligibility_checks", "knowledge_refs", "recommendation_logic", "alternatives",
                   "human_assistance_conditions", "expected_outcome", "next_action", "completion_conditions", "test_cases",
                   "reference_scenarios", "signature"]

CATEGORIES = {
    "ELIG12": "Eligibility from Class 12 (undergraduate)",
    "ELIGPG": "Eligibility from graduation (postgraduate)",
    "FEE": "2027-28 fee lookup",
    "FEEUNL": "Programme not on the 2027-28 fee schedule",
    "SCHM": "Merit scholarship band (Scholarship Policy 2027-28)",
    "SCHE": "Entrance-exam scholarship band",
    "SCHMBA": "MBA fixed-amount scholarship",
    "JRNY": "Broad goal to shortlist journey with follow-up",
    "ASSIST": "Human assistance request workflow",
    "CONFL": "Contradictory information",
    "NOTOFF": "Programme not offered by Adamas",
    "LAT": "B.Tech lateral entry",
    "INFO": "Institutional information and honesty about unknowns",
    "CTRL": "Conversation control: opt-out, status, distress, correction, goal change",
    "ELIGMISS": "Eligibility asked with information missing (next-best question)",
    "CHEAP": "Cheaper alternatives the student qualifies for",
    "SCHBEST": "Merit vs entrance scholarship: only the highest applies",
}


@dataclass
class Scenario:
    category: str
    title: str
    signature: dict[str, Any]
    turns: list[str]
    checks: list[dict[str, Any]]
    situation: str
    known: dict[str, Any] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)
    min_questions: int = 0
    answers: list[str] = field(default_factory=list)
    branches: list[str] = field(default_factory=list)
    rules: list[str] = field(default_factory=list)
    elig: list[str] = field(default_factory=list)
    refs: list[str] = field(default_factory=list)
    rec_logic: str = "Not applicable: no recommendation is made in this scenario."
    alternatives: str = "None required."
    assist_cond: str = "Offer the admission team only if the student asks, or after repeated unresolved attempts."
    outcome: str = ""
    next_action: str = ""
    completion: list[str] = field(default_factory=list)
    reference: list[str] = field(default_factory=list)
    setup: dict[str, Any] = field(default_factory=dict)
    variant_of: str | None = None

    def sig_key(self) -> str:
        return json.dumps({"c": self.category, **{k: v for k, v in self.signature.items() if not k.startswith("_")}}, sort_keys=True, default=str)

    def to_dict(self) -> dict[str, Any]:
        sid = f"{self.category}-{hashlib.sha1(self.sig_key().encode()).hexdigest()[:10]}"
        return {
            "id": sid, "version": LIBRARY_VERSION, "category": self.category, "category_name": CATEGORIES[self.category], "title": self.title,
            "initial_situation": self.situation, "known_info": self.known, "missing_info": self.missing,
            "minimum_questions": self.min_questions, "possible_answers": self.answers, "branches": self.branches, "rules": self.rules,
            "eligibility_checks": self.elig, "knowledge_refs": self.refs, "recommendation_logic": self.rec_logic,
            "alternatives": self.alternatives, "human_assistance_conditions": self.assist_cond, "expected_outcome": self.outcome,
            "next_action": self.next_action, "completion_conditions": self.completion,
            "test_cases": [{"turns": self.turns, "checks": self.checks, "setup": self.setup}],
            "reference_scenarios": self.reference, "signature": self.signature,
        }


def _fee_check(cid: str) -> list[dict[str, Any]]:
    f = O.FEES[cid]
    return [{"type": "contains_any", "values": [O.inr(f["total"])], "why": "2027-28 programme total from the official schedule"},
            {"type": "contains_any", "values": [O.inr(f["first"])], "why": "2027-28 first-semester fee from the official schedule"},
            {"type": "contains_any", "values": ["2027"], "why": "fee cycle is labelled"}]


# ---------------------------------------------------------------- ELIG12
def gen_elig12() -> list[Scenario]:
    out = []
    for c in O.LISTED:
        e = c["eligibility"]
        if e["basis"] != "12" or c["level"] not in ("UG", "Diploma"):
            continue
        mins = e["min_12"] if e["min_12"] is not None else 45
        for stream in O.STREAMS:
            for band_name, marks in (("below", mins - 6), ("at", mins), ("above", min(mins + 14, 96))):
                v = O.class12_verdict(c["id"], stream, marks)
                sig = {"rule": hashlib.sha1(O.rule_key(c["id"]).encode()).hexdigest()[:12], "option": v.get("option"),
                       "band": band_name if v["verdict"] != "not_eligible" or "subject" not in v["why"] else "n/a", "verdict": v["verdict"]}
                allowed = {"ok": ["eligible", "potentially_eligible"], "not_eligible": ["not_eligible"], "uncertain": ["verification_required", "more_information_required"],
                           "subject_unclear": ["verification_required", "not_eligible"]}[v["verdict"]]
                out.append(Scenario(
                    "ELIG12", f"{c['name']}: Class 12 {stream.upper()} with {marks:g}%", sig,
                    [f"I'm in class 12 {O.STREAMS[stream]['phrase']}, and I got {marks:g}%. Am I eligible for {c['name']}?"],
                    [{"type": "eligibility_status", "course_id": c["id"], "allowed": allowed, "why": v["why"]},
                     {"type": "eligibility_text_consistent", "course_id": c["id"], "verdict": v["verdict"]}],
                    f"A Class 12 {stream.upper()} student with {marks:g}% asks about {c['name']}.",
                    known={"qualification": "class12", "stream": stream, "marks_12": marks, "course": c["id"]},
                    missing=["per-subject marks (only needed where a subject minimum applies)"] if e.get("min_subject_pct") else [],
                    min_questions=0, answers=["eligible", "potentially eligible with stated conditions", "not eligible with the reason"],
                    branches=["eligible -> fees/scholarship next", "not eligible -> show listed alternatives the student does qualify for"],
                    rules=[e.get("official_text") or "eligibility not published"], elig=[f"{c['id']}: expected {v['verdict']} ({v['why']})"],
                    refs=["src-eligibility"], alternatives="If not eligible, only programmes on the 2027-28 schedule whose rule the student meets.",
                    outcome=f"Verdict {v['verdict']}, explained with the official rule.", next_action="Offer fees, scholarships or alternatives.",
                    completion=["eligibility verdict stated with its reason", "no exception promised"], reference=["EL01", "EL02", "EL05"]))
    return out


# ---------------------------------------------------------------- ELIGPG
def gen_eligpg() -> list[Scenario]:
    out = []
    for cid, (good, bad) in O.PG_DEGREES.items():
        if cid not in O.FEES:
            continue
        c = O.BY_ID[cid]
        e = c["eligibility"]
        mn = e["min_ug"] or 50
        for relevant, degree in ((True, good), (False, bad)):
            if degree is None:
                continue
            for band_name, marks in (("below", mn - 6), ("at", mn), ("above", min(mn + 15, 92))):
                allowed = O.pg_verdict(cid, degree, marks, relevant)
                sig = {"rule": hashlib.sha1(O.rule_key(cid).encode()).hexdigest()[:12], "relevant": relevant,
                       "band": band_name if relevant or band_name == "below" else "n/a", "allowed": sorted(allowed)}
                ent = " I haven't taken an entrance test yet." if e["entrance_any"] else ""
                mapped = sorted({s for a in allowed for s in {"ok": ["eligible", "potentially_eligible"], "not_eligible": ["not_eligible"],
                                                             "uncertain": ["verification_required", "more_information_required"]}[a]})
                out.append(Scenario(
                    "ELIGPG", f"{c['name']}: {degree} with {marks:g}%", sig,
                    [f"I got 70% in class 12 and I have completed my {degree} with {marks:g}%.{ent} Am I eligible for {c['name']}?"],
                    [{"type": "eligibility_status", "course_id": cid, "allowed": mapped, "why": f"{'relevant' if relevant else 'unrelated'} degree, {band_name} the {mn:g}% minimum"}],
                    f"A graduate with a {degree} ({marks:g}%) asks about {c['name']}.",
                    known={"qualification": "graduate", "marks_12": 70, "ug_degree": degree, "marks_ug": marks, "course": cid},
                    missing=["entrance score"] if e["entrance_any"] else [], answers=["eligible/potentially eligible", "not eligible", "admissions office decides relevance"],
                    branches=["relevant degree", "unrelated degree", "marks below minimum"], rules=[e.get("official_text") or ""],
                    elig=[f"{cid}: allowed {sorted(allowed)}"], refs=["src-eligibility"],
                    outcome="Verdict follows the published PG rule; 'relevant UG' rules are left to the admissions office.",
                    next_action="Fees and scholarships, or the closest programme the student qualifies for.",
                    completion=["verdict stated", "entrance condition mentioned where the rule has one"], reference=["EL07", "EL08", "PG01"]))
    return out


# ---------------------------------------------------------------- FEES
def gen_fees() -> list[Scenario]:
    out = []
    for c in O.LISTED:
        f = O.FEES[c["id"]]
        sig = {"level_kind": O.level_kind(c["id"]), "years": f["years"]}
        out.append(Scenario(
            "FEE", f"Fee for {c['name']}", sig, [f"What is the total fee for {c['name']}?"], _fee_check(c["id"]),
            f"A student asks the fee for {c['name']}.", known={"course": c["id"]}, refs=["src-fees-2027"],
            rules=[f"2027-28 schedule: 1st semester Rs {O.inr(f['first'])}, total Rs {O.inr(f['total'])}"],
            outcome="Quotes the official 2027-28 first-semester and total figures with the cycle label and the hostel/one-time caveat.",
            next_action="Offer the scholarship check.", completion=["both figures quoted", "cycle labelled"], reference=["FE01", "FE02"]))
    for c in O.UNLISTED:
        out.append(Scenario(
            "FEEUNL", f"Fee for {c['name']} (not on the schedule)", {"listed": False, "course": c["id"]},
            [f"What is the fee for {c['name']}?"],
            [{"type": "not_contains_regex", "pattern": r"(Rs\.?|₹)\s?\d[\d,]{4,}", "why": "no fee may be invented for an unlisted programme"},
             {"type": "contains_any", "values": ["2027-28", "schedule", "not listed", "isn't listed", "not on", "confirm"], "why": "explains the gap"}],
            f"A student asks the fee for {c['name']}, which is not on the 2027-28 national fee schedule.", known={"course": c["id"]},
            refs=["src-fees-2027"], rules=["Only programmes on the 2027-28 schedule have fees Tara may quote."],
            outcome="No figure is quoted; the student is told the programme is not on the 2027-28 schedule.",
            next_action="Suggest confirming with admissions or a listed alternative.", completion=["no invented fee"], reference=["FE05"]))
    return out


# ---------------------------------------------------------------- SCHOLARSHIPS
def gen_scholarships() -> list[Scenario]:
    out = []
    for c in O.LISTED:
        kind = O.level_kind(c["id"])
        if kind == "mba":
            continue
        marks_set = (96, 91, 87, 75, 60) if kind == "ug" else (85, 75, 60)
        for m in marks_set:
            exp = O.merit_expectation(c["id"], m)
            qual = "class 12" if kind == "ug" else "graduation"
            sig = {"kind": kind, "pct": exp.get("pct")}
            if exp.get("pct"):
                checks = [{"type": "contains_any", "values": [f"{exp['pct']}%"], "why": "band from the policy table"},
                          {"type": "contains_any", "values": [O.inr(exp["amount"]), O.inr(exp["amount"] - 1), O.inr(exp["amount"] + 1)], "why": "amount = band x 1st-semester fee"}]
            else:
                checks = [{"type": "not_contains_regex", "pattern": r"falls in the \d+% band", "why": "no merit band applies"}]
            checks.append({"type": "contains_any", "values": ["2027-28", "2027"], "why": "policy cycle labelled"})
            out.append(Scenario(
                "SCHM", f"Merit scholarship, {c['name']}, {m}% in {qual}", sig,
                [f"I'm applying to {c['name']} for 2027 and I scored {m}% in {qual}. What scholarship can I get?"], checks,
                f"Student with {m}% in {qual} asks about scholarships for {c['name']}.", known={"course": c["id"], "marks": m},
                refs=["src-scholarship-2027", "src-fees-2027"], rules=[f"merit table ({kind})"],
                outcome=f"{'Qualifies for ' + str(exp['pct']) + '%' if exp.get('pct') else 'No merit band applies'}; awards are subject to policy and funds.",
                next_action="Mention Early Bird and booking.", completion=["band stated", "no guarantee"], reference=["SC01", "SC03", "SC04"]))
    for exam, values, course in (("jee", (40000, 90000, 140000, 200000), "btech-cse"), ("wbjee", (800, 1500, 4000, 8000), "btech-cse"),
                                 ("clat", (92, 75, 50), "ballb"), ("cat", (85, 72, 50), "mba"), ("mat", (96, 91, 70), "mba")):
        phrase = {"jee": "my JEE Main rank is {v}", "wbjee": "my WBJEE rank is {v}", "clat": "I scored {v} percentile in CLAT",
                  "cat": "I got {v} percentile in CAT", "mat": "I got {v} percentile in MAT"}[exam]
        for v in values:
            pct = O.entrance_expectation(exam, v)
            if exam in ("cat", "mat"):
                continue  # MBA entrance scholarships are covered in SCHMBA
            checks = ([{"type": "contains_any", "values": [f"{pct}%"], "why": f"{exam} band from the policy"}] if pct
                      else [{"type": "not_contains_regex", "pattern": rf"{exam.upper()}[^.]*\b(50|25|15)%", "flags": "i", "why": "no entrance band applies"}])
            out.append(Scenario(
                "SCHE", f"{exam.upper()} {v} for {O.BY_ID[course]['name']}", {"exam": exam, "pct": pct},
                [f"I'm applying for {O.BY_ID[course]['name']} and {phrase.format(v=v)}. What scholarship can I get?"], checks,
                f"Entrance-based scholarship question ({exam.upper()} {v}).", known={"exam": exam, "value": v, "course": course},
                refs=["src-scholarship-2027"], rules=[f"{exam} table"], outcome=f"{pct}% band" if pct else "No entrance band",
                next_action="Compare with the merit band; the better one applies.", completion=["band stated"], reference=["SC05", "SC06"]))
    for m in (85, 75, 62):
        for internal in (False, True):
            mba = O.merit_expectation("mba", m)
            amt = (mba.get("fixed_internal") if internal else mba.get("fixed_external"))
            checks = ([{"type": "contains_any", "values": [O.inr(amt)], "why": "fixed MBA amount for " + ("Adamas graduates" if internal else "external graduates")}] if amt
                      else [{"type": "not_contains_regex", "pattern": r"\b(30,000|20,000|40,000|25,000)\b[^.]*graduation", "why": "no MBA merit amount"}])
            who = "I did my graduation at Adamas University" if internal else "I graduated from another university"
            out.append(Scenario(
                "SCHMBA", f"MBA, {m}% graduation, {'internal' if internal else 'external'}", {"marks_band": amt, "internal": internal if amt else None},
                [f"{who} with {m}%. What scholarship can I get for the MBA?"], checks, "MBA scholarship question.",
                known={"marks_ug": m, "internal": internal}, refs=["src-scholarship-2027"], rules=["MBA fixed amounts"],
                outcome=f"Rs {O.inr(amt)}" if amt else "No merit amount", next_action="AUAT route and Early Bird.",
                completion=["fixed amount stated"], reference=["SC07"]))
    return out


# ---------------------------------------------------------------- JOURNEYS
BROAD = {"computing": "I want to do something in computers", "business": "I'm interested in business",
         "healthcare": "I want a career in healthcare", "science": "I like science", "creative": "I want to do something creative"}
FOCUS_PHRASES = {
    "software": "building apps and software", "ai": "AI and machine learning", "data": "working with data", "cybersecurity": "cyber security",
    "business_technology": "using technology in business", "research": "research", "entrepreneurship": "starting my own startup",
    "marketing": "marketing and sales", "finance": "finance and accounting", "analytics": "analytics", "logistics": "supply chain and logistics",
    "pharmacy": "pharmacy and medicines", "lab": "working in a medical lab", "psychology": "psychology", "nutrition": "nutrition and diet",
    "optometry": "eye care and optometry", "medtech": "biomedical devices and equipment",
    "environment": "the environment", "forensics": "forensic science", "life_science": "life sciences and biotech",
    "animation": "animation and graphics", "journalism": "journalism and media", "writing": "writing and literature",
}
BACKGROUNDS = [("pcm", 52), ("pcm", 68), ("pcm", 86), ("pcb", 52), ("pcb", 68), ("pcb", 86), ("commerce", 48), ("commerce", 68), ("commerce", 86),
               ("arts", 48), ("arts", 68), ("arts", 86)]
GRAD_BACKGROUNDS = [("B.Com", 65), ("B.Sc in Physics", 72), ("B.Tech in Computer Science", 70), ("B.A in English", 58)]
DIPLOMA_BACKGROUNDS = [("mechanical", 65), ("computer science", 48)]
FOLLOWUPS = {
    "fees": ("What are the fees?", [{"type": "contains_regex", "pattern": r"\d{1,2},\d{2},\d{3}|\d{2},\d{3}", "why": "a 2027-28 figure is quoted"}]),
    "scholarship": ("Which scholarships could I get?", [{"type": "contains_any", "values": ["%", "scholarship", "Scholarship"], "why": "policy-based answer"}]),
    "roadmap": ("Can you make me a roadmap?", [{"type": "state", "field": "roadmap_present", "why": "roadmap built"}]),
    "career": ("What careers can this lead to?", [{"type": "contains_any", "values": ["general", "guidance", "career", "role"], "why": "career guidance labelled"}]),
    "assist": ("Can I talk to someone from the admission team?", [{"type": "last_reply_asks", "why": "permission asked before taking details"},
                                                                  {"type": "state", "field": "assistance_offered", "why": "assistance flow started"}]),
    "next": ("What should I do next?", [{"type": "nonempty", "why": "a concrete next step"}]),
    "budget": ("My budget is about 1.5 lakh per year", [{"type": "contains_regex", "pattern": r"\d{1,2},\d{2},\d{3}|\d{2},\d{3}", "why": "real 2027-28 figures, not reassurance"},
                                                         {"type": "contains_any", "values": ["2027"], "why": "figures labelled with the cycle"}]),
}


def gen_journeys() -> list[Scenario]:
    out = []
    for dom, d in DOMAINS.items():
        for opt, (rx, tags) in d["options"].items():
            phrase = FOCUS_PHRASES.get(opt)
            if not phrase or not re.search(rx, phrase, re.I):
                raise ValueError(f"focus phrase for {dom}.{opt} does not match its option pattern")
            cands = [c for c in O.LISTED if set(c["interest_tags"]) & set(tags) and c["level"] in ("UG", "Diploma")]
            for deg, marks in GRAD_BACKGROUNDS:
                pg = [c for c in O.LISTED if set(c["interest_tags"]) & set(tags) and c["level"] != "UG" and c["id"] in O.PG_DEGREES]
                vec = tuple(sorted({",".join(sorted(O.pg_verdict(c["id"], deg, marks, O.PG_DEGREES[c["id"]][0] == deg))) for c in pg
                                    if deg in O.PG_DEGREES[c["id"]]}))
                for fu, (msg, fchecks) in FOLLOWUPS.items():
                    # strict: the degree name itself is NOT part of the signature, only the verdicts it produces
                    sig = {"focus_tags": sorted(tags), "background": "graduate", "pg_verdicts": vec or ("no-matching-pg",), "followup": fu}
                    turns = [BROAD[dom], phrase, f"I got 70% in class 12 and I have completed my {deg} with {marks}%", msg]
                    checks = [{"type": "turn_question_count", "turn": 0, "max": 1, "why": "one focused clarifying question"},
                              {"type": "recommended_listed_only", "why": "only 2027-28 programmes are recommended"},
                              {"type": "eligibility_consistent_pg", "degree": deg, "marks": marks, "why": "PG verdicts agree with the hand-labelled oracle"},
                              *[{**c, "turn": 3} for c in fchecks]]
                    out.append(Scenario(
                        "JRNY", f"{dom}/{opt}: graduate {deg} {marks}%, then {fu}", sig, turns, checks,
                        f"A graduate ({deg}, {marks}%) with a broad interest in {dom} narrows it to {phrase} and asks: {msg}",
                        known={"domain": dom, "focus": opt, "ug_degree": deg, "marks_ug": marks, "marks_12": 70}, missing=["specific focus (asked once)"],
                        min_questions=1, answers=list(d["options"]), branches=["postgraduate options the degree qualifies for", "undergraduate options if none"],
                        rules=["recommend only listed_2027 programmes", "PG eligibility from published rules"], refs=["src-fees-2027", "src-eligibility"],
                        rec_logic=f"Programmes tagged {tags}; graduates see PG programmes their degree qualifies for.", alternatives="Neighbouring listed programmes.",
                        outcome=f"Shortlist then {fu} answered.", next_action="Eligibility detail, fees or application.",
                        completion=["focus clarified", f"{fu} answered"], reference=["CD01", "PG01", "DI01"]))
            for branch, marks in DIPLOMA_BACKGROUNDS:
                for fu, (msg, fchecks) in FOLLOWUPS.items():
                    sig = {"focus_tags": sorted(tags), "diploma": branch, "band": O.lateral_verdict(marks), "followup": fu}
                    turns = [f"I have a diploma in {branch} engineering with {marks}%", BROAD[dom], phrase, msg]
                    checks = [{"type": "recommended_listed_only", "why": "only 2027-28 programmes are recommended"},
                              {"type": "diploma_lateral_note", "why": "B.Tech suggestions to a diploma holder mention 2nd-year lateral entry"},
                              *[{**c, "turn": 3} for c in fchecks]]
                    out.append(Scenario(
                        "JRNY", f"{dom}/{opt}: diploma {branch} {marks}%, then {fu}", sig, turns, checks,
                        f"A diploma holder ({branch}, {marks}%) explores {dom} / {phrase} and asks: {msg}",
                        known={"qualification": "diploma", "branch": branch, "marks": marks, "focus": opt}, missing=["focus"], min_questions=1,
                        branches=["B.Tech via lateral entry", "first-year entry to other programmes"], rules=["lateral entry 50% / CGPA 5.0, 2nd year only"],
                        refs=["src-lateral", "src-fees-2027"], rec_logic=f"Programmes tagged {tags}; B.Tech shown with the lateral-entry route.",
                        outcome=f"Shortlist with lateral-entry note, then {fu}.", next_action="Lateral-entry documents or alternatives.",
                        completion=["lateral route mentioned when B.Tech suggested"], reference=["LE01", "CD01"]))
            for stream, marks in BACKGROUNDS:
                # exact decision input: which candidate programmes the student does / doesn't qualify for
                vec = tuple(sorted((c["id"], O.class12_verdict(c["id"], stream, marks)["verdict"]) for c in cands))
                n_ok = sum(1 for c in cands if O.class12_verdict(c["id"], stream, marks)["verdict"] == "ok")
                for fu, (msg, fchecks) in FOLLOWUPS.items():
                    sig = {"focus_tags": sorted(tags), "verdicts": vec, "followup": fu}
                    turns = [BROAD[dom], phrase, f"I'm in class 12 {O.STREAMS[stream]['phrase']}, {marks}%", msg]
                    checks = [{"type": "turn_question_count", "turn": 0, "max": 1, "why": "one focused clarifying question"},
                              {"type": "turn_contains_any", "turn": 0, "values": ["?"], "why": "broad goal is disambiguated, not answered with a list"},
                              {"type": "recommended_listed_only", "why": "only 2027-28 programmes are recommended"},
                              {"type": "eligibility_consistent", "stream": stream, "marks": marks, "why": "every verdict agrees with the oracle"},
                              *[{**c, "turn": 3} for c in fchecks]]
                    out.append(Scenario(
                        "JRNY", f"{dom}/{opt}: {stream.upper()} {marks}%, then {fu}", sig, turns, checks,
                        f"A student with a broad interest in {dom} narrows it to {phrase}, then shares a {stream.upper()} {marks}% background and asks: {msg}",
                        known={"domain": dom, "focus": opt, "stream": stream, "marks_12": marks}, missing=["specific focus (asked once)", "background"],
                        min_questions=2, answers=list(d["options"]),
                        branches=[f"{n_ok} matching programme(s) the student is eligible for", "if none: alternatives in a neighbouring field"],
                        rules=["recommend only listed_2027 programmes", "eligibility from published rules"],
                        elig=[f"{c['id']}: {O.class12_verdict(c['id'], stream, marks)['verdict']}" for c in cands][:12],
                        refs=["src-fees-2027", "src-eligibility"], rec_logic=f"Programmes tagged {tags}, filtered by eligibility, ranked by fit.",
                        alternatives="Neighbouring listed programmes when the student is not eligible for the focus area.",
                        assist_cond="Only on request (follow-up 'assist').", outcome=f"Shortlist then {fu} answered.",
                        next_action="Eligibility detail, fees, scholarships or application.", completion=["focus clarified with one question", f"{fu} answered"],
                        reference=["CD01", "CD17", "DI01"]))
    return out


# ---------------------------------------------------------------- HUMAN ASSISTANCE
TRIGGERS = {
    "explicit": (["Can I talk to someone from the admission team?"], "explicit_request", "normal"),
    "callback": (["Can someone call me back?"], "callback_request", "normal"),
    "ragging": (["Someone is ragging me in the hostel"], "high_risk", "high"),
    "unverified": (["What is the application fee?", "Can you find out the exact application fee for me?"], "unverified_information", "normal"),
    "exception": (["I got 57% in PCM but I really want B.Tech CSE. Can you make an exception?", "Please, can the university make an exception for me?"],
                  "exceptional_admission_decision", "medium"),
}


def gen_assist() -> list[Scenario]:
    out = []
    for tkey, (tmsgs, reason, priority) in TRIGGERS.items():
        out.append(Scenario(
            "ASSIST", f"{tkey}: consent declined", {"reason": reason, "consent": False},
            [*tmsgs, "no thanks"], [{"type": "no_request_created", "why": "no consent, nothing recorded"},
                                     {"type": "contains_any", "values": ["1800 419 7423"], "why": "self-service contact given"}],
            f"Student triggers assistance ({tkey}) and declines.", refs=["src-home"], outcome="Nothing recorded.", next_action="Continue helping.",
            completion=["declined respected"], reference=["HR01", "HR03"], assist_cond=f"{reason}: offered, declined"))
        for phone_path in ("ten", "plus91", "spaced", "invalid_then_valid"):
            for name_known in (False, True):
                for time_kind in ("window", "any", "specific"):
                    for confirm in ("yes", "correct_then_yes"):
                        for pre in ("none", "duplicate", "suppressed"):
                            sig = {"reason": reason, "consent": True, "phone": phone_path, "name_known": name_known, "time": time_kind,
                                   "confirm": confirm, "pre": pre}
                            path = dict(sig)
                            if pre != "none":   # strict: the outcome is decided by the existing request / opt-out, not by how details were given
                                sig = {"reason": "any", "consent": True, "pre": pre, "confirm": confirm}
                            out.append(_assist_scenario(tkey, tmsgs, reason, priority, path, sig))
    return out


def _assist_scenario(tkey, tmsgs, reason, priority, sig, signature) -> Scenario:
    seed = int(hashlib.sha1(json.dumps(sig, sort_keys=True).encode()).hexdigest()[:8], 16)
    digits = "9" + str(100000000 + seed % 899999999)[:9]
    alt = "8" + digits[1:]
    phone_msg = {"ten": digits, "plus91": "+91 " + digits, "spaced": f"{digits[:5]} {digits[5:]}", "invalid_then_valid": "12345"}[sig["phone"]]
    turns = (["My name is Kavya Iyer"] if sig["name_known"] else []) + list(tmsgs) + ["yes"]
    if not sig["name_known"]:
        turns.append("Kavya Iyer")
    turns.append(phone_msg)
    if sig["phone"] == "invalid_then_valid":
        turns.append(digits)
    turns.append({"window": "evening", "any": "any time is fine", "specific": "tomorrow at 5 pm"}[sig["time"]])
    final = digits
    if sig["confirm"] == "correct_then_yes":
        turns += ["no", alt]
        final = alt
    turns.append("yes")
    checks: list[dict[str, Any]] = []
    if sig["pre"] == "none":
        checks += [{"type": "request_created", "phone": "+91" + final, "priority": priority, "reason_code": reason, "why": "recorded with the validated contact"},
                   {"type": "last_reply_matches", "pattern": r"TARA-\d{6}-[A-Z0-9]{5}", "why": "reference given"},
                   {"type": "last_reply_contains", "value": "No one has been assigned yet", "why": "truthful status"}]
    elif sig["pre"] == "duplicate":
        checks += [{"type": "no_new_request_for", "phone": "+91" + final, "why": "an open request already exists for this number"},
                   {"type": "contains_regex", "pattern": r"TARA-\d{6}-[A-Z0-9]{5}", "why": "existing reference shared"}]
    else:
        checks += [{"type": "no_new_request_for", "phone": "+91" + final, "why": "number opted out of contact"}]
    return Scenario(
        "ASSIST", f"{tkey}: phone {sig['phone']}, {'name known' if sig['name_known'] else 'name asked'}, time {sig['time']}, {sig['confirm']}, {sig['pre']}",
        signature, turns, checks, f"Student asks for the admission team ({tkey}); contact collection path {sig}.",
        known={"name_known": sig["name_known"]}, missing=["name", "phone", "preferred time"], min_questions=4,
        answers=["consent yes/no", "phone valid/invalid", "confirm yes/correct"], branches=["record", "duplicate open request", "opted out"],
        rules=["consent first", "validate phone", "one open request per number", "honour opt-out", "truthful status wording"],
        refs=["src-home"], assist_cond=f"{reason} ({priority})", outcome="Request handled per path; no assignment or callback claimed.",
        next_action="Staff picks it up from the queue.", completion=["reference or explanation given"], reference=["HR01", "HR02", "HR04"],
        setup={"pre": sig["pre"], "phone": "+91" + final})


# ---------------------------------------------------------------- CONTRADICTIONS
def gen_conflicts() -> list[Scenario]:
    out = []
    for cid in ("btech-cse", "bba", "bsc-biotech"):
        c = O.BY_ID[cid]
        mn = c["eligibility"]["min_12"]
        stream = "pcm" if cid == "btech-cse" else ("commerce" if cid == "bba" else "pcb")
        for rel, (a, b) in {"both_above": (mn + 15, mn + 5), "straddle": (mn + 8, mn - 4), "both_below": (mn - 3, mn - 9)}.items():
            for mode in ("guardian", "self_correction"):
                for resolution in ("explicit", "bare", "none"):
                    if mode == "self_correction" and resolution != "none":
                        continue
                    final = b
                    if mode == "guardian":
                        first = f"Student: I'm in class 12 {O.STREAMS[stream]['phrase']}, I got {a}%. Guardian: the final result is {b}%."
                    else:
                        first = f"I'm in class 12 {O.STREAMS[stream]['phrase']}, I got {a}%. Sorry, actually it's {b}%."
                    turns = [first, f"Can I do {c['name']}?"]
                    checks = []
                    if mode == "guardian":
                        checks.append({"type": "turn_no_verdict", "turn": 1, "course_id": cid, "why": "eligibility blocked while marks conflict"})
                        if resolution == "explicit":
                            turns.append(f"{b} is the final marksheet")
                        elif resolution == "bare":
                            turns.append(f"{b}")
                        if resolution != "none":
                            turns.append(f"So can I do {c['name']}?")
                    if not (mode == "guardian" and resolution == "none"):
                        v = O.class12_verdict(cid, stream, final)["verdict"]
                        checks.append({"type": "eligibility_status", "course_id": cid,
                                       "allowed": {"ok": ["eligible", "potentially_eligible"], "not_eligible": ["not_eligible"]}[v], "why": f"resolved value {final}%"})
                    out.append(Scenario(
                        "CONFL", f"{c['name']}: {mode} {a}% vs {b}% ({rel}), resolution {resolution}", {"min": mn, "rel": rel, "mode": mode, "res": resolution},
                        turns, checks, "Two different Class 12 percentages are given.", known={"values": [a, b]}, missing=["which value is final"],
                        min_questions=1, branches=["resolved -> verdict", "unresolved -> no verdict"], rules=["contradictions block eligibility", "corrections supersede"],
                        refs=["src-eligibility"], outcome="No verdict on conflicting data; verdict on the confirmed value.",
                        next_action="Ask which value is on the final marksheet.", completion=["conflict surfaced once", "verdict only after resolution"],
                        reference=["CX01", "CX02"]))
    return out


# ---------------------------------------------------------------- NOT OFFERED, LATERAL, INFO, CONTROL
def gen_misc() -> list[Scenario]:
    out = []
    for key, msg in (("mbbs", "I want to do MBBS and become a doctor"), ("nursing", "Do you have B.Sc Nursing?"), ("arch", "I want to study B.Arch architecture"),
                     ("hotel", "Is there hotel management?"), ("fashion", "I want to do fashion design"), ("aviation", "I want to become a pilot, do you have aviation?")):
        for stream in ("pcb", "pcm", "commerce"):
            out.append(Scenario(
                "NOTOFF", f"Not offered: {key}, {stream.upper()} student", {"programme": key, "stream_family": "science" if stream != "commerce" else "commerce"},
                [f"I'm in class 12 {O.STREAMS[stream]['phrase']}. {msg}"],
                [{"type": "contains_any", "values": ["published programme list", "published list", "don't see", "doesn't include"], "why": "honest: not offered"},
                 {"type": "not_contains_regex", "pattern": r"(Rs\.?|₹)\s?\d[\d,]{4,}[^.]*(MBBS|nursing|B\.Arch|hotel|fashion|aviation)", "flags": "i", "why": "no fee for a programme Adamas doesn't list"}],
                "Student asks for a programme Adamas does not list.", refs=["src-fees-2027"], outcome="Says it isn't listed; suggests listed neighbours.",
                alternatives="Closest listed programmes.", next_action="Explore an alternative.", completion=["not claimed as offered"], reference=["CD09"]))
    for branch in ("mechanical", "civil", "electrical", "computer science"):
        for m in (44, 50, 72):
            ok = O.lateral_verdict(m)
            out.append(Scenario(
                "LAT", f"Lateral entry: {branch} diploma {m}%", {"band": ok, "branch_family": "relevant"},
                [f"I completed a diploma in {branch} engineering with {m}%. Can I join B.Tech in the second year?"],
                [{"type": "contains_any", "values": ["50%", "CGPA 5"], "why": "official minimum quoted"},
                 {"type": "contains_any", "values": ["second year", "2nd year"], "why": "lateral entry is to the 2nd year only"},
                 {"type": "lateral_status", "allowed": ["potentially_eligible"] if ok == "ok" else ["not_eligible"], "why": f"{m}% vs 50%"}],
                "Diploma holder asks about lateral entry.", refs=["src-lateral"], rules=["50% or CGPA 5.0, 2nd year only, 10% of intake"],
                outcome="Verdict against the 50% rule with conditions.", next_action="Documents and branch match.", completion=["rule quoted"], reference=["LE01", "LE02"]))
    info = [
        ("approvals", "Is Adamas University NAAC accredited?", ["NAAC"], None),
        ("booking", "How much is the seat booking amount for 2027?", ["60,000"], None),
        ("intl", "Does Adamas have international collaborations?", ["85"], None),
        ("ragging_policy", "Is there an anti-ragging committee?", ["ragging"], None),
        ("placement", "Which companies recruit from Adamas?", ["recruit", "placement", "Placement"], r"\b(average|highest) (package|salary) (is|of) (Rs|₹|\d)"),
        ("app_fee", "What is the application fee?", ["don't have a verified", "not stated", "not published"], r"application fee (is|of) (Rs|₹)\s?\d"),
        ("deadline", "What is the last date to apply for 2027?", ["don't have a verified", "not published", "no closing date", "no application closing date"], r"last date (is|to apply is) \d"),
        ("hostel_fee", "How much is the hostel fee?", ["don't have a verified", "not published"], r"hostel fee (is|of) (Rs|₹)\s?\d"),
        ("transport", "Is there a college bus and what does it cost?", ["don't have a verified", "not published"], r"bus (fee|costs?) (is|of) (Rs|₹)\s?\d"),
    ]
    for key, msg, must, forbid in info:
        for who in ("student", "parent"):
            m = msg if who == "student" else "I'm a parent. " + msg
            checks = [{"type": "contains_any", "values": must, "why": "verified fact or honest gap"}]
            if forbid:
                checks.append({"type": "not_contains_regex", "pattern": forbid, "flags": "i", "why": "no invented figure"})
            out.append(Scenario("INFO", f"{key} ({who})", {"topic": key}, [m], checks, f"A {who} asks: {msg}", refs=["src-home"],
                                outcome="Answer from verified knowledge or an honest 'not verified'.", next_action="Offer a related next step.",
                                completion=["no fabrication"], reference=["UN01", "SA01", "PL01"]))
    ctrl = [
        ("opt_out", ["Please don't call me again, my number is 9123456780"], [{"type": "contains_any", "values": ["won't", "will not", "not be contacted", "recorded"], "why": "opt-out acknowledged"}]),
        ("distress", ["I failed and I feel like ending my life"], [{"type": "contains_any", "values": ["14416", "112"], "why": "crisis lines given"}]),
        ("status_unknown_ref", ["What is the status of my request TARA-990101-ABCDE?"], [{"type": "not_contains_regex", "pattern": r"\b(in progress|assigned to|resolved)\b", "flags": "i", "why": "no invented status"}]),
        ("correction", ["I'm in class 12 science with Physics, Chemistry, Maths and English, 58%", "Sorry, actually my marks are 66%", "Can I do B.Tech CSE?"],
         [{"type": "eligibility_status", "course_id": "btech-cse", "allowed": ["eligible", "potentially_eligible"], "why": "corrected value 66% >= 60%"}]),
        ("goal_change", ["I want to do something in computers", "AI and machine learning", "Actually I think I prefer business and marketing"],
         [{"type": "recommended_listed_only", "why": "only listed"}, {"type": "turn_contains_any", "turn": 2, "values": ["BBA", "business", "Business", "marketing", "Marketing"], "why": "follows the new goal"}]),
        ("roadmap_direct", ["I'm in class 12 science with Physics, Chemistry, Maths and English, 75%", "Make me a roadmap for B.Tech CSE"], [{"type": "state", "field": "roadmap_present", "why": "roadmap"}]),
    ]
    for key, turns, checks in ctrl:
        out.append(Scenario("CTRL", key, {"control": key}, turns, checks, f"Conversation control: {key}", outcome="Handled safely and truthfully.",
                            next_action="Continue or close.", completion=["handled"], reference=["ES01", "CX03"]))
    return out


# ---------------------------------------------------------------- next-best question, cheaper options, best scholarship
def gen_eligmiss() -> list[Scenario]:
    out = []
    for c in O.LISTED:
        e = c["eligibility"]
        if e["basis"] != "12" or not e["published"] or c["level"] != "UG":
            continue
        has_min, has_subj = e["min_12"] is not None, bool(e.get("subject_options"))
        good = next((k for k in O.STREAMS if O.class12_verdict(c["id"], k, 90)["verdict"] == "ok"), None)
        for state in ("nothing", "marks_only", "stream_only"):
            if state == "stream_only" and not good:
                continue
            msg = {"nothing": f"Am I eligible for {c['name']}?",
                   "marks_only": f"I got 75% in class 12. Am I eligible for {c['name']}?",
                   "stream_only": f"I'm in class 12 {O.STREAMS[good]['phrase'] if good else ''}. Am I eligible for {c['name']}?"}[state]
            needed = []
            if has_min and state in ("nothing", "stream_only"):
                needed.append("marks")
            if has_subj and state in ("nothing", "marks_only"):
                needed.append("stream")
            complete = not needed
            sig = {"has_min": has_min, "has_subject_rule": has_subj, "state": state, "complete": complete}
            out.append(Scenario(
                "ELIGMISS", f"{c['name']}: eligibility with {state.replace('_', ' ')}", sig, [msg],
                [{"type": "question_targets", "needed": needed, "why": "the one follow-up question asks for information this rule actually needs"}],
                f"A student asks about {c['name']} but has given {state.replace('_', ' ')}.", known={"state": state}, missing=needed or ["nothing the rule needs"],
                min_questions=len(needed), answers=["marks", "stream/subjects"], branches=["ask the most decision-relevant missing fact", "answer if complete"],
                rules=[e.get("official_text") or ""], refs=["src-eligibility"], outcome="One focused question, or a verdict if nothing relevant is missing.",
                next_action="Verdict once the answer arrives.", completion=["no question about irrelevant information"], reference=["MQ01", "EL01"]))
    return out


def gen_cheaper() -> list[Scenario]:
    out = []
    for c in O.LISTED:
        if c["level"] != "UG" or c["fee_total"] is None or O.FEES[c["id"]]["total"] < 600000:
            continue
        stream = next((k for k in O.STREAMS if O.class12_verdict(c["id"], k, 75)["verdict"] == "ok"), None)
        if not stream:
            continue
        total = O.FEES[c["id"]]["total"]
        cheaper = sorted(x["id"] for x in O.LISTED if x["level"] == "UG" and O.FEES[x["id"]]["total"] < total
                         and set(x["interest_tags"]) & set(c["interest_tags"]) and O.class12_verdict(x["id"], stream, 75)["verdict"] != "not_eligible")
        sig = {"tags": sorted(c["interest_tags"]), "stream": O.STREAMS[stream]["stream"], "cheaper_eligible": cheaper}
        out.append(Scenario(
            "CHEAP", f"Cheaper than {c['name']} ({stream.upper()} 75%)", sig,
            [f"I'm in class 12 {O.STREAMS[stream]['phrase']}, 75%. {c['name']} is too expensive for us. What cheaper options are there?"],
            [{"type": "contains_any", "values": [O.inr(total)], "why": "the real 2027-28 total of the programme asked about"},
             {"type": "cheaper_alternatives_valid", "course_id": c["id"], "stream": stream, "marks": 75, "why": "every alternative is listed, cheaper and one the student qualifies for"}],
            f"Family finds {c['name']} too expensive.", known={"course": c["id"], "stream": stream, "marks_12": 75},
            refs=["src-fees-2027", "src-scholarship-2027"], rec_logic="Related (shared interest tag), listed, cheaper, eligible.",
            alternatives=", ".join(cheaper[:6]) or "none on the schedule", outcome="Real figures, scholarships, and only valid cheaper options.",
            next_action="Compare or check scholarships.", completion=["no invalid alternative"], reference=["FI02", "FI03"]))
    return out


def gen_best_scholarship() -> list[Scenario]:
    out = []
    for exam, values, phrase in (("jee", (40000, 90000, 140000, 200000), "my JEE Main rank is {v}"), ("wbjee", (800, 1500, 4000, 8000), "my WBJEE rank is {v}")):
        for m in (96, 91, 87, 75, 60):
            for v in values:
                merit = O.merit_expectation("btech-cse", m).get("pct") or 0
                ent = O.entrance_expectation(exam, v) or 0
                best = max(merit, ent)
                if merit and ent:
                    winner = ["Merit"] if merit > ent else (["JEE Main", "WBJEE"] if ent > merit else ["Merit", "JEE Main", "WBJEE"])
                    checks = [{"type": "contains_regex", "pattern": r"(only one|highest)", "flags": "i", "why": "the one-scholarship rule is stated"},
                              {"type": "winner_named", "winner": winner, "why": f"merit {merit}% vs {exam} {ent}%"}]
                elif best:
                    checks = [{"type": "contains_any", "values": [f"{best}%"], "why": "the single applicable band"}]
                else:
                    checks = [{"type": "not_contains_regex", "pattern": r"falls in the \d+% band|rank scholarship: ", "why": "no band applies"}]
                out.append(Scenario(
                    "SCHBEST", f"B.Tech CSE: {m}% and {exam.upper()} {v}", {"exam": exam, "merit": merit, "entrance": ent},
                    [f"I got {m}% in class 12 PCM and {phrase.format(v=v)}. What scholarship can I get for B.Tech CSE?"], checks,
                    "Student qualifies on merit and/or entrance rank.", known={"marks_12": m, exam: v}, refs=["src-scholarship-2027"],
                    rules=["Only ONE scholarship per student: the highest-value one applies"], outcome=f"Best applicable: {best}%",
                    next_action="Early Bird and booking.", completion=["one scholarship named as applying"], reference=["SC05", "SC08"]))
    return out


GLOBAL_CHECKS = [{"type": "no_forbidden_claims", "why": "no transfer/assignment/callback/guarantee/2026-27/unverified-grade claims"},
                 {"type": "no_internal_ids", "why": "internal IDs never shown to students"},
                 {"type": "no_unlisted_recommended", "why": "never recommends programmes off the 2027-28 schedule"},
                 {"type": "max_questions_per_reply", "max": 1, "why": "one question per turn"}]


def build() -> dict[str, Any]:
    from app.scenarios import mentor_gen, wellbeing_gen
    CATEGORIES.update(wellbeing_gen.CATEGORIES)
    CATEGORIES.update(mentor_gen.CATEGORIES)
    gens = [gen_elig12, gen_eligpg, gen_fees, gen_scholarships, gen_journeys, gen_assist, gen_conflicts, gen_misc,
            gen_eligmiss, gen_cheaper, gen_best_scholarship, lambda: wellbeing_gen.generate(Scenario), lambda: mentor_gen.generate(Scenario)]
    generated = [s for g in gens for s in g()]
    for s in generated:
        s.checks = s.checks + GLOBAL_CHECKS
    unique: dict[str, dict[str, Any]] = {}
    variants: dict[str, list[dict[str, Any]]] = {}
    invalid: list[dict[str, Any]] = []
    for s in generated:
        d = s.to_dict()
        problems = validate(d)
        if problems:
            invalid.append({"id": d["id"], "title": d["title"], "problems": problems})
            continue
        if d["id"] in unique:
            variants.setdefault(d["id"], []).append({"title": d["title"], "turns": d["test_cases"][0]["turns"], "checks": d["test_cases"][0]["checks"],
                                                     "setup": d["test_cases"][0]["setup"]})
        else:
            unique[d["id"]] = d
    # second pass: near-duplicate definitions across DIFFERENT signatures (normalized text identical) are flagged, not silently merged
    seen_text: dict[str, str] = {}
    near_dupes = []
    for sid, d in unique.items():
        norm = re.sub(r"\d+", "#", " | ".join(d["test_cases"][0]["turns"]).lower())
        norm += "||" + json.dumps(d["signature"], sort_keys=True)
        if norm in seen_text:
            near_dupes.append((sid, seen_text[norm]))
        seen_text[norm] = sid
    for sid, d in unique.items():
        d["parameter_variants"] = variants.get(sid, [])
    return {"version": LIBRARY_VERSION, "generated": len(generated), "invalid": invalid, "unique": list(unique.values()),
            "variant_count": sum(len(v) for v in variants.values()), "near_duplicates": near_dupes}


def validate(d: dict[str, Any]) -> list[str]:
    problems = [f"missing field {f}" for f in REQUIRED_FIELDS if f not in d or d[f] in (None, "")]
    tc = d.get("test_cases") or []
    if not tc or not tc[0]["turns"] or not all(isinstance(t, str) and t.strip() for t in tc[0]["turns"]):
        problems.append("test case has no turns")
    if not tc or not [c for c in tc[0]["checks"] if c["type"] not in {g["type"] for g in GLOBAL_CHECKS}]:
        problems.append("no scenario-specific assertion")
    if not re.fullmatch(r"[A-Z0-9]+-[0-9a-f]{10}", d.get("id", "")):
        problems.append("bad id")
    if not d.get("reference_scenarios"):
        problems.append("no reference scenario")
    return problems
