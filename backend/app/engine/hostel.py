"""Parent, hostel and student-life counselling.

For each message: identify the speaker and the concern(s); answer with VERIFIED facts only (app/knowledge/hostel.py),
kept separate from general guidance; name what the university does not publish instead of guessing; ask one useful
follow-up; and offer — with consent — to have the admission team call back about the unpublished details.

Replies exist in English, Hindi and Hinglish (the session's language). General guidance is labelled as such and is
practical, not clinical: if the concern is about mental health or safety risk, the wellbeing module takes over first.
"""

from __future__ import annotations

import re
from typing import Any

from app.engine.language import tr
from app.knowledge import hostel as K

# concern -> (pattern on the normalised + glossed text, facts to give, unpublished topics it raises, kind)
CONCERNS: list[tuple[str, str, list[str], list[str], str]] = [
    ("availability", r"\b(availab\w*|seats?|vacan\w*|get a (room|hostel)|hostel (seat|room) (left|available)|allot\w*|how many rooms)\b", ["separate", "rooms", "wifi"], ["availability"], "facility"),
    ("room_sharing", r"\b(shar(e|ing)|single room|double|triple|how many (students|people) (in|per) (a )?room|occupancy|room ?mates?|roommate)\b", ["rooms"], ["roommate_choice"], "facility"),
    ("boys_girls", r"\b(girls?|boys?|daughter|ladies|women)\b.{0,30}\b(hostel|stay|room|accommodation)\b|\b(hostel|accommodation)\b.{0,30}\b(girls?|boys?|daughter|separate)\b", ["separate"], [], "facility"),
    ("food", r"\b(food|mess|canteen|meals?|breakfast|lunch|dinner|supper|veg\w*|menu|khana|diet)\b", ["food"], ["mess_timings"], "facility"),
    ("hygiene", r"\b(clean\w*|hygien\w*|bathroom|toilet|washroom|housekeeping|water)\b", ["rooms"], ["study_space"], "facility"),
    ("laundry", r"\b(laundry|washing (clothes|machine)|wash (his|her|my) clothes|clothes)\b", [], ["laundry"], "facility"),
    ("internet", r"\b(wi-?fi|internet|network)\b", ["wifi"], [], "facility"),
    ("study", r"\b(study (room|space|hall|facilit\w*)|study in (the )?hostel|library|quiet (place|space))\b", ["wifi"], ["study_space"], "facility"),
    ("warden", r"\bwardens?\b", ["separate"], [], "facility"),
    ("security", r"\b(safe(ty)?|secur\w*|cctv|guards?|camera|ragging|harass\w*|bully\w*)\b", ["separate", "welfare"], ["security", "entry_exit"], "safety"),
    ("medical", r"\b(medical|doctor|sick|ill|illness|fever|hospital|ambulance|medicines?|health)\b", ["health"], ["medical_detail"], "safety"),
    ("emergency", r"\bemergenc\w*\b", ["welfare", "health"], ["emergency_procedure"], "safety"),
    ("entry_exit", r"\b(curfew|in-?time|out-?time|entry|exit|go out|night out|leave (the )?campus|gate (close|timing))\w*", [], ["entry_exit"], "facility"),
    ("visitors", r"\b(visit(ors?|ing)?|meet (him|her|my (son|daughter|child))|come to see|visitors)\b", [], ["visitors"], "facility"),
    ("parent_communication", r"\b(parent communication|inform (the )?parents|update (the )?parents|attendance|how will i know|keep (me|us) (informed|updated)|call (home|us)|talk to (us|me) (daily|every day)|doesn'?t call|don'?t hear)\b", [], ["parent_updates"], "relationship"),
    ("expenses", r"\b(fee how much|hostel (fee|fees|cost|charges)|mess (fee|fees|charges)|expens\w*|pocket money|monthly (cost|budget|expense)|how much (is|for|does) (the )?(hostel|mess|room)|cost of (the )?hostel)\b", [], ["fees"], "money"),
    ("homesickness", r"\b(homesick\w*|miss(es|ing)? (home|family|us|parents)|away from home|first time|never (stayed|lived|been) (away|alone)|living away)\b", ["campus_living"], [], "adjustment"),
    ("loneliness", r"\b(lonely|(?<!manage )alone|loneliness|no friends|isolat\w*)\b", ["activities"], [], "adjustment"),
    ("shyness", r"\b(shy|introvert\w*|quiet (child|boy|girl|person)|reserved|doesn'?t talk much|not (very )?social)\b", ["activities"], [], "adjustment"),
    ("friends", r"\b(make friends|friends|fit in|bond|socialis\w*|socializ\w*)\b", ["activities"], [], "adjustment"),
    ("roommate_problem", r"^(?=.*\broommates?\b)(?=.*\b(problem|issue|fight|rude|noisy|messy|irritat\w*|disagreement|bully\w*)\b)", ["separate"], ["roommate_choice"], "adjustment"),
    ("independent_living", r"\b(adjust\w*|manage alone|manage (on (his|her|their) own|by (him|her)self)|independen\w*|look after (him|her|them)self|take care of (him|her)self|cope|handle (it|hostel life))\b", ["rooms", "food"], [], "adjustment"),
    ("disagreement", r"\b(disagree\w*|argu\w*|fight|we don'?t agree|(he|she) wants (hostel|to stay)|i want (him|her) to (stay|commute|live)|doesn'?t want (to stay in )?(the )?hostel|wants to stay at home|i don'?t want (him|her) in (the )?hostel)\b", [], [], "relationship"),
]
HOSTEL_CONTEXT = r"\b(hostel|room|mess|warden|roommate|stay(ing)? (on|in) campus|accommodation|live on campus|away from home|living away|first time)\b"

