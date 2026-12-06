"""Human assistance requests (Part 3). There is no call transfer and no second assistant.

When a student asks for a person, or Tara determines that an official decision or human help is needed, Tara:
explains the admission team can help -> asks permission -> collects name, phone and a convenient time ->
validates -> confirms -> saves a structured request with a unique reference -> tells the truth about what
has (and has not) happened.

Independent states, never implied by one another:
  status               pending | in_progress | resolved | closed           (workflow, set by staff)
  notification_status  not_configured | pending | delivered | failed       (only "delivered" after a 2xx; "pending" while sending)
  stage (derived)      recorded -> notification_pending | notification_delivered -> staff_assigned -> callback_scheduled -> resolved | closed
  assigned_to          null until a staff member is assigned
  callback_scheduled_at null until staff record a real scheduled time
"""

from __future__ import annotations

import logging
import re
import secrets
import time
from typing import Any

import httpx

from app.engine import language as L
from app.config import settings
from app.engine.memory import Session
from app.security import mask_phone, phone_hash
from app.store import store

log = logging.getLogger("tara.assistance")

STATUSES = ("pending", "in_progress", "resolved", "closed")
TRANSITIONS = {"pending": {"in_progress", "resolved", "closed"}, "in_progress": {"pending", "resolved", "closed"},
               "resolved": {"in_progress"}, "closed": {"pending"}}
PRIORITIES = ("high", "medium", "normal")
REASONS = {
    "explicit_request": ("Student asked to speak with the admission team", "normal"),
    "callback_request": ("Student asked for a call back", "normal"),
    "exceptional_admission_decision": ("Exception to published admission criteria requested", "medium"),
    "official_authority_required": ("Needs an official decision (e.g. migration credits, refund or fee dispute, grievance)", "medium"),
    "unresolved_after_attempts": ("Question Tara could not answer from verified information", "normal"),
    "unverified_information": ("Question needs information the university has not published", "normal"),
    "high_risk": ("Safety or welfare concern", "high"),
    "wellbeing_support": ("Student asked for a call back after a wellbeing conversation (no details recorded)", "high"),
}
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O/1/I to keep references readable over the phone

YES = (r"\b(yes|yeah|yep|sure|ok|okay|please do|go ahead|of course|fine|alright|correct|right|haan|han|ha|hya|ji|bilkul|theek hai|thik hai|"
       r"kar do|kar dijiye|kijiye|sahi hai)\b|(हाँ|हां|जी|बिल्कुल|ठीक है|कर दीजिए|सही है)")
NO = r"\b(no|nope|not now|don'?t|do not|never mind|nevermind|cancel|forget it|na|nah|stop|nahi|nahin|mat)\b|(नहीं|मत करो|मत कीजिए)"
TIME_WORDS = {
    "morning": ("09:00", "12:00"), "afternoon": ("12:00", "16:00"), "evening": ("16:00", "19:00"),
    "anytime": (None, None), "any time": (None, None), "weekend": (None, None), "tomorrow": (None, None), "today": (None, None),
}


# ------------------------------------------------------------------ validation
def normalize_phone(raw: str) -> str | None:
    """Indian mobile (10 digits starting 6-9, optional +91/0) or international E.164 (+ and 8-15 digits)."""
    if not raw:
        return None
    s = re.sub(r"[\s().-]", "", raw)
    if re.fullmatch(r"(\+91|91|0)?[6-9]\d{9}", s):
        return "+91" + s[-10:]
    if re.fullmatch(r"\+[1-9]\d{7,14}", s):
        return s
    return None


def find_phone(text: str) -> str | None:
    text = L.ascii_digits(text)
    for m in re.finditer(r"\+?\d[\d\s().-]{7,18}\d", text):
        p = normalize_phone(m.group(0))
        if p:
            return p
    return None


