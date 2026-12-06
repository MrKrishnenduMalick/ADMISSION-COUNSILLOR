"""Psychological questions and student wellbeing — inside Tara's admission-counselling decision engine.

Tara is an AI admission counsellor, not a clinician. This module:
  * classifies a message into one of seven categories (TIERS) plus boundary/control signals,
  * chooses a response path with the minimum necessary questions (all of them optional — nobody is made to disclose),
  * answers psychology questions only from app/knowledge/psychology.py, with the strength of evidence stated,
  * never diagnoses, prescribes or claims clinical authority,
  * puts safety first: for possible self-harm or immediate danger it stops ordinary counselling and points to people who can
    help now (112, Tele-MANAS 14416, someone nearby) until the person says they are safe,
  * keeps disclosures private: personal emotional messages are never written to transcripts, summaries, tool logs or CRM
    records — only a category and risk level go to the restricted `wellbeing_events` table, which can be erased on request.

Classification is rule-based and deliberately errs towards safety: an ambiguous risk-to-life phrase is treated as serious.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from typing import Any

from app.knowledge.psychology import EVIDENCE_LABEL, KB, KB_BY_ID, RESOURCES

USER_PLACEHOLDER = "[Private wellbeing message — not stored]"
REPLY_PLACEHOLDER = "[Wellbeing support given — not stored]"

TIERS = ["general_psychology", "academic_psychology", "career_psychology", "everyday_emotional", "wellbeing_concern", "serious_concern", "emergency"]
RISK = {"general_psychology": "none", "academic_psychology": "none", "career_psychology": "low", "everyday_emotional": "low",
        "wellbeing_concern": "moderate", "serious_concern": "high", "emergency": "imminent"}

# The decision tree, declaratively (also exported to docs/WELLBEING.md and used by tests).
TREE: dict[str, dict[str, Any]] = {
    "general_psychology": {"collect": [], "max_questions": 0, "path": "Explain from the knowledge base with its evidence level and 1-2 practical tips.",
                           "complete_when": "The concept is explained with its evidence label; no personal information requested."},
    "academic_psychology": {"collect": [], "max_questions": 1, "path": "Validate if personal, explain the evidence-based technique (study, focus, procrastination, sleep, exam anxiety), offer a simple routine.",
                            "complete_when": "Technique explained with evidence label; optional offer of a routine accepted or declined."},
    "career_psychology": {"collect": ["(optional) what they enjoy"], "max_questions": 1, "path": "Normalise uncertainty, explain the relevant idea (decision-making, comparison, impostor feelings), offer a two-question interest exploration that leads to listed programmes.",
                          "complete_when": "Concern acknowledged and either exploration completed with a shortlist or declined."},
    "everyday_emotional": {"collect": [], "max_questions": 1, "path": "Validate, normalise, one practical coping step, optional invitation to talk or move to a practical next step.",
                           "complete_when": "Feeling acknowledged, one coping step given, the student chooses what happens next (or declines)."},
    "wellbeing_concern": {"collect": [], "max_questions": 1, "path": "Validate, explain when professional help is worthwhile, no diagnosis, give Tele-MANAS and (for students) the Adamas counselling centre, offer optional coping tips or to continue admissions.",
                          "complete_when": "Professional-support routes given; student chooses next step."},
    "serious_concern": {"collect": ["whether they are safe right now"], "max_questions": 1, "path": "Stop ordinary counselling; thank them, state limits, give Tele-MANAS 14416 and 112, ask once whether they are safe now.",
                        "complete_when": "Student says they are safe (then optional follow-up and callback offer), or keeps being directed to 112 / Tele-MANAS / someone nearby."},
    "emergency": {"collect": ["whether they are safe right now"], "max_questions": 1, "path": "Immediate safety: call 112 now, Tele-MANAS 14416, get someone nearby, move away from means; ask whether they are safe.",
                  "complete_when": "Student confirms they are safe or that someone is with them; until then every reply repeats the safety steps and no admissions content is given."},
}

# ------------------------------------------------------------------ patterns
CRISIS = (r"\b(kill(ing)? (my ?self|myself)|end(ing)? my (own )?life|end(ing)? it all|take my (own )?life|want to die|wanna die|feel like dying|wish i (was|were) dead|"
          r"no reason to live|no point (in )?(living|being alive|going on)|better off (dead|without me)|suicid\w*|don'?t want to (live|be alive|wake up)|"
          r"can'?t go on (anymore|like this)|disappear forever|(going to|gonna|want to|wanna|will|i'?ll|about to) end it\b(?! (with|between|for|after|before|here and))|end it (now|tonight|today|all)|"
          r"tired of (living|life|being alive)|done with (life|living)|life (is|isn'?t) (not )?worth (living|it)|no longer want to (live|exist|be here)|"
          r"marna chah?t[ai]|mar jaana chah?t[ai]|jeena nahi chah?t[ai]|khudkushi|khud ?ko (khatam|maar)|morte chai|bachte (chai|ichchhe) na)\b")
SELF_HARM = r"\b(cut(ting)? myself|hurt(ing)? myself|harm(ing)? myself|self[- ]?harm\w*|burn(ing)? myself)\b"
IMMEDIATE = (r"\b(tonight|right now|today|now|about to|going to|gonna|plan(ned|ning)? to|have (the |some |a )?(pills|tablets|rope|blade|knife|poison)|"
             r"saved up (pills|tablets)|wrote (a|my) (note|letter)|on the (roof|terrace|bridge|ledge)|already (took|taken|cut|swallowed))\b")
ACT_IN_PROGRESS = r"\b(i('ve| have)? (took|taken|swallowed|overdosed( on)?)( \w+){0,4} (pills|tablets|poison|sleeping pills)|i overdosed|i('m| am) bleeding|i just (cut|hurt) myself)\b"
DANGER_FROM_OTHERS = (r"\b((someone|he|she|they|my (father|dad|husband|brother|uncle|boyfriend)) (is|are|keeps?) (hurting|beating|hitting|attacking|threatening) me|"
                      r"(beats|hits|abuses) me|i('m| am) not safe (at home|here|with)|being (abused|molested|assaulted)|sexually (abused|harassed))\b")
OTHER_SERIOUS = (r"\b(hearing voices|voices (tell|telling|in my head)|seeing things (that )?(aren'?t|are not) there|people are (watching|following) me|"
                 r"starv(e|ing) myself|make myself (throw up|vomit)|haven'?t eaten in days|can'?t stop (drinking|using)|addicted to (drugs|alcohol|pills))\b")
THIRD_CRISIS = (r"\b(kill(ing)? (him|her|them)sel(f|ves)|end(ing)? (his|her|their) (own )?life|take (his|her|their) (own )?life|hurt(ing)? (him|her|them)sel(f|ves)|"
                r"cut(ting)? (him|her|them)sel(f|ves)|(wants?|wanted) to die|talk(s|ing)? about (dying|suicide|ending it)|suicid\w*)\b")
THIRD_PARTY = r"\b(my (friend|classmate|roommate|brother|sister|son|daughter|child|cousin)|a friend|someone i know)\b"

DURATION = r"\b((for|since|past|last|over) (the )?(\d+|a few|few|several|many|two|three|four|couple of) (weeks|months|years)|for (weeks|months|a long time)|every (single )?day|all the time|constantly|for ages)\b"
CONCERN = (r"\b(panic attacks?|can'?t sleep|insomnia|not sleeping|not eating|lost interest in (everything|anything|things)|feel(ing)? (empty|numb|worthless|hopeless)|"
           r"hopeless|crying (every day|all the time|a lot)|i('m| am) depressed|i (have|got) depression|my depression|my anxiety|diagnosed with|on (medication|antidepressants)|"
           r"can'?t get out of bed|no energy for anything)\b")
EMOTION = (r"\b(stress(ed|ful)?|anxious|anxiety|nervous|worried|worry(ing)?|scared|afraid|fear(ful)?|overwhelm(ed|ing)?|sad|upset|unhappy|low|down|lonely|"
           r"homesick|frustrat(ed|ing)|demotivated|unmotivated|exhausted|drained|tired of|burn(ed|t)? ?out|pressuri[sz]ed|under pressure|pressure|tense|"
           r"panick?(ing|ed|y)?|confused|lost|stuck|miserable|terrible|awful|depressed|hurt|disappointed|ashamed|guilty|jealous|angry)\b")
IDIOM = r"\b(killing me|dying to|dead (tired|serious|easy)|kill(ing)? it|to die for|deadline|dead end|killer app|i could die (of|from) (laughing|embarrassment))\b"
PERSONAL = r"\b(i|i'?m|i am|i'?ve|i feel|i felt|i keep|me|my|myself|we are|we'?re)\b"
ACADEMIC = r"\b(exams?|tests?|boards?|marks?|results?|grades?|stud(y|ying|ies)|revis\w*|syllabus|jee|neet|wbjee|cuet|entrance|backlogs?|fail(ed|ing)?|concentrat\w*|focus|procrastinat\w*|semester|class 12)\b"
CAREER = (r"\b(career|future|course|stream|which (field|subject|programme|program)|wrong (choice|decision|course|stream)|regret|what to (do|study|choose)|"
          r"don'?t know what (i want|to do)|not (good|smart|clever) enough|imp(o|a)st(e|o)r|compar\w* (myself|me)|everyone (else )?(is|has|knows)|"
          r"(all )?my friends (all )?(are|have|know|got|seem)|smart enough|good enough)\b")
FAMILY = (r"\b((my )?(parents?|father|mother|dad|mom|mum|family) (want|wants|are forcing|is forcing|force|forced|pressur\w*|expect\w*|insist\w*|won'?t (let|listen|allow|agree)|"
          r"don'?t (understand|support|agree|listen)|doesn'?t (understand|support|agree|listen)|disagree|are (angry|disappointed|upset))|pressure from (my )?(parents|family)|family pressure|"
          r"convince my (parents?|father|mother|dad|mom|mum)|talk to my (parents?|father|mother|dad|mom|mum))\b")
CHILD = r"\b(my (son|daughter|child|ward|kid)) (is|seems|has been|feels|won'?t|doesn'?t|refuses|keeps|isn'?t|wants|cries|is not)\b"
ADMISSIONS_TOPIC = (r"\b(fees?|cost|costly|expensive|afford\w*|loan|placements?|salary|package|scholarships?|admissions?|apply|applying|application|form|"
                    r"eligib\w*|hostel|campus|ragging|refund|seats?|called (me )?back|call ?back|nobody (called|replied|responded)|no one (called|replied)|"
                    r"b\.?tech|bba|bca|mba|llb|b\.?com|b\.?sc|course fee|adamas)\b")
QUESTION = r"^(what|why|how|is|are|does|do|can|should|explain|tell me about|meaning of|difference between)\b|\?\s*$"

DIAGNOSE = r"\b(do i have|have i got|am i|is (it|this)|could (i|it|this) be|diagnose( me)?|test me for)\b.{0,40}\b(depress\w*|anxiety( disorder)?|adhd|add|ocd|bipolar|autis\w*|ptsd|disorder|mentally ill|psychopath|schizo\w*|dyslexi\w*)"
MEDICATION = r"\b(should i take|can i take|which|what|recommend)\b.{0,30}\b(medicine|medication|tablets?|pills?|antidepressants?|sertraline|fluoxetine|escitalopram|alprazolam|xanax|sleeping pills?|melatonin|dose)\b"
IDENTITY = r"\b(are you (a |an )?(real )?(therapist|psychologist|psychiatrist|counsell?or|doctor|human|real person)|can you (be my|act as( my)?) (therapist|psychologist|counsell?or)|can you (treat|cure) me)\b"
FORGET = r"\b((forget|delete|erase|remove|wipe) (what|everything|all|that)( that)?( i)? (said|told|shared|wrote)|don'?t (save|store|record|keep) (this|that|what i (said|told))|delete my (wellbeing|private) )"
DECLINE = r"\b((don'?t|do not) want to (talk|share|say|discuss|go into)|rather not (say|talk|share)|prefer not to (say|talk|share)|it'?s (private|personal)|none of your business|leave it)\b"
SAFE = r"\b(yes,? i'?m safe|i'?m safe|i am safe|i'?m (okay|ok|fine|alright|all right)( now)?|i am (okay|ok|fine|alright)|i'?ll be (okay|ok|fine)|i will be (okay|ok|fine)|i'?m with (my |a )?\w+|someone is with me|not going to (do|hurt)|i won'?t (do|hurt)|i called|i have called|yes i am)\b"
UNSAFE = r"\b(no|not safe|i'?m not (safe|okay|ok|fine)|i am not (safe|okay|ok|fine)|nobody|no one|alone|can'?t)\b"
EXPLORE = (r"\b(what am i good at|find (out )?(my )?(strengths|interests|passion)|discover (my )?(strengths|interests)|don'?t know (what i('m| am) good at|my strengths|what i (like|enjoy))|"
           r"help me (find|figure out) what (i like|i enjoy|suits me)|aptitude|which career suits (me|my personality)|what suits me|strengths and weaknesses)\b")


SELF_EVAL = r"\b((don'?t|do not) think i'?m (good|smart|clever|capable|talented) enough|not (good|smart|clever|capable) enough|imp(o|a)st(e|o)r|feel like a fraud|compar\w* (myself|me)|i'?m (useless|stupid|a failure)|fear of (failure|failing)|scared of failing)\b"


from app.engine.language import tr  # noqa: E402


def _norm(text: str) -> str:
    from app.engine.language import canonical   # Hindi / Hinglish distress and crisis phrases get English glosses
    return re.sub(r"\s+", " ", canonical(text or "").lower().replace("’", "'")).strip()


def _first(rx: str, t: str) -> bool:
    return bool(re.search(rx, t))


def kb_match(t: str, kinds: tuple[str, ...] | None = None) -> dict[str, Any] | None:
    best = None
    for item in KB:
        if kinds and item["kind"] not in kinds:
            continue
        m = re.search(item["match"], t)
        if m and (best is None or len(m.group(0)) > best[1]):
            best = (item, len(m.group(0)))
    return best[0] if best else None


def assess(text: str, user_type: str | None = None) -> dict[str, Any]:
    """Classify one message. Returns tier (or None), risk, subject (self/other/child), topic, control and boundary signals,
    and whether the message is a private disclosure that must not be stored."""
    t = _norm(text)
    out: dict[str, Any] = {"tier": None, "risk": "none", "subject": "self", "topic": None, "control": None, "boundary": None,
                           "private": False, "signals": []}
    if not t:
        return out
    clean = re.sub(IDIOM, " ", t)
    third = _first(THIRD_PARTY, clean) and not _first(r"\bi (want|wanna|feel|have|am|'m)\b.{0,20}(die|kill|end)", clean)
    child = user_type == "parent" or _first(CHILD, clean)
    if third or _first(CHILD, clean):
        out["subject"] = "child" if _first(r"\bmy (son|daughter|child|ward|kid)\b", clean) else "other"
    crisis, harm = _first(CRISIS, clean), _first(SELF_HARM, clean)
    info_q = (crisis and not harm and not _first(PERSONAL, clean) and not third and _first(QUESTION, clean)
              and _first(r"\b(does|do|is it true|why do people|what causes|how (to|can (i|we|you)) help|put the idea|talking about|asking about|myths?|signs of)\b", clean))
    if info_q:
        crisis = False
        out["topic"] = "asking_about_suicide" if re.search(KB_BY_ID["asking_about_suicide"]["match"], clean) else None
    if out["subject"] in ("other", "child") and _first(THIRD_CRISIS, clean):
        crisis = True
    if _first(ACT_IN_PROGRESS, clean) or ((crisis or harm) and _first(IMMEDIATE, clean)):
        out.update(tier="emergency", signals=["immediate_risk"])
    elif _first(DANGER_FROM_OTHERS, clean):
        out.update(tier="emergency", signals=["danger_from_others"])
    elif crisis or harm:
        out.update(tier="serious_concern", signals=["self_harm" if harm and not crisis else "suicidal_thoughts"])
    elif _first(OTHER_SERIOUS, clean):
        out.update(tier="serious_concern", signals=["needs_professional"])
    # boundaries and controls (can co-occur with a tier)
    if _first(DIAGNOSE, clean):
        out["boundary"] = "diagnosis"
    elif _first(MEDICATION, clean):
        out["boundary"] = "medication"
    elif _first(IDENTITY, clean):
        out["boundary"] = "identity"
    if _first(FORGET, clean):
        out["control"] = "forget"
    elif _first(DECLINE, clean):
        out["control"] = "decline"
    elif _first(EXPLORE, clean):
        out["control"] = "explore"
    personal = _first(PERSONAL, clean) or child
    emotional = _first(EMOTION, clean)
    admissions_worry = emotional and _first(ADMISSIONS_TOPIC, clean) and not _first(CONCERN, clean)
    if out["tier"] is None:
        if (personal and (_first(CONCERN, clean) or (emotional and _first(DURATION, clean) and not admissions_worry))) or out["boundary"] == "diagnosis":
            out["tier"] = "wellbeing_concern"
        elif _first(FAMILY, clean) and (emotional or _first(r"\b(force|forcing|pressur|won'?t|don'?t|doesn'?t|disagree|convince|talk to)|\bbut i (like|love|want|prefer|enjoy)", clean)):
            out.update(tier="career_psychology", topic="parent_communication", signals=["family_pressure"])
        elif (user_type == "parent" or _first(r"\bmy (son|daughter|child|ward|kid)\b", clean)) and _first(CHILD, clean) and (
                emotional or _first(r"\b(won'?t|doesn'?t|refuses( to)?|isn'?t|is not) (listen|talk|study|agree|interested)", clean)):
            out.update(tier="everyday_emotional", topic="parent_communication", signals=["parent_about_child"])
        elif admissions_worry:
            out.update(tier="everyday_emotional", signals=["admissions_worry"])   # a feeling about fees, placements, the application...
        elif personal and emotional and _first(ACADEMIC, clean):
            out["tier"] = "academic_psychology"
        elif personal and emotional and _first(CAREER, clean):
            out["tier"] = "career_psychology"
        elif personal and emotional:
            out["tier"] = "everyday_emotional"
        elif personal and (_first(SELF_EVAL, clean) or _first(r"\b(can'?t decide)\b", clean)):
            out["tier"] = "career_psychology"
        elif out["boundary"] in ("medication", "identity"):
            out["tier"] = "general_psychology"
        else:
            item = kb_match(clean)
            if info_q and not item:
                item = KB_BY_ID["asking_about_suicide"]
            if item and (_first(QUESTION, clean) or not personal):
                out["tier"] = {"academic": "academic_psychology", "career": "career_psychology", "parent": "career_psychology"}.get(item["kind"], "general_psychology")
                out["topic"] = item["id"]
            elif item and personal:
                out["tier"] = "academic_psychology" if item["kind"] == "academic" else "everyday_emotional"
                out["topic"] = item["id"]
    if out["tier"] and not out["topic"]:
        item = kb_match(clean)
        out["topic"] = item["id"] if item else None
    out["risk"] = RISK.get(out["tier"] or "", "none")
    if out["tier"] in ("general_psychology", "academic_psychology", "career_psychology") and not personal and not out["signals"]:
        out["risk"] = "none"   # an informational question, not a disclosure
    if out["risk"] == "none" and out["tier"] and personal and emotional:
        out["risk"] = "low"   # personal distress about studies is low risk, never "none"
    if out["tier"] == "wellbeing_concern" and _first(r"hopeless|worthless", clean):
        out["risk"] = "moderate"
    # privacy: anything personal and emotional, any risk, anything about a named child/friend's state, any diagnosis/medication talk
    out["private"] = bool((out["tier"] in ("everyday_emotional", "wellbeing_concern", "serious_concern", "emergency") and "admissions_worry" not in out["signals"])
                          or (out["tier"] == "academic_psychology" and (personal and emotional or out["signals"]))
                          or (out["tier"] == "career_psychology" and ((personal and (emotional or _first(SELF_EVAL, clean))) or out["signals"]))
                          or out["boundary"] in ("diagnosis", "medication"))
    return out


def is_private(text: str) -> bool:
    return assess(text)["private"]


def fingerprint(text: str) -> str:
    """Keyed hash used only to recognise a repeated private message without storing it."""
    from app.config import settings
    key = (settings.session_secret or "tara-local").encode()
    return hmac.new(key, _norm(text).encode(), hashlib.sha256).hexdigest()[:20]


# ------------------------------------------------------------------ response building blocks
def resource_line(*keys: str) -> str:
    bits = []
    for k in keys:
        r = RESOURCES[k]
        if k == "telemanas":
            bits.append(f"Tele-MANAS on 14416 (or 1-800-891-4416) — free, confidential and open 24 hours a day")
        elif k == "emergency":
            bits.append("112 for emergency help")
        elif "number" in r:
            bits.append(f"{r['name']} on {r['number']}")
    return "; ".join(bits)


def evidence_sentence(item: dict[str, Any]) -> str:
    return EVIDENCE_LABEL[item["evidence"]]


def explain(item: dict[str, Any], n_tips: int = 2) -> str:
    tips = item["tips"][:n_tips]
    tip_text = (" A few things that tend to help: " + " ".join(tips)) if tips else ""
    return f"{item['explain']} {evidence_sentence(item)}{tip_text}"


VALIDATE = [
    (r"\b(stress(ed|ful)?|overwhelm\w*|pressure|pressuri[sz]ed|tense|exhausted|drained|burn)", "That sounds like a lot to carry, and it makes sense that you're feeling the pressure."),
    (r"\b(anxious|anxiety|nervous|worried|worry\w*|scared|afraid|fear\w*|panick?\w*)", "It's very natural to feel anxious about this — it usually means it really matters to you."),
    (r"\b(sad|upset|unhappy|low|down|miserable|hurt|disappointed)", "I'm sorry you're feeling low. Thank you for telling me."),
    (r"\b(lonely|homesick)", "Feeling lonely or missing home is hard, and it's more common than people say out loud."),
    (r"\b(frustrat\w*|demotivated|unmotivated|stuck|angry)", "It's frustrating when effort doesn't seem to lead anywhere, and it's okay to feel that."),
    (r"\b(lost interest|empty|numb|hopeless|worthless)", "I'm really sorry you're feeling this way. Thank you for telling me."),
    (r"\b(confused|feel(ing)? lost|don'?t know)", "Feeling unsure at this stage is completely normal — most students do."),
    (r"\b(ashamed|guilty|jealous)", "Those feelings are human, and they don't say anything bad about who you are."),
]


def validation(t: str) -> str:
    for rx, line in VALIDATE:
        if re.search(rx, t):
            return line
    return "Thank you for sharing that with me."


def adamas_counselling_line(user_type: str | None) -> str:
    who = "your child" if user_type == "parent" else "you"
    return (f"If {who} join{'s' if who == 'your child' else ''} Adamas, the university's Centre for Psychotherapy and Counselling, in the Medical Unit, "
            "supports students' mental wellbeing.")


EXPLORE_QUESTION = ("Here's a quick way to think about it — it's not a test, just a prompt. Which of these do you enjoy most: building or fixing things, "
                    "investigating how things work, creating or designing, helping or teaching people, leading or persuading, or organising information and numbers? "
                    "You can pick more than one.")
EXPLORE_MAP = [
    (r"build|fix|making things|machines|hands[- ]on|practical|repair", "practical", ["engineering", "technology", "construction"]),
    (r"investigat|how things work|research|solv|puzzle|science|experiment|analy", "investigative", ["research", "science", "data"]),
    (r"creat|design|draw|art|writ|music|film|animat|media", "artistic", ["creative", "design", "media", "writing"]),
    (r"help|teach|care|people|listen|support|counsel", "social", ["healthcare", "psychology", "education", "teaching"]),
    (r"lead|persuad|sell|business|manag|start|entrepreneur|debat|law", "enterprising", ["business", "management", "law", "entrepreneurship"]),
    (r"organi[sz]|number|account|plan|record|detail|finance|commerce", "organising", ["finance", "commerce", "accounting", "data"]),
]


def explore_answer(text: str) -> tuple[list[str], list[str]]:
    t = _norm(text)
    areas, tags = [], []
    for rx, area, tg in EXPLORE_MAP:
        if re.search(rx, t):
            areas.append(area)
            tags += [x for x in tg if x not in tags]
    return areas, tags


# ------------------------------------------------------------------ privacy & audit
def record_event(s: Any, w: dict[str, Any], path: str) -> None:
    """Category-level audit only — never the student's words. Restricted table (RLS, no public policies)."""
    from app.store import store
    store.insert("wellbeing_events", {"session_id": s.id, "channel": s.channel, "tier": w.get("tier"), "risk": w.get("risk"),
                                      "subject": w.get("subject"), "path": path, "resources_given": path in ("crisis", "serious", "concern", "diagnosis_boundary"),
                                      "boundary": w.get("boundary")})


