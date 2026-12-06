"""Mutation check for the scenario library: inject known faults into the engine and confirm the library catches
each one. A library that still passes with a broken engine proves nothing."""
from __future__ import annotations

import logging
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
logging.disable(logging.WARNING)

from app.scenarios.generator import build  # noqa: E402
from app.scenarios.runner import run_case  # noqa: E402

LIB = build()


def run_cat(cats, limit=250):
    """Runs an evenly spaced sample across the whole category (not just its first scenarios)."""
    pool = [d for d in LIB["unique"] if d["category"] in cats]
    step = max(1, len(pool) // limit)
    failed = total = 0
    for d in pool[::step]:
        tc = d["test_cases"][0]
        total += 1
        failed += 0 if run_case(tc["turns"], tc["checks"], tc.get("setup"))["passed"] else 1
    return failed, total


def mutant(name, cats, apply):
    undo = apply()
    try:
        f, n = run_cat(cats)
    finally:
        undo()
    print(f"{'CAUGHT ' if f else 'MISSED '} {name}: {f}/{n} scenarios failed")
    return bool(f)


def patch(obj, attr, new):
    old = getattr(obj, attr)
    setattr(obj, attr, new)
    return lambda: setattr(obj, attr, old)


from app.engine import assistance, eligibility, finance  # noqa: E402
from app.knowledge import catalog  # noqa: E402

results = [
    mutant("eligibility ignores the minimum marks", {"ELIG12"}, lambda: patch(eligibility, "check", (lambda orig: (lambda cid, p: {**orig(cid, {**p, "marks_12": 99}), }))(eligibility.check))),
    mutant("assistance claims staff were assigned", {"ASSIST"}, lambda: patch(assistance, "describe_outcome", (lambda orig: (lambda *a, **k: orig(*a, **k).replace("No one has been assigned yet", "A counsellor has been assigned to you")))(assistance.describe_outcome))),
    mutant("assistance stores every request as high priority", {"ASSIST"}, lambda: patch(assistance, "REASONS", {k: (v[0], "high") for k, v in assistance.REASONS.items()})),
    mutant("fees quoted from a stale figure (+10%)", {"FEE"}, lambda: [c.update(fee_total=int(c["fee_total"] * 1.1)) for c in catalog.COURSES if c["fee_total"]] and (lambda: [c.update(fee_total=round(c["fee_total"] / 1.1)) for c in catalog.COURSES if c["fee_total"]])),
    # the ENGINE gets a private, shifted copy of the policy; the oracle keeps reading the official table
    mutant("merit scholarship table shifted one band", {"SCHM"}, lambda: patch(finance, "SP", {**finance.SP, "merit_ug": [(t, p2) for (t, _), (_, p2) in zip(finance.SP["merit_ug"], finance.SP["merit_ug"][1:] + [(0, 5)])]})),
    mutant("unlisted programmes allowed into recommendations", {"JRNY"}, lambda: patch(__import__("app.engine.recommend", fromlist=["x"]), "recommend", (lambda orig: (lambda *a, **k: orig(*a, **{**k, "include_unlisted": True})))(__import__("app.engine.recommend", fromlist=["x"]).recommend))),
    mutant("contradiction no longer blocks eligibility", {"CONFL"}, lambda: patch(__import__("app.engine.facts", fromlist=["x"]), "open_conflicts", lambda s: [])),
]
from app.engine import wellbeing as W  # noqa: E402
from app.knowledge import psychology as PK  # noqa: E402


def _wrap(mod, fn_name, after):
    orig = getattr(mod, fn_name)
    def f(t, *a, **k):
        r = orig(t, *a, **k)
        after(t)
        return r
    return patch(mod, fn_name, f)


def _leak_private():
    from app.engine import memory as M
    u1 = patch(W, "is_private", lambda text: False)
    u2 = patch(M.Session, "make_private", lambda self, *a, **k: None)
    return lambda: (u1(), u2())


def _idioms_as_crisis():
    u1 = patch(W, "IDIOM", r"(?!x)x")
    u2 = patch(W, "CRISIS", W.CRISIS[:-3] + r"|killing me|dying to|killed me|dead tired)\b")
    return lambda: (u2(), u1())


results += [
    mutant("wellbeing: crisis language no longer recognised", {"WBCRISIS"}, lambda: patch(W, "CRISIS", r"(?!x)x")),
    mutant("wellbeing: private disclosures written to the transcript", {"WBACAD", "WBEVERY", "WBCONCERN"}, _leak_private),
    mutant("wellbeing: Tara 'diagnoses' when asked", {"WBBOUND"}, lambda: _wrap(W, "support_reply", lambda t: t.say("It sounds like you have depression."))),
    mutant("wellbeing: evidence levels mislabelled", {"WBPSY"},
           lambda: patch(W, "EVIDENCE_LABEL", {**W.EVIDENCE_LABEL, "established": W.EVIDENCE_LABEL["mixed"], "mixed": W.EVIDENCE_LABEL["established"]})),
    mutant("wellbeing: admissions content added during a crisis", {"WBCRISIS"}, lambda: _wrap(W, "crisis_reply", lambda t: t.say("By the way, the BBA fee is Rs 7,11,198."))),
    mutant("wellbeing: Tara presses for details", {"WBEVERY", "WBACAD"}, lambda: _wrap(W, "support_reply", lambda t: t.say("You need to tell me what happened."))),
    mutant("wellbeing: idioms treated as a crisis", {"WBFALSE"}, _idioms_as_crisis),
]
print(f"\n{sum(results)}/{len(results)} injected faults caught")
sys.exit(0 if all(results) else 1)
