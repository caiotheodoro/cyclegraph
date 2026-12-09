"""Offline tests for the registered comparator preparation. No external asset is fetched."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import flow_arms  # noqa: E402
import measure_flow_gain_prior_methods as prior  # noqa: E402


def test_heldout_seeds_are_disjoint_from_every_committed_result_seed_list() -> None:
    committed = prior.committed_seed_values(ROOT)
    assert committed.isdisjoint(prior.HELDOUT_SEEDS)


def test_zero_motion_floor_returns_a_zero_field_or_none_on_bad_shape() -> None:
    first = np.zeros((4, 5), dtype=np.uint8)
    second = np.zeros((4, 5), dtype=np.uint8)
    field = flow_arms.ZeroMotion().flow(first, second)
    assert field is not None
    assert field.shape == (4, 5, 2)
    assert not field.any()
    assert flow_arms.ZeroMotion().flow(first, np.zeros((4, 6), dtype=np.uint8)) is None


def test_background_lock_reuses_the_constant_field_and_refuses_mismatch() -> None:
    first = np.zeros((3, 4), dtype=np.uint8)
    field = flow_arms.BackgroundLock((1.5, -2.0)).flow(first, first)
    assert field is not None
    assert np.all(field[:, :, 0] == np.float32(1.5))
    assert np.all(field[:, :, 1] == np.float32(-2.0))
    assert flow_arms.BackgroundLock((1.0, 0.0)).flow(first, first[:, :3]) is None


def test_oracle_fields_consumes_exactly_once_and_never_repairs_a_bad_shape() -> None:
    first = np.zeros((2, 3), dtype=np.uint8)
    exact = np.ones((2, 3, 2), dtype=np.float32)
    oracle = flow_arms.OracleFields([exact])
    assert oracle.flow(first, first) is not None
    assert oracle.flow(first, first) is None
    bad = flow_arms.OracleFields([np.ones((2, 2, 2), dtype=np.float32)])
    assert bad.flow(first, first) is None


def test_paired_bootstrap_resamples_the_same_indices_for_both_arms(
        monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[np.ndarray] = []

    class FakeRng:
        def integers(self, low: int, high: int, size: tuple[int, int]) -> np.ndarray:
            indices = np.arange(size[0] * size[1]).reshape(size) % high
            seen.append(indices)
            return indices

    monkeypatch.setattr(np.random, "default_rng", lambda seed: FakeRng())
    left = np.array([1.0, 2.0, 4.0])
    right = np.array([0.5, 0.5, 0.5])
    result = prior.paired_bootstrap_difference(left, right, B=8, seed=777)
    assert result["mean_difference"] == pytest.approx(1.8333)
    assert result["seed"] == 777
    assert len(seen) == 1


def test_measurement_refuses_without_the_freeze_tag(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(prior, "heldout_freeze_is_ancestor", lambda: False)
    assert prior.main([]) == 2
    assert "heldout-seeds-v1" in capsys.readouterr().err


def test_measurement_refuses_if_a_heldout_seed_already_appears(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(prior, "heldout_freeze_is_ancestor", lambda: True)
    monkeypatch.setattr(prior, "committed_seed_values", lambda: {1000, 3})
    assert prior.main([]) == 2


def test_check_mode_accepts_a_synthetic_schema_shaped_artifact(tmp_path: Path) -> None:
    artifact = tmp_path / "synthetic.json"
    artifact.write_text(json.dumps({
        "heldout_tag": "heldout-seeds-v1", "seeds": list(range(1000, 1020)),
        "arms": {"zero_motion": {}}, "paired_comparisons": {},
    }))
    assert prior.main(["--check", "--out", str(artifact)]) == 0


def test_check_mode_refuses_an_absent_outcome_as_preparation(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert prior.main(["--check", "--out", str(tmp_path / "none.json")]) == 2
    assert "preparation branches carry none" in capsys.readouterr().err


def test_fetch_script_is_shell_parseable_and_pins_every_external_input() -> None:
    script = ROOT / "scripts" / "fetch_comparators.sh"
    subprocess.run(["bash", "-n", str(script)], check=True)
    text = script.read_text()
    assert flow_arms.UNIMATCH_COMMIT in text
    assert flow_arms.COTRACKER_COMMIT in text
    assert flow_arms.GMFLOW_CHECKPOINT_SHA256 in text
    assert "sha256sum -c" in text
    assert "third_party" in (ROOT / ".gitignore").read_text()