ADVICE: dict[str, dict[str, str]] = {
    "homesickness": {
        "en": "Homesickness is very common in the first weeks of living away and usually eases as routines and friendships form. What tends to help: agree a regular call time rather than calling all day, keep a few familiar things in the room, and plan the first visit home in advance.",
        "hi": "घर से दूर रहने के शुरुआती हफ़्तों में घर की याद आना बहुत आम है, और routine व दोस्ती बनने के साथ यह आमतौर पर कम हो जाता है। जो मदद करता है: दिन भर फ़ोन करने के बजाय बात करने का एक तय समय रखें, कमरे में घर की कुछ जानी-पहचानी चीज़ें रखें, और घर आने की पहली तारीख पहले से तय कर लें।",
        "hl": "Ghar se door rehne ke shuruaati hafton mein ghar ki yaad aana bahut common hai, aur routine aur dosti banne ke saath yeh aam taur par kam ho jaata hai. Jo madad karta hai: din bhar phone karne ke bajaye baat karne ka ek fixed time rakhiye, room mein ghar ki kuch jaani-pehchaani cheezein rakhiye, aur ghar aane ki pehli date pehle se tay kar lijiye."},
    "loneliness": {
        "en": "Feeling alone at first is normal in a new place. Small, regular contact helps more than waiting to feel ready: eating in the canteen rather than in the room, joining one club or activity early, and saying yes to a study group.",
        "hi": "नई जगह पर शुरू में अकेलापन लगना सामान्य है। तैयार महसूस होने का इंतज़ार करने से बेहतर है छोटे, नियमित कदम: कमरे के बजाय कैंटीन में खाना, जल्दी किसी एक club या activity से जुड़ना, और study group के लिए हाँ कहना।",
        "hl": "Nayi jagah par shuru mein akelapan lagna normal hai. Ready feel hone ka intezaar karne se behtar hai chhote, regular steps: room ke bajaye canteen mein khana, jaldi kisi ek club ya activity se judna, aur study group ke liye haan kehna."},
    "shyness": {
        "en": "Shy students often find it easier to make friends through structured activities — a club, sport, NSS or a project group — than in open social settings. One activity in the first two weeks is a realistic goal; there's no need to change their personality.",
        "hi": "शर्मीले छात्रों के लिए खुले social माहौल के बजाय किसी तय activity — club, खेल, NSS या project group — के ज़रिए दोस्त बनाना अक्सर आसान होता है। पहले दो हफ़्तों में एक activity शुरू करना एक सही लक्ष्य है; स्वभाव बदलने की ज़रूरत नहीं है।",
        "hl": "Sharmile students ke liye open social mahaul ke bajaye kisi structured activity — club, sport, NSS ya project group — se dost banana aksar aasaan hota hai. Pehle do hafton mein ek activity shuru karna ek sahi goal hai; personality badalne ki zaroorat nahi hai."},
    "friends": {
        "en": "Friendships usually form through repeated contact — the same classes, the same corridor, the same activity. Joining something regular early on does more than trying to meet everyone at once.",
        "hi": "दोस्ती आमतौर पर बार-बार मिलने से बनती है — एक ही class, एक ही corridor, एक ही activity। सबसे एक साथ मिलने की कोशिश से ज़्यादा असर जल्दी किसी नियमित चीज़ से जुड़ने का होता है।",
        "hl": "Dosti aam taur par baar-baar milne se banti hai — ek hi class, ek hi corridor, ek hi activity. Sabse ek saath milne ki koshish se zyada asar jaldi kisi regular cheez se judne ka hota hai."},
    "roommate_problem": {
        "en": "Most roommate problems are about routines — sleep times, noise, cleanliness and sharing. Agreeing a few simple rules in the first week helps. If a problem continues, the hostel warden is the person to go to; for ragging or harassment, the anti-ragging committee, and 112 in an emergency.",
        "hi": "ज़्यादातर roommate की परेशानियाँ routine से जुड़ी होती हैं — सोने का समय, शोर, सफ़ाई और चीज़ें बाँटना। पहले हफ़्ते में कुछ आसान नियम तय कर लेने से मदद मिलती है। अगर परेशानी बनी रहे तो hostel warden से बात करें; ragging या harassment के लिए anti-ragging committee, और emergency में 112।",
        "hl": "Zyaadatar roommate problems routine se jude hote hain — sone ka time, shor, safai aur cheezein share karna. Pehle hafte mein kuch simple rules tay karne se madad milti hai. Agar problem bani rahe to hostel warden se baat kijiye; ragging ya harassment ke liye anti-ragging committee, aur emergency mein 112."},
    "independent_living": {
        "en": "Skills worth practising before joining: managing a weekly budget, washing clothes, a steady sleep and study routine, taking any prescribed medicines on their own, and knowing whom to contact in an emergency. Most students adjust within the first semester; the first few weeks are usually the hardest.",
        "hi": "आने से पहले कुछ चीज़ों का अभ्यास करना अच्छा रहता है: हफ़्ते का budget संभालना, कपड़े धोना, सोने और पढ़ने का नियमित routine, डॉक्टर की दी हुई दवाइयाँ खुद समय पर लेना, और emergency में किससे संपर्क करें यह जानना। ज़्यादातर छात्र पहले semester में ढल जाते हैं; शुरुआती कुछ हफ़्ते आमतौर पर सबसे कठिन होते हैं।",
        "hl": "Join karne se pehle kuch cheezon ki practice achhi rehti hai: weekly budget sambhalna, kapde dhona, sone aur padhne ka regular routine, doctor ki di hui dawaiyan khud time par lena, aur emergency mein kisse contact karein yeh jaanna. Zyaadatar students pehle semester mein adjust ho jaate hain; shuru ke kuch hafte aam taur par sabse mushkil hote hain."},
    "disagreement": {
        "en": "When a parent and student disagree about the hostel, it helps to write down the concrete worries on each side — safety, cost, travel time, independence, studies — and check which can be answered with facts. Deciding together, with an agreed review after the first semester, usually works better than a one-sided decision.",
        "hi": "जब माता-पिता और छात्र हॉस्टल को लेकर असहमत हों, तो दोनों तरफ़ की ठोस चिंताएँ लिख लेना मदद करता है — सुरक्षा, खर्च, आने-जाने का समय, आत्मनिर्भरता, पढ़ाई — और देखें कि किनका जवाब तथ्यों से मिल सकता है। मिलकर फ़ैसला लेना, और पहले semester के बाद दोबारा बात करने पर सहमत होना, आमतौर पर एकतरफ़ा फ़ैसले से बेहतर रहता है।",
        "hl": "Jab parents aur student hostel ko lekar agree na karein, to dono taraf ki concrete chintayein likh lena madad karta hai — safety, kharcha, aane-jaane ka time, independence, padhai — aur dekhiye ki kinka jawab facts se mil sakta hai. Milkar decision lena, aur pehle semester ke baad dobara baat karne par agree karna, aam taur par ek-tarfa decision se behtar rehta hai."},
    "parent_communication": {
        "en": "Agreeing a rhythm of contact before joining — for example a short call on fixed days — works better than daily check-ins, and gives the student room to settle while you stay informed.",
        "hi": "आने से पहले बात करने का एक तय क्रम — जैसे तय दिनों पर छोटी call — रोज़ की पूछताछ से बेहतर काम करता है; इससे छात्र को ढलने का मौका मिलता है और आपको जानकारी भी रहती है।",
        "hl": "Join karne se pehle baat karne ka ek fixed rhythm — jaise fixed dinon par chhoti call — roz ki poochtaachh se behtar kaam karta hai; isse student ko settle hone ka mauka milta hai aur aapko jaankari bhi rehti hai."},
    "expenses": {
        "en": "For planning, keep the hostel and mess charges (once confirmed) separate from personal expenses such as travel, phone and stationery, and agree a monthly amount in advance.",
        "hi": "योजना बनाते समय हॉस्टल और मेस का खर्च (पुष्टि होने पर) निजी खर्चों — आने-जाने, फ़ोन, stationery — से अलग रखें, और महीने की रकम पहले से तय कर लें।",
        "hl": "Planning ke liye hostel aur mess ka kharcha (confirm hone par) personal kharchon — travel, phone, stationery — se alag rakhiye, aur monthly amount pehle se tay kar lijiye."},
    "security": {
        "en": "On a campus visit, it's reasonable to ask the hostel office directly about entry rules, security staff and how they handle late returns — and to note the women helpline and anti-ragging contacts in your child's phone.",
        "hi": "कैंपस visit पर हॉस्टल office से सीधे entry के नियम, security staff और देर से लौटने पर क्या होता है, यह पूछना ठीक है — और women helpline व anti-ragging के नंबर बच्चे के फ़ोन में save कर दें।",
        "hl": "Campus visit par hostel office se seedhe entry rules, security staff aur late aane par kya hota hai, yeh poochna theek hai — aur women helpline aur anti-ragging ke contacts bachche ke phone mein save kar dijiye."},
    "medical": {
        "en": "If your child has an ongoing condition or regular medicine, tell the hostel and the medical unit when they join, and pack a basic first-aid kit and any prescriptions.",
        "hi": "अगर बच्चे को कोई पुरानी बीमारी है या नियमित दवा चलती है, तो join करते समय हॉस्टल और medical unit को बताएँ, और first-aid kit व prescription साथ रखें।",
        "hl": "Agar bachche ko koi purani bimari hai ya regular dawai chalti hai, to join karte waqt hostel aur medical unit ko bataiye, aur first-aid kit aur prescriptions saath rakhiye."},
}

