"""Language support: English, Hindi (Devanagari), romanised Hindi and Hinglish / code-switching.

No translation service or language model is used. Two deterministic pieces:

1. Understanding — `canonical(text)` converts Devanagari digits to ASCII, rewrites unit words in place
   ("78 प्रतिशत" -> "78 %", "12वीं" -> "class 12") and appends English *glosses* for known Hindi / Hinglish words and
   phrases ("फीस कितनी है" -> "... ¦ fee how much"). The engine's existing English rules then match. The original
   words stay in the text, so nothing that already matched stops matching.
2. Replying — `detect()` labels each message en / hi / hinglish; the session keeps the user's current language.
   Key responses (greeting, safety/crisis messages, the human-assistance flow, the hostel/parent module) have hand-written
   Hindi and Hinglish versions via `tr()`. Other text-chat replies stay in English with a one-time note saying so.
   In voice calls Vapi's model speaks the reply; tool results tell it which language to use (`voice_hint`).

Bengali is intentionally not supported yet.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# High-precision romanised-Hindi words (not English words). Used for detection only.
HINGLISH_MARKERS = {
    "hai", "hain", "hoon", "hu", "kya", "kaise", "kaisa", "kaisi", "kitna", "kitni", "kitne", "nahi", "nahin", "nai", "mera", "meri", "mere",
    "mujhe", "mujhko", "hum", "humara", "hamara", "humko", "aap", "aapka", "aapki", "apna", "apni", "karna", "karta", "karti", "karte", "karu",
    "karoon", "sakta", "sakti", "sakte", "payega", "payegi", "paega", "paegi", "chahiye", "chahta", "chahti", "chahte", "bhi", "mein", "raha", "rahi",
    "rahe", "rahega", "rahegi", "wala", "wali", "bahut", "bohot", "accha", "acha", "theek", "thik", "haan", "beta", "beti", "bachcha", "bachha",
    "bacche", "kab", "kahan", "kyun", "kyon", "kaun", "kaunsa", "konsa", "abhi", "pehli", "pehle", "baar", "ghar", "door", "lekin", "aur", "toh",
    "yeh", "ye", "woh", "wo", "jaana", "jana", "milega", "milegi", "milta", "hoga", "hogi", "hota", "hoti", "tha", "thi", "kuch", "sab", "batao",
    "bataiye", "bataye", "samjhao", "kijiye", "karein", "dijiye", "chalega", "padhai", "padhna", "naukri", "paisa", "paise", "zyada", "kam",
    "ladka", "ladki", "dost", "akela", "akeli", "pareshan", "dar", "lagta", "lagti", "lag", "rahna", "rehna", "khana", "kamra", "beta", "ji",
}
_STRONG = {"hai", "hain", "kya", "nahi", "nahin", "mujhe", "kaise", "kitni", "kitna", "chahiye", "haan", "payega", "sakta", "sakti", "mera", "meri"}

# (pattern, english gloss). Romanised patterns use word boundaries; Devanagari ones are plain substrings.
_ROMAN: list[tuple[str, str]] = [
    # people / speaker
    (r"\bmera (beta|ladka|bachcha|bachha)\b|\bmere (bete|ladke)\b|\bmeri beti\b|\bmeri ladki\b", "my child"),
    (r"\b(beta|ladka)\b", "my son"), (r"\b(beti|ladki)\b", "my daughter"), (r"\b(bachcha|bachha|bacche|bachche)\b", "my child"),
    (r"\b(papa|mummy|maa|mata ?pita|ghar ?wale|gharwale|parents)\b", "parents"),
    (r"\bmain (ek )?(parent|pita|papa|maa|mother|father)\b|\bhum (parents|mata ?pita)\b", "as a parent"),
    (r"\b(mujhe|mujhko|main|mai)\b", "i"),
    # money
    (r"\b(fees?|fee) (kitni|kitna|kya)\b|\b(kitni|kitna) (fees?|fee|paisa|kharcha|lagega|lagegi)\b|\bkharcha\b", "fee how much"),
    (r"\b(scholarship|vazifa|chhatravritti)\b", "scholarship"),
    (r"\b(mehenga|mehnga|mahanga)\b", "expensive"), (r"\bafford nahi\b|\bpaise nahi\b|\bpaisa nahi\b", "can't afford"),
    (r"\bloan\b|\bkarza\b|\bkarz\b", "loan"),
    # admission
    (r"\b(admission|dakhila|pravesh) (kaise|kaisa)\b|\bkaise apply\b|\bapply kaise\b", "how to apply"),
    (r"\b(eligible|yogya)\b|\b(admission|dakhila) (mil(ega|egi|e)?)\b|\bkar (sakta|sakti|sakte) (hoon|hu|hain)?\b", "eligibility can i get admission"),
    (r"\bkya (karna chahiye|karu|karoon|karein|karna hoga)\b|\bkya (lena|chunna) chahiye\b", "what should i do"),
    (r"\bmaan (lijiye|lo|lete hain)\b", "suppose"), (r"\bkya (options|vikalp) hain\b", "what are my options"),
    (r"\bkaun ?sa course\b|\bkonsa course\b|\bkya (padhu|padhoon|karu|karoon)\b|\bkaunsa course\b", "which course should i take"),
    (r"\b(last date|aakhri (date|tareekh)|antim tithi)\b", "deadline"),
    (r"\b(kagaz|kaagaz|documents?|dastavez)\b", "documents"),
    (r"\b(naukri|job) (milegi|milega|lagegi)\b|\bplacement (kaisa|kaisi|kitna)\b", "placement get a job"),
    (r"\b(baarahvi|barahvi|12 ?vi|12vi)\b", "class 12"),
    # hostel / parent concerns
    (r"\b(hostel|chhatravas)\b", "hostel"), (r"\b(kamra|kamre|room)\b", "room"), (r"\b(khana|khaana|bhojan|mess)\b", "food mess"),
    (r"\bghar se (door|dur|bahar)\b", "away from home"), (r"\b(pehli baar|pahli baar)\b", "first time"),
    (r"\badjust\b", "adjust"), (r"\b(akela|akeli|akelapan)\b", "lonely"), (r"\b(dost|doston|friends?)\b", "friends"),
    (r"\b(sharmila|sharmili|sharmeela|shy)\b", "shy"), (r"\b(ghar ki yaad|yaad aati|yaad aayegi)\b", "homesick"),
    (r"\b(suraksha|surakshit|safe)\b", "safety"), (r"\b(ladkiyon|girls) (ke liye|ka|ki)\b", "girls"),
    (r"\b(roommate|room ?partner)\b", "roommate"),
    (r"\bmanage kar (payega|payegi|lega|legi|paega|paegi)\b|\bkhud (sab )?(sambhal|manage)\w*", "manage alone"),
    (r"\b(room|kamre) (mein|me) kitne\b|\bkitne (log|students|bachche) (ek )?(room|kamre)\b", "how many students in a room"),
    (r"\b(noisy|shor|ganda|gandagi)\b", "noisy"), (r"\bavailable\b|\bmilega hostel\b|\bhostel milega\b", "available"), (r"\b(laundry|kapde dhona|dhulai)\b", "laundry"), (r"\b(wifi|internet)\b", "internet"),
    (r"\b(warden)\b", "warden"), (r"\b(doctor|dawai|ilaaj|bimar|beemar)\b", "medical"), (r"\b(milne|mulaqat|visit) (aa|kar)\b", "visitors"),
    (r"\b(baat (nahi|kam) (karta|karti))\b", "parent communication"), (r"\b(jhagda|jhagadna|behas)\b", "disagreement"),
    # feelings (feed the wellbeing assessment)
    (r"\b(tension|pareshan|pareshaan|chinta)\b", "worried"), (r"\b(dar|darr|ghabra\w*|ghabrahat)\b", "scared anxious"),
    (r"\b(udaas|udas|dukhi)\b", "sad"), (r"\bneend nahi\b", "can't sleep"), (r"\b(stress|dabav|pressure)\b", "stressed"),
    # requests
    (r"\b(kisi se|insaan se|person se|team se|counsellor se) baat\b|\bbaat karni hai\b|\bbaat karwa\b", "i want to talk to someone"),
    (r"\b(call ?back|phone kar(o|na|iye|ein))\b", "call me back"),
    (r"\b(madad|help)\b", "help"), (r"\b(kahan hai|kahaan hai|kidhar hai)\b", "where is"), (r"\bbus\b", "bus"),
    (r"\b(namaste|namaskar|pranam)\b", "namaste"),
    (r"\b(subah|savere)\b", "morning"), (r"\b(dopahar|dopehar)\b", "afternoon"), (r"\b(shaam|sham)\b", "evening"),
    (r"\bkabhi bhi\b", "any time"), (r"\bkal\b", "tomorrow"),
    # safety check answers
    (r"\b(safe|surakshit) nahi\b|\btheek nahi (hoon|hu)\b", "i'm not safe"),
    (r"\b(main |mai )?(safe|theek|thik|surakshit) (hoon|hu)\b|\bkoi (mere )?saath hai\b", "i'm safe"),
    # crisis (kept broad on purpose; the wellbeing module decides)
    (r"\b(marna chah\w*|mar jaana chah\w*|mar jana chah\w*|jeena nahi chah\w*|jina nahi chah\w*|khudkushi|aatmahatya|atmahatya|zindagi khatam|khud ko (khatam|maar))\b", "want to die"),
]
_DEVA: list[tuple[str, str]] = [
    ("मेरा बेटा", "my son"), ("मेरे बेटे", "my son"), ("बेटा", "my son"), ("बेटी", "my daughter"), ("बच्चा", "my child"), ("बच्चे", "my child"),
    ("बच्ची", "my child"), ("माता-पिता", "parents"), ("माता पिता", "parents"), ("मम्मी", "parents"), ("पापा", "parents"), ("अभिभावक", "as a parent"),
    ("मैं", "i"), ("मुझे", "i"), ("मेरा", "my"), ("मेरी", "my"),
    ("फीस", "fee"), ("फ़ीस", "fee"), ("शुल्क", "fee"), ("कितनी", "how much"), ("कितना", "how much"), ("खर्च", "fee how much"),
    ("छात्रवृत्ति", "scholarship"), ("स्कॉलरशिप", "scholarship"), ("महंगा", "expensive"), ("महँगा", "expensive"), ("लोन", "loan"), ("कर्ज", "loan"),
    ("प्रवेश", "admission"), ("दाखिला", "admission"), ("एडमिशन", "admission"), ("कैसे", "how"), ("आवेदन", "how to apply"),
    ("योग्य", "eligibility"), ("पात्र", "eligibility"), ("कर सकता", "can i"), ("कर सकती", "can i"), ("मिलेगा", "will i get"), ("मिलेगी", "will i get"),
    ("कौन सा कोर्स", "which course should i take"), ("क्या करना चाहिए", "what should i do"), ("क्या करूँ", "what should i do"),
    ("क्या करूं", "what should i do"), ("बेहतर", "which is better"), ("तुलना", "compare"), ("अंतर", "difference between"),
    ("सबसे अच्छा", "best option"), ("क्या विकल्प", "what are my options"), ("सुझाव", "suggest"), ("मान लीजिए", "suppose"),
    ("बिज़नेस", "business"), ("बिजनेस", "business"), ("व्यापार", "business"), ("फाइनेंस", "finance"), ("वित्त", "finance"),
    ("मीडिया", "media"), ("बायोटेक्नोलॉजी", "biotechnology"), ("जैव प्रौद्योगिकी", "biotechnology"), ("रोबोटिक्स", "robotics"),
    ("साइबर सुरक्षा", "cyber security"), ("मनोविज्ञान", "psychology"), ("कृषि", "agriculture"), ("नर्सिंग", "nursing"), ("होटल मैनेजमेंट", "hotel management"),
    ("रुचि", "interested in"), ("डेटा साइंस", "data science"), ("टेक्नोलॉजी", "technology"), ("इलेक्ट्रॉनिक्स", "electronics"), ("क्या लेना चाहिए", "what should i take"), ("क्या कर सकता", "what can i do"), ("क्या कर सकती", "what can i do"),
    ("कॉमर्स", "commerce"), ("वाणिज्य", "commerce"), ("साइंस", "science"), ("आर्ट्स", "arts"), ("खुद की तुलना", "compare myself with others"), ("कोर्स", "course"), ("आखिरी तारीख", "deadline"), ("दस्तावेज", "documents"), ("दस्तावेज़", "documents"),
    ("नौकरी", "placement get a job"), ("प्लेसमेंट", "placement"), ("वेतन", "salary"), ("करियर", "career"),
    ("इंजीनियरिंग", "engineering"), ("कंप्यूटर", "computer"), ("बीटेक", "btech"), ("बी.टेक", "btech"), ("एमबीए", "mba"), ("बीबीए", "bba"), ("बीसीए", "bca"),
    ("कानून", "law"), ("फार्मेसी", "pharmacy"), ("प्रबंधन", "management"), ("विज्ञान", "science"), ("गणित", "maths"), ("जीवविज्ञान", "biology"),
    ("वाणिज्य", "commerce"), ("कला", "arts"), ("पत्रकारिता", "journalism"), ("डिजाइन", "design"),
    ("हॉस्टल", "hostel"), ("होस्टल", "hostel"), ("छात्रावास", "hostel"), ("कमरा", "room"), ("कमरे", "room"), ("खाना", "food mess"), ("भोजन", "food mess"),
    ("मेस", "mess"), ("घर से दूर", "away from home"), ("पहली बार", "first time"), ("एडजस्ट", "adjust"), ("अकेला", "lonely"), ("अकेली", "lonely"),
    ("अकेलापन", "lonely"), ("दोस्त", "friends"), ("शर्मीला", "shy"), ("शर्मीली", "shy"), ("घर की याद", "homesick"), ("सुरक्षा", "safety"),
    ("सुरक्षित", "safety"), ("लड़कियों", "girls"), ("रूममेट", "roommate"), ("खुद सब संभाल", "manage alone"), ("संभाल पाएगी", "manage alone"), ("संभाल पाएगा", "manage alone"),
    ("कमरे में कितने", "how many students in a room"), ("शोर", "noisy"), ("उपलब्ध", "available"), ("कर्फ्यू", "curfew"),
    ("लौटना", "be back curfew"), ("मिलने आ", "visitors"), ("कपड़े", "laundry"), ("इंटरनेट", "internet"), ("वाईफाई", "internet"),
    ("वार्डन", "warden"), ("डॉक्टर", "medical"), ("इलाज", "medical"), ("बीमार", "medical"), ("मिलने", "visitors"), ("झगड़ा", "disagreement"),
    ("बात नहीं करता", "parent communication"), ("बात नहीं करती", "parent communication"),
    ("तनाव", "stressed"), ("परेशान", "worried"), ("चिंता", "worried"), ("डर", "scared"), ("घबराहट", "anxious"), ("उदास", "sad"), ("नींद नहीं", "can't sleep"),
    ("किसी से बात", "i want to talk to someone"), ("बात करनी है", "i want to talk to someone"), ("कॉल बैक", "call me back"), ("मदद", "help"),
    ("सुबह", "morning"), ("दोपहर", "afternoon"), ("शाम", "evening"), ("कभी भी", "any time"), ("कल", "tomorrow"),
    ("कहाँ है", "where is"), ("कहां है", "where is"), ("बस", "bus"), ("नमस्ते", "namaste"), ("नमस्कार", "namaste"),
    ("सुरक्षित नहीं", "i'm not safe"), ("ठीक नहीं हूँ", "i'm not safe"), ("सुरक्षित हूँ", "i'm safe"), ("सुरक्षित हूं", "i'm safe"),
    ("ठीक हूँ", "i'm safe"), ("ठीक हूं", "i'm safe"), ("मेरे साथ है", "someone is with me"),
    ("मरना चाहता", "want to die"), ("मरना चाहती", "want to die"), ("मर जाना चाहता", "want to die"), ("मर जाना चाहती", "want to die"),
    ("जीना नहीं चाहता", "want to die"), ("जीना नहीं चाहती", "want to die"), ("आत्महत्या", "want to die"), ("खुद को खत्म", "want to die"),
    ("ज़िंदगी खत्म", "want to die"), ("जिंदगी खत्म", "want to die"), ("खुद को मार", "want to die"),
]
# in-place rewrites so number-adjacent patterns keep working
_INPLACE: list[tuple[str, str]] = [
    (r"(\d+(?:\.\d+)?)\s*(lakh|lac|लाख)\s*(tak|तक|se zyada nahi|से ज़्यादा नहीं|से ज्यादा नहीं)", r"up to \1 lakh"),
    (r"(\d+(?:\.\d+)?)\s*लाख", r"\1 lakh"), (r"बजट", "budget"), (r"हज़ार|हजार", "thousand"),
    (r"(\d)\s*(प्रतिशत|फीसदी|फ़ीसदी|pratishat|percent|parsent)", r"\1 %"),
    (r"\b(12|बारह)\s*(वीं|वी|th)\b|बारहवीं|12वीं|12 वीं", " class 12 "), (r"10\s*(वीं|वी)|दसवीं", " class 10 "),
    (r"\b(\d{2,4})\s*(में से|mein se|me se)\s*(\d{2,4})", r"\1 out of \3"),
    (r"(\d{2,4})\s*(अंक|नंबर|number|marks)\s*(में से|mein se)\s*(\d{2,4})", r"\1 out of \4"),
]
_ROMAN_RX = [(re.compile(p), g) for p, g in _ROMAN]
# Devanagari: never match inside another word ("बस" must not match "सबसे"); short words need a boundary on both sides
_DV = "\u0900-\u097F"
_DEVA_RX = [(re.compile(f"(?<![{_DV}])" + re.escape(w) + (f"(?![{_DV}])" if len(w) <= 3 else "")), g) for w, g in _DEVA]
_INPLACE_RX = [(re.compile(p, re.I), r) for p, r in _INPLACE]
_YES = r"^\s*(haan|han|ha|ji|ji haan|haan ji|bilkul|theek hai|thik hai|हाँ|हां|जी|जी हाँ|बिल्कुल|ठीक है)\s*[.!]?\s*$"
_NO = r"^\s*(nahi|nahin|na|nai|ji nahi|नहीं|ना|जी नहीं)\s*[.!]?\s*$"


def ascii_digits(text: str) -> str:
    return (text or "").translate(_DIGITS)


def detect(text: str) -> str:
    """'hi' (mostly Devanagari), 'hinglish' (romanised Hindi or Hindi-English mix), or 'en'."""
    t = ascii_digits(text or "")
    letters = re.findall(r"[^\W\d_]", t)
    if not letters:
        return "en"
    deva = len(DEVANAGARI.findall(t))
    if deva / len(letters) >= 0.3:
        return "hi"
    words = re.findall(r"[a-z']+", t.lower())
    hits = [w for w in words if w in HINGLISH_MARKERS]
    if len(hits) >= 2 or (hits and (set(hits) & _STRONG) and len(words) <= 6) or (deva and hits):
        return "hinglish"
    return "en"


def is_evidence(text: str) -> bool:
    """Enough words to switch the session's language (short replies like 'yes' or '62' keep the current language)."""
    t = ascii_digits(text or "")
    return len(re.findall(r"[^\W\d_]+", t)) >= 3 or bool(DEVANAGARI.search(t))


