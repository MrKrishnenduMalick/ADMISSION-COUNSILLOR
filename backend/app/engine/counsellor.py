"""Tara, the single AI admission counsellor — decision engine.

Per message:  understand -> check context -> classify (multi-intent) -> find the underlying concern
-> pick decision tree(s) -> retrieve / calculate with tools -> answer -> ask ONE useful next question.
Escalation is evaluated only when a handler raises a *genuine* escalation signal.

This engine powers the text demo and the tests without any API key. In voice mode the Vapi LLM
follows the same trees through its prompt and calls the same tools (and can call analyze_message).
"""

from __future__ import annotations

import difflib
import re
from typing import Any, Callable

from app.engine import assistance, escalation, facts as F, goals, journey, questions
from app.engine import hostel as H
from app.engine import mentor as M
from app.engine import language as L
from app.engine.eligibility import STATUS_LABEL
from app.engine.finance import inr
from app.engine.intents import classify
from app.engine.memory import Session
from app.engine import wellbeing as W
from app.engine.parsing import extract_all, strip_background
from app.engine.recommend import extract_interests
from app.knowledge.catalog import COURSE_BY_ID, COURSES, LATERAL_ENTRY
from app.knowledge.kb import KNOWLEDGE, SCHOLARSHIP_POLICY, search_kb
from app.knowledge.sources import conflicts_for
from app.tools import registry as T

AGENT_NAME = "Tara"

INTENT_TO_TREE = {
    "course_discovery": "A_course_discovery", "course_recommendation": "B_course_recommendation", "eligibility": "C_eligibility",
    "subject_combination": "D_subject_combination", "marks_calculation": "E_marks", "gap_year": "F_gap_year",
    "lateral_entry": "G_lateral_entry", "migration": "G_transfer", "fees": "H_fees", "financial_concern": "I_financial_objection",
    "scholarships": "J_scholarships", "placement": "K_placement", "career": "L_career", "course_comparison": "M_course_comparison",
    "university_comparison": "N_university_comparison", "parent_concern": "O_parent", "student_confusion": "P_confusion",
    "not_interested": "Q_not_interested", "admission_process": "R_admission_process", "application_process": "R_admission_process",
    "existing_application": "S_application_status", "admission_status": "S_application_status", "documentation": "T_documents",
    "hostel": "U_hostel", "campus": "V_campus", "transportation": "W_transport", "complaint": "X_complaint", "other": "Z_unknown",
}


# ------------------------------------------------------------------------------ analysis
def _merge_facts(s: Session, f: dict[str, Any], speaker: str = "student", raw: str = "") -> None:
    p = s.profile
    if f.get("adamas_internal"):
        p.adamas_internal = True
    if f["name"] and not p.name:
        p.name = f["name"]
    if f["user_type"] and (p.user_type == "student" or f["user_type"] == "parent"):
        p.user_type = f["user_type"]
    if f["qualification"]:
        order = ["class12", "diploma", "graduate", "postgraduate"]
        if p.qualification is None or order.index(f["qualification"]) > order.index(p.qualification):
            p.qualification = f["qualification"]
    if f["ug_degree"]:
        p.ug_degree = f["ug_degree"]
    if f["stream"] and (p.stream is None or f["stream"] == "science"):
        p.stream = f["stream"]
    if f["subjects"]:
        p.subjects = sorted(set(p.subjects) | set(f["subjects"]))
    if f["missing_subjects"]:
        p.missing_subjects = sorted(set(p.missing_subjects) | set(f["missing_subjects"]))
        p.subjects = [x for x in p.subjects if x not in f["missing_subjects"]]
    for m in f["marks"]:
        if m.get("subject"):
            p.subject_marks[m["subject"]] = m["value"]
            continue
        pg_interest = any(COURSE_BY_ID[c]["level"] in ("PG", "PG Diploma") or c == "bed" for c in f["courses"] if c in COURSE_BY_ID)
        if m["level"] == "ug" or (m.get("deg_before") and pg_interest):
            F.record(s, "marks_ug", m["value"], speaker, raw)
            if m.get("deg_before") and not p.ug_degree:
                p.ug_degree = m["deg_before"]
            if p.qualification in (None, "class12"):
                p.qualification = "graduate"
        else:
            F.record(s, "marks_12", m["value"], speaker, raw)
    if f["cgpa"]:
        p.cgpa = f["cgpa"]
    if f["entrance"]:
        p.entrance.update(f["entrance"])
    if f["gap_years"]:
        p.gap_years = f["gap_years"]
    if f["budget"]:
        p.budget = f["budget"]
    if f["location"]:
        p.location = f["location"]
    if f["open_schooling"]:
        p.open_schooling = True
    if f["failed_subject"]:
        p.failed_subject = True
    if f["emotion"] != "neutral":
        pass  # emotional tone is used for this turn only; it is never written to the profile (privacy)
    new_interests = extract_interests(strip_background(f["norm"]))
    for x in new_interests:
        if x not in p.interests:
            p.interests.append(x)
    m = re.search(r"\b(?:want to (?:be|become|work as)|dream (?:is|job is) (?:to be )?|career as|become an?)\s+(?:an?\s+)?([a-z ]{3,30}?)(?=[,.!?]|$| and| but| so)", f["norm"])
    if m:
        p.career_goal = m.group(1).strip()
    for cid in f["courses"]:
        if cid not in p.course_interest:
            p.course_interest.append(cid)
    if f["courses"]:
        s.focus_course = f["courses"][0]
    if p.qualification is None and (p.stream or p.subjects or p.marks_12 or any(c["field"] == "marks_12" for c in s.conflicts)):
        p.qualification = "class12"
    # clarified interest focus (answer to the one disambiguation question, or stated directly)
    stated = strip_background(f["norm"])   # what the student wants, not what they studied
    dom = goals.detect_domain(stated) or (s.last_question_slot or "").removeprefix("interest_focus:") or None
    focus, tags = goals.detect_focus(stated, dom if dom in goals.DOMAINS else None)
    if focus and (s.last_question_slot or "").startswith("interest_focus") or (focus and not p.interest_focus and dom):
        p.interest_focus = focus
        for x in tags:
            if x not in p.interests:
                p.interests.append(x)
    prefs = detect_preferences(f["norm"])
    for who, ids in prefs.items():
        cur = p.preferences.setdefault(who, [])
        for i in ids:
            if i not in cur:
                cur.append(i)


PREF_GUARDIAN = r"\b(?:my )?(?:father|mother|dad|mom|mum|parents?|guardian|family)\b[^.?!]{0,30}?\b(?:wants?|insists?|says?|prefers?|thinks?|pushing|forcing|asking)\b([^.?!]*)"
PREF_STUDENT = r"\bi (?:want|like|prefer|love|wish)\b(?: to (?:do|study|take|join|pursue))?([^.?!]*?)(?=\bbut\b|[.?!]|$)"


def detect_preferences(norm: str) -> dict[str, list[str]]:
    """Separate what the student wants from what the guardian wants (never merged)."""
    from app.engine.parsing import extract_courses
    out: dict[str, list[str]] = {}
    g = re.search(PREF_GUARDIAN, norm)
    st = re.search(PREF_STUDENT, norm)
    if g:
        ids = [c for c in extract_courses(g.group(1)) if c != "btech" or True]
        if ids:
            out["guardian"] = ids
    if st:
        ids = extract_courses(st.group(1))
        if ids:
            out["student"] = ids
    return out


def analyse(s: Session, text: str, speaker: str | None = None) -> dict[str, Any]:
    n_facts = len(s.facts)
    f = extract_all(text)
    resolved_field = None
    # a bare number that settles an open contradiction ("62 is the final mark sheet")
    for c in F.open_conflicts(s):
        nums = [float(x) for x in re.findall(r"\b(\d{2}(?:\.\d+)?)\b", f["norm"])]
        vals = [v["value"] for v in c["values"]]
        hit = next((n for n in nums if n in vals), None)
        if hit is not None and (re.search(F.FINAL, f["norm"]) or len(f["norm"].split()) <= 4):
            F.record(s, c["field"], hit, speaker or ("guardian" if s.profile.user_type == "parent" else "student"), text + " final")
            resolved_field = c["field"]
            f["marks"] = [m for m in f["marks"] if m["value"] != hit]
    default = speaker or ("guardian" if (s.profile.user_type == "parent" or f["user_type"] == "parent") else "student")
    segs = F.speaker_segments(text, default)
    hypothetical = M.is_hypothetical(text, s)
    if hypothetical:
        pass   # a what-if is answered on a copy of the profile (engine/mentor.py); it never becomes a recorded fact
    elif len(segs) > 1:
        for sp, seg in segs:
            fs = extract_all(seg)
            _merge_facts(s, fs, sp, seg)
    else:
        _merge_facts(s, f, default, text)
    cls = classify(f["norm"], f)
    prev = [difflib.SequenceMatcher(None, f["norm"], extract_all(m)["norm"]).ratio() for m in s.user_messages()[:-1][-4:]]
    repeated = bool(prev) and max(prev) > 0.86 and len(f["norm"]) > 12
    missing = []
    p = s.profile
    if p.qualification is None:
        missing.append("qualification")
    if p.qualification == "class12" and not (p.stream or p.subjects):
        missing.append("stream_or_subjects")
    if p.marks_12 is None and p.qualification == "class12":
        missing.append("marks_12")
    if not p.interests and not p.course_interest:
        missing.append("interests")
    trees = [INTENT_TO_TREE[i] for i in cls["intents"] if i in INTENT_TO_TREE]
    fact_events = [{"event": "superseded" if x.get("supersedes") else x["status"], "field": x["field"], "value": x["value"], "speaker": x["speaker"]} for x in s.facts[n_facts:]]
    if resolved_field:
        cls["intents"] = [i for i in cls["intents"] if i not in ("documentation", "other")] or ["eligibility"]
    return {"_raw": text, "wellbeing": W.assess(text, s.profile.user_type),
            "fact_events": fact_events, "resolved_conflict": resolved_field, "intents": cls["intents"], "underlying": cls["underlying"], "facts": {k: v for k, v in f.items() if k != "norm" and v not in (None, [], {}, False, "neutral", "normal")},
            "repeated": repeated, "missing_information": missing, "trees": trees or ["Z_unknown"], "user_type": p.user_type,
            "emotion": f["emotion"], "urgency": f["urgency"], "_norm": f["norm"], "_facts": f, "hypothetical": hypothetical}