ACK = {
    ("parent", "adjustment"): ("It's natural to worry when your child will live away from home for the first time — most parents do.",
                               "जब बच्चा पहली बार घर से दूर रहने वाला हो, तो चिंता होना स्वाभाविक है — ज़्यादातर माता-पिता को होती है।",
                               "Jab bachcha pehli baar ghar se door rehne wala ho, to chinta hona natural hai — zyaadatar parents ko hoti hai."),
    ("student", "adjustment"): ("Moving into a hostel is a big change, and it's normal to wonder how it will go.",
                                "हॉस्टल में रहना एक बड़ा बदलाव है, और यह सोचना सामान्य है कि सब कैसा रहेगा।",
                                "Hostel mein rehna ek bada badlaav hai, aur yeh sochna normal hai ki sab kaisa rahega."),
    ("parent", "safety"): ("Your child's safety is the right thing to ask about first.", "बच्चे की सुरक्षा के बारे में पहले पूछना बिल्कुल सही है।",
                           "Bachche ki safety ke baare mein pehle poochna bilkul sahi hai."),
    ("parent", "relationship"): ("Thank you for sharing that — disagreements about hostel life are common in families, and they can usually be worked through.",
                                 "बताने के लिए धन्यवाद — हॉस्टल को लेकर परिवारों में असहमति आम है, और आमतौर पर इसका हल निकल आता है।",
                                 "Batane ke liye shukriya — hostel ko lekar families mein disagreement common hai, aur aam taur par iska hal nikal aata hai."),
    ("student", "relationship"): ("That's a common situation, and it can usually be worked out together.", "यह आम स्थिति है, और आमतौर पर मिलकर इसका हल निकल आता है।",
                                  "Yeh common situation hai, aur aam taur par milkar iska hal nikal aata hai."),
}


