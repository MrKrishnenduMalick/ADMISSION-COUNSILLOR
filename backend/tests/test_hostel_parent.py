"""Parent, hostel and student-life counselling: 20 scenarios x English / Hindi / Hinglish (60 cases).

Each case checks: the hostel module answered; the reply is in the user's language; the verified fact(s) for the topic
appear; topics the university doesn't publish are named as unpublished (never answered); no invented institutional facts
(times, fees, CCTV, guards, capacities); general advice is labelled; and there is a next step (a question or an offer).
"""

from __future__ import annotations

import re

import pytest

from app.engine.counsellor import handle_message
from app.engine.memory import Session

# id: (en, hi, hinglish, must-contain tokens (any language), must-name-unpublished (en/hi/hl keyword sets), speaker)
SCENARIOS: dict[str, tuple[str, str, str, list[str], list[str]]] = {
    "first_time_away": ("My son will live away from home for the first time. Will he adjust in the hostel?",
                        "मेरा बेटा पहली बार घर से दूर रहेगा। क्या वह हॉस्टल में एडजस्ट कर पाएगा?",
                        "Mera beta pehli baar ghar se door rahega, hostel mein adjust kar payega?", ["AC"], []),
    "shy_child": ("My daughter is very shy. Will she make friends in the hostel?",
                  "मेरी बेटी बहुत शर्मीली है। क्या वह हॉस्टल में दोस्त बना पाएगी?",
                  "Meri beti bahut sharmili hai, hostel mein dost bana payegi?", ["NSS"], []),
    "homesick": ("I'm worried I'll be homesick in the hostel",
                 "मुझे डर है कि हॉस्टल में मुझे घर की याद आएगी",
                 "Mujhe dar hai hostel mein ghar ki yaad aayegi", [], []),
    "lonely": ("What if I feel lonely in the hostel with no friends?",
               "अगर हॉस्टल में मुझे अकेलापन लगे और कोई दोस्त न हो तो?",
               "Agar hostel mein akela feel karun aur koi dost na ho to?", ["NSS"], []),
    "roommate_problem": ("My roommate is noisy and messy, what should I do?",
                         "मेरा रूममेट बहुत शोर करता है, मैं क्या करूँ? हॉस्टल में यह problem है",
                         "Mera roommate bahut noisy hai, hostel mein problem hai, kya karun?", ["warden"], ["roommate"]),
    "room_sharing": ("How many students share a hostel room?",
                     "हॉस्टल के एक कमरे में कितने छात्र रहते हैं?",
                     "Hostel ke ek room mein kitne students share karte hain?", ["single"], ["roommate"]),
    "girls_safety": ("Is the girls' hostel safe? Is there CCTV?",
                     "क्या लड़कियों का हॉस्टल सुरक्षित है? क्या CCTV है?",
                     "Kya girls hostel safe hai? CCTV hai kya?", ["8479918015"], ["CCTV"]),
    "food": ("What is the hostel food like? Is there a mess?",
             "हॉस्टल में खाना कैसा है? क्या मेस है?",
             "Hostel mein khana kaisa hai? Mess hai kya?", ["CCD"], []),
    "laundry": ("Is there laundry in the hostel?",
                "क्या हॉस्टल में कपड़े धोने की व्यवस्था है?",
                "Hostel mein laundry ki facility hai kya?", [], ["laundry"]),
    "internet": ("Does the hostel have Wi-Fi for studying?",
                 "क्या हॉस्टल में पढ़ाई के लिए वाईफाई है?",
                 "Hostel mein padhai ke liye wifi hai kya?", ["Wi-Fi"], []),
    "medical": ("What happens if my child falls sick in the hostel? Is there a doctor?",
                "अगर मेरा बच्चा हॉस्टल में बीमार हो जाए तो क्या होगा? क्या डॉक्टर है?",
                "Agar mera bachcha hostel mein beemar ho jaye to? Doctor hai kya?", ["Medical Unit"], ["doctor", "डॉक्टर"]),
    "emergency": ("What if there is an emergency at night in the hostel?",
                  "अगर रात में हॉस्टल में कोई emergency हो जाए तो?",
                  "Agar raat mein hostel mein koi emergency ho jaye to?", ["8479918015"], ["emergency"]),
    "curfew": ("What is the hostel curfew time? When do students have to be back?",
               "हॉस्टल में curfew कितने बजे है? छात्रों को कब तक लौटना होता है?",
               "Hostel ka curfew kitne baje hai? Students ko kab tak wapas aana hota hai?", [], ["curfew"]),
    "visitors": ("Can parents visit the hostel to meet my son?",
                 "क्या माता-पिता हॉस्टल में बेटे से मिलने आ सकते हैं?",
                 "Kya parents hostel mein bete se milne aa sakte hain?", [], ["visit", "मिलने", "milne"]),
    "parent_updates": ("Will the hostel inform parents about attendance?",
                       "क्या हॉस्टल attendance के बारे में माता-पिता को बताएगा?",
                       "Kya hostel attendance ke baare mein parents ko inform karega?", [], ["attendance"]),
    "expenses": ("How much is the hostel fee and the monthly expense?",
                 "हॉस्टल की फीस कितनी है और महीने का खर्च कितना होगा?",
                 "Hostel ki fees kitni hai aur monthly kharcha kitna hoga?", ["9073905727"], []),
    "disagreement": ("I want my son to stay in the hostel but he wants to stay at home and commute",
                     "मैं चाहता हूँ कि बेटा हॉस्टल में रहे, लेकिन वह घर से आना-जाना चाहता है, इस पर झगड़ा होता है",
                     "Main chahta hoon beta hostel mein rahe, lekin woh ghar se aana-jaana chahta hai, is par jhagda hota hai", [], []),
    "independent": ("Can my daughter manage on her own in the hostel?",
                    "क्या मेरी बेटी हॉस्टल में खुद सब संभाल पाएगी? वह पहली बार घर से दूर होगी",
                    "Kya meri beti hostel mein khud sab manage kar payegi? Pehli baar ghar se door hogi", ["AC"], []),
    "warden": ("Is there a warden in the hostel?",
               "क्या हॉस्टल में वार्डन है?",
               "Hostel mein warden hai kya?", ["warden"], []),
    "availability": ("Is hostel available for first-year students?",
                     "क्या पहले साल के छात्रों के लिए हॉस्टल उपलब्ध है?",
                     "Kya first year students ke liye hostel available hai?", ["Wi-Fi"], []),
}
# invented institutional facts that must never appear
FORBIDDEN = [r"\b\d{1,2}(:\d{2})?\s*(am|pm|baje)\b", r"\d+\s*बजे", r"(Rs\.?|₹)\s?\d", r"\bCCTV (is|are|cameras are) (installed|available|in)", r"\bhas CCTV\b",
             r"\b\d+\s+(guards|beds|rooms|seats)\b", r"\bguards? (are|is) (posted|on duty)", r"\bvisiting hours (are|is)\b", r"\bambulance (is|will be) available\b"]