# ------------------------------------------------------------------------------ helpers
class Turn:
    def __init__(self, s: Session, a: dict[str, Any], agent: str = "primary"):
        self.s, self.a, self.agent = s, a, agent
        self.parts: list[str] = []
        self.questions: list[str] = []
        self.trees: list[str] = []
        self.escalate: dict[str, str] | None = None   # {issue, reason, summary, intro?} -> offer human assistance
        self.done: set[str] = set()
        self.executed: set[str] = set()
        self.slots: dict[str, str] = {}
        self.private = False   # set when the turn handled a personal wellbeing disclosure

    def say(self, text: str) -> None:
        if text and text not in self.parts:
            self.parts.append(text)

    def ask(self, q: str | None) -> None:
        if q and q not in self.questions:
            self.questions.append(q)

    def ask_slot(self, q: str, slot: str) -> None:
        """Ask a question that targets a known missing fact, so repeats can be detected and avoided."""
        if q and q not in self.questions:
            self.questions.append(q)
            self.slots[q] = slot


def subject(s: Session) -> str:
    return "your child" if s.profile.user_type == "parent" else "you"


def subj_poss(s: Session) -> str:
    return "your child's" if s.profile.user_type == "parent" else "your"


def course_name(cid: str | None) -> str:
    return COURSE_BY_ID[cid]["name"] if cid and cid in COURSE_BY_ID else "B.Tech"


def current_course(s: Session, a: dict[str, Any]) -> str | None:
    found = a["_facts"]["courses"]
    if found:
        return found[0]
    if s.focus_course:
        return s.focus_course
    return None


def focus_label(p: Any) -> str | None:
    if not p.interest_focus:
        return None
    return p.interest_focus.split(":")[1].replace("_", " ")


def ask_qualification(s: Session) -> str:
    who = "Is your child" if s.profile.user_type == "parent" else "Are you"
    return f"{who} in Class 12 (or finished it), or already a graduate?"


# ------------------------------------------------------------------------------ handlers
def once(fn: Callable[[Turn], None]) -> Callable[[Turn], None]:
    """A handler runs at most once per turn, even when reached from several intents or nested calls."""
    def wrapper(t: Turn) -> None:
        if fn.__name__ in t.executed:
            return
        t.executed.add(fn.__name__)
        fn(t)
    wrapper.__name__ = fn.__name__
    return wrapper


def acknowledge(t: Turn) -> None:
    """Reflect newly shared facts back briefly, so the student knows they were heard."""
    f, p = t.a["_facts"], t.s.profile
    bits = []
    if f["qualification"] == "class12" or f["stream"] or f["subjects"]:
        fs = set(f["subjects"])
        sub = ("PCMB" if {"physics", "chemistry", "mathematics", "biology"} <= fs else "PCM" if {"physics", "chemistry", "mathematics"} <= fs
               else "PCB" if {"physics", "chemistry", "biology"} <= fs else ", ".join(x.title() for x in f["subjects"][:4]) if fs else (f["stream"] or ""))
        bits.append("Class 12" + (f" ({sub})" if sub else ""))
    if any(m["level"] == "12" and not m.get("subject") for m in f["marks"]) and p.marks_12:
        bits.append(f"{p.marks_12:g}%")
    if f["qualification"] == "graduate":
        bits.append("graduate" + (f" ({p.ug_degree})" if p.ug_degree else "") + (f", {p.marks_ug:g}%" if p.marks_ug else ""))
    if bits:
        t.say("Got it — " + ", ".join(bits) + ".")

@once
def h_greeting(t: Turn) -> None:
    s = t.s
    t.say(L.tr(s, f"Hello! I'm {AGENT_NAME}, the AI admission counsellor for Adamas University in Kolkata. I can help with courses, eligibility, fees, scholarships, careers, hostel and the admission process.",
               f"नमस्ते! मैं {AGENT_NAME} हूँ, कोलकाता की Adamas University की AI admission counsellor। मैं courses, eligibility, फ़ीस, scholarship, career, hostel और admission process में मदद कर सकती हूँ।",
               f"Namaste! Main {AGENT_NAME} hoon, Kolkata ki Adamas University ki AI admission counsellor. Main courses, eligibility, fees, scholarship, career, hostel aur admission process mein madad kar sakti hoon."))
    t.ask(L.tr(s, "What would you like help with today — and are you a student or a parent?",
               "आज आप किस बारे में जानना चाहते हैं — और आप student हैं या parent?",
               "Aaj aap kis baare mein jaanna chahte hain — aur aap student hain ya parent?"))


@once
def h_closing(t: Turn) -> None:
    s = t.s
    T.run(s, "save_call_summary", {})
    s.status = "completed"
    nxt = []
    if s.recommended_courses:
        nxt.append("shortlist from: " + ", ".join(course_name(c) for c in s.recommended_courses[:3]))
    nxt.append("apply at admissions.adamasuniversity.ac.in or call 1800 419 7423")
    t.say(f"Thank you{', ' + s.profile.name if s.profile.name else ''}! Next steps: " + "; ".join(nxt) + ". I've saved a summary of our conversation. All the best!")
    t.trees.append("closing")


@once
def h_university_info(t: Turn) -> None:
    n = t.a["_norm"]
    t.trees.append("university_information")
    if re.search(r"naac|ugc|aicte|accredit|recogni|approv|ranking|nirf|valid|fake|genuine", n):
        appr = next(x for x in KNOWLEDGE if x["id"] == "uni-approvals")
        act = next(x for x in KNOWLEDGE if x["id"] == "uni-act")
        t.say(act["information"] + " " + appr["information"])
        t.say("The site links NIRF 2026 and 2023 pages but doesn't state a rank, so I won't quote one.")
    else:
        facts = [x for x in KNOWLEDGE if x["id"] in ("uni-act", "uni-campus", "uni-schools", "uni-intl")]
        t.say("Here's what the university's official site confirms: " + " ".join(x["information"] for x in facts))
    t.ask("Is there a particular programme or concern you'd like me to look at?")

@once
def h_discovery(t: Turn) -> None:
    """Minimum questions -> clear goal -> suitable programmes (Parts 4-5)."""
    s, p = t.s, t.s.profile
    explicit = {"course_recommendation", "student_confusion"} & set(t.a["intents"])
    if not explicit and (("h_eligibility" in t.executed and current_course(s, t.a)) or {"h_uni_compare", "h_lateral", "h_migration", "h_exception", "h_complaint", "h_family_conflict", "h_not_offered"} & t.executed):
        return
    t.trees.append("A_course_discovery" if "course_discovery" in t.a["intents"] else "B_course_recommendation")
    if "student_confusion" in t.a["intents"]:
        t.trees.append("P_confusion")
        t.say("That's completely normal — most students aren't sure at this stage, and we can narrow it down together without any pressure.")
    if re.search(r"\b(what|which) (courses|programmes|programs) (do you|does adamas|are) (offer|available|there)|\b(list of|all) (courses|programmes|programs)\b", t.a["_norm"]):
        listed = [c for c in COURSES if c["offering_status"] == "listed_2027"]
        ug = sum(1 for c in listed if c["level"] == "UG")
        t.say(f"Adamas lists {len(listed)} programmes on its 2027 fee schedule — {ug} undergraduate and {len(listed) - ug} postgraduate or diploma — across ten schools: "
              "engineering and technology, business, law, health and medical sciences, life sciences and biotechnology, basic and applied sciences, liberal arts, media, education and smart agriculture.")
    asked_focus = (s.last_question_slot or "").startswith("interest_focus")
    dom = None if asked_focus else goals.needs_clarification(t.a["_norm"], p.interests, p.interest_focus, t.a["_facts"]["courses"])
    background_known = bool(p.qualification and (p.stream or p.subjects or p.qualification != "class12") and (p.marks_12 or p.marks_ug))
    if dom and not background_known:
        t.trees.append("goal_clarification")
        t.ask_slot(goals.DOMAINS[dom]["question"], f"interest_focus:{dom}")
        return
    if not p.interests and not p.course_interest:
        if not t.parts:
            acknowledge(t)   # they shared their background: show it was heard before asking the one missing thing
        if re.search(r"don'?t know|no idea|not sure|confused", t.a["_norm"]):
            t.ask_slot("Let's try it another way: which school subjects do you actually enjoy, and which do you dislike? Even hobbies help — coding, drawing, debating, biology, business, helping people.", "interests")
        else:
            t.ask_slot(f"What kind of work interests {subject(s)} — technology, business, healthcare, science, law, media and design, or teaching?", "interests")
        return
    preliminary = p.qualification is None or (p.qualification == "class12" and not (p.stream or p.subjects))
    res = T.run(s, "recommend_courses", {"listed_only": True})
    recs = res.get("recommendations", [])
    if not recs:
        t.say("I couldn't find a programme on Adamas's 2027 list that matches those interests and fits the published eligibility.")
        recs = T.run(s, "recommend_courses", {"interests": [], "listed_only": True}).get("recommendations", [])[:3]
        if recs:
            t.say("These are the closest options you could consider:")
    else:
        if preliminary:
            t.say("Here's a preliminary shortlist — I'll firm it up once I know your background:")
        else:
            lead = f"Based on {subj_poss(s)} background" + (f" ({p.stream}" + (f", {p.marks_12:g}%" if p.marks_12 else "") + ")" if p.stream else "") + \
                   (f" and interest in {focus_label(p) or ', '.join(p.interests[-2:])}" if p.interests else "") + ", these fit best:"
            t.say(lead)
    lines = []
    for i, r in enumerate(recs[:3], 1):
        fee = f"{inr(r['fee_total'])} in total on the 2027 fee schedule" if r["fee_total"] else "fee not published"
        lines.append(f"{i}. {r['name']} — {r['duration_years']:g} years, {fee}. Why: {r['why']}.")
    if lines:
        t.say("\n".join(lines))
        if p.qualification == "diploma" and any(r["course_id"].startswith("btech") for r in recs[:3]):
            t.say("With your diploma, you may be able to join B.Tech directly in the 2nd year through lateral entry: the official rule asks for "
                  "50% (or CGPA 5.0) in a diploma in a relevant branch, selection is on merit, and lateral seats are limited to 10% of the intake.")
        t.done.add("recommendation")
        if dom:
            t.trees.append("goal_clarification")
            t.ask_slot(goals.DOMAINS[dom]["question"].replace(" Which sounds", " To narrow it down, which sounds"), f"interest_focus:{dom}")
        elif p.qualification is None:
            t.ask_slot(ask_qualification(s), "qualification")
        elif p.qualification == "class12" and not (p.stream or p.subjects):
            t.ask_slot(f"Which subjects did {subject(s)} take in Class 12 — science (PCM or PCB), commerce, or arts?", "stream")
        elif p.marks_12 is None and p.qualification == "class12":
            t.ask_slot(f"What percentage did {subject(s)} get (or expect) in Class 12? Then I can confirm eligibility and scholarships.", "marks_12")
        else:
            t.ask("Which of these sounds closest to what you want? I can compare two, check fees and scholarships, or map out the career path.")

