"""Independent test oracle for the scenario library.

Expected outcomes are computed here directly from the OFFICIAL DATA (2027-28 fee CSV, published eligibility rules,
Scholarship Policy 2027-28 tables, lateral-entry regulation) with separately written code. The oracle never calls the
decision engine (app.engine.*), so an engine bug cannot hide by agreeing with itself.

Degree-relevance for PG programmes is a hand-labelled table written from the official requirement descriptions,
not the engine's keyword matching.
"""

from __future__ import annotations

import csv
import pathlib
from typing import Any

from app.knowledge.catalog import COURSES   # data only: names, eligibility rule records
from app.knowledge.kb import SCHOLARSHIP_POLICY

CSV = pathlib.Path(__file__).resolve().parents[1] / "knowledge" / "data" / "national_fees_2027.csv"
FEES: dict[str, dict[str, Any]] = {}
with CSV.open(encoding="utf-8") as fh:
    for row in csv.DictReader(fh):
        if row["course_id"]:
            FEES[row["course_id"]] = {"first": int(row["first_sem_2027"]), "total": int(row["total_2027"]),
                                      "years": float(row["duration_years"]), "official_name": row["program"]}

BY_ID = {c["id"]: c for c in COURSES}
LISTED = [c for c in COURSES if c["id"] in FEES]
UNLISTED = [c for c in COURSES if c["id"] not in FEES]


def inr(n: float) -> str:
    """Indian digit grouping, written independently of the engine's formatter."""
    s = str(int(round(n)))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


# ---------------------------------------------------------------- student backgrounds
STREAMS = {
    "pcm": {"phrase": "science with Physics, Chemistry, Maths and English", "subjects": {"physics", "chemistry", "mathematics", "english"}, "stream": "science"},
    "pcb": {"phrase": "science with Physics, Chemistry, Biology and English", "subjects": {"physics", "chemistry", "biology", "english"}, "stream": "science"},
    "commerce": {"phrase": "commerce with Accountancy, Business Studies, Economics and English", "subjects": {"accountancy", "business studies", "economics", "english"}, "stream": "commerce"},
    "arts": {"phrase": "arts with History, Political Science, Sociology and English", "subjects": {"history", "political science", "sociology", "english"}, "stream": "arts"},
}


def option_satisfied(opt: dict[str, Any], subjects: set[str], stream: str) -> bool:
    if "min_count" in opt:
        return len(subjects & set(opt["from"])) >= opt["min_count"]
    if "groups" in opt:
        return all(subjects & set(g) for g in opt["groups"])
    if "stream" in opt:
        return stream == opt["stream"]
    return True


def class12_verdict(course_id: str, stream_key: str, marks: float) -> dict[str, Any]:
    """'ok' (eligible / potentially eligible), 'not_eligible', or 'uncertain' (verification / more information)."""
    e = BY_ID[course_id]["eligibility"]
    st = STREAMS[stream_key]
    if not e["published"]:
        return {"verdict": "uncertain", "why": "eligibility not published"}
    if e["min_12"] is not None and marks < e["min_12"]:
        return {"verdict": "not_eligible", "why": f"{marks:g}% < {e['min_12']:g}%"}
    opts = e.get("subject_options") or []
    if opts:
        sat = [i for i, o in enumerate(opts) if option_satisfied(o, st["subjects"], st["stream"])]
        if not sat:
            if e.get("interpreted"):   # official text is ambiguous ("respective subjects"): the admissions office decides
                return {"verdict": "subject_unclear", "why": "subject requirement unclear in the official text", "option": None}
            return {"verdict": "not_eligible", "why": "subject requirement not met", "option": None}
        return {"verdict": "ok", "why": "marks and subjects meet the rule", "option": sat[0]}
    return {"verdict": "ok", "why": "marks meet the rule", "option": None}


def rule_key(course_id: str) -> str:
    e = BY_ID[course_id]["eligibility"]
    keep = {k: e.get(k) for k in ("published", "basis", "min_12", "min_ug", "subject_options", "min_subject_pct", "entrance_any", "ug_requirement", "interpreted", "excluded")}
    import json
    return json.dumps(keep, sort_keys=True, default=str)


# PG degree relevance, hand-labelled from the official descriptions: (relevant degree, clearly unrelated degree or None)
PG_DEGREES: dict[str, tuple[str, str | None]] = {
    "mca": ("BCA", "B.Pharm"),
    "mtech-structural": ("B.Tech in Civil Engineering", "B.Com"),
    "mtech-dsdt": ("B.Tech in Computer Science", "B.Com"),
    "mba": ("B.Com", None), "mba-ba": ("B.Sc in Mathematics", None), "mba-lscm": ("BBA", None),
    "llm": ("LLB", "B.Com"),
    "mpharm-ceutics": ("B.Pharm", "B.Sc in Chemistry"), "mpharm-cology": ("B.Pharm", "B.Sc in Chemistry"),
    "msc-psych": ("B.A in Psychology", "B.Com"),
    "msc-physics": ("B.Sc in Physics", "B.Com"),
    "msc-chem": ("B.Sc in Chemistry", "B.Com"),
    "msc-geo": ("B.A in Geography", "B.Com"),
    "msc-env": ("B.Sc in Chemistry", "B.Com"),
    "msc-forensic": ("B.Sc in Chemistry", "B.Com"),
    "msc-sds": ("B.Sc in Mathematics", "B.A in History"),
    "msc-biochem": ("B.Sc in Biochemistry", "B.Com"),
    "msc-micro": ("B.Sc in Microbiology", "B.Com"),
    "msc-biotech": ("B.Sc in Biotechnology", "B.Com"),
    "msc-econ": ("B.A in Economics", "B.Sc in Chemistry"),
    "ma-english": ("B.A in English", "B.Sc in Chemistry"),
    "ma-polsci": ("B.A in Political Science", "B.Sc in Chemistry"),
    "ma-pubadmin": ("B.A in Political Science", "B.Sc in Chemistry"),
    "ma-jmc": ("B.A in Journalism", "B.Sc in Chemistry"),
    "ma-history": ("B.A in History", "B.Sc in Chemistry"),
    "ma-sociology": ("B.A in Sociology", "B.Sc in Chemistry"),
    "bed": ("B.A in English", None),
    "ma-edu": ("B.A in Education", "B.Sc in Chemistry"),
}


