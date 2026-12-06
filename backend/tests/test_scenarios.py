import pytest

from tests.evaluate import run_scenario
from tests.scenarios import SCENARIOS


def test_at_least_100_scenarios():
    assert len(SCENARIOS) >= 100
    assert len({s["id"] for s in SCENARIOS}) == len(SCENARIOS)


@pytest.mark.parametrize("sc", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
def test_scenario(sc):
    r = run_scenario(sc)
    assert r["passed"], f"{sc['id']} failed checks {[k for k, v in r['checks'].items() if not v]}: {r['notes']} | reply: {r['reply_preview']}"


def test_human_assistance_only_when_expected():
    results = [run_scenario(s) for s in SCENARIOS]
    assert all(not r["assistance_offered"] or r["expected_assistance"] for r in results)   # no unnecessary offers
    assert all(r["assistance_offered"] or not r["expected_assistance"] for r in results)   # no missed offers