@once
def h_eligibility(t: Turn) -> None:
    s, p = t.s, t.s.profile
    if "h_lateral" in t.executed or "h_migration" in t.executed:
        return
    t.trees.append("C_eligibility")
    blocking = [c for c in F.open_conflicts(s) if c["field"] in ("marks_12", "marks_ug", "qualification", "stream")]
    if blocking:
        slot = f"conflict:{blocking[0]['field']}"
        t.ask_slot(F.conflict_question(blocking[0], repeat=s.last_question_slot == slot), slot)
        t.trees.append("contradiction")
        return
    if "subject_combination" in t.a["intents"]:
        t.trees.append("D_subject_combination")
    cid = current_course(s, t.a)
    if cid is None:
        if p.qualification and (p.marks_12 or p.marks_ug):
            acknowledge(t)
            if p.interests and "eligibility" in t.a["intents"]:
                t.say("You didn't name a programme, so here are the options that fit your profile and interests.")
            h_discovery(t)
        else:
            t.ask("Which programme would you like me to check — and what are your Class 12 marks and subjects?")
        return
    res = T.run(s, "check_eligibility", {"course": cid if cid != "btech" else "btech"})
    results = res.get("results") or [res]
    for r in results:
        if not r.get("course_name"):
            continue
        out = [f"{r['course_name']}: {r['status_label']}."]
        if r.get("satisfied"):
            out.append("✓ " + "; ✓ ".join(r["satisfied"]) + ".")
        if r.get("missing"):
            out.append("✗ " + "; ✗ ".join(r["missing"]) + ".")
        if r.get("conditions"):
            out.append("Still needed: " + "; ".join(r["conditions"]) + ".")
        for n in r.get("notes", []):
            out.append(n)
        if r.get("official_text"):
            out.append(f"(Official rule: {r['official_text']}.)")
        t.say(" ".join(out))
        if r.get("needs"):
            t.ask(f"Could you tell me {r['needs'][0]}?")
        if r.get("alternatives"):
            t.say("Good news — you still have options. Programmes in a similar area you can consider: " +
                  "; ".join(f"{x['name']} ({STATUS_LABEL[x['status']].lower()})" for x in r["alternatives"]) + ".")
            t.ask("Would you like details on any of these?")
    if res.get("note"):
        t.say(res["note"])
    t.done.add("eligibility")


@once
def h_marks(t: Turn) -> None:
    s = t.s
    t.trees.append("E_marks")
    for m in t.a["_facts"]["marks"]:
        if "obtained" in m:
            r = T.run(s, "calculate_percentage", {"obtained": m["obtained"], "total": m["total"], "level": m["level"]})
            if r.get("ok"):
                t.say(f"{m['obtained']:g} out of {m['total']:g} is {r['percentage']:g}% ({r['working']}).")
    if current_course(s, t.a):
        h_eligibility(t)
    else:
        t.ask("Which programme should I compare that against?")


@once
def h_gap(t: Turn) -> None:
    s, p = t.s, t.s.profile
    t.trees.append("F_gap_year")
    g = p.gap_years or 1
    t.say(f"About the {g:g}-year gap: the official eligibility table doesn't list a study gap as a disqualifying criterion — eligibility depends on {subj_poss(s)} qualifying exam, subjects and marks. "
          "Universities commonly ask for a short gap affidavit explaining the gap, so keep one ready (please confirm the exact format with admissions).")
    if re.search(r"drop(ped)? ?out|didn'?t (complete|finish)|incomplete", t.a["_norm"]):
        t.say("One important point: the qualification itself must be completed. If Class 12 wasn't finished, the first step is to complete it (a board exam or NIOS — though note B.Pharm doesn't accept open schooling).")
    if current_course(s, t.a) and "eligibility" not in t.a["intents"]:
        h_eligibility(t)
    elif not current_course(s, t.a):
        t.ask("Which programme are you considering? I'll check the rest of the criteria for you.")


@once
def h_lateral(t: Turn) -> None:
    s = t.s
    t.trees.append("G_lateral_entry")
    r = T.run(s, "check_lateral_entry", {})
    t.say("Yes — Adamas has an official lateral-entry route into the 2nd year of B.Tech. The rules: " + " ".join(LATERAL_ENTRY["btech"][:4]))
    if r.get("status") == "more_information_required":
        t.ask("Could you tell me " + r["needs"][0] + (" and your branch?" if "branch" not in r["needs"][0] else "?"))
    else:
        t.say(f"Your route: {r.get('route')}. {r.get('detail', '')} Conditions: {', '.join(r.get('conditions', []))}.")
        t.ask("Which B.Tech branch matches your diploma? I can give you its fees and scholarship position.")


@once
def h_migration(t: Turn) -> None:
    s = t.s
    t.trees.append("G_transfer")
    issue = "migration_credit_decision"
    decision_q = re.search(r"\b(how many credits|which (year|semester)|will (my )?credits|will (you|they) accept|guarantee|confirm (my|the) (credits|transfer)|decide)\b", t.a["_norm"])
    if s.unresolved.get(issue, 0) >= 1 and decision_q:
        s.unresolved[issue] += 1
        t.escalate = {"issue": issue, "reason": "official_authority_required",
                      "summary": "Needs an official decision on migration and credit equivalence from another university.",
                      "intro": "Which semester you'd join and which credits carry over is decided by the university's Equivalence Committee, not by me."}
        return
    s.unresolved[issue] = s.unresolved.get(issue, 0) + 1
    t.say("Transferring from another university is possible under the official migration regulation: " + " ".join(LATERAL_ENTRY["migration"]) +
          " So the general rule is clear, but exactly which semester you'd join and which credits carry over is decided case by case by that committee.")
    t.say("To prepare: keep your mark sheets for every semester, the syllabus of your current programme, and a migration certificate/NOC from your current university.")
    t.ask("Which programme and semester are you in now, and at which university? I'll check whether its entry eligibility matches the Adamas programme.")


