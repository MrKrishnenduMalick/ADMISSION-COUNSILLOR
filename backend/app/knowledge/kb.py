"""Knowledge base: institutional facts, each tied to an official source record (app/knowledge/sources.py).

verification_status
  verified            read on an official Adamas page or document; cycle-stamped
  official_no_detail  the official site mentions it but publishes no detail
  general_guidance    common admissions practice, always labelled as guidance (not an Adamas fact)
  unknown             not published by the university; Tara must say so and offer to record the question

Third-party portals are NOT approved sources (Part 8). Earlier third-party estimates (hostel fees, placement
percentages, NAAC grade from portals) were removed in this version.
"""

from __future__ import annotations

from typing import Any

from app.knowledge.sources import CURRENT_CYCLE, LAST_VERIFIED, SOURCES

CONFIDENCE = {"verified": 0.95, "official_no_detail": 0.6, "general_guidance": 0.5, "unknown": 0.0}


def k(kid: str, category: str, info: str, status: str, source_id: str | None, cycle: str | None = None, **extra: Any) -> dict[str, Any]:
    src = SOURCES.get(source_id or "", {})
    return {
        "id": kid, "category": category, "information": info, "verification_status": status,
        "source_id": source_id, "source": src.get("title", "General guidance (not an Adamas source)" if status == "general_guidance" else "Not published"),
        "source_url": src.get("url"), "cycle": cycle or src.get("cycle"), "last_verified": LAST_VERIFIED,
        "confidence": CONFIDENCE[status], **extra,
    }


