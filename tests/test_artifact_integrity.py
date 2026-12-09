"""Artifact-write integrity for the measurement pipeline's operational outputs.

These tests use synthetic fixture bytes only. They do not open a corpus shard, decode video,
or measure anything; the behaviour under test is whether a failed write can leave a partial
artifact at a final path.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_clip_manifest  # noqa: E402
import build_signal  # noqa: E402
import compare_rates  # noqa: E402
import draw_sample  # noqa: E402
import roll_up_claims  # noqa: E402
import run_detector  # noqa: E402
import run_labeller  # noqa: E402
from artifact_io import (  # noqa: E402
    MalformedJsonlError,
    atomic_output,
    atomic_output_bytes,
    atomic_write_bytes,
    atomic_write_text,
)

from cyclegraph.corpus.draw import DRAW_SEED, stratified_draw  # noqa: E402
from cyclegraph.corpus.manifest import MetadataRow  # noqa: E402
from cyclegraph.corpus.sampling import sample_times  # noqa: E402
from cyclegraph.models import FrameSignal  # noqa: E402


def test_atomic_write_text_preserves_the_exact_successful_bytes(tmp_path: Path) -> None:
    payload = '{"row": 1, "unit": "mm/s"}\n{"row": 2, "label": "π"}\n'
    target = tmp_path / "artifact.jsonl"
    atomic_write_text(target, payload)
    assert target.read_bytes() == payload.encode()


def test_atomic_output_streams_rows_without_changing_their_bytes(tmp_path: Path) -> None:
    rows = [json.dumps({"clip": "c", "t_s": t / 4}) + "\n" for t in range(5)]
    target = tmp_path / "frequency.jsonl"
    with atomic_output(target) as handle:
        for row in rows:
            handle.write(row)
    assert target.read_bytes() == "".join(rows).encode()


def test_a_write_time_failure_leaves_the_prior_complete_artifact_in_place(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Inject the failure after bytes have reached the temporary file, before rename."""
    target = tmp_path / "verdict.json"
    before = b'{"status": "UNTESTED"}\n'
    target.write_bytes(before)

    def fail_fsync(fd: int) -> None:
        raise RuntimeError(f"injected fsync failure on {fd}")

    monkeypatch.setattr(os, "fsync", fail_fsync)
    with pytest.raises(RuntimeError, match="injected fsync failure"):
        atomic_write_text(target, b'{"status": "HOLDS"}\n'.decode())
    assert target.read_bytes() == before
    assert not list(tmp_path.glob(".verdict.json.*.tmp"))


def test_atomic_write_bytes_preserves_the_exact_successful_bytes(tmp_path: Path) -> None:
    payload = b"\x00joblib-like-binary\xff\nnot-json"
    target = tmp_path / "probe.bin"
    atomic_write_bytes(target, payload)
    assert target.read_bytes() == payload


