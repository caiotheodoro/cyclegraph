"""The coverage simulation behind `docs/DECISIONS.md` D083, small enough to run in the suite.

`results/bootstrap_coverage.json` is the full run. These hold two things: that the reduced
simulation still shows what the decision rests on, and that the committed artifact says what
the decision entry says it says. Both are properties of simulated data, not of the corpus.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import measure_bootstrap_coverage as cov  # noqa: E402

ARTIFACT = ROOT / "results" / "bootstrap_coverage.json"


def _scenario(doc: dict[str, Any], name: str) -> dict[str, dict[str, float]]:
    arms: dict[str, dict[str, float]] = next(
        s["arms"] for s in doc["scenarios"] if s["scenario"] == name)
    return arms


def test_worker_resampling_undercovers_when_sites_differ_and_factory_resampling_does_not() -> None:
    """Reduced run, fixed seed: 200 replicates, B = 300. Monte Carlo error on a coverage near
    0.94 is about 0.017 here, which is why the bounds are wide."""
    arms = cov.run_scenario(1.0, 0.5, replicates=200, B=300)
    assert arms["worker_cluster"]["coverage"] < 0.70
    assert 0.90 <= arms["factory_only"]["coverage"] <= 0.99
    assert arms["factory_only"]["mean_width"] > 2 * arms["worker_cluster"]["mean_width"]


def test_the_simulation_is_seeded() -> None:
    a = cov.run_scenario(0.5, 0.5, replicates=20, B=100)
    b = cov.run_scenario(0.5, 0.5, replicates=20, B=100)
    assert a == b


def test_the_committed_artifact_is_post_hoc_and_carries_its_monte_carlo_error() -> None:
    doc = json.loads(ARTIFACT.read_text())
    assert doc["post_hoc"] is True and doc["decision"].endswith("D083")
    assert doc["nominal_level"] == 0.95
    assert doc["replicates"] >= 1000
    assert [s["scenario"] for s in doc["scenarios"]] == [s[0] for s in cov.SCENARIOS]
    for s in doc["scenarios"]:
        for arm in cov.ARMS:
            assert 0.0 < s["arms"][arm]["coverage_mc_se"] < 0.02


def test_the_committed_artifact_supports_what_the_decision_says() -> None:
    """D083's three statements, each read from the artifact rather than from the entry."""
    doc = json.loads(ARTIFACT.read_text())
    nominal = doc["nominal_level"]
    h4, none = _scenario(doc, "h4_true"), _scenario(doc, "no_factory_effect")
    # 1. The registered interval is calibrated when there is no site effect and far below
    #    nominal when there is one.
    assert abs(none["worker_cluster"]["coverage"] - nominal) < 0.03
    assert h4["worker_cluster"]["coverage"] < 0.60
    # 2. Resampling factories is within 0.03 of nominal in every scenario.
    for s in doc["scenarios"]:
        assert abs(s["arms"]["factory_only"]["coverage"] - nominal) < 0.03, s["scenario"]
    # 3. The two-stage resample over-covers and is wider when there is no site effect.
    assert none["two_stage"]["coverage"] > 0.98
    assert none["two_stage"]["mean_width"] > 1.25 * none["factory_only"]["mean_width"]