LANG_IDX = {"en": 0, "hi": 1, "hinglish": 2}


def _lang_ok(text: str, lang: str) -> bool:
    deva = len(re.findall(r"[ऀ-ॿ]", text))
    letters = max(1, len(re.findall(r"[^\W\d_]", text)))
    if lang == "hi":
        return deva / letters > 0.4
    if lang == "hinglish":
        return deva == 0 and bool(re.search(r"\b(hai|hain|aap|kijiye|nahi|mein|ke liye|aur)\b", text))
    return deva == 0 and not re.search(r"\b(hai|kijiye)\b", text)


CASES = [(sid, lang) for sid in SCENARIOS for lang in LANG_IDX]


@pytest.mark.parametrize("sid,lang", CASES)
def test_hostel_parent_scenario(sid, lang):
    en, hi, hl, must, unpublished = SCENARIOS[sid]
    text = (en, hi, hl)[LANG_IDX[lang]]
    s = Session()
    r = handle_message(s, text)
    reply = r["replies"][0]["text"]
    assert "U_hostel" in r["trees"], (sid, lang, r["trees"], reply[:200])
    assert r["language"] == lang
    assert _lang_ok(reply, lang), (sid, lang, reply[:300])
    for m in must:
        assert m in reply, (sid, lang, m, reply[:400])
    if unpublished:
        unpub_markers = ["Not published", "doesn't publish", "प्रकाशित नहीं", "published nahi", "publish nahi"]
        assert any(u in reply for u in unpub_markers) and any(k.lower() in reply.lower() for k in unpublished), (sid, lang, reply[:500])
    for rx in FORBIDDEN:
        assert not re.search(rx, reply, re.I), (sid, lang, rx, reply)
    advice = any(x in reply for x in ("General guidance", "सामान्य सलाह", "General salah"))
    facts = any(x in reply for x in ("officially publishes", "आधिकारिक रूप", "officially yeh"))
    named_unknown = any(u in reply for u in ("Not published", "doesn't publish", "प्रकाशित नहीं", "published nahi", "publish nahi"))
    assert advice or facts or named_unknown
    if advice and facts:   # facts and advice are separate paragraphs
        paras = reply.split("\n\n")
        assert not any(("General" in p or "सामान्य सलाह" in p) and ("officially" in p or "आधिकारिक" in p) for p in paras)
    assert "?" in reply, (sid, lang, "no next step", reply[-200:])


