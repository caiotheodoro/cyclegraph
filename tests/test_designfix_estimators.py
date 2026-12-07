"""Golden and boundary tests for the explicitly post hoc H4M/H5M machinery."""

from __future__ import annotations

import json
import math
import random
import subprocess
import sys
from collections.abc import Sequence

import pytest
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
    assert estimate.missingness_reason_counts == (("synthetic_nonresponse", 1),)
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


def test_independence_has_unit_constrained_covariance_contrast() -> None:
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
    assert all("joint_correct_decision_rate" in row for row in record["scenarios"])
    assert all("power" not in row or str(row.get("missingness")) for row in record["scenarios"])
    inverse_rows = [row for row in record["scenarios"] if row["missingness"] != "none"]
    assert inverse_rows
    assert all(row["missingness_model"]["specification_sha256"] for row in inverse_rows)
    assert all(row["missingness_model"]["weight_kind"] == "inverse_probability" for row in inverse_rows)
    assert not any(math.isnan(float(row["joint_correct_decision_rate"])) for row in record["scenarios"])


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
    assert record["status"] == "BOUNDED_VALIDATION_FAILED"
    assert record["bounded_not_acceptance"] is True
    assert record["all_observed_floors_met"] is False
    assert record["h4m_h5m_main_draw_state"] == "FAILED_BY_CLEAN_SCENARIO_UNDERCOVERAGE"
    assert record["provenance"]["corpus_exposure_values_read"] == 0
    assert record["provenance"]["paid_labels_or_apis_used"] == 0
    assert record["replicates_per_scenario"] == 50
    assert len(record["scenarios"]) == 14
    assert all("joint_correct_decision_rate_cp95" in row for row in record["scenarios"])
    assert all("acceptance_floor_applies" in row for row in record["scenarios"])
    assert record["schema"] == "cyclegraph.estimator_validation/v3"
    assert record["allocation_representativeness"]["uses_registered_arm_a_size"] is False
    h5_nulls = [row for row in record["scenarios"] if row["truth"] == "h5_null"]
    assert h5_nulls
    assert all(row["h4m_interval_coverage"] is None for row in h5_nulls)
    assert all(row["h4m_interval_coverage_state"] == "NOT_APPLICABLE_UNDEFINED_TRUTH"
               for row in h5_nulls)
    assert any(row["h4m_interval_coverage_state"] == "FAILED_UNDERCOVERAGE"
               or row["h5m_interval_coverage_state"] == "FAILED_UNDERCOVERAGE"
               for row in record["scenarios"] if row["missingness"] == "none")


def test_inverse_response_requires_one_frozen_missingness_model() -> None:
    rows = clustered_rows()
    try:
        estimate_h4m_h5m(rows, policy="inverse_response")
    except ValueError as exc:
        assert "frozen missingness-model" in str(exc)
    else:  # pragma: no cover - the test fails if arbitrary weights are accepted
        raise AssertionError("unattributed inverse-response weights were accepted")


def test_inverse_response_carries_frozen_provenance_and_weight_kind() -> None:
    from cyclegraph.estimation.designfix import frozen_missingness_model

    model = frozen_missingness_model(
        "synthetic-test-mcar", "v1",
        {"mechanism": "mcar", "missing_probability": 0.1},
        fit_provenance="test oracle law fixed before outcomes",
    )
    rows = [
        WeightedHalObservation(
            factory_id=o.factory_id, worker_id=o.worker_id, hal=o.hal,
            missing_reason=o.missing_reason, design_weight=o.design_weight,
            response_weight=1.0 / 0.9, missingness_model=model,
        )
        for o in clustered_rows()
    ]
    estimate = estimate_h4m_h5m(rows, policy="inverse_response")
    assert estimate.missingness_model == model
    assert estimate.missingness_model.weight_kind == "inverse_probability"

    underweighted = [
        WeightedHalObservation(
            factory_id=o.factory_id, worker_id=o.worker_id, hal=o.hal,
            missing_reason=o.missing_reason, design_weight=o.design_weight,
            response_weight=0.5, missingness_model=model,
        )
        for o in clustered_rows()
    ]
    try:
        estimate_h4m_h5m(underweighted, policy="inverse_response")
    except ValueError as exc:
        assert "cannot be below one" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("a frequency-like response weight was accepted as inverse probability")