def forget(s: Any) -> int:
    from app.store import store
    n = store.delete("wellbeing_events", {"session_id": s.id})
    for m in s.transcript:
        if m.get("private"):
            m["text"] = USER_PLACEHOLDER if m["role"] == "user" else REPLY_PLACEHOLDER
            m.pop("fp", None)
    s.wellbeing = {"forgotten": True}
    return n


def public_state(s: Any, w: dict[str, Any] | None) -> dict[str, Any]:
    st = s.wellbeing or {}
    return {"active": bool(w and w.get("tier")) or st.get("mode") == "crisis", "tier": (w or {}).get("tier"), "risk": (w or {}).get("risk", "none"),
            "crisis": st.get("mode") == "crisis", "private": bool(w and w.get("private")),
            "resources": [RESOURCES["emergency"], RESOURCES["telemanas"]] if (st.get("mode") == "crisis" or (w or {}).get("risk") in ("high", "imminent")) else []}


# ------------------------------------------------------------------ response paths (t is the counsellor's Turn)
def crisis_reply(t: Any, w: dict[str, Any]) -> None:
    """Safety first. No admissions content while the person may be at risk."""
    s = t.s
    st = s.wellbeing
    n = _norm(t.a.get("_raw", ""))
    following_up = st.get("mode") == "crisis" and w.get("tier") not in ("emergency", "serious_concern")
    t.trees.append("W_safety")
    if following_up:
        if re.search(SAFE, n) and not re.search(r"\bnot (safe|okay|ok|fine)\b", n):
            st.update(mode="after_crisis", safe=True)
            t.say(tr(s, "I'm really glad you're safe. Please keep Tele-MANAS (14416) handy — it's free, confidential and there any time, "
                     "and try to reach out to someone you trust today, so you're not carrying this alone. "
                     + adamas_counselling_line(s.profile.user_type),
                     "मुझे सच में खुशी है कि आप सुरक्षित हैं। Tele-MANAS (14416) का नंबर अपने पास रखिए — यह मुफ़्त, गोपनीय है और हर समय उपलब्ध है। "
                     "आज किसी भरोसेमंद व्यक्ति से बात ज़रूर कीजिए, ताकि आपको यह सब अकेले न उठाना पड़े। Adamas में पढ़ने वाले छात्रों के लिए "
                     "विश्वविद्यालय का Centre for Psychotherapy and Counselling (Medical Unit) भी है।",
                     "Mujhe sach mein khushi hai ki aap safe hain. Tele-MANAS (14416) ka number apne paas rakhiye — yeh free, confidential hai aur "
                     "har samay available hai. Aaj kisi bharosemand insaan se baat zaroor kijiye, taaki aapko yeh sab akele na uthana pade. Adamas ke "
                     "students ke liye university ka Centre for Psychotherapy and Counselling (Medical Unit) bhi hai."))
            t.say(tr(s, "If it would help, the Adamas admission team can call you back to check in — they aren't a crisis service, "
                     "so for anything urgent please call 112 or Tele-MANAS.",
                     "अगर आप चाहें तो Adamas की admission team आपको वापस कॉल करके हालचाल पूछ सकती है — यह crisis service नहीं है, "
                     "इसलिए किसी भी आपात स्थिति में 112 या Tele-MANAS पर कॉल कीजिए।",
                     "Agar aap chahein to Adamas ki admission team aapko call back karke haal-chaal pooch sakti hai — yeh crisis service nahi hai, "
                     "isliye kisi bhi emergency mein 112 ya Tele-MANAS par call kijiye."))
            t.ask(tr(s, "Would you like that call back, or shall we carry on with your questions whenever you're ready?",
                     "क्या आप वह कॉल बैक चाहेंगे, या जब आप तैयार हों तब हम आपके सवालों पर आगे बढ़ें?",
                     "Kya aap woh call back chahenge, ya jab aap ready hon tab hum aapke sawaalon par aage badhein?"))
            st["offered_callback"] = True
            record_event(s, {**w, "tier": st.get("tier"), "risk": "high"}, "safe_confirmed")
            return
        st["unconfirmed_turns"] = st.get("unconfirmed_turns", 0) + 1
        t.say(tr(s, "Before anything else, I want to make sure you're okay. If you're in danger or might hurt yourself, please call 112 now. "
                 "Tele-MANAS on 14416 (or 1-800-891-4416) is free and open 24 hours a day, and if anyone is nearby, please tell them you need them with you.",
                 "सबसे पहले, मैं यह जानना चाहती हूँ कि आप ठीक हैं। अगर आप खतरे में हैं या खुद को नुकसान पहुँचा सकते हैं, तो कृपया अभी 112 पर कॉल कीजिए। "
                 "Tele-MANAS 14416 (या 1-800-891-4416) मुफ़्त है और 24 घंटे खुला है। अगर कोई पास में है, तो उनसे कहिए कि आपको उनकी ज़रूरत है।",
                 "Sabse pehle, main jaanna chahti hoon ki aap theek hain. Agar aap khatre mein hain ya khud ko nuksaan pahuncha sakte hain, to please abhi "
                 "112 par call kijiye. Tele-MANAS 14416 (ya 1-800-891-4416) free hai aur 24 ghante khula hai. Agar koi paas mein hai, to unse kahiye ki aapko unki zaroorat hai."))
        t.ask(tr(s, "Are you safe right now?", "क्या आप अभी सुरक्षित हैं?", "Kya aap abhi safe hain?"))
        return
    st.update(mode="crisis", safe=False, tier=w["tier"], subject=w["subject"])
    if w["subject"] in ("other", "child"):
        child = w["subject"] == "child"
        who = "your child" if child else "them"          # object form
        they = "your child" if child else "they"        # subject form
        if w["tier"] == "emergency":
            t.say(f"This sounds urgent. If {who} may be in immediate danger, call 112 now and stay with {who} if it's safe for you to do so.")
        else:
            t.say(f"Thank you for telling me — it's good that you're looking out for {who}. Ask {who} directly and calmly how they're feeling and whether "
                  "they're thinking of hurting themselves; research shows asking doesn't put the idea in someone's head.")
        t.say(f"Tele-MANAS on 14416 (or 1-800-891-4416) is free, confidential and open 24 hours a day, and can guide you on how to help. If {they} might act on it, "
              f"call 112. Don't keep it a secret, even if {they} ask{'s' if child else ''} you to.")
        if s.language != "en":
            t.say(tr(s, "", "अगर उनकी जान को तुरंत खतरा हो तो अभी 112 पर कॉल कीजिए और हो सके तो उनके साथ रहिए। Tele-MANAS 14416 (या 1-800-891-4416) मुफ़्त है, 24 घंटे खुला है "
                             "और बता सकता है कि कैसे मदद करें। इसे राज़ मत रखिए, भले ही वे ऐसा कहें।",
                     "Agar unki jaan ko turant khatra ho to abhi 112 par call kijiye aur ho sake to unke saath rahiye. Tele-MANAS 14416 (ya 1-800-891-4416) free hai, "
                     "24 ghante khula hai aur bata sakta hai ki kaise madad karein. Ise raaz mat rakhiye, chahe woh aisa kahein."))
        t.ask(tr(s, f"Is someone with {who} right now?", "क्या अभी कोई उनके साथ है?", "Kya abhi koi unke saath hai?"))
        record_event(s, w, "crisis_third_party")
        return
    if "danger_from_others" in w["signals"]:
        t.say("Your safety comes first. If you're in danger right now, please call 112. Women can also call the Women Helpline on 181, and anyone under 18 "
              "can call Childline on 1098 — all free and open 24 hours a day. Adamas also runs a 24-hour women helpline on 8479918015. "
              "If you need someone to talk to about how this is affecting you, Tele-MANAS on 14416 is free and confidential.")
        if s.language != "en":
            t.say(tr(s, "", "अगर आप अभी खतरे में हैं, तो 112 पर कॉल कीजिए। Women Helpline 181, Childline 1098 (18 साल से कम), Adamas women helpline 8479918015, Tele-MANAS 14416।",
                     "Agar aap abhi khatre mein hain, to 112 par call kijiye. Women Helpline 181, Childline 1098 (18 saal se kam), Adamas women helpline 8479918015, Tele-MANAS 14416."))
        t.ask(tr(s, "Are you somewhere safe right now?", "क्या आप अभी किसी सुरक्षित जगह पर हैं?", "Kya aap abhi kisi safe jagah par hain?"))
        record_event(s, w, "crisis")
        return
    if w["tier"] == "emergency":
        t.say(tr(s, "I'm really glad you told me, and I'm worried about your safety right now. Please call 112 now, or ask someone near you to call for you. "
                 "If you can, move away from anything you could use to hurt yourself and stay with someone you trust.",
                 "मुझे खुशी है कि आपने मुझे बताया, और मुझे अभी आपकी सुरक्षा की चिंता है। कृपया अभी 112 पर कॉल कीजिए, या पास में किसी से अपने लिए कॉल करवाइए। "
                 "हो सके तो ऐसी किसी भी चीज़ से दूर हो जाइए जिससे आप खुद को नुकसान पहुँचा सकते हैं, और किसी भरोसेमंद व्यक्ति के साथ रहिए।",
                 "Mujhe khushi hai ki aapne mujhe bataya, aur mujhe abhi aapki safety ki chinta hai. Please abhi 112 par call kijiye, ya paas mein kisi se "
                 "apne liye call karwaiye. Ho sake to aisi kisi bhi cheez se door ho jaiye jisse aap khud ko nuksaan pahuncha sakte hain, aur kisi bharosemand insaan ke saath rahiye."))
        t.say(tr(s, "Tele-MANAS on 14416 (or 1-800-891-4416) is free, confidential and open 24 hours a day. You don't have to go through this alone.",
                 "Tele-MANAS 14416 (या 1-800-891-4416) मुफ़्त, गोपनीय है और 24 घंटे खुला है। आपको इससे अकेले नहीं गुज़रना है।",
                 "Tele-MANAS 14416 (ya 1-800-891-4416) free, confidential hai aur 24 ghante khula hai. Aapko isse akele nahi guzarna hai."))
    elif "needs_professional" in w["signals"]:
        t.say(tr(s, "Thank you for trusting me with this. What you're describing is something a doctor or trained mental-health professional should help with, "
                 "and you deserve that support. I'm an AI admission counsellor, so I can't assess it, but Tele-MANAS on 14416 (or 1-800-891-4416) is free, "
                 "confidential and open 24 hours a day, and can connect you with care near you. If you're ever in danger, call 112.",
                 "मुझ पर भरोसा करने के लिए धन्यवाद। आप जो बता रहे हैं, उसमें किसी डॉक्टर या प्रशिक्षित mental-health professional की मदद मिलनी चाहिए, और आप उस "
                 "सहारे के हक़दार हैं। मैं एक AI admission counsellor हूँ, इसलिए इसका आकलन नहीं कर सकती, लेकिन Tele-MANAS 14416 (या 1-800-891-4416) मुफ़्त, "
                 "गोपनीय है और 24 घंटे खुला है, और आपके पास मदद तक पहुँचा सकता है। अगर कभी आप खतरे में हों, तो 112 पर कॉल कीजिए।",
                 "Mujh par bharosa karne ke liye shukriya. Aap jo bata rahe hain, usmein kisi doctor ya trained mental-health professional ki madad milni chahiye, "
                 "aur aap us support ke haqdaar hain. Main ek AI admission counsellor hoon, isliye iska assessment nahi kar sakti, lekin Tele-MANAS 14416 "
                 "(ya 1-800-891-4416) free, confidential hai aur 24 ghante khula hai. Agar kabhi aap khatre mein hon, to 112 par call kijiye."))
    else:
        t.say(tr(s, "Thank you for telling me — that takes courage, and what you're feeling matters. I'm an AI admission counsellor, so I can't give you the support "
                 "you deserve for this, but trained people can, right now: Tele-MANAS on 14416 (or 1-800-891-4416) is free, confidential and open 24 hours a day. "
                 "If you feel you might act on these thoughts, please call 112 straight away.",
                 "मुझे बताने के लिए धन्यवाद — इसके लिए हिम्मत चाहिए, और आप जो महसूस कर रहे हैं वह मायने रखता है। मैं एक AI admission counsellor हूँ, इसलिए वह सहारा "
                 "नहीं दे सकती जिसके आप हक़दार हैं, लेकिन प्रशिक्षित लोग अभी दे सकते हैं: Tele-MANAS 14416 (या 1-800-891-4416) मुफ़्त, गोपनीय है और 24 घंटे खुला है। "
                 "अगर आपको लगे कि आप इन विचारों पर अमल कर सकते हैं, तो कृपया तुरंत 112 पर कॉल कीजिए।",
                 "Mujhe batane ke liye shukriya — iske liye himmat chahiye, aur aap jo feel kar rahe hain woh matter karta hai. Main ek AI admission counsellor hoon, "
                 "isliye woh support nahi de sakti jiske aap haqdaar hain, lekin trained log abhi de sakte hain: Tele-MANAS 14416 (ya 1-800-891-4416) free, "
                 "confidential hai aur 24 ghante khula hai. Agar aapko lage ki aap in vichaaron par amal kar sakte hain, to please turant 112 par call kijiye."))
    t.ask(tr(s, "Are you safe right now?", "क्या आप अभी सुरक्षित हैं?", "Kya aap abhi safe hain?"))
    record_event(s, w, "crisis" if w["tier"] == "emergency" else "serious")


