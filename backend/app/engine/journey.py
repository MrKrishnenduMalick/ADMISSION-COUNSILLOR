"""Goal-to-achievement journey tracking and roadmap generation (Part 5).

The journey is adaptive: stages complete whenever the information exists, in any order, so a student can
enter at any point, change goals, or come back later without starting again.
"""

from __future__ import annotations

from typing import Any

from app.engine import finance
from app.engine.eligibility import STATUS_LABEL
from app.engine.memory import Session
from app.engine.pathways import pathway
from app.knowledge.catalog import COURSE_BY_ID
from app.knowledge.kb import SCHOLARSHIP_POLICY as SP

STAGES = [
    ("intention", "Understand what you want"),
    ("background", "Academic background"),
    ("goal", "Interests and goal"),
    ("programmes", "Suitable programmes"),
    ("eligibility", "Eligibility checked"),
    ("finance", "Fees and scholarships"),
    ("tradeoffs", "Options compared"),
    ("pathway", "Skills and career pathway"),
    ("roadmap", "Roadmap"),
    ("next_action", "Next step agreed"),
]


def update(s: Session) -> dict[str, Any]:
    p = s.profile
    tools = {c["tool"] for c in s.tool_calls}
    done = {
        "intention": any(m["role"] == "user" for m in s.transcript),
        "background": bool(p.qualification and (p.marks_12 or p.marks_ug or p.stream)),
        "goal": bool(p.interest_focus or p.career_goal or p.course_interest or len(p.interests) >= 1),
        "programmes": bool(s.recommended_courses or s.focus_course),
        "eligibility": bool(s.eligibility_checks),
        "finance": bool({"get_fee_details", "get_scholarship_information"} & tools),
        "tradeoffs": "compare_courses" in tools or "family_conflict" in s.answered_topics,
        "pathway": "get_career_pathway" in tools or "get_career_information" in tools,
        "roadmap": s.roadmap is not None,
        "next_action": bool(s.roadmap) or bool(s.assistance_refs) or s.status == "completed",
    }
    completed = [k for k, _ in STAGES if done[k]]
    nxt = next((k for k, _ in STAGES if not done[k]), None)
    s.journey = {"completed": completed, "next": nxt, "progress": round(100 * len(completed) / len(STAGES)),
                 "stages": [{"key": k, "label": lbl, "done": done[k]} for k, lbl in STAGES]}
    return s.journey


def build_roadmap(s: Session, course_id: str) -> dict[str, Any]:
    c = COURSE_BY_ID[course_id]
    p = s.profile
    elig = next((e for e in reversed(s.eligibility_checks) if e["course_id"] == course_id), None)
    fees = finance.fee_details(course_id)
    sch = finance.scholarships_for(p.known(), course_id)
    path = pathway(course_id)
    steps: list[dict[str, Any]] = []

    def step(phase: str, action: str, fact_type: str, evidence: str | None = None) -> None:
        steps.append({"phase": phase, "action": action, "fact_type": fact_type, "evidence": evidence})

    if elig is None:
        step("Now", f"Confirm eligibility for {c['name']} (share your marks and subjects so I can check against the official rule).", "next_action")
    elif elig["status"] == "not_eligible":
        step("Now", f"You don't meet the published rule for {c['name']} yet — choose an eligible alternative or improve the qualifying result.", "backend_calculated")
    else:
        step("Now", f"Eligibility: {STATUS_LABEL[elig['status']]}. Keep your mark sheets ready for document verification.", "backend_calculated", "src-eligibility")
    ent = c["eligibility"]["entrance_any"]
    if ent:
        step("Before applying", f"Qualify one of: {', '.join(ent)} (AUAT is Adamas's own test; its dates aren't published yet).", "verified_institutional_fact", "src-eligibility")
    step("Apply", "Register on apply.adamasuniversity.ac.in, verify OTP, fill the form, pay the application fee and submit.", "verified_institutional_fact", "src-apply-portal")
    if fees.get("published"):
        step("Fees", f"Official 2027-28 fees: {fees['display']['first_semester']} for the 1st semester, {fees['display']['total']} in total.", "verified_institutional_fact", "src-fees-2027")
    if sch.get("best"):
        step("Scholarship", f"Likely best scholarship: {sch['best']['name']} — {sch['best']['detail']}. Only one applies and it isn't guaranteed.", "backend_calculated", "src-scholarship-2027")
    step("Scholarship", f"Early Bird 2027 runs {SP['early_bird']['window']} (capped at {SP['early_bird']['cap']} admissions) and needs fees paid by the deadline.", "verified_institutional_fact", "src-scholarship-2027")
    step("Booking", "Booking amount under the 2027-28 scheme: Rs 60,000 (Rs 47,800 admission fee + Rs 12,200 towards the 1st-semester fee), balance within 30 days, valid until 31 March 2027.", "verified_institutional_fact", "src-scholarship-2027")
    sk = path["skills"]
    step("Year 1", f"Build foundations: {', '.join(sk[:2])}.", "general_guidance")
    step("Year 2", f"Start projects such as {path['projects'][0]}.", "general_guidance")
    step("Year 3", f"Aim for practical experience: {path['practical_experience'][0]}.", "general_guidance")
    step("Final year", f"Prepare for roles like {', '.join(path['career_directions'][:2])}, or plan {path['higher_studies'][0]}.", "general_guidance")
    rm = {"course_id": course_id, "course": c["name"], "steps": steps,
          "note": "Steps marked general_guidance are suggestions for the discipline, not Adamas commitments. Fees and scholarships are the official 2027-28 figures."}
    s.roadmap = rm
    return rm
