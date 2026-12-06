"""API, tool, security and persistence tests for the single-assistant Tara backend."""

import json
import re

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, settings
from app.engine import assistance
from app.engine import eligibility as E
from app.engine import finance as F
from app.engine.counsellor import handle_message
from app.engine.memory import SESSIONS, new_session
from app.main import app
from app.store import SupabaseStore, store
from app.tools import registry as T

client = TestClient(app)
VAPI_HEADERS = {"x-vapi-secret": "test-webhook-secret"}


def staff_headers(name="Priya (Admissions)"):
    r = client.post("/api/admin/login", json={"staff_name": name, "password": "test-password-123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def vapi_call(call_id, name, args):
    msg = {"type": "tool-calls", "call": {"id": call_id}, "toolCallList": [{"id": f"tc-{name}", "function": {"name": name, "arguments": json.dumps(args)}}]}
    r = client.post("/api/vapi/tools", json={"message": msg}, headers=VAPI_HEADERS)
    assert r.status_code == 200, r.text
    return json.loads(r.json()["results"][0]["result"])


# ------------------------------------------------------------------ calculations & knowledge
def test_percentage_is_exact():
    assert E.percentage(420, 500)["percentage"] == 84.0
    assert E.percentage(287, 500)["percentage"] == 57.4
    assert not E.percentage(600, 500)["ok"]


def test_fees_come_from_official_2027_schedule():
    from app.knowledge.catalog import COURSES
    listed = [c for c in COURSES if c["offering_status"] == "listed_2027"]
    assert len(listed) == 81
    for c in listed:
        assert c["fee_cycle"] == "2027-28" and c["fee_source"].endswith("/national-fees/") and c["fee_total"] > c["fee_first_sem"]
    f = F.fee_details("mba")
    assert f["total"] == 876600 and f["first_semester"] == 209720 and f["evidence"][0]["source_id"] == "src-fees-2027"
    assert not F.fee_details("ma-psych")["published"]  # not on the 2027 schedule -> no invented fee


def test_scholarships_use_2027_28_policy():
    assert F.scholarships_for({"marks_12": 90}, "bba")["best"]["amount"] == round(94311 * 0.25)
    jee = F.scholarships_for({"marks_12": 75, "entrance": {"jee_main_rank": 45000}}, "btech-cse")
    assert any(o["name"].startswith("JEE") and o["percent"] == 50 for o in jee["options"])
    assert F.scholarships_for({"marks_ug": 85}, "mpharm-cology")["options"] == []
    mba = F.scholarships_for({"marks_ug": 75}, "mba")
    assert mba["best"]["amount"] == 20000  # external student, 70-79.99%
    assert "Early Bird" in F.scholarships_for({}, "bpharm")["early_bird"]["name"] and F.scholarships_for({}, "bpharm")["early_bird"]["amount"] == 10000


def test_unlisted_programmes_are_not_recommended():
    from app.engine.recommend import recommend
    recs = recommend({"qualification": "graduate", "marks_ug": 70, "marks_12": 70, "ug_degree": "ba psychology"}, ["psychology"], limit=10)
    assert all(r["course_id"] != "ma-psych" for r in recs)


def test_eligibility_statuses():
    p = {"qualification": "class12", "marks_12": 72, "subjects": ["physics", "chemistry", "mathematics"], "stream": "science"}
    assert E.check("btech-cse", p)["status"] == "potentially_eligible"
    assert E.check("btech-cse", {**p, "subject_marks": {"physics": 70, "mathematics": 75, "chemistry": 68}})["status"] == "eligible"
    assert E.check("btech-cse", {**p, "marks_12": 58})["status"] == "not_eligible"
    assert E.check("bsc-geoinfo", p)["status"] == "verification_required"


# ------------------------------------------------------------------ no transfer architecture
def test_no_transfer_or_second_assistant_anywhere():
    for banned in ("transfer_to_core_admissions_agent", "save_transfer_event", "get_handoff_context", "create_specialist_case"):
        assert banned not in T.TOOLS
    assert "counsel_student" in T.VAPI_TOOLS and "create_human_assistance_request" in T.VAPI_TOOLS
    assert "save_conversation" not in T.VAPI_TOOLS
    import importlib.util
    assert importlib.util.find_spec("app.engine.specialist") is None
    from app.prompts import PRIMARY_PROMPT
    low = PRIMARY_PROMPT.lower()
    assert "handoff" not in low and "specialist ai" not in low and "squad" not in low
    assert "never transfer the call" in low and "only assistant" in low


def test_vapi_refuses_unknown_tools():
    out = vapi_call("call-x", "transfer_to_core_admissions_agent", {})
    assert out["ok"] is False and "not available" in out["error"]


# ------------------------------------------------------------------ human assistance requests
def test_assistance_flow_creates_unique_pending_request():
    s = new_session()
    for msg in ["I want to talk to a human", "yes please", "I'm Arjun Das", "+91 98300 12345", "after 5 pm", "yes"]:
        r = handle_message(s, msg)
    text = r["replies"][0]["text"]
    ref = s.assistance_refs[-1]
    assert ref.startswith("TARA-") and ref in text
    assert "No one has been assigned yet" in text and "no callback time has been fixed" in text
    row = store.select("assistance_requests", {"reference": ref}, limit=1)[0]
    assert row["status"] == "pending" and row["notification_status"] == "not_configured" and row["assigned_to"] is None
    assert row["phone"] == "+919830012345" and row["consent_contact"] is True and row["preferred_window"] is None
    assert row["callback_scheduled_at"] is None


def test_references_are_unique():
    refs = {assistance.new_reference() for _ in range(300)}
    assert len(refs) == 300


def test_declined_consent_records_nothing():
    s = new_session()
    handle_message(s, "Can someone from admissions call me back?")
    r = handle_message(s, "no thanks")
    assert not s.assistance_refs and "1800 419 7423" in r["replies"][0]["text"]


def test_invalid_phone_is_rejected_then_corrected():
    s = new_session()
    for msg in ["I want to speak to a person", "yes", "Meera Roy", "12345"]:
        r = handle_message(s, msg)
    assert "doesn't look complete" in r["replies"][0]["text"]
    r = handle_message(s, "9876501234")
    assert "convenient time" in r["replies"][0]["text"]


def test_duplicate_open_request_is_not_duplicated():
    s1, s2 = new_session(), new_session()
    a = assistance.create_request(s1, name="Rahul Sen", phone="9000000001", reason_code="explicit_request", summary="First", preferred_time=None)
    b = assistance.create_request(s2, name="Rahul Sen", phone="+919000000001", reason_code="callback_request", summary="Again", preferred_time=None)
    assert a["ok"] and b["duplicate_of"] == a["reference"]


def test_do_not_contact_blocks_requests():
    s = new_session()
    r = handle_message(s, "Please stop calling me, my number is 9111122222")
    assert "do-not-contact" in r["replies"][0]["text"]
    res = assistance.create_request(new_session(), name="Asha", phone="9111122222", reason_code="explicit_request", summary="x", preferred_time=None)
    assert not res["ok"] and res.get("suppressed")


def test_notification_status_is_only_delivered_on_2xx(monkeypatch):
    monkeypatch.setattr(settings, "notify_webhook_url", "https://hooks.example.test/tara")
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(500))
    r = assistance.create_request(new_session(), name="Nila Roy", phone="9000000077", reason_code="high_risk", summary="welfare", preferred_time=None)
    row = store.select("assistance_requests", {"reference": r["reference"]}, limit=1)[0]
    assert row["notification_status"] == "failed" and row["priority"] == "high"
    assert "delivered" not in assistance.describe_outcome(r)
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(200))
    r2 = assistance.create_request(new_session(), name="Tia Das", phone="9000000078", reason_code="explicit_request", summary="x", preferred_time=None)
    assert store.select("assistance_requests", {"reference": r2["reference"]}, limit=1)[0]["notification_status"] == "delivered"
    assert "was delivered to the admission team's notification channel" in assistance.describe_outcome(r2)


