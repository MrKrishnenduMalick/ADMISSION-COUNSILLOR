"""Next-best-question selection (blueprint 'Universal next-question selector').

Candidate missing facts are scored by decision value for the current intent: would the answer change
eligibility, the shortlist, affordability or the next action? Already-known facts and questions asked twice
without an answer are skipped. If nothing material is missing, no question is asked — Tara answers.
"""

from __future__ import annotations

from typing import Any

from app.engine.facts import conflict_question, open_conflicts
from app.engine.memory import Session
from app.knowledge.catalog import COURSE_BY_ID

ELIG_INTENTS = {"eligibility", "subject_combination", "marks_calculation", "scholarships", "special_admission_situation"}
DISCOVERY_INTENTS = {"course_discovery", "course_recommendation", "student_confusion", "decision_assistance", "career"}


def candidates(s: Session, intents: list[str]) -> list[dict[str, Any]]:
    p = s.profile
    who_is = "Is your child" if p.user_type == "parent" else "Are you"
    whose = "your child's" if p.user_type == "parent" else "your"
    out: list[dict[str, Any]] = []
    want_elig = bool(ELIG_INTENTS & set(intents)) or bool(s.focus_course)
    want_disc = bool(DISCOVERY_INTENTS & set(intents))
    for c in open_conflicts(s):
        out.append({"slot": f"conflict:{c['field']}", "question": conflict_question(c), "value": 1.0, "reason": "contradictory facts block an eligibility decision"})
    if p.qualification is None and (want_elig or want_disc):
        out.append({"slot": "qualification", "question": f"{who_is} in Class 12 (or finished it), or already a graduate?", "value": 0.85,
                    "reason": "decides UG vs PG options and which eligibility rule applies"})
    # don't ask for subjects when the programme under discussion has no subject requirement (minimum input)
    focus_rule = COURSE_BY_ID.get(s.focus_course or "", {}).get("eligibility") or {}
    subjects_irrelevant = bool(s.focus_course) and focus_rule.get("published") and not focus_rule.get("subject_options") and not want_disc
    if p.qualification == "class12" and not (p.stream or p.subjects) and (want_elig or want_disc) and not subjects_irrelevant:
        out.append({"slot": "stream", "question": f"Which subjects did {'your child' if p.user_type == 'parent' else 'you'} take in Class 12 — science (PCM or PCB), commerce, or arts?",
                    "value": 0.8, "reason": "most science and engineering programmes require specific subjects"})
    if want_elig and p.qualification in ("class12", None) and p.marks_12 is None:
        out.append({"slot": "marks_12", "question": f"What's {whose} Class 12 percentage, or the expected percentage?", "value": 0.75,
                    "reason": "decides eligibility and the merit-scholarship band"})
    if want_elig and p.qualification == "graduate" and p.marks_ug is None:
        out.append({"slot": "marks_ug", "question": f"What's {whose} graduation percentage?", "value": 0.75, "reason": "PG eligibility and scholarships depend on it"})
    if want_disc and not p.interests and not p.course_interest:
        out.append({"slot": "interests", "question": "What kind of work do you enjoy or want to do — technology, business, healthcare, science, law, media or teaching?",
                    "value": 0.7, "reason": "programme fit depends on what the student wants to do"})
    if "financial_concern" in intents and not p.budget:
        out.append({"slot": "budget", "question": "Roughly what yearly budget should we plan within? It helps me show realistic options.", "value": 0.4,
                    "reason": "affordability comparison"})
    return out


def select(s: Session, intents: list[str]) -> dict[str, Any] | None:
    cands = candidates(s, intents)
    asked_before = [m for m in s.transcript if m.get("role") == "assistant" and m.get("slot")]
    for c in sorted(cands, key=lambda x: -x["value"]):
        times = sum(1 for m in asked_before if m["slot"] == c["slot"])
        if times >= 2 and not c["slot"].startswith("conflict:"):
            continue  # asked twice without an answer: stop asking, answer with what we have
        return c
    return None
