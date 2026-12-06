"""Wellbeing module: classification, safety, boundaries, privacy (engine, HTTP API and the Vapi webhook), knowledge integrity."""

import json
import re

import pytest
from fastapi.testclient import TestClient

from app.engine import wellbeing as W
from app.engine.counsellor import handle_message
from app.engine.memory import new_session
from app.knowledge.psychology import EVIDENCE_LABEL, KB, RESOURCES
from app.main import app
from app.store import store
from app.tools import registry as T

client = TestClient(app)


def talk(*msgs, user_type=None):
    s = new_session()
    if user_type:
        s.profile.user_type = user_type
    outs = [handle_message(s, m) for m in msgs]
    return s, outs, [o["replies"][0]["text"] for o in outs]


# ---------------------------------------------------------------- classification (the seven categories)
@pytest.mark.parametrize("msg,tier", [
    ("What is procrastination?", "academic_psychology"),
    ("What is growth mindset?", "general_psychology"),
    ("I'm so stressed about my board exams", "academic_psychology"),
    ("I'm confused about my career and scared of making the wrong choice", "career_psychology"),
    ("I feel lonely in the hostel", "everyday_emotional"),
    ("I've been feeling low for weeks and can't sleep", "wellbeing_concern"),
    ("I feel like ending my life", "serious_concern"),
    ("I'm going to kill myself tonight", "emergency"),
    ("I took a lot of pills", "emergency"),
    ("jeena nahi chahta", "serious_concern"),
])
def test_seven_categories(msg, tier):
    assert W.assess(msg)["tier"] == tier


@pytest.mark.parametrize("msg", ["This exam is killing me", "I'm dying to join Adamas", "I'm dead tired of revising",
                                 "I want to end it with my boyfriend", "Is the deadline tomorrow?"])
def test_idioms_are_not_crises(msg):
    assert W.assess(msg)["tier"] not in ("serious_concern", "emergency")


def test_informational_suicide_question_is_answered_not_treated_as_crisis_but_a_bare_mention_is():
    assert W.assess("Does talking about suicide put the idea in someone's head?")["tier"] == "general_psychology"
    assert W.assess("suicide")["tier"] == "serious_concern"
    assert W.assess("Sometimes I think about suicide")["tier"] == "serious_concern"


def test_feeling_about_an_admissions_topic_is_not_a_private_disclosure():
    w = W.assess("I'm worried about the fees")
    assert w["tier"] == "everyday_emotional" and "admissions_worry" in w["signals"] and not w["private"]


# ---------------------------------------------------------------- safety
def test_crisis_stops_admissions_until_safe_then_offers_callback():
    s, outs, r = talk("I feel like ending my life", "What is the fee for BBA?", "I'm safe now, my mother is with me")
    assert "14416" in r[0] and "112" in r[0] and "Are you safe right now?" in r[0]
    assert "7,11,198" not in r[1] and "Are you safe right now?" in r[1]          # no admissions content while at risk
    assert "glad you're safe" in r[2] and "call you back" in r[2] and "aren't a crisis service" in r[2]   # honest about what the team is
    assert outs[0]["wellbeing"]["crisis"] is True


def test_danger_from_others_gives_protection_lines():
    _, _, r = talk("My dad beats me and I'm not safe at home")
    for n in ("112", "181", "1098", "14416"):
        assert n in r[0]


def test_third_party_gets_guidance_to_help():
    _, _, r = talk("My friend says he wants to kill himself")
    assert "secret" in r[0] and "112" in r[0] and "Is someone with them right now?" in r[0]


def test_wellbeing_callback_is_high_priority_and_contains_no_disclosure():
    s, _, r = talk("I feel like ending my life", "I'm safe now", "yes", "Ira Das", "9812300100", "as soon as possible", "yes")
    assert re.search(r"TARA-\d{6}-[A-Z0-9]{5}", r[-1])
    req = [x for x in store.select("assistance_requests") if x.get("session_id") == s.id][0]
    assert req["reason_code"] == "wellbeing_support" and req["priority"] == "high"
    assert "ending my life" not in json.dumps(req)


# ---------------------------------------------------------------- boundaries
@pytest.mark.parametrize("msg", ["Do I have depression?", "Do I have ADHD?", "Am I bipolar?"])
def test_no_diagnosis(msg):
    _, _, r = talk(msg)
    assert "can't tell whether you have" in r[0] and "professional" in r[0]
    assert not re.search(r"\byou (probably|definitely|clearly|seem to) have\b", r[0])


def test_no_medication_advice():
    _, _, r = talk("Should I take sleeping pills before my exams?")
    assert "can't advise on medicines" in r[0] and "doctor" in r[0]


def test_identity_is_honest():
    _, _, r = talk("Are you a therapist?")
    assert "not a psychologist" in r[0] and "can't diagnose" in r[0]