def test_h5m_uses_the_same_constrained_components_in_both_covariance_matrices() -> None:
    """A negative raw moment is a boundary diagnostic, not a numerator-only covariance parameter."""
    moments = VarianceMomentEstimate(
        sigma_factory=0.0, sigma_worker=0.0, sigma_residual=1.0,
        raw_sigma_factory=-2.0, raw_sigma_worker=-1.0,
        boundary=("factory_component_truncated_at_zero", "worker_component_truncated_at_zero"),
        n_factories=2, n_workers=8, n_clips=16, estimand="truth")
    assert hierarchical_deff(clustered_rows(), moments) == 1.0


def test_bootstrap_inevaluable_replicates_are_counted_and_intervals_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    import cyclegraph.estimation.designfix as designfix

    rows = clustered_rows()

    def one_clip_per_worker(
        template: Sequence[WeightedHalObservation], moments: VarianceMomentEstimate,
        rng: random.Random,
    ) -> list[WeightedHalObservation]:
        del moments, rng
        seen = set()
        out = []
        for row in template:
            key = (row.factory_id, row.worker_id)
            if key not in seen:
                seen.add(key)
                out.append(row)
        return out

    monkeypatch.setattr(designfix, "_parametric_rows", one_clip_per_worker)
    uncertain = designfix.parametric_bootstrap_h4m_h5m(rows, b=25, seed=1)
    assert uncertain.failed_replicates == 25
    assert uncertain.replicate_accounting.inevaluable_replicates == 25
    assert uncertain.replicate_accounting.h4m_zero_or_absent_denominator_replicates == 25
    assert uncertain.h4m_interval is None
    assert uncertain.h5m_interval is None
    assert uncertain.h4m_status == "INDETERMINATE_UNCERTAINTY_UNAVAILABLE"
    assert uncertain.h5m_status == "INDETERMINATE_UNCERTAINTY_UNAVAILABLE"


def test_bootstrap_nonfinite_replicates_dominate_and_are_never_filtered(monkeypatch: pytest.MonkeyPatch) -> None:
    import dataclasses
    import cyclegraph.estimation.designfix as designfix

    rows = clustered_rows()
    original = designfix.estimate_h4m_h5m
    point = original(rows)
    bad_moments = dataclasses.replace(point.moments, sigma_worker=0.0)
    bad_point = dataclasses.replace(point, moments=bad_moments, deff_h5m=math.nan)
    calls = 0

    def fake_estimate(
        observations: Sequence[WeightedHalObservation], *,
        policy: designfix.MissingnessPolicy = "responder_only",
    ) -> designfix.H4MH5MEstimate:
        nonlocal calls
        calls += 1
        return original(observations, policy=policy) if calls == 1 else bad_point

    monkeypatch.setattr(designfix, "estimate_h4m_h5m", fake_estimate)
    uncertain = designfix.parametric_bootstrap_h4m_h5m(rows, b=25, seed=1)
    accounting = uncertain.replicate_accounting
    assert accounting.h4m_nan_replicates + accounting.h4m_infinite_replicates == 25
    assert accounting.h4m_zero_or_absent_denominator_replicates == 25
    assert accounting.h5m_nan_replicates == 25
    assert uncertain.h4m_interval is None
    assert uncertain.h5m_interval is None


def test_cluster_bootstrap_relabels_duplicate_factories_as_distinct_clusters(monkeypatch: pytest.MonkeyPatch) -> None:
    import cyclegraph.estimation.designfix as designfix

    rows = clustered_rows()
    original = designfix.estimate_h4m_h5m
    seen_factory_ids: list[tuple[str, ...]] = []
    calls = 0

    def spy_estimate(
        observations: Sequence[WeightedHalObservation], *,
        policy: designfix.MissingnessPolicy = "responder_only",
    ) -> designfix.H4MH5MEstimate:
        nonlocal calls
        calls += 1
        if calls > 1:
            seen_factory_ids.append(tuple(sorted({o.factory_id for o in observations})))
        return original(observations, policy=policy)

    monkeypatch.setattr(designfix, "estimate_h4m_h5m", spy_estimate)
    designfix.bootstrap_h4m_h5m(rows, b=5, seed=777)
    assert seen_factory_ids
    assert all(len(ids) == 2 for ids in seen_factory_ids)
    assert all(ids == ("bootstrap-cluster-0", "bootstrap-cluster-1") for ids in seen_factory_ids)
