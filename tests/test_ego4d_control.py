"""Offline synthetic tests for the Ego4D prefreeze control harness.

Every byte here is invented in `tmp_path`. No test is evidence about Ego4D, no test downloads
or decodes a frame, and no test writes a control-side measurement artifact.
"""

from __future__ import annotations

import argparse
import ast
import copy
import hashlib
import json
import shutil
import socket
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import ego4d_control as ec  # noqa: E402

MEDIA_BYTES = b"synthetic bytes standing in for a local licensed file; never video evidence"
MEDIA_SHA256 = hashlib.sha256(MEDIA_BYTES).hexdigest()
REGISTRATION_EVIDENCE_BYTES = (
    b"synthetic registration evidence fixture; it records no real owner decision\n")
LICENCE_EVIDENCE_BYTES = (
    b"synthetic licence evidence fixture; it records no real licence acceptance\n")
EVIDENCE_SHA256 = hashlib.sha256(REGISTRATION_EVIDENCE_BYTES).hexdigest()
ATTESTATION_SHA256 = hashlib.sha256(LICENCE_EVIDENCE_BYTES).hexdigest()
FIXTURES = ROOT / "tests" / "fixtures" / "ego4d_prefreeze"


def _segment() -> dict[str, object]:
    return {
        "segment_id": "synthetic-segment-a",
        "video_uid": "synthetic-video-a",
        "media_relpath": "nested/synthetic.mp4",
        "media_sha256": MEDIA_SHA256,
        "start_s": 0.0,
        "end_s": 2.0,
        "fps": 30.0,
        "width": 1920,
        "height": 1080,
    }


def _manifest_payload(*, registered: bool) -> dict[str, object]:
    registration: dict[str, object]
    if registered:
        registration = {"status": "registered", "decision_id": "D999",
                        "evidence_sha256": EVIDENCE_SHA256, "seed": None}
    else:
        registration = {"status": "unregistered", "decision_id": None,
                        "evidence_sha256": None, "seed": None}
    return {
        "schema": ec.MANIFEST_SCHEMA,
        "corpus": "ego4d",
        "sample_id": "synthetic-sample",
        "registered": registered,
        "registration": registration,
        "source": {"revision": "synthetic-revision", "licence": "Ego4D"},
        "segments": [_segment()],
    }


def _licence_payload(*, accepted: bool = True) -> dict[str, object]:
    return {
        "schema": ec.LICENCE_SCHEMA,
        "corpus": "ego4d",
        "licence_revision": "synthetic-licence-revision",
        "accepted": accepted,
        "attested_by_role": "owner",
        "attestation_sha256": ATTESTATION_SHA256,
    }


def _source_rows_payload() -> dict[str, object]:
    return {
        "schema": ec.SOURCE_ROWS_SCHEMA,
        "corpus": "ego4d",
        "rows": [{
            "video_uid": "synthetic-video-a",
            "clip_uid": "synthetic-segment-a",
            "media_relpath": "nested/synthetic.mp4",
            "media_sha256": MEDIA_SHA256,
            "clip_start_s": 0.0,
            "clip_end_s": 2.0,
            "fps": 30.0,
            "width": 1920,
            "height": 1080,
        }],
    }


def _write_source_rows(tmp_path: Path) -> tuple[Path, Path]:
    source = tmp_path / "source-rows.json"
    out = tmp_path / "candidate-manifest.json"
    source.write_text(json.dumps(_source_rows_payload()))
    return source, out


def _adapt_args(source: Path, out: Path) -> list[str]:
    return ["adapt", "--source-rows", str(source), "--sample-id", "synthetic-sample",
            "--source-revision", "synthetic-revision", "--out", str(out)]


