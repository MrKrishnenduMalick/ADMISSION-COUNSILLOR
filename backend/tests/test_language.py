"""English / Hindi (Devanagari) / romanised Hindi / Hinglish: detection, understanding and reply language, text and voice separately."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.engine import language as L
from app.engine.counsellor import handle_message
from app.engine.intents import classify
from app.engine.memory import Session
from app.engine.parsing import extract_all
from app.main import app

client = TestClient(app)
SECRET = {"x-vapi-secret": "test-webhook-secret"}

HOSTEL_EXAMPLES = [
    ("मेरा बच्चा पहली बार घर से दूर रहेगा। क्या वह हॉस्टल में एडजस्ट कर पाएगा?", "hi"),
    ("Mera beta pehli baar ghar se door rahega, hostel mein adjust kar payega na?", "hinglish"),
    ("My child has never stayed away from home. Hostel mein adjust kar payega?", "hinglish"),
]


@pytest.mark.parametrize("text,lang", [
    ("What is the fee for BBA?", "en"), ("I am a parent, my son wants to do B.Tech", "en"),
    ("BTech CSE ki fees kitni hai?", "hinglish"), ("kya scholarship milegi?", "hinglish"),
    ("बी.टेक की फीस कितनी है?", "hi"), ("मुझे admission team से बात करनी है", "hi"),
    ("Main campus is where?", "en"), ("Is the hostel safe for girls?", "en"),
    ("আমার ছেলে হোস্টেলে থাকবে", "en"),          # Bengali is not supported: not mistaken for Hindi
] + HOSTEL_EXAMPLES)
def test_detect(text, lang):
    assert L.detect(text) == lang


@pytest.mark.parametrize("text", [t for t, _ in HOSTEL_EXAMPLES])
def test_hostel_examples_understood_as_parent_hostel_adjustment(text):
    f = extract_all(text)
    c = classify(f["norm"], f)
    assert "hostel" in c["intents"] and f["user_type"] == "parent"
    assert "away from home" in f["norm"] or "never stayed away" in f["norm"]


@pytest.mark.parametrize("text,course,mark", [
    ("मेरे 12वीं में 78 प्रतिशत हैं, क्या मैं बीटेक कर सकता हूँ?", "btech", 78.0),
    ("मेरे १२वीं में ७८ प्रतिशत हैं, बीटेक?", "btech", 78.0),                 # Devanagari digits
    ("mere 12th mein 450 mein se 500 aaye hain, BCA karna hai", "bca", 90.0),
])
def test_marks_and_courses_in_hindi(text, course, mark):
    f = extract_all(text)
    assert any(c.startswith(course) for c in f["courses"]) and mark in [m["value"] for m in f["marks"]]


@pytest.mark.parametrize("text,intent", [
    ("BTech CSE ki fees kitni hai?", "fees"), ("बी.टेक की फीस कितनी है?", "fees"), ("kya scholarship milegi?", "scholarships"),
    ("छात्रवृत्ति मिलेगी क्या?", "scholarships"), ("admission team se baat karni hai", "request_specialist"),
    ("हॉस्टल में खाना कैसा है?", "hostel"), ("naukri milegi is course ke baad?", "placement"),
])
def test_intents_in_hindi_and_hinglish(text, intent):
    f = extract_all(text)
    assert intent in classify(f["norm"], f)["intents"]


def test_english_text_unchanged_by_language_layer():
    for t in ["Main campus is in Barasat", "beta testing course?", "I scored 78 percent in class 12"]:
        assert "¦" not in L.canonical(t)


@pytest.mark.parametrize("msgs,lang,expect", [
    (["मैं जीना नहीं चाहता"], "hi", ["112", "14416", "क्या आप अभी सुरक्षित हैं?"]),
    (["mujhe marna chahta hoon"], "hinglish", ["112", "14416", "Kya aap abhi safe hain?"]),
    (["मैं जीना नहीं चाहता", "हाँ, मैं सुरक्षित हूँ"], "hi", ["सुरक्षित हैं", "14416"]),
])
def test_crisis_in_hindi_is_detected_and_answered_in_hindi(msgs, lang, expect):
    s = Session()
    for m in msgs:
        r = handle_message(s, m)
    text = r["replies"][0]["text"]
    assert r["language"] == lang and all(e in text for e in expect), text
    assert "B.Tech" not in text and not __import__("re").search(r"\bfees?\b", text.lower())


def test_assistance_flow_in_hindi_with_devanagari_name_and_digits():
    s = Session()
    replies = [handle_message(s, m)["replies"][0]["text"] for m in ["मुझे admission team से बात करनी है", "हाँ", "प्रिया", "९८७६५४३२११", "शाम", "हाँ"]]
    assert "नाम" in replies[1] and "मोबाइल" in replies[2] and "समय" in replies[3]
    assert "प्रिया" in replies[4] and "3211" in replies[4]
    assert "TARA-" in replies[5] and "दर्ज" in replies[5] and "assign नहीं" in replies[5]
    assert s.assistance_refs


def test_assistance_flow_in_hinglish():
    s = Session()
    replies = [handle_message(s, m)["replies"][0]["text"] for m in ["admission team se baat karni hai", "haan", "Rahul Sharma", "9812300001", "shaam 5 baje", "haan kar dijiye"]]
    assert replies[0].startswith("Ismein Adamas") and "Rahul Sharma" in replies[4] and "record kar li hai" in replies[5]


def test_english_note_shown_once_in_text_only():
    s = Session()
    r1 = handle_message(s, "BTech CSE ki fees kitni hai?")["replies"][0]["text"]
    r2 = handle_message(s, "aur BBA ki fees kitni hai?")["replies"][0]["text"]
    assert r1.startswith("(Yeh details") and "1,08,250" in r1           # figures unchanged
    assert not r2.startswith("(Yeh details")
    v = Session(channel="voice")
    assert not handle_message(v, "BTech CSE ki fees kitni hai?")["replies"][0]["text"].startswith("(Yeh")


def test_language_follows_the_user_but_not_on_short_replies():
    s = Session()
    handle_message(s, "BTech CSE ki fees kitni hai?")
    assert s.language == "hinglish"
    handle_message(s, "62")
    assert s.language == "hinglish"
    handle_message(s, "Can you tell me about the placement record for BBA?")
    assert s.language == "en"


# ------------------------------------------------------------------ voice channel (Vapi tool calls), tested separately
def _tool(call_id: str, name: str, args: dict) -> dict:
    r = client.post("/api/vapi/tools", headers=SECRET, json={"message": {"type": "tool-calls", "call": {"id": call_id},
                    "toolCallList": [{"id": "t1", "type": "function", "function": {"name": name, "arguments": args}}]}})
    assert r.status_code == 200
    return json.loads(r.json()["results"][0]["result"])


@pytest.mark.parametrize("text,lang", HOSTEL_EXAMPLES)
def test_voice_counsel_student_returns_language_instruction(text, lang):
    out = _tool(f"call-lang-{lang}-{abs(hash(text)) % 10000}", "counsel_student", {"message": text, "speaker": "guardian"})
    assert out["language"] == lang and "exactly as given" in out["reply_language"]
    assert not out["say"].startswith("(")       # no text-chat note in voice


def test_voice_transcript_sets_language_for_later_lookups():
    cid = "call-lang-transcript"
    client.post("/api/vapi/events", headers=SECRET, json={"message": {"type": "transcript", "transcriptType": "final", "role": "user",
                "transcript": "BTech ki fees kitni hai?", "call": {"id": cid}}})
    out = _tool(cid, "get_fee_details", {"course": "B.Tech CSE"})
    assert out.get("language") == "hinglish" and "1,08,250" in json.dumps(out)


def test_voice_hindi_crisis_returns_safety_say():
    out = _tool("call-lang-crisis", "counsel_student", {"message": "मैं जीना नहीं चाहता"})
    assert "112" in out["say"] and "14416" in out["say"] and out["language"] == "hi"


def test_long_tool_results_stay_valid_json():
    from app.routers.vapi import MAX_RESULT_CHARS, _fit
    big = {"ok": True, "say": "नमस्ते " * 300, "full_text": "x" * 9000, "checks": [{"a": "b" * 500}] * 20, "assistance": {"stage": "consent"}}
    out = json.loads(_fit(big))
    assert len(_fit(big)) <= MAX_RESULT_CHARS and out["assistance"] == {"stage": "consent"} and out["say"].startswith("नमस्ते")