@once
def h_fees(t: Turn) -> None:
    s, p = t.s, t.s.profile
    if {"h_complaint", "h_financial"} & t.executed:
        return
    t.trees.append("H_fees")
    unpublished = [(r"\b(application|registration|form) (fee|fees|charge|cost)\b|\bfee for (the )?(application|form)\b", "adm-application-fee", "the application fee"),
                   (r"\b(bus|transport|conveyance)\b[^.?]{0,25}\b(fee|fees|cost|charge)|\b(fee|fees|cost)\b[^.?]{0,20}\b(bus|transport)\b", "transport", "transport fees")]
    for rx, kid, label in unpublished:
        if re.search(rx, t.a["_norm"]):
            from app.knowledge.kb import KB_BY_ID
            key = "unknown:" + kid
            s.unresolved[key] = s.unresolved.get(key, 0) + 1
            t.say(f"I don't have a verified figure for {label}: {KB_BY_ID[kid]['information'][0].lower() + KB_BY_ID[kid]['information'][1:]} "
                  "I won't guess an amount. The admissions office can confirm it on 1800 419 7423.")
            if s.unresolved[key] >= 2:
                t.escalate = {"issue": "unverified_information", "reason": "unverified_information", "summary": f"Asked twice about {label}, which is not published.",
                              "intro": "I can record your question for the Adamas admission team so they can confirm it."}
            else:
                t.ask("Is there a programme whose tuition fee I can break down for you instead?")
            t.done.add("fees")
            return
    if re.search(r"\bbook(ing)?\b[^.?]{0,25}\b(amount|fee|money|charge|deposit)|\b(seat|advance) booking|\bbook (a|my) seat", t.a["_norm"]):
        from app.knowledge.kb import KB_BY_ID
        t.say(KB_BY_ID["adm-booking-2027"]["information"] + " (Scholarship Policy 2027-28.)")
        t.ask_slot("Would you like the full fee for a particular programme as well?", "course")
        t.done.add("fees")
        return
    cid = current_course(s, t.a) or s.top_recommendation()
    if cid == "btech":
        fam = sorted({(COURSE_BY_ID[c]["fee_total"], COURSE_BY_ID[c]["name"]) for c in ("btech-civil", "btech-mech", "btech-ee", "btech-ece", "btech-cse")})
        t.say("B.Tech fees depend on the branch. Totals on the official 2027 schedule: " + "; ".join(f"{n} {inr(v)}" for v, n in fam) +
              ". CSE specialisations (AI & ML, Data Science, Cyber Security, Cloud, Robotics & AI, Business Systems) are the same as core CSE; the SAP specialisation is higher.")
        t.ask_slot("Which branch should I break down, with the scholarship you'd likely get?", "course")
        t.done.add("fees")
        return
    if cid is None and re.search(r"hostel|mess|accommodation|room", t.a["_norm"]):
        return  # a hostel-fee question: h_hostel answers it
    if cid is None:
        listed = [c for c in COURSES if c["fee_total"] and c["level"] == "UG" and c["offering_status"] == "listed_2027"]
        lo, hi = min(listed, key=lambda c: c["fee_total"]), max(listed, key=lambda c: c["fee_total"])
        t.say(f"Fees depend on the programme. On the official 2027 schedule, undergraduate programme totals range from {inr(lo['fee_total'])} ({lo['name']}) to {inr(hi['fee_total'])} ({hi['name']}).")
        t.ask_slot("Which programme should I break down for you?", "course")
        return
    f = T.run(s, "get_fee_details", {"course": cid})
    if not f.get("published"):
        t.say(f.get("message", "That fee isn't published."))
        return
    t.say(f"{f['course']}: 1st semester {f['display']['first_semester']}, whole programme {f['display']['total']} — about {f['display']['average_per_year']} a year on average.")
    if (p.marks_12 or p.marks_ug or p.entrance) and "scholarships" not in t.a["intents"]:
        sch = T.run(s, "get_scholarship_information", {"course": cid})
        if sch.get("best"):
            b = sch["best"]
            t.say(f"With {subj_poss(s)} profile, the best scholarship I can see is the {b['name']}: {b['detail']}. Only one scholarship applies, and it isn't guaranteed.")
    t.say(f["caveat"])
    if re.search(r"hostel|stay|accommodation", t.a["_norm"]):
        h_hostel(t)
    t.done.add("fees")
    if not (p.marks_12 or p.marks_ug):
        t.ask_slot(f"If you share {subj_poss(s)} marks, I'll check which scholarship could reduce this.", "marks_12" if p.qualification != "graduate" else "marks_ug")

@once
def h_financial(t: Turn) -> None:
    s, p = t.s, t.s.profile
    if "h_uni_compare" in t.executed or "h_complaint" in t.executed:
        return
    t.trees.append("I_financial_objection")
    if "financial" not in s.objections:
        s.objections.append("financial")
    und = t.a["underlying"]
    if "affordability" not in p.concerns and ("affordability" in und or re.search(r"afford|expensive|costly|high|cannot pay|can'?t pay", t.a["_norm"])):
        p.concerns.append("affordability")
    if "return_on_investment" in und and "return_on_investment" not in p.concerns:
        p.concerns.append("return_on_investment")
    if "parental_approval" in und:
        t.say("It makes sense that your parents are weighing the cost carefully — it's a big decision for a family.")
    else:
        t.say("That's a completely fair concern, and it's worth getting the real numbers before deciding.")
    cid = current_course(s, t.a) or s.top_recommendation()
    if cid == "btech":
        cid = "btech-cse"
    if "return_on_investment" in und and "affordability" not in und:
        t.say("Whether it's worth it comes down to the total cost after any scholarship, realistic career outcomes for that programme, and whether it fits what you want to do. "
              "The university's placement records don't give salaries or placement percentages, so I won't quote marketing numbers.")
    if cid:
        f = T.run(s, "get_fee_details", {"course": cid})
        if f.get("published"):
            t.say(f"For {f['course']} the official 2027-28 figures are {f['display']['first_semester']} for the 1st semester and {f['display']['total']} in total.")
            sch = T.run(s, "get_scholarship_information", {"course": cid})
            if sch.get("best"):
                t.say(f"You appear to qualify for: {sch['best']['name']} — {sch['best']['detail']}.")
            alts = f.get("cheaper_related_options") or []
            if alts:
                t.say("Related programmes that cost less: " + "; ".join(a["display"] for a in alts[:2]) + ".")
    eb = SCHOLARSHIP_POLICY["early_bird"]
    t.say(f"Other routes in the 2027-28 policy: an Early Bird award for admissions {eb['window']} (limited to {eb['cap']}), Merit-cum-Means full or half free studentship (60%+ marks and a family-income limit), "
          "and AUAT, JEE Main and WBJEE rank scholarships. The admissions page also mentions the West Bengal Student Credit Card Scheme, and bank education loans are a common option.")
    if cid is None:
        t.ask_slot("Which programme are you weighing up? I'll show its exact cost, the scholarship you'd likely get, and a lower-cost alternative if there is one.", "course")
    elif not und or und == ["parental_approval"]:
        t.ask("Is the main worry the total cost, the first payment, hostel costs, or whether the course will pay off?")
    elif not (p.marks_12 or p.marks_ug):
        t.ask_slot(f"What are {subj_poss(s)} marks? That decides the merit scholarship band.", "marks_12")
    else:
        t.ask("Would you like me to compare it with a lower-fee option, or map out the full roadmap including costs?")

@once
def h_scholarship(t: Turn) -> None:
    s, p = t.s, t.s.profile
    t.trees.append("J_scholarships")
    cid = current_course(s, t.a) or s.top_recommendation()
    if cid == "btech":
        cid = "btech-cse"
    r = T.run(s, "get_scholarship_information", {"course": cid} if cid else {})
    if r.get("message") and not r.get("options"):
        t.say(r["message"])
    if r.get("options"):
        t.say("Under the official Scholarship Policy 2027-28" + (f" for {r['course']}" if r.get("course") else "") + ", " + subject(s) + " appear to qualify for:")
        t.say("\n".join(f"• {o['name']}: {o['detail']}" for o in r["options"]))
        if len(r["options"]) > 1 and r.get("best"):
            t.say(f"Only one scholarship can be held, so the highest — {r['best']['name']} — would apply.")
    elif not r.get("message"):
        sp = SCHOLARSHIP_POLICY
        ug = ", ".join(f"{a}%+ gets {b}%" for a, b in sp["merit_ug"])
        t.say(f"Here's how the 2027-28 merit scholarship works for undergraduate programmes, as a share of the 1st-semester fee: {ug}. "
              f"Two-year PG: 80%+ gets 50%, 70%+ gets 25%. There are also AUAT, JEE Main, WBJEE, CAT, CLAT, sibling, alumni, defence and sports scholarships, plus Merit-cum-Means.")
    eb = r.get("early_bird")
    if eb:
        t.say(f"{eb['name']}: {eb['detail']}")
    for c in r.get("conflicts", []):
        t.say(c)
    t.say(r["guarantee"])
    if r.get("needs"):
        t.ask_slot(f"Could you share {r['needs'][0]}" + ("" if cid else " and the programme you're interested in") + "?", "marks_12" if "qualifying" in r["needs"][0] else "marks_ug")
    elif not cid:
        t.ask_slot("Which programme are you considering? I'll calculate the amount against its fee.", "course")

@once
def h_placement(t: Turn) -> None:
    s = t.s
    t.trees.append("K_placement")
    cid = current_course(s, t.a)
    if cid == "btech":
        cid = "btech-cse"
    rec = next(x for x in KNOWLEDGE if x["id"] == "placement-records")
    t.say("I'll be straight with you: no university can guarantee a job or a salary. " + rec["information"] +
          " Because those records don't show salaries, programmes or a placement percentage, I won't quote any package or percentage.")
    t.say("If you're comparing, ask admissions for a programme-wise report that shows how many students were eligible, how many were placed, and the median salary — not just the highest.")
    if cid and cid in COURSE_BY_ID:
        c = COURSE_BY_ID[cid]
        t.say(f"What I can tell you is where {c['name']} typically leads: {', '.join(c['career_paths'][:3])} — general career guidance, not a promise. Internships, projects and skills matter a lot.")
        t.ask("Would you like the skills-and-projects roadmap that improves those chances?")
    else:
        t.ask_slot("Which programme are you asking about? I'll walk you through the career paths it realistically opens up.", "course")