ACK_ROOMMATE = ("Roommate trouble can make hostel life feel much harder — it's worth sorting out early.",
                "Roommate के साथ परेशानी हॉस्टल की ज़िंदगी को मुश्किल बना सकती है — इसे जल्दी सुलझाना अच्छा है।",
                "Roommate ke saath problem hostel life ko mushkil bana sakti hai — ise jaldi suljhana achha hai.")


def concerns(norm: str) -> list[str]:
    found = [name for name, rx, *_ in CONCERNS if re.search(rx, norm)]
    if "roommate_problem" in found and "room_sharing" in found:
        found.remove("room_sharing")
    if "disagreement" in found and "independent_living" in found and not re.search(r"\badjust", norm):
        found.remove("independent_living")
    return found


def applies(norm: str) -> bool:
    """A hostel / living-away question (not just a passing mention of 'room' in another sense)."""
    return bool(re.search(HOSTEL_CONTEXT, norm)) or bool(re.search(r"\b(homesick|roommate|warden|curfew|laundry)\b", norm))


def _speaker(t: Any) -> str:
    return "parent" if (t.s.profile.user_type == "parent" or t.a.get("user_type") == "parent" or re.search(r"\b(my (son|daughter|child|ward|kid)|as a parent)\b", t.a["_norm"])) else "student"


