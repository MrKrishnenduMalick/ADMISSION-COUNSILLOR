"""Goal identification: turn vague intentions into a clear direction with the fewest questions (Parts 4-5).

A broad statement ("something in computers") triggers ONE clarifying question whose options materially
change the recommendation. A specific statement ("AI", "cyber security", "I want BBA") skips discovery.
"""

from __future__ import annotations

import re
from typing import Any

DOMAINS: dict[str, dict[str, Any]] = {
    "computing": {
        "broad": r"\b(computers?|computing|it field|it sector|technology|tech|software field|computer line)\b",
        "question": "Computers is a wide field. Which sounds most like you: building software and apps, AI and machine learning, working with data, cyber security, or using technology in business?",
        "options": {
            "software": (r"\b(apps?|software|coding|program\w*|develop\w*|web|build\w*)\b", ["software", "computing"]),
            "ai": (r"\b(ai|artificial intelligence|machine learning|ml|robot\w*)\b", ["ai", "data"]),
            "data": (r"\b(data|analytics?|statistics?)\b", ["data"]),
            "cybersecurity": (r"\b(cyber\w*|security|hacking)\b", ["security"]),
            "business_technology": (r"\b(business|management|product|sap|commerce)\b", ["business", "software"]),
            "research": (r"\b(research|phd|scientist)\b", ["research", "science", "ai"]),
            "entrepreneurship": (r"\b(startup|start-up|entrepreneur\w*|own (company|business))\b", ["business", "software"]),
        },
    },
    "business": {
        "broad": r"\b(business|management|commerce)\b",
        "question": "Business covers a lot. Is it marketing and sales, finance and accounting, analytics, supply chain, or starting your own business that interests you most?",
        "options": {
            "marketing": (r"\b(marketing|sales|advertis\w*|brand\w*)\b", ["business", "management"]),
            "finance": (r"\b(finance|accounting|accounts|banking|ca|tax\w*)\b", ["commerce", "finance"]),
            "analytics": (r"\b(analytics?|data)\b", ["business", "data"]),
            "logistics": (r"\b(supply chain|logistics|operations)\b", ["business", "logistics"]),
            "entrepreneurship": (r"\b(startup|entrepreneur\w*|own (company|business)|family business)\b", ["business", "management"]),
        },
    },
    "healthcare": {
        "broad": r"\b(medical|healthcare|health care|health|hospital|doctor)\b",
        "question": "Healthcare has many paths. Is it medicines and pharmacy, laboratory diagnostics, psychology and counselling, nutrition, eye care, or medical technology that interests you?",
        "options": {
            "pharmacy": (r"\b(pharma\w*|medicines?|drugs?)\b", ["pharmacy", "healthcare"]),
            "lab": (r"\b(lab\w*|diagnos\w*|pathology|tests?)\b", ["lab", "healthcare"]),
            "psychology": (r"\b(psycholog\w*|counsel\w*|mental)\b", ["psychology"]),
            "nutrition": (r"\b(nutrition|diet\w*|food)\b", ["nutrition"]),
            "optometry": (r"\b(eyes?|optometr\w*|vision)\b", ["healthcare"]),
            "medtech": (r"\b(device\w*|biomedical|equipment|engineering)\b", ["healthcare", "engineering"]),
        },
    },
    "science": {
        "broad": r"(?<!computer )\b(science|sciences)\b",
        "question": "Within science, are you drawn to lab research, maths and data, the environment, forensic investigation, or life sciences like biotechnology?",
        "options": {
            "research": (r"\b(research|lab\w*|physics|chemistry)\b", ["science", "research"]),
            "data": (r"\b(maths?|mathematics|data|statistics?)\b", ["maths", "data"]),
            "environment": (r"\b(environment\w*|climate|sustainab\w*|geography)\b", ["environment"]),
            "forensics": (r"\b(forensic\w*|crime|investigat\w*)\b", ["forensics"]),
            "life_science": (r"\b(bio\w*|genetics|microbes?|life science)\b", ["life science", "biotech"]),
        },
    },
    "creative": {
        "broad": r"\b(creative|design|media|arts)\b",
        "question": "On the creative side, is it animation and graphics, journalism and media, or writing and literature?",
        "options": {
            "animation": (r"\b(animation|graphics?|vfx|games?|draw\w*|design)\b", ["animation", "design", "creative"]),
            "journalism": (r"\b(journalis\w*|news|media|reporting|anchor\w*|film|video)\b", ["media", "journalism"]),
            "writing": (r"\b(writ\w*|literature|english|books)\b", ["literature", "writing"]),
        },
    },
}

NOT_OFFERED = [
    (r"\b(mbbs|become a doctor|be a doctor|medical college|bds|dentist)\b", "MBBS / BDS (becoming a doctor or dentist)",
     "Adamas's published programme list doesn't include MBBS or BDS. Close healthcare options it does list include B.Pharm, Medical Laboratory Science, Optometry, Nutrition & Dietetics, Biomedical Engineering and Psychology."),
    (r"\b(nursing|b\.?sc nursing|gnm)\b", "Nursing",
     "I don't see a nursing programme in Adamas's published programme list. Related options it lists include Medical Laboratory Science, Optometry and B.Pharm."),
    (r"\b(architecture|b\.?arch)\b", "Architecture (B.Arch)",
     "I don't see B.Arch in Adamas's published programme list. Related options include B.Tech Civil Engineering and B.Sc Geography/Geoinformatics."),
    (r"\b(hotel management|hospitality|bhm)\b", "Hotel management",
     "I don't see a hotel-management programme in Adamas's published programme list."),
    (r"\b(fashion design\w*|nift)\b", "Fashion design",
     "I don't see a fashion-design programme in Adamas's published list; the closest creative programme listed is B.Sc Graphics, Animation & Media Technology."),
    (r"\b(pilot|aviation|aeronautical)\b", "Aviation / aeronautical",
     "I don't see an aviation or aeronautical programme in Adamas's published list; the closest engineering options are Mechanical and Electrical Engineering."),
]


def detect_domain(text: str) -> str | None:
    for name, d in DOMAINS.items():
        if re.search(d["broad"], text):
            return name
    return None


def detect_focus(text: str, domain: str | None = None) -> tuple[str | None, list[str]]:
    for name, d in DOMAINS.items():
        if domain and name != domain:
            continue
        for opt, (pat, tags) in d["options"].items():
            if re.search(pat, text):
                return f"{name}:{opt}", tags
    return None, []


def needs_clarification(text: str, profile_interests: list[str], interest_focus: str | None, named_courses: list[str]) -> str | None:
    """Return the domain to clarify, or None when the intention is already specific enough."""
    if named_courses or interest_focus:
        return None
    dom = detect_domain(text)
    if not dom:
        return None
    focus, _ = detect_focus(text, dom)
    if focus:
        return None
    specific = {"ai", "data", "security", "cloud", "robotics", "pharmacy", "psychology", "nutrition", "law", "animation", "journalism",
                "forensics", "environment", "life science", "biotech", "finance", "marketing", "electronics", "electrical", "construction", "manufacturing"}
    if set(profile_interests) & specific:
        return None
    return dom


def not_offered(text: str) -> tuple[str, str] | None:
    for pat, label, msg in NOT_OFFERED:
        if re.search(pat, text):
            return label, msg
    return None
