"""Structured decision result (blueprint §12) returned with every turn and by the `counsel_student` tool.

Vapi's model speaks `say`; everything else is machine-readable so the decision is explainable and auditable.
Fact types follow Part 8: verified_institutional_fact | student_provided | backend_calculated |
general_guidance | preliminary_recommendation | unverified.
"""

from __future__ import annotations

import re
from typing import Any

from app.engine.eligibility import STATUS_LABEL
from app.engine.facts import open_conflicts
from app.engine.memory import Session
from app.knowledge.catalog import COURSE_BY_ID
from app.store import store

EVIDENCE_BY_TOOL = {
    "get_fee_details": "src-fees-2027", "get_scholarship_information": "src-scholarship-2027", "check_eligibility": "src-eligibility",
    "get_eligibility_requirements": "src-eligibility", "check_lateral_entry": "src-lateral", "get_hostel_information": "src-hostel",
    "get_placement_information": "src-placement-records", "get_admission_process": "src-apply-portal", "get_roadmap": "src-fees-2027",
}


# Sentences carrying these are what the caller must hear; boilerplate goes first when time runs short.
_MUST = re.compile(r"What could change this|The trade-off|depends on your|Hypothetically|Maan lijiye|मान लीजिए|\(today:|haven't changed anything|well established in psychology|encouraging but still limited|evidence here is mixed|general guidance rather than|points towards|qualified professional|doctor or counsellor|can'?t diagnose|not able to diagnose|[Ee]ligible\b|verification required|More information required|TARA-\d{6}-[A-Z0-9]{5}|No one has been assigned|no callback time|\b112\b|14416|Rs [\d,]+|\d+%|not eligible|Not eligible|"
                   r"won't record|won't|opted|isn't listed|not listed|don't see|doesn't include|lateral|2nd year|would apply|meets|below")
_PRIORITY = re.compile(r"What could change this|The trade-off|depends on your|Hypothetically|Maan lijiye|मान लीजिए|\(today:|\b112\b|14416|TARA-\d{6}")
_LOW = re.compile(r"^(These are the university's official|Scholarships are awarded|Here's how|That's a completely fair concern|Good news)")


def _drop_rule_text(ln: str) -> str:
    """Remove '(Official rule: ...)' including nested parentheses; the full rule stays on screen and in the dashboard."""
    i = ln.find("(Official rule:")
    while i != -1:
        depth, j = 0, i
        while j < len(ln):
            depth += {"(": 1, ")": -1}.get(ln[j], 0)
            if depth == 0:
                break
            j += 1
        ln = (ln[:i].rstrip() + " " + ln[j + 1:].lstrip(". ")).strip()
        i = ln.find("(Official rule:")
    return ln


def _speakable_line(ln: str) -> str:
    ln = _drop_rule_text(ln)
    ln = ln.replace("✓ ", "").replace("✗ ", "").replace("•", "").strip()
    m = re.match(r"^\d+\.\s*(.+?) — [\d.]+ years?, (.+?)(?: in total on the 2027 fee schedule)?\. Why:.*$", ln)
    if m:                                                         # shortlist line -> "Name (Rs X total)"
        return f"{m.group(1)}, {m.group(2)} in total"
    return ln