@lru_cache(maxsize=4096)
def gloss(text: str) -> tuple[str, ...]:
    t = ascii_digits(text or "").lower()
    out: list[str] = []
    for rx, g in _ROMAN_RX:
        if g not in out and rx.search(t):
            out.append(g)
    for rx, g in _DEVA_RX:
        if g not in out and rx.search(t):
            out.append(g)
    if re.search(_YES, t):
        out.append("yes")
    elif re.search(_NO, t):
        out.append("no")
    return tuple(out)


@lru_cache(maxsize=4096)
def canonical(text: str) -> str:
    """Text the English rules can read: digits normalised, units rewritten in place, glosses appended."""
    t = ascii_digits(text or "")
    if not DEVANAGARI.search(t) and not re.search(r"[a-z]", t.lower()):
        return t
    for rx, rep in _INPLACE_RX:
        t = rx.sub(rep, t)
    g = gloss(text)
    if g and (DEVANAGARI.search(text or "") or detect(text) != "en" or re.search(_YES + "|" + _NO, t.lower())):
        t = t + " ¦ " + " ".join(g)
    return t


# ------------------------------------------------------------------ replying
NAMES = {"en": "English", "hi": "Hindi", "hinglish": "Hinglish"}


def update(s: Any, text: str) -> str:
    """Track the user's language on the session; returns the language to reply in."""
    lang = detect(text)
    cur = getattr(s, "language", "en") or "en"
    if lang != cur and (is_evidence(text) or lang != "en"):
        s.language = lang
    return s.language


