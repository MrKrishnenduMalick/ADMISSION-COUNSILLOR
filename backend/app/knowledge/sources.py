"""Source registry: every institutional fact in Tara points to one of these records.

Fields: id, title, url, publisher, cycle (admission cycle the source applies to), published_or_modified,
last_verified, status (current | superseded | partial | unreadable), notes.

Source hierarchy used by Tara (Part 8):
  1. the most recent official source for the relevant admission cycle,
  2. programme-specific over general,
  3. contradictions are recorded in CONFLICTS and surfaced to the student — never silently resolved.
"""

from __future__ import annotations

from typing import Any

LAST_VERIFIED = "2026-12-03"
CURRENT_CYCLE = "2027-28"

SOURCES: dict[str, dict[str, Any]] = {
    "src-fees-2027": {
        "title": "National Fees (columns '1st Sem Fees 2027' and 'Total Fees 2027')",
        "url": "https://adamasuniversity.ac.in/national-fees/",
        "cycle": "2027-28", "published_or_modified": "2026-12-02", "status": "current",
        "notes": "82 programme rows. 'Total Fees' is not defined on the page (whether one-time charges are included is not stated). Currency not printed; Indian rupees assumed by context.",
    },
    "src-fees-hub": {
        "title": "Fees Structure — Program Fees for AY 2027-28",
        "url": "https://adamasuniversity.ac.in/fees-structure/",
        "cycle": "2027-28", "published_or_modified": None, "status": "current",
        "notes": "Links National, International and Lateral fee pages. International and Lateral fees are not yet ingested.",
    },
    "src-eligibility": {
        "title": "Academic Program & Eligibility for Academic Session 2026-2027",
        "url": "https://adamasuniversity.ac.in/courses-and-eligibility/",
        "cycle": "2026-27", "published_or_modified": None, "status": "current",
        "notes": "Page title says 2026-2027 but the table header reads 'ELIGIBLITY CRITERIA 2025-26'. No 2027-28 eligibility table is published yet.",
    },
    "src-scholarship-2027": {
        "title": "Adamas University Scholarship Policy AY 2027-28 (PDF)",
        "url": "https://s3-ap-south-1.amazonaws.com/ricedigitals3bucket/AUPortalContent/2026/12/01125133/AU-Scholarship-Policy-AY-2027-28.pdf",
        "cycle": "2027-28", "published_or_modified": "2026-12-01", "status": "current",
        "notes": "Linked from https://adamasuniversity.ac.in/adamas-university-scholarship-policy-2027-28/. Contains internal inconsistencies (see CONFLICTS).",
    },
    "src-scholarship-2026": {
        "title": "Adamas University Scholarship Policy AY 2026-27 (PDF)",
        "url": "https://s3-ap-south-1.amazonaws.com/ricedigitals3bucket/AUPortalContent/2026/05/05161032/AU-Scholarship-Policy-AY-2026-27.pdf",
        "cycle": "2026-27", "published_or_modified": "2026-05-05", "status": "superseded",
        "notes": "Superseded for the 2027-28 cycle. Never quoted as current.",
    },
    "src-lateral": {
        "title": "Lateral Entry / Migration regulation",
        "url": "https://adamasuniversity.ac.in/lateral-entry-migration/",
        "cycle": "standing regulation", "published_or_modified": None, "status": "current", "notes": "",
    },
    "src-recognitions": {
        "title": "Recognitions and Approvals",
        "url": "https://adamasuniversity.ac.in/recognitions-and-approvals/",
        "cycle": "standing", "published_or_modified": None, "status": "current",
        "notes": "States 'Accreditation: NAAC A' without a validity period. PCI letters are linked up to AY 2024-25; current PCI validity not stated.",
    },
    "src-placement-records": {
        "title": "Student Placement Records (batch PDFs 2018-19 to 2023-24)",
        "url": "https://adamasuniversity.ac.in/student-placement-records/",
        "cycle": "historical batches", "published_or_modified": None, "status": "partial",
        "notes": "2023-24 PDF lists 343 name/company entries with no programme, package, denominator or percentage. Lists personal names — never read out.",
    },
    "src-placement-stats": {
        "title": "Placement Statistics & Top Recruiters",
        "url": "https://adamasuniversity.ac.in/placement-statistics/",
        "cycle": "unspecified", "published_or_modified": None, "status": "unreadable",
        "notes": "No figures in page text; statistics appear only inside images. Course-wise placements page says 'Coming Soon'.",
    },
    "src-hostel": {
        "title": "Hostel and Food",
        "url": "https://adamasuniversity.ac.in/hostel-and-food/",
        "cycle": "standing", "published_or_modified": None, "status": "current", "notes": "No hostel or mess fees published.",
    },
    "src-counselling": {
        "title": "Student Counselling Center (Centre for Psychotherapy and Counselling)",
        "url": "https://adamasuniversity.ac.in/student-counselling-center/",
        "cycle": "standing", "published_or_modified": None, "status": "current",
        "notes": "Centre set up in 2018 in the Medical Unit for enrolled students; lists the 24x7 women helpline 8479918015.",
    },
    "src-home": {
        "title": "Adamas University home page",
        "url": "https://adamasuniversity.ac.in/",
        "cycle": "standing", "published_or_modified": None, "status": "current", "notes": "",
    },
    "src-apply-portal": {
        "title": "Application portal (apply.adamasuniversity.ac.in)",
        "url": "https://apply.adamasuniversity.ac.in/",
        "cycle": "2026 (as labelled)", "published_or_modified": None, "status": "current",
        "notes": "Advertises 'Admission 2026'. Steps: register, verify OTP, fill form, pay application fee, submit. Fee amount, AUAT dates and deadlines not stated.",
    },
    "src-admissions-portal": {
        "title": "Admissions landing page (admissions.adamasuniversity.ac.in)",
        "url": "https://admissions.adamasuniversity.ac.in/",
        "cycle": "2026 (as labelled)", "published_or_modified": None, "status": "current",
        "notes": "Shows 'Admissions Open 2026'; scholarship percentage is blank ('Up to %').",
    },
}

