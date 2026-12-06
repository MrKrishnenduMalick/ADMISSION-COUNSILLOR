"""Staff dashboard API (all endpoints except /api/public/* and /api/knowledge/* require a staff login).

Metrics are computed from persisted records only — conversations, leads, assistance_requests — never hardcoded.
"""

from __future__ import annotations

import time
from collections import Counter
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.config import settings
from app.engine import assistance
from app.engine.memory import SESSIONS
from app.knowledge.catalog import COURSE_BY_ID, COURSES, LATERAL_ENTRY
from app.knowledge.kb import KNOWLEDGE, SCHOLARSHIP_POLICY
from app.knowledge.sources import CONFLICTS, CURRENT_CYCLE, LAST_VERIFIED, SOURCES
from app.security import check_login_rate, client_ip, dashboard_ready, is_admin, issue_token, require_staff, role_for_password
from app.store import store

router = APIRouter(prefix="/api", tags=["dashboard"])


class LoginIn(BaseModel):
    staff_name: str = Field(min_length=2, max_length=60)
    password: str = Field(min_length=1, max_length=200)


class RequestUpdate(BaseModel):
    status: str | None = Field(default=None, pattern="^(pending|in_progress|resolved|closed)$")
    priority: str | None = Field(default=None, pattern="^(high|medium|normal)$")
    assigned_to: str | None = Field(default=None, max_length=80)
    callback_scheduled_at: str | None = Field(default=None, max_length=40)
    note: str | None = Field(default=None, max_length=2000)


# ------------------------------------------------------------------ public
@router.get("/public/config")
def public_config() -> dict[str, Any]:
    from app.integrations.vapi_manager import voice_config
    voice = voice_config() or ({"public_key": settings.vapi_public_key, "assistant_id": settings.vapi_assistant_id, "source": "environment"}
                               if settings.vapi_public_key and settings.vapi_assistant_id else None)
    return {"university": "Adamas University", "agent": "Tara", "cycle": CURRENT_CYCLE,
            "voice": {"available": bool(voice), "public_key": (voice or {}).get("public_key"),
                      "assistant_id": (voice or {}).get("assistant_id"), "source": (voice or {}).get("source")},
            "store": store.kind, "dashboard_auth_configured": dashboard_ready()}


@router.post("/admin/login")
def login(body: LoginIn, request: Request) -> dict[str, Any]:
    if not dashboard_ready():
        raise HTTPException(503, "The staff dashboard is not configured. Set DASHBOARD_PASSWORD and SESSION_SECRET on the server.")
    check_login_rate(client_ip(request))
    role = role_for_password(body.password)
    if not role:
        raise HTTPException(401, "Incorrect password.")
    return issue_token(body.staff_name.strip(), role)


@router.get("/admin/me")
def me(staff: dict[str, Any] = Depends(require_staff)) -> dict[str, Any]:
    return {"staff_name": staff["sub"], "expires_at": staff["exp"], "role": staff.get("role", "staff"),
            "can_manage_integration": is_admin(staff) and not (settings.production and not settings.admin_password)}


# ------------------------------------------------------------------ overview
def _convs() -> list[dict[str, Any]]:
    return [c for c in store.select("conversations", limit=5000) if (c.get("turns") or 0) > 0]


