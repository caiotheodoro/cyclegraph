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
    # Synthetic arithmetic fixture: the blocked BLS median is not a test input.
    assert days_away(2.0, 10.0) == 20.0


def test_stakes_artifacts_are_not_gitignored() -> None:
    lines = (ROOT / ".gitignore").read_text().splitlines()
    assert "!results/stakes_sources.json" in lines
    assert "!results/stakes.json" in lines


def test_opened_inputs_are_marked_opened_and_bls_blockage_is_exact() -> None:
    sources = json.loads((ROOT / "results" / "stakes_sources.json").read_text())
    rows = {row["id"]: row for row in sources["figures"]}
    for fid in ("cts_incidence", "hr_hal_unadjusted", "hr_hal_adjusted_pf"):
        row = rows[fid]
        assert row["url"] and row["quote"] and row["opened"] and row["tag"] == "[V]"
        assert row["verification"]["primary_source_opened"] is True
    bls = rows["cts_median_days_away"]
    assert bls["value"] is None
    assert bls["quote"] is None
    assert bls["opened"] is None
    assert bls["tag"] is None
    verification = bls["verification"]
    assert verification["status"] == "blocked_primary_source_http_403"
    assert verification["primary_source_opened"] is False
    assert verification["secondary_source_substituted"] is False
    assert verification["issue_value_used"] is False
    assert {probe["http_status"] for probe in verification["probes"]} == {403}
    assert {probe["url"].rsplit(".", 1)[-1] for probe in verification["probes"]} == {"htm", "txt", "pdf"}
    assert "28" not in json.dumps(bls)


def test_no_force_term_anywhere_in_stakes_output_keys() -> None:
    stakes = json.loads((ROOT / "results" / "stakes.json").read_text())
    assert not [key for key in walk_keys(stakes)
                if any(word in key.lower() for word in ("force", "peak", "tlv"))]


def test_stakes_output_is_honestly_blocked_not_a_complete_issue_outcome() -> None:
    stakes = json.loads((ROOT / "results" / "stakes.json").read_text())
    assert stakes["status"] == "blocked_external_input"
    assert stakes["complete"] is False
    assert stakes["blocking_inputs"] == ["cts_median_days_away"]
    assert stakes["source_access"]["cts_median_days_away"]["status"] == \
        "blocked_primary_source_http_403"
    for row in stakes["rows"]:
        assert set(row["by_hr"]) == {"hr_hal_unadjusted", "hr_hal_adjusted_pf"}
        for outcome in row["by_hr"].values():
            assert outcome["days_away_per_1000_wy"] is None
            assert outcome["days_away_status"] == "blocked_primary_source_http_403"
    assert stakes["rows"][1]["true_speed_mm_s"] == 601.9
    assert stakes["rows"][1]["extrapolated"] is False
    assert stakes["rows"][2]["extrapolated"] is True
    assert "Both hazard ratios' 95% intervals include 1" in stakes["negative_sentence"]


def test_readme_stakes_numbers_equal_the_artifact_at_printed_precision() -> None:
    readme = (ROOT / "README.md").read_text()
    stakes = json.loads((ROOT / "results" / "stakes.json").read_text())
    mid = stakes["rows"][1]
    assert round(mid["true_speed_mm_s"]) == 602
    assert round(mid["delta_hal_mean"], 1) == 0.7
    cases = mid["by_hr"]["hr_hal_unadjusted"]["excess_cases_per_1000_wy"]
    assert round(cases, 1) == 2.1
    for text in ("At 602 mm/s", "under-reads HAL by 0.7", "2.1 extra carpal tunnel cases"):
        assert text in readme
    assert "No days-away number is printed" in readme
    assert "blocked partial artifact rather than the complete issue #17 outcome" in readme


def test_stakes_json_is_what_the_script_writes() -> None:
    subprocess.run([sys.executable, "scripts/stakes.py", "--check"], cwd=ROOT, check=True)