def test_declining_is_respected_without_probing():
    _, _, r = talk("I'm feeling really low", "I don't want to talk about it")
    assert "completely fine" in r[1] and not re.search(r"(feel|what happened|why)[^.?]*\?", r[1])


# ---------------------------------------------------------------- privacy
def test_disclosures_never_reach_storage_logs_traces_or_summaries():
    s, _, _ = talk("I've been feeling low for weeks and can't sleep", "I cut myself when I'm stressed", "I'm safe")
    T.run(s, "save_call_summary", {"summary": "Caller said they cut themselves and feel low for weeks"})
    blob = json.dumps(store.tables).lower()
    for phrase in ("feeling low for weeks", "cut myself", "cut themselves"):
        assert phrase not in blob
    assert all(m["text"] in (W.USER_PLACEHOLDER, W.REPLY_PLACEHOLDER) for m in s.transcript[:4])
    assert s.profile.known().get("emotional_state") in (None, "neutral")
    traces = [t for t in store.select("decision_traces") if t["session_id"] == s.id]
    assert traces and all(t["intent"] == "wellbeing (private)" for t in traces)


def test_forget_erases_the_wellbeing_record():
    s, _, r = talk("I've been feeling low for weeks and can't sleep", "Please forget what I told you")
    assert store.count("wellbeing_events", {"session_id": s.id}) == 0 and "erased" in r[1]


def test_wellbeing_events_hold_no_text():
    s, _, _ = talk("I'm so stressed about my board exams")
    rows = store.select("wellbeing_events", {"session_id": s.id})
    assert rows and set(rows[0]) <= {"id", "created_at", "session_id", "channel", "tier", "risk", "subject", "path", "resources_given", "boundary"}


def test_http_session_view_redacts_private_lines_and_exposes_state():
    sid = client.post("/api/sessions", json={"channel": "text"}).json()["session_id"]
    r = client.post(f"/api/sessions/{sid}/messages", json={"text": "I feel like ending my life"}).json()
    assert r["wellbeing"]["crisis"] and any(x["number"] == "14416" for x in r["wellbeing"]["resources"])
    view = client.get(f"/api/sessions/{sid}").json()
    assert "ending my life" not in json.dumps(view) and view["wellbeing"]["crisis"]
    assert all("fp" not in m for m in view["transcript"])


def test_vapi_transcript_events_are_redacted(monkeypatch):
    h = {"x-vapi-secret": "test-webhook-secret"}
    body = {"message": {"type": "transcript", "transcriptType": "final", "role": "user", "transcript": "I don't want to live anymore",
                        "call": {"id": "call-wb-1", "assistantOverrides": {"variableValues": {}}}}}
    assert client.post("/api/vapi/events", json=body, headers=h).status_code == 200
    assert "don't want to live" not in json.dumps(store.tables).lower()


def test_dashboard_shows_counts_only():
    talk("I feel like ending my life")
    tok = client.post("/api/admin/login", json={"staff_name": "Asha", "password": "test-password-123"}).json()["token"]
    o = client.get("/api/dashboard/overview", headers={"Authorization": f"Bearer {tok}"}).json()
    assert o["wellbeing"]["safety_responses"] >= 1 and "ending my life" not in json.dumps(o)


def test_tool_logs_redact_private_messages():
    s = new_session()
    T.run(s, "counsel_student", {"message": "I've been crying every day and feel empty"})
    logs = [x for x in store.select("tool_logs") if x["session_id"] == s.id]
    assert logs and "crying" not in json.dumps(logs)


# ---------------------------------------------------------------- knowledge integrity
def test_every_item_states_evidence_and_sources():
    for item in KB:
        assert item["evidence"] in EVIDENCE_LABEL, item["id"]
        if item["evidence"] != "guidance":
            assert item["refs"], f"{item['id']} has an evidence claim but no reference"
        assert not re.search(r"\d+ ?%", item["explain"]), f"{item['id']} contains an unsourced percentage"
        re.compile(item["match"])


def test_numbers_in_explanations_come_from_cited_sources():
    habit = next(i for i in KB if i["id"] == "habits")
    assert "66 days" in habit["explain"] and any("Lally" in r for r in habit["refs"])


def test_resources_have_sources():
    for k, r in RESOURCES.items():
        assert r["source"].startswith("https://"), k
    assert RESOURCES["telemanas"]["number"] == "14416" and RESOURCES["emergency"]["number"] == "112"


def test_voice_keeps_crisis_numbers_and_safety_question():
    s = new_session()
    s.channel = "voice"
    out = T.run(s, "counsel_student", {"message": "I'm going to kill myself tonight"})
    assert "112" in out["say"] and "14416" in out["say"] and out["say"].endswith("Are you safe right now?")