def validate_name(raw: str | None) -> str | None:
    if not raw:
        return None
    name = re.sub(r"\s+", " ", raw).strip(" .,'-")
    if re.fullmatch(r"[\u0900-\u097F][\u0900-\u097F .]*", name) and 2 <= len(name) <= 60 and not re.search(r"[\u0966-\u096F]", name) \
            and not re.search(r"हाँ|हां|नहीं|ठीक|सुबह|शाम|दोपहर|कल|जी$", name):
        return name                    # a name written in Devanagari is kept as written
    if 2 <= len(name) <= 60 and re.fullmatch(r"[A-Za-z][A-Za-z .'-]*", name) and not re.search(r"\d", name) \
            and not any(w.lower() in NAME_STOP | {"now", "later", "today", "tonight", "any", "time", "anytime", "whenever", "asap", "urgent", "soon"} for w in name.split()):
        return " ".join(w.capitalize() for w in name.split())
    return None


NAME_STOP = {"haan", "han", "ji", "nahi", "theek", "thik", "subah", "shaam", "dopahar", "kal", "abhi", "yes", "no", "okay", "ok", "sure", "hello", "hi", "thanks", "thank", "please", "the", "my", "evening", "morning",
             "afternoon", "anytime", "call", "me", "phone", "number", "is", "it", "a", "and", "student", "parent", "tomorrow",
             "free", "available", "busy", "fine", "good", "interested", "not", "looking", "calling", "from", "in", "at", "on", "only",
             "worried", "confused", "here", "sure", "just", "also", "very", "really", "sorry", "done", "going", "applying", "unable"}


def find_name(text: str) -> str | None:
    h = re.search(r"(?:मेरा नाम|नाम)\s+([\u0900-\u097F]+(?:\s+[\u0900-\u097F]+)?)\s+(?:है|हैं)|\b(?:mera naam|naam)\s+([A-Za-z]+(?:\s+[A-Za-z]+)?)\s+(?:hai|h)\b", text, re.I)
    if h:
        return validate_name(h.group(1) or h.group(2))
    m = re.search(r"\b(?:my name is|name is|i am|i'm|this is|it's|call me|name:)\s+([A-Za-z][A-Za-z.'-]+(?:\s+[A-Za-z][A-Za-z.'-]+)?)", text, re.I)
    if m:
        cand = m.group(1)
        if not any(w.lower() in NAME_STOP for w in cand.split()):
            return validate_name(cand)
    return None


