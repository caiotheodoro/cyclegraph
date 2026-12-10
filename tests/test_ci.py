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
    assert "run: make validate" in CI


def test_reproduce_is_pinned_to_linux_and_uses_the_container_dependency_image() -> None:
    """Exact reproduction is a Linux x86_64 container job (D115, D116).

    PyTorch publishes no +cpu macOS wheel, so macOS torch reports a version string the
    protected artifact does not embed, and the byte comparison is impossible before
    numerics. The honest shape is a pinned lane plus refusal tests that run on macOS in
    the validate job, never a silently absent or green-by-luck lane. The host must not
    install the numerical flow stack: those dependencies belong inside Dockerfile.reproduce.
    """
    reproduce_section = CI.split("  reproduce:", 1)[1]
    assert "runs-on: ubuntu-latest" in reproduce_section
    assert "macos-latest" not in reproduce_section
    assert "TZ: Asia/Tokyo" in reproduce_section
    assert "Dockerfile.reproduce" in reproduce_section
    assert "exposure,estimation,flow" not in reproduce_section
    assert "download.pytorch.org/whl/cpu" not in reproduce_section
    assert "run: make reproduce" in reproduce_section
    assert "continue-on-error" not in CI


def test_validate_macos_lane_exercises_the_reproduce_platform_refusal() -> None:
    """The macOS validate lane runs the suite that probes the Darwin-shaped refusal, so the
    platform scope of reproduction is tested on macOS rather than merely undocumented."""
    validate_section = CI.split("  reproduce:", 1)[0]
    assert "macos-latest" in validate_section
    assert "run: make validate" in validate_section
    reproduce_tests = (ROOT / "tests" / "test_reproduce.py").read_text()
    assert "Darwin" in reproduce_tests
    assert "runtime_refusals" in reproduce_tests


def test_reproduce_caches_torch_hub_weights() -> None:
    reproduce_section = CI.split("  reproduce:", 1)[1]
    assert "uses: actions/cache@v4" in reproduce_section
    assert "path: ~/.cache/cyclegraph/torch" in reproduce_section
    assert "torch-hub-" in reproduce_section
