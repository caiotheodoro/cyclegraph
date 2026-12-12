"""Write `results/visor_alignment_power.json`, the synthetic VISOR alignment-power artifact.

Synthetic-only decision support for issue #39 and `docs/DECISIONS.md` D138. This script opens
no VISOR file and does not read, repair, or mutate `results/visor_manual_reference.json`.

    python scripts/measure_visor_alignment_power.py          # write the artifact
    python scripts/measure_visor_alignment_power.py --check  # fail if it differs
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from artifact_io import atomic_write_text  # noqa: E402

import numpy as np  # noqa: E402

from cyclegraph.signal import visor_alignment_power as vap  # noqa: E402

OUT = ROOT / "results" / "visor_alignment_power.json"
TERMINAL_VISOR = ROOT / "results" / "visor_manual_reference.json"


def _r(value: float) -> float:
    return round(float(value), 4)


def _scenario_fields(scenario: vap.Scenario) -> dict[str, float]:
    return {
        "median_speed_px_per_frame": scenario.median_speed_px_per_frame,
        "detector_jitter_sd_px": scenario.detector_jitter_sd_px,
        "within_participant_spread": scenario.within_participant_spread,
    }


def _power_row(scenario: vap.Scenario, true_error: int, hands: int, participants: int,
               bounds: dict[str, Any]) -> dict[str, Any]:
    marginal = {shift: _r(p) for shift, p in bounds["marginal_pass_power"].items()}
    weakest_shift = min(marginal, key=lambda shift: marginal[shift])
    return {
        **_scenario_fields(scenario),
        "true_alignment_error_frames": true_error,
        "hands_per_participant": hands,
        "participants": participants,
        "marginal_pass_power": marginal,
        "weakest_marginal_shift": int(weakest_shift),
        "joint_pass_power_bonferroni_lower_bound":
            _r(bounds["joint_pass_power_bonferroni_lower_bound"]),
        "joint_pass_power_upper_bound": _r(bounds["joint_pass_power_upper_bound"]),
    }


def _geometry_rows(population: vap.SyntheticPopulation) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    aligned_share = population.mean_share_by_mismatch[0]
    aligned_recall = population.support_recall_by_mismatch[0]
    for mismatch in range(vap.MAX_MISMATCH_FRAMES + 1):
        share = population.mean_share_by_mismatch[mismatch]
        recall = population.support_recall_by_mismatch[mismatch]
        rows.append({
            **_scenario_fields(population.scenario),
            "mismatch_frames": mismatch,
            "mean_best_share": _r(share),
            "support_recall_at_0_1": _r(recall),
            "mean_best_share_loss_vs_aligned": _r(aligned_share - share),
            "support_recall_loss_vs_aligned": _r(aligned_recall - recall),
        })
    return rows


def _contact_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for prevalence in (0.5, 0.8, 0.9):
        for run in (30.0, 60.0, 240.0):
            ceilings = {}
            for mismatch in range(vap.MAX_MISMATCH_FRAMES + 1):
                value = vap.contact_markov_ceiling(prevalence, run, mismatch)
                ceilings[str(mismatch)] = _r(value["balanced_accuracy_ceiling"])
            rows.append({
                "contact_prevalence": prevalence,
                "mean_positive_run_frames": run,
                "balanced_accuracy_ceiling_by_mismatch_frames": ceilings,
            })
    return rows


def build() -> dict[str, Any]:
    populations: dict[tuple[float, float, float], vap.SyntheticPopulation] = {}
    sensitivity: list[dict[str, Any]] = []
    geometry: list[dict[str, Any]] = []
    for scenario in vap.scenario_grid():
        population = vap.simulate_population(scenario)
        key = (scenario.median_speed_px_per_frame, scenario.detector_jitter_sd_px,
               scenario.within_participant_spread)
        populations[key] = population
        geometry.extend(_geometry_rows(population))
        for true_error in vap.TRUE_ALIGNMENT_ERRORS:
            for hands in vap.HANDS_GRID:
                matrix_rows = vap.population_matrix(population, true_error, hands)
                for participants in vap.PARTICIPANTS_GRID:
                    sensitivity.append(_power_row(
                        scenario, true_error, hands, participants,
                        vap.power_bounds(matrix_rows, participants)))

    resolution_summary: list[dict[str, Any]] = []
    for jitter in vap.JITTER_SDS_PX:
        for spread in vap.WITHIN_PARTICIPANT_SPREADS:
            for hands in vap.HANDS_GRID:
                for participants in vap.PARTICIPANTS_GRID:
                    summary_rows = [row for row in sensitivity
                            if row["true_alignment_error_frames"] == 0
                            and row["detector_jitter_sd_px"] == jitter
                            and row["within_participant_spread"] == spread
                            and row["hands_per_participant"] == hands
                            and row["participants"] == participants]
                    summary_rows.sort(key=lambda row: row["median_speed_px_per_frame"])
                    lower_passes = [row["median_speed_px_per_frame"] for row in summary_rows
                                    if row["joint_pass_power_bonferroni_lower_bound"] >= 0.8]
                    upper_fails = [row["median_speed_px_per_frame"] for row in summary_rows
                                   if row["joint_pass_power_upper_bound"] < 0.8]
                    if lower_passes:
                        reading = "lower_bound_reaches_0_8"
                    elif upper_fails and len(upper_fails) == len(summary_rows):
                        reading = "upper_bound_below_0_8_everywhere"
                    else:
                        reading = "power_bounds_straddle_0_8"
                    resolution_summary.append({
                        "detector_jitter_sd_px": jitter,
                        "within_participant_spread": spread,
                        "hands_per_participant": hands,
                        "participants": participants,
                        "slowest_grid_speed_tested_px_per_frame": summary_rows[0][
                            "median_speed_px_per_frame"],
                        "fastest_grid_speed_with_upper_bound_below_0_8":
                            max(upper_fails) if upper_fails else None,
                        "slowest_grid_speed_with_lower_bound_at_least_0_8":
                            min(lower_passes) if lower_passes else None,
                        "reading_not_a_measurement": reading,
                    })

    direct_checks: list[dict[str, Any]] = []
    check_index = 0
    for key in ((0.01, 0.0, 0.75), (0.05, 0.0, 0.75), (0.1, 0.0, 0.75),
                (0.01, 2.0, 0.75)):
        population = populations[key]
        for true_error in vap.TRUE_ALIGNMENT_ERRORS:
            rows = vap.population_matrix(population, true_error, 256)
            direct = vap.bootstrap_gate_power(
                rows, participants=31, seed=vap.RNG_SEED + 10_000 + check_index)
            check_index += 1
            bounds = vap.power_bounds(rows, 31)
            direct_checks.append({
                **_scenario_fields(population.scenario),
                "true_alignment_error_frames": true_error,
                "hands_per_participant": 256,
                "direct_bootstrap": {k: _r(v) if isinstance(v, float) else v
                                      for k, v in direct.items()},
                "asymptotic_joint_pass_power_bonferroni_lower_bound":
                    _r(bounds["joint_pass_power_bonferroni_lower_bound"]),
                "asymptotic_joint_pass_power_upper_bound":
                    _r(bounds["joint_pass_power_upper_bound"]),
            })

    return {
        "schema": "cyclegraph.visor-alignment-power/v1",
        "synthetic": True,
        "contains_no_visor_data": True,
        "reads_terminal_visor_artifact": False,
        "decision": "docs/DECISIONS.md D138",
        "what_this_is": (
            "A deterministic synthetic alignment-power and resolution simulator for the "
            "corrected VISOR manual-reference gate described after D096. The scenario grid, "
            "square-box geometry, hierarchical motion distribution, contact persistence chain, "
            "sensitivity tables and embedded fixtures are all synthetic."),
        "what_this_is_not": (
            "Not a VISOR rerun, not a repair of the terminal artifact, not a measurement of "
            "any real video, not an estimate of manipulation, hand speed, HAL or exposure, and "
            "not an owner decision. NC-f, NC-dc and H1a remain UNTESTED. Temporal-mismatch "
            "geometry does not by itself identify the signed share error H1a compares."),
        "fixed_contract": {
            "corrected_gate": (
                "for every shift in [-2, -1, 1, 2], the participant-level interval of "
                "unshifted mean best hand share minus shifted mean best hand share must be "
                "entirely positive"),
            "contrast_shifts": list(vap.CONTRAST_SHIFTS),
            "true_alignment_errors_modelled": list(vap.TRUE_ALIGNMENT_ERRORS),
            "negative_errors": "symmetric by construction in this isotropic synthetic model",
            "equal_magnitude_shift_realizations": (
                "geometric overlap arrays are keyed by mismatch magnitude while paired-noise "
                "realizations are shift-specific; positive and negative equal-magnitude "
                "shifts are therefore exchangeable and more correlated than real video"),
            "median_speeds_px_per_frame": list(vap.MEDIAN_SPEEDS_PX),
            "detector_jitter_sds_px": list(vap.JITTER_SDS_PX),
            "within_participant_spreads": list(vap.WITHIN_PARTICIPANT_SPREADS),
            "between_participant_spread": vap.BETWEEN_PARTICIPANT_SPREAD,
            "base_overlap_mean": vap.BASE_OVERLAP_MEAN,
            "box_width_mean_px": vap.BOX_WIDTH_MEAN_PX,
            "contrast_noise_sd": vap.CONTRAST_NOISE_SD,
            "contrast_noise_meaning": (
                "irreducible zero-mean paired-overlap noise per synthetic hand; it creates "
                "the resolution floor and is not fitted to any video"),
            "population_clusters": vap.POPULATION_CLUSTERS,
            "hands_grid": list(vap.HANDS_GRID),
            "participants_grid": list(vap.PARTICIPANTS_GRID),
            "rng_seed": vap.RNG_SEED,
            "power_method": (
                "participant-ratio normal approximation; every row carries a Bonferroni lower "
                "bound and a weakest-marginal upper bound rather than a point power claim"),
            "direct_bootstrap_check": {
                "participants": 31,
                "hands_per_participant": 256,
                "replicates": vap.BOOTSTRAP_REPLICATES,
                "bootstrap_B": vap.BOOTSTRAP_B,
                "scenarios": (
                    "median speeds 0.01, 0.05 and 0.1 px/frame at jitter 0 and spread 0.75, "
                    "plus median speed 0.01 at jitter 2 and spread 0.75"),
            },
        },
        "decision_relevant_lines": {
            "values": vap.DECISION_LINES,
            "reading": (
                "Only h1a_registered_share_error is a registered-claim line. The others are "
                "post hoc manual-reference or reversal-clause lines. They are comparison "
                "scales here, not statuses."),
        },
        "exact_synthetic_fixtures": vap.exact_synthetic_fixtures(),
        "resolution_sensitivity": sensitivity,
        "resolution_summary_not_a_measurement": resolution_summary,
        "geometry_sensitivity_not_readings": geometry,
        "contact_persistence_sensitivity_not_readings": _contact_rows(),
        "direct_bootstrap_checks": direct_checks,
        "owner_decision_disposition": {
            "status": "unmade; this artifact must not be cited as the owner's ruling",
            "machinery_repair_branch": (
                "If the owner rules machinery repair, the corrected gate is a repair of the "
                "defective alignment machinery rather than a new measurement. The terminal "
                "artifact remains byte-stable history, but the owner may authorize one "
                "governed recomputation path under the repaired rule and must state whether "
                "the withheld words may be produced from the already-opened records."),
            "new_measurement_branch": (
                "If the owner rules new measurement, the terminal artifact remains terminal: "
                "its withheld words are never rehabilitated. The corrected gate must be fixed "
                "before any non-overlapping manual-reference data are opened, and only the new "
                "measurement can produce words."),
            "shared_consequences": (
                "Under either branch this simulator is not evidence that the corrected rule "
                "passed or will pass. Its resolution limits mean a future non-pass can mean "
                "misalignment, genuinely low temporal contrast, or insufficient participants; "
                "it does not prove misalignment."),
        },
        "numpy_version": np.__version__,
    }


def _render(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    out = args.out if args.out.is_absolute() else ROOT / args.out
    if out.resolve() == TERMINAL_VISOR.resolve():
        print("REFUSING: the terminal VISOR manual-reference artifact is not an output of "
              "this simulator", file=sys.stderr)
        return 2
    text = _render(build())
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            print("results/visor_alignment_power.json is not what this script writes",
                  file=sys.stderr)
            return 1
        print("results/visor_alignment_power.json is current")
        return 0
    atomic_write_text(out, text)
    print(f"wrote {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