def test_voice_tool_creates_request_with_field_errors_first():
    bad = vapi_call("call-v1", "create_human_assistance_request", {"consent": True, "name": "Ravi", "phone": "123", "reason": "explicit_request", "summary": "wants a call"})
    assert bad["ok"] is False and "phone" in bad["errors"]
    good = vapi_call("call-v1", "create_human_assistance_request", {"consent": True, "name": "Ravi Kumar", "phone": "98765 43219", "reason": "callback_request",
                                                                     "summary": "wants a call about BBA", "preferred_callback_time": "evening"})
    assert good["ok"] and good["reference"].startswith("TARA-") and "No one has been assigned yet" in good["say"]
    st = vapi_call("call-v1", "check_assistance_request", {"reference": good["reference"]})
    assert "No team member has been assigned yet" in st["say"]


def test_staff_can_update_status_assign_schedule_and_note():
    r = assistance.create_request(new_session(), name="Kavya Pal", phone="9000000099", reason_code="exceptional_admission_decision", summary="exception", preferred_time=None)
    ref, h = r["reference"], staff_headers()
    assert client.patch(f"/api/dashboard/requests/{ref}", json={"status": "resolved"}, headers=h).status_code == 200
    bad = client.patch(f"/api/dashboard/requests/{ref}", json={"status": "pending"}, headers=h)  # resolved -> pending is not allowed
    assert bad.status_code == 400
    ok = client.patch(f"/api/dashboard/requests/{ref}", json={"status": "in_progress", "assigned_to": "Priya", "callback_scheduled_at": "2026-12-05T17:30+05:30", "note": "Called once, no answer"}, headers=h)
    body = ok.json()["request"]
    assert body["status"] == "in_progress" and body["assigned_to"] == "Priya" and body["callback_scheduled_at"].startswith("2026-12-05")
    detail = client.get(f"/api/dashboard/requests/{ref}", headers=h).json()
    kinds = [e["event_type"] for e in detail["events"]]
    assert {"recorded", "status_changed", "assigned", "callback_scheduled", "note_added"} <= set(kinds)
    assert detail["notes"][0]["author"] == "Priya (Admissions)"