def validate_email(raw: str | None) -> str | None:
    if raw and re.fullmatch(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", raw.strip()):
        return raw.strip().lower()
    return None


def find_time(text: str) -> dict[str, Any] | None:
    t = L.canonical(text).lower()      # "shaam 5 baje" / "शाम" -> evening
    m = re.search(r"\b(?:after|before|around|at|between)?\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", t)
    window = None
    for word, w in TIME_WORDS.items():
        if word in t:
            window = (word, w)
            break
    if not m and not window:
        return None
    return {"text": text.strip()[:80], "window": window[0] if window else None,
            "from": window[1][0] if window else None, "to": window[1][1] if window else None}


# ------------------------------------------------------------------ references & persistence
def new_reference() -> str:
    for _ in range(10):
        ref = "TARA-" + time.strftime("%y%m%d", time.gmtime()) + "-" + "".join(secrets.choice(ALPHABET) for _ in range(5))
        if not store.select("assistance_requests", {"reference": ref}, limit=1):
            return ref
    raise RuntimeError("could not allocate a unique reference")


def _event(request_id: str, event_type: str, actor: str, note: str | None = None, from_value: Any = None, to_value: Any = None) -> None:
    store.insert("assistance_request_events", {"request_id": request_id, "event_type": event_type, "actor": actor,
                                               "from_value": None if from_value is None else str(from_value),
                                               "to_value": None if to_value is None else str(to_value), "note": note})


def is_suppressed(phone: str | None) -> bool:
    return bool(phone) and bool(store.select("contact_suppressions", {"phone_hash": phone_hash(phone)}, limit=1))


def _notify(req: dict[str, Any]) -> tuple[str, str | None]:
    """Deliver an alert to the admission team's own webhook (e.g. a Slack/Teams/email bridge) if configured.
    Only a 2xx response counts as delivered. Contact details are not included in the alert."""
    if not settings.notify_webhook_url:
        return "not_configured", None
    try:
        r = httpx.post(settings.notify_webhook_url, timeout=5.0, json={
            "type": "tara.assistance_request", "reference": req["reference"], "priority": req["priority"],
            "reason": req["reason"], "summary": req["summary"][:500], "created_at": req.get("created_at"),
            "note": "Open the Tara staff dashboard to see contact details."})
        if 200 <= r.status_code < 300:
            return "delivered", None
        return "failed", f"HTTP {r.status_code}"
    except Exception as e:  # noqa: BLE001
        return "failed", type(e).__name__


def create_request(s: Session, *, name: str, phone: str, reason_code: str, summary: str, preferred_time: dict[str, Any] | None,
                   email: str | None = None, consent: bool = True, source: str = "conversation") -> dict[str, Any]:
    """Validate and persist a request. Returns {ok, reference, status, notification_status, persisted, duplicate_of?} or errors."""
    errors = {}
    vname, vphone = validate_name(name), normalize_phone(phone or "")
    if not consent:
        errors["consent"] = "The student has not agreed to share contact details."
    if not vname:
        errors["name"] = "Please provide a valid name (letters only)."
    if not vphone:
        errors["phone"] = "Please provide a valid 10-digit Indian mobile number, or an international number starting with +."
    if email and not validate_email(email):
        errors["email"] = "That email address doesn't look valid."
    if reason_code not in REASONS:
        reason_code = "explicit_request"
    if errors:
        return {"ok": False, "errors": errors}
    if is_suppressed(vphone):
        return {"ok": False, "errors": {"phone": "This number is on the do-not-contact list, so a callback request can't be recorded for it."}, "suppressed": True}
    ph = phone_hash(vphone)  # type: ignore[arg-type]
    open_dupes = [r for r in store.select("assistance_requests", {"phone_hash": ph}, limit=20) if r.get("status") in ("pending", "in_progress")]
    if open_dupes:
        dup = open_dupes[0]
        _event(dup["id"], "duplicate_contact", "tara", note=f"Same contact asked again ({reason_code}): {summary[:300]}")
        if dup["reference"] not in s.assistance_refs:
            s.assistance_refs.append(dup["reference"])
        return {"ok": True, "duplicate_of": dup["reference"], "reference": dup["reference"], "status": dup["status"],
                "notification_status": dup.get("notification_status"), "persisted": True}
    reason_text, priority = REASONS[reason_code]
    p = s.profile
    row = {
        "id": secrets.token_hex(12), "reference": new_reference(), "session_id": s.id, "channel": s.channel, "source": source,
        "status": "pending", "priority": priority, "reason_code": reason_code, "reason": reason_text, "summary": summary[:1000],
        "student_name": vname, "phone": vphone, "phone_hash": ph, "phone_last4": vphone[-4:], "email": validate_email(email) if email else None,  # type: ignore[index]
        "preferred_callback_time": (preferred_time or {}).get("text"), "preferred_window": (preferred_time or {}).get("window"),
        "consent_contact": True, "consent_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "notification_status": "not_configured", "assigned_to": None, "callback_scheduled_at": None, "resolved_at": None,
        "profile": {k: v for k, v in p.known().items() if k not in ("name",)},
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    if settings.notify_webhook_url:
        row["notification_status"] = "pending"          # set before the attempt, so an interrupted delivery never looks delivered
    saved = store.insert("assistance_requests", row)
    persisted = saved.get("_persisted", True) is not False
    _event(row["id"], "recorded", "tara", note=f"Recorded from {s.channel} conversation", to_value="pending")
    notif, err = _notify({**row, "created_at": saved.get("created_at")})
    store.update("assistance_requests", {"id": row["id"]}, {"notification_status": notif, "notification_error": err,
                                                            "notification_attempted_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) if notif != "not_configured" else None})
    _event(row["id"], f"notification_{notif}", "system", note=err)
    s.assistance_refs.append(row["reference"])
    p.contact_consent = True
    if not p.name:
        p.name = vname
    store.upsert("leads", {"id": ph, "session_id": s.id, "name": vname, "phone_hash": ph, "phone_last4": vphone[-4:], "user_type": p.user_type,  # type: ignore[index]
                           "qualification": p.qualification, "marks_12": p.marks_12, "marks_ug": p.marks_ug, "interests": p.interests,
                           "courses": list(dict.fromkeys(p.course_interest + s.recommended_courses))[:8], "stage": "assistance_requested",
                           "channel": s.channel, "consent_contact": True})
    s.outcome = "human_assistance_requested"
    return {"ok": True, "reference": row["reference"], "status": "pending", "priority": priority, "notification_status": notif, "persisted": persisted}


def describe_outcome(res: dict[str, Any], name: str | None = None, lang: str = "en") -> str:
    """The only words Tara uses to report a request — each status stated exactly as it is."""
    if lang in ("hi", "hinglish") and res.get("ok") and res.get("persisted", True) and res.get("duplicate_of"):
        if lang == "hi":
            return (f"धन्यवाद{', ' + name if name else ''}। admission team के पास आपकी एक request पहले से खुली है, reference {res['reference']}। मैंने आज का सवाल "
                    "उसी में जोड़ दिया है, नई request नहीं बनाई। यह अभी भी team member का इंतज़ार कर रही है; कॉल का समय अभी तय नहीं हुआ है।")
        return (f"Shukriya{', ' + name if name else ''}. Admission team ke paas aapki ek request pehle se open hai, reference {res['reference']}. Maine aaj ka sawaal "
                "usi mein jod diya hai, nayi request nahi banayi. Yeh abhi bhi team member ka intezaar kar rahi hai; call ka time abhi fix nahi hua hai.")
    if lang in ("hi", "hinglish") and res.get("ok") and res.get("persisted", True) and not res.get("duplicate_of"):
        delivered = res.get("notification_status") == "delivered"
        if lang == "hi":
            return (f"धन्यवाद{', ' + name if name else ''}। मैंने Adamas admission team के लिए आपकी request दर्ज कर ली है। आपका reference {res['reference']} है। "
                    + ("इसकी सूचना admission team के notification channel पर पहुँच गई है। " if delivered else "यह अब admission team की request queue में है। ")
                    + "अभी किसी को assign नहीं किया गया है और कॉल का समय तय नहीं हुआ है, इसलिए किसी खास समय का इंतज़ार मत कीजिए — ज़रूरी हो तो 1800 419 7423 पर कॉल कीजिए।")
        return (f"Shukriya{', ' + name if name else ''}. Maine Adamas admission team ke liye aapki request record kar li hai. Aapka reference {res['reference']} hai. "
                + ("Iska alert admission team ke notification channel par pahunch gaya hai. " if delivered else "Yeh ab admission team ki request queue mein hai. ")
                + "Abhi kisi ko assign nahi kiya gaya hai aur call ka time fix nahi hua hai, isliye kisi specific time ka intezaar mat kijiye — urgent ho to 1800 419 7423 par call kijiye.")
    if not res.get("ok"):
        return "I couldn't record the request: " + "; ".join(res.get("errors", {}).values())
    if not res.get("persisted", True):
        return ("I'm sorry — a technical problem stopped me saving your request, so please call the admissions line on 1800 419 7423 "
                "or the helpdesk on 9073905727 directly.")
    who = f"Thank you, {name}. " if name else "Thank you. "
    if res.get("duplicate_of"):
        return (who + f"You already have an open request with the admission team, reference {_spell(res['reference'])}. "
                "I've added today's question to it rather than creating a duplicate. It's still waiting for a team member; no callback time has been set yet.")
    notif = ("An alert about it was delivered to the admission team's notification channel. " if res.get("notification_status") == "delivered"
             else "It's now in the admission team's request queue. ")
    return (who + f"I've recorded your request for the Adamas admission team. Your reference is {_spell(res['reference'])}. " + notif +
            "No one has been assigned yet and no callback time has been fixed, so please don't wait on a specific time — "
            "if it's urgent you can call 1800 419 7423.")


def _spell(ref: str) -> str:
    return ref


# ------------------------------------------------------------------ conversational collection (text engine)
def start(s: Session, reason_code: str, summary: str, intro: str | None = None) -> str:
    if s.profile.do_not_contact:
        return L.tr(s, "You asked earlier not to be contacted, so I won't take contact details. If you change your mind, just tell me. "
                    "You can always reach the admissions office yourself on 1800 419 7423 or the helpdesk on 9073905727.",
                    "आपने पहले कहा था कि आपसे संपर्क न किया जाए, इसलिए मैं संपर्क विवरण नहीं लूँगी। आप खुद admissions office को 1800 419 7423 "
                    "या helpdesk को 9073905727 पर कभी भी कॉल कर सकते हैं।",
                    "Aapne pehle kaha tha ki aapse contact na kiya jaye, isliye main contact details nahi loongi. Aap khud admissions office ko "
                    "1800 419 7423 ya helpdesk ko 9073905727 par kabhi bhi call kar sakte hain.")
    s.assistance = {"stage": "consent", "reason_code": reason_code, "summary": summary, "data": {}, "started_at": time.time(), "attempts": 0}
    if s.language != "en":
        return L.tr(s, "", "इसमें Adamas की admission team आपकी मदद कर सकती है। क्या मैं आपका नाम, फ़ोन नंबर और कॉल के लिए सुविधाजनक समय ले सकती हूँ, "
                           "ताकि टीम आपसे संपर्क कर सके?",
                    "Ismein Adamas ki admission team aapki madad kar sakti hai. Kya main aapka naam, phone number aur call ke liye convenient time le sakti hoon, "
                    "taaki team aapse contact kar sake?")
    lead = intro or "This is something the Adamas admission team can help you with."
    return lead + " May I take your name, phone number and a convenient time so the team can follow up with you?"


def active(s: Session) -> bool:
    return bool(s.assistance) and s.assistance.get("stage") not in ("done", "declined")


def _next_prompt(s: Session) -> str | None:
    d, p = s.assistance["data"], s.profile  # type: ignore[index]
    if "name" not in d:
        if p.name:
            d["name"] = p.name
        else:
            s.assistance["stage"] = "name"  # type: ignore[index]
            return L.tr(s, "What name should the team ask for?", "टीम किस नाम से आपको पूछे?", "Team kis naam se aapko pooche?")
    if "phone" not in d:
        s.assistance["stage"] = "phone"  # type: ignore[index]
        return L.tr(s, "Which mobile number should they call? Please say it digit by digit.", "टीम किस मोबाइल नंबर पर कॉल करे? कृपया एक-एक अंक बोलिए।",
                    "Team kis mobile number par call kare? Please ek-ek digit boliye.")
    if "time" not in d:
        s.assistance["stage"] = "time"  # type: ignore[index]
        return L.tr(s, "And what's a convenient time to call — morning, afternoon or evening?", "और कॉल के लिए कौन-सा समय ठीक रहेगा — सुबह, दोपहर या शाम?",
                    "Aur call ke liye kaunsa time theek rahega — subah, dopahar ya shaam?")
    s.assistance["stage"] = "confirm"  # type: ignore[index]
    t = d["time"]["text"] if d.get("time") else "any time"
    return L.tr(s, f"Just to confirm: {d['name']}, mobile ending {d['phone'][-4:]}, best time {t}. Shall I record this request?",
                f"एक बार पुष्टि कर लूँ: {d['name']}, मोबाइल नंबर के आखिरी अंक {d['phone'][-4:]}, समय: {t}। क्या मैं यह request दर्ज कर दूँ?",
                f"Ek baar confirm kar loon: {d['name']}, mobile number ke last digits {d['phone'][-4:]}, time: {t}. Kya main yeh request record kar doon?")


def handle(s: Session, text: str) -> dict[str, Any]:
    """Process a turn while the collection flow is active. Returns {consumed, reply, result?}."""
    a = s.assistance
    assert a is not None
    low = L.canonical(text).lower().strip()
    stage = a["stage"]
    if re.search(r"\b(cancel|never mind|nevermind|forget it|don'?t record|no need)\b", low):
        a["stage"] = "declined"
        return {"consumed": True, "reply": L.tr(s, "No problem — I won't record anything. You can reach admissions any time on 1800 419 7423.",
                                                "कोई बात नहीं — मैं कुछ भी दर्ज नहीं करूँगी। आप admissions को कभी भी 1800 419 7423 पर कॉल कर सकते हैं।",
                                                "Koi baat nahi — main kuch bhi record nahi karungi. Aap admissions ko kabhi bhi 1800 419 7423 par call kar sakte hain.")}
    d = a["data"]
    # harvest any slot that appears, whatever the stage
    if (ph := find_phone(text)):
        d["phone"] = ph
    if (nm := find_name(text)):
        d["name"] = nm
    if (tm := find_time(text)) and stage in ("time", "confirm", "phone", "name", "consent") and (stage == "time" or tm.get("window") or re.search(r"\d\s*(am|pm)", low)):
        d["time"] = tm
    if stage == "consent":
        # answering "May I take your name...?" with the name or number itself is a yes
        given_name = validate_name(text) if len(text.split()) <= 4 and not re.search(YES + "|" + NO, low) else None
        if (given_name or find_phone(text)) and not re.search(NO, low):
            s.profile.contact_consent = True
            if given_name and "name" not in d:
                d["name"] = given_name
            ph = find_phone(text)
            if ph and "phone" not in d:
                d["phone"] = ph
            return {"consumed": True, "reply": _next_prompt(s)}
        if re.search(NO, low) and not re.search(YES, low):
            a["stage"] = "declined"
            return {"consumed": True, "reply": L.tr(s, "That's completely fine. If you'd like to reach the team yourself, the admissions line is 1800 419 7423 and the helpdesk is 9073905727. Is there anything else I can help with?",
                                                    "बिल्कुल ठीक है। अगर आप खुद टीम से बात करना चाहें, तो admissions line 1800 419 7423 और helpdesk 9073905727 है। क्या मैं और किसी बात में मदद कर सकती हूँ?",
                                                    "Bilkul theek hai. Agar aap khud team se baat karna chahein, to admissions line 1800 419 7423 aur helpdesk 9073905727 hai. Kya main aur kisi baat mein madad kar sakti hoon?")}
        if re.search(YES, low) or d:
            s.profile.contact_consent = True
            return {"consumed": True, "reply": _next_prompt(s)}
        return {"consumed": False}
    if stage == "name" and "name" not in d:
        cand = validate_name(text) if len(text.split()) <= 4 and not re.search(YES + "|" + NO, low) else None
        if cand:
            d["name"] = cand
        else:
            a["attempts"] += 1
            return {"consumed": a["attempts"] < 3, "reply": "Sorry, I didn't catch a name — could you tell me the name the team should ask for?"} if a["attempts"] < 3 else {"consumed": False}
    if stage == "phone" and "phone" not in d:
        a["attempts"] += 1
        if re.search(r"\d", text):
            return {"consumed": True, "reply": "That number doesn't look complete. Please give a 10-digit mobile number, or an international number starting with plus."}
        return {"consumed": False} if a["attempts"] > 2 else {"consumed": True, "reply": "Which mobile number should the team call?"}
    if stage == "time" and "time" not in d:
        if re.search(r"\b(any|whenever|doesn'?t matter|no preference)\b", low):
            d["time"] = {"text": "any time", "window": "anytime", "from": None, "to": None}
        else:
            d["time"] = {"text": text.strip()[:80], "window": None, "from": None, "to": None}
    if stage == "confirm":
        if re.search(NO, low) and not re.search(YES, low) and not (ph or nm or tm):
            a["stage"] = "phone"
            d.pop("phone", None)
            return {"consumed": True, "reply": L.tr(s, "Okay — what should I change? You can give me the correct number or time.",
                                                    "ठीक है — क्या बदलना है? आप सही नंबर या समय बता दीजिए।", "Theek hai — kya badalna hai? Aap sahi number ya time bata dijiye.")}
        if re.search(YES, low):
            res = create_request(s, name=d["name"], phone=d["phone"], reason_code=a["reason_code"], summary=a["summary"], preferred_time=d.get("time"))
            if res.get("ok"):
                a["stage"], a["reference"] = "done", res["reference"]
                s.profile.name = d["name"]   # the name the student confirmed is the one on record everywhere
            elif res.get("suppressed"):
                a["stage"] = "declined"
            else:
                bad = list(res["errors"])[0]
                d.pop(bad, None)
            return {"consumed": True, "reply": describe_outcome(res, d.get("name"), s.language), "result": res}
    return {"consumed": True, "reply": _next_prompt(s)}


def reminder(s: Session) -> str | None:
    if not active(s):
        return None
    st = s.assistance["stage"]  # type: ignore[index]
    return {"consent": "Would you like me to record a request for the admission team to follow up?",
            "name": "When you're ready, what name should the admission team ask for?",
            "phone": "When you're ready, which mobile number should the admission team call?",
            "time": "And what time suits you for the call?", "confirm": "Shall I go ahead and record your request?"}.get(st)


# ------------------------------------------------------------------ opt-out
def record_opt_out(s: Session, phone: str | None) -> str:
    s.profile.do_not_contact = True
    s.profile.contact_consent = False
    if s.assistance and s.assistance.get("stage") not in ("done",):
        s.assistance["stage"] = "declined"
    p = normalize_phone(phone or "") if phone else None
    if p:
        store.upsert("contact_suppressions", {"id": phone_hash(p), "phone_hash": phone_hash(p), "phone_last4": p[-4:], "reason": "student_opt_out", "session_id": s.id})
        for r in store.select("assistance_requests", {"phone_hash": phone_hash(p)}, limit=20):
            if r.get("status") in ("pending", "in_progress"):
                _event(r["id"], "do_not_contact", "student", note="Student asked not to be contacted again")
        return f"Done — I've added the number ending {p[-4:]} to the do-not-contact list, and I won't ask for contact details again. Is there anything else you'd like to know?"
    return ("Understood — I won't ask for your contact details, and I've noted that you don't want follow-up calls. "
            "If you'd like a specific number removed from the call list, tell me the number and I'll add it to the do-not-contact list.")


# ------------------------------------------------------------------ staff operations
def update_request(ref: str, changes: dict[str, Any], staff: str) -> dict[str, Any]:
    rows = store.select("assistance_requests", {"reference": ref}, limit=1)
    if not rows:
        return {"ok": False, "error": "Request not found", "code": 404}
    r = rows[0]
    upd: dict[str, Any] = {}
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if changes.get("status") and changes["status"] != r["status"]:
        new = changes["status"]
        if new not in STATUSES or new not in TRANSITIONS.get(r["status"], set()):
            return {"ok": False, "error": f"Can't move a request from {r['status']} to {new}.", "code": 400}
        upd["status"] = new
        if new == "resolved":
            upd["resolved_at"] = now
        _event(r["id"], "status_changed", staff, from_value=r["status"], to_value=new)
    if changes.get("priority") and changes["priority"] != r.get("priority"):
        if changes["priority"] not in PRIORITIES:
            return {"ok": False, "error": "Priority must be high, medium or normal.", "code": 400}
        upd["priority"] = changes["priority"]
        _event(r["id"], "priority_changed", staff, from_value=r.get("priority"), to_value=changes["priority"])
    if "assigned_to" in changes:
        who = (changes["assigned_to"] or "").strip()[:80] or None
        if who != r.get("assigned_to"):
            upd["assigned_to"], upd["assigned_at"] = who, now if who else None
            _event(r["id"], "assigned" if who else "unassigned", staff, from_value=r.get("assigned_to"), to_value=who)
    if "callback_scheduled_at" in changes:
        val = changes["callback_scheduled_at"]
        if val and not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?(Z|[+-]\d{2}:\d{2})?", val):
            return {"ok": False, "error": "Callback time must be an ISO date-time, e.g. 2026-12-05T17:30+05:30.", "code": 400}
        if val != r.get("callback_scheduled_at"):
            upd["callback_scheduled_at"] = val or None
            _event(r["id"], "callback_scheduled" if val else "callback_cleared", staff, from_value=r.get("callback_scheduled_at"), to_value=val)
    if changes.get("note"):
        note = str(changes["note"]).strip()[:2000]
        store.insert("assistance_request_notes", {"request_id": r["id"], "author": staff, "note": note})
        _event(r["id"], "note_added", staff, note=note[:200])
    if upd:
        upd["updated_at"] = now
        store.update("assistance_requests", {"id": r["id"]}, upd)
    return {"ok": True, "request": public_view({**r, **upd}, staff=True)}


STAGES = ["recorded", "notification_pending", "notification_delivered", "staff_assigned", "callback_scheduled", "resolved", "closed"]
STAGE_LABEL = {"recorded": "Recorded", "notification_pending": "Notification pending", "notification_delivered": "Notification delivered",
               "staff_assigned": "Staff assigned", "callback_scheduled": "Callback scheduled", "resolved": "Resolved", "closed": "Closed"}


def stage(r: dict[str, Any]) -> str:
    """Where a request really is, derived only from what has actually happened (never from intentions)."""
    if r.get("status") == "closed":
        return "closed"
    if r.get("status") == "resolved":
        return "resolved"
    if r.get("callback_scheduled_at"):
        return "callback_scheduled"
    if r.get("assigned_to"):
        return "staff_assigned"
    if r.get("notification_status") == "delivered":
        return "notification_delivered"
    if r.get("notification_status") in ("pending", "failed"):
        return "notification_pending"
    return "recorded"


def retry_notification(ref: str, staff: str) -> dict[str, Any]:
    """Staff action: re-send the team alert for a request whose delivery failed or never completed."""
    rows = store.select("assistance_requests", {"reference": ref}, limit=1)
    if not rows:
        return {"ok": False, "error": "Request not found", "code": 404}
    r = rows[0]
    if not settings.notify_webhook_url:
        return {"ok": False, "error": "No team notification channel is configured (TEAM_NOTIFY_WEBHOOK_URL).", "code": 409}
    if r.get("notification_status") == "delivered":
        return {"ok": False, "error": "The alert for this request was already delivered.", "code": 409}
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    notif, err = _notify(r)
    store.update("assistance_requests", {"id": r["id"]}, {"notification_status": notif, "notification_error": err, "notification_attempted_at": now, "updated_at": now})
    _event(r["id"], f"notification_{notif}", staff, note=("retried by staff" + (f": {err}" if err else "")))
    return {"ok": notif == "delivered", "notification_status": notif, "error": None if notif == "delivered" else f"Delivery failed again ({err}).",
            "request": public_view({**r, "notification_status": notif, "notification_error": err}, staff=True)}


def public_view(r: dict[str, Any], staff: bool = False) -> dict[str, Any]:
    keys = ["reference", "status", "priority", "reason_code", "reason", "summary", "preferred_callback_time", "preferred_window",
            "notification_status", "assigned_to", "assigned_at", "callback_scheduled_at", "resolved_at", "created_at", "updated_at",
            "channel", "session_id", "consent_contact"]
    out = {k: r.get(k) for k in keys}
    out["stage"] = stage(r)
    out["stage_label"] = STAGE_LABEL[out["stage"]]
    if staff:
        out["notification_error"] = r.get("notification_error")
        out.update({"student_name": r.get("student_name"), "phone": r.get("phone"), "email": r.get("email"), "profile": r.get("profile")})
    else:
        out["phone"] = mask_phone(r.get("phone"))
    return out


def status_for_student(ref: str) -> dict[str, Any]:
    rows = store.select("assistance_requests", {"reference": ref.strip().upper()}, limit=1)
    if not rows:
        return {"ok": False, "error": "I couldn't find a request with that reference."}
    r = rows[0]
    parts = [f"Request {r['reference']} is {r['status'].replace('_', ' ')}."]
    parts.append(f"It has been assigned to {r['assigned_to']}." if r.get("assigned_to") else "No team member has been assigned yet.")
    parts.append(f"A callback is scheduled for {r['callback_scheduled_at']}." if r.get("callback_scheduled_at") else "No callback time has been scheduled yet.")
    return {"ok": True, "reference": r["reference"], "status": r["status"], "assigned": bool(r.get("assigned_to")),
            "callback_scheduled_at": r.get("callback_scheduled_at"), "say": " ".join(parts)}