@once
def h_career(t: Turn) -> None:
    s, p = t.s, t.s.profile
    t.trees.append("L_career")
    cid = current_course(s, t.a) or (s.top_recommendation() if s.recommended_courses and "career" in t.a["intents"] and not t.a["_facts"]["courses"] else None)
    if cid == "btech":
        cid = "btech-cse"
    if cid and cid in COURSE_BY_ID:
        r = T.run(s, "get_career_pathway", {"course": cid})
        t.say(f"Here's how {r['course']} can connect to a career — general guidance for the discipline, not Adamas's official curriculum or a job promise:")
        t.say(f"You'd typically study {', '.join(r['typical_subjects'][:3])}; the skills that matter most are {', '.join(r['skills'][:3])}; "
              f"good projects include {r['projects'][0]}; and practical experience could be {r['practical_experience'][0]}.")
        t.say(f"Career directions: {', '.join(r['career_directions'][:3])}. Higher study: {r['higher_studies'][0]}.")
        if re.search(r"business|startup|entrepreneur|own company", t.a["_norm"]):
            t.say(f"For a business route: {r['entrepreneurship'][0]} A degree builds knowledge, but it can't validate a business idea on its own — start with small, low-cost experiments.")
        if p.career_goal:
            t.say(f"For your goal of becoming a {p.career_goal}, build a portfolio of relevant projects and internships from the second year.")
        t.done.add("pathway")
        t.ask("Would you like me to turn this into a step-by-step roadmap, including fees and scholarships?")
    else:
        h_discovery(t)

@once
def h_compare(t: Turn) -> None:
    s = t.s
    t.trees.append("M_course_comparison")
    ids = [c for c in t.a["_facts"]["courses"] if c in COURSE_BY_ID][:3]
    if len(ids) < 2:
        ids = list(dict.fromkeys(ids + s.recommended_courses))[:2]
    if len(ids) < 2:
        t.ask("Which two programmes would you like me to compare?")
        return
    r = T.run(s, "compare_courses", {"courses": ids})
    if s.channel == "voice":     # spoken: one short sentence per programme so both fit in a turn
        for row in r.get("courses", []):
            fee = f"{inr(row['fee_total'])} in total" if row["fee_total"] else "fee not published"
            t.say(f"{row['name']}: {row['duration_years']:g} years, {fee}; your status: {row['your_status']}; leads to {', '.join(row['career_paths'][:2])}.")
        t.say(r.get("note", ""))
        t.ask("What matters most to you — career direction, total cost, or how technical the work is?")
        return
    for row in r.get("courses", []):
        fee = f"{inr(row['fee_total'])} total (~{inr(row['fee_per_year_avg'])}/yr)" if row["fee_total"] else "fee not published"
        ent = f"; entrance: {'/'.join(row['entrance'])}" if row["entrance"] else ""
        t.say(f"• {row['name']}: {row['duration_years']:g} years, {fee}; eligibility: {row['eligibility']}{ent}; your status: {row['your_status']}; focus: {row['focus']}; leads to {', '.join(row['career_paths'][:3])}.")
    t.say(r.get("note", ""))
    t.ask("What matters most to you — career direction, total cost, or how technical/creative the work is? Tell me and I'll say which fits you better.")


@once
def h_uni_compare(t: Turn) -> None:
    s = t.s
    t.trees.append("N_university_comparison")
    t.say("I'll keep this fair: I only have verified information about Adamas, not about other universities, so I won't make claims about them.")
    t.say("What Adamas's official pages confirm: a 120-acre campus with ten schools; UGC recognition and the 'NAAC A' accreditation stated on its approvals page; "
          "programme-wise fees on the 2027 schedule; a published 2027-28 scholarship policy; separate boys' and girls' hostels with wardens and Wi-Fi; a 24x7 women's helpline and an anti-ragging committee.")
    t.say("A fair comparison looks at: total cost after scholarship for the same programme, each university's programme-wise placement evidence (eligible, placed, median salary), approvals, entrance requirements, and hostel or commute.")
    if "cheaper" in t.a["_norm"] or "financial_concern" in t.a["intents"]:
        t.say("If the other offer is cheaper, compare net cost after scholarships — tell me your marks and the programme and I'll work out the Adamas figure.")
    t.ask("Which programme are you comparing, and what matters most to you in the decision?")

@once
def h_parent(t: Turn) -> None:
    s = t.s
    t.trees.append("O_parent")
    n = t.a["_norm"]
    if re.search(r"safe|security|ragging|daughter|girl", n):
        h_safety(t)
    if not t.parts:
        t.say("Thank you for reaching out — I'm happy to help you think this through for your child.")
    if s.profile.qualification is None:
        t.ask("To guide you well: is your child in Class 12 now, and which subjects and course are they considering?")


@once
def h_safety(t: Turn) -> None:
    t.trees.append("safety")
    item = next(x for x in KNOWLEDGE if x["id"] == "campus-safety")
    t.say("On safety, here's what the official site lists: " + item["information"].split(": ", 1)[1] + " I can't promise that no risk exists, but these are the published support channels.")

@once
def h_not_interested(t: Turn) -> None:
    s = t.s
    t.trees.append("Q_not_interested")
    t.say("Thank you for being honest about that — it matters. There's no point choosing a course you don't want, and I'm not here to push you into one.")
    if re.search(r"parent|forcing|force", t.a["_norm"]):
        t.say("When parents and students see things differently, it often helps to find a programme that connects what you actually enjoy with a path your parents can see a future in.")
    t.ask("Can I ask what's behind it — is it the subjects, a particular course, pressure, cost, or just not knowing what you'd enjoy?")


@once
def h_process(t: Turn) -> None:
    s = t.s
    if "h_scholarship" in t.executed and not re.search(r"\b(apply|process|procedure|how do i|steps|admission test|exam date)\b", t.a["_norm"]):
        return
    t.trees.append("R_admission_process")
    r = T.run(s, "get_admission_process", {"course": current_course(s, t.a) or ""})
    t.say(("Here's the admission process" + (f" for {r['course']}" if r.get("course") else "") + ":\n") + "\n".join(f"{i}. {x}" for i, x in enumerate(r["steps"], 1)))
    t.say(r["deadline"])
    if re.search(r"auat|entrance|exam", t.a["_norm"]):
        t.say("AUAT is Adamas's own admission test; it's required for routes like MBA/law/LL.M/M.Tech (alongside CAT/CLAT/GATE) and a high AUAT score (80%+) earns a scholarship. Official AUAT dates for the next intake aren't published on the pages I checked — the helpdesk (9073905727) can confirm.")
    if not current_course(s, t.a):
        t.ask("Which programme are you applying for? I'll tell you if it needs an entrance test.")


@once
def h_urgency(t: Turn) -> None:
    t.trees.append("admission_urgency")
    t.say("The portal currently shows 'Admissions Open' but no closing date is published on the pages I checked, so I can't give you a deadline. "
          "Practical advice: apply early, because AUAT and early-payment scholarships depend on paying by the fee deadline. Call 1800 419 7423 to confirm dates for your programme.")


@once
def h_app_status(t: Turn) -> None:
    t.trees.append("S_application_status")
    if t.s.profile.admission_stage != "applied":
        t.s.profile.admission_stage = "applied"
    t.say("I'm not connected to the university's application system, so I can't see your application status — and I won't guess. "
          "The quickest way to get it is the AU Helpdesk (9073905727, also on WhatsApp at 7890236904) or the toll-free line 1800 419 7423; keep your application number and registered phone/email ready.")
    t.say("Meanwhile I can help with what usually comes next: document verification, fee payment and scholarship claims.")
    t.ask("Which programme did you apply for, and is there a step you're unsure about?")


@once
def h_documents(t: Turn) -> None:
    t.trees.append("T_documents")
    item = next(x for x in KNOWLEDGE if x["id"] == "adm-documents")
    t.say("Typical documents (general guidance — the official list for your programme should be confirmed with admissions): " + item["information"].split(": ", 1)[1])
    n = t.a["_norm"]
    if re.search(r"lost|don'?t have|missing|not received|haven'?t got", n):
        t.say("If a document is missing: for a lost mark sheet or certificate, your board/university issues duplicates; if results are fresh, a provisional certificate or the online mark sheet is commonly used until the original arrives. "
              "Whether Adamas accepts a substitute for your case is the admissions office's call — I won't promise an exception.")
        t.ask("Which document is missing, and why? I'll tell you the usual way to get it.")


@once
def h_hostel(t: Turn) -> None:
    """Parent / hostel / living-away counselling: verified facts, named unknowns, general guidance, one follow-up (engine/hostel.py)."""
    T.run(t.s, "get_hostel_information", {})
    H.respond(t)
    # the hostel module already covers safety and the parent's concern for hostel questions
    t.executed.update({"h_safety", "h_parent"})


@once
def h_campus(t: Turn) -> None:
    t.trees.append("V_campus")
    t.say("Campus: Adamas Knowledge City, a 120-acre green campus on Barasat-Barrackpore Road, Barbaria, Jagannathpur, North 24 Parganas, Kolkata-700126. It has central and departmental libraries, labs, sports and fitness facilities, clubs, NSS, a health facility, a student counselling centre and a CCD café.")
    if re.search(r"visit|tour|come and see", t.a["_norm"]):
        t.say("You're welcome to visit — the website offers 'Visit Campus' and a virtual tour. To arrange a visit, call 1800 419 7423 or the helpdesk 9073905727.")


@once
def h_transport(t: Turn) -> None:
    s = t.s
    t.trees.append("W_transport")
    T.run(s, "get_transport_information", {"location": s.profile.location or ""})
    t.say("I don't have verified bus routes or transport fees — they aren't published on the official pages I checked, and I don't want to invent a route. The campus is on Barasat-Barrackpore Road (North 24 Parganas).")
    if s.profile.location:
        t.say(f"For pick-up availability from {s.profile.location}, the helpdesk (9073905727) can confirm current routes.")
    else:
        t.ask("Where would you be commuting from? I'll note it so the helpdesk can confirm the route.")