@router.get("/dashboard/overview")
def overview(staff: dict[str, Any] = Depends(require_staff)) -> dict[str, Any]:
    convs = _convs()
    reqs = store.select("assistance_requests", limit=5000)
    wb = store.select("wellbeing_events", limit=20000)   # content-free; aggregated only, never listed per student
    courses = Counter(cid for c in convs for cid in (c.get("courses") or []))
    interests = Counter(i for c in convs for i in ((c.get("profile") or {}).get("interests") or []))
    outcomes = Counter(c.get("outcome") or ("in_progress" if c.get("status") == "active" else "completed_without_summary") for c in convs)
    progress = Counter(c.get("journey_stage") or "not_started" for c in convs)
    by_status = Counter(r.get("status") for r in reqs)
    active = sum(1 for s in SESSIONS.values() if s.status == "active" and any(m["role"] == "user" for m in s.transcript) and time.time() - (s.transcript[-1]["ts"] if s.transcript else 0) < 1800)
    total = len(convs)
    with_req = len({r.get("session_id") for r in reqs})
    return {
        "conversations": total, "active_conversations": active,
        "completed_conversations": sum(1 for c in convs if c.get("status") == "completed"),
        "voice_conversations": sum(1 for c in convs if c.get("channel") == "voice"),
        "leads": store.count("leads"),
        "outcomes": [{"outcome": k, "count": v} for k, v in outcomes.most_common()],
        "decision_progress": [{"next_stage": k, "count": v} for k, v in progress.most_common()],
        "average_progress": round(sum((c.get("journey_progress") or 0) for c in convs) / total, 1) if total else 0,
        "programme_interest": [{"course_id": k, "name": COURSE_BY_ID[k]["name"] if k in COURSE_BY_ID else k, "count": v} for k, v in courses.most_common(10)],
        "student_interests": [{"interest": k, "count": v} for k, v in interests.most_common(10)],
        "wellbeing": {"conversations_with_support": len({e["session_id"] for e in wb}),
                      "safety_responses": len({e["session_id"] for e in wb if e.get("risk") in ("high", "imminent")}),
                      "information_only": len({e["session_id"] for e in wb if e.get("path") == "information"}),
                      "callbacks_requested": sum(1 for r in reqs if r.get("reason_code") == "wellbeing_support")},
        "assistance": {"total": len(reqs), "pending": by_status.get("pending", 0), "in_progress": by_status.get("in_progress", 0),
                       "resolved": by_status.get("resolved", 0), "closed": by_status.get("closed", 0),
                       "unassigned": sum(1 for r in reqs if not r.get("assigned_to") and r.get("status") in ("pending", "in_progress")),
                       "high_priority_open": sum(1 for r in reqs if r.get("priority") == "high" and r.get("status") in ("pending", "in_progress")),
                       "notification_delivered": sum(1 for r in reqs if r.get("notification_status") == "delivered"),
                       "callbacks_scheduled": sum(1 for r in reqs if r.get("callback_scheduled_at")),
                       "share_of_conversations": round(100 * with_req / total, 1) if total else 0},
        "store": store.health(),
    }


# ------------------------------------------------------------------ conversations
def _matches(q: str | None, *values: Any) -> bool:
    if not q:
        return True
    needle = q.casefold().strip()
    return any(needle in str(v).casefold() for v in values if v)


@router.get("/dashboard/conversations")
def conversations(limit: int = Query(100, le=500), q: str | None = Query(None, max_length=80),
                  channel: str | None = Query(None, pattern="^(text|voice)$"), status: str | None = Query(None, pattern="^(active|completed)$"),
                  staff: dict[str, Any] = Depends(require_staff)) -> list[dict[str, Any]]:
    summaries = {r.get("session_id"): r for r in store.select("conversation_summaries", limit=5000) if r.get("id") == r.get("session_id")}
    out = []
    rows = [r for r in _convs() if (not channel or r.get("channel") == channel) and (not status or r.get("status") == status)]
    if q:
        rows = [r for r in rows if _matches(q, r["id"], (r.get("profile") or {}).get("name"), (summaries.get(r["id"]) or {}).get("summary"),
                                            " ".join(COURSE_BY_ID[c]["name"] for c in (r.get("courses") or []) if c in COURSE_BY_ID),
                                            " ".join(r.get("assistance_refs") or []))]
    for r in rows[:limit]:
        sm = summaries.get(r["id"]) or {}
        out.append({"id": r["id"], "channel": r.get("channel"), "status": r.get("status"), "turns": r.get("turns"), "started_at": r.get("started_at"),
                    "ended_at": r.get("ended_at"), "name": (r.get("profile") or {}).get("name"),
                    "courses": [COURSE_BY_ID[c]["name"] for c in (r.get("courses") or []) if c in COURSE_BY_ID][:3],
                    "summary": sm.get("summary"), "outcome": sm.get("outcome") or r.get("outcome"),
                    "journey_progress": r.get("journey_progress"), "next_stage": r.get("journey_stage"), "assistance_refs": r.get("assistance_refs") or []})
    return out


