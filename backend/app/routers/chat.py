"""Student-facing conversation API (typed chat; also used by the web voice client for live state)."""

from __future__ import annotations

import logging
import time
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.store import StoreUnavailable
from app.engine import journey
from app.engine.counsellor import AGENT_NAME, assistance_state, handle_message
from app.engine.facts import open_conflicts
from app.engine.memory import SESSIONS, VAPI_INDEX, get_session, new_session
from app.knowledge.catalog import COURSE_BY_ID
from app.security import mask_phone
from app.tools import registry as T

log = logging.getLogger("tara.chat")
router = APIRouter(prefix="/api/sessions", tags=["sessions"])

GREETING = (f"Hello! I'm {AGENT_NAME}, the AI admission counsellor for Adamas University. I can help you find the right programme, "
            "check eligibility, fees and scholarships, and plan your next steps. Are you a student or a parent, and what would you like help with?")


class StartIn(BaseModel):
    channel: str = Field(default="text", pattern="^(text|voice)$")
    resume_id: str | None = Field(default=None, max_length=64)


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class LinkIn(BaseModel):
    vapi_call_id: str = Field(min_length=3, max_length=128)


def _display_profile(s) -> dict[str, Any]:
    p = s.profile.known()
    if p.get("course_interest"):
        p["course_interest"] = [COURSE_BY_ID[c]["name"] if c in COURSE_BY_ID else "B.Tech" for c in p["course_interest"]]
    if p.get("preferences"):
        p["preferences"] = {k: [COURSE_BY_ID[c]["name"] if c in COURSE_BY_ID else "B.Tech" for c in v] for k, v in p["preferences"].items()}
    return p


def view(s) -> dict[str, Any]:
    from app.engine import wellbeing as W
    transcript = [{k: v for k, v in m.items() if k != "fp"} for m in s.transcript if not m.get("hidden")][-80:]
    return {"session_id": s.id, "continue_code": s.id, "channel": s.channel, "vapi_call_id": s.vapi_call_id, "status": s.status,
            "agent": "tara", "profile": _display_profile(s), "transcript": transcript, "recommended_courses": s.recommended_courses,
            "eligibility_checks": s.eligibility_checks[-6:], "tool_calls": s.tool_calls[-25:], "assistance": assistance_state(s),
            "journey": s.journey or journey.update(s), "roadmap": s.roadmap, "conflicts": open_conflicts(s),
            "wellbeing": W.public_state(s, None),
            "started_at": s.started_at, "duration_seconds": round((s.ended_at or time.time()) - s.started_at), "resumed_from": s.resumed_from}


@router.post("")
def start(body: StartIn) -> dict[str, Any]:
    if body.resume_id:
        old = get_session(body.resume_id)
        if old is not None:
            old.status = "active"
            if old.transcript and old.transcript[-1].get("event") != "resumed":
                name = f", {old.profile.name}" if old.profile.name else ""
                topic = ""
                if old.focus_course and old.focus_course in COURSE_BY_ID:
                    topic = f" Last time we were looking at {COURSE_BY_ID[old.focus_course]['name']}."
                old.add("assistant", f"Welcome back{name}!{topic} We can carry on from where we left off — what would you like to do next?", event="resumed")
            T.run(old, "save_conversation", {})
            return {**view(old), "resumed": True}
    s = new_session(body.channel)
    if body.channel == "text":
        s.add("assistant", GREETING)
    T.run(s, "save_conversation", {})
    return {**view(s), "greeting": GREETING if body.channel == "text" else None, "resumed": False}


@router.post("/{sid}/messages")
def message(sid: str, body: MessageIn) -> dict[str, Any]:
    s = get_session(sid)
    if s is None:
        raise HTTPException(404, "This conversation wasn't found. Start a new one.")
    if s.status == "completed":
        s.status = "active"
    text = body.text.strip()
    try:
        out = handle_message(s, text)
    except StoreUnavailable:
        raise
    except Exception:  # noqa: BLE001 — never lose the student's turn silently
        log.exception("engine failure in session %s", sid[:6])
        msg = ("Sorry — something went wrong on my side while working that out. Could you ask again, perhaps in a different way? "
               "You can also reach admissions on 1800 419 7423.")
        s.add("assistant", msg, event="error")
        T.run(s, "save_conversation", {})
        out = {"session_id": s.id, "replies": [{"agent": "tara", "text": msg}], "error": True, "intents": [], "trees": [], "tools_used": [],
               "decision_path": [], "profile": s.profile.known(), "assistance": assistance_state(s), "journey": s.journey, "result": None}
    return {**out, "state": view(s)}


@router.get("/{sid}")
def get(sid: str) -> dict[str, Any]:
    s = get_session(sid)
    if s is None:
        raise HTTPException(404, "Conversation not found")
    return view(s)


@router.post("/{sid}/link-vapi")
def link_vapi(sid: str, body: LinkIn) -> dict[str, Any]:
    s = get_session(sid)
    if s is None:
        raise HTTPException(404, "Conversation not found")
    existing = get_session(body.vapi_call_id)
    if existing and existing.id != s.id:
        # Vapi's webhooks arrived first: fold that state into this session
        s.transcript = s.transcript + [m for m in existing.transcript if m not in s.transcript]
        if not s.profile.known() or len(existing.profile.known()) > len(s.profile.known()):
            s.profile = existing.profile
        s.facts += existing.facts
        s.tool_calls += existing.tool_calls
        s.assistance_refs += [r for r in existing.assistance_refs if r not in s.assistance_refs]
        SESSIONS.pop(existing.id, None)
    s.vapi_call_id = body.vapi_call_id
    s.channel = "voice"
    VAPI_INDEX[body.vapi_call_id] = s.id
    T.run(s, "save_conversation", {})
    return view(s)


@router.post("/{sid}/end")
def end(sid: str) -> dict[str, Any]:
    s = get_session(sid)
    if s is None:
        raise HTTPException(404, "Conversation not found")
    s.status, s.ended_at = "completed", time.time()
    summ = T.run(s, "save_call_summary", {})
    T.run(s, "save_conversation", {})
    return {**view(s), "summary": summ.get("summary"), "outcome": summ.get("outcome")}


@router.get("/{sid}/assistance/{ref}")
def assistance_status(sid: str, ref: str) -> dict[str, Any]:
    """A student can see their own request's status (contact details masked)."""
    from app.engine.assistance import public_view
    from app.store import store
    s = get_session(sid)
    if s is None or ref.upper() not in s.assistance_refs:
        raise HTTPException(404, "Request not found for this conversation")
    rows = store.select("assistance_requests", {"reference": ref.upper()}, limit=1)
    if not rows:
        raise HTTPException(404, "Request not found")
    v = public_view(rows[0])
    v["phone"] = mask_phone(rows[0].get("phone"))
    return v