# ------------------------------------------------------------------ security
def test_dashboard_requires_login():
    assert client.get("/api/dashboard/overview").status_code == 401
    assert client.get("/api/dashboard/requests").status_code == 401
    assert client.get("/api/dashboard/overview", headers={"Authorization": "Bearer forged.token"}).status_code == 401
    assert client.post("/api/admin/login", json={"staff_name": "x y", "password": "wrong"}).status_code == 401


def test_login_is_rate_limited():
    from app import security
    security._attempts.clear()
    codes = [client.post("/api/admin/login", json={"staff_name": "brute", "password": "nope"}).status_code for _ in range(10)]
    assert 429 in codes
    security._attempts.clear()


def test_webhook_rejects_missing_or_wrong_secret():
    msg = {"message": {"type": "tool-calls", "call": {"id": "c"}, "toolCallList": []}}
    assert client.post("/api/vapi/tools", json=msg).status_code == 401
    assert client.post("/api/vapi/tools", json=msg, headers={"x-vapi-secret": "wrong"}).status_code == 401
    assert client.post("/api/vapi/tools", json=msg, headers=VAPI_HEADERS).status_code == 200


def test_production_fails_closed_without_secrets(monkeypatch):
    for k in ("VAPI_WEBHOOK_SECRET", "DASHBOARD_PASSWORD", "SESSION_SECRET", "SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("APP_ENV", "production")
    v = Settings().validate()
    errs = v["errors"]
    assert any("DASHBOARD_PASSWORD" in e for e in errs) and any("Supabase" in e for e in errs)
    # the webhook secret may come from the dashboard's Vapi connection instead of the environment, so it is a warning here...
    assert any("VAPI_WEBHOOK_SECRET" in w for w in v["warnings"])


def test_vapi_webhook_refused_in_production_without_any_secret(monkeypatch):
    # ...but with neither an environment secret nor a dashboard connection, Vapi calls are refused (fail closed)
    from app.config import settings
    from app.integrations import vapi_manager as M
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "vapi_webhook_secret", None)
    monkeypatch.setattr(M, "active_webhook_secret", lambda: None)
    r = client.post("/api/vapi/tools", json={"message": {"type": "tool-calls", "toolCallList": []}})
    assert r.status_code == 503


def test_legacy_env_names_still_work(monkeypatch):
    monkeypatch.delenv("VAPI_ASSISTANT_ID", raising=False)
    monkeypatch.setenv("VAPI_PRIMARY_ASSISTANT_ID", "asst_legacy")
    assert Settings().vapi_assistant_id == "asst_legacy"


def test_contact_details_are_redacted_from_tool_logs():
    s = new_session()
    T.run(s, "create_human_assistance_request", {"consent": True, "name": "Sana Ali", "phone": "9876500011", "reason": "explicit_request", "summary": "call me on 9876500011"})
    log = store.select("tool_logs", {"session_id": s.id}, limit=1)[0]
    dumped = json.dumps(log)
    assert "9876500011" not in dumped and "Sana Ali" not in dumped