# Known contradictions between official sources. Tara surfaces these instead of choosing silently.
CONFLICTS: list[dict[str, Any]] = [
    {"id": "cycle-label-mismatch", "topic": "admission_cycle",
     "summary": "Fee and scholarship pages are published for 2027-28, while the application portals still say 'Admission 2026' / 'Admissions Open 2026'.",
     "sources": ["src-fees-2027", "src-scholarship-2027", "src-apply-portal", "src-admissions-portal"],
     "tara_says": "The fees and scholarships I quote are the university's published 2027-28 figures. The application portal still shows a 2026 label, so please confirm the intake year with admissions when you apply."},
    {"id": "eligibility-year-label", "topic": "eligibility",
     "summary": "Eligibility page title says 2026-2027; its table header says 2025-26. No 2027-28 eligibility table is published.",
     "sources": ["src-eligibility"],
     "tara_says": "The eligibility rules I use are from the university's current published table; a 2027-28 version hasn't been published yet, so admissions should confirm them for your intake."},
    {"id": "wbjee-band-overlap", "topic": "scholarships",
     "summary": "2027-28 policy WBJEE bands overlap: 'up to 900', '899–2000', '1999–5000'.",
     "sources": ["src-scholarship-2027"],
     "tara_says": "The policy's WBJEE rank bands overlap at the boundaries, so for a rank near 900 or 2,000 the exact band needs confirmation from admissions."},
    {"id": "topper-amounts", "topic": "scholarships",
     "summary": "Semester-topper award amounts differ between the policy text (Rs 25,000/10,000/10,000) and its table (Rs 45,000/35,000/25,000).",
     "sources": ["src-scholarship-2027"],
     "tara_says": "The policy gives two different sets of semester-topper amounts, so I can't quote a figure — admissions can confirm."},
    {"id": "mcm-income-period", "topic": "scholarships",
     "summary": "Merit-cum-means income limit is written as Rs 3.0 lakh 'per semester'.",
     "sources": ["src-scholarship-2027"],
     "tara_says": "The merit-cum-means income limit is written as Rs 3 lakh 'per semester', which is unusual wording — please confirm with admissions whether that means annual family income."},
]


def source(sid: str) -> dict[str, Any]:
    s = SOURCES[sid]
    return {"id": sid, **s, "last_verified": LAST_VERIFIED}


def cite(sid: str) -> dict[str, str]:
    """Compact citation attached to tool results."""
    s = SOURCES[sid]
    return {"source_id": sid, "title": s["title"], "url": s["url"], "cycle": s["cycle"], "last_verified": LAST_VERIFIED}


def conflicts_for(topic: str) -> list[dict[str, Any]]:
    return [c for c in CONFLICTS if c["topic"] == topic]
