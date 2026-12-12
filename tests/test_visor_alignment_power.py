"""Synthetic VISOR alignment-power simulator: exact fixtures, refusal behaviour, custody."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from cyclegraph.signal import visor_alignment_power as vap

ROOT = Path(__file__).resolve().parent.parent
TRACKED = json.loads((ROOT / "results" / "visor_alignment_power.json").read_text())


def test_the_tracked_file_is_exactly_what_the_script_writes() -> None:
    out = subprocess.run([sys.executable, "scripts/measure_visor_alignment_power.py", "--check"],
                         cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr + out.stdout


def test_the_artifact_is_synthetic_and_changes_no_claim() -> None:
    assert TRACKED["synthetic"] is True
    assert TRACKED["contains_no_visor_data"] is True
    assert TRACKED["reads_terminal_visor_artifact"] is False
    assert "NC-f, NC-dc and H1a remain UNTESTED" in TRACKED["what_this_is_not"]
    assert TRACKED["owner_decision_disposition"]["status"].startswith("unmade")
    assert "not an owner decision" in TRACKED["what_this_is_not"]


def test_embedded_exact_fixtures_have_their_expected_outcomes() -> None:
    fixtures = {row["name"]: row for row in TRACKED["exact_synthetic_fixtures"]}
    assert fixtures
    for row in fixtures.values():
        assert row["synthetic"] is True
        if "intervals" in row:
            intervals = {int(k): (float(v[0]), float(v[1]))
                         for k, v in row["intervals"].items()}
            assert vap.gate_outcome(intervals) == row["expected_outcome"]
    overlap = fixtures["square_overlap_translation_fixture"]
    value = vap.shifted_square_overlap(**overlap["input"])
    assert float(value) == pytest.approx(overlap["expected_overlap"])


def test_shifted_square_overlap_is_exact_and_refuses_bad_input() -> None:
    assert float(vap.shifted_square_overlap(0.0, 0.0, 100.0)) == 1.0
    assert float(vap.shifted_square_overlap(100.0, 0.0, 100.0)) == 0.0
    assert float(vap.shifted_square_overlap(-10.0, -20.0, 100.0)) == pytest.approx(0.72)
    with pytest.raises(ValueError, match="positive"):
        vap.shifted_square_overlap(0.0, 0.0, 0.0)
    with pytest.raises(ValueError, match="finite"):
        vap.shifted_square_overlap(float("nan"), 0.0, 100.0)


def test_gate_outcome_is_fail_closed_and_refuses_incomplete_or_hostile_intervals() -> None:
    assert vap.gate_outcome({s: (0.01, 0.02) for s in vap.CONTRAST_SHIFTS}) == "passes_aligned"
    negative = {s: (0.01, 0.02) for s in vap.CONTRAST_SHIFTS}
    negative[-1] = (-0.02, -0.01)
    assert vap.gate_outcome(negative) == "detected_misalignment"
    assert vap.gate_outcome({s: (-0.01, 0.01)
                             for s in vap.CONTRAST_SHIFTS}) == "unresolved"
    with pytest.raises(ValueError, match="each corrected-gate"):
        vap.gate_outcome({-1: (0.0, 1.0)})
    with pytest.raises(ValueError, match="finite and ordered"):
        vap.gate_outcome({s: (0.2, 0.1) for s in vap.CONTRAST_SHIFTS})


def test_power_bounds_cover_resolution_loss_and_malformed_rows_fail_closed() -> None:
    strong = np.array([[0.02, 0.03, 0.025, 0.028],
                       [0.018, 0.027, 0.024, 0.03],
                       [0.022, 0.031, 0.026, 0.029]], dtype=np.float64)
    strong_bounds = vap.power_bounds(strong, 10)
    assert strong_bounds["joint_pass_power_upper_bound"] == pytest.approx(1.0)
    assert (strong_bounds["joint_pass_power_bonferroni_lower_bound"]
            <= strong_bounds["joint_pass_power_upper_bound"])

    centred = np.array([[-0.01, 0.01, 0.0, 0.02],
                        [0.01, -0.01, 0.0, -0.02],
                        [0.0, 0.0, 0.0, 0.0]], dtype=np.float64)
    centred_bounds = vap.power_bounds(centred, 10)
    assert centred_bounds["joint_pass_power_upper_bound"] < 1.0

    with pytest.raises(ValueError, match="four contrast columns"):
        vap.power_bounds(np.ones((4, 3)), 10)
    with pytest.raises(ValueError, match="at least two"):
        vap.power_bounds(strong, 1)
    hostile = strong.copy()
    hostile[0, 0] = np.inf
    with pytest.raises(ValueError, match="finite"):
        vap.power_bounds(hostile, 10)


def test_population_simulation_is_deterministic_and_input_changes_matter() -> None:
    scenario = vap.Scenario(0.1, 1.0, 0.5)
    first = vap.simulate_population(scenario, clusters=24, max_hands=16,
                                    hands_grid=(16,), seed=99)
    second = vap.simulate_population(scenario, clusters=24, max_hands=16,
                                     hands_grid=(16,), seed=99)
    assert first.mean_share_by_mismatch == second.mean_share_by_mismatch
    assert np.array_equal(vap.population_matrix(first, 0, 16),
                          vap.population_matrix(second, 0, 16))
    changed = vap.simulate_population(vap.Scenario(0.2, 1.0, 0.5), clusters=24,
                                      max_hands=16, hands_grid=(16,), seed=99)
    assert not np.array_equal(vap.population_matrix(first, 0, 16),
                              vap.population_matrix(changed, 0, 16))
    with pytest.raises(ValueError, match="unique and ascending"):
        vap.simulate_population(scenario, clusters=4, max_hands=8, hands_grid=(8, 8))


def test_contact_ceiling_is_exactly_one_at_zero_lag_and_nonincreasing() -> None:
    zero = vap.contact_markov_ceiling(0.8, 60.0, 0)
    assert zero["balanced_accuracy_ceiling"] == pytest.approx(1.0)
    ceilings = [vap.contact_markov_ceiling(0.8, 60.0, lag)["balanced_accuracy_ceiling"]
                for lag in range(5)]
    assert ceilings == sorted(ceilings, reverse=True)
    with pytest.raises(ValueError, match="prevalence"):
        vap.contact_markov_ceiling(1.0, 60.0, 0)
    with pytest.raises(ValueError, match="not a valid"):
        vap.contact_markov_ceiling(0.96, 15.0, 0)


def test_sensitivity_tables_cover_the_frozen_grid_and_keep_lines_admissible() -> None:
    contract = TRACKED["fixed_contract"]
    expected_scenarios = (len(contract["median_speeds_px_per_frame"])
                          * len(contract["detector_jitter_sds_px"])
                          * len(contract["within_participant_spreads"]))
    rows = TRACKED["resolution_sensitivity"]
    assert len(rows) == (expected_scenarios * len(vap.TRUE_ALIGNMENT_ERRORS)
                         * len(vap.HANDS_GRID) * len(vap.PARTICIPANTS_GRID))
    assert len(TRACKED["geometry_sensitivity_not_readings"]) == (
        expected_scenarios * (vap.MAX_MISMATCH_FRAMES + 1))
    for row in rows:
        assert 0.0 <= row["joint_pass_power_bonferroni_lower_bound"] <= 1.0
        assert 0.0 <= row["joint_pass_power_upper_bound"] <= 1.0
        assert (row["joint_pass_power_bonferroni_lower_bound"]
                <= row["joint_pass_power_upper_bound"] + 1e-12)
    assert TRACKED["decision_relevant_lines"]["values"]["h1a_registered_share_error"] == 0.05
    assert "Only h1a_registered_share_error is a registered-claim line" in (
        TRACKED["decision_relevant_lines"]["reading"])


def test_resolution_summary_is_derived_rows_not_owner_or_scientific_readings() -> None:
    rows = TRACKED["resolution_summary_not_a_measurement"]
    assert len(rows) == (len(vap.JITTER_SDS_PX) * len(vap.WITHIN_PARTICIPANT_SPREADS)
                         * len(vap.HANDS_GRID) * len(vap.PARTICIPANTS_GRID))
    for row in rows:
        assert row["reading_not_a_measurement"] in {
            "lower_bound_reaches_0_8", "upper_bound_below_0_8_everywhere",
            "power_bounds_straddle_0_8"}
        assert row["slowest_grid_speed_tested_px_per_frame"] == min(vap.MEDIAN_SPEEDS_PX)
        slowest = row["slowest_grid_speed_with_lower_bound_at_least_0_8"]
        fastest = row["fastest_grid_speed_with_upper_bound_below_0_8"]
        if slowest is not None and fastest is not None:
            assert fastest < slowest


def test_direct_bootstrap_checks_are_bounded_counts_with_monte_carlo_error() -> None:
    for row in TRACKED["direct_bootstrap_checks"]:
        direct = row["direct_bootstrap"]
        assert direct["monte_carlo_replicates"] == vap.BOOTSTRAP_REPLICATES
        total = sum(float(direct[f"{name}_probability"]) for name in
                    ("passes_aligned", "detected_misalignment", "unresolved"))
        assert total == pytest.approx(1.0)
        for name in ("passes_aligned", "detected_misalignment", "unresolved"):
            assert 0.0 <= direct[f"{name}_monte_carlo_se"] <= 0.04


def test_the_terminal_visor_artifact_is_a_refused_output_and_is_not_mutated() -> None:
    terminal = ROOT / "results" / "visor_manual_reference.json"
    before = terminal.read_bytes()
    digest = hashlib.sha256(before).hexdigest()
    out = subprocess.run(
        [sys.executable, "scripts/measure_visor_alignment_power.py", "--out",
         "results/visor_manual_reference.json"],
        cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 2
    assert "REFUSING" in out.stderr
    assert "Traceback" not in out.stdout + out.stderr
    assert terminal.read_bytes() == before
    assert hashlib.sha256(terminal.read_bytes()).hexdigest() == digest


def test_no_video_or_participant_identifier_shape_enters_the_synthetic_artifact() -> None:
    text = json.dumps(TRACKED)
    assert "P01_" not in text and '"P01"' not in text
    assert "factory_" not in text and "worker_" not in text


def test_owner_decision_text_presents_both_branches_without_choosing() -> None:
    disposition: dict[str, Any] = TRACKED["owner_decision_disposition"]
    assert "machinery_repair_branch" in disposition
    assert "new_measurement_branch" in disposition
    assert "terminal artifact remains terminal" in disposition["new_measurement_branch"]
    assert "may authorize" in disposition["machinery_repair_branch"]
    assert "must not be cited as the owner's ruling" in disposition["status"]
