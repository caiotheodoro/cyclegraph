"""Offline tests for the registered comparator preparation. No external asset is fetched."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import TracebackType
from typing import Any, Literal

import numpy as np
import numpy.typing as npt
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import flow_arms  # noqa: E402
import measure_flow_gain_prior_methods as prior  # noqa: E402
from measure_flow_gain_sparse import KLT_ARMS  # noqa: E402

from cyclegraph.signal.ports import HandBox  # noqa: E402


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


def _freeze_details() -> dict[str, str]:
    return {"ref": prior.HELDOUT_TAG_REF, "object_sha": "0" * 40,
            "target_commit": "1" * 40}


def _git(repo: Path, *args: str, input_text: str | None = None) -> str:
    result = subprocess.run(["git", *args], cwd=repo, input=input_text, text=True,
                            capture_output=True, check=True)
    return result.stdout.strip()


def _freeze_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.name", "offline test")
    _git(repo, "config", "user.email", "offline@example.invalid")
    (repo / "file.txt").write_text("base\n")
    _git(repo, "add", "file.txt")
    _git(repo, "commit", "-qm", "base")
    return repo


def test_freeze_gate_accepts_the_exact_annotated_tag_object(tmp_path: Path) -> None:
    repo = _freeze_repo(tmp_path)
    target = _git(repo, "rev-parse", "HEAD")
    _git(repo, "tag", "-a", "-m", "registered freeze", prior.HELDOUT_TAG)
    freeze = prior.heldout_freeze_tag(repo)
    assert freeze is not None
    assert freeze["ref"] == prior.HELDOUT_TAG_REF
    assert freeze["target_commit"] == target
    assert len(freeze["object_sha"]) == 40
    assert prior.heldout_freeze_is_ancestor(repo)


def test_freeze_gate_rejects_a_branch_merely_named_heldout_seeds(tmp_path: Path) -> None:
    repo = _freeze_repo(tmp_path)
    _git(repo, "branch", prior.HELDOUT_TAG)
    assert prior.heldout_freeze_tag(repo) is None


def test_freeze_gate_rejects_a_lightweight_tag(tmp_path: Path) -> None:
    repo = _freeze_repo(tmp_path)
    _git(repo, "tag", prior.HELDOUT_TAG)
    assert prior.heldout_freeze_tag(repo) is None


def test_freeze_gate_rejects_an_annotated_tag_to_a_noncommit(tmp_path: Path) -> None:
    repo = _freeze_repo(tmp_path)
    blob = _git(repo, "hash-object", "-w", "--stdin", input_text="not a commit\n")
    _git(repo, "tag", "-a", "-m", "wrong object", prior.HELDOUT_TAG, blob)
    assert prior.heldout_freeze_tag(repo) is None


def test_freeze_gate_rejects_an_annotated_tag_outside_head_history(tmp_path: Path) -> None:
    repo = _freeze_repo(tmp_path)
    base_branch = _git(repo, "branch", "--show-current")
    _git(repo, "checkout", "-qb", "side")
    (repo / "file.txt").write_text("side\n")
    _git(repo, "add", "file.txt")
    _git(repo, "commit", "-qm", "side")
    _git(repo, "tag", "-a", "-m", "non-ancestor freeze", prior.HELDOUT_TAG)
    _git(repo, "checkout", "-q", base_branch)
    assert prior.heldout_freeze_tag(repo) is None


def test_measurement_refuses_without_the_freeze_tag(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(prior, "heldout_freeze_tag", lambda: None)
    assert prior.main([]) == 2
    assert "heldout-seeds-v1" in capsys.readouterr().err


def test_measurement_refuses_if_a_heldout_seed_already_appears(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(prior, "heldout_freeze_tag", _freeze_details)
    monkeypatch.setattr(prior, "committed_seed_values", lambda: {1000, 3})
    assert prior.main([]) == 2


def test_check_mode_accepts_a_synthetic_schema_shaped_artifact(tmp_path: Path) -> None:
    artifact = tmp_path / "synthetic.json"
    artifact.write_text(json.dumps({
        "heldout_tag": "heldout-seeds-v1", "seeds": list(range(1000, 1020)),
        "arms": {"zero_motion": {}}, "paired_comparisons": {},
        "freeze": _freeze_details(),
    }))
    assert prior.main(["--check", "--out", str(artifact)]) == 0


def test_check_mode_refuses_an_absent_outcome_as_preparation(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert prior.main(["--check", "--out", str(tmp_path / "none.json")]) == 2
    assert "preparation branches carry none" in capsys.readouterr().err


def test_check_mode_rejects_a_malformed_freeze_object_name(tmp_path: Path) -> None:
    artifact = tmp_path / "bad-freeze.json"
    freeze = _freeze_details()
    freeze["object_sha"] = "not-an-object-name"
    artifact.write_text(json.dumps({
        "heldout_tag": "heldout-seeds-v1", "seeds": list(range(1000, 1020)),
        "arms": {"zero_motion": {}}, "paired_comparisons": {}, "freeze": freeze,
    }))
    assert prior.main(["--check", "--out", str(artifact)]) == 1


def test_fetch_script_is_shell_parseable_and_pins_every_external_input() -> None:
    script = ROOT / "scripts" / "fetch_comparators.sh"
    subprocess.run(["bash", "-n", str(script)], check=True)
    text = script.read_text()
    assert flow_arms.UNIMATCH_COMMIT in text
    assert flow_arms.COTRACKER_COMMIT in text
    assert flow_arms.GMFLOW_CHECKPOINT_SHA256 in text
    assert "sha256sum -c" in text
    assert "third_party" in (ROOT / ".gitignore").read_text()


class _TorchlessTensor:
    """The small tensor surface `CoTrackerPair` uses, implemented without torch."""

    def __init__(self, array: npt.NDArray[Any]) -> None:
        self.array = np.asarray(array)

    def permute(self, *dims: int) -> "_TorchlessTensor":
        return _TorchlessTensor(self.array.transpose(dims))

    def float(self) -> "_TorchlessTensor":
        return _TorchlessTensor(self.array.astype(np.float32, copy=False))

    def __getitem__(self, key: Any) -> "_TorchlessTensor":
        return _TorchlessTensor(np.asarray(self.array[key]))

    def to(self, device: str) -> "_TorchlessTensor":
        return self

    def detach(self) -> "_TorchlessTensor":
        return self

    def cpu(self) -> "_TorchlessTensor":
        return self

    def numpy(self) -> npt.NDArray[Any]:
        return np.array(self.array, copy=True)


class _TorchlessNoGrad:
    def __enter__(self) -> None:
        return None

    def __exit__(self, exc_type: type[BaseException] | None,
                 exc: BaseException | None, traceback: TracebackType | None) -> Literal[False]:
        return False


class _TorchlessHubModel:
    def __init__(self) -> None:
        self.events: list[str] = []

    def to(self, device: str) -> "_TorchlessHubModel":
        self.events.append(f"to:{device}")
        return self

    def eval(self) -> "_TorchlessHubModel":
        self.events.append("eval")
        return self


class _TorchlessHub:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, object]]] = []
        self.models: list[_TorchlessHubModel] = []

    def load(self, repo: str, entrypoint: str, **kwargs: object) -> _TorchlessHubModel:
        self.calls.append((repo, entrypoint, dict(kwargs)))
        model = _TorchlessHubModel()
        self.models.append(model)
        return model


class _TorchlessTorch:
    """Test double for the injected tensor runtime, not a torch import."""

    def __init__(self) -> None:
        self.hub = _TorchlessHub()

    def from_numpy(self, array: npt.NDArray[Any]) -> _TorchlessTensor:
        return _TorchlessTensor(array)

    def no_grad(self) -> _TorchlessNoGrad:
        return _TorchlessNoGrad()


def test_cotracker_torch_hub_loads_the_offline_model() -> None:
    torch = _TorchlessTorch()
    flow_arms.CoTrackerPair.torch_hub(torch_mod=torch)
    expected_repo = f"facebookresearch/co-tracker:{flow_arms.COTRACKER_COMMIT}"
    assert torch.hub.calls == [
        (expected_repo, "cotracker3_offline", {"source": "github", "pretrained": True}),
    ]
    assert torch.hub.models[0].events == ["to:cpu", "eval"]


def _fake_cotracker(visible_count: int) -> tuple[flow_arms.CoTrackerPair, dict[str, Any]]:
    torch = _TorchlessTorch()
    seen: dict[str, Any] = {}

    class Model:
        def __call__(self, video: Any, queries: Any = None) -> tuple[Any, Any]:
            assert queries is not None
            seen["video_shape"] = video.array.shape
            seen["query_batch_shape"] = queries.array.shape
            seen["queries"] = queries
            q = queries[0].detach().cpu().numpy()
            n = q.shape[0]
            tracks = np.zeros((1, 2, n, 2), dtype=np.float32)
            tracks[0, 0, :, 0] = q[:, 1]
            tracks[0, 0, :, 1] = q[:, 2]
            tracks[0, 1] = tracks[0, 0]
            tracks[0, 1, :, 0] += np.arange(n, dtype=np.float32)
            visibility = np.zeros((1, 2, n), dtype=bool)
            visibility[:, :, :visible_count] = True
            return torch.from_numpy(tracks), torch.from_numpy(visibility)

    box = HandBox(x=2.0, y=2.0, width=8.0, height=8.0, score=1.0)
    return flow_arms.CoTrackerPair(Model(), torch, grid_size=3, hand_box=box), seen


def test_cotracker_grid_is_inside_hand_box_and_reduced_to_median_constant_field() -> None:
    tracker, seen = _fake_cotracker(9)
    first = np.zeros((12, 12), dtype=np.uint8)
    field = tracker.flow(first, first)
    assert field is not None
    queries = seen["queries"][0].detach().cpu().numpy()
    assert seen["video_shape"] == (1, 2, 3, 12, 12)
    assert seen["query_batch_shape"] == (1, 9, 3)
    assert queries.shape == (9, 3)
    assert np.all(queries[:, 0] == 0)
    assert 2.0 < float(queries[:, 1].min())
    assert float(queries[:, 1].max()) < 10.0
    assert 2.0 < float(queries[:, 2].min())
    assert float(queries[:, 2].max()) < 10.0
    # The x displacements are 0..8, so the visible-point median is exactly 4 everywhere.
    assert np.all(field[:, :, 0] == np.float32(4.0))
    assert np.all(field[:, :, 1] == np.float32(0.0))
    assert tracker.last_visible_count == 9


@pytest.mark.parametrize(("visible_count", "expected"), [(4, False), (5, True)])
def test_cotracker_abstains_only_below_five_visible_points(
        visible_count: int, expected: bool) -> None:
    tracker, _ = _fake_cotracker(visible_count)
    first = np.zeros((12, 12), dtype=np.uint8)
    assert (tracker.flow(first, first) is not None) is expected
    assert tracker.last_visible_count == visible_count


def test_run_measurement_renders_once_per_case_and_scores_floors() -> None:
    calls: list[tuple[str, int, float]] = []

    def zero(first: np.ndarray, second: np.ndarray) -> np.ndarray:
        return np.zeros((*first.shape, 2), dtype=np.float32)

    estimators = {name: zero
                  for name in ("farneback", "raft-small", "gmflow", "cotracker3", *KLT_ARMS)}

    def render(renderer: str, seed: int, translation: float) -> prior.RenderedCase:
        calls.append((renderer, seed, translation))
        first = np.zeros((4, 4), dtype=np.uint8)
        truth = np.zeros((4, 4, 2), dtype=np.float32)
        truth[:, :, 0] = 1.0
        background = np.zeros((4, 4, 2), dtype=np.float32)
        background[:, :, 0] = 0.2
        mask = np.zeros((4, 4), dtype=bool)
        mask[1:3, 1:3] = True
        return prior.RenderedCase(renderer, seed, translation, first, first.copy(),
                                  truth, background, mask)

    payload = prior.run_measurement(estimators, render_case=render, seeds=(1, 2),
                                    translations=(0.01, 0.02), renderers=("v1",))
    assert len(calls) == 4
    v1_oracle = payload["arms"]["oracle"]["v1"]
    v1_zero = payload["arms"]["zero_motion"]["v1"]
    v1_background = payload["arms"]["background_lock"]["v1"]
    assert v1_oracle["per_seed"][0]["gains"] == [1.0, 1.0]
    assert v1_zero["per_seed"][0]["gains"] == [0.0, 0.0]
    assert v1_background["per_seed"][0]["gains"] == [0.2, 0.2]


def test_measurement_executes_after_freeze_preconditions(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(prior, "heldout_freeze_tag", _freeze_details)
    monkeypatch.setattr(prior, "committed_seed_values", lambda: set())
    monkeypatch.setattr(prior, "load_registered_estimators", lambda device="cpu": {})

    def fake_run(estimators: object) -> dict[str, object]:
        return {"heldout_tag": prior.HELDOUT_TAG, "seeds": list(prior.HELDOUT_SEEDS),
                "arms": {"zero_motion": {}}, "paired_comparisons": {}}

    monkeypatch.setattr(prior, "run_measurement", fake_run)
    out = tmp_path / "outcome.json"
    assert prior.main(["--out", str(out)]) == 0
    assert json.loads(out.read_text())["heldout_tag"] == prior.HELDOUT_TAG


def test_v2_renderer_is_deterministic_occluding_geometry_on_a_development_seed() -> None:
    from cyclegraph.signal.gain import scaled_camera
    from cyclegraph.signal.synthetic import Scene, hand_box_for

    camera = scaled_camera(96)
    scene = Scene(camera=camera, hand_box=hand_box_for(camera))
    first, second = prior.render_v2_occlusion_pair(scene, translation_m=0.01, seed=0)
    repeat_first, repeat_second = prior.render_v2_occlusion_pair(scene, translation_m=0.01, seed=0)
    assert first.shape == (camera.height, camera.width)
    assert second.shape == first.shape
    assert np.array_equal(first, repeat_first)
    assert np.array_equal(second, repeat_second)
    assert not np.array_equal(first, second)


def test_postfreeze_missing_assets_fail_loudly_not_with_the_freeze_refusal(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(prior, "heldout_freeze_tag", _freeze_details)
    monkeypatch.setattr(prior, "committed_seed_values", lambda: set())

    def missing_assets(device: str = "cpu") -> dict[str, object]:
        raise FileNotFoundError("missing pinned comparator asset")

    monkeypatch.setattr(prior, "load_registered_estimators", missing_assets)
    assert prior.main([]) == 1
    assert "after the freeze gate" in capsys.readouterr().err
