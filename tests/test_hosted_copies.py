"""Offline tests for the read-only hosted-copy checker."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_hosted_copies as hc  # noqa: E402


def _tree(names: list[str]) -> bytes:
    return json.dumps([{"path": f"data/{name}"} for name in names]).encode()


def test_a_corrected_dataset_and_space_pass_the_pure_evaluation() -> None:
    card = ("**Corrections:** 5 claims made with this data have been withdrawn. "
            "gain_seeds gain_seed_intervals").encode()
    space = "docs/RETRACTIONS.md seed-spread data".encode()
    result = hc.evaluate_hosted(
        zenodo_api=None, zenodo_pdf=None, dataset_card=card,
        dataset_tree=_tree(["gain_seeds.jsonl", "gain_seed_intervals.jsonl"]),
        space_html=space)
    assert result["surfaces"]["hf_dataset"]["status"] == "pass"
    assert result["surfaces"]["hf_space"]["status"] == "pass"
    assert result["surfaces"]["zenodo_paper"]["status"] == "unreachable"
    assert result["passes"] is False


def test_missing_seed_configs_and_banner_are_stale_not_passing() -> None:
    result = hc.evaluate_hosted(
        zenodo_api=None, zenodo_pdf=None, dataset_card=b"single seed only",
        dataset_tree=_tree(["displacement_gain.jsonl"]), space_html=b"no correction")
    dataset = result["surfaces"]["hf_dataset"]
    assert dataset["status"] == "stale"
    assert any("gain_seeds" in finding for finding in dataset["findings"])
    assert result["surfaces"]["hf_space"]["status"] == "stale"


def test_network_errors_are_recorded_and_never_turned_into_corrections() -> None:
    def failing(url: str) -> bytes:
        raise OSError("offline fixture")

    result, errors = hc.collect(failing)
    assert result["passes"] is False
    assert all(surface["status"] == "unreachable"
               for surface in result["surfaces"].values())
    assert len(errors) == 4
