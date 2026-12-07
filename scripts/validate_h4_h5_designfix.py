#!/usr/bin/env python3
"""Synthetic operating-characteristic validation for post hoc H4M/H5M.

No corpus exposure value can enter here: the finite populations are generated in this script,
the allocation and within-worker draw are repeated, and the estimators are evaluated against
known variance components. The default replicate count is deliberately configurable. A small
run is a bounded validation artifact, not the 20,000-replicate acceptance floor; the artifact
says which one it is.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import multiprocessing as mp
import platform
import random
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

from scipy.stats import beta

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from cyclegraph.corpus.manifest import MetadataRow
from cyclegraph.corpus.probability import sample_arm_a
from cyclegraph.estimation.designfix import (
    H5M_FLOOR,
    UncertainH4MH5M,
    VarianceMomentEstimate,
    WeightedHalObservation,
    hierarchical_deff,
    parametric_bootstrap_h4m_h5m,
)

TruthKind = Literal["h4_alternative", "h4_null", "h5_alternative", "h5_null"]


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
    h4_covered: bool
    h5_covered: bool
    failed_replicates: int


def components_for(truth: TruthKind, workers_per_factory: int = 10) -> tuple[float, float, float]:
    """Known variance components. They sum to one so scale does not confound the floors.

    For the H5 alternative, factory and worker components are chosen from the allocation shape
    so the exact theoretical design effect is 1.5 rather than accidentally growing with the
    number of workers per factory.
    """
    if truth == "h4_alternative":
        return (0.40, 0.20, 0.40)   # ratio 2.0
    if truth == "h4_null":
        return (0.30, 0.30, 0.40)   # ratio 1.0
    if truth == "h5_alternative":
        k = 2.0 * workers_per_factory  # two sampled clips per worker in the base allocation
        component = 0.5 / k
        return (component, component, 1.0 - 2.0 * component)
    return (0.0, 0.0, 1.0)          # exact independence: deff 1.0


def generate_population(scenario: Scenario, seed: int) -> tuple[list[MetadataRow], dict[tuple[str, str, int], float]]:
    rng = random.Random(seed)
    rows: list[MetadataRow] = []
    values: dict[tuple[str, str, int], float] = {}
    sf, sw, se = components_for(scenario.truth, scenario.workers_per_factory)
    for f in range(scenario.factories):
        factory_effect = rng.gauss(0.0, math.sqrt(sf))
        for w in range(scenario.workers_per_factory):
            worker_effect = rng.gauss(0.0, math.sqrt(sw))
            for c in range(scenario.clips_per_worker):
                fid, wid = f"sf{f}", f"sw{w}"
                rows.append(MetadataRow(
                    factory_id=fid, worker_id=wid, clip_index=c, shard="synthetic.tar",
                    byte_start=1, byte_end=2, duration_s=90.0, fps=30.0,
                    width=1920, height=1080, codec="h265"))
                values[(fid, wid, c)] = 4.0 + factory_effect + worker_effect + rng.gauss(
                    0.0, math.sqrt(se))
    return rows, values


def measured_sample(
    scenario: Scenario, rows: list[MetadataRow], values: dict[tuple[str, str, int], float], seed: int,
) -> list[WeightedHalObservation]:
    """Repeat allocation and within-worker sampling before measuring the synthetic outcome."""
    target = scenario.factories * scenario.workers_per_factory * min(2, scenario.clips_per_worker)
    _allocation, draw = sample_arm_a(rows, total_clips=target, seed=seed)
    rng = random.Random(seed + 991)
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
            response_weight = 1.0 / max(1.0 - scenario.missing_rate, 0.05)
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
        ))
    return out


def theoretical_deff(scenario: Scenario, observations: list[WeightedHalObservation]) -> float:
    sf, sw, se = components_for(scenario.truth, scenario.workers_per_factory)
    moments = VarianceMomentEstimate(
        sigma_factory=max(0.0, sf), sigma_worker=max(0.0, sw), sigma_residual=se,
        raw_sigma_factory=sf, raw_sigma_worker=sw, boundary=(),
        n_factories=scenario.factories,
        n_workers=scenario.factories * scenario.workers_per_factory,
        n_clips=len(observations), estimand="truth")
    return hierarchical_deff(observations, moments)


def one_replicate(task: tuple[Scenario, int, int, int]) -> ReplicateResult:
    scenario, seed, bootstrap_b, bootstrap_seed = task
    rows, values = generate_population(scenario, seed)
    observations = measured_sample(scenario, rows, values, seed + 17)
    valid = [o for o in observations if o.hal is not None]
    true_sf, true_sw, _true_se = components_for(scenario.truth, scenario.workers_per_factory)
    true_ratio = math.nan if true_sw == 0.0 else true_sf / true_sw
    true_deff = theoretical_deff(scenario, valid)
    try:
        est: UncertainH4MH5M = parametric_bootstrap_h4m_h5m(
            observations,
            policy="inverse_response" if scenario.missingness != "none" else "responder_only",
            b=bootstrap_b,
            seed=bootstrap_seed,
        )
    except ValueError:
        return ReplicateResult("INFEASIBLE", "INFEASIBLE", False, False, bootstrap_b)
    h4_cov = bool(
        est.h4m_interval is not None and math.isfinite(true_ratio)
        and est.h4m_interval[0] <= true_ratio <= est.h4m_interval[1]
    )
    h5_cov = bool(
        est.h5m_interval is not None
        and est.h5m_interval[0] <= true_deff <= est.h5m_interval[1]
    )
    return ReplicateResult(est.h4m_status, est.h5m_status, h4_cov, h5_cov, est.failed_replicates)


def scenario_grid(full_frame_depth_grid: bool = False) -> list[Scenario]:
    """Hierarchical operating scenarios, with explicit missingness.

    The default validation varies workers per factory at ten frame clips per worker. In the
    balanced base-allocation simulation, changing every worker's frame depth from 2 to 10 to
    30 changes only the common scale of normalized weights, so those rows are mathematically
    identical; the optional full grid is retained as a reproducibility check rather than
    pretending it adds independent statistical information. Imbalance sensitivity belongs to
    the actual frame allocation, which does not exist lawfully yet.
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