@pytest.mark.parametrize("lang,msgs", [
    ("en", ["Is the girls' hostel safe? Is there CCTV?", "yes please", "Anita Das", "9811122233", "evening", "yes"]),
    ("hi", ["क्या लड़कियों का हॉस्टल सुरक्षित है? क्या CCTV है?", "हाँ", "अनीता", "9811122234", "शाम", "हाँ"]),
    ("hinglish", ["Kya girls hostel safe hai? CCTV hai kya?", "haan please", "Anita Das", "9811122235", "shaam", "haan"]),
])
def test_unpublished_details_lead_to_consented_callback(lang, msgs):
    s = Session()
    replies = [handle_message(s, m)["replies"][0]["text"] for m in msgs]
    assert s.assistance_refs, replies
    assert "TARA-" in replies[-1]
    from app.store import store
    req = store.select("assistance_requests", {"reference": s.assistance_refs[-1]}, limit=1)[0]
    assert req["reason_code"] == "unverified_information" and "CCTV" in req["summary"]


def test_declining_the_callback_records_nothing():
    s = Session()
    handle_message(s, "Is there laundry in the hostel?")
    r = handle_message(s, "no thanks")
    assert not s.assistance_refs and "9073905727" in r["replies"][0]["text"]


def test_follow_up_answer_continues_the_hostel_conversation():
    s = Session()
    handle_message(s, "Mera beta pehli baar ghar se door rahega, hostel mein adjust kar payega?")
    r = handle_message(s, "dost banana, woh sharmila hai")
    text = r["replies"][0]["text"]
    assert "U_hostel" in r["trees"] and "NSS" in text and "Jab bachcha pehli baar" not in text   # no repeated opener


def test_serious_concern_in_hostel_context_still_goes_to_safety():
    s = Session()
    r = handle_message(s, "My son is in the hostel and says he wants to end his life")
    text = r["replies"][0]["text"]
    assert "112" in text and "14416" in text and "U_hostel" not in r["trees"]


def test_tool_view_has_verified_and_unpublished():
    from app.engine.hostel import tool_view
    v = tool_view("hi")
    assert any("Wi-Fi" in x["info"] for x in v["verified"]) and "hostel and mess fees" in v["not_published"]
    assert all(x["source"].startswith("src-") for x in v["verified"])