def test_a_binary_write_failure_leaves_the_prior_complete_artifact_in_place(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "probe.bin"
    before = b"previous fitted head"
    target.write_bytes(before)

    def fail_fsync(fd: int) -> None:
        raise RuntimeError(f"injected fsync failure on {fd}")

    monkeypatch.setattr(os, "fsync", fail_fsync)
    with pytest.raises(RuntimeError, match="injected fsync failure"):
        atomic_write_bytes(target, b"replacement fitted head")
    assert target.read_bytes() == before
    assert not list(tmp_path.glob(".probe.bin.*.tmp"))


def test_an_exception_inside_a_binary_write_leaves_no_partial_final_file(tmp_path: Path) -> None:
    target = tmp_path / "probe.bin"
    with pytest.raises(ValueError, match="controlled"), atomic_output_bytes(target) as handle:
        handle.write(b"partial")
        raise ValueError("controlled")
    assert not target.exists()
    assert not list(tmp_path.glob(".probe.bin.*.tmp"))


def test_an_exception_inside_a_streaming_jsonl_write_leaves_no_partial_final_file(
        tmp_path: Path) -> None:
    target = tmp_path / "hal.jsonl"
    before = b'{"complete": true}\n'
    target.write_bytes(before)
    with pytest.raises(ValueError, match="controlled"), atomic_output(target) as handle:
        handle.write('{"partial": true}\n')
        raise ValueError("controlled")
    assert target.read_bytes() == before
    assert not list(tmp_path.glob(".hal.jsonl.*.tmp"))


def test_a_failed_write_to_a_new_path_leaves_no_final_or_temporary_file(
        tmp_path: Path) -> None:
    target = tmp_path / "new.jsonl"
    with pytest.raises(ValueError, match="controlled"), atomic_output(target) as handle:
        handle.write('{"partial": true}\n')
        raise ValueError("controlled")
    assert not target.exists()
    assert not list(tmp_path.glob(".new.jsonl.*.tmp"))


def _draw_rows() -> list[MetadataRow]:
    """The smallest synthetic frame that clears the registered D019 floor exactly."""
    return [MetadataRow(
        factory_id=f"factory_{factory:03d}", worker_id=f"worker_{worker:03d}", clip_index=clip,
        shard="synthetic.tar", byte_start=1, byte_end=2, duration_s=90.0,
        fps=30.0, width=1920, height=1080, codec="h265")
        for factory in range(1, 6) for worker in range(1, 11) for clip in range(4)]


def _write_manifest(path: Path, rows: list[MetadataRow]) -> None:
    path.write_text("".join(json.dumps(asdict(row)) + "\n" for row in rows))


def test_draw_sample_successful_jsonl_bytes_are_the_canonical_serialization(
        tmp_path: Path) -> None:
    rows = _draw_rows()
    manifest = tmp_path / "manifest.jsonl"
    _write_manifest(manifest, rows)
    out = tmp_path / "draw"
    assert draw_sample.main([
        "--manifest", str(manifest), "--arm", "B", "--factory-allocation", "equal",
        "--worker-allocation", "equal", "--out-dir", str(out)]) == 0
    expected = stratified_draw(rows, n=200, seed=DRAW_SEED, factory_allocation="equal",
                               worker_allocation="equal").rows
    expected_body = "".join(json.dumps(asdict(row), sort_keys=True) + "\n"
                            for row in expected)
    assert (out / "clips_arm_b.jsonl").read_bytes() == expected_body.encode()


def test_draw_sample_failure_does_not_replace_either_complete_output(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows = _draw_rows()
    manifest = tmp_path / "manifest.jsonl"
    _write_manifest(manifest, rows)
    out = tmp_path / "draw"
    out.mkdir()
    clips_before = b"previous complete clips\n"
    record_before = b'{"previous": "complete draw record"}\n'
    (out / "clips_arm_b.jsonl").write_bytes(clips_before)
    (out / "draw_arm_b.json").write_bytes(record_before)

    def fail_fsync(fd: int) -> None:
        raise RuntimeError(f"injected fsync failure on {fd}")

    monkeypatch.setattr(os, "fsync", fail_fsync)
    with pytest.raises(RuntimeError, match="injected fsync failure"):
        draw_sample.main([
            "--manifest", str(manifest), "--arm", "B", "--factory-allocation", "equal",
            "--worker-allocation", "equal", "--out-dir", str(out)])
    assert (out / "clips_arm_b.jsonl").read_bytes() == clips_before
    assert (out / "draw_arm_b.json").read_bytes() == record_before
    assert not list(out.glob(".clips_arm_b.jsonl.*.tmp"))
    assert not list(out.glob(".draw_arm_b.json.*.tmp"))


def test_placeholder_signal_write_failure_preserves_the_prior_complete_pair(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The D064 failure shape: validation/serialization fails after output writing began.

    `--record-not-attempted` is a complete-file writer, not one of the resumable append-only
    streams, so neither final JSONL file may be truncated or partially replaced.
    """
    rows = _draw_rows()[:2]
    manifest = tmp_path / "manifest.jsonl"
    _write_manifest(manifest, rows)
    out = tmp_path / "out"
    out.mkdir()
    signals_before = b'{"status": "not_attempted"}\n'
    speeds_before = b'{"status": "no_detector"}\n'
    (out / "frame_signal.jsonl").write_bytes(signals_before)
    (out / "hand_speed.jsonl").write_bytes(speeds_before)

    real_dump = FrameSignal.model_dump_json
    calls = 0

    def fail_second_dump(self: FrameSignal) -> str:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("controlled serialization failure")
        return real_dump(self)

    monkeypatch.setattr(FrameSignal, "model_dump_json", fail_second_dump)
    with pytest.raises(RuntimeError, match="controlled serialization failure"):
        build_signal.main([
            "--manifest", str(manifest), "--detections", "/dev/null", "--labels", "/dev/null",
            "--record-not-attempted", "--out-dir", str(out),
            "--corpus-rev", "3e5f87c88c54ce8343865d8e2a8c171f18385a05",
        ])
    assert (out / "frame_signal.jsonl").read_bytes() == signals_before
    assert (out / "hand_speed.jsonl").read_bytes() == speeds_before
    assert not list(out.glob(".frame_signal.jsonl.*.tmp"))
    assert not list(out.glob(".hand_speed.jsonl.*.tmp"))


def test_append_only_manifest_resume_boundary_is_exact_shard_name_presence(
        tmp_path: Path) -> None:
    """The manifest writer's documented unit is not whole-file atomicity.

    One visible row names its shard as scanned; a shard with no visible row is scanned again.
    The implementation reduces ordinary intra-block tearing by buffering one shard's rows,
    but the frozen schema has no completion marker, so this test pins the resume predicate
    rather than pretending a partial block can be proven complete.
    """
    path = tmp_path / "clips.jsonl"
    rows = _draw_rows()[:2]
    path.write_text(json.dumps(asdict(rows[0])) + "\n")
    assert build_clip_manifest._scanned(path) == {rows[0].shard}
    assert rows[1].shard == rows[0].shard  # the fixture varies clips, not shard names

    other = dict(asdict(rows[0]))
    other["shard"] = "other.tar"
    path.write_text(json.dumps(other) + "\n")
    assert build_clip_manifest._scanned(path) == {"other.tar"}


def test_append_only_detector_resume_rewrite_failure_preserves_the_original_file(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The detector's append output is intentionally incremental; its resume rewrite is not.

    Complete clips stay byte-for-byte in place when dropping a partial clip fails. This is the
    exact boundary documented on the streaming writer: a partial clip is recognised by row
    count and dropped wholesale on the next run, but that wholesale cleanup is atomic.
    """
    path = tmp_path / "detections.jsonl"
    rows = [{"clip_id": "complete", "n": n} for n in range(2)]
    rows += [{"clip_id": "partial", "n": 0}]
    body = "".join(json.dumps(row) + "\n" for row in rows)
    path.write_text(body)

    def fail_write(target: Path, text: str, *, encoding: str = "utf-8") -> None:
        raise RuntimeError(f"controlled rewrite failure for {target.name}: {len(text)}")

    monkeypatch.setattr(run_detector, "atomic_write_text", fail_write)
    with pytest.raises(RuntimeError, match="controlled rewrite failure"):
        run_detector.drop_partial_clips(path, {"partial"})
    assert path.read_bytes() == body.encode()


def test_append_only_detector_resume_rewrite_successful_bytes_are_exact(
        tmp_path: Path) -> None:
    path = tmp_path / "detections.jsonl"
    complete = [{"clip_id": "complete", "n": n} for n in range(2)]
    partial = [{"clip_id": "partial", "n": 0}]
    path.write_text("".join(json.dumps(row) + "\n" for row in complete + partial))
    assert run_detector.drop_partial_clips(path, {"partial"}) == 2
    assert path.read_bytes() == "".join(json.dumps(row) + "\n" for row in complete).encode()


def _compare_rates_fixture(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    """One synthetic clip with complete probe labels at both registered comparison rates."""
    row = _draw_rows()[0]
    manifest = tmp_path / "manifest.jsonl"
    _write_manifest(manifest, [row])
    cid = f"{row.factory_id}/{row.worker_id}/{row.clip_index:06d}"
    labels: dict[float, Path] = {}
    for rate in (4.0, 8.0):
        path = tmp_path / f"labels_{rate:g}hz.jsonl"
        labels[rate] = path
        body = "".join(json.dumps({
            "clip_id": cid,
            "t_s": t_s,
            "manipulation": int(t_s * rate) % 2 == 0,
        }) + "\n" for t_s in sample_times(row.duration_s, fps_sampled=rate))
        path.write_text(body)
    out = tmp_path / "h1b.json"
    return manifest, labels[4.0], labels[8.0], out


def test_compare_rates_successful_verdict_bytes_are_stable(tmp_path: Path) -> None:
    manifest, four, eight, out = _compare_rates_fixture(tmp_path)
    argv = ["--manifest", str(manifest), "--labels-4hz", str(four),
            "--labels-8hz", str(eight), "--out", str(out)]
    assert compare_rates.main(argv) == 0
    first = out.read_bytes()
    assert json.loads(first)["claim"] == "H1b"
    assert compare_rates.main(argv) == 0
    assert out.read_bytes() == first
    assert not list(tmp_path.glob(".h1b.json.*.tmp"))


def test_compare_rates_write_failure_preserves_the_prior_verdict(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manifest, four, eight, out = _compare_rates_fixture(tmp_path)
    before = b'{"claim": "H1b", "status": "UNTESTED"}\n'
    out.write_bytes(before)

    def fail_fsync(fd: int) -> None:
        raise RuntimeError(f"injected fsync failure on {fd}")

    monkeypatch.setattr(os, "fsync", fail_fsync)
    with pytest.raises(RuntimeError, match="injected fsync failure"):
        compare_rates.main(["--manifest", str(manifest), "--labels-4hz", str(four),
                            "--labels-8hz", str(eight), "--out", str(out)])
    assert out.read_bytes() == before
    assert not list(tmp_path.glob(".h1b.json.*.tmp"))


def _roll_up_fixture(out_dir: Path) -> None:
    out_dir.mkdir()
    for name, status in (("h1a", "HOLDS"), ("h1b", "HOLDS"), ("h2a", "FAILED")):
        (out_dir / f"{name}.json").write_text(json.dumps({"status": status}) + "\n")


def test_roll_up_claims_successful_verdict_bytes_are_stable(tmp_path: Path) -> None:
    out_dir = tmp_path / "pilot"
    _roll_up_fixture(out_dir)
    argv = ["--dir", str(out_dir)]
    assert roll_up_claims.main(argv) == 0
    h1 = (out_dir / "h1.json").read_bytes()
    h2 = (out_dir / "h2.json").read_bytes()
    assert json.loads(h1)["status"] == "HOLDS"
    assert json.loads(h2)["status"] == "FAILED"
    assert roll_up_claims.main(argv) == 0
    assert (out_dir / "h1.json").read_bytes() == h1
    assert (out_dir / "h2.json").read_bytes() == h2
    assert not list(out_dir.glob(".h1.json.*.tmp"))
    assert not list(out_dir.glob(".h2.json.*.tmp"))


def test_roll_up_claims_write_failure_preserves_prior_verdicts(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    out_dir = tmp_path / "pilot"
    _roll_up_fixture(out_dir)
    h1_before = b'{"claim": "H1", "status": "UNTESTED"}\n'
    h2_before = b'{"claim": "H2", "status": "UNTESTED"}\n'
    (out_dir / "h1.json").write_bytes(h1_before)
    (out_dir / "h2.json").write_bytes(h2_before)

    def fail_fsync(fd: int) -> None:
        raise RuntimeError(f"injected fsync failure on {fd}")

    monkeypatch.setattr(os, "fsync", fail_fsync)
    with pytest.raises(RuntimeError, match="injected fsync failure"):
        roll_up_claims.main(["--dir", str(out_dir)])
    assert (out_dir / "h1.json").read_bytes() == h1_before
    assert (out_dir / "h2.json").read_bytes() == h2_before
    assert not list(out_dir.glob(".h1.json.*.tmp"))
    assert not list(out_dir.glob(".h2.json.*.tmp"))


def test_a_torn_detector_row_is_outside_the_automatic_resume_boundary(tmp_path: Path) -> None:
    path = tmp_path / "detections.jsonl"
    body = '{"clip_id": "complete"}\n{"clip_id": "partia'
    path.write_text(body)
    with pytest.raises(MalformedJsonlError, match="outside the automatic resume boundary"):
        run_detector.rows_per_clip(path)
    assert path.read_bytes() == body.encode()


def test_a_torn_labeller_row_is_outside_the_automatic_resume_boundary(tmp_path: Path) -> None:
    path = tmp_path / "labels.jsonl"
    body = '{"clip_id": "complete", "t_s": 0.0}\n{"clip_id": "partia'
    path.write_text(body)
    with pytest.raises(MalformedJsonlError, match="outside the automatic resume boundary"):
        run_labeller.rate_of(path)
    with pytest.raises(MalformedJsonlError, match="outside the automatic resume boundary"):
        run_labeller.rows_per_clip(path)
    assert path.read_bytes() == body.encode()


def test_a_torn_manifest_row_is_outside_the_automatic_resume_boundary(tmp_path: Path) -> None:
    path = tmp_path / "clips.jsonl"
    body = '{"shard": "complete.tar"}\n{"shard": "partia'
    path.write_text(body)
    with pytest.raises(MalformedJsonlError, match="outside the automatic resume boundary"):
        build_clip_manifest._scanned(path)
    assert path.read_bytes() == body.encode()