def _write_case(tmp_path: Path, *, registered: bool = True,
                accepted: bool = True) -> tuple[Path, Path, Path, Path]:
    media_root = tmp_path / "media"
    media_file = media_root / "nested" / "synthetic.mp4"
    media_file.parent.mkdir(parents=True)
    media_file.write_bytes(MEDIA_BYTES)
    manifest = tmp_path / "manifest.json"
    licence = tmp_path / "licence.json"
    manifest.write_text(json.dumps(_manifest_payload(registered=registered)))
    licence.write_text(json.dumps(_licence_payload(accepted=accepted)))
    (tmp_path / "registration-evidence.txt").write_bytes(REGISTRATION_EVIDENCE_BYTES)
    (tmp_path / "licence-evidence.txt").write_bytes(LICENCE_EVIDENCE_BYTES)
    return manifest, licence, media_root, tmp_path / "work-order.json"


def _preflight_args(manifest: Path, licence: Path, media_root: Path, out: Path,
                    *, label_source: str = "probe") -> list[str]:
    return ["preflight", "--manifest", str(manifest), "--licence", str(licence),
            "--registration-evidence", str(manifest.parent / "registration-evidence.txt"),
            "--licence-evidence", str(manifest.parent / "licence-evidence.txt"),
            "--media-root", str(media_root), "--label-source", label_source,
            "--out", str(out)]


