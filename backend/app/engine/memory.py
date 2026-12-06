"""Session memory: structured student profile, provenance facts and conversation state (Part 9).

Sessions live in memory for speed and are written to Supabase (conversations.state) on every turn, so a
session can be rehydrated after a restart or when a returning student continues an earlier conversation.
"""

from __future__ import annotations

import logging
import secrets
import time
from dataclasses import asdict, dataclass, field, fields
from typing import Any

log = logging.getLogger("tara.memory")


@dataclass
class StudentProfile:
    name: str | None = None
    user_type: str = "student"           # student | parent | applicant | existing_student | other
    qualification: str | None = None     # class12 | graduate | diploma | postgraduate
    board: str | None = None
    stream: str | None = None            # science | commerce | arts
    subjects: list[str] = field(default_factory=list)
    missing_subjects: list[str] = field(default_factory=list)
    marks_12: float | None = None
    marks_ug: float | None = None
    subject_marks: dict[str, float] = field(default_factory=dict)
    cgpa: float | None = None
    ug_degree: str | None = None
    passing_year: int | None = None
    gap_years: float | None = None
    interests: list[str] = field(default_factory=list)
    interest_focus: str | None = None    # clarified sub-direction, e.g. "ai", "software", "cybersecurity"
    career_goal: str | None = None
    budget: dict[str, Any] | None = None
    location: str | None = None
    course_interest: list[str] = field(default_factory=list)
    entrance: dict[str, float] = field(default_factory=dict)
    open_schooling: bool = False
    failed_subject: bool = False
    adamas_internal: bool | None = None  # Adamas graduate (matters for MBA fixed scholarships)
    concerns: list[str] = field(default_factory=list)
    emotional_state: str = "neutral"
    admission_stage: str = "exploring"   # exploring | shortlisting | deciding | applying | applied
    preferences: dict[str, list[str]] = field(default_factory=dict)  # speaker -> course ids / interests
    contact_consent: bool | None = None
    do_not_contact: bool = False

    def known(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v not in (None, [], {}, False, "")}