def _lang(t: Any) -> str:
    return {"hi": "hi", "hinglish": "hl"}.get(t.s.language, "en")


def respond(t: Any) -> None:
    s, norm = t.s, t.a["_norm"]
    lg = _lang(t)
    found = concerns(norm) or ["general"]
    kinds = {next(k for n, _, _, _, k in CONCERNS if n == c) for c in found if c != "general"}
    speaker = _speaker(t)
    t.trees.append("U_hostel")
    if "safety" in kinds:
        t.trees.append("safety")
    if speaker == "parent":
        t.trees.append("O_parent")
    t.done.add("hostel")
    for c in found:
        if f"hostel:{c}" not in s.answered_topics:
            s.answered_topics.append(f"hostel:{c}")
    # 1. acknowledge, speaker-aware
    kind = "adjustment" if "adjustment" in kinds else "safety" if "safety" in kinds else "relationship" if "relationship" in kinds else None
    if "roommate_problem" in found:
        ack = ACK_ROOMMATE
    else:
        ack = ACK.get((speaker, kind)) if kind else None
    first_time = "hostel" not in s.answered_topics
    if ack and first_time:
        t.say(tr(s, *ack))
    # 2. verified facts for these concerns
    fact_ids: list[str] = []
    for c in sorted(found, key=lambda c: c == "boys_girls"):     # the hostel-type fact only first when it's the actual question
        ids = next((f for n, _, f, _, _ in CONCERNS if n == c), ["rooms", "separate", "food", "wifi"]) if c != "general" else ["rooms", "separate", "food", "wifi"]
        fact_ids += [i for i in ids if i not in fact_ids]
    if not first_time:   # don't repeat facts already given in this conversation
        fact_ids = [i for i in fact_ids if f"hostel_fact:{i}" not in s.answered_topics]
    if fact_ids:
        head = tr(s, "What the university officially publishes:", "विश्वविद्यालय आधिकारिक रूप से यह बताता है:", "University officially yeh batati hai:")
        shown = fact_ids[:2] if kinds <= {"adjustment", "relationship"} else fact_ids[:3]
        t.say(head + " " + " ".join(K.FACTS[i][lg] for i in shown))
        s.answered_topics.extend(f"hostel_fact:{i}" for i in shown if f"hostel_fact:{i}" not in s.answered_topics)
    # 3. unpublished topics that were asked about
    unknown: list[str] = []
    for c in found:
        if c == "general":
            continue
        unknown += [u for u in next(u for n, _, _, u, _ in CONCERNS if n == c) if u not in unknown]
    if "fees" in unknown:
        t.say(tr(s, f"The university doesn't publish hostel or mess fees, so I don't have a verified figure — the helpdesk ({K.HELPDESK}) can give the current amount.",
                 f"विश्वविद्यालय हॉस्टल या मेस की फ़ीस प्रकाशित नहीं करता, इसलिए मेरे पास पुष्ट आँकड़ा नहीं है — helpdesk ({K.HELPDESK}) मौजूदा रकम बता सकता है।",
                 f"University hostel ya mess ki fees publish nahi karti, isliye mere paas verified figure nahi hai — helpdesk ({K.HELPDESK}) current amount bata sakta hai."))
        unknown_rest = [u for u in unknown if u != "fees"]
    else:
        unknown_rest = unknown
    if unknown_rest:
        items = ", ".join(K.UNPUBLISHED[u][lg] for u in unknown_rest[:4])
        t.say(tr(s, f"Not published, so I won't guess: {items}. The helpdesk ({K.HELPDESK}) can confirm these.",
                 f"यह जानकारी प्रकाशित नहीं है, इसलिए मैं अनुमान नहीं लगाऊँगी: {items}। Helpdesk ({K.HELPDESK}) इनकी पुष्टि कर सकता है।",
                 f"Yeh jaankari published nahi hai, isliye main guess nahi karungi: {items}. Helpdesk ({K.HELPDESK}) inki confirmation de sakta hai."))
    # 4. general guidance, labelled
    advice = [ADVICE[c][lg] for c in found if c in ADVICE][:2]
    if advice:
        t.say(tr(s, "General guidance (not university policy): ", "सामान्य सलाह (विश्वविद्यालय की नीति नहीं): ", "General salah (university ki policy nahi): ") + " ".join(advice))
    if "adjustment" in kinds and speaker == "parent" and "health" not in fact_ids and "hostel_counselling_note" not in s.answered_topics:
        s.answered_topics.append("hostel_counselling_note")
        t.say(tr(s, "If the worry turns out to be more than settling-in — low mood that lasts, not sleeping or eating — the university's counselling centre in the Medical Unit is there for enrolled students.",
                 "अगर चिंता सिर्फ़ ढलने तक सीमित न रहे — लंबे समय तक उदासी, नींद या भूख न लगना — तो enrolled students के लिए Medical Unit में विश्वविद्यालय का counselling centre है।",
                 "Agar chinta sirf adjust hone tak seemit na rahe — lambe samay tak udaasi, neend ya bhookh na lagna — to enrolled students ke liye Medical Unit mein university ka counselling centre hai."))
    # 5. one next step: consent-based callback for unpublished details, otherwise a follow-up that narrows the concern
    if unknown and not s.profile.do_not_contact:
        s.pending_offer = {"kind": "hostel_callback", "topics": unknown[:4]}
        t.ask(tr(s, "Would you like me to ask the admission team to call you with these details?",
                 "क्या आप चाहेंगे कि मैं admission team से कहूँ कि वे आपको ये जानकारी देने के लिए कॉल करें?",
                 "Kya aap chahenge ki main admission team se kahoon ki woh aapko yeh details dene ke liye call karein?"))
    elif "adjustment" in kinds and "hostel_followup" not in s.answered_topics:
        s.answered_topics.append("hostel_followup")
        if speaker == "parent":
            t.ask(tr(s, "What worries you most — daily things like food and the room, making friends, or how your child will manage on their own?",
                     "आपको सबसे ज़्यादा किस बात की चिंता है — रोज़ की चीज़ें जैसे खाना और कमरा, दोस्त बनाना, या बच्चा खुद सब कैसे संभालेगा?",
                     "Aapko sabse zyada kis baat ki chinta hai — roz ki cheezein jaise khana aur room, dost banana, ya bachcha khud sab kaise sambhalega?"))
        else:
            t.ask(tr(s, "What feels hardest to imagine — the daily routine, making friends, or being away from family?",
                     "सबसे मुश्किल क्या लग रहा है — रोज़ का routine, दोस्त बनाना, या परिवार से दूर रहना?",
                     "Sabse mushkil kya lag raha hai — roz ka routine, dost banana, ya family se door rehna?"))
    elif "relationship" in kinds and "disagreement" in found:
        t.ask(tr(s, "What is the main worry on each side — is it safety, cost, studies or independence?",
                 "दोनों तरफ़ मुख्य चिंता क्या है — सुरक्षा, खर्च, पढ़ाई या आत्मनिर्भरता?",
                 "Dono taraf main chinta kya hai — safety, kharcha, padhai ya independence?"))
    if not t.questions:
        t.ask(tr(s, "Is there anything else about hostel life you'd like to know — rooms, food, safety or settling in?",
                 "क्या आप हॉस्टल के बारे में और कुछ जानना चाहेंगे — कमरे, खाना, सुरक्षा या वहाँ ढलना?",
                 "Kya aap hostel ke baare mein aur kuch jaanna chahenge — rooms, khana, safety ya wahan adjust hona?"))


