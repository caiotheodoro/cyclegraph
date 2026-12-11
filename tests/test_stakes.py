import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from cyclegraph.exposure.stakes import days_away, excess_cases_per_1000

ROOT = Path(__file__).resolve().parent.parent


def walk_keys(obj: Any) -> list[str]:
    keys: list[str] = []
    if isinstance(obj, dict):
        keys.extend(str(key) for key in obj)
        for value in obj.values():
            keys.extend(walk_keys(value))
    elif isinstance(obj, list):
        for value in obj:
            keys.extend(walk_keys(value))
    return keys


def readme_stakes_section() -> str:
    readme = (ROOT / "README.md").read_text()
    start = readme.index("## Who uses this answer, and what a wrong one costs")
    end = readme.index("\n## ", start + 1)
    return readme[start:end]


def test_zero_underread_costs_nothing() -> None:
    assert excess_cases_per_1000(0.0, 1.10, 2.98) == 0.0


def test_pure_exposure_import_does_not_load_contract_models() -> None:
    code = (
        "import sys; sys.path.insert(0, 'src'); "
        "import cyclegraph.exposure.stakes; "
        "assert 'cyclegraph.models' not in sys.modules"
    )
    subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True)


def test_monotone_in_delta_and_in_hr() -> None:
    base = excess_cases_per_1000(0.7, 1.10, 2.98)
    assert excess_cases_per_1000(0.8, 1.10, 2.98) > base
    assert excess_cases_per_1000(0.7, 1.11, 2.98) > base
    assert excess_cases_per_1000(0.7, 0.99, 2.98) < 0.0


def test_invalid_inputs_are_rejected() -> None:
    with pytest.raises(ValueError):
        excess_cases_per_1000(-0.1, 1.10, 2.98)
    with pytest.raises(ValueError):
        excess_cases_per_1000(0.1, 0.0, 2.98)
    with pytest.raises(ValueError):
        excess_cases_per_1000(0.1, 1.10, -2.98)
    with pytest.raises(ValueError):
        days_away(-1.0, 10.0)


def test_worked_example() -> None:
    cases = excess_cases_per_1000(0.7, 1.10, 2.98)
    assert abs(cases - 2.056) < 1e-3
    assert abs(days_away(2.056, 28) - 57.57) < 1e-2


def test_stakes_artifacts_are_not_gitignored() -> None:
    lines = (ROOT / ".gitignore").read_text().splitlines()
    assert "!results/stakes_sources.json" in lines
    assert "!results/stakes.json" in lines


def test_every_input_has_an_opened_source() -> None:
    sources = json.loads((ROOT / "results" / "stakes_sources.json").read_text())
    assert len(sources["figures"]) == 4
    for row in sources["figures"]:
        assert row["url"]
        assert row["quote"]
        assert row["opened"]
        assert row["tag"] == "[V]"
        assert row["value"] is not None
        assert row["verification"]["primary_source_opened"] is True
    rows = {row["id"]: row for row in sources["figures"]}
    assert rows["cts_median_days_away"]["value"] == 28
    assert rows["cts_median_days_away"]["verification"]["issue_value_used"] is True


def test_no_force_term_anywhere_in_stakes_output_keys() -> None:
    stakes = json.loads((ROOT / "results" / "stakes.json").read_text())
    assert not [key for key in walk_keys(stakes)
                if any(word in key.lower() for word in ("force", "peak", "tlv"))]


def test_stakes_output_is_complete_arithmetic_with_both_uncertainty_dimensions() -> None:
    stakes = json.loads((ROOT / "results" / "stakes.json").read_text())
    assert stakes["status"] == "complete_arithmetic"
    assert stakes["complete"] is True
    assert stakes["blocking_inputs"] == []
    assert stakes["source_access"]["cts_median_days_away"]["status"] == "opened_primary_source"
    assert stakes["literature_inputs"]["cts_incidence_per_100_person_years"] == 2.98
    assert stakes["literature_inputs"]["cts_median_days_away_for_cases_with_days_away"] == 28
    assert stakes["hazard_ratio_roles"]["hr_hal_unadjusted"].startswith("primary")
    assert stakes["hazard_ratio_roles"]["hr_hal_adjusted_pf"].startswith("sensitivity")
    assert len(stakes["rows"]) == 3
    for row in stakes["rows"]:
        assert set(row["by_hr"]) == {"hr_hal_unadjusted", "hr_hal_adjusted_pf"}
        lo_seed, hi_seed = row["delta_hal_seed_range"]
        assert lo_seed <= row["delta_hal_mean"] <= hi_seed
        for outcome in row["by_hr"].values():
            assert len(outcome["hr_ci_bounds"]) == 2
            assert len(outcome["seed_range_bounds"]) == 2
            assert outcome["days_away_per_1000_wy"] is not None
            assert abs(outcome["days_away_per_1000_wy"]
                       - outcome["excess_cases_per_1000_wy"] * 28) < 1e-9
            assert outcome["days_away_status"] == "computed_from_opened_primary_source"
    assert stakes["rows"][1]["true_speed_mm_s"] == 601.9
    assert stakes["rows"][1]["extrapolated"] is False
    assert stakes["rows"][2]["extrapolated"] is True
    assert "Both hazard ratios' 95% intervals include 1" in stakes["negative_sentence"]
    assert any("median over cases that lost time" in item for item in stakes["range_limits"])


def test_readme_stakes_numbers_equal_the_artifact_at_printed_precision() -> None:
    section = readme_stakes_section()
    normalized = " ".join(section.split())
    stakes = json.loads((ROOT / "results" / "stakes.json").read_text())
    mid = stakes["rows"][1]
    unadjusted = mid["by_hr"]["hr_hal_unadjusted"]
    assert f"At {mid['true_speed_mm_s']:.0f} mm/s" in section
    assert f"under-reads HAL by {mid['delta_hal_mean']:.1f}" in section
    assert f"{unadjusted['excess_cases_per_1000_wy']:.1f} extra carpal tunnel cases" in section
    assert f"{unadjusted['days_away_per_1000_wy']:.1f} days away from work" in section
    assert " ".join(stakes["negative_sentence"].split()) in normalized
    assert "median over cases with days away" in normalized
    assert "not a mean over every case" in normalized
    assert "fastest row is flagged as extrapolation" in normalized
    assert "δ comes from rendered synthetics" in normalized
    assert "not priced" in normalized


def test_stakes_json_is_what_the_script_writes() -> None:
    subprocess.run([sys.executable, "scripts/stakes.py", "--check"], cwd=ROOT, check=True)
