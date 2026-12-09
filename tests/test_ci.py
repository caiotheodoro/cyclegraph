"""CI shape checks for the validation and reproduction matrices."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text()


def test_validate_runs_on_both_operating_systems_and_both_timezones() -> None:
    assert "os: [ubuntu-latest, macos-14]" in CI
    assert "tz: [UTC, Asia/Tokyo]" in CI
    assert "TZ: ${{ matrix.tz }}" in CI
    assert "run: make validate" in CI


def test_reproduce_runs_on_both_operating_systems_with_the_flow_extra() -> None:
    assert "reproduce:" in CI
    assert "TZ: Asia/Tokyo" in CI
    assert "exposure,estimation,flow" in CI
    assert "download.pytorch.org/whl/cpu" in CI
    assert "run: make reproduce" in CI
    assert "continue-on-error" not in CI


def test_reproduce_caches_torch_hub_weights() -> None:
    reproduce_section = CI.split("  reproduce:", 1)[1]
    assert "uses: actions/cache@v4" in reproduce_section
    assert "path: ~/.cache/torch/hub/checkpoints" in reproduce_section
    assert "torch-hub-" in reproduce_section
