"""Regression tests for the round-82 CLI and artifact correctness corrections.

These tests use missing or empty synthetic inputs only. They do not open a corpus shard,
decode video, or measure exposure; they pin failure behaviour at the pipeline boundary.
"""

from __future__ import annotations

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
    "scripts/measure_flow_gain.py",
    "scripts/measure_flow_gain_controls.py",
    "scripts/measure_flow_gain_seeds.py",
    "scripts/measure_flow_gain_sparse.py",
    "scripts/measure_flow_gain_v2.py",
    "scripts/measure_h1a_null.py",
    "scripts/measure_manual_reference.py",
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


def test_validate_includes_the_pyflakes_only_ruff_gate() -> None:
    makefile = (ROOT / "Makefile").read_text()
    validate = next(line for line in makefile.splitlines() if line.startswith("validate:"))
    lint = next(line for line in makefile.splitlines() if line.startswith("lint:"))
    assert " lint" in validate
    assert "Pyflakes rules only" in lint
    assert "python3 -m ruff check --select F ." in makefile
