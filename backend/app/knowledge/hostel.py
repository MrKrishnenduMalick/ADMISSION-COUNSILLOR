"""Hostel and student-life facts for the parent/hostel counselling module — VERIFIED ONLY.

Every fact below comes from an official Adamas page (source ids in app/knowledge/sources.py). The hostel page
(https://adamasuniversity.ac.in/hostel-and-food/, re-checked 5 Dec 2026) does NOT state: fees or charges, number of rooms/beds,
security staff, CCTV, guards, laundry, doctor or ambulance access, visiting rules, entry/exit or curfew times, mess timings,
study rooms, parent communication or room allocation. Those topics are listed in UNPUBLISHED and Tara must say so, never guess.
"""

from __future__ import annotations

# fact id -> (text in en, hi, hinglish, source id)
FACTS: dict[str, dict[str, str]] = {
    "rooms": {"src": "src-hostel",
              "en": "Rooms are AC or non-AC, with single, two-bed or three-bed options, and come furnished with basic necessities.",
              "hi": "कमरे AC या non-AC हैं — single, दो-bed या तीन-bed के विकल्प — और ज़रूरी बुनियादी सामान के साथ furnished हैं।",
              "hl": "Rooms AC ya non-AC hain — single, do-bed ya teen-bed options — aur basic zaroorat ke saamaan ke saath furnished hain."},
    "separate": {"src": "src-hostel",
                 "en": "There are separate hostels for boys and girls, each run by a warden and their team.",
                 "hi": "लड़कों और लड़कियों के लिए अलग-अलग हॉस्टल हैं, और हर हॉस्टल एक warden और उनकी टीम चलाती है।",
                 "hl": "Ladkon aur ladkiyon ke liye alag-alag hostel hain, aur har hostel ek warden aur unki team chalati hai."},
    "wifi": {"src": "src-hostel",
             "en": "All hostels have Wi-Fi.", "hi": "सभी हॉस्टल में Wi-Fi है।", "hl": "Sabhi hostels mein Wi-Fi hai."},
    "food": {"src": "src-hostel",
             "en": "The canteen serves breakfast, lunch, high tea and supper; the weekly menu is set by the Executive Chef with the Hostel Administrative Body, with varied cuisines. There is also a CCD Express outlet on campus.",
             "hi": "कैंटीन में नाश्ता, दोपहर का खाना, high tea और रात का खाना मिलता है; हफ़्ते का menu Executive Chef और Hostel Administrative Body तय करते हैं, अलग-अलग तरह के खाने के साथ। कैंपस में CCD Express भी है।",
             "hl": "Canteen mein breakfast, lunch, high tea aur supper milta hai; weekly menu Executive Chef aur Hostel Administrative Body tay karte hain, alag-alag cuisines ke saath. Campus mein CCD Express bhi hai."},
    "campus_living": {"src": "src-hostel",
                      "en": "Adamas Knowledge City is a residential campus where faculty and students live together.",
                      "hi": "Adamas Knowledge City एक residential campus है जहाँ faculty और students साथ रहते हैं।",
                      "hl": "Adamas Knowledge City ek residential campus hai jahan faculty aur students saath rehte hain."},
    "welfare": {"src": "src-home",
                "en": "Campus welfare listed by the university: a 24x7 women helpline (8479918015), an anti-ragging policy and committee, a grievance redressal process and an anti-discrimination cell.",
                "hi": "विश्वविद्यालय द्वारा बताई गई सुविधाएँ: 24x7 women helpline (8479918015), anti-ragging नीति और committee, शिकायत निवारण (grievance redressal) व्यवस्था और anti-discrimination cell।",
                "hl": "University ki batayi suvidhayein: 24x7 women helpline (8479918015), anti-ragging policy aur committee, grievance redressal process aur anti-discrimination cell."},
    "health": {"src": "src-home+src-counselling",
               "en": "The university lists health facilities on campus, and its Centre for Psychotherapy and Counselling, in the Medical Unit, supports enrolled students' mental wellbeing.",
               "hi": "विश्वविद्यालय कैंपस पर health facilities बताता है, और Medical Unit में Centre for Psychotherapy and Counselling enrolled students की मानसिक भलाई में मदद करता है।",
               "hl": "University campus par health facilities batata hai, aur Medical Unit mein Centre for Psychotherapy and Counselling enrolled students ki mental wellbeing mein madad karta hai."},
    "activities": {"src": "src-home",
                   "en": "Student life includes clubs, sports and fitness, art and culture, and NSS.",
                   "hi": "Student life में clubs, खेल और fitness, कला-संस्कृति और NSS शामिल हैं।",
                   "hl": "Student life mein clubs, sports aur fitness, art-culture aur NSS shaamil hain."},
}

# topics the official pages do not cover: label in en / hi / hinglish
UNPUBLISHED: dict[str, dict[str, str]] = {
    "fees": {"en": "hostel and mess fees", "hi": "हॉस्टल और मेस की फ़ीस", "hl": "hostel aur mess ki fees"},
    "availability": {"en": "how many rooms or seats are available and how rooms are allotted", "hi": "कितने कमरे या सीटें उपलब्ध हैं और कमरे कैसे दिए जाते हैं", "hl": "kitne rooms ya seats available hain aur rooms kaise allot hote hain"},
    "roommate_choice": {"en": "whether students can choose or change roommates", "hi": "क्या छात्र अपना roommate चुन या बदल सकते हैं", "hl": "kya students apna roommate chun ya badal sakte hain"},
    "security": {"en": "security staff, guards or CCTV in the hostels", "hi": "हॉस्टल में security staff, guards या CCTV", "hl": "hostel mein security staff, guards ya CCTV"},
    "entry_exit": {"en": "entry and exit or curfew timings", "hi": "आने-जाने या curfew का समय", "hl": "entry-exit ya curfew timings"},
    "visitors": {"en": "rules for parents' and visitors' visits", "hi": "माता-पिता और मेहमानों के मिलने के नियम", "hl": "parents aur visitors ke milne ke rules"},
    "laundry": {"en": "laundry arrangements", "hi": "कपड़े धोने (laundry) की व्यवस्था", "hl": "laundry ki vyavastha"},
    "medical_detail": {"en": "doctor hours, ambulance or night-time medical arrangements", "hi": "डॉक्टर के घंटे, ambulance या रात में medical व्यवस्था", "hl": "doctor ke hours, ambulance ya raat mein medical vyavastha"},
    "mess_timings": {"en": "exact meal timings", "hi": "खाने का सटीक समय", "hl": "khane ka exact time"},
    "study_space": {"en": "study rooms or common rooms in the hostels", "hi": "हॉस्टल में study room या common room", "hl": "hostel mein study room ya common room"},
    "parent_updates": {"en": "whether the hostel informs parents about attendance or absences", "hi": "क्या हॉस्टल attendance या गैरहाज़िरी के बारे में माता-पिता को बताता है", "hl": "kya hostel attendance ya absence ke baare mein parents ko batata hai"},
    "emergency_procedure": {"en": "the hostel's own emergency procedure", "hi": "हॉस्टल की अपनी emergency प्रक्रिया", "hl": "hostel ki apni emergency process"},
}

HELPDESK = "9073905727"
TOLL_FREE = "1800 419 7423"