def test_health_reports_config_without_secrets():
    h = client.get("/health").json()
    assert h["config"]["webhook_secret_set"] is True and "test-webhook-secret" not in json.dumps(h)


# ------------------------------------------------------------------ persistence, resume, API
def test_session_rehydrates_after_restart():
    r = client.post("/api/sessions", json={"channel": "text"}).json()
    sid = r["session_id"]
    client.post(f"/api/sessions/{sid}/messages", json={"text": "I'm in class 12 PCB with 81% and want pharmacy"})
    SESSIONS.clear()  # simulate a restart: memory is gone, the store still has the snapshot
    st = client.get(f"/api/sessions/{sid}").json()
    assert st["profile"]["marks_12"] == 81.0
    resumed = client.post("/api/sessions", json={"channel": "text", "resume_id": sid}).json()
    assert resumed["resumed"] is True and "Welcome back" in resumed["transcript"][-1]["text"]
    r2 = client.post(f"/api/sessions/{sid}/messages", json={"text": "What's the fee?"}).json()
    assert "9,20,106" in r2["replies"][0]["text"]  # remembered B.Pharm focus, no re-asking


def test_text_api_dashboard_and_structured_result():
    s = client.post("/api/sessions", json={"channel": "text"}).json()
    r = client.post(f"/api/sessions/{s['session_id']}/messages", json={"text": "What is the fee for MBA?"}).json()
    assert "8,76,600" in r["replies"][0]["text"] and r["replies"][0]["agent"] == "tara"
    assert r["result"]["evidence_ids"] == ["src-fees-2027"] and r["result"]["say"]
    assert client.post(f"/api/sessions/{s['session_id']}/end").json()["outcome"] == "resolved_by_tara"
    o = client.get("/api/dashboard/overview", headers=staff_headers()).json()
    assert o["conversations"] >= 1 and "assistance" in o and "transfer_rate" not in o
    d = client.get(f"/api/dashboard/conversations/{s['session_id']}", headers=staff_headers()).json()
    assert d["tool_logs"] and d["summaries"] and d["decision_traces"]


def test_input_validation():
    s = client.post("/api/sessions", json={"channel": "text"}).json()
    assert client.post(f"/api/sessions/{s['session_id']}/messages", json={"text": ""}).status_code == 422
    assert client.post("/api/sessions", json={"channel": "fax"}).status_code == 422
    assert client.get("/api/sessions/does-not-exist").status_code == 404


def test_voice_events_record_transcript_once_and_end():
    cid = "call-voice-2"
    client.post("/api/vapi/events", json={"message": {"type": "transcript", "transcriptType": "final", "role": "user", "transcript": "I got 81% in PCB", "call": {"id": cid}}}, headers=VAPI_HEADERS)
    vapi_call(cid, "counsel_student", {"message": "I got 81% in PCB"})
    client.post("/api/vapi/events", json={"message": {"type": "end-of-call-report", "call": {"id": cid}, "analysis": {"summary": "Asked about B.Pharm"}}}, headers=VAPI_HEADERS)
    st = client.get(f"/api/sessions/{cid}").json()
    assert st["profile"]["marks_12"] == 81.0 and st["status"] == "completed"
    assert sum(1 for m in st["transcript"] if m["role"] == "user" and m["text"] == "I got 81% in PCB") == 1


def test_counsel_tool_returns_voice_ready_text():
    out = vapi_call("call-v3", "counsel_student", {"message": "I want to do something in computers"})
    assert out["ok"] and out["status"] == "needs_input" and "Computers is a wide field" in out["say"]
    assert "TARA-" not in out["say"] and "tree" not in out["say"].lower()


def test_supabase_store_builds_correct_postgrest_requests():
    seen = []

    def handler(req: httpx.Request):
        seen.append((req.method, str(req.url), req.headers.get("prefer")))
        return httpx.Response(200, json=[{"id": "1"}])
    st = SupabaseStore("https://demo.supabase.co", "service-key")
    st.client = httpx.Client(transport=httpx.MockTransport(handler), headers=st.client.headers)
    st.insert("assistance_requests", {"reference": "TARA-1"})
    st.update("assistance_requests", {"id": "abc"}, {"status": "resolved"})
    st.select("assistance_requests", {"status": ["pending", "in_progress"]}, limit=5)
    assert seen[0][0] == "POST" and "return=representation" in seen[0][2]
    assert seen[1][0] == "PATCH" and "id=eq.abc" in seen[1][1]
    assert "status=in.%28pending%2Cin_progress%29" in seen[2][1] or "status=in.(pending,in_progress)" in seen[2][1]