def tr(s: Any, en: str, hi: str | None = None, hl: str | None = None) -> str:
    lang = getattr(s, "language", "en") if s is not None else "en"
    if lang == "hi" and hi:
        return hi
    if lang == "hinglish" and hl:
        return hl
    return en


ENGLISH_NOTE = {
    "hi": "(मैं यह जानकारी अभी अंग्रेज़ी में दे रही हूँ ताकि फ़ीस, अंक और नियम बिल्कुल सही रहें। आप हिंदी में ही पूछते रहिए — मैं समझ रही हूँ।)",
    "hinglish": "(Yeh details main abhi English mein de rahi hoon taaki fees, marks aur rules bilkul sahi rahein. Aap Hindi ya Hinglish mein hi poochte rahiye — main samajh rahi hoon.)",
}


def voice_hint(lang: str) -> dict[str, Any]:
    """Added to tool results so Vapi's model answers in the caller's language."""
    if lang == "hi":
        instr = "The caller is speaking Hindi. Reply in natural spoken Hindi. Keep every number, fee, date, phone number and programme name exactly as given."
    elif lang == "hinglish":
        instr = "The caller is mixing Hindi and English. Reply in the same natural Hinglish. Keep every number, fee, date, phone number and programme name exactly as given."
    else:
        instr = "Reply in English unless the caller switches language."
    return {"language": lang, "reply_language": instr}


_EN_FUNCTION = {"the", "and", "is", "are", "you", "your", "to", "of", "for", "a", "an", "can", "with", "this", "that", "it", "be", "will",
                "have", "has", "what", "which", "would", "should", "or", "if", "from", "about", "there", "their", "they", "we", "our", "these"}


def looks_untranslated(text: str, lang: str) -> bool:
    if lang == "hi":
        return len(DEVANAGARI.findall(text)) < 0.2 * max(1, len(re.findall(r"[^\W\d_]", text)))
    if lang == "hinglish":
        words = re.findall(r"[a-z']+", text.lower())
        return len(words) >= 6 and sum(w in _EN_FUNCTION for w in words) > 0.2 * len(words)
    return False
