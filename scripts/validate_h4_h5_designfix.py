#!/usr/bin/env python3
"""Synthetic operating-characteristic validation for post hoc H4M/H5M.

No corpus exposure value can enter here: the finite populations are generated in this script,
the allocation and within-worker draw are repeated, and the estimators are evaluated against
known variance components. The default validation is an imbalanced synthetic microdraw. It is
large enough to exercise positive inclusion, unequal capacities and largest-remainder
allocation, but it is not Arm A's registered 40,000-clip draw and is not represented as a
power measurement of Arm A. A small run is a bounded validation artifact, not the
20,000-replicate acceptance floor; the artifact says which one it is.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import math
import multiprocessing as mp
import platform
import random
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

from scipy.stats import beta

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from cyclegraph.corpus.manifest import MetadataRow
from cyclegraph.corpus.probability import ProbabilityDrawRecord, sample_arm_a
from cyclegraph.estimation.designfix import (
    H5M_FLOOR,
    MissingnessModelRef,
    UncertainH4MH5M,
    VarianceMomentEstimate,
    WeightedHalObservation,
    frozen_missingness_model,
    hierarchical_deff,
    parametric_bootstrap_h4m_h5m,
)

TruthKind = Literal["h4_alternative", "h4_null", "h5_alternative", "h5_null"]
COVERAGE_NOMINAL = 0.95
COVERAGE_TOLERANCE = 0.02


@dataclass(frozen=True)
class Scenario:
    name: str
    factories: int
    workers_per_factory: int
    clips_per_worker: int
    truth: TruthKind
    missing_rate: float
    missingness: Literal["none", "mcar", "outcome_dependent"]


@dataclass(frozen=True)
class ReplicateResult:
    h4_status: str
    h5_status: str
    h4_covered: bool | None
    h5_covered: bool | None
    failed_replicates: int
    h4m_nan_replicates: int
    h4m_infinite_replicates: int
    h4m_zero_denominator_replicates: int
    h5m_nan_replicates: int
    h5m_infinite_replicates: int
    h5m_nonpositive_replicates: int
    missing_clips: int
    observed_clips: int
    missingness_reason_counts: tuple[tuple[str, int], ...]


def fixed_components_for(truth: TruthKind) -> tuple[float, float, float]:
    """Known fixed variance components, except the exactly solved H5 alternative."""
    if truth == "h4_alternative":
        return (0.40, 0.20, 0.40)   # ratio 2.0
    if truth == "h4_null":
        return (0.30, 0.30, 0.40)   # ratio 1.0, with positive dependence
    if truth == "h5_null":
        return (0.0, 0.0, 1.0)      # exact independence: deff 1.0
    raise ValueError("the H5 alternative is solved from the actual allocation weights")


def clips_for_worker(base_clips: int, factory_index: int, worker_index: int) -> int:
    """A fixed imbalanced frame-depth profile, varied independently of outcomes.

    The multipliers deliberately include capped low-capacity workers and much larger workers.
    They are not a corpus quantile claim; they are a synthetic stress shape that exercises
    unequal inclusion weights and largest-remainder allocation, unlike the earlier balanced
    two-clips-per-worker microdraw.
    """
    multipliers = (0.2, 0.5, 1.0, 2.0, 3.0)
    return max(2, int(round(base_clips * multipliers[(factory_index + worker_index) % 5])))


def generate_frame(scenario: Scenario) -> list[MetadataRow]:
    rows: list[MetadataRow] = []
    for f in range(scenario.factories):
        for w in range(scenario.workers_per_factory):
            fid, wid = f"sf{f}", f"sw{w}"
            for c in range(clips_for_worker(scenario.clips_per_worker, f, w)):
                rows.append(MetadataRow(
                    factory_id=fid, worker_id=wid, clip_index=c, shard="synthetic.tar",
                    byte_start=1, byte_end=2, duration_s=90.0, fps=30.0,
                    width=1920, height=1080, codec="h265"))
    return rows


def base_allocation_total(rows: list[MetadataRow]) -> int:
    workers = {(r.factory_id, r.worker_id) for r in rows}
    # The generator never emits a one-clip worker, so the positive base allocation is two.
    return 2 * len(workers)


def microdraw_target(rows: list[MetadataRow], residual_fraction: float) -> int:
    """Base allocation plus a fixed fraction of residual capacity.

    This intentionally exercises variable positive inclusion probabilities while remaining a
    microdraw. It is not the 40,000-clip Arm A size and cannot certify Arm A power.
    """
    base = base_allocation_total(rows)
    residual = len(rows) - base
    if residual <= 0:
        return base
    return base + max(1, int(round(residual_fraction * residual)))


def solved_h5_alternative_components(draw: tuple[ProbabilityDrawRecord, ...]) -> tuple[float, float, float]:
    """Choose equal factory/worker components so the actual draw's true deff is exactly 1.5.

    With total variance one and `sigma_F^2 = sigma_W^2 = x`, the constrained covariance
    contrast is `1 + x((S_W/S_2 - 1) + (S_F/S_2 - 1))`, where `S_2 = sum w_ic^2`, `S_W` is
    the sum of squared worker weight totals and `S_F` the same for factories. Solving that
    equation avoids calling a scenario a 1.5-deff alternative when the allocation shape makes
    it something else.
    """
    total = sum(r.design_weight for r in draw)
    weights = [r.design_weight / total for r in draw]
    sum_w2 = sum(w * w for w in weights)
    by_worker: dict[tuple[str, str], float] = {}
    by_factory: dict[str, float] = {}
    for rec, weight in zip(draw, weights, strict=True):
        key = (rec.row.factory_id, rec.row.worker_id)
        by_worker[key] = by_worker.get(key, 0.0) + weight
        by_factory[rec.row.factory_id] = by_factory.get(rec.row.factory_id, 0.0) + weight
    worker_term = sum(v * v for v in by_worker.values()) / sum_w2 - 1.0
    factory_term = sum(v * v for v in by_factory.values()) / sum_w2 - 1.0
    denominator = worker_term + factory_term
    if denominator <= 0.0:
        raise ValueError("the allocation has no positive hierarchical dependence contrast")
    x = 0.5 / denominator
    if not 0.0 < x < 0.5:
        raise ValueError("no valid variance components give true deff 1.5 on this allocation")
    return (x, x, 1.0 - 2.0 * x)


def generate_values(
    rows: list[MetadataRow], components: tuple[float, float, float], seed: int,
) -> dict[tuple[str, str, int], float]:
    rng = random.Random(seed)
    sf, sw, se = components
    factory_effects: dict[str, float] = {}
    worker_effects: dict[tuple[str, str], float] = {}
    for factory in sorted({r.factory_id for r in rows}):
        factory_effects[factory] = rng.gauss(0.0, math.sqrt(sf))
        for worker in sorted({r.worker_id for r in rows if r.factory_id == factory}):
            worker_effects[(factory, worker)] = rng.gauss(0.0, math.sqrt(sw))
    values: dict[tuple[str, str, int], float] = {}
    for row in rows:
        values[(row.factory_id, row.worker_id, row.clip_index)] = (
            4.0 + factory_effects[row.factory_id]
            + worker_effects[(row.factory_id, row.worker_id)]
            + rng.gauss(0.0, math.sqrt(se))
        )
    return values


def missingness_reference(scenario: Scenario) -> MissingnessModelRef | None:
    """Frozen oracle provenance for synthetic inverse-probability response weights."""
    if scenario.missingness == "none":
        return None
    if scenario.missingness == "mcar":
        specification: dict[str, object] = {
            "mechanism": "mcar_bernoulli",
            "clip_independent": True,
            "missing_probability": scenario.missing_rate,
            "response_weight": "1/(1-missing_probability)",
            "fitted_from_outcomes": False,
        }
        model_id = "synthetic-mcar-oracle"
    else:
        specification = {
            "mechanism": "outcome_dependent_oracle",
            "clip_independent_given_outcome": True,
            "missing_probability": "min(0.60,max(0.02,0.05+0.08*true_hal))",
            "response_weight": "inverse conditional response probability",
            "fitted_from_outcomes": False,
            "acceptance_use": False,
        }
        model_id = "synthetic-outcome-dependent-oracle"
    return frozen_missingness_model(
        model_id,
        "v1",
        specification,
        fit_provenance=(
            "oracle generative missingness law fixed in scripts/validate_h4_h5_designfix.py "
            "before simulation outcomes; not fit to corpus or observed labels"
        ),
    )


def measured_sample(
    scenario: Scenario,
    draw: tuple[ProbabilityDrawRecord, ...],
    values: dict[tuple[str, str, int], float],
    seed: int,
) -> list[WeightedHalObservation]:
    """Measure the repeated synthetic allocation/draw, including measurement nonresponse."""
    rng = random.Random(seed + 991)
    model = missingness_reference(scenario)
    out: list[WeightedHalObservation] = []
    for rec in draw:
        row = rec.row
        truth = values[(row.factory_id, row.worker_id, row.clip_index)]
        # Keep the synthetic outcome on the HAL scale. Truncation is part of the generated
        # population, not missingness repair.
        truth = min(10.0, max(0.0, truth))
        missing = False
        response_weight = 1.0
        if scenario.missingness == "mcar":
            missing = rng.random() < scenario.missing_rate
            response_weight = 1.0 / (1.0 - scenario.missing_rate)
        elif scenario.missingness == "outcome_dependent":
            # High-exertion clips are harder to measure. This is deliberately outcome-dependent:
            # responder-only output is then a narrow responder estimand, never release-wide.
            p_missing = min(0.60, max(0.02, 0.05 + 0.08 * truth))
            missing = rng.random() < p_missing
            response_weight = 1.0 / (1.0 - p_missing)
        out.append(WeightedHalObservation(
            factory_id=row.factory_id,
            worker_id=row.worker_id,
            hal=None if missing else truth,
            missing_reason="synthetic_nonresponse" if missing else None,
            design_weight=rec.design_weight,
            response_weight=response_weight,
            missingness_model=model,
        ))
    return out


def theoretical_deff(
    components: tuple[float, float, float], observations: list[WeightedHalObservation],
) -> float:
    sf, sw, se = components
    moments = VarianceMomentEstimate(
        sigma_factory=max(0.0, sf), sigma_worker=max(0.0, sw), sigma_residual=se,
        raw_sigma_factory=sf, raw_sigma_worker=sw, boundary=(),
        n_factories=len({o.factory_id for o in observations}),
        n_workers=len({(o.factory_id, o.worker_id) for o in observations}),
        n_clips=len(observations), estimand="truth")
    return hierarchical_deff(observations, moments)


def empty_replicate_result(
    bootstrap_b: int,
    h4_cov: bool | None,
    h5_cov: bool | None,
    missing_clips: int,
    observed_clips: int,
    missingness_reason_counts: tuple[tuple[str, int], ...],
) -> ReplicateResult:
    return ReplicateResult(
        "INFEASIBLE", "INFEASIBLE", h4_cov, h5_cov, bootstrap_b,
        0, 0, 0, 0, 0, 0, missing_clips, observed_clips, missingness_reason_counts,
    )


def one_replicate(task: tuple[Scenario, int, int, int, float]) -> ReplicateResult:
    scenario, seed, bootstrap_b, bootstrap_seed, residual_fraction = task
    rows = generate_frame(scenario)
    target = microdraw_target(rows, residual_fraction)
    _allocation, draw = sample_arm_a(rows, total_clips=target, seed=seed)
    components = (
        solved_h5_alternative_components(draw) if scenario.truth == "h5_alternative"
        else fixed_components_for(scenario.truth)
    )
    values = generate_values(rows, components, seed)
    observations = measured_sample(scenario, draw, values, seed + 17)
    valid = [o for o in observations if o.hal is not None]
    reason_counts: dict[str, int] = {}
    for obs in observations:
        if obs.hal is None:
            reason = obs.missing_reason or "unknown"
            reason_counts[reason] = reason_counts.get(reason, 0) + 1
    reason_count_tuple = tuple(sorted(reason_counts.items()))
    true_sf, true_sw, _true_se = components
    true_ratio = math.nan if true_sw == 0.0 else true_sf / true_sw
    true_deff = theoretical_deff(components, valid) if valid else math.nan
    h4_cov_if_infeasible: bool | None = False if math.isfinite(true_ratio) else None
    h5_cov_if_infeasible: bool | None = False if math.isfinite(true_deff) else None
    try:
        est: UncertainH4MH5M = parametric_bootstrap_h4m_h5m(
            observations,
            policy="inverse_response" if scenario.missingness != "none" else "responder_only",
            b=bootstrap_b,
            seed=bootstrap_seed,
        )
    except ValueError:
        return empty_replicate_result(
            bootstrap_b, h4_cov_if_infeasible, h5_cov_if_infeasible,
            len(observations) - len(valid), len(valid), reason_count_tuple,
        )
    h4_cov: bool | None = None
    if math.isfinite(true_ratio):
        h4_cov = bool(
            est.h4m_interval is not None
            and est.h4m_interval[0] <= true_ratio <= est.h4m_interval[1]
        )
    h5_cov: bool | None = None
    if math.isfinite(true_deff):
        h5_cov = bool(
            est.h5m_interval is not None
            and est.h5m_interval[0] <= true_deff <= est.h5m_interval[1]
        )
    accounting = est.replicate_accounting
    return ReplicateResult(
        est.h4m_status,
        est.h5m_status,
        h4_cov,
        h5_cov,
        est.failed_replicates,
        accounting.h4m_nan_replicates,
        accounting.h4m_infinite_replicates,
        accounting.h4m_zero_or_absent_denominator_replicates,
        accounting.h5m_nan_replicates,
        accounting.h5m_infinite_replicates,
        accounting.h5m_nonpositive_replicates,
        est.estimate.missing_clips,
        est.estimate.observed_clips,
        est.estimate.missingness_reason_counts,
    )


def scenario_grid(full_frame_depth_grid: bool = False) -> list[Scenario]:
    """Hierarchical operating scenarios with imbalanced synthetic frame depths.

    The frame-depth profile is fixed and outcome-independent, but it is not a corpus quantile
    reconstruction. It exercises unequal inclusion probabilities. The rows remain a bounded
    microdraw validation; actual-frame imbalance, certainty share and the 40,000-clip Arm A
    allocation cannot be represented lawfully before a pinned frame exists.
    """
    scenarios: list[Scenario] = []
    depths = (2, 10, 30) if full_frame_depth_grid else (10,)
    for workers in (5, 10, 25):
        for clips in depths:
            shape = f"w{workers}_c{clips}"
            scenarios.extend([
                Scenario(f"{shape}_h4_alt", 85, workers, clips, "h4_alternative", 0.0, "none"),
                Scenario(f"{shape}_h4_null", 85, workers, clips, "h4_null", 0.0, "none"),
                Scenario(f"{shape}_h5_alt", 85, workers, clips, "h5_alternative", 0.0, "none"),
                Scenario(f"{shape}_h5_null", 85, workers, clips, "h5_null", 0.0, "none"),
            ])
    scenarios.extend([
        Scenario("w10_c10_h4_alt_mcar", 85, 10, 10, "h4_alternative", 0.10, "mcar"),
        Scenario("w10_c10_h4_alt_outcome_missing", 85, 10, 10, "h4_alternative", 0.0,
                 "outcome_dependent"),
    ])
    return scenarios


def binomial_lower_upper(successes: int, n: int) -> tuple[float, float]:
    """Central 95% Clopper-Pearson bounds for a Monte Carlo rate."""
    if n <= 0:
        raise ValueError("a binomial rate needs replicates")
    lo = 0.0 if successes == 0 else float(beta.ppf(0.025, successes, n - successes + 1))
    hi = 1.0 if successes == n else float(beta.ppf(0.975, successes + 1, n - successes))
    return (lo, hi)


def coverage_state(cp: list[float] | None) -> str:
    """Pass/fail/indeterminate coverage gate using nominal 0.95 ± 0.02 and MC uncertainty."""
    if cp is None:
        return "NOT_APPLICABLE_UNDEFINED_TRUTH"
    lo, hi = cp
    lower = COVERAGE_NOMINAL - COVERAGE_TOLERANCE
    upper = COVERAGE_NOMINAL + COVERAGE_TOLERANCE
    if hi < lower:
        return "FAILED_UNDERCOVERAGE"
    if lo > upper:
        return "FAILED_OVERCOVERAGE"
    if lo >= lower and hi <= upper:
        return "PASS_WITHIN_TOLERANCE_MONTE_CARLO"
    return "INDETERMINATE_MONTE_CARLO"


def coverage_fields(rows: list[ReplicateResult], attr: Literal["h4_covered", "h5_covered"]) -> dict[str, object]:
    defined = [bool(getattr(r, attr)) for r in rows if getattr(r, attr) is not None]
    undefined = len(rows) - len(defined)
    if not defined:
        return {
            "rate": None,
            "cp95": None,
            "evaluable_replicates": 0,
            "undefined_replicates": undefined,
            "state": "NOT_APPLICABLE_UNDEFINED_TRUTH",
        }
    successes = sum(defined)
    cp = list(binomial_lower_upper(successes, len(defined)))
    return {
        "rate": successes / len(defined),
        "cp95": cp,
        "evaluable_replicates": len(defined),
        "undefined_replicates": undefined,
        "state": coverage_state(cp),
    }


def expected_support(truth: TruthKind) -> tuple[bool, bool]:
    """The exact joint decision vector under each generating truth.

    H4 is true only in the ratio-2 alternative. H5 is true in every dependent scenario and
    false only in the exact-independence scenario.
    """
    return (truth == "h4_alternative", truth != "h5_null")


def correct_component(status: str, expected: bool) -> bool:
    return status == "HOLDS_WITH_UNCERTAINTY" if expected else status == "FAILED_WITH_UNCERTAINTY"


def missingness_model_record(model: MissingnessModelRef | None) -> dict[str, str] | None:
    if model is None:
        return None
    return {
        "model_id": model.model_id,
        "version": model.version,
        "specification_sha256": model.specification_sha256,
        "weight_kind": model.weight_kind,
        "fit_provenance": model.fit_provenance,
    }


def summarize(scenario: Scenario, rows: list[ReplicateResult], replicates: int) -> dict[str, object]:
    n = len(rows)
    h4_success = sum(r.h4_status == "HOLDS_WITH_UNCERTAINTY" for r in rows)
    h5_success = sum(r.h5_status == "HOLDS_WITH_UNCERTAINTY" for r in rows)
    joint_success = sum(
        r.h4_status == "HOLDS_WITH_UNCERTAINTY" and r.h5_status == "HOLDS_WITH_UNCERTAINTY"
        for r in rows
    )
    h4_expected, h5_expected = expected_support(scenario.truth)
    joint_correct_success = sum(
        correct_component(r.h4_status, h4_expected) and correct_component(r.h5_status, h5_expected)
        for r in rows
    )
    any_support_success = sum(
        r.h4_status == "HOLDS_WITH_UNCERTAINTY" or r.h5_status == "HOLDS_WITH_UNCERTAINTY"
        for r in rows
    )
    h4_cov = coverage_fields(rows, "h4_covered")
    h5_cov = coverage_fields(rows, "h5_covered")
    missingness_model = missingness_reference(scenario)
    return {
        "scenario": scenario.name,
        "factories": scenario.factories,
        "workers_per_factory": scenario.workers_per_factory,
        "clips_per_worker_frame_base": scenario.clips_per_worker,
        "frame_depth_profile": "fixed outcome-independent multipliers 0.2/0.5/1/2/3, minimum two clips",
        "truth": scenario.truth,
        "expected_h4m_support": h4_expected,
        "expected_h5m_support": h5_expected,
        "missingness": scenario.missingness,
        "acceptance_floor_applies": scenario.missingness != "outcome_dependent",
        "missing_rate": scenario.missing_rate,
        "missingness_model": missingness_model_record(missingness_model),
        "missingness_uncertainty_treatment": (
            "not applicable; responder_only" if scenario.missingness == "none" else
            "conditional on the observed responder template and frozen inverse response "
            "propensities; selection uncertainty is not propagated"
        ),
        "replicates_requested": replicates,
        "replicates_completed": n,
        "h4m_support_rate": h4_success / n,
        "h4m_support_rate_cp95": list(binomial_lower_upper(h4_success, n)),
        "h5m_support_rate": h5_success / n,
        "h5m_support_rate_cp95": list(binomial_lower_upper(h5_success, n)),
        "joint_h4m_h5m_support_rate": joint_success / n,
        "joint_h4m_h5m_support_rate_cp95": list(binomial_lower_upper(joint_success, n)),
        "joint_correct_decision_rate": joint_correct_success / n,
        "joint_correct_decision_rate_cp95": list(binomial_lower_upper(joint_correct_success, n)),
        "any_positive_support_rate": any_support_success / n,
        "any_positive_support_rate_cp95": list(binomial_lower_upper(any_support_success, n)),
        "h4m_interval_coverage": h4_cov["rate"],
        "h4m_interval_coverage_cp95": h4_cov["cp95"],
        "h4m_interval_coverage_evaluable_replicates": h4_cov["evaluable_replicates"],
        "h4m_interval_coverage_undefined_replicates": h4_cov["undefined_replicates"],
        "h4m_interval_coverage_state": h4_cov["state"],
        "h5m_interval_coverage": h5_cov["rate"],
        "h5m_interval_coverage_cp95": h5_cov["cp95"],
        "h5m_interval_coverage_evaluable_replicates": h5_cov["evaluable_replicates"],
        "h5m_interval_coverage_undefined_replicates": h5_cov["undefined_replicates"],
        "h5m_interval_coverage_state": h5_cov["state"],
        "missing_clips_mean": sum(r.missing_clips for r in rows) / n,
        "observed_clips_mean": sum(r.observed_clips for r in rows) / n,
        "missingness_reason_counts_mean": {
            reason: sum(dict(r.missingness_reason_counts).get(reason, 0) for r in rows) / n
            for reason in sorted({k for r in rows for k, _v in r.missingness_reason_counts})
        },
        "bootstrap_failed_replicates_mean": sum(r.failed_replicates for r in rows) / n,
        "bootstrap_h4m_nan_replicates_mean": sum(r.h4m_nan_replicates for r in rows) / n,
        "bootstrap_h4m_infinite_replicates_mean": sum(r.h4m_infinite_replicates for r in rows) / n,
        "bootstrap_h4m_zero_denominator_replicates_mean": (
            sum(r.h4m_zero_denominator_replicates for r in rows) / n
        ),
        "bootstrap_h5m_nan_replicates_mean": sum(r.h5m_nan_replicates for r in rows) / n,
        "bootstrap_h5m_infinite_replicates_mean": sum(r.h5m_infinite_replicates for r in rows) / n,
        "bootstrap_h5m_nonpositive_replicates_mean": sum(r.h5m_nonpositive_replicates for r in rows) / n,
    }


def package_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "not-installed"


def git_head() -> str:
    proc = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False,
    )
    return proc.stdout.strip() if proc.returncode == 0 else "unknown"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replicates", type=int, default=200)
    parser.add_argument("--bootstrap-b", type=int, default=100)
    parser.add_argument("--seed", type=int, default=777)
    parser.add_argument("--jobs", type=int, default=max(1, min(8, mp.cpu_count() - 1)))
    parser.add_argument("--residual-draw-fraction", type=float, default=0.05)
    parser.add_argument("--full-frame-depth-grid", action="store_true",
                        help="include additional base frame depths in the imbalanced outcome-independent grid")
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "estimator_validation.json")
    args = parser.parse_args(argv)
    if args.replicates <= 0 or args.bootstrap_b <= 0:
        parser.error("replicates and bootstrap B are positive")
    if not 0.0 <= args.residual_draw_fraction <= 1.0:
        parser.error("residual draw fraction is in [0, 1]")

    scenarios = scenario_grid(args.full_frame_depth_grid)
    tasks: list[tuple[Scenario, int, int, int, float]] = []
    for s_index, scenario in enumerate(scenarios):
        for rep in range(args.replicates):
            # Independent replicate streams: scenario index and replicate index both enter the
            # seed, and the bootstrap seed is separate rather than reused.
            seed = args.seed + 100_003 * s_index + rep
            tasks.append((scenario, seed, args.bootstrap_b, args.seed + 55_001 + rep,
                          args.residual_draw_fraction))

    if args.jobs == 1:
        results = [one_replicate(t) for t in tasks]
    else:
        with mp.Pool(args.jobs) as pool:
            results = pool.map(one_replicate, tasks, chunksize=2)
    grouped: dict[str, list[ReplicateResult]] = {}
    scenario_by_name = {s.name: s for s in scenarios}
    for task, result in zip(tasks, results, strict=True):
        grouped.setdefault(task[0].name, []).append(result)
    summaries = [summarize(scenario_by_name[name], rows, args.replicates)
                 for name, rows in sorted(grouped.items())]

    # Marginal component floors remain visible, but acceptance is joint. Joint power is the
    # exact correct two-component decision vector; joint false support is any positive support
    # under exact independence. Coverage gates use nominal 0.95 ± 0.02 and Monte Carlo CP95
    # intervals. At small replicate counts these gates are expected to be indeterminate; they
    # are still evaluated rather than merely written as unused constants.
    for row in summaries:
        if not row["acceptance_floor_applies"]:
            continue
        if row["truth"] == "h4_alternative":
            row["h4_power_floor_0_80_met"] = bool(cast(list[float], row["h4m_support_rate_cp95"])[0] >= 0.80)
        if row["truth"] == "h4_null":
            row["h4_false_support_ceiling_0_025_met"] = bool(cast(list[float], row["h4m_support_rate_cp95"])[1] <= 0.025)
        if row["truth"] == "h5_alternative":
            row["h5_power_floor_0_80_met"] = bool(cast(list[float], row["h5m_support_rate_cp95"])[0] >= 0.80)
        if row["truth"] == "h5_null":
            row["h5_false_support_ceiling_0_025_met"] = bool(cast(list[float], row["h5m_support_rate_cp95"])[1] <= 0.025)
            row["joint_false_support_ceiling_0_025_met"] = bool(
                cast(list[float], row["any_positive_support_rate_cp95"])[1] <= 0.025
            )
        if row["truth"] != "h5_null":
            row["joint_correct_power_floor_0_80_met"] = bool(
                cast(list[float], row["joint_correct_decision_rate_cp95"])[0] >= 0.80
            )
        for prefix in ("h4m", "h5m"):
            state = row[f"{prefix}_interval_coverage_state"]
            if state != "NOT_APPLICABLE_UNDEFINED_TRUTH":
                row[f"{prefix}_coverage_within_tolerance_floor_met"] = state == "PASS_WITHIN_TOLERANCE_MONTE_CARLO"

    floor_keys = (
        "h4_power_floor_0_80_met", "h4_false_support_ceiling_0_025_met",
        "h5_power_floor_0_80_met", "h5_false_support_ceiling_0_025_met",
        "joint_correct_power_floor_0_80_met", "joint_false_support_ceiling_0_025_met",
        "h4m_coverage_within_tolerance_floor_met", "h5m_coverage_within_tolerance_floor_met")
    observed_floor_results = [bool(row[key]) for row in summaries for key in floor_keys if key in row]
    all_observed_floors_met = bool(observed_floor_results) and all(observed_floor_results)
    clean_undercoverage = any(
        row.get("missingness") == "none" and (
            row.get("h4m_interval_coverage_state") == "FAILED_UNDERCOVERAGE"
            or row.get("h5m_interval_coverage_state") == "FAILED_UNDERCOVERAGE"
        )
        for row in summaries
    )
    bounded = args.replicates < 20_000
    if clean_undercoverage:
        main_state = "FAILED_BY_CLEAN_SCENARIO_UNDERCOVERAGE"
    elif not all_observed_floors_met or bounded:
        main_state = "INDETERMINATE_BY_DESIGN"
    else:
        main_state = "ESTIMATOR_VALIDATED_FOR_REGISTERED_SIMULATION_ONLY"
    if bounded:
        status = "BOUNDED_VALIDATION_FAILED" if clean_undercoverage else "BOUNDED_VALIDATION"
    else:
        status = "ACCEPTANCE_RUN_FAILED" if not all_observed_floors_met or clean_undercoverage else "ACCEPTANCE_RUN"
    freeze_path = ROOT / "results" / "precorpus_validation_freeze.json"
    record = {
        "schema": "cyclegraph.estimator_validation/v3",
        "status": status,
        "all_observed_floors_met": all_observed_floors_met,
        "h4m_h5m_main_draw_state": main_state,
        "allocation_representativeness": {
            "shape": "imbalanced synthetic base-plus-residual microdraw",
            "uses_registered_arm_a_size": False,
            "registered_arm_a_clips": 40_000,
            "actual_frame_allocation_represented": False,
            "residual_draw_fraction": args.residual_draw_fraction,
            "reading": (
                "operating characteristics below are microdraw smoke evidence only; no H5M "
                "power or non-power statement about the implemented Arm A design is licensed"
            ),
        },
        "full_frame_depth_grid": args.full_frame_depth_grid,
        "frame_depth_note": (
            "frame depths now vary within worker by fixed outcome-independent multipliers, so "
            "the simulation exercises unequal inclusion weights, caps and largest-remainder "
            "allocation; actual-frame imbalance is not yet lawfully measurable"
        ),
        "replicates_per_scenario": args.replicates,
        "registered_acceptance_replicates": 20_000,
        "bounded_not_acceptance": bounded,
        "bootstrap_b_per_replicate": args.bootstrap_b,
        "bootstrap_replicate_rule": (
            "any inevaluable, NaN, infinite or nonpositive replicate for a quantity makes "
            "that quantity's interval unavailable; counts are reported per scenario"
        ),
        "seed": args.seed,
        "random_generator": "python-random-mt19937 deterministic seeded streams",
        "joint_operating_characteristic": "joint_correct_decision_rate",
        "joint_floor_definition": {
            "power": "CP95 lower bound on exact correct H4M/H5M decision-vector rate at least 0.80",
            "false_support": "CP95 upper bound on any positive support under exact independence at most 0.025",
        },
        "coverage_nominal": COVERAGE_NOMINAL,
        "coverage_tolerance": COVERAGE_TOLERANCE,
        "coverage_gate_definition": (
            "PASS only when the whole Clopper-Pearson Monte Carlo interval lies within "
            "nominal ± tolerance; FAILED when it lies entirely outside; otherwise INDETERMINATE"
        ),
        "h5m_floor": H5M_FLOOR,
        "h5m_definition": (
            "constrained covariance contrast w^T Sigma_A w / w^T Sigma_I w, with the same "
            "zero-truncated covariance components in numerator and denominator"
        ),
        "scenarios": summaries,
        "missingness_interpretation": {
            "responder_only": "valid-HAL responder model-conditional estimand, never release-wide",
            "inverse_response": (
                "inverse conditional response probabilities under a frozen missingness-model "
                "id/version/specification hash; bootstrap conditions on the observed responder "
                "template and does not propagate selection uncertainty"
            ),
            "outcome_dependent": "release-wide interpretation is infeasible without sensitivity bounds",
        },
        "provenance": {
            "implementation": "scripts/validate_h4_h5_designfix.py",
            "implementation_sha256": _file_sha256(Path(__file__)),
            "corpus_probability_sha256": _file_sha256(ROOT / "src" / "cyclegraph" / "corpus" / "probability.py"),
            "estimation_designfix_sha256": _file_sha256(ROOT / "src" / "cyclegraph" / "estimation" / "designfix.py"),
            "validation_freeze_sha256": _file_sha256(freeze_path) if freeze_path.exists() else None,
            "repository_commit_at_generation": git_head(),
            "ordering_evidence_limitation": (
                "the freeze artifact and this validation output are committed together; their "
                "self-generated timestamps and hashes are consistency evidence only and cannot "
                "prove amendment-before-output ordering inside one commit"
            ),
            "python": platform.python_version(),
            "platform": platform.platform(),
            "dependency_versions": {
                "numpy": package_version("numpy"),
                "pydantic": package_version("pydantic"),
                "scipy": package_version("scipy"),
            },
            "corpus_exposure_values_read": 0,
            "paid_labels_or_apis_used": 0,
            "private_data_inspected": 0,
            "jobs": args.jobs,
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    print(f"wrote {args.out}: {len(summaries)} scenarios, {args.replicates} replicates each")
    return 0


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
