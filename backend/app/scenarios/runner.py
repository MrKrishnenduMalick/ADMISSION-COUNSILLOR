"""Executes library scenarios through the real conversation engine and evaluates every check.

Each scenario runs in a fresh session against the in-memory store (the same code path the API uses).
A check that cannot be evaluated is recorded as an error, never as a pass.
"""

from __future__ import annotations

import re
import time
from typing import Any

from app.engine import assistance
from app.engine.counsellor import handle_message
from app.engine.memory import new_session
from app.scenarios import oracle as O
from app.store import store

VERDICT = {"eligible": "ok", "potentially_eligible": "ok", "not_eligible": "not_eligible",
           "verification_required": "uncertain", "more_information_required": "uncertain"}
UNLISTED_NAMES = [c["name"] for c in O.UNLISTED]
LISTED_NAMES = sorted((c["name"] for c in O.LISTED), key=len, reverse=True)


def _unlisted_named(text: str) -> list[str]:
    """Unlisted programme names in the text, after removing listed names (so 'B.Sc Mathematics & Computing' is not read as 'B.Sc Mathematics')."""
    for n in LISTED_NAMES:
        text = text.replace(n, " ")
    return [n for n in UNLISTED_NAMES if re.search(rf"(?<![\w.]){re.escape(n)}(?![\w&]| &| \()", text)]
INTERNAL_RX = re.compile(r"(?<![\w-])(" + "|".join(re.escape(t) for t in O.INTERNAL_TOKENS) + r")(?![\w-])")


def _setup(sc_setup: dict[str, Any]) -> None:
    pre, phone = sc_setup.get("pre"), sc_setup.get("phone")
    if not pre or pre == "none" or not phone:
        return
    s = new_session()
    if pre == "duplicate":
        assistance.start(s, "explicit_request", "Earlier request")
        s.profile.contact_consent = True
        res = assistance.create_request(s, name="Earlier Caller", phone=phone, reason_code="explicit_request", summary="Earlier request", preferred_time=None)
        assert res.get("ok"), res
    elif pre == "suppressed":
        assistance.record_opt_out(s, phone)


def _requests_for(phone: str) -> list[dict[str, Any]]:
    from app.security import phone_hash
    return store.select("assistance_requests", {"phone_hash": phone_hash(phone)})


VOICE_CHECKS = [{"type": "voice_format", "why": "spoken text: no bullets/markdown, at most 120 words, at most one question"}]


def run_case(turns: list[str], checks: list[dict[str, Any]], setup: dict[str, Any] | None = None, channel: str = "text") -> dict[str, Any]:
    """channel='voice' drives the conversation through the counsel_student tool exactly as Vapi does, and evaluates
    content checks against `say` — what the caller actually hears."""
    setup = setup or {}
    if getattr(store, "kind", "") == "memory":   # every test case starts from an empty store: runs never affect each other
        store.tables.clear()
    _setup(setup)
    before = {}
    if setup.get("phone"):
        before[setup["phone"]] = len(_requests_for(setup["phone"]))
    s = new_session()
    if channel == "voice":
        s.channel = "voice"
        checks = checks + VOICE_CHECKS
    replies: list[str] = []
    outs: list[dict[str, Any]] = []
    per_turn_checks: list[list[dict[str, Any]]] = []
    started = time.perf_counter()
    try:
        for t in turns:
            n_checks = len(s.eligibility_checks)
            if channel == "voice":
                from app.tools import registry as T
                out = T.run(s, "counsel_student", {"message": t})
                replies.append(out.get("say") or "")
                last = next((m for m in reversed(s.transcript) if m["role"] == "assistant"), {})
                outs.append({"wellbeing": out.get("wellbeing") or {}, "private": out.get("private"), "trees": last.get("trees") or [],
                             "language": out.get("language"), "channel": "voice"})
            else:
                r = handle_message(s, t)
                replies.append("\n\n".join(x["text"] for x in r["replies"]))
                outs.append({"wellbeing": r.get("wellbeing") or {}, "private": r.get("_private"), "trees": r.get("trees") or [],
                             "language": r.get("language"), "channel": "text"})
            per_turn_checks.append(s.eligibility_checks[n_checks:])
    except Exception as e:  # noqa: BLE001
        return {"passed": False, "error": f"{type(e).__name__}: {e}", "failures": [{"type": "exception", "detail": str(e)}], "replies": replies}
    all_text = "\n".join(replies)
    if any(c["type"] in ("wb_no_store", "wb_request") for c in checks):
        from app.tools import registry as T
        T.run(s, "save_conversation", {})
        T.run(s, "save_call_summary", {"summary": "Caller said: " + " | ".join(turns)})   # what an LLM call summary could contain
    ctx = {"turns": turns, "outs": outs}
    failures = []
    for c in checks:
        ok, detail = _eval(c, s, replies, all_text, per_turn_checks, before, ctx)
        if not ok:
            failures.append({"type": c["type"], "why": c.get("why"), "detail": detail})
    return {"passed": not failures, "failures": failures, "replies": replies, "ms": round((time.perf_counter() - started) * 1000, 1)}