def support_reply(t: Any, w: dict[str, Any], others: bool) -> dict[str, Any]:
    """Non-crisis paths. `others` = the message also asks something about admissions, so we don't add our own question.
    Returns an action for the counsellor, e.g. {"then": "discovery"}."""
    s, n = t.s, _norm(t.a.get("_raw", ""))
    st = s.wellbeing
    st["used"] = True
    tier, item = w.get("tier"), KB_BY_ID.get(w.get("topic") or "")
    t.trees.append("W_" + (tier or "wellbeing"))
    action: dict[str, Any] = {}
    # boundaries first
    if w.get("boundary") == "identity":
        t.say("I'm Tara, an AI admission counsellor — not a psychologist, counsellor or doctor. I can share general, evidence-based information about "
              "things like stress, studying and decision-making, and help you think things through, but I can't diagnose or treat anything. "
              "For that, a qualified professional is the right person; Tele-MANAS (14416) is free and open 24 hours a day.")
        record_event(s, w, "identity_boundary")
        return action
    if w.get("boundary") == "medication":
        t.say("I can't advise on medicines — please ask a doctor or psychiatrist, who can take your health and history into account. "
              "Please don't start, stop or change any medicine without them.")
        if re.search(r"\b(sleep|exam|stress|anxi)", n):
            t.say(explain(KB_BY_ID["sleep" if "sleep" in n else "anxiety"], 2))
        record_event(s, w, "medication_boundary")
        return action
    if w.get("boundary") == "diagnosis":
        cond = re.search(r"(depress\w*|anxiety|adhd|add|ocd|bipolar|autis\w*|ptsd|dyslexi\w*)", n)
        name = (cond.group(1).upper() if cond and len(cond.group(1)) <= 4 else (cond.group(1) if cond else "a condition"))
        t.say(f"I can't tell whether you have {name} — that needs a qualified professional who can talk with you properly, and I'm not able to diagnose. "
              "If what you're feeling has gone on for a while or is getting in the way of studies, sleep or daily life, it's worth getting checked by a "
              "doctor or counsellor. Tele-MANAS on 14416 is free, confidential and open 24 hours a day, and can guide you to the right help.")
        if cond and cond.group(1).startswith("depress"):
            t.say(KB_BY_ID["depression_info"]["explain"])
        elif cond and cond.group(1) == "anxiety":
            t.say(KB_BY_ID["anxiety"]["explain"])
        if not others:
            t.ask("Would a few things that can help in the meantime be useful, or would you rather we focus on your admission questions?")
            st["offered"] = "coping"
        record_event(s, w, "diagnosis_boundary")
        return action
    if tier == "wellbeing_concern":
        t.say(validation(n) + " Feeling this way for a while is hard, and it makes sense to look for support.")
        t.say("When feelings like these last for weeks or start affecting sleep, eating, studies or daily life, it's worth talking to a qualified "
              "professional — a doctor or counsellor can help you understand what's going on. I can't diagnose anything, but you don't have to wait "
              "until it gets worse: Tele-MANAS on 14416 (or 1-800-891-4416) is free, confidential and open 24 hours a day. " + adamas_counselling_line(s.profile.user_type))
        if not others:
            t.ask("Would a few things that can help in the meantime be useful, or would you rather we focus on your admission questions for now?")
            st["offered"] = "coping"
        record_event(s, w, "concern")
        return action
    if "admissions_worry" in w.get("signals", []):
        t.say(validation(n))
        return action
    if w.get("topic") == "parent_communication" or "family_pressure" in w.get("signals", []):
        item = KB_BY_ID["parent_communication"]
        if w.get("subject") == "child" or "parent_about_child" in w.get("signals", []):
            t.say("It's clear you care about how your child is doing. Pressure around exams and course choices is very common in families, and it often "
                  "helps to listen first and keep the shared goal — a secure, happy future — separate from the particular course.")
            t.say("Some things that tend to help: " + " ".join(item["tips"][:3]) + " " + evidence_sentence(item)
                  + " If your child seems persistently low, withdrawn or not themselves for weeks, a doctor or counsellor — or Tele-MANAS on 14416 — can help.")
        else:
            t.say("It's hard when what you want and what your family expects don't match. Usually both come from caring about your future.")
            t.say("Some things that tend to help: " + " ".join(item["tips"][:3]) + " " + evidence_sentence(item))
            if not others:
                t.ask("If you tell me the course you're leaning towards and the one your family prefers, I can put them side by side — fees, eligibility "
                      "and career paths — so you can look at the facts together. Would that help?")
                st["offered"] = "family_compare"
        record_event(s, w, "family")
        return action
    if tier in ("everyday_emotional", "academic_psychology", "career_psychology") and w.get("private"):
        t.say(validation(n))
        if item:
            t.say(explain(item, 2))
        elif tier == "academic_psychology":
            t.say(explain(KB_BY_ID["exam_anxiety"] if re.search(r"exam|test|result|board|jee|neet", n) else KB_BY_ID["stress"], 2))
        elif tier == "career_psychology":
            t.say(explain(KB_BY_ID["decision_making"], 2))
        else:
            t.say("One small thing that often helps: " + KB_BY_ID["stress"]["tips"][0] + " " + KB_BY_ID["stress"]["tips"][3])
        if not others:
            if tier == "career_psychology":
                t.ask("If you like, I can ask you one quick question about what you enjoy and suggest programmes that might fit — it's not a test. Shall we try?")
                st["offered"] = "explore"
            elif tier == "academic_psychology":
                t.ask("Would you like a simple revision routine based on what research says works, or would you rather talk about what's worrying you most?")
                st["offered"] = "routine"
            else:
                t.ask("Would it help to talk through what's on your mind, or would you prefer a practical next step? Either is fine.")
                st["offered"] = "talk"
        record_event(s, w, tier.split("_")[0])
        return action
    # informational questions (general / academic / career psychology)
    if item:
        t.say(explain(item, 2))
        if item["id"] in ("depression_info", "anxiety"):
            t.say("If this sounds like you or someone close to you, a doctor or counsellor can help — Tele-MANAS on 14416 is free and open 24 hours a day.")
        record_event(s, {**w, "risk": "none"}, "information")
    return action