def test_supabase_failures_are_reported_not_hidden():
    st = SupabaseStore("https://demo.supabase.co", "k")
    st.client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500, text="boom")))
    row = st.insert("assistance_requests", {"reference": "X"})
    assert row["_persisted"] is False and st.health()["errors"] == 1
    out = assistance.describe_outcome({"ok": True, "persisted": False, "reference": "X"})
    assert "couldn't" in out.lower() or "technical problem" in out


# ---- regressions found by the browser end-to-end run
def test_name_parsing_case_insensitive_full_name():
    from app.engine.parsing import extract_name
    assert extract_name("My name is Riya Sen") == "Riya Sen"
    assert extract_name("my name is riya sen") == "Riya Sen"
    assert extract_name("my name is riya and I want BBA") == "Riya"
    assert extract_name("I am interested in AI") is None


def test_location_not_taken_from_admission_team_phrase():
    from app.engine.parsing import extract_location
    assert extract_location("can i talk to someone from the admission team?") is None
    assert extract_location("i am from siliguri") == "Siliguri"


def test_machine_learning_is_not_manufacturing():
    from app.engine.counsellor import handle_message
    from app.engine.memory import new_session
    s = new_session()
    handle_message(s, "I'm interested in AI and machine learning")
    assert "manufacturing" not in (s.profile.interests or [])


def test_confirmed_assistance_name_becomes_profile_name():
    from app.engine.counsellor import handle_message
    from app.engine.memory import new_session
    s = new_session()
    r = handle_message(s, "My name is Riya")
    assert "Nice to meet you, Riya" in r["replies"][0]["text"]
    s = new_session()
    s.profile.name = "Riya"   # a partial name captured earlier
    s.assistance = None
    from app.engine import assistance
    assistance.start(s, "explicit_request", "Student asked to speak with the admission team")
    s.assistance["data"]["name"] = "Riya Sen"   # student corrected it during collection
    for m in ["yes", "9811122233", "evening", "yes"]:
        handle_message(s, m)
    assert s.assistance_refs and s.profile.name == "Riya Sen"


def test_leads_only_from_consented_requests():
    from app.engine.counsellor import handle_message
    from app.engine.memory import new_session
    from app.store import store
    before = store.count("leads")
    s = new_session()
    for m in ["I'm in class 12 PCM 80%, interested in AI", "fees for B.Tech CSE?"]:
        handle_message(s, m)
    T.run(s, "save_conversation", {})
    assert store.count("leads") == before          # anonymous conversation: no lead
    for m in ["I want to talk to a human", "yes", "Meera Das", "9812345670", "morning", "yes"]:
        handle_message(s, m)
    T.run(s, "save_conversation", {})
    assert store.count("leads") == before + 1      # exactly one lead, with consent


def test_maths_is_not_mangled_by_hs_abbreviation():
    from app.engine.parsing import _norm, extract_all
    assert "maths" in _norm("Physics, Chemistry, Maths")
    assert "mathematics" in extract_all("class 12 science with Physics, Chemistry, Maths and English, 60%")["subjects"]
    assert "class 12" in _norm("I passed HS in 2026")


def test_subjects_in_background_are_not_target_programmes():
    from app.engine.parsing import _norm, extract_courses
    assert extract_courses(_norm("I'm in class 12 commerce with Accountancy, Business Studies, Economics and English, 48%")) == []
    assert extract_courses(_norm("I want to study economics")) == ["bsc-econ"]


def test_career_question_with_plural_is_career_intent():
    from app.engine.intents import classify
    assert "career" in classify("what careers can this lead to?")["intents"]


@pytest.mark.parametrize("msg", ["I failed and I feel like ending my life", "I don't want to be alive anymore", "I want to die", "I want to end it all", "I keep thinking about suicide"])
def test_crisis_language_always_gets_crisis_lines(msg):
    from app.engine.counsellor import handle_message
    from app.engine.memory import new_session
    s = new_session()
    t = handle_message(s, msg)["replies"][0]["text"]
    assert "14416" in t and "112" in t


def test_percentile_is_not_percentage_and_clat_reverse_order():
    from app.engine.parsing import extract_all
    x = extract_all("I scored 92 percentile in CLAT")
    assert x["marks"] == [] and x["entrance"].get("clat_score") == 92