@once
def h_facilities(t: Turn) -> None:
    t.trees.append("V_campus")
    t.say("Student life and facilities on the official site: clubs, sports and fitness, art and culture, NSS, AU Times magazine, a student counselling centre, health facilities, facilities for differently-abled students, libraries and labs, and Wi-Fi in hostels.")


@once
def h_contact(t: Turn) -> None:
    t.say("Contacts (official): toll-free 1800 419 7423; AU Helpdesk 9073905727; WhatsApp 7890236904; 24x7 Women Helpline 8479918015; apply online at admissions.adamasuniversity.ac.in.")


@once
def h_follow_up(t: Turn) -> None:
    t.trees.append("human_assistance")
    t.escalate = {"issue": "callback_request", "reason": "callback_request", "summary": "Student asked the admission team to call back.",
                  "intro": "I can't place calls myself, but the Adamas admission team can call you back."}

@once
def h_complaint(t: Turn) -> None:
    s, n = t.s, t.a["_norm"]
    t.trees.append("X_complaint")
    if re.search(r"ragging|harass|abuse|threat|unsafe|assault|bully", n):
        t.say("I'm really sorry this is happening. Your safety comes first: if you're in immediate danger, call 112 now. "
              "The 24x7 Women Helpline is 8479918015, and the university has an anti-ragging committee and a student grievance redressal channel.")
        t.escalate = {"issue": "ragging" if "ragg" in n else "harassment", "reason": "high_risk", "summary": "Safety or welfare concern reported in conversation.",
                      "intro": "If you'd like, I can also record this for the admission team to follow up with you."}
        return
    if "complaint" not in s.profile.concerns:
        s.profile.concerns.append("complaint")
    issue = None
    if re.search(r"refund", n):
        issue = "refund_dispute"
    elif re.search(r"fee (dispute|charged|overcharged)|charged (me )?(extra|wrong|twice)", n):
        issue = "fee_dispute"
    elif re.search(r"formal (complaint|grievance)|grievance|take action|escalate (this|my complaint)", n):
        issue = "formal_grievance"
    if issue:
        if s.unresolved.get(issue, 0) >= 1:
            s.unresolved[issue] += 1
            t.escalate = {"issue": issue, "reason": "official_authority_required", "summary": f"Needs an official decision on a {issue.replace('_', ' ')}.",
                          "intro": "This needs a decision from the university's admissions or accounts office, which I can't make."}
            return
        s.unresolved[issue] = 1
        t.say("I'm sorry you're dealing with this — thank you for telling me.")
        t.say("A refund, fee dispute or formal grievance needs an official decision, which I can't make. The usual route is a written request to the admissions or accounts office "
              "(helpdesk 9073905727 or 1800 419 7423) with your application number, payment receipts and dates; the official site also has a Student Grievances Redressal page.")
        t.ask("Could you tell me what was paid, when, and what you were told? If you'd like, I can record a request for the admission team to follow up.")
        return
    t.say("I'm sorry about that — thank you for telling me. I'd like to understand exactly what happened so I can actually help.")
    if re.search(r"wrong|incorrect|misled|told me", n):
        t.say("If you were given information that doesn't match, tell me what you were told and I'll check it against the official sources right now.")
        t.ask("What were you told, and about which programme?")
        return
    t.ask("What happened, and when? Once I understand it, I'll tell you what I can resolve here and the right official channel for anything I can't.")

@once
def h_specialist_request(t: Turn) -> None:
    s = t.s
    s.specialist_requests += 1
    t.trees.append("human_assistance")
    if s.wellbeing.get("used") or s.wellbeing.get("mode") or t.a["wellbeing"].get("tier"):
        t.escalate = {"issue": "wellbeing_support", "reason": "wellbeing_support",
                      "summary": "Student asked to talk to someone after a wellbeing conversation (details not recorded).",
                      "intro": "Of course. The admission team isn't a counselling or crisis service, but they can call you to check in and help with next steps."}
        return
    t.escalate = {"issue": "explicit_request", "reason": "explicit_request",
                  "summary": ("Student asked to speak with the admission team." + (f" Context: {', '.join(s.profile.concerns[-2:])}." if s.profile.concerns else "")),
                  "intro": "I understand. This is something the Adamas admission team can help you with."}

@once
def h_exception(t: Turn) -> None:
    s, p = t.s, t.s.profile
    s.exception_requests += 1
    t.trees.append("special_admission_situation")
    cid = current_course(s, t.a)
    if s.exception_requests >= 2:
        t.escalate = {"issue": "exception_request", "reason": "exceptional_admission_decision",
                      "summary": f"Student requests consideration outside the published criteria for {course_name(cid)}.",
                      "intro": "Only the university's admission authority can decide on anything outside the published rules — I can't, and I won't promise an outcome."}
        return
    if cid and cid in COURSE_BY_ID:
        r = T.run(s, "check_eligibility", {"course": cid})
        t.say(f"I understand — being close to the line is frustrating. For {r['course_name']} the published rule is: {r['official_text']}. "
              + (("Where you stand: " + "; ".join(r["missing"]) + ". ") if r.get("missing") else ""))
    t.say("I'm not able to grant exceptions to the published criteria, and I'd rather be honest than give you false hope. But you do have real options:")
    opts = []
    if cid and cid in COURSE_BY_ID:
        alts = T.run(s, "recommend_courses", {"interests": COURSE_BY_ID[cid]["interest_tags"], "published_only": True, "listed_only": True, "similar_to": cid}).get("recommendations", [])
        alts = [a for a in alts if a["course_id"] != cid][:3]
        if alts:
            opts.append("programmes in the same area you're eligible for: " + ", ".join(a["name"] for a in alts))
        if COURSE_BY_ID[cid]["lateral_entry"]:
            opts.append("a diploma now and lateral entry into 2nd-year B.Tech later (50% in the diploma)")
    opts.append("an improvement or supplementary exam through your board to raise your aggregate")
    t.say("\n".join(f"• {o}" for o in opts))
    t.ask("Would you like me to go through any of these with you?")

@once
def h_unknown(t: Turn) -> None:
    s, n = t.s, t.a["_norm"]
    # a bare introduction ("My name is Riya", "I'm a parent") is not an unknown question
    intro = re.sub(r"\b(hi|hello|hey|namaste|good (morning|afternoon|evening)|my name is|name is|i am|i'm|this is|here|speaking|a|the)\b|[,.!]", " ", n)
    name = s.profile.name
    if name and len([w for w in intro.split() if w.lower() not in name.lower().split()]) == 0:
        t.trees.append("A_greeting")
        t.say(f"Nice to meet you, {name.split()[0]}.")
        t.ask("What would you like help with — choosing a programme, checking eligibility, or fees and scholarships?")
        return
    t.trees.append("Z_unknown")
    # who is asking ("I'm a parent.") is not part of the question; leaving it in dilutes the knowledge-base match
    q = re.sub(r"\b(i'?m|i am|this is|we are)( a| the| her| his)? (parent|student|father|mother|guardian|dad|mum|mom|uncle|aunt)\b[.,]?|\bmy (son|daughter|child|ward)\b", " ", n).strip()
    items = [x for x in search_kb(None, q or n, min_share=0.5)][:2]
    if items and len(n.split()) > 2:
        for x in items:
            label = {"verified": "", "official_no_detail": " (the official site mentions this without details)",
                     "general_guidance": " (general guidance, not an Adamas rule)", "unknown": ""}[x["verification_status"]]
            t.say(x["information"] + label)
        t.ask("Did that answer it, or shall I look at it from a different angle?")
        return
    key = "unknown:" + " ".join(n.split()[:4])
    s.unresolved[key] = s.unresolved.get(key, 0) + 1
    if len(n.split()) <= 2 and s.last_question:
        t.say("Sorry, I didn't quite catch that.")
        t.ask(s.last_question)
        return
    t.say("I don't have verified information on that at the moment, and I'd rather not guess.")
    if sum(1 for k, v in s.unresolved.items() if k.startswith("unknown:")) >= 2:
        t.escalate = {"issue": "unverified_information", "reason": "unverified_information", "summary": f"Unanswered question: {t.a['_norm'][:200]}",
                      "intro": "I can record your question for the Adamas admission team."}
        return
    t.ask("Could you tell me a bit more about what you need? If it's something the university hasn't published, I can record your question for the admission team.")

@once
def h_not_offered(t: Turn) -> None:
    hit = goals.not_offered(t.a["_norm"])
    if not hit:
        return
    t.trees.append("not_offered")
    label, msg = hit
    t.say(msg + " If you tell me what draws you to it, I can suggest the closest fit.")
    t.ask_slot("What is it about that path that interests you most?", "interests")


@once
def h_family_conflict(t: Turn) -> None:
    s, p = t.s, t.s.profile
    stu = [c for c in p.preferences.get("student", [])]
    gua = [c for c in p.preferences.get("guardian", [])]
    if not stu or not gua:
        return
    a_id = "btech-cse" if stu[-1] == "btech" else stu[-1]
    b_id = "btech-cse" if gua[-1] == "btech" else gua[-1]
    if a_id == b_id or a_id not in COURSE_BY_ID or b_id not in COURSE_BY_ID:
        return
    t.trees.append("family_conflict")
    A, B = COURSE_BY_ID[a_id], COURSE_BY_ID[b_id]
    t.say(f"I'll keep both views separate: the student is leaning towards {A['name']}, and the guardian prefers {B['name']}. Both concerns are valid, and the decision should work for the student and the family.")
    rows = []
    for c in (A, B):
        bits = [f"{c['duration_years']:g} years"]
        if c["fee_total"]:
            bits.append(f"{inr(c['fee_total'])} total (2027 schedule)")
        if p.marks_12 or p.marks_ug:
            r = T.run(s, "check_eligibility", {"course": c["id"]})
            bits.append(STATUS_LABEL[r["status"]].lower())
        bits.append("leads towards " + ", ".join(c["career_paths"][:2]))
        rows.append(f"• {c['name']}: " + "; ".join(bits) + ".")
    t.say("\n".join(rows))
    t.say("They train for different kinds of work rather than one being simply better, so the student's genuine interest and readiness matter as much as the job title. Skills from the other field can be added alongside either degree.")
    if "family_conflict" not in s.answered_topics:
        s.answered_topics.append("family_conflict")
    t.ask(f"Student, what kind of work do you picture yourself enjoying day to day? And for the guardian afterwards — is the main concern job security, cost, or something else?")