def voice_text(text: str, max_words: int = 110) -> str:
    """Turn a written answer into speech: no lists or symbols, the key facts kept (figures, verdicts, references,
    truthful status, crisis numbers), boilerplate dropped first, and at most one question, placed last."""
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    shortlist = [_speakable_line(ln) for ln in lines if re.match(r"^\d+\.\s", ln)]
    prose_lines = [_speakable_line(ln) for ln in lines if not re.match(r"^\d+\.\s", ln)]
    marker = "\u2063"   # invisible marker where the shortlist was introduced ("...these fit best:")
    prose = " ".join((x[:-1] + "." + marker) if x.endswith(":") else (x if re.search(r"[.?!]$", x) else x + ".") for x in prose_lines if x)
    sents = [x.strip() for x in re.split(r"(?<=[.?!])\s+|(?<=[.?!]\u2063)\s*", prose) if x.strip()]
    if shortlist:
        opts = shortlist[:3]
        lead = "The options are " + ", ".join(opts[:-1]) + (", and " if len(opts) > 2 else " and " if len(opts) > 1 else "") + opts[-1] + "."
        idx = next((i for i, x in enumerate(sents) if x.endswith(marker)), None)
        sents.insert(idx + 1 if idx is not None else 0, lead)
    sents = [x.replace(marker, "") for x in sents]
    q = next((x for x in reversed(sents) if x.endswith("?")), None)
    body = [x for x in sents if not x.endswith("?")]
    budget = max_words - (len(q.split()) if q else 0)
    must = [i for i, x in enumerate(body) if _PRIORITY.search(x)] + [i for i, x in enumerate(body) if _MUST.search(x) and not _PRIORITY.search(x)]
    keep: set[int] = set()
    used = 0
    for i in must + [i for i in range(len(body)) if i not in must and not _LOW.search(body[i])] + [i for i in range(len(body)) if _LOW.search(body[i])]:
        n = len(body[i].split())
        if i in keep or used + n > budget:
            continue
        keep.add(i)
        used += n
    if not keep and body:                                          # one very long sentence: truncate at a word boundary
        words = body[0].split()[:budget]
        return " ".join(words).rstrip(",;") + "." + (" " + q if q else "")
    out = [body[i] for i in sorted(keep)]
    return " ".join(out + ([q] if q else [])).strip()


def build(s: Session, a: dict[str, Any], t: Any, out: dict[str, Any]) -> dict[str, Any]:
    checks = []
    for e in s.eligibility_checks[-3:]:
        checks.append({"name": "eligibility", "course": COURSE_BY_ID.get(e["course_id"], {}).get("name", e["course_id"]), "status": e["status"],
                       "label": STATUS_LABEL.get(e["status"], e["status"]), "fact_type": "backend_calculated", "evidence_ids": ["src-eligibility"]})
    conflicts = open_conflicts(s)
    evidence = sorted({EVIDENCE_BY_TOOL[x] for x in out["tools_used"] if x in EVIDENCE_BY_TOOL})
    options = [{"option_id": cid, "title": COURSE_BY_ID[cid]["name"], "fact_type": "preliminary_recommendation" if not s.profile.qualification else "recommendation"}
               for cid in s.recommended_courses[-3:] if cid in COURSE_BY_ID]
    if s.assistance and s.assistance.get("stage") not in (None, "done", "declined"):
        status = "human_assistance_collecting"
    elif conflicts:
        status = "needs_verification"
    elif t.questions:
        status = "needs_input"
    else:
        status = "resolved"
    uncertainty = [f"Conflicting {c['field']} values" for c in conflicts]
    if any(e["status"] == "verification_required" for e in s.eligibility_checks[-2:]):
        uncertainty.append("Part of the official eligibility rule is ambiguous or unpublished; admissions must confirm.")
    result = {
        "status": status, "intent": a["intents"][0] if a["intents"] else "other", "intents": a["intents"], "institution_id": "adamas",
        "session_id": s.id, "trees": t.trees,
        "context_used": [{"field": f["field"], "value": f["value"], "speaker": f["speaker"], "status": f["status"], "fact_type": "student_provided"} for f in s.facts[-8:]],
        "checks": checks, "options": options, "missing_information": [q for q in t.questions],
        "next_question": t.questions[0] if t.questions else None, "uncertainty": uncertainty, "evidence_ids": evidence,
        "recommended_next_action": (s.journey or {}).get("next"),
        # mentor answers keep their reasoning (trade-off, what could change it) first; still within the 120-word spoken limit
        "say": voice_text(out["replies"][0]["text"], 120 if set(t.trees) & {"MENTOR_plan", "MENTOR_whatif", "M_course_comparison"} else 110),
    }
    if out.get("_private"):
        # wellbeing turns: the audit trail records only that a private turn happened, never its topic, wording or questions
        store.insert("decision_traces", {"session_id": s.id, "turn": len([m for m in s.transcript if m["role"] == "user"]), "intent": "wellbeing (private)",
                                         "trees": ["wellbeing"], "tools": [], "checks": [], "evidence_ids": [], "status": "private", "next_question": None, "uncertainty": []})
    else:
        store.insert("decision_traces", {"session_id": s.id, "turn": len([m for m in s.transcript if m["role"] == "user"]), "intent": result["intent"],
                                         "trees": t.trees, "tools": out["tools_used"], "checks": checks, "evidence_ids": evidence,
                                         "status": status, "next_question": result["next_question"], "uncertainty": uncertainty})
    return result
