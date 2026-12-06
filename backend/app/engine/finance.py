"""Fee and scholarship calculations. All arithmetic happens here, never in the language model.

Every result carries its source and admission cycle, so Tara never mixes 2026 and 2027 figures.
"""

from __future__ import annotations

from typing import Any

from app.knowledge.catalog import COURSE_BY_ID, COURSES
from app.knowledge.kb import SCHOLARSHIP_POLICY as SP
from app.knowledge.sources import cite, conflicts_for

FEE_CAVEAT = ("These are the university's official 2027 fee-schedule figures (AY 2027-28): the 1st-semester fee and the "
              "whole-programme total. Hostel is extra, and the page doesn't say whether one-time charges are included — "
              "confirm with admissions before paying.")


def inr(n: float | int | None) -> str:
    if n is None:
        return "not published"
    n = int(round(n))
    s = str(abs(n))
    if len(s) <= 3:
        return "Rs " + s
    last3, rest = s[-3:], s[:-3]
    parts = []
    while len(rest) > 2:
        parts.insert(0, rest[-2:])
        rest = rest[:-2]
    if rest:
        parts.insert(0, rest)
    return "Rs " + ",".join(parts) + "," + last3


def fee_details(course_id: str) -> dict[str, Any]:
    c = COURSE_BY_ID.get(course_id)
    if not c:
        return {"ok": False, "error": "Unknown course"}
    if not c["fee_total"]:
        return {"ok": True, "course": c["name"], "published": False, "evidence": [cite("src-fees-2027")],
                "message": f"{c['name']} isn't on the official 2027 fee schedule, so I don't have a verified fee — and its availability for 2027-28 needs confirming with admissions (1800 419 7423)."}
    per_year = c["fee_total"] / c["duration_years"]
    later_sem = (c["fee_total"] - c["fee_first_sem"]) / max(1, c["duration_years"] * 2 - 1)
    return {
        "ok": True, "published": True, "course": c["name"], "duration_years": c["duration_years"],
        "first_semester": c["fee_first_sem"], "total": c["fee_total"], "average_per_year": round(per_year),
        "average_later_semester": round(later_sem),
        "display": {"first_semester": inr(c["fee_first_sem"]), "total": inr(c["fee_total"]), "average_per_year": inr(per_year)},
        "working": f"{inr(c['fee_total'])} ÷ {c['duration_years']:g} years ≈ {inr(per_year)} per year on average",
        "caveat": FEE_CAVEAT, "cycle": c["fee_cycle"], "fee_label": c["fee_year_label"],
        "evidence": [cite("src-fees-2027")], "fact_type": "verified_institutional_fact",
    }


def _band(value: float, bands: list[tuple[float, int]], higher_is_better: bool = True) -> int | None:
    for threshold, pct in bands:
        if (higher_is_better and value >= threshold) or (not higher_is_better and value <= threshold):
            return pct
    return None


def _level_kind(c: dict[str, Any] | None, p: dict[str, Any]) -> str:
    """ug | pg2 | pg1 | mba | law_ug | llm | mpharm."""
    if c is None:
        return "pg2" if p.get("qualification") in ("graduate", "postgraduate") else "ug"
    cid = c["id"]
    if cid in SP["no_scholarship_programmes"]:
        return "mpharm"
    if cid in SP["no_listed_scholarship_programmes"]:
        return "llm"
    if cid.startswith("mba"):
        return "mba"
    if cid in ("ballb", "bballb"):
        return "law_ug"
    if c["level"] in ("PG", "PG Diploma"):
        return "pg1" if c["duration_years"] <= 1 else "pg2"
    return "ug"


def early_bird(course_id: str | None) -> dict[str, Any]:
    eb = SP["early_bird"]
    c = COURSE_BY_ID.get(course_id) if course_id else None
    reduced = bool(c and (c["id"] in ("bpharm", "dpharm") or (c["level"] in ("PG", "PG Diploma") and c["duration_years"] <= 1)))
    a, b = eb["reduced"] if reduced else eb["standard"]
    return {"name": "Early Bird 2027", "amount": a + b,
            "detail": f"{inr(a)} in the 1st semester and {inr(b)} in the 3rd (total {inr(a + b)}) for admissions taken {eb['window']}, "
                      f"capped at {eb['cap']} admissions and only if fees are paid by the fee deadline. {eb['exclusions']}"}