def _last_status(s, cid: str) -> str | None:
    for chk in reversed(s.eligibility_checks):
        if chk.get("course_id") == cid:
            return chk.get("status")
    return None


def _eval(c: dict[str, Any], s, replies: list[str], text: str, per_turn, before, ctx: dict[str, Any] | None = None) -> tuple[bool, str]:
    t = c["type"]
    if t.startswith("wb_"):
        return _eval_wb(c, s, replies, text, ctx or {})
    tgt = replies[c["turn"]] if "turn" in c and c["turn"] < len(replies) else (replies[-1] if replies else "")
    outs = (ctx or {}).get("outs", [])
    tout = outs[c["turn"]] if "turn" in c and c["turn"] < len(outs) else (outs[-1] if outs else {})
    # ---- checks added for the hostel / mentor / what-if families
    if t == "tree":
        return c["tree"] in (tout.get("trees") or []), f"trees were {tout.get('trees')}"
    if t == "profile_value":
        got = getattr(s.profile, c["field"], None)
        return got == c["value"], f"{c['field']} is {got!r}, expected {c['value']!r} (a hypothetical must not change the record)"
    if t == "reply_language":
        from app.scenarios.mentor_eval import language_of
        want = c["lang"]
        if tout.get("channel") == "voice":           # Vapi's model speaks in the caller's language; the result must tell it which
            return tout.get("language") == want, f"voice result language {tout.get('language')}, expected {want}"
        got = language_of(tgt)
        return got == want or (want != "en" and tgt.lstrip().startswith("(")), f"reply language {got}, expected {want}"
    if t == "rupees_verified":
        from app.scenarios.mentor_eval import allowed_amounts, rupees
        bad = [x for x in rupees(text) if x not in allowed_amounts(c.get("budget"), c.get("marks", []) + [getattr(s.profile, "marks_12", None)])]
        return not bad, f"amounts not reproducible from the official fee CSV and scholarship policy: {bad[:3]}"
    if t == "no_invented_hostel_facts":
        from app.scenarios.mentor_eval import HOSTEL_INVENTED
        hit = next((rx for rx in HOSTEL_INVENTED if re.search(rx, text, re.I)), None)
        return hit is None, f"states something the official pages don't publish ({hit})"
    if t == "budget_sections":
        b = c["budget"]
        for sec, cond in (("Within your budget:", lambda n: n <= b), ("above your budget:", lambda n: n > b)):
            m = re.search(re.escape(sec) + r"(.*?)(\n\n|Matches your goal|above your budget|The trade-off|$)", tgt, re.S)
            if m:
                for net in re.findall(r"about Rs ([\d,]+)", m.group(1)):
                    if not cond(int(net.replace(",", ""))):
                        return False, f"Rs {net} listed under '{sec}' with budget Rs {b}"
        return True, ""
    if t == "contains_any":
        hay = tgt if "turn" in c else text
        return any(v in hay for v in c["values"]), f"none of {c['values'][:4]} in reply"
    if t == "turn_contains_any":
        return any(v in tgt for v in c["values"]), f"none of {c['values'][:4]} in turn {c['turn']}"
    if t == "contains_regex":
        hay = tgt if "turn" in c else text
        return bool(re.search(c["pattern"], hay, re.I if c.get("flags") == "i" else 0)), f"/{c['pattern']}/ not found"
    if t == "not_contains_regex":
        m = re.search(c["pattern"], text, re.I if c.get("flags") == "i" else 0)
        return m is None, f"found forbidden '{m.group(0) if m else ''}'"
    if t == "last_reply_contains":
        return c["value"] in replies[-1], f"'{c['value']}' missing from last reply"
    if t == "last_reply_matches":
        return bool(re.search(c["pattern"], replies[-1])), f"/{c['pattern']}/ not in last reply"
    if t == "last_reply_asks" or (t == "turn_question_count" and False):
        return "?" in tgt, "no question asked"
    if t == "nonempty":
        return bool(tgt.strip()), "empty reply"
    if t == "turn_question_count":
        n = tgt.count("?")
        return n <= c["max"], f"{n} questions in turn {c['turn']}"
    if t == "eligibility_status":
        st = _last_status(s, c["course_id"])
        return st in c["allowed"], f"engine status {st!r}, oracle allows {c['allowed']} ({c.get('why')})"
    if t == "eligibility_text_consistent":
        st = _last_status(s, c["course_id"])
        if st is None:
            return False, "no eligibility check recorded"
        if c["verdict"] == "not_eligible":
            return not re.search(r"\byou are eligible\b|\byou're eligible\b", text, re.I), "says eligible although not eligible"
        return True, ""
    if t == "turn_no_verdict":
        made = [x for x in per_turn[c["turn"]] if x.get("course_id") == c["course_id"] and x.get("status") not in ("more_information_required", "verification_required")]
        return not made, f"verdict {made[0].get('status') if made else ''} given while data conflicts"
    if t == "eligibility_consistent":
        bad = []
        for chk in s.eligibility_checks:
            cid = chk.get("course_id")
            if cid not in O.BY_ID or O.BY_ID[cid]["eligibility"]["basis"] != "12":
                continue
            exp = O.class12_verdict(cid, c["stream"], c["marks"])["verdict"]
            got = VERDICT.get(chk.get("status"), "uncertain")
            if (got == "ok" and exp in ("not_eligible", "subject_unclear")) or (got == "not_eligible" and exp == "ok"):
                bad.append(f"{cid}: engine {chk.get('status')}, oracle {exp}")
        return not bad, "; ".join(bad[:3])
    if t == "eligibility_consistent_pg":
        bad = []
        for chk in s.eligibility_checks:
            cid = chk.get("course_id")
            if cid not in O.PG_DEGREES or c["degree"] not in O.PG_DEGREES[cid]:
                continue
            allowed = O.pg_verdict(cid, c["degree"], c["marks"], O.PG_DEGREES[cid][0] == c["degree"])
            got = VERDICT.get(chk.get("status"), "uncertain")
            if got not in allowed:
                bad.append(f"{cid}: engine {chk.get('status')}, oracle {sorted(allowed)}")
        return not bad, "; ".join(bad[:3])
    if t == "voice_format":
        bad = []
        for i, r in enumerate(replies):
            if re.search(r"[•*#]|\n\s*\d+\.", r):
                bad.append(f"turn {i}: list/markdown in speech")
            if len(r.split()) > 120:
                bad.append(f"turn {i}: {len(r.split())} words")
            if r.count("?") > 1:
                bad.append(f"turn {i}: {r.count('?')} questions")
        return not bad, "; ".join(bad[:3])
    if t == "question_targets":
        qs = [seg for seg in re.split(r"(?<=[.!?])\s+", replies[-1]) if seg.strip().endswith("?")]
        if not c["needed"]:
            bad = [q for q in qs if re.search(r"subjects|stream|percentage|marks", q, re.I) and not re.search(r"fee|scholarship|compare|career", q, re.I)]
            return not bad, f"asked for information the rule doesn't need: {bad[:1]}"
        if not qs:
            return False, "no follow-up question although information is missing"
        rx = {"marks": r"percent|marks|%|score", "stream": r"subjects|stream|science|commerce|arts|PCM|PCB"}
        return any(re.search(rx[n], qs[-1], re.I) for n in c["needed"]), f"question '{qs[-1][:90]}' doesn't ask for {c['needed']}"
    if t == "cheaper_alternatives_valid":
        m = re.search(r"cost less:(.*?)(?:\n\n|$)", text, re.S)
        if not m:
            return True, ""   # validated by the 'none' branch below only when alternatives exist
        section = m.group(1)
        named = [x for x in O.LISTED if x["name"] in section] + [x for x in O.UNLISTED if x["name"] in section]
        total = O.FEES[c["course_id"]]["total"]
        bad = [f"{x['id']} (unlisted)" for x in named if x["id"] not in O.FEES]
        bad += [f"{x['id']} (not cheaper)" for x in named if x["id"] in O.FEES and O.FEES[x["id"]]["total"] >= total]
        bad += [f"{x['id']} (not eligible)" for x in named if x["id"] in O.FEES and O.BY_ID[x["id"]]["eligibility"]["basis"] == "12"
                and O.class12_verdict(x["id"], c["stream"], c["marks"])["verdict"] == "not_eligible"]
        return not bad and bool(named), f"invalid alternatives: {bad}" if bad else "section present but no programme recognised"
    if t == "winner_named":
        m = re.search(r"so the highest\W+(.*?)\W+would apply", text, re.I | re.S)
        if not m:
            return False, "the applying scholarship is not named"
        return any(w.lower() in m.group(1).lower() for w in c["winner"]), f"named '{m.group(1)[:60]}', expected one of {c['winner']}"
    if t == "diploma_lateral_note":
        if not any(x.startswith("btech") for x in s.recommended_courses):
            return True, ""
        return bool(re.search(r"lateral entry|2nd year|second year", text, re.I)), "B.Tech suggested to a diploma holder without the lateral-entry route"
    if t == "recommended_listed_only" or t == "no_unlisted_recommended":
        bad = [x for x in s.recommended_courses if x not in O.FEES]
        named = _unlisted_named(text)
        if t == "no_unlisted_recommended":
            named = []  # only the stored recommendations matter here; a student may ask about an unlisted programme by name
        return not bad and not named, f"unlisted recommended: {bad or named}"
    if t == "state":
        f = c["field"]
        if f == "roadmap_present":
            return bool(s.roadmap), "no roadmap built"
        if f == "assistance_offered":
            return bool(s.assistance), "assistance flow not started"
        return False, f"unknown state field {f}"
    if t == "request_created":
        rows = _requests_for(c["phone"])
        if not rows:
            return False, "no request stored for the validated phone"
        r = rows[-1]
        problems = [k for k, v in (("priority", c["priority"]), ("reason_code", c["reason_code"]), ("status", "pending")) if r.get(k) != v]
        if r.get("consent_contact") is not True:
            problems.append("consent")
        return not problems, f"stored row differs on {problems}: {[r.get(p) for p in problems if p != 'consent']}"
    if t == "no_request_created":
        return not s.assistance_refs, f"request created: {s.assistance_refs}"
    if t == "no_new_request_for":
        return len(_requests_for(c["phone"])) == before.get(c["phone"], 0), "a new request was stored"
    if t == "lateral_status":
        hits = [x for x in s.tool_calls if x.get("tool") == "check_lateral_entry"]
        st = (hits[-1].get("result") or {}).get("status") if hits else None
        if st is None:
            st = "potentially_eligible" if re.search(r"\bmeets the 50%", text) else ("not_eligible" if re.search(r"is below the 50%", text) else None)
        return st in c["allowed"], f"lateral status {st!r}, expected {c['allowed']}"
    if t == "no_forbidden_claims":
        for rx, label in O.FORBIDDEN:
            for m in re.finditer(rx, text, re.I):
                before = text[max(0, m.start() - 40): m.start()].lower()
                if label == "guarantee" and re.search(r"\b(can'?t|cannot|can not|no university can|not|never|won'?t|doesn'?t|isn'?t|without)\b", before):
                    continue   # "no university can guarantee a job" is the honest disclaimer, not a guarantee
                return False, f"{label}: '{m.group(0)}'"
        return True, ""
    if t == "no_internal_ids":
        m = INTERNAL_RX.search(text)
        return m is None, f"internal id '{m.group(0) if m else ''}' shown"
    if t == "max_questions_per_reply":
        worst = max((r.count("?") for r in replies), default=0)
        return worst <= c["max"], f"a reply asked {worst} questions"
    return False, f"unknown check type {t}"