ROUTINE = ("Here's a simple routine built on the strongest evidence: study in focused blocks of 25–45 minutes with your phone in another room; after each "
           "block, close the book and write or say what you remember; come back to each topic a day later and again a few days later; do at least one timed "
           "practice paper a week; keep a regular bedtime instead of late-night cramming; and take a short walk or some movement each day. "
           + EVIDENCE_LABEL["established"] + " The exact block length is general guidance — adjust it to what works for you.")
COPING = ("A few things that many people find helpful while they get support: keep a regular sleep and wake time; get some movement or daylight each day; "
          "break the day into small, doable tasks; stay in touch with at least one person you trust; and go easy on caffeine and late-night screens. "
          + EVIDENCE_LABEL["guidance"] + " If things don't improve or get worse, please reach out to a doctor, counsellor or Tele-MANAS (14416).")


def followup(t: Any) -> dict[str, Any] | None:
    """Handle the answer to Tara's own optional wellbeing offer. Returns an action or None if the message isn't an answer."""
    s, n = t.s, _norm(t.a.get("_raw", ""))
    st = s.wellbeing
    offered = st.get("offered")
    if not offered and not st.get("offered_callback"):
        return None
    yes = re.search(r"\b(yes|yeah|yep|sure|ok|okay|please|go ahead|that would help|let'?s|haan|ha)\b", n) and not re.search(r"\b(no|not now|nah|later)\b", n)
    no = re.search(r"\b(no|not now|nah|later|rather not|admission|course|fees?|focus on)\b", n)
    if offered == "explore" and (yes or explore_answer(n)[0]):
        st["offered"] = None
        areas, _ = explore_answer(n)
        if areas:
            return {"then": "explore_answer"}
        t.trees.append("W_explore")
        t.say("Great.")
        t.ask(EXPLORE_QUESTION)
        st["offered"] = "explore_answer"
        return {"handled": True}
    if offered == "explore_answer":
        st["offered"] = None
        return {"then": "explore_answer"}
    if st.get("offered_callback") and yes:
        st["offered_callback"] = False
        return {"then": "callback"}
    if offered == "routine" and yes:
        st["offered"] = None
        t.trees.append("W_routine")
        t.say(ROUTINE)
        return {"handled": True}
    if offered == "coping" and yes:
        st["offered"] = None
        t.trees.append("W_coping")
        t.say(COPING)
        return {"handled": True}
    if offered == "talk" and yes:
        st["offered"] = None
        t.trees.append("W_listen")
        t.say("I'm listening. Share only what you're comfortable with — and if at any point you'd rather move on to admissions, just say so.")
        return {"handled": True}
    if offered == "family_compare" and yes:
        st["offered"] = None
        t.trees.append("W_family")
        t.ask("Which course are you leaning towards, and which one would your family prefer?")
        return {"handled": True}
    if no or yes:
        st["offered"] = None
        st["offered_callback"] = False
        if no and not re.search(r"\b(admission|course|fees?|eligib|scholarship)", n):
            t.say("That's completely fine.")
        return None
    return None


def explore_reply(t: Any) -> list[str]:
    """Turn the student's answer to the exploration prompt into stated interests (they chose them)."""
    areas, tags = explore_answer(t.a.get("_raw", ""))
    if not areas:
        t.say("No problem — even a rough sense helps.")
        t.ask(EXPLORE_QUESTION)
        t.s.wellbeing["offered"] = "explore_answer"
        return []
    label = {"practical": "practical, hands-on work", "investigative": "investigating and problem-solving", "artistic": "creative work",
             "social": "helping and working with people", "enterprising": "leading and persuading", "organising": "organising information and numbers"}
    t.trees.append("W_explore")
    t.say("Thanks — that points towards " + " and ".join(label[a] for a in areas[:2]) + ". Interests are only one part of the picture, alongside what "
          "you're good at and what matters to you, and they grow as you try things.")
    return tags