KNOWLEDGE: list[dict[str, Any]] = [
    # ---- University ----
    k("uni-address", "university", "Adamas University, Barasat-Barrackpore Road, Barbaria, P.O. Jagannathpur, District 24 Parganas (North), Kolkata-700 126, West Bengal, India.", "verified", "src-home"),
    k("uni-act", "university", "Adamas University was established under the Adamas University Act 2014 (West Bengal Act IV of 2014), in force from 11 April 2014, and is recognised by UGC under Section 22 of the UGC Act, 1956 as competent to award degrees.", "verified", "src-recognitions"),
    k("uni-campus", "campus", "The university describes its campus as 120 acres of green campus (Adamas Knowledge City).", "verified", "src-home"),
    k("uni-schools", "university", "Ten schools: Engineering & Technology; Basic & Applied Sciences; Liberal Arts & Culture Studies; Law & Justice; Business; Life Science & Biotechnology; Health & Medical Sciences; Education; Smart Agriculture; Media & Communication — plus a Centre for Lifelong Learning.", "verified", "src-home"),
    k("uni-intl", "university", "The university states collaborations with more than 85 universities across 41 countries, and students and faculty from more than 25 countries.", "verified", "src-home"),
    k("uni-approvals", "accreditation", "The Recognitions and Approvals page states 'Accreditation: NAAC A' (no validity period is shown). AICTE approves all undergraduate engineering programmes (approval letters linked up to 2026-27). BCI recognises the 5-year BA LL.B (Hons) and BBA LL.B (Hons) (letters up to 2026-27). NCTE approval is listed for the B.Ed. PCI approval letters are linked up to AY 2024-25; current PCI validity is not stated, so please confirm it for B.Pharm/D.Pharm.", "verified", "src-recognitions"),
    k("uni-nirf", "accreditation", "The site links NIRF 2026 and NIRF 2023 pages but does not state a rank or band.", "official_no_detail", "src-home"),
    # ---- Contacts ----
    k("contact-phone", "contact", "Toll-free admissions line: 1800 419 7423.", "verified", "src-home"),
    k("contact-helpdesk", "contact", "AU Helpdesk: 9073905727. WhatsApp: 7890236904.", "verified", "src-home"),
    k("contact-women", "contact", "24x7 Women Helpline: 8479918015.", "verified", "src-home"),
    k("contact-portal", "contact", "Apply online at apply.adamasuniversity.ac.in (register, verify OTP, fill the form, pay the application fee, submit). The portal currently shows an 'Admission 2026' label.", "verified", "src-apply-portal"),
    k("contact-email", "contact", "No general enquiry email address is published on the pages checked.", "unknown", None),
    # ---- Admissions ----
    k("adm-open", "admission", "The admissions pages say admissions are open but publish no closing date. Fee and scholarship information is published for AY 2027-28 while the portal pages still carry a 2026 label.", "verified", "src-admissions-portal"),
    k("adm-routes", "admission", "Entrance requirements in the official eligibility table: MBA needs CAT/MAT/XAT/AUAT; BA LL.B and BBA LL.B need CLAT/AUAT; LL.M needs AUAT; M.Tech references GATE/AUAT. Other programmes list only qualifying-exam marks and subjects.", "verified", "src-eligibility"),
    k("adm-auat", "admission", "AUAT is Adamas University's own admission test (used for admission routes and AUAT 2027 scholarships). AUAT dates, fee and syllabus for the next intake are not published on the pages checked.", "official_no_detail", "src-scholarship-2027"),
    k("adm-application-fee", "admission", "The application fee amount is not stated on the application portal.", "unknown", "src-apply-portal"),
    k("adm-deadline", "admission", "No application closing date is published.", "unknown", "src-admissions-portal"),
    k("adm-booking-2027", "fees", "Advance booking for the 2027-28 cycle: Rs 60,000 in total (Rs 47,800 admission fee + Rs 12,200 towards the 1st-semester fee); balance due within 30 days of booking; scheme valid until 31 March 2027.", "verified", "src-scholarship-2027", "2027-28"),
    k("adm-wbjee", "admission", "B.Tech applicants with JEE Main 2027 or WBJEE 2027 ranks can qualify for rank-based scholarships under the 2027-28 policy.", "verified", "src-scholarship-2027", "2027-28"),
    k("adm-documents", "documents", "Documents usually needed: Class 10 and 12 mark sheets and pass certificates; graduation mark sheets/degree (for PG); entrance scorecard if applicable; photo ID; passport-size photographs; migration/transfer certificate; category or domicile certificate if claiming a benefit; gap affidavit if there is a study gap. The university's own document list for your programme must be confirmed with admissions.", "general_guidance", None),
    k("adm-gap", "admission", "The official eligibility table does not list a study gap as a disqualifying criterion. Eligibility depends on the qualifying exam, subjects and marks. Universities commonly ask for a gap affidavit.", "general_guidance", "src-eligibility"),
    k("adm-open-school", "admission", "For B.Pharm, non-formal or open-schooling 10+2 qualifications are not eligible. No such exclusion is stated for other programmes.", "verified", "src-eligibility"),
    k("adm-lateral", "admission", "Lateral entry is to the 2nd year of B.Tech only (never 1st year or beyond 2nd year): Diploma in Engineering in the relevant branch (after 10th, at least 3 years of institutional study) or a B.Sc with Mathematics, with 50% aggregate or CGPA 5.0; merit-based; up to 10% of sanctioned intake; bridge courses may be prescribed.", "verified", "src-lateral"),
    k("adm-migration", "admission", "Migration into an undergraduate programme needs 50% aggregate or CGPA 5.0, a parent programme with the same entry eligibility, and at least 75% syllabus overlap (gaps filled by bridge courses). Transferred credits cannot exceed 50% of the programme's credits. An Equivalence Committee chaired by the Dean Academics decides equivalence and credits and recommends cases to the Vice Chancellor, who may relax conditions on merit on the committee's recommendation.", "verified", "src-lateral"),
    k("adm-international", "admission", "The international application page only links to an applicant login; procedure, equivalence, documents, visa and fee details are on sub-pages not yet verified by Tara.", "official_no_detail", "src-home"),
    # ---- Fees / finance ----
    k("fee-basis", "fees", "Fees are the official '1st Sem Fees 2027' and 'Total Fees 2027' (whole programme). The page does not define whether the total includes one-time charges, and hostel is separate.", "verified", "src-fees-2027", "2027-28"),
    k("fee-international-lateral", "fees", "Separate International and Lateral fee pages exist for AY 2027-28; Tara has not yet ingested their figures.", "official_no_detail", "src-fees-hub", "2027-28"),
    k("fee-credit-card", "fees", "The West Bengal Student Credit Card Scheme is mentioned on the admissions page without further detail.", "official_no_detail", "src-admissions-portal"),
    k("fee-loans", "fees", "Education loans from banks are a common option; the university's partner banks are not listed.", "general_guidance", None),
    # ---- Hostel ----
    k("hostel-rooms", "hostel", "Hostel rooms are AC or non-AC, with single, double or triple occupancy. Separate hostels for boys and girls, each with a warden and support team. All hostels are Wi-Fi enabled and rooms are furnished with basic necessities.", "verified", "src-hostel"),
    k("hostel-food", "hostel", "The canteen serves breakfast, lunch, high tea and supper; the weekly menu is set by the Executive Chef with the Hostel Administrative Body. There is a CCD Express outlet on campus.", "verified", "src-hostel"),
    k("hostel-fee", "hostel", "Hostel and mess fees are not published by the university.", "unknown", "src-hostel"),
    # ---- Campus ----
    k("campus-life", "campus", "Student life and facilities listed on the official site: library, sports and fitness, cricket academy, art and culture, clubs, health facilities, student counselling centre, facilities for differently-abled students, an incubation centre, NSS, the AU Times magazine, and a virtual tour.", "verified", "src-home"),
    k("campus-safety", "campus", "Safety and welfare: a 24x7 Women Helpline (8479918015), an anti-ragging policy and committee, an Anti-Discrimination Cell for SC/ST students, a Student Grievances Redressal page, separate boys' and girls' hostels with wardens, and a student counselling centre.", "verified", "src-home"),
    k("campus-visit", "campus", "The website offers 'Visit Campus' and a virtual tour. To arrange an in-person visit, call 1800 419 7423 or the helpdesk 9073905727.", "verified", "src-home"),
    # ---- Transport ----
    k("transport", "transport", "Transport routes and bus fees are not published on the official site.", "unknown", None),
    # ---- Placement ----
    k("placement-records", "placement", "The university publishes batch-wise placement record PDFs from 2018-19 to 2023-24. The 2023-24 record lists 343 student-company entries; it does not show programmes, salary packages, the number of eligible students or a placement percentage. Frequent recruiters in that list include Narayana Group of Schools, Alkem Labs, Macleods Pharmaceuticals, Sri Chaitanya School and Lupin Diagnostics.", "verified", "src-placement-records"),
    k("placement-stats", "placement", "The Placement Statistics page shows its figures only as images, and the course-wise placement page says 'Coming Soon', so Tara has no verified placement percentage or salary figure.", "official_no_detail", "src-placement-stats"),
]

