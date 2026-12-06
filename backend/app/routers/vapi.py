"""Vapi server URL for the single Tara assistant: tool calls + call events (transcripts, status, end-of-call).

Payload shapes follow docs.vapi.ai: POST {"message": {...}}; tool calls arrive as message.type "tool-calls" with
toolCallList[{id, function:{name, arguments}}]; the reply is {"results": [{"toolCallId", "result"}]}.
There is no transfer or handoff handling — Tara is the only assistant.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from fastapi import APIRouter, Request

from app.engine.memory import Session, VAPI_INDEX, get_session, session_for_vapi
from app.security import verify_vapi
from app.engine import language as L
from app.integrations import tool_registry as R
from app.tools import registry as T

log = logging.getLogger("tara.vapi")
router = APIRouter(prefix="/api/vapi", tags=["vapi"])
MAX_RESULT_CHARS = 3800


def _session(message: dict[str, Any]) -> Session:
    call = message.get("call") or {}
    call_id = str(call.get("id") or "unknown-call")
    if call_id in VAPI_INDEX:
        s = get_session(call_id)
        if s:
            return s
    vv = ((call.get("assistantOverrides") or {}).get("variableValues") or {})
    sid = vv.get("session_id") or (call.get("metadata") or {}).get("session_id")
    s = get_session(sid) if sid else None
    if s is not None:
        s.vapi_call_id, s.channel = call_id, "voice"
        VAPI_INDEX[call_id] = s.id
        return s
    return session_for_vapi(call_id)


def _fit(out: dict[str, Any]) -> str:
    """Serialise a tool result within Vapi's size budget WITHOUT breaking the JSON: drop the bulkiest optional fields
    first, then shorten long strings. The spoken `say` and every safety/assistance field are kept."""
    text = json.dumps(out, default=str, ensure_ascii=False)
    if len(text) <= MAX_RESULT_CHARS:
        return text
    slim = {k: v for k, v in out.items() if k not in ("full_text", "checks", "options", "evidence_ids")}
    text = json.dumps(slim, default=str, ensure_ascii=False)
    limit = 1500
    while len(text) > MAX_RESULT_CHARS and limit >= 200:
        slim = {k: (v[:limit] + "…" if isinstance(v, str) and len(v) > limit and k != "say" else v) for k, v in slim.items()}
        if isinstance(slim.get("say"), str) and len(slim["say"]) > 2400:
            slim["say"] = slim["say"][:2400] + "…"
        text = json.dumps(slim, default=str, ensure_ascii=False)
        limit //= 2
    return text if len(text) <= MAX_RESULT_CHARS else json.dumps({"ok": out.get("ok", True), "say": str(out.get("say", ""))[:2000],
                                                                    "note": "result shortened"}, ensure_ascii=False)


def _selftest(message: dict[str, Any]) -> dict[str, Any] | None:
    """Integration Manager self-test: run the read-only test tool on a throwaway session; nothing is stored."""
    from app.integrations.vapi_manager import SELFTEST_PREFIX, SELFTEST_TOOL
    if not str((message.get("call") or {}).get("id", "")).startswith(SELFTEST_PREFIX):
        return None
    results = []
    for item in message.get("toolCallList") or []:
        name = R.internal_name_for((item.get("function") or {}).get("name"))
        out = T.TOOLS[SELFTEST_TOOL](Session(), {}) if name == SELFTEST_TOOL else {"ok": False, "error": "self-test only"}
        results.append({"toolCallId": item.get("id"), "result": json.dumps({"ok": out.get("ok", True) is not False, "selftest": True})})
    return {"results": results}


def _run_tools(message: dict[str, Any]) -> dict[str, Any]:
    test = _selftest(message)
    if test is not None:
        return test
    s = _session(message)
    results = []
    for item in message.get("toolCallList") or message.get("toolCalls") or []:
        fn = item.get("function") or {}
        name = R.internal_name_for(fn.get("name") or item.get("name")) or (fn.get("name") or item.get("name"))
        args = fn.get("arguments", item.get("arguments")) or {}
        if isinstance(args, str):
            try:
                args = json.loads(args or "{}")
            except ValueError:
                args = {}
        if name not in T.VAPI_TOOLS:
            out: dict[str, Any] = {"ok": False, "error": f"Tool '{name}' is not available to Tara."}
        else:
            if isinstance(args, dict) and isinstance(args.get("message"), str):
                L.update(s, args["message"])
            out = T.run(s, name, args if isinstance(args, dict) else {})
            if isinstance(out, dict) and "language" not in out and s.language != "en":
                out = {**out, **L.voice_hint(s.language)}
        results.append({"toolCallId": item.get("id"), "result": _fit(out)})
    T.run(s, "save_conversation", {})
    return {"results": results}


@router.post("/tools")
async def tools(request: Request) -> dict[str, Any]:
    verify_vapi(request)
    body = await request.json()
    return _run_tools(body.get("message") or body)


@router.post("/events")
async def events(request: Request) -> dict[str, Any]:
    verify_vapi(request)
    body = await request.json()
    m = body.get("message") or body
    kind = str(m.get("type") or "")
    if kind == "tool-calls":
        return _run_tools(m)
    s = _session(m)
    if kind == "transcript" and m.get("transcriptType") == "final" and m.get("transcript"):
        role = "user" if m.get("role") == "user" else "assistant"
        if role == "user":
            L.update(s, m["transcript"])
        s.add(role, m["transcript"], source="vapi")
        if role == "user":
            from app.engine.counsellor import analyse
            analyse(s, m["transcript"])  # keep the structured profile current between tool calls
    elif kind == "status-update" and m.get("status") == "ended":
        s.status, s.ended_at = "completed", time.time()
    elif kind == "end-of-call-report":
        s.status, s.ended_at = "completed", time.time()
        analysis = m.get("analysis") or {}
        T.run(s, "save_call_summary", {"summary": analysis.get("summary"),
                                       "outcome": "human_assistance_requested" if s.assistance_refs else "resolved_by_tara"})
    T.run(s, "save_conversation", {})
    return {"ok": True}