@dataclass
class Session:
    id: str = field(default_factory=lambda: secrets.token_hex(12))
    channel: str = "text"                # text | voice
    vapi_call_id: str | None = None
    current_agent: str = "tara"          # single assistant; kept for API compatibility
    started_at: float = field(default_factory=time.time)
    ended_at: float | None = None
    profile: StudentProfile = field(default_factory=StudentProfile)
    facts: list[dict[str, Any]] = field(default_factory=list)          # provenance facts (engine/facts.py)
    conflicts: list[dict[str, Any]] = field(default_factory=list)      # unresolved contradictions
    transcript: list[dict[str, Any]] = field(default_factory=list)
    answered_topics: list[str] = field(default_factory=list)
    recommended_courses: list[str] = field(default_factory=list)
    eligibility_checks: list[dict[str, Any]] = field(default_factory=list)
    objections: list[str] = field(default_factory=list)
    unresolved: dict[str, int] = field(default_factory=dict)
    specialist_requests: int = 0         # count of explicit requests for a human (name kept for compatibility)
    exception_requests: int = 0
    assistance: dict[str, Any] | None = None                            # live human-assistance collection flow
    assistance_refs: list[str] = field(default_factory=list)           # references created in this session
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    last_question: str | None = None
    last_question_slot: str | None = None
    last_tree: str | None = None
    focus_course: str | None = None
    last_shortlist: list[str] = field(default_factory=list)   # the most recent recommendation order (top first)
    journey: dict[str, Any] = field(default_factory=dict)
    roadmap: dict[str, Any] | None = None
    resumed_from: str | None = None
    wellbeing: dict[str, Any] = field(default_factory=dict)            # wellbeing mode/offers (no disclosures are kept here)
    pending_offer: dict[str, Any] | None = None   # an offer Tara made that the next message may answer (e.g. hostel call back)
    language: str = "en"                 # en | hi | hinglish — the language Tara replies in (engine/language.py)
    language_note: bool = False          # the one-time "details in English" note has been shown
    status: str = "active"               # active | completed
    outcome: str | None = None

    def add(self, role: str, text: str, private: bool | None = None, **meta: Any) -> dict[str, Any]:
        """Append to the transcript. Private wellbeing disclosures (and Tara's reply to them) are never stored as text:
        only a placeholder and a keyed fingerprint (to recognise a duplicate of the same utterance) are kept."""
        from app.engine import wellbeing as W
        if private is None:
            if role == "user":
                private = W.is_private(text)
            else:
                last_user = next((m for m in reversed(self.transcript) if m["role"] == "user"), None)
                private = bool(last_user and last_user.get("private"))
        entry: dict[str, Any] = {"role": role, "agent": "tara" if role == "assistant" else None, "text": text, "ts": time.time(), **meta}
        if private:
            entry.update(text=W.USER_PLACEHOLDER if role == "user" else W.REPLY_PLACEHOLDER, private=True)
            if role == "user":
                entry["fp"] = W.fingerprint(text)
        self.transcript.append(entry)
        return entry

    def make_private(self, role: str = "user", raw: str | None = None) -> None:
        """Retroactively redact the latest entry of `role` (used when the engine recognises a disclosure the quick check missed)."""
        from app.engine import wellbeing as W
        for m in reversed(self.transcript):
            if m["role"] == role:
                if not m.get("private"):
                    m.update(text=W.USER_PLACEHOLDER if role == "user" else W.REPLY_PLACEHOLDER, private=True)
                    if role == "user" and raw:
                        m["fp"] = W.fingerprint(raw)
                return

    def had_private(self) -> bool:
        """True if this conversation ever touched on wellbeing — even after the student asked Tara to forget it."""
        return any(m.get("private") for m in self.transcript) or bool(self.wellbeing)

    def user_messages(self) -> list[str]:
        return [m["text"] for m in self.transcript if m["role"] == "user" and not m.get("private")]

    def top_recommendation(self) -> str | None:
        """The programme a follow-up like 'what are the fees?' refers to: the top of the latest shortlist."""
        if self.last_shortlist:
            return self.last_shortlist[0]
        return self.recommended_courses[0] if self.recommended_courses else None

    def snapshot(self) -> dict[str, Any]:
        d = asdict(self)
        d["tool_calls"] = d["tool_calls"][-50:]
        return d

    @classmethod
    def from_snapshot(cls, d: dict[str, Any]) -> "Session":
        allowed = {f.name for f in fields(cls)}
        data = {k: v for k, v in d.items() if k in allowed}
        prof = data.pop("profile", {}) or {}
        pf = {f.name for f in fields(StudentProfile)}
        s = cls(**data)
        s.profile = StudentProfile(**{k: v for k, v in prof.items() if k in pf})
        return s


SESSIONS: dict[str, Session] = {}
VAPI_INDEX: dict[str, str] = {}   # vapi call id -> session id


def new_session(channel: str = "text") -> Session:
    s = Session(channel=channel)
    SESSIONS[s.id] = s
    return s


def _rehydrate(key: str) -> Session | None:
    """Load a session from the persistent store (after a restart, or for a returning student)."""
    from app.store import store  # local import: store imports config only

    rows = store.select("conversations", {"id": key}, limit=1) or store.select("conversations", {"vapi_call_id": key}, limit=1)
    if not rows or not rows[0].get("state"):
        return None
    try:
        s = Session.from_snapshot(rows[0]["state"])
    except Exception as e:  # noqa: BLE001 — a corrupt snapshot must not break the request
        log.warning("could not rehydrate session %s: %s", key[:6], e)
        return None
    SESSIONS[s.id] = s
    if s.vapi_call_id:
        VAPI_INDEX[s.vapi_call_id] = s.id
    return s


def get_session(sid: str | None) -> Session | None:
    if not sid:
        return None
    if sid in SESSIONS:
        return SESSIONS[sid]
    if sid in VAPI_INDEX:
        return SESSIONS.get(VAPI_INDEX[sid])
    return _rehydrate(sid)


def session_for_vapi(call_id: str) -> Session:
    s = get_session(call_id)
    if s is None:
        s = new_session("voice")
        s.vapi_call_id = call_id
        VAPI_INDEX[call_id] = s.id
    return s