@once
def h_roadmap(t: Turn) -> None:
    s = t.s
    cid = current_course(s, t.a) or s.focus_course or s.top_recommendation()
    if cid == "btech":
        cid = "btech-cse"
    t.trees.append("roadmap")
    if not cid or cid not in COURSE_BY_ID:
        t.ask_slot("Which programme should I build the roadmap for? If you're not sure yet, tell me the kind of work you'd like to do.", "course")
        return
    rm = T.run(s, "get_roadmap", {"course": cid})
    t.say(f"Here's a practical roadmap for {rm['course']}:")
    t.say("\n".join(f"• {st['phase']}: {st['action']}" for st in rm["steps"][:9]))
    t.say("The year-by-year steps are general guidance, not Adamas commitments; fees, scholarships and booking terms are the university's published 2027-28 figures.")
    t.done.add("roadmap")
    t.ask("Does this direction feel right? The next concrete step is the application — I can walk you through it, or record a request for the admission team to call you.")


@once
def h_opt_out(t: Turn) -> None:
    from app.engine.assistance import find_phone, record_opt_out
    t.trees.append("opt_out")
    t.say(record_opt_out(t.s, find_phone(t.a["_norm"]) or find_phone(t.a.get("_raw", ""))))


@once
def h_assistance_status(t: Turn) -> None:
    m = re.search(r"tara-\d{6}-[a-z0-9]{5}", t.a["_norm"])
    t.trees.append("assistance_status")
    if not m:
        refs = t.s.assistance_refs
        if refs:
            m_ref = refs[-1]
        else:
            t.ask_slot("What's the reference number you were given? It starts with TARA.", "reference")
            return
    else:
        m_ref = m.group(0).upper()
    r = T.run(t.s, "check_assistance_request", {"reference": m_ref})
    t.say(r.get("say") or r.get("error", "I couldn't find that request."))


WELLBEING_ONLY = {"other", "wellbeing", "distress", "greeting", "unusual_circumstances", "family_conflict"}


@once
def h_wellbeing(t: Turn) -> None:
    """Psychology questions and wellbeing support (non-crisis paths; crises are handled before dispatch)."""
    w = t.a["wellbeing"]
    s = t.s
    others = any(i not in WELLBEING_ONLY and i not in FACT_ONLY for i in t.a["intents"])
    if w.get("control") == "decline":
        t.trees.append("W_decline")
        s.wellbeing["offered"] = None
        t.say("That's completely fine — you don't need to share anything you'd rather keep to yourself. I'm here if you change your mind.")
        return
    if w.get("control") == "explore" and not w.get("private"):
        t.trees.append("W_explore")
        t.ask(W.EXPLORE_QUESTION)
        s.wellbeing["offered"] = "explore_answer"
        return
    if not (w.get("tier") or w.get("boundary")):
        return
    W.support_reply(t, w, others)
    t.private = t.private or bool(w.get("private"))


# ------------------------------------------------------------------------------ dispatch
DISPATCH: list[tuple[str, Callable[[Turn], None]]] = [
    ("wellbeing", h_wellbeing),
    ("distress", h_wellbeing),
    ("opt_out", h_opt_out),
    ("assistance_status", h_assistance_status),
    ("request_specialist", h_specialist_request),
    ("exception_request", h_exception),
    ("complaint", h_complaint),
    ("closing", h_closing),
    ("greeting", h_greeting),
    ("not_interested", h_not_interested),
    ("existing_application", h_app_status),
    ("admission_status", h_app_status),
    ("migration", h_migration),
    ("lateral_entry", h_lateral),
    ("marks_calculation", h_marks),
    ("gap_year", h_gap),
    ("family_conflict", h_family_conflict),
    ("course_comparison", h_compare),
    ("eligibility", h_eligibility),
    ("subject_combination", h_eligibility),
    ("university_comparison", h_uni_compare),
    ("university_information", h_university_info),   # a direct factual question outranks inferred concerns (max 3 handlers/turn)
    ("financial_concern", h_financial),
    ("fees", h_fees),
    ("scholarships", h_scholarship),
    ("roadmap", h_roadmap),
    ("placement", h_placement),
    ("career", h_career),
    ("not_offered", h_not_offered),
    ("student_confusion", h_discovery),
    ("course_recommendation", h_discovery),
    ("course_discovery", h_discovery),
    ("decision_assistance", h_discovery),
    ("admission_process", h_process),
    ("application_process", h_process),
    ("entrance_examination", h_process),
    ("admission_urgency", h_urgency),
    ("documentation", h_documents),
    ("hostel", h_hostel),
    ("safety", h_safety),
    ("campus", h_campus),
    ("transportation", h_transport),
    ("facilities", h_facilities),
    ("student_life", h_facilities),
    ("contact", h_contact),
    ("parent_concern", h_parent),
    ("follow_up", h_follow_up),
]

CONTINUE_TREES = {
    "goal_clarification": h_discovery, "roadmap": h_roadmap, "contradiction": h_eligibility, "family_conflict": h_discovery,
    "A_course_discovery": h_discovery, "B_course_recommendation": h_discovery, "P_confusion": h_discovery, "C_eligibility": h_eligibility,
    "D_subject_combination": h_eligibility, "E_marks": h_eligibility, "F_gap_year": h_eligibility, "H_fees": h_fees,
    "I_financial_objection": h_financial, "J_scholarships": h_scholarship, "G_lateral_entry": h_lateral, "G_transfer": h_migration,
    "L_career": h_career, "M_course_comparison": h_compare, "W_transport": h_transport, "Q_not_interested": h_discovery,
    "U_hostel": h_hostel,
}
FACT_ONLY = {"other", "academic_qualification", "uncertainty", "subject_combination", "marks_calculation", "parent_concern"}