def summarize(scenario: Scenario, rows: list[ReplicateResult], replicates: int) -> dict[str, object]:
    n = len(rows)
    h4_power = sum(r.h4_status == "HOLDS_WITH_UNCERTAINTY" for r in rows) / n
    h5_power = sum(r.h5_status == "HOLDS_WITH_UNCERTAINTY" for r in rows) / n
    joint_support = sum(
        r.h4_status == "HOLDS_WITH_UNCERTAINTY" and r.h5_status == "HOLDS_WITH_UNCERTAINTY"
        for r in rows
    ) / n
    h4_success = sum(r.h4_status == "HOLDS_WITH_UNCERTAINTY" for r in rows)
    h5_success = sum(r.h5_status == "HOLDS_WITH_UNCERTAINTY" for r in rows)
    joint_success = sum(
        r.h4_status == "HOLDS_WITH_UNCERTAINTY" and r.h5_status == "HOLDS_WITH_UNCERTAINTY"
        for r in rows
    )
    h4_cov_success = sum(r.h4_covered for r in rows)
    h5_cov_success = sum(r.h5_covered for r in rows)
    return {
        "scenario": scenario.name,
        "factories": scenario.factories,
        "workers_per_factory": scenario.workers_per_factory,
        "clips_per_worker_frame": scenario.clips_per_worker,
        "truth": scenario.truth,
        "missingness": scenario.missingness,
        "acceptance_floor_applies": scenario.missingness != "outcome_dependent",
        "missing_rate": scenario.missing_rate,
        "replicates_requested": replicates,
        "replicates_completed": n,
        "h4m_support_rate": h4_power,
        "h4m_support_rate_cp95": list(binomial_lower_upper(h4_success, n)),
        "h5m_support_rate": h5_power,
        "h5m_support_rate_cp95": list(binomial_lower_upper(h5_success, n)),
        "joint_h4m_h5m_support_rate": joint_support,
        "joint_h4m_h5m_support_rate_cp95": list(binomial_lower_upper(joint_success, n)),
        "h4m_interval_coverage": h4_cov_success / n,
        "h4m_interval_coverage_cp95": list(binomial_lower_upper(h4_cov_success, n)),
        "h5m_interval_coverage": h5_cov_success / n,
        "h5m_interval_coverage_cp95": list(binomial_lower_upper(h5_cov_success, n)),
        "bootstrap_failed_replicates_mean": sum(r.failed_replicates for r in rows) / n,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replicates", type=int, default=200)
    parser.add_argument("--bootstrap-b", type=int, default=100)
    parser.add_argument("--seed", type=int, default=777)
    parser.add_argument("--jobs", type=int, default=max(1, min(8, mp.cpu_count() - 1)))
    parser.add_argument("--full-frame-depth-grid", action="store_true",
                        help="include mathematically redundant balanced frame-depth rows")
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "estimator_validation.json")
    args = parser.parse_args(argv)
    if args.replicates <= 0 or args.bootstrap_b <= 0:
        parser.error("replicates and bootstrap B are positive")

    scenarios = scenario_grid(args.full_frame_depth_grid)
    tasks: list[tuple[Scenario, int, int, int]] = []
    for s_index, scenario in enumerate(scenarios):
        for rep in range(args.replicates):
            # Independent replicate streams: scenario index and replicate index both enter the
            # seed, and the bootstrap seed is separate rather than reused.
            seed = args.seed + 100_003 * s_index + rep
            tasks.append((scenario, seed, args.bootstrap_b, args.seed + 55_001 + rep))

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

    # Floors apply to the alternative/null pair relevant to each shape. At small replicate
    # counts the artifact is a bounded validation report; it does not silently claim the
    # design's 20,000-replicate acceptance run.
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

    floor_keys = (
        "h4_power_floor_0_80_met", "h4_false_support_ceiling_0_025_met",
        "h5_power_floor_0_80_met", "h5_false_support_ceiling_0_025_met")
    observed_floor_results = [bool(row[key]) for row in summaries for key in floor_keys if key in row]
    all_observed_floors_met = bool(observed_floor_results) and all(observed_floor_results)
    record = {
        "schema": "cyclegraph.estimator_validation/v2",
        "status": "BOUNDED_VALIDATION" if args.replicates < 20_000 else "ACCEPTANCE_RUN",
        "all_observed_floors_met": all_observed_floors_met,
        "h4m_h5m_main_draw_state": (
            "INDETERMINATE_BY_DESIGN" if not all_observed_floors_met or args.replicates < 20_000
            else "ESTIMATOR_VALIDATED_FOR_REGISTERED_SIMULATION_ONLY"
        ),
        "full_frame_depth_grid": args.full_frame_depth_grid,
        "frame_depth_note": (
            "under the balanced base-allocation simulation, frame depths 2, 10 and 30 give "
            "identical normalized-weight operating characteristics; actual-frame imbalance is "
            "not yet lawfully measurable"
        ),
        "replicates_per_scenario": args.replicates,
        "registered_acceptance_replicates": 20_000,
        "bounded_not_acceptance": args.replicates < 20_000,
        "bootstrap_b_per_replicate": args.bootstrap_b,
        "seed": args.seed,
        "random_generator": "python-random-mt19937 deterministic seeded streams",
        "joint_operating_characteristic": "joint_h4m_h5m_support_rate",
        "coverage_tolerance": 0.02,
        "h5m_floor": H5M_FLOOR,
        "scenarios": summaries,
        "missingness_interpretation": {
            "responder_only": "valid-HAL responder model-conditional estimand, never release-wide",
            "inverse_response": "uses known synthetic response propensities; real use requires a frozen missingness model",
            "outcome_dependent": "release-wide interpretation is infeasible without sensitivity bounds",
        },
        "provenance": {
            "implementation": "scripts/validate_h4_h5_designfix.py",
            "implementation_sha256": _file_sha256(Path(__file__)),
            "corpus_probability_sha256": _file_sha256(ROOT / "src" / "cyclegraph" / "corpus" / "probability.py"),
            "estimation_designfix_sha256": _file_sha256(ROOT / "src" / "cyclegraph" / "estimation" / "designfix.py"),
            "python": platform.python_version(),
            "platform": platform.platform(),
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