# --------------------------------------------------------------------------------------------
# Scholarship Policy AY 2027-28 (official PDF). Structured for deterministic calculation.
# --------------------------------------------------------------------------------------------
SCHOLARSHIP_POLICY: dict[str, Any] = {
    "title": "Adamas University Scholarship Policy AY 2027-28",
    "source_id": "src-scholarship-2027",
    "source_url": SOURCES["src-scholarship-2027"]["url"],
    "cycle": CURRENT_CYCLE,
    "applies_to": "Academic year 2027-28 (published 1 Dec 2026).",
    "common_rules": [
        "Percentages are of the 1st-semester fee unless stated otherwise.",
        "Only ONE scholarship per student: the highest-value one applies (or the student chooses).",
        "Not available to students with attendance shortfall, proven disciplinary charges, or a backlog in any paper; not for PhD.",
        "AUAT and Early Bird scholarships apply only if fees are paid by the fee deadline.",
        "Awards are first-come, first-served and subject to available funds; merit amounts may change at management's discretion.",
        "Void for sponsored categories S0-1, S0-2, S-1, S-2 and S-3.",
    ],
    "merit_ug": [(95, 50), (90, 25), (85, 20), (70, 10)],
    "merit_pg2": [(80, 50), (70, 25)],
    "merit_pg1": [(80, 15), (70, 10)],
    "auat_ug": [(85, 25), (80, 15)],
    "auat_pg1": [(85, 15), (80, 10)],
    "jee_main": [(50000, 50), (100000, 25), (150000, 15)],
    "wbjee": [(900, 50), (2000, 25), (5000, 15)],
    "cat": [(80, 50), (70, 25)],
    "mat_cmat_atma": [(95, 50), (90, 25)],
    "clat": [(90, 50), (70, 25)],
    "mba_fixed": {"merit": [(80, 40000, 30000), (70, 25000, 20000)], "auat": [(85, 40000, 30000), (80, 25000, 20000)]},  # (min, internal, external)
    "no_scholarship_programmes": ["mpharm-ceutics", "mpharm-cology"],
    "no_listed_scholarship_programmes": ["llm"],
    "early_bird": {"window": "December 2026 to 31 March 2027", "cap": 250, "standard": (7500, 7500), "reduced": (5000, 5000),
                   "reduced_for": ["bpharm", "dpharm", "pg_one_year"],
                   "exclusions": "Not applicable to Consultant, Teacher Consultant or College Dekho admissions."},
    "other": [
        {"name": "Merit-cum-Means (full/half free studentship)", "rule": "60%+ marks or CGPA 6.5+ and family income not exceeding Rs 3.0 lakh (the policy says 'per semester' — confirm). Full free up to 5% of seats per course, half free up to 10%."},
        {"name": "Ward of Adamas/RICE employee", "rule": "Up to 20% of fee, capped at Rs 25,000; first child (passes to the second child if the first already has a merit scholarship); employee with 5+ years of service."},
        {"name": "Sibling of a current student", "rule": "Up to 10% of semester fee, max Rs 5,000 per semester and Rs 40,000 for the programme; one sibling only; not for B.Pharm."},
        {"name": "Alumni of Adamas schools or university", "rule": "50% of 1st-semester fee for UG and two-year PG; 25% for one-year PG. Not for Consultant, Teacher Consultant or College Dekho admissions."},
        {"name": "Ward of defence / paramilitary personnel (in service or retired)", "rule": "Up to 10% of semester fee, capped at Rs 5,000 per semester."},
        {"name": "Outstanding sports achiever, or ward of a sports achiever", "rule": "100% of the 1st-semester fee including admission fee; continuation decided by the Sports Committee."},
        {"name": "Semester topper", "rule": "From the 2nd semester for SGPA 8.5+, by batch size. The policy gives conflicting amounts in its text and table, so the amount must be confirmed."},
    ],
}


STOPWORDS = {"the", "you", "your", "have", "has", "what", "which", "how", "does", "do", "is", "are", "there", "any", "can",
             "about", "for", "and", "with", "this", "that", "adamas", "university", "tell", "me", "please", "want", "know", "will", "get"}


KB_BY_ID: dict[str, dict[str, Any]] = {x["id"]: x for x in KNOWLEDGE}


def search_kb(category: str | None = None, query: str | None = None, min_share: float = 0.0) -> list[dict[str, Any]]:
    out = KNOWLEDGE
    if category:
        out = [x for x in out if x["category"] == category]
    if query:
        words = [w.strip("?.,!") for w in query.lower().split() if len(w) > 2 and w.strip("?.,!") not in STOPWORDS]
        scored = []
        for x in out:
            text = (x["information"] + " " + x["category"]).lower()
            s = sum(1 for w in words if w in text)
            if s and s >= min_share * len(words):
                scored.append((s, x))
        out = [x for _, x in sorted(scored, key=lambda t: -t[0])]
    return out
