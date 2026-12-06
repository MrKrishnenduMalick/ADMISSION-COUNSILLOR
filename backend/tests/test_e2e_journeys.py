"""The 12 end-to-end journeys from Part 16, driven through the HTTP API (FastAPI TestClient) exactly as the web app does.
Each journey's transcript is written to docs/E2E_JOURNEYS.md when E2E_WRITE=1, so the report shows what Tara actually said."""

import os
import pathlib
import re

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
TRANSCRIPTS: dict[str, list[tuple[str, str]]] = {}
FORBIDDEN = re.compile(r"transferr(ed|ing) you|connecting you to|has been assigned to|callback (is|has been) scheduled|i'?ve notified the team|2026-27 (fee|scholarship)", re.I)


def talk(name: str, messages: list[str], resume_id: str | None = None) -> tuple[str, list[str], dict]:
    s = client.post("/api/sessions", json={"channel": "text", **({"resume_id": resume_id} if resume_id else {})}).json()
    sid = s["session_id"]
    log = TRANSCRIPTS.setdefault(name, [])
    if s.get("greeting"):
        log.append(("Tara", s["greeting"]))
    if s.get("resumed"):
        log.append(("Tara", s["transcript"][-1]["text"]))
    replies, last = [], {}
    for m in messages:
        r = client.post(f"/api/sessions/{sid}/messages", json={"text": m})
        assert r.status_code == 200, r.text
        last = r.json()
        text = "\n\n".join(x["text"] for x in last["replies"])
        assert not FORBIDDEN.search(text), f"forbidden claim in: {text[:200]}"
        assert all(x["agent"] == "tara" for x in last["replies"]), "only Tara ever replies"
        log += [("Student", m), ("Tara", text)]
        replies.append(text)
    return sid, replies, last


def staff_headers() -> dict:
    tok = client.post("/api/admin/login", json={"password": os.environ["DASHBOARD_PASSWORD"], "staff_name": "Priya Das"}).json()["token"]
    return {"Authorization": f"Bearer {tok}"}


def test_01_undecided_student():
    _, r, last = talk("Undecided student", ["I don't know what to study after class 12", "I like computers and solving problems",
                                            "AI and machine learning", "I'm in class 12 science with Physics, Chemistry, Maths and English, 78%"])
    assert r[1].count("?") <= 1 and "?" in r[1]
    assert re.search(r"B\.Tech CSE \(Artificial Intelligence", r[3])
    assert last["journey"]["progress"] >= 40


def test_02_clear_programme_goal_skips_discovery():
    _, r, _ = talk("Student with a clear programme goal", ["I want to do BBA. I'm in class 12 commerce, 72%."])
    assert "BBA" in r[0] and "Eligible" in r[0]
    assert "Which sounds most like you" not in r[0]   # no discovery question when the goal is already known


def test_03_eligibility_check():
    _, r, _ = talk("Student checking eligibility", ["I got 57% in PCM. Can I do B.Tech CSE?"])
    assert "Not eligible" in r[0] and "60%" in r[0]
    assert re.search(r"options|Programmes|instead|qualify", r[0])


def test_04_comparing_programmes():
    _, r, _ = talk("Student comparing programmes", ["I'm in class 12 science with Physics, Chemistry, Maths and English, 80%",
                                                    "Compare B.Tech CSE and BCA"])
    assert "B.Tech" in r[1] and "BCA" in r[1] and "8,95,800" in r[1] and "5,62,680" in r[1]


def test_05_fees():
    _, r, _ = talk("Student asking about fees", ["What is the fee for MBA?"])
    assert "8,76,600" in r[0] and "2,09,720" in r[0] and "2027" in r[0]


def test_06_scholarships():
    _, r, _ = talk("Student asking about scholarships", ["I got 91% in class 12 PCM and my JEE Main rank is 45000. What scholarship can I get for B.Tech CSE?"])
    assert "50%" in r[0] and "25%" in r[0] and re.search(r"highest", r[0])