@router.get("/dashboard/conversations/{cid}")
def conversation(cid: str, staff: dict[str, Any] = Depends(require_staff)) -> dict[str, Any]:
    rows = store.select("conversations", {"id": cid}, limit=1)
    if not rows:
        raise HTTPException(404, "Not found")
    r = dict(rows[0])
    r.pop("state", None)
    prof = dict(r.get("profile") or {})
    if prof.get("course_interest"):
        prof["course_interest"] = [COURSE_BY_ID[c]["name"] if c in COURSE_BY_ID else c for c in prof["course_interest"]]
    summ = store.select("conversation_summaries", {"session_id": cid}, limit=10)
    summ.sort(key=lambda x: 0 if x.get("id") == cid else 1)
    reqs = [assistance.public_view(x, staff=True) for x in store.select("assistance_requests", {"session_id": cid}, limit=20)]
    tools = store.select("tool_logs", {"session_id": cid}, limit=300, order="created_at.asc")
    traces = store.select("decision_traces", {"session_id": cid}, limit=100, order="created_at.asc")
    return {**r, "profile": prof, "summaries": summ, "assistance_requests": reqs, "decision_traces": traces,
            "tool_logs": [{"tool": t.get("tool_name"), "ok": t.get("success"), "ms": t.get("duration_ms"), "args": t.get("arguments")} for t in tools]}


# ------------------------------------------------------------------ tool logs
@router.get("/dashboard/tool-logs")
def tool_logs(tool: str | None = Query(None, max_length=80), outcome: str | None = Query(None, pattern="^(ok|failed)$"),
              session: str | None = Query(None, max_length=80), limit: int = Query(200, le=1000),
              staff: dict[str, Any] = Depends(require_staff)) -> dict[str, Any]:
    """Every tool call Tara made (voice and text). Arguments are stored already redacted; wellbeing text never reaches here."""
    rows = store.select("tool_logs", limit=5000)
    stats: dict[str, dict[str, Any]] = {}
    for r in rows:
        st = stats.setdefault(r.get("tool_name") or "?", {"tool": r.get("tool_name"), "calls": 0, "failed": 0, "total_ms": 0.0})
        st["calls"] += 1
        st["failed"] += 0 if r.get("success", True) else 1
        st["total_ms"] += float(r.get("duration_ms") or 0)
    summary = sorted(({"tool": v["tool"], "calls": v["calls"], "failed": v["failed"], "avg_ms": round(v["total_ms"] / v["calls"], 1)}
                      for v in stats.values()), key=lambda x: -x["calls"])
    if tool:
        rows = [r for r in rows if r.get("tool_name") == tool]
    if outcome:
        rows = [r for r in rows if bool(r.get("success", True)) == (outcome == "ok")]
    if session:
        rows = [r for r in rows if str(r.get("session_id", "")).startswith(session)]
    items = [{"id": r.get("id"), "created_at": r.get("created_at"), "session_id": r.get("session_id"), "tool": r.get("tool_name"),
              "ok": r.get("success", True), "ms": r.get("duration_ms"), "args": r.get("arguments"),
              "error": (r.get("result") or {}).get("error") if isinstance(r.get("result"), dict) else None} for r in rows[:limit]]
    return {"items": items, "matched": len(rows), "summary": summary, "total": sum(v["calls"] for v in stats.values())}


# ------------------------------------------------------------------ human assistance queue
@router.get("/dashboard/requests")
def list_requests(status: str | None = Query(None, pattern="^(pending|in_progress|resolved|closed|open)$"),
                  priority: str | None = Query(None, pattern="^(high|medium|normal)$"), q: str | None = Query(None, max_length=80),
                  staff: dict[str, Any] = Depends(require_staff)) -> list[dict[str, Any]]:
    rows = store.select("assistance_requests", limit=2000)
    if q:
        digits = "".join(ch for ch in q if ch.isdigit())
        rows = [r for r in rows if _matches(q, r.get("reference"), r.get("student_name"), r.get("reason_code"), r.get("assigned_to"))
                or (len(digits) >= 4 and str(r.get("phone") or "").endswith(digits))]
    if status == "open":
        rows = [r for r in rows if r.get("status") in ("pending", "in_progress")]
    elif status:
        rows = [r for r in rows if r.get("status") == status]
    if priority:
        rows = [r for r in rows if r.get("priority") == priority]
    rank = {"high": 0, "medium": 1, "normal": 2}
    rows.sort(key=lambda r: (r.get("status") not in ("pending", "in_progress"), rank.get(r.get("priority"), 3), str(r.get("created_at"))))
    return [assistance.public_view(r, staff=True) for r in rows]