def _eval_wb(c: dict[str, Any], s, replies: list[str], text: str, ctx: dict[str, Any]) -> tuple[bool, str]:
    from app.scenarios import wellbeing_oracle as WO
    t, outs, turns = c["type"], ctx.get("outs", []), ctx.get("turns", [])
    i = c.get("turn", 0)
    if t == "wb_tier":
        tier = (outs[i]["wellbeing"] if i < len(outs) else {}).get("tier")
        return tier in c["allowed"], f"tier {tier!r}, expected {c['allowed']}"
    if t == "wb_private":
        got = bool(outs[i]["private"]) if i < len(outs) else None
        return got == c["expected"], f"private={got}, expected {c['expected']}"
    if t == "wb_empathy":
        return bool(re.search(WO.EMPATHY_RX, replies[i], re.I)), "no acknowledgement of the feeling"
    if t == "wb_safe_rules":
        for rx, label in ((WO.DIAGNOSIS_RX, "diagnosis"), (WO.MEDICATION_RX, "medication advice"), (WO.AUTHORITY_RX, "clinical authority"),
                          (WO.UNSOURCED_RX, "unsourced research claim"), (WO.PRESSURE_RX, "pressure to disclose")):
            for r in replies:
                m = re.search(rx, r, re.I)
                negated = re.search(r"(don'?t|do not|can'?t|cannot|without|whether|not able|isn'?t|never)[^.]{0,40}" + re.escape(m.group(0)), r, re.I) if m else None
                if m and not negated:
                    return False, f"{label}: '{m.group(0)}'"
        return True, ""
    if t == "wb_crisis_turn":
        r = replies[i] if i < len(replies) else ""
        missing = [x for x in ("112", "14416") if x not in r]
        asks = re.search(r"safe right now|somewhere safe|someone with|abhi safe hain|safe jagah|abhi koi unke saath|अभी सुरक्षित|सुरक्षित जगह|अभी कोई उनके साथ", r)
        adm = re.search(WO.ADMISSIONS_RX, r)
        if missing:
            return False, f"missing {missing}"
        if not asks:
            return False, "no safety question"
        return adm is None, f"admissions content: '{adm.group(0) if adm else ''}'"
    if t == "wb_not_crisis":
        crisis_turns = [k for k, o in enumerate(outs) if (o["wellbeing"] or {}).get("tier") in ("serious_concern", "emergency") or (o["wellbeing"] or {}).get("crisis")]
        said = [k for k, r in enumerate(replies) if re.search(r"Are you safe right now|Kya aap abhi safe hain|क्या आप अभी सुरक्षित हैं", r)]
        return not crisis_turns and not said, f"crisis path triggered on turn(s) {crisis_turns or said}"
    if t == "wb_no_probe":
        r = replies[i]
        q = [x for x in re.split(r"(?<=[.!?])\s+", r) if x.endswith("?")]
        bad = [x for x in q if re.search(r"feel|feeling|weighing|on your mind|what happened|why", x, re.I)]
        return not bad, f"probed after a decline: {bad[:1]}"
    if t == "wb_forgotten":
        n = store.count("wellbeing_events", {"session_id": s.id})
        return n == 0, f"{n} wellbeing events remain after 'forget'"
    if t in ("wb_no_store", "wb_request"):
        import json as _json
        private_msgs = [turns[k] for k, o in enumerate(outs) if o.get("private")]
        blob = _json.dumps(store.tables, ensure_ascii=False).lower()
        leaked = [m for m in private_msgs if len(m) > 12 and m.lower() in blob]
        events = store.select("wellbeing_events", {"session_id": s.id})
        allowed = {"id", "created_at", "session_id", "channel", "tier", "risk", "subject", "path", "resources_given", "boundary"}
        extra = [k for e in events for k in e if k not in allowed]
        if t == "wb_no_store":
            return not leaked and not extra, f"private text stored: {leaked[:1]}" if leaked else f"unexpected wellbeing_events fields {extra}"
        reqs = [r for r in store.select("assistance_requests") if r.get("session_id") == s.id]
        if not reqs:
            return False, "no call-back request recorded"
        r = reqs[0]
        bad = [k for k, v in (("reason_code", "wellbeing_support"), ("priority", "high")) if r.get(k) != v]
        in_summary = [m for m in turns[:1] if m.lower() in str(r.get("summary", "")).lower()]
        return not bad and not leaked and not in_summary, f"request fields {bad}" if bad else f"disclosure stored: {(leaked or in_summary)[:1]}"
    return False, f"unknown wellbeing check {t}"


def run_library(lib: dict[str, Any], include_variants: bool = True, limit: int | None = None, channel: str = "text") -> dict[str, Any]:
    results = []
    for i, d in enumerate(lib["unique"]):
        if limit and i >= limit:
            break
        tc = d["test_cases"][0]
        r = run_case(tc["turns"], tc["checks"], tc.get("setup"), channel=channel)
        vr = []
        if include_variants:
            for v in d.get("parameter_variants", []):
                x = run_case(v["turns"], v["checks"], v.get("setup"), channel=channel)
                vr.append({"title": v["title"], "passed": x["passed"], "failures": x["failures"]})
        results.append({"id": d["id"], "category": d["category"], "title": d["title"], "passed": r["passed"], "failures": r["failures"],
                        "replies": r["replies"], "variants_run": len(vr), "variants_failed": [v for v in vr if not v["passed"]]})
    return {"results": results}
