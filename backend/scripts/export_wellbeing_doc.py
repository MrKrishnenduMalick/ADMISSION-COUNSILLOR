"""Regenerate the code-derived sections of docs/WELLBEING.md (decision tree, knowledge items, resources) from the source,
so the document can't drift from what Tara actually does."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.engine.wellbeing import RISK, TREE  # noqa: E402
from app.knowledge.psychology import EVIDENCE_LABEL, KB, LAST_REVIEWED, RESOURCES  # noqa: E402

DOC = pathlib.Path(__file__).resolve().parents[2] / "docs" / "WELLBEING.md"
START, END = "<!-- generated:start -->", "<!-- generated:end -->"


def generated() -> str:
    out = ["## Decision tree (generated from `app/engine/wellbeing.py`)", "",
           "| Category | Risk | Information collected | Max questions | Response path | Complete when |", "|---|---|---|---|---|---|"]
    for tier, d in TREE.items():
        out.append(f"| {tier.replace('_', ' ')} | {RISK[tier]} | {', '.join(d['collect']) or 'nothing required'} | {d['max_questions']} | {d['path']} | {d['complete_when']} |")
    out += ["", f"## Knowledge items (generated from `app/knowledge/psychology.py`, last reviewed {LAST_REVIEWED})", "",
            "| Topic | Evidence level | References |", "|---|---|---|"]
    for k in KB:
        out.append(f"| {k['title']} | {k['evidence']} | {'; '.join(k['refs']) or '—'} |")
    out += ["", "Evidence labels Tara says aloud:", ""] + [f"- **{lvl}**: \"{txt}\"" for lvl, txt in EVIDENCE_LABEL.items()]
    out += ["", "## Help resources (verified 5 Dec 2026)", "", "| Resource | Number | What it is | Source |", "|---|---|---|---|"]
    for r in RESOURCES.values():
        out.append(f"| {r['name']} | {r.get('number', '—')}{' / ' + r['alt'] if r.get('alt') else ''} | {r['note']} | {r['source']} |")
    return "\n".join(out)


text = DOC.read_text(encoding="utf-8")
a, b = text.index(START) + len(START), text.index(END)
DOC.write_text(text[:a] + "\n" + generated() + "\n" + text[b:], encoding="utf-8")
print("updated", DOC)
