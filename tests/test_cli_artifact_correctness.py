"""Regression tests for the round-82 CLI and artifact correctness corrections.

These tests use missing or empty synthetic inputs only. They do not open a corpus shard,
decode video, or measure exposure; they pin failure behaviour at the pipeline boundary.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_clip_manifest  # noqa: E402


def test_run_detector_missing_manifest_refuses_without_a_traceback(tmp_path: Path) -> None:
    missing = tmp_path / "absent-manifest.jsonl"
    out = subprocess.run(
        [sys.executable, "scripts/run_detector.py", "--manifest", str(missing)],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    combined = out.stdout + out.stderr
    assert out.returncode == 2
    assert "REFUSING: the detector consumes the clip manifest" in out.stderr
    assert str(missing) in out.stderr
    assert "Traceback" not in combined


def test_manual_reference_pool_missing_inputs_refuses_without_a_traceback(
        tmp_path: Path) -> None:
    out = subprocess.run(
        [sys.executable, "scripts/measure_manual_reference.py", "pool", "--check",
         "--work", str(tmp_path)],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    combined = out.stdout + out.stderr
    assert out.returncode == 2
    assert "REFUSING: pool consumes records earlier manual-reference steps write." in out.stderr
    assert "census.json" in out.stderr
    assert "Traceback" not in combined


def _manual_reference_work(tmp_path: Path) -> Path:
    work = tmp_path / "visor_work"
    (work / "records").mkdir(parents=True)
    (work / "census.json").write_text(json.dumps({
        "videos": {"P01_001": {"split": "train", "annotation_bytes": 1}},
        "probe_arm": ["P01_001"],
        "draw_seed": 20261204,
        "frame_mapping_sha256": "0" * 64,
        "frame_mapping_bytes": 1,
    }))
    return work


def _run_manual_pool_and_assert_tracked_unchanged(work: Path) -> subprocess.CompletedProcess[str]:
    tracked = ROOT / "results" / "visor_manual_reference.json"
    before = tracked.read_bytes()
    before_hash = hashlib.sha256(before).hexdigest()
    result = subprocess.run(
        [sys.executable, "scripts/measure_manual_reference.py", "pool", "--work", str(work)],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    after = tracked.read_bytes()
    assert result.returncode == 2
    assert after == before
    assert hashlib.sha256(after).hexdigest() == before_hash
    assert "REFUSING: pool inputs contain no sufficient measurement population." in result.stderr
    assert "nothing was written" in result.stderr
    assert "Traceback" not in result.stdout + result.stderr
    return result


def test_manual_reference_pool_empty_records_refuses_and_preserves_tracked_bytes(
        tmp_path: Path) -> None:
    """The round-82 verifier probe: nonempty census/probe draw, empty records directory."""
    work = _manual_reference_work(tmp_path)
    result = _run_manual_pool_and_assert_tracked_unchanged(work)
    assert "records/ contains no census records" in result.stderr


def test_manual_reference_pool_zero_annotated_probe_rows_preserves_tracked_bytes(
        tmp_path: Path) -> None:
    work = _manual_reference_work(tmp_path)
    (work / "records" / "census_P01_001.json").write_text(json.dumps({
        "video": "P01_001", "participant": "P01", "split": "train", "rows": [],
    }))
    result = _run_manual_pool_and_assert_tracked_unchanged(work)
    assert "the census records contain zero annotated samples" in result.stderr
    assert "the probe-arm census records contain zero annotated samples" in result.stderr


def test_manual_reference_pool_zero_scored_probe_samples_preserves_tracked_bytes(
        tmp_path: Path) -> None:
    work = _manual_reference_work(tmp_path)
    (work / "records" / "census_P01_001.json").write_text(json.dumps({
        "video": "P01_001", "participant": "P01", "split": "train",
        "rows": [{"name": "frame_0000000001.jpg", "manual": True, "manual_nota": True,
                  "manual_nohand": True, "detector": True, "probe": None}],
    }))
    result = _run_manual_pool_and_assert_tracked_unchanged(work)
    assert "the probe-arm records contain zero scored probe samples" in result.stderr


def test_zero_clip_manifest_floor_fails_closed_instead_of_vacuously_passing() -> None:
    empty = dict(build_clip_manifest.pilot_gate_rows(
        n_clips=0, n_workers=0, long_enough=0, failures=[]))
    assert empty["manifest built"] is False
    assert empty["clips clear the 60 s floor"] is False

    nonempty = dict(build_clip_manifest.pilot_gate_rows(
        n_clips=2, n_workers=5, long_enough=2, failures=[]))
    assert nonempty["clips clear the 60 s floor"] is True


def test_probe_decode_empty_manifest_fails_closed_and_writes_no_artifact(
        tmp_path: Path) -> None:
    manifest = tmp_path / "empty.jsonl"
    manifest.write_text("")
    out = tmp_path / "decode_probe.json"
    result = subprocess.run(
        [sys.executable, "scripts/probe_decode.py", "--manifest", str(manifest),
         "--out", str(out)],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2
    assert "E2's decode gate has no pair denominator" in result.stderr
    assert "Traceback" not in result.stdout + result.stderr
    assert not out.exists()


def _write_nonempty_one_clip_manifest(path: Path) -> str:
    row = {
        "factory_id": "factory_001", "worker_id": "worker_001", "clip_index": 1,
        "shard": "synthetic", "byte_start": 0, "byte_end": 1,
        "duration_s": 1.0, "fps": 30.0, "width": 2, "height": 2, "codec": "h264",
    }
    path.write_text(json.dumps(row) + "\n")
    return "factory_001/worker_001/000001"


def _detection_rows(clip_id: str, count: int) -> str:
    return "".join(json.dumps({"clip_id": clip_id, "t_s": i * 0.25, "boxes": []}) + "\n"
                    for i in range(count))


def test_count_conflicts_zero_detection_rows_prints_fail_and_exits_nonzero(
        tmp_path: Path) -> None:
    """The round-82 verifier probe: a valid nonempty manifest and zero detections."""
    manifest = tmp_path / "manifest.jsonl"
    _write_nonempty_one_clip_manifest(manifest)
    labels = tmp_path / "labels.jsonl"
    detections = tmp_path / "detections.jsonl"
    labels.write_text("")
    detections.write_text("")
    out = tmp_path / "conflicts.json"
    result = subprocess.run(
        [sys.executable, "scripts/count_conflicts.py", "--manifest", str(manifest),
         "--labels", str(labels), "--detections", str(detections), "--out", str(out)],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2
    assert "FAIL  detections cover the manifest's sample plan (0 rows against 3 planned)" in (
        result.stdout)
    payload = json.loads(out.read_text())
    assert payload["planned_samples"] == 3
    assert payload["covers_the_plan"] is False
    assert payload["dropped_rate_of_samples"] is None


def test_count_conflicts_incomplete_coverage_exits_nonzero_but_complete_coverage_passes(
        tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.jsonl"
    clip = _write_nonempty_one_clip_manifest(manifest)
    labels = tmp_path / "labels.jsonl"
    labels.write_text("")

    incomplete = tmp_path / "incomplete.jsonl"
    incomplete.write_text(_detection_rows(clip, 1))
    incomplete_out = tmp_path / "incomplete-conflicts.json"
    failed = subprocess.run(
        [sys.executable, "scripts/count_conflicts.py", "--manifest", str(manifest),
         "--labels", str(labels), "--detections", str(incomplete), "--out", str(incomplete_out)],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert failed.returncode == 2
    assert "FAIL  detections cover the manifest's sample plan (1 rows against 3 planned)" in (
        failed.stdout)
    assert json.loads(incomplete_out.read_text())["covers_the_plan"] is False

    complete = tmp_path / "complete.jsonl"
    complete.write_text(_detection_rows(clip, 3))
    complete_out = tmp_path / "complete-conflicts.json"
    passed = subprocess.run(
        [sys.executable, "scripts/count_conflicts.py", "--manifest", str(manifest),
         "--labels", str(labels), "--detections", str(complete), "--out", str(complete_out)],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert passed.returncode == 0
    assert "PASS  detections cover the manifest's sample plan (3 rows against 3 planned)" in (
        passed.stdout)
    assert json.loads(complete_out.read_text())["covers_the_plan"] is True


def test_count_conflicts_empty_manifest_fails_closed_and_writes_no_artifact(
        tmp_path: Path) -> None:
    manifest = tmp_path / "empty.jsonl"
    manifest.write_text("")
    out = tmp_path / "conflicts.json"
    result = subprocess.run(
        [sys.executable, "scripts/count_conflicts.py", "--manifest", str(manifest),
         "--out", str(out)],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2
    assert "a conflict count over nothing" in result.stderr
    assert "Traceback" not in result.stdout + result.stderr
    assert not out.exists()


def test_signal_placeholders_empty_manifest_fail_closed_and_write_no_empty_pair(
        tmp_path: Path) -> None:
    manifest = tmp_path / "empty.jsonl"
    manifest.write_text("")
    out_dir = tmp_path / "out"
    result = subprocess.run(
        [sys.executable, "scripts/build_signal.py", "--record-not-attempted",
         "--manifest", str(manifest), "--detections", str(tmp_path / "d.jsonl"),
         "--labels", str(tmp_path / "l.jsonl"), "--out-dir", str(out_dir)],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2
    assert "placeholder records over nothing" in result.stderr
    assert "Traceback" not in result.stdout + result.stderr
    assert not (out_dir / "frame_signal.jsonl").exists()
    assert not (out_dir / "hand_speed.jsonl").exists()


MEASUREMENT_ARTIFACT_SCRIPTS = (
    "scripts/bench_flow.py",
    "scripts/count_conflicts.py",
    "scripts/measure_a14_floor.py",
    "scripts/measure_bootstrap_coverage.py",
    "scripts/measure_epic_instrument.py",
    "scripts/measure_egomotion_parametric.py",
    "scripts/measure_flow_gain.py",
    "scripts/measure_flow_gain_controls.py",
    "scripts/measure_flow_gain_seeds.py",
    "scripts/measure_flow_gain_sparse.py",
    "scripts/measure_flow_gain_v2.py",
    "scripts/measure_h1a_null.py",
    "scripts/measure_manual_reference.py",
    "scripts/measure_visor_alignment_power.py",
    "scripts/power_controls.py",
    "scripts/probe_access.py",
    "scripts/probe_decode.py",
    "scripts/summarise_seed_intervals.py",
    "scripts/train_probe.py",
)


def test_complete_measurement_artifacts_have_no_direct_write_text_path() -> None:
    offenders: list[str] = []
    for relative in MEASUREMENT_ARTIFACT_SCRIPTS:
        for line_number, line in enumerate((ROOT / relative).read_text().splitlines(), 1):
            if ".write_text(" in line:
                offenders.append(f"{relative}:{line_number}")
    assert offenders == []


def test_each_complete_measurement_writer_uses_the_atomic_boundary() -> None:
    missing = [relative for relative in MEASUREMENT_ARTIFACT_SCRIPTS
               if "atomic_write_text" not in (ROOT / relative).read_text()]
    assert missing == []


def test_no_script_bypasses_the_atomic_single_file_write_boundary() -> None:
    offenders: list[str] = []
    for path in sorted((ROOT / "scripts").rglob("*.py")):
        for line_number, line in enumerate(path.read_text().splitlines(), 1):
            if ".write_text(" in line or ".write_bytes(" in line or "shutil.copyfile(" in line:
                offenders.append(f"{path.relative_to(ROOT)}:{line_number}")
    assert offenders == []


def test_validate_includes_the_deterministic_ruff_gate() -> None:
    makefile = (ROOT / "Makefile").read_text()
    validate = next(line for line in makefile.splitlines() if line.startswith("validate:"))
    lint = next(line for line in makefile.splitlines() if line.startswith("lint:"))
    assert " lint" in validate
    assert "Deterministic syntax/artifact-correctness lint surface" in lint
    assert "python3 -m ruff check --select E4,E7,E9,F src scripts tests" in makefile
