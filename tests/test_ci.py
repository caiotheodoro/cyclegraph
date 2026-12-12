"""CI shape checks for the validation and reproduction matrices."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text()


def test_validate_runs_on_both_operating_systems_and_both_timezones() -> None:
    assert "os: [ubuntu-latest, macos-latest]" in CI
    # GitHub retired the macos-14 runner image on 2026-11-02; a retired label cancels
    # before runner assignment and therefore is not validation evidence.
    assert "macos-14" not in CI
    assert "tz: [UTC, Asia/Tokyo]" in CI
    assert "TZ: ${{ matrix.tz }}" in CI
    assert 'run: date && python -c "import time; print(time.tzname)"' in CI
    assert "run: make validate" in CI


def test_semantic_replication_lane_never_claims_arbitrary_host_byte_reproduction() -> None:
    """The hosted replication lane is semantic numerical replication, not a byte gate (D119).

    Arbitrary heterogeneous-host byte equality is falsified for this stack: hosted runners
    are uncontrolled heterogeneous x86_64 hardware. The honest shape is a semantic lane that
    compares against the governed contract and uploads its machine-readable report, with
    byte equality recorded as provenance only. The lane must not be named or shaped as a
    byte-reproduction gate, and nothing may weaken it silently with continue-on-error.
    """
    assert "  reproduce:" not in CI
    section = CI.split("  replicate-semantic:", 1)[1]
    assert "runs-on: ubuntu-latest" in section
    assert "macos-latest" not in section
    assert "TZ: Asia/Tokyo" in section
    assert "Dockerfile.reproduce" in section
    assert "exposure,estimation,flow" not in section
    assert "download.pytorch.org/whl/cpu" not in section
    assert "run: make replicate-semantic" in section
    assert "run: make reproduce" not in section
    assert "actions/upload-artifact@v4" in section
    assert "semantic_replication_report.json" in section
    assert "replication/semantic/*/semantic_replication_report.json" in section
    assert "if: always()" in section
    assert "byte equality is recorded" in CI or "byte-equality" in CI
    assert "continue-on-error" not in CI


def test_validate_macos_lane_exercises_the_reproduce_platform_refusal() -> None:
    """The macOS validate lane runs the suite that probes the Darwin-shaped refusal, so the
    platform scope of reproduction is tested on macOS rather than merely undocumented."""
    validate_section = CI.split("  replicate-semantic:", 1)[0]
    assert "macos-latest" in validate_section
    assert "run: make validate" in validate_section
    reproduce_tests = (ROOT / "tests" / "test_reproduce.py").read_text()
    assert "Darwin" in reproduce_tests
    assert "runtime_refusals" in reproduce_tests


def test_semantic_replication_lane_caches_torch_hub_weights() -> None:
    section = CI.split("  replicate-semantic:", 1)[1]
    assert "uses: actions/cache@v4" in section
    assert "path: ~/.cache/cyclegraph/torch" in section
    assert "torch-hub-" in section