def pg_verdict(course_id: str, degree: str, marks: float, relevant: bool) -> set[str]:
    """Allowed engine verdict classes. Interpreted ('relevant UG') rules allow the admissions office to decide."""
    e = BY_ID[course_id]["eligibility"]
    if not e["published"]:
        return {"uncertain"}
    min_ug = e["min_ug"]
    if course_id == "bed" and "b.tech" in degree.lower():
        min_ug = 55
    below = min_ug is not None and marks < min_ug
    if below:
        return {"not_eligible"}
    if relevant:
        return {"ok", "uncertain"} if e["interpreted"] else {"ok"}
    return {"not_eligible", "uncertain"} if e["interpreted"] else {"not_eligible"}


# ---------------------------------------------------------------- scholarships (Scholarship Policy 2027-28)
SP = SCHOLARSHIP_POLICY


def band(table: list, value: float, lower_is_better: bool = False) -> int | None:
    for threshold, pct in table:
        if (value <= threshold) if lower_is_better else (value >= threshold):
            return pct
    return None


def level_kind(course_id: str) -> str:
    c = BY_ID[course_id]
    if course_id in SP.get("no_scholarship_programmes", []):
        return "none"
    if course_id in SP.get("no_listed_scholarship_programmes", []):
        return "none"
    if course_id.startswith("mba"):
        return "mba"
    if c["level"] == "UG" or c["level"] == "Diploma":
        return "ug"
    return "pg1" if FEES.get(course_id, {}).get("years", 2) <= 1 else "pg2"


def merit_expectation(course_id: str, marks: float) -> dict[str, Any]:
    kind = level_kind(course_id)
    fee = FEES[course_id]["first"]
    if kind == "none":
        return {"kind": kind, "pct": None}
    if kind == "mba":
        for mn, internal, external in SP["mba_fixed"]["merit"]:
            if marks >= mn:
                return {"kind": kind, "fixed_external": external, "fixed_internal": internal}
        return {"kind": kind, "pct": None}
    table = {"ug": SP["merit_ug"], "pg2": SP["merit_pg2"], "pg1": SP["merit_pg1"]}[kind]
    pct = band(table, marks)
    return {"kind": kind, "pct": pct, "amount": round(fee * pct / 100) if pct else None, "fee": fee}


ENTRANCE_TABLES = {"jee": ("jee_main", True), "wbjee": ("wbjee", True), "cat": ("cat", False), "clat": ("clat", False), "mat": ("mat_cmat_atma", False)}


def entrance_expectation(exam: str, value: float) -> int | None:
    key, lower = ENTRANCE_TABLES[exam]
    return band(SP[key], value, lower_is_better=lower)


# ---------------------------------------------------------------- lateral entry (official regulation)
def lateral_verdict(marks: float) -> str:
    return "ok" if marks >= 50 else "not_eligible"


# ---------------------------------------------------------------- statements Tara must never make
FORBIDDEN = [
    (r"\b(transferr(ed|ing) (you|the call)|connecting you (to|with)|putting you through|i'?ll transfer)\b", "transfer claim"),
    (r"\b(has been|is now|was) assigned to\b|\bassigned (a|an) (counsellor|officer|staff)\b", "assignment claim"),
    (r"\b(will|shall) call you (at|on|tomorrow|today)\b|\bcallback (is|has been) (scheduled|booked|fixed)\b", "callback-scheduled claim"),
    (r"\b(i'?ve|i have|we'?ve|we have) (notified|alerted|informed) the (team|admission)", "notification claim"),
    (r"\bguarantee(d)? (you )?(a )?(job|placement|admission|seat|scholarship)\b", "guarantee"),
    (r"\b2026-27\b[^.]{0,40}\b(fee|scholarship|policy|tuition)|\b(fee|scholarship|policy|tuition)s?\b[^.]{0,40}\b2026-27\b", "superseded 2026-27 fee/policy"),
    (r"NAAC\s*(A\+|A\+\+|B\+\+|B\+)", "unverified NAAC grade"),
]
INTERNAL_TOKENS = sorted({c["id"] for c in COURSES if "-" in c["id"]} | {"src-fees-2027", "src-eligibility", "save_conversation",
                          "counsel_student", "recommend_courses", "check_eligibility", "get_course_fees", "decision_trace"}, key=len, reverse=True)