def test_07_placements_no_guarantee():
    _, r, _ = talk("Student asking about placements", ["What is the average package and which companies recruit?"])
    assert re.search(r"can'?t guarantee|no university can guarantee", r[0])
    assert not re.search(r"average (package|salary) (is|of) (rs|₹|\d)", r[0], re.I)


def test_08_parent_academic_and_career_value():
    _, r, _ = talk("Parent asking about academic and career value", ["I'm a parent. Is Adamas recognised and is B.Tech CSE worth it for my son's career?"])
    assert "NAAC" in r[0] or "UGC" in r[0]
    assert re.search(r"general guidance|can'?t guarantee|career", r[0], re.I)


def test_09_incomplete_information_asks_one_question():
    _, r, _ = talk("Student with incomplete information", ["Am I eligible for B.Pharm?"])
    assert r[0].count("?") == 1 and re.search(r"percent|subjects|Class 12", r[0])


def test_10_contradictory_information():
    _, r, _ = talk("Student with contradictory information", ["Student: I got 72% in PCM. Guardian: no, the final result is 58%.", "Can I do B.Tech CSE?",
                                                               "58 is the final marksheet"])
    assert "72" in r[1] and "58" in r[1] and "Eligible" not in r[1]
    assert "Not eligible" in r[2] or "58%" in r[2]


def test_11_requesting_a_human_end_to_end():
    sid, r, last = talk("Student requesting a human", ["I want to talk to someone from the admission team", "yes", "Ananya Bose", "9830098301", "evening", "yes"])
    assert "?" in r[0] and "May I take" in r[0]                        # permission first
    ref = re.search(r"TARA-\d{6}-[A-Z0-9]{5}", r[-1]).group(0)
    assert "No one has been assigned yet" in r[-1]
    h = staff_headers()
    q = client.get("/api/dashboard/requests?status=pending", headers=h).json()
    assert any(x["reference"] == ref for x in q)
    u = client.patch(f"/api/dashboard/requests/{ref}", headers=h, json={"status": "in_progress", "assigned_to": "Priya Das", "note": "Calling at 6"})
    assert u.status_code == 200
    seen = client.get(f"/api/sessions/{sid}/assistance/{ref}").json()
    assert seen["status"] == "in_progress" and seen["assigned_to"] == "Priya Das" and seen["phone"].endswith("8301") and "9830098301" not in seen["phone"]
    r2 = client.post(f"/api/sessions/{sid}/messages", json={"text": f"What's the status of {ref}?"}).json()
    TRANSCRIPTS["Student requesting a human"] += [("Student", f"(after staff update) What's the status of {ref}?"), ("Tara", r2["replies"][0]["text"])]
    assert re.search(r"picked up|in progress|working", r2["replies"][0]["text"], re.I)


def test_12_returning_student_continues():
    sid, _, _ = talk("Returning student continuing an earlier conversation", ["My name is Rohan. I'm in class 12 science with Physics, Chemistry, Maths and English, 81%",
                                                                              "I'm interested in cyber security"])
    _, r, last = talk("Returning student continuing an earlier conversation", ["What are the fees?"], resume_id=sid)
    assert "Rohan" in TRANSCRIPTS["Returning student continuing an earlier conversation"][-3][1]   # welcome back by name
    assert "Cyber" in r[0] and re.search(r"\d,\d{2},\d{3}", r[0])                                # no re-asking: fees for the remembered interest


@pytest.fixture(scope="module", autouse=True)
def write_report():
    yield
    if os.environ.get("E2E_WRITE") != "1":
        return
    out = ["# End-to-end journeys (actual transcripts)", "",
           "Generated by `E2E_WRITE=1 pytest tests/test_e2e_journeys.py`, which drives the HTTP API exactly as the web app does. These are the real replies from this run.", ""]
    for name, log in TRANSCRIPTS.items():
        out += [f"## {name}", ""]
        out += [f"**{who}:** {txt}".replace("\n\n", "\n\n> ") + "\n" for who, txt in log]
    path = pathlib.Path(__file__).resolve().parents[2] / "docs" / "E2E_JOURNEYS.md"
    path.write_text("\n".join(out), encoding="utf-8")
