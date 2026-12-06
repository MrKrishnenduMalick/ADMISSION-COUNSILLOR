"""Human-assistance policy (Part 3). Decides when Tara should OFFER to record a request for the admission team.

There is no transfer of any kind. "Escalation" here only means: explain the admission team can help, ask
permission, and record a structured request (see engine/assistance.py).

Offer immediately:   the student asks for a person or a call back; a safety/welfare concern; a question the
                     university hasn't published an answer to (after Tara has tried).
Offer after trying:  an exception to published rules (after Tara explained the rule and alternatives), or an
                     official decision (migration credits, refund/fee dispute, grievance) after Tara explained the process.
Never on their own:  difficult questions, fees, eligibility, comparisons, confusion, objections, competitors.
"""

from __future__ import annotations

from typing import Any

from app.engine.memory import Session

OFFER_NOW = {"explicit_request", "callback_request", "high_risk", "unverified_information", "wellbeing_support"}
OFFER_AFTER_EXPLAINING = {"exceptional_admission_decision", "official_authority_required", "unresolved_after_attempts"}
NOT_REASONS = {"difficult_question", "multiple_questions", "uncommon_question", "needs_calculation", "course_comparison", "data_retrieval",
               "student_confused", "objection", "fees", "scholarships", "placement", "eligibility", "competitor", "recommendation",
               "financial_concern", "career"}
WHY = {
    "explicit_request": "The student asked to speak with the admission team.",
    "callback_request": "The student asked for a call back.",
    "high_risk": "A safety or welfare concern was raised.",
    "unverified_information": "The student needs information the university has not published.",
    "exceptional_admission_decision": "The student wants consideration outside the published criteria — only the admission authority can decide.",
    "official_authority_required": "An official decision is needed (migration credits, refund/fee dispute or grievance).",
    "unresolved_after_attempts": "The same issue remains unresolved after repeated attempts.",
}


def evaluate(session: Session, *, issue: str | None = None, reason: str | None = None) -> dict[str, Any]:
    reason = (reason or "").strip().lower()
    issue = (issue or "").strip().lower() or None
    blocked: list[str] = []
    ok = False
    if reason in NOT_REASONS or issue in NOT_REASONS:
        blocked.append(f"'{reason or issue}' is part of normal counselling, not a reason for human follow-up")
    elif reason in OFFER_NOW:
        ok = True
    elif reason == "exceptional_admission_decision":
        ok = session.exception_requests >= 2
        if not ok:
            blocked.append("explain the published rule and real alternatives first")
    elif reason == "official_authority_required":
        ok = bool(issue) and session.unresolved.get(issue, 0) >= 2
        if not ok:
            blocked.append("explain the official process first")
    elif reason == "unresolved_after_attempts":
        ok = bool(issue) and session.unresolved.get(issue, 0) >= 3
        if not ok:
            blocked.append("keep trying with tools and clarifying questions first")
    else:
        blocked.append("no human-assistance condition met")
    if session.profile.do_not_contact and ok:
        blocked.append("student asked not to be contacted; give self-service contact numbers instead")
    return {"should_offer": ok, "reason_code": reason if ok else None, "reason": WHY.get(reason) if ok else None,
            "blocked_by": [] if ok else blocked, "do_not_contact": session.profile.do_not_contact}


def context_packet(s: Session) -> dict[str, Any]:
    """What the admission team sees with a request, so the student never has to repeat themselves."""
    return {"student_profile": s.profile.known(), "courses_discussed": s.recommended_courses, "eligibility_checks": s.eligibility_checks[-5:],
            "objections": s.objections, "open_conflicts": [c for c in s.conflicts if not c.get("resolved")],
            "recent_transcript": [f"{m['role']}: {m['text']}" for m in s.transcript[-12:]], "turns": len(s.transcript)}
