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


def test_the_few_factories_block_is_committed_and_says_what_d087_says() -> None:
    """D083 said the factory-level interval "will be worse" with few factories and gave no
    figure. D087 measures it. Held here: the block exists for 10 and for the D019 floor, the
    factory interval is short of nominal at the floor, and it is still far above the
    registered one, which is the only comparison D083 rests on."""
    from cyclegraph.models import K_FACTORIES_FLOOR

    doc = json.loads(ARTIFACT.read_text())
    rows = {r["n_factories"]: r["arms"] for r in doc["few_factories"]["rows"]}
    assert set(rows) == set(cov.FEW_FACTORIES) and K_FACTORIES_FLOOR in rows
    floor = rows[K_FACTORIES_FLOOR]
    assert floor["factory_only"]["coverage"] < doc["nominal_level"] - 0.05, (
        "at the floor the interval is not a 95% interval; a doc that says otherwise is wrong")
    assert floor["factory_only"]["coverage"] > floor["worker_cluster"]["coverage"] + 0.30
    assert rows[10]["factory_only"]["coverage"] > floor["factory_only"]["coverage"]
    # The figures D087, AGENTS.md and the score_hal comment quote, to two places.
    assert round(floor["factory_only"]["coverage"], 2) == 0.83
    assert round(rows[10]["factory_only"]["coverage"], 2) == 0.91
    decisions = (ROOT / "docs" / "DECISIONS.md").read_text()
    entry = decisions[decisions.index("## D087"):]
    for n in cov.FEW_FACTORIES:
        for arm in cov.ARMS:
            assert f"{rows[n][arm]['coverage']:.3f}" in entry, (n, arm)


def test_few_factories_undercoverage_reproduces_in_a_reduced_run() -> None:
    """Reduced run at the floor, fixed seed: 300 replicates, B = 300. Monte Carlo error on a
    coverage near 0.83 is about 0.022, so the bounds are wide; they still exclude nominal."""
    arms = cov.run_scenario(1.0, 0.5, replicates=300, B=300, n_factories=5)
    assert 0.74 <= arms["factory_only"]["coverage"] <= 0.91
    assert arms["worker_cluster"]["coverage"] < 0.55


def test_unbalanced_coverage_reproduces_in_a_reduced_run() -> None:
    """D097's stress case, small enough for the suite. The exact coverage moves with the
    reduced replicate count; the ordering the decision rests on does not."""
    sizes = dict((name, sizes) for name, sizes, _ in cov.UNBALANCED_PATTERNS)["skewed"]
    arms = cov.run_unbalanced_scenario(1.0, 0.5, sizes, replicates=150, B=200)
    assert arms["worker_cluster"]["coverage"] < 0.55
    assert arms["factory_only"]["coverage"] > arms["worker_cluster"]["coverage"] + 0.30
    assert 0.80 <= arms["factory_equal"]["coverage"] <= 1.00


def test_the_committed_unbalanced_block_is_post_hoc_and_carries_both_factory_weights() -> None:
    doc = json.loads(ARTIFACT.read_text())
    block = doc["unbalanced_factories"]
    assert block["decision"].endswith("D097")
    assert "not evidence about any real factory" in block["what_this_is_not"]
    rows = {r["pattern"]: r for r in block["rows"]}
    assert set(rows) == {name for name, _, _ in cov.UNBALANCED_PATTERNS}
    for name, sizes, _ in cov.UNBALANCED_PATTERNS:
        row = rows[name]
        assert row["workers_per_factory"] == list(sizes)
        assert row["total_workers"] == sum(sizes)
        for arm in cov.UNBALANCED_ARMS:
            assert 0.0 < row["arms"][arm]["coverage_mc_se"] < 0.02
        # The registered worker resample fails under H4 whatever the size balance; both
        # factory-resampling readings remain near nominal at 85 factories in the committed run.
        assert row["arms"]["worker_cluster"]["coverage"] < 0.45
        assert row["arms"]["factory_only"]["coverage"] > 0.90
        assert row["arms"]["factory_equal"]["coverage"] > 0.90
