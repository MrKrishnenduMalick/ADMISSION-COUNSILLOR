"""The generated scenario library: structure, determinism, and a deterministic sample executed on text AND voice.
The full run (every unique scenario, both channels, every parameter variant, mutation check) is
scripts/build_scenario_library.py; its results are in docs/SCENARIO_COVERAGE_REPORT.md."""

import logging

import pytest

from app.scenarios.generator import REQUIRED_FIELDS, build, validate
from app.scenarios.runner import run_case

logging.disable(logging.WARNING)
LIB = build()
SAMPLE = LIB["unique"][::25]   # 82 scenarios spread across every category


def test_every_generated_scenario_is_structurally_valid():
    assert LIB["invalid"] == []
    for d in LIB["unique"]:
        assert validate(d) == [], d["id"]
        assert all(f in d for f in REQUIRED_FIELDS)


def test_ids_are_deterministic_and_unique():
    again = build()
    assert [d["id"] for d in again["unique"]] == [d["id"] for d in LIB["unique"]]
    assert len({d["id"] for d in LIB["unique"]}) == len(LIB["unique"])


def test_every_category_is_sampled():
    assert {d["category"] for d in SAMPLE} >= {"JRNY", "ASSIST", "ELIG12", "ELIGPG"}


@pytest.mark.parametrize("channel", ["text", "voice"])
@pytest.mark.parametrize("d", SAMPLE, ids=lambda d: d["id"])
def test_sampled_scenario_passes(d, channel):
    tc = d["test_cases"][0]
    r = run_case(tc["turns"], tc["checks"], tc.get("setup"), channel=channel)
    assert r["passed"], f"{d['title']}: {r['failures'][:2]}"