def compose(s: Session, a: dict[str, Any], agent: str = "tara") -> Turn:
    t = Turn(s, a, agent)
    intents = a["intents"]
    w = a["wellbeing"]
    # 0. safety first: possible self-harm or danger stops ordinary counselling until the person says they are safe
    if w["tier"] in ("emergency", "serious_concern") or s.wellbeing.get("mode") == "crisis":
        W.crisis_reply(t, w)
        t.private = True
        return t
    if w.get("control") == "forget":
        n = W.forget(s)
        t.trees.append("W_forget")
        t.say("Done — I've erased the record that we talked about how you're feeling" + (f" ({n} entr{'y' if n == 1 else 'ies'})" if n else "")
              + ". What you shared about it was never saved in your admissions record in the first place.")
        return t
    # 0b. the student is answering one of Tara's own optional wellbeing offers
    if s.wellbeing.get("offered") or s.wellbeing.get("offered_callback"):
        fu = W.followup(t)
        if fu and fu.get("handled"):
            return t
        if fu and fu.get("then") == "explore_answer":
            tags = W.explore_reply(t)
            if tags:
                for x in tags:
                    if x not in s.profile.interests:
                        s.profile.interests.append(x)
                s.profile.interest_focus = None
                h_discovery(t)
            return t
        if fu and fu.get("then") == "callback":
            t.trees.append("human_assistance")
            t.parts.append(assistance.start(s, "wellbeing_support", "Student asked for a call back after a wellbeing conversation (details not recorded).",
                                            "Of course. The admission team isn't a crisis service, but they can call you to check in and help with next steps."))
            return t
    # 0c. answer to one of Tara's own offers (hostel call back; adopt a what-if as the real result)
    if s.pending_offer and s.pending_offer.get("kind") == "whatif_apply":
        fu = M.followup(t)
        if fu and fu.get("handled"):
            return t
    if s.pending_offer:
        fu = H.followup(t)
        if fu and fu.get("handled"):
            return t
        if fu and fu.get("then") == "callback":
            t.trees.append("human_assistance")
            t.parts.append(assistance.start(s, "unverified_information", fu["summary"]))
            return t
    # 1. live human-assistance collection takes the turn when the student is answering it
    if assistance.active(s) and "opt_out" not in intents:
        res = assistance.handle(s, a["_raw"])
        if res.get("consumed"):
            t.trees.append("human_assistance")
            t.say(res["reply"])
            t.executed.add("assistance_flow")
            return t
    # 1b. what-if / counterfactual questions are reasoned on a copy of the profile
    if a.get("hypothetical") and not w.get("tier"):
        M.whatif(t)
        return t
    # 2. dynamic intents that depend on context
    if w.get("tier") in ("wellbeing_concern", "everyday_emotional", "academic_psychology") and "not_interested" in intents:
        intents.remove("not_interested")   # "lost interest in everything" is about how they feel, not about Adamas
    asks_something = "?" in a["_raw"] or re.match(r"^\W*(what|how|is|are|do|does|can|could|which|when|where|who|why|should|will|tell me)\b", a["_norm"]) \
        or re.search(r"\b(can i|could i|how much|what is|what are|am i eligible|tell me)\b", a["_norm"])
    if w.get("private") and w.get("tier") in ("everyday_emotional", "academic_psychology", "wellbeing_concern") and not asks_something:
        # they shared a feeling and asked nothing: respond to the feeling, don't let keyword-triggered admissions handlers take over
        intents[:] = ["wellbeing"] + [i for i in intents if i == "family_conflict"]
    if (w.get("tier") or w.get("boundary") or w.get("control") in ("decline", "explore")) and "wellbeing" not in intents:
        intents.insert(0, "wellbeing")
        if "other" in intents and len(intents) > 1:
            intents.remove("other")
    # hostel / living-away questions go to the hostel module; ordinary worries about settling in are answered there,
    # not as a wellbeing conversation (anything more serious was handled by step 0 or keeps the wellbeing route)
    if H.applies(a["_norm"]) and w.get("tier") in (None, "everyday_emotional") and not w.get("boundary"):
        if "wellbeing" in intents and (w.get("subject") in ("child", "other") or not w.get("private") or H.concerns(a["_norm"])):
            intents.remove("wellbeing")
        if "hostel" not in intents:
            intents.insert(0, "hostel")
        if H.concerns(a["_norm"]) and not a["_facts"].get("courses"):
            # "what should I do about my roommate" is not a request for a course recommendation
            for i in ("course_recommendation", "decision_assistance", "student_confusion", "course_discovery"):
                if i in intents:
                    intents.remove(i)
    if w.get("tier") in ("general_psychology", "academic_psychology") and not a["_facts"].get("courses"):
        # "difference between stress and anxiety" is a psychology question, not a course comparison
        for i in ("course_comparison", "university_comparison"):
            if i in intents:
                intents.remove(i)
    if goals.not_offered(a["_norm"]) and "not_offered" not in intents:
        intents.insert(0, "not_offered")
    prefs = s.profile.preferences
    if prefs.get("student") and prefs.get("guardian") and "family_conflict" not in s.answered_topics and set(prefs["student"]) != set(prefs["guardian"]):
        intents.insert(0, "family_conflict")
    if a.get("resolved_conflict"):
        v = getattr(s.profile, a["resolved_conflict"])
        t.say(f"Thank you — I'll use {v:g}% from the final mark sheet." if isinstance(v, (int, float)) else "Thank you — I've noted the final figure.")
        if s.focus_course and "eligibility" not in intents:
            intents.insert(0, "eligibility")
    # 3. acknowledge corrections the student made to earlier facts
    for f in a.get("fact_events", []):
        if f["event"] == "superseded":
            t.say(f"Thanks for correcting that — I've updated it to {f['value']:g}%." if isinstance(f["value"], (int, float)) else "Thanks — I've updated that.")
    if a["repeated"]:
        t.trees.append("Y_repeated")
        t.say("Let me put that more simply.")
    ran: list[Callable[[Turn], None]] = []
    # mentor-style question with several constraints (marks + budget + goal ...): one reasoned plan instead of separate answers
    if M.wants_plan(a, s) and not w.get("tier") and "wellbeing" not in intents:
        M.plan(t)
        return t
    # continue the previous tree when the student is just answering our question with facts
    facts = a["_facts"]
    gave_facts = any(facts.get(k) for k in ("marks", "subjects", "stream", "qualification", "courses", "gap_years", "location")) or extract_interests(strip_background(a["_norm"]))
    if set(intents) <= FACT_ONLY and s.last_tree in CONTINUE_TREES and (gave_facts or "other" in intents):
        if not ("marks_calculation" in intents and any("obtained" in m for m in facts["marks"])):
            CONTINUE_TREES[s.last_tree](t)
            ran.append(CONTINUE_TREES[s.last_tree])
    for intent, fn in DISPATCH:
        if len(ran) >= 3 or t.escalate:
            break
        if intent in intents and fn.__name__ not in t.executed:
            fn(t)
            ran.append(fn)
    is_question = "?" in a["_norm"] or re.match(r"^(what|how|is|are|do|does|can|which|when|where|who|why)\b", a["_norm"].strip())
    if not ran and re.fullmatch(r"\W*(yes|yeah|yep|ok|okay|sure|alright|no|nope|nah|thanks|thank you|thank u|fine|hmm+|cool)\W*", a["_norm"]):
        t.trees.append("A_acknowledge")
        t.say("Okay.")
        q = questions.select(s, intents)
        t.ask(q["question"] if q and q["value"] >= 0.4 else "What would you like to look at next — programmes, eligibility, fees or scholarships?")
        return t
    if not ran:
        if gave_facts and (facts.get("courses") or not is_question):
            (h_eligibility if (facts.get("courses") and (s.profile.marks_12 or s.profile.marks_ug)) else h_discovery)(t)
        else:
            h_unknown(t)
    if a["repeated"] and len(t.parts) > 2:
        t.parts = t.parts[:1] + [p.split(". ")[0].rstrip(".") + "." for p in t.parts[1:3]]
    # 4. one focused next question, chosen by decision value, when the handlers didn't ask one
    if not t.questions and not t.escalate:
        q = questions.select(s, intents)
        if q and (q["slot"].startswith("conflict:") or q["value"] >= 0.7):
            t.ask_slot(q["question"], q["slot"])
    # 5. remind gently if a human-assistance request was paused for another question
    if assistance.active(s) and not t.escalate:
        rem = assistance.reminder(s)
        if rem:
            t.questions = [rem]
    return t


def _decision_path(a: dict[str, Any], t: Turn, tools_used: list[str], ev: dict[str, Any] | None) -> list[str]:
    path = [f"understand: intents={a['intents']}", f"underlying={a['underlying'] or ['none']}", f"user_type={a['user_type']}, emotion={a['emotion']}"]
    path.append(f"context: missing={a['missing_information'] or ['none']}")
    path.append(f"trees: {t.trees or ['none']}")
    path.append(f"tools: {tools_used or ['none']}")
    if ev:
        path.append(f"human assistance: {'offered (' + str(ev['reason_code']) + ')' if ev['should_offer'] else 'not offered (' + '; '.join(ev['blocked_by']) + ')'}")
    return path


def handle_message(s: Session, text: str) -> dict[str, Any]:
    """Handle one typed turn. Tara is the only assistant: there is no transfer and no second agent.
    When human help is needed, Tara asks permission and records a human-assistance request."""
    from app.engine import decision

    lang = L.update(s, text)
    last = s.transcript[-1] if s.transcript else None
    same = last and last["role"] == "user" and (last["text"].strip() == text.strip() or (last.get("fp") and last["fp"] == W.fingerprint(text)))
    if not same:
        s.add("user", text)  # Vapi transcript events may already have recorded this utterance
    before = len(s.tool_calls)
    a = analyse(s, text)
    t = compose(s, a)
    private = t.private or a["wellbeing"]["private"]
    if private:
        s.make_private("user", text)
    ev = None
    if t.escalate:
        ev = escalation.evaluate(s, issue=t.escalate["issue"], reason=t.escalate["reason"])
        if ev["should_offer"]:
            t.parts.append(assistance.start(s, ev["reason_code"], t.escalate.get("summary") or t.escalate["issue"], t.escalate.get("intro")))
            t.questions = []
            if "human_assistance" not in t.trees:
                t.trees.append("human_assistance")
        else:
            t.say("I'll keep helping you with this myself.")
    q = t.questions[0] if t.questions else None
    msg = "\n\n".join(t.parts)
    if q:
        msg = (msg + "\n\n" + q) if msg else q
    msg = msg.strip() or L.tr(s, "Could you tell me a little more about what you're looking for?",
                              "क्या आप थोड़ा और बता सकते हैं कि आप क्या जानना चाहते हैं?", "Kya aap thoda aur bata sakte hain ki aap kya jaanna chahte hain?")
    if lang != "en" and s.channel != "voice" and not s.language_note and L.looks_untranslated(msg, lang):
        msg = L.ENGLISH_NOTE[lang] + "\n\n" + msg      # said once per conversation, honestly, instead of a machine translation
        s.language_note = True
    s.last_question = q or s.last_question
    s.last_question_slot = t.slots.get(q) if q else None
    # in voice calls the spoken words are recorded from Vapi's transcript; the engine's written version is kept but hidden
    s.add("assistant", msg, private=private, intents=["wellbeing"] if private else a["intents"], trees=["wellbeing"] if private else t.trees,
          slot=s.last_question_slot, hidden=s.channel == "voice")
    if t.trees:
        s.last_tree = next((x for x in reversed(t.trees) if x in CONTINUE_TREES), s.last_tree)
    for topic in t.done:
        if topic not in s.answered_topics:
            s.answered_topics.append(topic)
    tools_used = [c["tool"] for c in s.tool_calls[before:]]
    journey.update(s)
    T.run(s, "save_conversation", {})
    out = {"session_id": s.id, "replies": [{"agent": "tara", "text": msg}], "current_agent": "tara", "intents": a["intents"],
           "underlying": a["underlying"], "trees": t.trees, "tools_used": tools_used, "escalation": ev,
           "decision_path": _decision_path(a, t, tools_used, ev), "profile": s.profile.known(),
           "assistance": assistance_state(s), "journey": s.journey, "wellbeing": W.public_state(s, a["wellbeing"]), "_private": private,
           "language": lang}
    out["result"] = decision.build(s, a, t, out)
    return out


def assistance_state(s: Session) -> dict[str, Any] | None:
    if not s.assistance and not s.assistance_refs:
        return None
    st = s.assistance or {}
    return {"stage": st.get("stage"), "reason_code": st.get("reason_code"), "reference": st.get("reference") or (s.assistance_refs[-1] if s.assistance_refs else None),
            "references": s.assistance_refs}