def test_adapter_writes_only_an_unregistered_candidate_and_never_opens_media(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    source, out = _write_source_rows(tmp_path)

    def forbidden_hash(path: Path) -> str:
        raise AssertionError(f"adapter opened media bytes: {path}")

    monkeypatch.setattr(ec, "_sha256_file", forbidden_hash)
    assert ec.main(_adapt_args(source, out)) == 0
    payload = json.loads(out.read_text())
    assert payload["registered"] is False
    registration = payload["registration"]
    assert isinstance(registration, dict)
    assert registration == {"status": "unregistered", "decision_id": None,
                            "evidence_sha256": None, "seed": None}
    assert payload["sample_id"] == "synthetic-sample"
    rows = payload["segments"]
    assert isinstance(rows, list) and len(rows) == 1
    row = rows[0]
    assert isinstance(row, dict)
    assert row["segment_id"] == "synthetic-segment-a"
    assert row["media_sha256"] == MEDIA_SHA256
    assert "median_hal" not in payload and "duty_cycle" not in payload
    printed = capsys.readouterr().out
    assert "unregistered" in printed and not any(ch.isdigit() for ch in printed)

    # The adapted candidate is in the schema the validator and preflight gate read.
    assert ec.main(["validate-manifest", "--manifest", str(out)]) == 0


def test_adapter_preserves_owner_row_order_and_has_no_sampling_controls(tmp_path: Path) -> None:
    payload = _source_rows_payload()
    rows = payload["rows"]
    assert isinstance(rows, list)
    first = copy.deepcopy(rows[0])
    assert isinstance(first, dict)
    second = copy.deepcopy(first)
    second["clip_uid"] = "synthetic-segment-b"
    second["video_uid"] = "synthetic-video-b"
    second["media_relpath"] = "nested/other.mp4"
    rows.insert(0, second)
    source = tmp_path / "source.json"
    out = tmp_path / "candidate.json"
    source.write_text(json.dumps(payload))
    assert ec.main(_adapt_args(source, out)) == 0
    written = json.loads(out.read_text())
    written_rows = written["segments"]
    assert isinstance(written_rows, list)
    assert [row["segment_id"] for row in written_rows
            if isinstance(row, dict)] == ["synthetic-segment-b", "synthetic-segment-a"]

    parser = ec.build_parser()
    adapt_parser = next(action for action in parser._actions if isinstance(action, argparse._SubParsersAction)).choices["adapt"]
    for option in ("--sample-id", "--source-revision", "--source-rows", "--out"):
        assert any(option in action.option_strings for action in adapt_parser._actions)
        action = next(action for action in adapt_parser._actions if option in action.option_strings)
        assert action.required and action.default is None
    assert not any("seed" in action.dest or "sample-size" in action.dest
                   for action in adapt_parser._actions)


def test_adapter_rejects_malformed_source_rows_without_writing(tmp_path: Path) -> None:
    source, out = _write_source_rows(tmp_path)
    payload = _source_rows_payload()
    rows = payload["rows"]
    assert isinstance(rows, list)
    row = rows[0]
    assert isinstance(row, dict)
    row["clip_end_s"] = 0.0
    source.write_text(json.dumps(payload))
    assert ec.main(_adapt_args(source, out)) == 2
    assert not out.exists()


def test_validate_manifest_accepts_an_unregistered_synthetic_candidate(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(_manifest_payload(registered=False)))
    assert ec.main(["validate-manifest", "--manifest", str(manifest)]) == 0
    parsed = ec.load_manifest(manifest)
    summary = ec.manifest_summary(parsed)
    assert summary["valid"] is True and summary["registered"] is False
    assert summary["registration_status"] == "unregistered"
    assert summary["manifest_sha256"] == hashlib.sha256(manifest.read_bytes()).hexdigest()
    assert "median_hal" not in summary and "median_duty_cycle" not in summary


@pytest.mark.parametrize("mutate, fragment", [
    (lambda m: m.update({"schema": "other"}), "schema"),
    (lambda m: m.update({"corpus": "epic-kitchens-100"}), "corpus"),
    (lambda m: m.update({"unexpected": True}), "wrong fields"),
    (lambda m: m.update({"registered": True}), "disagree"),
    (lambda m: m.update({"segments": []}), "non-empty"),
])
def test_validate_manifest_fails_closed_on_bad_schema_or_registration_shape(
        tmp_path: Path, mutate: Any, fragment: str, capsys: pytest.CaptureFixture[str]) -> None:
    payload = _manifest_payload(registered=False)
    mutate(payload)
    manifest = tmp_path / "bad.json"
    manifest.write_text(json.dumps(payload))
    assert ec.main(["validate-manifest", "--manifest", str(manifest)]) == 2
    assert fragment in capsys.readouterr().err


def test_manifest_rejects_remote_or_escaping_media_paths(tmp_path: Path) -> None:
    for bad in ("https://example.invalid/video.mp4", "../video.mp4", "/tmp/video.mp4",
                "..\\video.mp4"):
        payload = _manifest_payload(registered=False)
        rows = payload["segments"]
        assert isinstance(rows, list)
        row = rows[0]
        assert isinstance(row, dict)
        row["media_relpath"] = bad
        manifest = tmp_path / "bad.json"
        manifest.write_text(json.dumps(payload))
        assert ec.main(["validate-manifest", "--manifest", str(manifest)]) == 2, bad


def test_manifest_rejects_duplicate_segments_and_unregistered_evidence(tmp_path: Path) -> None:
    payload = copy.deepcopy(_manifest_payload(registered=False))
    rows = payload["segments"]
    assert isinstance(rows, list)
    rows.append(copy.deepcopy(rows[0]))
    manifest = tmp_path / "duplicate.json"
    manifest.write_text(json.dumps(payload))
    assert ec.main(["validate-manifest", "--manifest", str(manifest)]) == 2

    payload = copy.deepcopy(_manifest_payload(registered=False))
    registration = payload["registration"]
    assert isinstance(registration, dict)
    registration["evidence_sha256"] = EVIDENCE_SHA256
    manifest = tmp_path / "evidence.json"
    manifest.write_text(json.dumps(payload))
    assert ec.main(["validate-manifest", "--manifest", str(manifest)]) == 2


def test_preflight_requires_every_governance_argument() -> None:
    with pytest.raises(SystemExit) as error:
        ec.main(["preflight"])
    assert error.value.code == 2

    parser = ec.build_parser()
    subparsers = next(action for action in parser._actions
                      if isinstance(action, argparse._SubParsersAction))
    preflight_parser = subparsers.choices["preflight"]
    for option in ("--manifest", "--licence", "--registration-evidence",
                   "--licence-evidence", "--media-root", "--label-source", "--out"):
        action = next(action for action in preflight_parser._actions
                      if option in action.option_strings)
        assert action.required and action.default is None


def _fixture_preflight_args(fixture_root: Path, out: Path) -> list[str]:
    return [
        "preflight", "--manifest", str(fixture_root / "registered-manifest.json"),
        "--licence", str(fixture_root / "licence-accepted.json"),
        "--registration-evidence", str(fixture_root / "registration-evidence.txt"),
        "--licence-evidence", str(fixture_root / "licence-evidence.txt"),
        "--media-root", str(fixture_root / "media"), "--label-source", "probe",
        "--out", str(out),
    ]


def test_committed_offline_fixtures_validate_adapt_and_preflight_without_network(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    notice = json.loads((FIXTURES / "fixture-notice.json").read_text())
    assert notice["synthetic"] is True
    assert notice["contains_ego4d_bytes"] is False
    assert notice["contains_real_governance_evidence"] is False
    assert notice["contains_credentials"] is False

    def no_network(*args: object, **kwargs: object) -> object:
        raise AssertionError("the offline harness attempted network access")

    monkeypatch.setattr(socket, "socket", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(socket, "getaddrinfo", no_network)

    assert ec.main(["validate-manifest", "--manifest",
                    str(FIXTURES / "unregistered-manifest.json")]) == 0
    adapted = tmp_path / "adapted.json"
    assert ec.main(_adapt_args(FIXTURES / "source-rows.json", adapted)) == 0
    assert json.loads(adapted.read_text())["registered"] is False

    out = tmp_path / "fixture-work-order.json"
    assert ec.main(_fixture_preflight_args(FIXTURES, out)) == 0
    payload = json.loads(out.read_text())
    assert payload["measurement_performed"] is False
    assert payload["governance_binding"]["registration_evidence_bound"] is True
    assert payload["governance_binding"]["licence_evidence_bound"] is True
    assert REGISTRATION_EVIDENCE_BYTES.decode() not in out.read_text()
    assert LICENCE_EVIDENCE_BYTES.decode() not in out.read_text()


def test_validate_manifest_is_schema_only_and_never_opens_media(
        monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden_hash(path: Path) -> str:
        raise AssertionError(f"manifest validation opened bytes: {path}")

    monkeypatch.setattr(ec, "_sha256_file", forbidden_hash)
    assert ec.main(["validate-manifest", "--manifest",
                    str(FIXTURES / "registered-manifest.json")]) == 0


@pytest.mark.parametrize("evidence_name", [
    "registration-evidence.txt", "licence-evidence.txt",
])
def test_governance_evidence_mismatch_refuses_before_media_verification(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, evidence_name: str) -> None:
    fixture_copy = tmp_path / "fixture"
    shutil.copytree(FIXTURES, fixture_copy)
    evidence = fixture_copy / evidence_name
    evidence.write_bytes(evidence.read_bytes() + b"tampered\n")

    def forbidden_verify(*args: object, **kwargs: object) -> tuple[ec.LocalSegment, ...]:
        raise AssertionError("media verification ran before governance evidence binding")

    monkeypatch.setattr(ec, "verify_media", forbidden_verify)
    out = tmp_path / "work-order.json"
    assert ec.main(_fixture_preflight_args(fixture_copy, out)) == 2
    assert not out.exists()


def test_unregistered_sample_refuses_before_media_verification(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    manifest, licence, media_root, out = _write_case(tmp_path, registered=False)
    media_root.mkdir(parents=True, exist_ok=True)
    for child in media_root.rglob("*"):
        if child.is_file():
            child.unlink()

    def forbidden_verify(*args: object, **kwargs: object) -> tuple[ec.LocalSegment, ...]:
        raise AssertionError("media verification ran before registration")

    monkeypatch.setattr(ec, "verify_media", forbidden_verify)

    def forbidden_licence(path: Path) -> ec.LicenceAttestation:
        raise AssertionError(f"licence was needed for an unregistered sample: {path}")

    monkeypatch.setattr(ec, "load_licence", forbidden_licence)
    assert ec.main(_preflight_args(manifest, licence, tmp_path / "absent-media", out)) == 2
    captured = capsys.readouterr()
    assert "unregistered" in captured.err and "before any media bytes" in captured.err
    assert not out.exists()


def test_unaccepted_licence_refuses_before_media_verification(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    manifest, licence, media_root, out = _write_case(tmp_path, accepted=False)

    def forbidden_verify(*args: object, **kwargs: object) -> tuple[ec.LocalSegment, ...]:
        raise AssertionError("media verification ran before licence acceptance")

    monkeypatch.setattr(ec, "verify_media", forbidden_verify)
    assert ec.main(_preflight_args(manifest, licence, media_root, out)) == 2
    assert "licence" in capsys.readouterr().err and not out.exists()


def test_successful_preflight_writes_a_work_order_not_a_measurement(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    manifest, licence, media_root, out = _write_case(tmp_path)
    assert ec.main(_preflight_args(manifest, licence, media_root, out)) == 0
    text = out.read_text()
    payload = json.loads(text)
    assert payload["schema"] == ec.WORK_ORDER_SCHEMA
    assert payload["preflight_status"] == "inputs-bound"
    assert payload["measurement_performed"] is False
    assert payload["local_only"]["contains_source_identifiers"] is True
    assert payload["local_only"]["do_not_commit_or_publish"] is True
    assert payload["verdict_boundary"]["writes_control_side"] is False
    assert payload["verdict_boundary"]["writes_verdict"] is False
    assert payload["verdict_boundary"]["factory_side_required_for_verdict"] is True
    assert payload["governance_binding"] == {
        "registration_evidence_bound": True,
        "licence_evidence_bound": True,
        "evidence_contents_copied": False,
        "accepts_credentials": False,
        "note": "hash binding only; the harness cannot prove the external acts themselves",
    }
    assert payload["pipeline_boundary"]["mapping"] == "akkas-2015-speed-dc"
    assert payload["pipeline_boundary"]["label_source"] == "probe"
    assert payload["pipeline_boundary"]["factory_side_checked_against_label_source"] is False
    rows = payload["segments"]
    assert isinstance(rows, list) and len(rows) == 1
    row = rows[0]
    assert isinstance(row, dict)
    assert row["media_sha256"] == MEDIA_SHA256
    assert row["byte_size"] == len(MEDIA_BYTES)
    assert "median_hal" not in payload and "duty_cycle_gap" not in payload
    assert str(tmp_path) not in text
    printed = capsys.readouterr().out
    assert "inputs bound" in printed and not any(ch.isdigit() for ch in printed)


def test_two_segments_may_share_one_video_file_and_it_is_hashed_once(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manifest, licence, media_root, out = _write_case(tmp_path)
    payload = json.loads(manifest.read_text())
    rows = payload["segments"]
    assert isinstance(rows, list)
    second = copy.deepcopy(rows[0])
    assert isinstance(second, dict)
    second["segment_id"] = "synthetic-segment-b"
    second["start_s"] = 2.0
    second["end_s"] = 4.0
    rows.append(second)
    manifest.write_text(json.dumps(payload))
    real_sha256_file = ec._sha256_file
    calls: list[Path] = []

    def counting_sha256_file(path: Path) -> str:
        calls.append(path)
        return real_sha256_file(path)

    monkeypatch.setattr(ec, "_sha256_file", counting_sha256_file)
    assert ec.main(_preflight_args(manifest, licence, media_root, out)) == 0
    written = json.loads(out.read_text())
    segments = written["segments"]
    assert isinstance(segments, list) and len(segments) == 2
    assert len([path for path in calls if path.name == "synthetic.mp4"]) == 1


def test_preflight_output_is_deterministic_for_identical_inputs(tmp_path: Path) -> None:
    manifest, licence, media_root, first = _write_case(tmp_path)
    second = tmp_path / "second-work-order.json"
    args = _preflight_args(manifest, licence, media_root, first)
    assert ec.main(args) == 0
    args[-1] = str(second)
    assert ec.main(args) == 0
    assert first.read_bytes() == second.read_bytes()


def test_preflight_refuses_a_hash_mismatch_after_governance(tmp_path: Path) -> None:
    manifest, licence, media_root, out = _write_case(tmp_path)
    media_file = media_root / "nested" / "synthetic.mp4"
    media_file.write_bytes(MEDIA_BYTES + b"x")
    assert ec.main(_preflight_args(manifest, licence, media_root, out)) == 2
    assert not out.exists()


def test_preflight_refuses_a_media_symlink_that_escapes_the_root(tmp_path: Path) -> None:
    manifest, licence, media_root, out = _write_case(tmp_path)
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(MEDIA_BYTES)
    media_file = media_root / "nested" / "synthetic.mp4"
    media_file.unlink()
    media_file.symlink_to(outside)
    assert ec.main(_preflight_args(manifest, licence, media_root, out)) == 2
    assert not out.exists()


def test_optional_factory_side_must_be_registered_and_label_compatible(tmp_path: Path) -> None:
    manifest, licence, media_root, out = _write_case(tmp_path)
    factory = tmp_path / "factory.json"
    side = {
        "corpus": "factory", "registered": True, "mapping": "akkas-2015-speed-dc",
        "label_source": "probe", "n_clips": 1, "median_hal": 3.0, "median_duty_cycle": 0.5,
    }
    factory.write_text(json.dumps(side))
    args = _preflight_args(manifest, licence, media_root, out)
    args.extend(["--factory-side", str(factory)])
    assert ec.main(args) == 0
    payload = json.loads(out.read_text())
    assert payload["pipeline_boundary"]["factory_side_checked_against_label_source"] is True

    out.unlink()
    side["label_source"] = "judge"
    factory.write_text(json.dumps(side))
    assert ec.main(args) == 2
    assert not out.exists()


def test_output_cannot_overwrite_or_impersonate_a_measurement_artifact(tmp_path: Path) -> None:
    manifest, licence, media_root, out = _write_case(tmp_path)
    protected = tmp_path / "ego4d_control_side.json"
    assert ec.main(_preflight_args(manifest, licence, media_root, protected)) == 2
    assert not protected.exists()

    assert ec.main(_preflight_args(manifest, licence, media_root, out)) == 0
    assert ec.main(_preflight_args(manifest, licence, media_root, out)) == 2

    in_results = ROOT / "results" / "synthetic-ego4d-work-order-test.json"
    assert ec.main(_preflight_args(manifest, licence, media_root, in_results)) == 2
    assert not in_results.exists()


def test_harness_has_no_network_decode_or_measurement_entry_points() -> None:
    tree = ast.parse((ROOT / "scripts" / "ego4d_control.py").read_text())
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imported.add(node.module.split(".", 1)[0])
    forbidden = {
        "urllib", "requests", "socket", "http", "subprocess", "cv2", "torch",
        "transformers", "ffmpeg", "numpy", "datasets", "huggingface_hub", "os",
    }
    assert imported.isdisjoint(forbidden)
    credential_reads = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr in {"environ", "getenv"}
    ]
    assert credential_reads == []


def test_work_order_language_cannot_be_read_as_control_evidence(tmp_path: Path) -> None:
    manifest, licence, media_root, out = _write_case(tmp_path)
    assert ec.main(_preflight_args(manifest, licence, media_root, out)) == 0
    payload = json.loads(out.read_text())
    assert "not a control-side measurement" in str(payload["what_this_is"])
    assert "UNTESTED" in str(payload["verdict_boundary"]["control_remains"])
