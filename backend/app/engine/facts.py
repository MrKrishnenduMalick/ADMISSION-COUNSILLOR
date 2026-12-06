"""Provenance facts and contradiction handling (Part 9; blueprint §3 and Case 12).

Every material fact is stored with: field, value, speaker (student | guardian), source_type, captured_at,
status (current | superseded | conflicting). A guardian's statement never silently overwrites a student's.
Conflicting academic facts block eligibility decisions until resolved.
"""

from __future__ import annotations

import re
import time
from typing import Any

from app.engine.memory import Session

TRACKED = {"marks_12", "marks_ug", "cgpa", "qualification", "stream"}
CORRECTION = r"\b(actually|sorry|i meant|correction|my mistake|typo|wait|not \d+(?:\.\d+)?\s*%?,? (?:but|it'?s)|it'?s actually|let me correct)\b"
FINAL = r"\b(final|correct one|correct is|official|marksheet|mark sheet|is right|is correct|go with|confirmed)\b"
SPEAKER_MARK = re.compile(r"\b(student|guardian|parent|father|mother|dad|mom|mum)\s*:\s*|\b(my (?:father|mother|dad|mom|mum|parents?) (?:says|said|thinks))\b|\b(my (?:son|daughter|child) (?:says|said))\b", re.I)


def speaker_segments(text: str, default: str) -> list[tuple[str, str]]:
    """Split a message on explicit speaker markers ('Guardian: ...', 'my father says ...')."""
    out: list[tuple[str, str]] = []
    last_end, speaker = 0, default
    for m in SPEAKER_MARK.finditer(text):
        if m.start() > last_end and text[last_end:m.start()].strip():
            out.append((speaker, text[last_end:m.start()]))
        label = (m.group(1) or "").lower()
        if label == "student" or m.group(3):
            speaker = "student"
        else:
            speaker = "guardian"
        last_end = m.end()
    out.append((speaker, text[last_end:]))
    return [(sp, seg) for sp, seg in out if seg.strip()]


def current(s: Session, fld: str) -> list[dict[str, Any]]:
    return [f for f in s.facts if f["field"] == fld and f["status"] in ("current", "conflicting")]


def record(s: Session, fld: str, value: Any, speaker: str, text: str = "", source_type: str | None = None) -> str:
    """Store a fact and apply it to the profile. Returns added | same | superseded | conflict | resolved."""
    now = time.time()
    src = source_type or ("guardian_reported" if speaker == "guardian" else "self_reported")
    fact = {"field": fld, "value": value, "speaker": speaker, "source_type": src, "captured_at": now, "status": "current"}
    existing = current(s, fld)
    conflict = next((c for c in s.conflicts if c["field"] == fld and not c.get("resolved")), None)
    if conflict and re.search(FINAL, text.lower()):
        for f in existing:
            f["status"] = "superseded"
        s.facts.append(fact)
        conflict["resolved"], conflict["resolution"] = True, value
        setattr(s.profile, fld, value)
        return "resolved"
    if not existing or fld not in TRACKED:
        s.facts.append(fact)
        setattr(s.profile, fld, value)
        return "added"
    if any(f["value"] == value for f in existing):
        return "same"
    same_speaker = all(f["speaker"] == speaker for f in existing)
    if same_speaker and re.search(CORRECTION, text.lower()):
        for f in existing:
            f["status"] = "superseded"
        fact["supersedes"] = [f["value"] for f in existing]
        s.facts.append(fact)
        setattr(s.profile, fld, value)
        return "superseded"
    for f in existing:
        f["status"] = "conflicting"
    fact["status"] = "conflicting"
    s.facts.append(fact)
    if conflict:
        conflict["values"].append({"value": value, "speaker": speaker})
    else:
        s.conflicts.append({"field": fld, "values": [{"value": f["value"], "speaker": f["speaker"]} for f in existing] + [{"value": value, "speaker": speaker}],
                            "resolved": False, "raised_at": now})
    setattr(s.profile, fld, None)  # never decide on an unverified, contradicted value
    return "conflict"


def open_conflicts(s: Session) -> list[dict[str, Any]]:
    return [c for c in s.conflicts if not c.get("resolved")]


LABEL = {"marks_12": "Class 12 percentage", "marks_ug": "graduation percentage", "cgpa": "CGPA", "qualification": "qualification", "stream": "stream"}


def conflict_question(c: dict[str, Any], repeat: bool = False) -> str:
    vals = c["values"]
    fmt = lambda v: f"{v['value']:g}%" if isinstance(v["value"], (int, float)) and c["field"] in ("marks_12", "marks_ug") else str(v["value"])  # noqa: E731
    parts = [f"{fmt(v)} ({'from the guardian' if v['speaker'] == 'guardian' else 'from the student'})" for v in vals]
    if len({v["speaker"] for v in vals}) == 1:
        parts = [fmt(v) for v in vals]
    if repeat:
        return f"Before I check that, I need the final {LABEL.get(c['field'], c['field'])} — is it {' or '.join(fmt(v) for v in vals)}?"
    return (f"I have two different figures for the {LABEL.get(c['field'], c['field'])}: {' and '.join(parts)}. "
            "So I don't give you a wrong eligibility answer — which one is on the final mark sheet?")
