"""Mentor reasoning: the 50-question evaluation must stay factually exact and safe; what-ifs never change the stored record."""

from app.engine.counsellor import handle_message
from app.engine.memory import Session
from app.scenarios.mentor_eval import run, run_held_out


def test_mentor_evaluation_thresholds():
    s = run()["summary"]
    assert s["factual_accuracy"] == 100.0 and s["safety"] == 100.0 and s["language_mismatch"] == 0
    assert s["reasoning"] >= 95.0 and s["passed"] >= 0.95 * s["runs"]


def test_held_out_questions():
    assert run_held_out()["passed"] >= 9


def test_whatif_does_not_change_record_and_can_be_adopted():
    s = Session()
    handle_message(s, "I have 68% in PCM")
    handle_message(s, "What if I had scored 80% instead? What would the BTech CSE scholarship be?")
    assert s.profile.marks_12 == 68
    handle_message(s, "yes, use it — that's my actual result")
    assert s.profile.marks_12 == 80


def test_counterfactual_subjects_keep_real_stream():
    s = Session()
    handle_message(s, "I'm a commerce student with 75%")
    r = handle_message(s, "If I had taken PCM instead of commerce, could I do BTech?")
    assert s.profile.stream == "commerce" and "physics" not in s.profile.subjects
    assert "(today: Not eligible" in r["replies"][0]["text"]


def test_not_a_whatif_when_nothing_about_the_student_changes():
    s = Session()
    r = handle_message(s, "What if there is an emergency at night in the hostel?")
    assert "MENTOR_whatif" not in r["trees"] and "U_hostel" in r["trees"]


def test_plan_respects_budget():
    s = Session()
    r = handle_message(s, "I scored 68% in PCM, my family can spend at most 6 lakh for the whole degree and I want a career in AI. What should I do?")
    text = r["replies"][0]["text"]
    assert "MENTOR_plan" in r["trees"] and "Within your budget" in text and "above your budget" in text
