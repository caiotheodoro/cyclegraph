"""Offline tests for the read-only hosted-copy checker."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_hosted_copies as hc  # noqa: E402

LATEST_API = "https://zenodo.org/api/records/24481779/versions/latest"
PDF_API = "https://zenodo.org/api/records/24500000/files/cyclegraph.pdf/content"


def _tree(names: list[str]) -> bytes:
    return json.dumps([{"path": f"data/{name}"} for name in names]).encode()


def _corrected_card() -> bytes:
    return ("**Corrections:** 6 claims made with this data have been withdrawn. "
            "gain_seeds gain_seed_intervals").encode()


def _corrected_space() -> bytes:
    return ("docs/RETRACTIONS.md seed-spread data entries R1 to R6 static-camera").encode()


def _corrected_tree() -> bytes:
    return _tree(["gain_seeds.jsonl", "gain_seed_intervals.jsonl"])


def _record(record_id: int, *, version: str, pdf_url: str = PDF_API,
            latest_url: str | None = LATEST_API,
            concept_id: str = "24455089") -> bytes:
    links: dict[str, str] = {}
    if latest_url is not None:
        links["latest"] = latest_url
    return json.dumps({
        "id": record_id,
        "conceptrecid": concept_id,
        "doi": f"10.5281/zenodo.{record_id}",
        "conceptdoi": f"10.5281/zenodo.{concept_id}",
        "metadata": {"version": version},
        "links": links,
        "files": [{"key": "cyclegraph.pdf", "links": {"self": pdf_url}}],
    }).encode()


def _committed_pdf() -> bytes:
    return (ROOT / "paper" / "cyclegraph.pdf").read_bytes()


def test_a_corrected_dataset_and_space_pass_the_pure_evaluation() -> None:
    result = hc.evaluate_hosted(
        zenodo_api=None, zenodo_pdf=None, dataset_card=_corrected_card(),
        dataset_tree=_corrected_tree(), space_html=_corrected_space())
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


def test_pre_r6_hosted_correction_counts_are_stale_not_passing() -> None:
    old_card = ("**Corrections:** 5 claims made with this data have been withdrawn. "
                "gain_seeds gain_seed_intervals").encode()
    old_space = "docs/RETRACTIONS.md seed-spread data entries R1 to R5".encode()
    result = hc.evaluate_hosted(
        zenodo_api=None, zenodo_pdf=None, dataset_card=old_card,
        dataset_tree=_corrected_tree(), space_html=old_space)
    assert result["surfaces"]["hf_dataset"]["status"] == "stale"
    assert result["surfaces"]["hf_space"]["status"] == "stale"
    assert any("6 claims" in finding
               for finding in result["surfaces"]["hf_dataset"]["findings"])
    assert any("entries R1 to R6" in finding
               for finding in result["surfaces"]["hf_space"]["findings"])


def test_network_errors_are_recorded_and_never_turned_into_corrections() -> None:
    def failing(url: str) -> bytes:
        raise OSError("offline fixture")

    result, errors = hc.collect(failing)
    assert result["passes"] is False
    assert all(surface["status"] == "unreachable"
               for surface in result["surfaces"].values())
    assert len(errors) == 4


def test_the_exact_committed_pdf_can_pass_when_latest_resolution_is_exact() -> None:
    initial = _record(24481779, version="paper-v2.0")
    latest = _record(24500000, version="paper-v2.1")
    result = hc.evaluate_hosted(
        zenodo_api=initial, zenodo_latest_api=latest, zenodo_pdf=_committed_pdf(),
        dataset_card=_corrected_card(), dataset_tree=_corrected_tree(),
        space_html=_corrected_space())
    zenodo = result["surfaces"]["zenodo_paper"]
    assert zenodo["status"] == "pass"
    assert zenodo["pdf_md5_equals_committed"] is True
    assert zenodo["latest_version_resolved"] is True
    assert zenodo["requested_record_type"] == "version-record"
    assert zenodo["initial_record_is_latest"] is False
    assert result["passes"] is True


def test_a_mutated_hosted_pdf_fails_byte_equality_even_when_everything_else_is_correct() -> None:
    mutated = bytearray(_committed_pdf())
    mutated[-1] ^= 1
    initial = _record(24481779, version="paper-v2.1")
    latest = _record(24481779, version="paper-v2.1")
    result = hc.evaluate_hosted(
        zenodo_api=initial, zenodo_latest_api=latest, zenodo_pdf=bytes(mutated),
        dataset_card=_corrected_card(), dataset_tree=_corrected_tree(),
        space_html=_corrected_space())
    zenodo = result["surfaces"]["zenodo_paper"]
    assert zenodo["pdf_md5_equals_committed"] is False
    assert zenodo["status"] == "stale"
    assert result["passes"] is False


def test_collect_inspects_the_resolved_latest_version_not_the_requested_old_version() -> None:
    old_pdf = b"old pdf bytes that must never be inspected"
    latest_pdf = _committed_pdf()
    initial = _record(24481779, version="paper-v2.0", pdf_url="https://example.invalid/old.pdf")
    latest = _record(24500000, version="paper-v2.1")
    mapping = {
        hc.ZENODO_API: initial,
        LATEST_API: latest,
        PDF_API: latest_pdf,
        hc.DATASET_RAW: _corrected_card(),
        hc.DATASET_TREE: _corrected_tree(),
        hc.SPACE_RAW: _corrected_space(),
        "https://example.invalid/old.pdf": old_pdf,
    }
    fetched: list[str] = []

    def fetcher(url: str) -> bytes:
        fetched.append(url)
        return mapping[url]

    result, errors = hc.collect(fetcher)
    assert errors == []
    assert fetched[:3] == [hc.ZENODO_API, LATEST_API, PDF_API]
    assert "https://example.invalid/old.pdf" not in fetched
    zenodo = result["surfaces"]["zenodo_paper"]
    assert zenodo["latest_record_id"] == "24500000"
    assert zenodo["latest_version"] == "paper-v2.1"
    assert zenodo["pdf_md5_equals_committed"] is True
    assert result["passes"] is True


def test_the_requested_concept_record_is_classified_despite_redirect() -> None:
    redirected_version = json.loads(_record(24500000, version="paper-v2.1"))
    assert hc.classify_requested_zenodo_record(
        redirected_version, requested_id="24455089") == "concept-record"
    assert hc.classify_requested_zenodo_record(
        redirected_version, requested_id="24500000") == "version-record"


def test_a_record_without_zenodos_latest_relation_is_incomplete_not_assumed_latest() -> None:
    initial = _record(24481779, version="paper-v2.1", latest_url=None)
    result = hc.evaluate_hosted(
        zenodo_api=initial, zenodo_latest_api=None, zenodo_pdf=_committed_pdf(),
        dataset_card=_corrected_card(), dataset_tree=_corrected_tree(),
        space_html=_corrected_space())
    zenodo = result["surfaces"]["zenodo_paper"]
    assert zenodo["latest_version_resolved"] is False
    assert zenodo["status"] == "incomplete"
    assert result["passes"] is False


def test_a_latest_record_from_a_different_concept_cannot_pass() -> None:
    initial = _record(24481779, version="paper-v2.0")
    foreign_latest = _record(24500000, version="paper-v2.1", concept_id="99999999")
    result = hc.evaluate_hosted(
        zenodo_api=initial, zenodo_latest_api=foreign_latest, zenodo_pdf=_committed_pdf(),
        dataset_card=_corrected_card(), dataset_tree=_corrected_tree(),
        space_html=_corrected_space())
    zenodo = result["surfaces"]["zenodo_paper"]
    assert zenodo["latest_version_resolved"] is False
    assert zenodo["pdf_md5_equals_committed"] is True
    assert zenodo["status"] == "incomplete"
    assert any("different concept record" in finding for finding in zenodo["findings"])
    assert result["passes"] is False


def test_verify_hosted_workflow_is_manual_read_only_and_secret_free() -> None:
    workflow = (ROOT / ".github" / "workflows" / "verify-hosted.yml").read_text()
    config = "\n".join(line for line in workflow.splitlines()
                       if not line.lstrip().startswith("#"))
    assert "workflow_dispatch" in config
    assert "pull_request" not in config
    assert "push:" not in config
    assert "--write" not in config
    assert "secrets." not in config
    assert "check_hosted_copies.py" in config
