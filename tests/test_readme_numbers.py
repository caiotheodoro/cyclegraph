import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def load_checker() -> Any:
    spec = importlib.util.spec_from_file_location(
        "check_readme_numbers", ROOT / "scripts" / "check_readme_numbers.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_registered_readme_numbers_match_their_artifacts() -> None:
    subprocess.run([sys.executable, "scripts/check_readme_numbers.py"], cwd=ROOT, check=True)


def test_registry_has_unique_ids_existing_sources_and_readme_contexts() -> None:
    registry = json.loads((ROOT / "README-NUMBERS.json").read_text())
    ids = [entry["id"] for entry in registry["pins"]]
    assert len(ids) == len(set(ids))
    readme = (ROOT / "README.md").read_text()
    for entry in registry["pins"]:
        assert (ROOT / entry["source"]["file"]).exists()
        assert entry["context"] in readme


def test_unpinned_number_fails() -> None:
    checker = load_checker()
    text = (ROOT / "README.md").read_text() + "\nThis adds 42 unpinned cases.\n"
    errors = checker.check(text)
    assert any("42 unpinned cases" not in error and "42 has no pin" in error for error in errors)
    assert any("has no pin" in error for error in errors)


def test_repeated_pinned_value_outside_its_context_fails() -> None:
    checker = load_checker()
    text = (ROOT / "README.md").read_text() + (
        "\nThe table says 2 failed; separately there are 2 additional unmeasured claims.\n"
    )
    errors = checker.check(text)
    occurrence_errors = [error for error in errors
                         if "2 has no pin at this occurrence" in error]
    assert len(occurrence_errors) == 1


def test_repeated_exact_pin_context_is_still_pinned() -> None:
    checker = load_checker()
    text = (ROOT / "README.md").read_text() + "\nFor emphasis: 2 failed.\n"
    assert checker.check(text) == []


def test_ids_dates_versions_and_citations_are_not_numbers() -> None:
    checker = load_checker()
    line = ("D071 H3 v1.7.0 2026-12-04 `docs/METHOD.md:168-170` "
            "https://doi.org/10.5281/zenodo.24481779")
    assert checker.printed_numbers(line + "\n") == []


def test_code_fences_and_link_targets_are_not_scanned_but_visible_text_is() -> None:
    checker = load_checker()
    text = "```\npython3 script.py --seed 99\n```\n[visible 12 cases](https://example.test/999)\n"
    assert checker.printed_numbers(text) == [(4, "visible 12 cases", "12")]


def test_scanner_precision_comparison_ignores_thousands_separators() -> None:
    checker = load_checker()
    assert checker.same(10000, "10,000")
    assert checker.same(0.7, "0.7")
    assert not checker.same(10001, "10,000")


def test_validate_integrates_offline_traceability_gates_but_not_network_checker() -> None:
    source = (ROOT / "scripts" / "validate.py").read_text()
    for name in ("readme-numbers", "readme-status", "decision-index", "stakes"):
        assert f'("{name}", gate_' in source
    assert "check_external_figures" not in source


def test_no_pin_sources_a_private_pilot_artifact() -> None:
    registry = json.loads((ROOT / "README-NUMBERS.json").read_text())
    for entry in registry["pins"]:
        assert not str(entry["source"]["file"]).startswith("results/pilot"), entry["id"]