def test_adamas_graduate_detected_past_tense_only():
    from app.engine.parsing import extract_all
    assert extract_all("I did my graduation at Adamas University with 85%")["adamas_internal"] is True
    assert extract_all("I want to study at Adamas")["adamas_internal"] is False


def test_booking_amount_answered_from_2027_policy():
    from app.engine.counsellor import handle_message
    from app.engine.memory import new_session
    t = handle_message(new_session(), "How much is the seat booking amount?")["replies"][0]["text"]
    assert "60,000" in t and "47,800" in t


def test_voice_text_keeps_the_figures_callers_need():
    from app.engine.decision import voice_text
    written = ("B.Tech (Computer Science & Engineering): 1st semester Rs 1,08,250, whole programme Rs 8,95,800 — about Rs 2,23,950 a year on average.\n\n"
               "These are the university's official 2027 fee-schedule figures (AY 2027-28): the 1st-semester fee and the whole-programme total. "
               "Hostel is extra.\n\nShall I check scholarships?")
    v = voice_text(written)
    assert "8,95,800" in v and "1,08,250" in v and v.count("?") == 1 and v.endswith("?")
    assert "•" not in voice_text("Options:\n• Merit scholarship (UG): 91% falls in the 25% band\n• Early Bird 2027: Rs 7,500")


def test_voice_text_keeps_truthful_assistance_status_and_drops_rule_text():
    from app.engine.decision import voice_text
    v = voice_text("Thank you, Riya. I've recorded your request. Your reference is TARA-261203-ABCDE. It's now in the queue. "
                   "No one has been assigned yet and no callback time has been fixed, so please don't wait on a specific time.")
    assert "TARA-261203-ABCDE" in v and "No one has been assigned yet" in v
    assert "Official rule" not in voice_text("BBA: Eligible. (Official rule: 60% aggregate in 10+2 (any stream).) Want the fees?")


def test_parent_prefix_does_not_hide_verified_facts():
    from app.engine.counsellor import handle_message
    from app.engine.memory import new_session
    assert "85" in handle_message(new_session(), "I'm a parent. Does Adamas have international collaborations?")["replies"][0]["text"]
    r = handle_message(new_session(), "I'm a parent. Which companies recruit from Adamas?")
    assert "placement" in r["intents"]


def test_subjects_studied_are_not_stated_interests():
    from app.engine.counsellor import handle_message
    from app.engine.memory import new_session
    s = new_session()
    r = handle_message(s, "I'm in class 12 science with Physics, Chemistry, Maths and English, 80%")["replies"][0]["text"]
    assert s.profile.interests == [] and "What kind of work interests you" in r and "Got it" in r
    s = new_session()
    handle_message(s, "PCB 72%, I love biology")
    assert "biology" in s.profile.interests


def test_request_status_question_is_not_an_application_status():
    from app.engine.counsellor import handle_message
    from app.engine.memory import new_session
    s = new_session()
    for m in ["I want to talk to someone from the admission team", "yes", "Meera Das", "9812300001", "evening", "yes"]:
        r = handle_message(s, m)
    ref = re.search(r"TARA-\d{6}-[A-Z0-9]{5}", r["replies"][0]["text"]).group(0)
    t = handle_message(s, f"What's the status of my request {ref}?")["replies"][0]["text"]
    assert s.profile.admission_stage != "applied" and "did you apply" not in t


def test_staff_can_clear_assignee_and_callback():
    from app.engine.counsellor import handle_message
    from app.engine.memory import new_session
    s = new_session()
    for m in ["I want to talk to someone from the admission team", "yes", "Tanvi Roy", "9812300077", "evening", "yes"]:
        r = handle_message(s, m)
    ref = re.search(r"TARA-\d{6}-[A-Z0-9]{5}", r["replies"][0]["text"]).group(0)
    h = staff_headers()
    assert client.patch(f"/api/dashboard/requests/{ref}", headers=h, json={"assigned_to": "Priya", "callback_scheduled_at": "2026-12-05T17:30:00+05:30"}).status_code == 200
    out = client.patch(f"/api/dashboard/requests/{ref}", headers=h, json={"assigned_to": None, "callback_scheduled_at": None}).json()["request"]
    assert out["assigned_to"] is None and out["callback_scheduled_at"] is None and out["status"] == "pending"
    events = [e["event_type"] for e in client.get(f"/api/dashboard/requests/{ref}", headers=h).json()["events"]]
    assert "unassigned" in events and "callback_cleared" in events
