"""Golden and boundary tests for the explicitly post hoc H4M/H5M machinery."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

from cyclegraph.estimation.designfix import (
    VarianceMomentEstimate,
    WeightedHalObservation,
    estimate_h4m_h5m,
    hal_missingness_bounds,
    hierarchical_deff,
)

ROOT = Path(__file__).resolve().parent.parent


def obs(factory: str, worker: str, hal: float | None, weight: float = 1.0) -> WeightedHalObservation:
    return WeightedHalObservation(
        factory_id=factory, worker_id=worker, hal=hal,
        missing_reason=None if hal is not None else "synthetic_nonresponse",
        design_weight=weight)


def clustered_rows() -> list[WeightedHalObservation]:
    out: list[WeightedHalObservation] = []
    for f, base in (("a", 2.0), ("b", 6.0)):
        for w in range(4):
            for c in range(2):
                out.append(obs(f, f"w{w}", base + w * 0.2 + c * 0.1))
    return out


def test_missing_hal_is_counted_and_the_estimand_is_responder_only() -> None:
    rows = clustered_rows() + [obs("a", "w9", None)]
    estimate = estimate_h4m_h5m(rows, policy="responder_only")
    assert estimate.missing_clips == 1
    assert estimate.moments.estimand == "valid_hal_responder_model_conditional"
    assert "release" not in estimate.moments.estimand


def test_every_valid_row_needs_a_finite_weight_and_hal_scale() -> None:
    try:
        obs("a", "w", 10.5)
    except ValueError as exc:
        assert "0--10" in str(exc)
    else:  # pragma: no cover - the test fails if no refusal happened
        raise AssertionError("out-of-scale HAL was accepted")


def test_zero_worker_denominator_is_infeasible_not_infinite_support() -> None:
    rows = clustered_rows()
    estimate = estimate_h4m_h5m(rows)
    if estimate.moments.sigma_worker == 0.0:
        assert not estimate.moments.evaluable_h4m
    assert estimate.moments.n_factories == 2
    assert estimate.moments.n_workers == 8


def test_untruncated_moment_design_effect_can_represent_independence() -> None:
    moments = VarianceMomentEstimate(
        sigma_factory=0.0, sigma_worker=0.0, sigma_residual=1.0,
        raw_sigma_factory=0.0, raw_sigma_worker=0.0, boundary=(),
        n_factories=2, n_workers=8, n_clips=16, estimand="truth")
    assert hierarchical_deff(clustered_rows(), moments) == 1.0


def test_positive_hierarchical_dependence_raises_the_design_effect() -> None:
    moments = VarianceMomentEstimate(
        sigma_factory=0.1, sigma_worker=0.1, sigma_residual=0.8,
        raw_sigma_factory=0.1, raw_sigma_worker=0.1, boundary=(),
        n_factories=2, n_workers=8, n_clips=16, estimand="truth")
    assert hierarchical_deff(clustered_rows(), moments) > 1.0


def test_missingness_bounds_bound_the_responder_mean_without_imputation() -> None:
    lo, hi = hal_missingness_bounds([2.0, 4.0], 2, "mean")
    assert lo == 1.5 and hi == 6.5


def test_the_simulation_script_writes_bounded_joint_operating_characteristics(tmp_path: Path) -> None:
    out = tmp_path / "estimator.json"
    proc = subprocess.run(
        [sys.executable, "scripts/validate_h4_h5_designfix.py", "--replicates", "2",
         "--bootstrap-b", "20", "--jobs", "2", "--out", str(out)],
        cwd=ROOT, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
    record = json.loads(out.read_text())
    assert record["bounded_not_acceptance"] is True
    assert record["registered_acceptance_replicates"] == 20_000
    assert record["provenance"]["corpus_exposure_values_read"] == 0
    assert record["scenarios"]
    assert all("joint_h4m_h5m_support_rate" in row for row in record["scenarios"])
    assert all("power" not in row or str(row.get("missingness")) for row in record["scenarios"])
    assert not any(math.isnan(float(row["joint_h4m_h5m_support_rate"])) for row in record["scenarios"])


def test_balanced_moment_estimator_matches_a_hand_computable_anova_case() -> None:
    """Four workers with two identical clips each: residual variance zero, worker variance two,
    and factory raw component 7.0 after the factory-mean noise correction."""
    rows = [
        obs("a", "w0", 0.0), obs("a", "w0", 0.0),
        obs("a", "w1", 2.0), obs("a", "w1", 2.0),
        obs("b", "w0", 4.0), obs("b", "w0", 4.0),
        obs("b", "w1", 6.0), obs("b", "w1", 6.0),
    ]
    estimate = estimate_h4m_h5m(rows)
    assert estimate.moments.sigma_residual == 0.0
    assert estimate.moments.raw_sigma_worker == 2.0
    assert estimate.moments.raw_sigma_factory == 7.0
    assert estimate.moments.ratio_h4m == 3.5


def test_the_committed_estimator_validation_is_bounded_and_does_not_claim_acceptance() -> None:
    record = json.loads((ROOT / "results" / "estimator_validation.json").read_text())
    assert record["status"] == "BOUNDED_VALIDATION"
    assert record["bounded_not_acceptance"] is True
    assert record["all_observed_floors_met"] is False
    assert record["h4m_h5m_main_draw_state"] == "INDETERMINATE_BY_DESIGN"
    assert record["provenance"]["corpus_exposure_values_read"] == 0
    assert record["provenance"]["paid_labels_or_apis_used"] == 0
    assert record["replicates_per_scenario"] == 50
    assert len(record["scenarios"]) == 14
    assert all("joint_h4m_h5m_support_rate_cp95" in row for row in record["scenarios"])
    assert all("acceptance_floor_applies" in row for row in record["scenarios"])