def followup(t: Any) -> dict[str, Any] | None:
    """Answer to the callback offer. Returns {'then': 'callback', 'summary': ...}, {'handled': True} or None."""
    s = t.s
    offer = getattr(s, "pending_offer", None)
    if not offer or offer.get("kind") != "hostel_callback":
        return None
    n = t.a["_norm"]
    yes = re.search(r"\b(yes|yeah|yep|sure|ok|okay|please|go ahead|haan|ha|ji|bilkul)\b", n) and not re.search(r"\b(no|not now|nah|later|nahi)\b", n)
    no = re.search(r"\b(no|not now|nah|later|nahi|rather not)\b", n)
    s.pending_offer = None
    if yes:
        topics = ", ".join(K.UNPUBLISHED[u]["en"] for u in offer.get("topics", []))
        return {"then": "callback", "summary": f"Hostel details not published online: {topics}."}
    if no:
        t.trees.append("U_hostel")
        t.say(tr(s, f"No problem. You can call the helpdesk on {K.HELPDESK} whenever you like.",
                 f"कोई बात नहीं। आप कभी भी helpdesk को {K.HELPDESK} पर कॉल कर सकते हैं।",
                 f"Koi baat nahi. Aap kabhi bhi helpdesk ko {K.HELPDESK} par call kar sakte hain."))
        t.ask(tr(s, "Is there anything else about the hostel or admissions I can help with?",
                 "क्या हॉस्टल या admission के बारे में मैं और कुछ मदद कर सकती हूँ?",
                 "Kya hostel ya admission ke baare mein main aur kuch madad kar sakti hoon?"))
        return {"handled": True}
    return None


def tool_view(language: str = "en") -> dict[str, Any]:
    lg = {"hi": "hi", "hinglish": "hl"}.get(language, "en")
    return {"verified": [{"id": k, "info": v[lg], "source": v["src"]} for k, v in K.FACTS.items()],
            "not_published": [v["en"] for v in K.UNPUBLISHED.values()],
            "rule": "State only the verified items. For anything under not_published, say it isn't published and offer the helpdesk "
                    f"({K.HELPDESK}) or a call back from the admission team. Keep general advice clearly separate from university facts."}