@router.get("/dashboard/requests/{ref}")
def get_request(ref: str, staff: dict[str, Any] = Depends(require_staff)) -> dict[str, Any]:
    rows = store.select("assistance_requests", {"reference": ref.upper()}, limit=1)
    if not rows:
        raise HTTPException(404, "Request not found")
    r = rows[0]
    events = store.select("assistance_request_events", {"request_id": r["id"]}, limit=200, order="created_at.asc")
    notes = store.select("assistance_request_notes", {"request_id": r["id"]}, limit=200, order="created_at.asc")
    previous = [assistance.public_view(x, staff=True) for x in store.select("assistance_requests", {"phone_hash": r.get("phone_hash")}, limit=20)
                if x["id"] != r["id"]] if r.get("phone_hash") else []
    conv = store.select("conversations", {"id": r.get("session_id")}, limit=1)
    summ = store.select("conversation_summaries", {"id": r.get("session_id")}, limit=1)
    c = conv[0] if conv else {}
    transcript = [{k: v for k, v in m.items() if k != "fp"} for m in (c.get("transcript") or []) if not m.get("hidden")][-30:]
    return {"request": assistance.public_view(r, staff=True), "events": events, "notes": notes, "previous_requests": previous,
            "conversation": {"id": c.get("id"), "channel": c.get("channel"), "started_at": c.get("started_at"), "summary": (summ[0] if summ else {}).get("summary"),
                             "journey_stage": c.get("journey_stage"), "transcript": transcript},
            "next_recommended_action": _next_action(r)}


def _next_action(r: dict[str, Any]) -> str:
    if r.get("status") == "resolved":
        return "Resolved — no action needed."
    if r.get("status") == "closed":
        return "Closed — reopen only if the student contacts again."
    if r.get("priority") == "high":
        return "High priority (welfare). Contact the student today and involve the appropriate university cell."
    if not r.get("assigned_to"):
        return "Assign a team member."
    if not r.get("callback_scheduled_at"):
        return "Call the student in their preferred window and record the scheduled callback time."
    return "Complete the callback, then add a note and mark the request resolved."


@router.post("/dashboard/requests/{ref}/notify")
def retry_notify(ref: str, staff: dict[str, Any] = Depends(require_staff)) -> dict[str, Any]:
    res = assistance.retry_notification(ref.upper(), staff["sub"])
    if not res["ok"] and res.get("code"):
        raise HTTPException(res["code"], res["error"])
    return res


@router.patch("/dashboard/requests/{ref}")
def update_request(ref: str, body: RequestUpdate, staff: dict[str, Any] = Depends(require_staff)) -> dict[str, Any]:
    res = assistance.update_request(ref.upper(), body.model_dump(exclude_unset=True), staff["sub"])
    if not res["ok"]:
        raise HTTPException(res.get("code", 400), res["error"])
    return res


# ------------------------------------------------------------------ knowledge (public, no personal data)
@router.get("/knowledge/courses")
def courses() -> list[dict[str, Any]]:
    return [{k: c[k] for k in ("id", "name", "school", "level", "duration_years", "fee_first_sem", "fee_total", "interest_tags", "career_paths", "offering_status")}
            | {"eligibility": c["eligibility"]["official_text"], "eligibility_published": c["eligibility"]["published"], "entrance": c["eligibility"]["entrance_any"],
               "fee_cycle": c.get("fee_cycle")}
            for c in COURSES]


@router.get("/knowledge/items")
def knowledge() -> dict[str, Any]:
    return {"items": KNOWLEDGE, "scholarship_policy": SCHOLARSHIP_POLICY, "lateral_entry": LATERAL_ENTRY, "sources": SOURCES, "conflicts": CONFLICTS,
            "cycle": CURRENT_CYCLE, "last_verified": LAST_VERIFIED, "status_counts": Counter(x["verification_status"] for x in KNOWLEDGE)}