def scholarships_for(p: dict[str, Any], course_id: str | None) -> dict[str, Any]:
    c = COURSE_BY_ID.get(course_id) if course_id else None
    kind = _level_kind(c, p)
    first_sem = c["fee_first_sem"] if c else None
    base = {"course": c["name"] if c else None, "cycle": SP["cycle"], "applies_to": SP["applies_to"],
            "evidence": [cite("src-scholarship-2027")], "rules": SP["common_rules"][:4], "other_schemes": SP["other"],
            "guarantee": "Scholarships are awarded by the university under its policy, first-come and subject to funds; I can show what you appear to qualify for, but I can't guarantee an award."}
    if kind == "mpharm":
        return {**base, "options": [], "best": None, "needs": [], "message": "The 2027-28 scholarship policy states that M.Pharm has no scholarships."}
    options: list[dict[str, Any]] = []
    needs: list[str] = []
    marks = p.get("marks_ug") if kind in ("pg1", "pg2", "mba", "llm") else p.get("marks_12")
    ent = p.get("entrance") or {}

    def pct_option(name: str, pct: int, detail: str) -> dict[str, Any]:
        amt = round(first_sem * pct / 100) if first_sem else None
        return {"name": name, "percent": pct, "amount": amt,
                "detail": detail + (f" — {pct}% of the 1st-semester fee ≈ {inr(amt)}" if amt else f" — {pct}% of the 1st-semester fee")}

    if kind == "llm":
        base["message"] = "The 2027-28 policy lists no LL.M-specific scholarship (its CLAT scholarship is for LL.B). Early Bird may still apply."
    elif kind == "mba":
        internal = p.get("adamas_internal")
        col = 1 if internal else 2
        who = "Adamas graduates" if internal else "students from other universities"
        if marks is not None:
            for mn, i_amt, e_amt in SP["mba_fixed"]["merit"]:
                if marks >= mn:
                    amt = (i_amt, e_amt)[col - 1]
                    options.append({"name": "MBA merit scholarship (fixed amount)", "amount": amt,
                                    "detail": f"{marks:g}% in graduation (≥{mn}%): {inr(amt)} for {who}" + ("" if internal is not None else " (Adamas's own graduates get more — tell me if that's you)")})
                    break
        else:
            needs.append("your graduation percentage")
        if "auat_percent" in ent:
            for mn, i_amt, e_amt in SP["mba_fixed"]["auat"]:
                if ent["auat_percent"] >= mn:
                    amt = (i_amt, e_amt)[col - 1]
                    options.append({"name": "MBA AUAT scholarship (fixed amount)", "amount": amt, "detail": f"AUAT {ent['auat_percent']:g}% (≥{mn}%): {inr(amt)} for {who}"})
                    break
        if "cat_percentile" in ent and (pct := _band(ent["cat_percentile"], SP["cat"])):
            options.append(pct_option("CAT scholarship", pct, f"CAT {ent['cat_percentile']:g} percentile"))
        if "mat_percentile" in ent and (pct := _band(ent["mat_percentile"], SP["mat_cmat_atma"])):
            options.append(pct_option("MAT/CMAT/ATMA scholarship", pct, f"{ent['mat_percentile']:g} percentile"))
    else:
        bands = {"ug": SP["merit_ug"], "law_ug": SP["merit_ug"], "pg2": SP["merit_pg2"], "pg1": SP["merit_pg1"]}[kind]
        if marks is not None:
            if pct := _band(marks, bands):
                options.append(pct_option(f"Merit scholarship ({'UG' if kind in ('ug', 'law_ug') else 'PG'})", pct, f"{marks:g}% falls in the {pct}% band"))
        else:
            needs.append("your qualifying-exam percentage")
        if "auat_percent" in ent and kind in ("ug", "law_ug", "pg1"):
            if pct := _band(ent["auat_percent"], SP["auat_pg1"] if kind == "pg1" else SP["auat_ug"]):
                options.append(pct_option("AUAT 2027 scholarship", pct, f"AUAT {ent['auat_percent']:g}%"))
        if c and c["id"].startswith("btech"):
            if "jee_main_rank" in ent and (pct := _band(ent["jee_main_rank"], SP["jee_main"], higher_is_better=False)):
                options.append(pct_option("JEE Main 2027 rank scholarship", pct, f"All-India rank {ent['jee_main_rank']:,.0f}"))
            if "wbjee_rank" in ent and (pct := _band(ent["wbjee_rank"], SP["wbjee"], higher_is_better=False)):
                o = pct_option("WBJEE 2027 rank scholarship", pct, f"WBJEE rank {ent['wbjee_rank']:,.0f}")
                if any(abs(ent["wbjee_rank"] - b) <= 1 for b in (899, 900, 1999, 2000)):
                    o["detail"] += ". The policy's rank bands overlap at this boundary, so admissions must confirm the band"
                options.append(o)
        if kind == "law_ug" and "clat_score" in ent and (pct := _band(ent["clat_score"], SP["clat"])):
            options.append(pct_option("CLAT 2027 scholarship", pct, f"CLAT score {ent['clat_score']:g}"))

    def value(o: dict[str, Any]) -> float:
        return o.get("amount") or (o.get("percent", 0) * (first_sem or 1000) / 100)

    best = max(options, key=value) if options else None
    return {**base, "options": options, "best": best, "needs": needs, "early_bird": early_bird(course_id),
            "conflicts": [x["tara_says"] for x in conflicts_for("scholarships") if "WBJEE" in x["summary"] and any("WBJEE" in o["name"] for o in options)]}


def cheaper_alternatives(course_id: str, max_items: int = 3, profile: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Listed, related, cheaper programmes. With a profile, programmes the student is clearly not eligible for are excluded."""
    from app.engine.eligibility import check as eligibility_check
    c = COURSE_BY_ID.get(course_id)
    if not c or not c["fee_total"]:
        return []
    tags = set(c["interest_tags"])
    alts = []
    for o in COURSES:
        if o["id"] == course_id or o["level"] != c["level"] or not o["fee_total"] or o["offering_status"] != "listed_2027":
            continue
        overlap = len(tags & set(o["interest_tags"]))
        if overlap >= 2 and o["fee_total"] < c["fee_total"] * 0.9:
            if profile and eligibility_check(o["id"], profile).get("status") == "not_eligible":
                continue
            alts.append((overlap, -o["fee_total"], o))
    alts.sort(key=lambda x: (-x[0], x[1]))
    return [{"course_id": o["id"], "name": o["name"], "fee_total": o["fee_total"], "saving": c["fee_total"] - o["fee_total"],
             "display": f"{o['name']} — {inr(o['fee_total'])} total ({inr(c['fee_total'] - o['fee_total'])} less)"} for _, _, o in alts[:max_items]]
