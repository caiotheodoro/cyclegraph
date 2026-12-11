"""Offline tests for the registered comparator preparation. No external asset is fetched."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import TracebackType
from typing import Any, Literal, cast

import numpy as np
import numpy.typing as npt
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import flow_arms  # noqa: E402
import measure_flow_gain_prior_methods as prior  # noqa: E402
from measure_flow_gain_sparse import KLT_ARMS  # noqa: E402

from cyclegraph.signal.gain import TRANSLATIONS_M as GAIN_TRANSLATIONS_M  # noqa: E402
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


def _scan_details(seeds: set[int] | None = None) -> dict[str, Any]:
    material = {"treeish": "1" * 40, "files": [], "malformed": []}
    import hashlib

    manifest = hashlib.sha256(json.dumps(
        material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"treeish": material["treeish"], "files": material["files"],
            "malformed_json": material["malformed"],
            "schema": "cyclegraph-heldout-seed-scan-v1",
            "seed_key_rule": "case-insensitive ASCII key contains 'seed'; recursive JSON objects/lists",
            "distinct_seed_value_count": len(seeds or set()),
            "manifest_sha256": manifest, "_seed_values": seeds or set()}


def _schema_track_metrics() -> dict[str, Any]:
    empty = {"count": 0}
    return {"query_count": 400, "visible_count": 400, "visible_fraction": 1.0,
            "finite_track_count": 400, "visible_finite_count": 400,
            "visible_finite_fraction": 1.0,
            "visible_finite": dict(empty), "all_finite": dict(empty)}


def _schema_seed_payload(seed: int, arm: str) -> dict[str, Any]:
    gains = {"oracle": 1.0, "zero_motion": 0.0, "background_lock": 0.18}
    gain = gains.get(arm, 0.95)
    rows: list[dict[str, Any]] = []
    for translation in GAIN_TRANSLATIONS_M:
        displacement = round(1000.0 * translation, 3)
        row: dict[str, Any] = {
            "translation_m_per_pair": translation,
            "hand_displacement_px": displacement,
            "flow_returned_none": False,
            "estimator_elapsed_s": 0.0,
            "recovered_px": round(gain * displacement, 3),
            "gain": gain,
            "endpoint_error_px": 0.0,
        }
        if arm == "cotracker3":
            row["track_metrics"] = _schema_track_metrics()
            row["track_endpoint_error_px"] = 0.0
        rows.append(row)
    return prior._seed_summary(seed, rows)


def _schema_runtime() -> dict[str, Any]:
    from canonical_numeric_probes import expected_probe_manifest
    from canonical_numeric_runtime import CANONICAL_TORCH_THREADS

    return {
        "contract": prior.expected_canonical_numeric_contract(),
        "numeric_probe_pre_measurement": expected_probe_manifest(ROOT),
        "cpu": {"model_name": "synthetic audit cpu", "flag_count": 1,
                "x86_64_v2_baseline_checked": True},
        "numeric_probe_pre_artifact_write": expected_probe_manifest(ROOT),
        "numeric_probe_torch_pre_artifact_write": expected_probe_manifest(ROOT, torch_only=True),
        "torch_num_threads": CANONICAL_TORCH_THREADS,
        "torch_num_interop_threads": CANONICAL_TORCH_THREADS,
        "torch_deterministic_algorithms": True,
        "model_provenance": {
            "raft_small": {
                "weights_sha256":
                "01064c6dba73b0fc9fc8edf772248560a00a3acfd62ac6677e9eeebad9680e27",
                "torch_num_threads": CANONICAL_TORCH_THREADS,
                "torch_num_interop_threads": CANONICAL_TORCH_THREADS,
                "torch_deterministic_algorithms": True,
            },
            "models_constructed_before_inference": True,
            "package_versions": {"torch": "2.15.0+cpu", "torchvision": "0.29.2+cpu"},
        },
        "cross_host_byte_equality_claimed": False,
    }


def _schema_artifact() -> dict[str, Any]:
    arms = {
        name: {
            renderer: {"per_seed": [_schema_seed_payload(seed, name)
                                    for seed in prior.HELDOUT_SEEDS]}
            for renderer in prior.RENDERERS
        }
        for name in prior.EXPECTED_OUTCOME_ARMS
    }
    reference = prior.load_farneback_reference(ROOT)
    comparisons, decisions = prior.expected_comparisons_and_decisions(arms, reference)
    scan = _scan_details()
    scan.pop("_seed_values")
    return {
        "heldout_tag": "heldout-seeds-v1", "seeds": list(prior.HELDOUT_SEEDS),
        "renderers": list(prior.RENDERERS),
        "frame_size": [960, 540], "translations_m": list(GAIN_TRANSLATIONS_M),
        "pair_interval_s": prior.PAIR_INTERVAL_S,
        "device": "cpu", "floor_ratio_expected": prior.FLOOR_RATIO,
        "geometry": prior.registered_geometry(),
        "bootstrap": {"B": 10000, "seed": 777, "ci_level": 0.95},
        "registered_configuration": prior.REGISTERED_CONFIGURATION,
        "arms": arms, "paired_comparisons": comparisons,
        "decisions": decisions, "decision_rules": {"h1": "x"},
        "asset_manifest": {
            "schema": "cyclegraph-comparator-assets-v1",
            "files": {
                "gmflow_checkpoint": {"sha256": "e9887eda6165e0813c03f35998d6af86e265aafce2e3349af93d691a59696088"},
                "cotracker3_checkpoint": {
                    "sha256": "2670d4562ed69326dda775a26e54883925cd11b6fc9b24cb7aa9f8078bce7834",
                    "pinned_revision": "bf55ea50d4390e1820a267f131cd6587240fb2c5"},
            },
            "sources": {
                "unimatch": {"observed_revision": "943a99006950ab6c84ea72a72beb147fdd03c19a"},
                "cotracker": {"observed_revision": "82e02e8029753ad4ef13cf06be7f4fc5facdda4d"},
            },
            "licence_attestation": {"sha256": "3" * 64},
        },
        "numerical_runtime": _schema_runtime(),
        "execution": {"status": "complete", "partial_resume": False, "serial_process": True,
                      "inference_started": True, "atomic_write_after_completion": True,
                      "partial_outcome_inspection": False,
                      "infrastructure_failure_invalidates_run": True,
                      "post_inference_failed_attempt_barrier": (
                          "owner-governance enforcement; local machinery cannot prove a failed "
                          "process never began inference"),
                      "budgets": {"wall_clock_s": 43200, "rss_bytes": 20 * 1024**3,
                                  "new_disk_bytes": int(1.5 * 1024**3)}},
        "release": {"id": "1", "url": "https://example.invalid/release/1",
                    "created_at": "2026-12-11T00:00:00Z"},
        "seed_scan": scan,
        "negative_controls": {"oracle_tolerance": prior.ORACLE_TOLERANCE,
                               "zero_motion_exact_gain": 0.0,
                               "background_lock_ratio": prior.FLOOR_RATIO,
                               "background_lock_tolerance": prior.BACKGROUND_LOCK_TOLERANCE,
                               "passed_before_write": True},
        "failure_taxonomy": {"scientific_abstentions": "counted"},
        "publication_completeness": {
            "all_arms_renderers_rows_abstentions_failures_together": True,
            "selective_omission_permitted": False},
        "instrument_only_nonclaims": {"exposure_evidence": False,
                                       "factory_corpus_used": False,
                                       "worker_or_factory_measured": False,
                                       "static_camera_moving_hand_claimed": False,
                                       "arbitrary_host_byte_portability_claimed": False},
        "freeze": _freeze_details(),
    }


def _mock_measurement_preconditions(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(prior, "tracked_seed_scan",
                        lambda root=prior.ROOT, treeish="HEAD": _scan_details())
    monkeypatch.setattr(prior, "release_evidence",
                        lambda: {"id": "1", "url": "https://example.invalid/release/1",
                                 "created_at": "2026-12-11T00:00:00Z"})
    monkeypatch.setattr(prior, "prepare_canonical_runtime",
                        lambda: {"contract": "x"})
    monkeypatch.setattr(prior, "finish_canonical_runtime",
                        lambda: {"post": "x"})
    monkeypatch.setattr(prior, "validate_comparator_assets",
                        lambda root=prior.ROOT: {"schema": "cyclegraph-comparator-assets-v1"})
    monkeypatch.setattr(prior, "worktree_status_lines", lambda root=prior.ROOT: [])
    monkeypatch.setattr(prior, "apply_process_budgets", lambda: None)
    monkeypatch.setattr(prior, "cancel_process_budget_timer", lambda: None)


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
    monkeypatch.setattr(prior, "tracked_seed_scan",
                        lambda root=prior.ROOT, treeish="HEAD": _scan_details({1000, 3}))
    assert prior.main([]) == 2


def test_check_mode_accepts_a_synthetic_schema_shaped_artifact(tmp_path: Path) -> None:
    artifact = tmp_path / "synthetic.json"
    artifact.write_text(json.dumps(_schema_artifact()))
    assert prior.main(["--check", "--out", str(artifact)]) == 0


def test_check_mode_refuses_an_absent_outcome_as_preparation(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert prior.main(["--check", "--out", str(tmp_path / "none.json")]) == 2
    assert "preparation branches carry none" in capsys.readouterr().err


def test_check_mode_rejects_a_malformed_freeze_object_name(tmp_path: Path) -> None:
    artifact = tmp_path / "bad-freeze.json"
    freeze = _freeze_details()
    freeze["object_sha"] = "not-an-object-name"
    payload = _schema_artifact()
    payload["freeze"] = freeze
    artifact.write_text(json.dumps(payload))
    assert prior.main(["--check", "--out", str(artifact)]) == 1


def test_fetch_script_is_shell_parseable_and_pins_every_external_input() -> None:
    script = ROOT / "scripts" / "fetch_comparators.sh"
    subprocess.run(["bash", "-n", str(script)], check=True)
    text = script.read_text()
    assert flow_arms.UNIMATCH_COMMIT in text
    assert flow_arms.COTRACKER_COMMIT in text
    assert flow_arms.GMFLOW_CHECKPOINT_SHA256 in text
    assert "sha256sum -c" in text
    gitignore = (ROOT / ".gitignore").read_text()
    assert "third_party" in gitignore
    assert "!results/flow_gain_prior_methods.json" in gitignore
    runner = (ROOT / "scripts" / "run_comparator_container.sh").read_text()
    subprocess.run(["bash", "-n", str(ROOT / "scripts" / "run_comparator_container.sh")],
                   check=True)
    assert "canonical_numeric_runtime.py python scripts/measure_flow_gain_prior_methods.py" in runner
    assert "--memory=20g --memory-swap=20g" in runner
    assert "timeout --signal=TERM --kill-after=10s 12h" in runner
    assert ':/torch-home:ro' in runner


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


def test_cotracker_local_loader_uses_pinned_checkpoint_and_offline_configuration(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    torch = _TorchlessTorch()
    checkpoint = tmp_path / "checkpoint.pth"
    checkpoint.write_bytes(b"fake checkpoint bytes")
    monkeypatch.setattr(flow_arms, "sha256_file",
                        lambda path: (flow_arms.COTRACKER_CHECKPOINT_SHA256, 19))
    calls: list[dict[str, object]] = []

    def factory(**kwargs: object) -> _TorchlessHubModel:
        calls.append(kwargs)
        return _TorchlessHubModel()

    flow_arms.CoTrackerPair.local(tmp_path, checkpoint, torch_mod=torch,
                                  predictor_factory=factory)
    assert calls == [{"checkpoint": str(checkpoint), "offline": True,
                      "v2": False, "window_len": 60}]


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
        background[:, :, 0] = 0.18
        mask = np.zeros((4, 4), dtype=bool)
        mask[1:3, 1:3] = True
        return prior.RenderedCase(renderer, seed, translation, first, first.copy(),
                                  truth, background, mask)

    payload = prior.run_measurement(estimators, render_case=render, seeds=(1, 2),
                                    translations=(0.01, 0.04, 0.06), renderers=("v1",),
                                    farneback_reference=[1.0] * 20)
    assert len(calls) == 6
    v1_oracle = payload["arms"]["oracle"]["v1"]
    v1_zero = payload["arms"]["zero_motion"]["v1"]
    v1_background = payload["arms"]["background_lock"]["v1"]
    assert v1_oracle["per_seed"][0]["gains"] == [1.0, 1.0, 1.0]
    assert v1_zero["per_seed"][0]["gains"] == [0.0, 0.0, 0.0]
    assert v1_background["per_seed"][0]["gains"] == [0.18, 0.18, 0.18]


def test_ru_maxrss_conversion_uses_platform_units() -> None:
    assert prior.ru_maxrss_bytes(1024, "linux") == 1024 * 1024
    assert prior.ru_maxrss_bytes(1024, "darwin") == 1024


def test_measurement_executes_after_freeze_preconditions(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(prior, "heldout_freeze_tag", _freeze_details)
    _mock_measurement_preconditions(monkeypatch)
    monkeypatch.setattr(prior, "load_registered_estimators_with_provenance",
                        lambda device="cpu": ({}, {"package_versions": {}}))

    def fake_run(estimators: object, **kwargs: object) -> dict[str, object]:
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
    _mock_measurement_preconditions(monkeypatch)

    def missing_assets(device: str = "cpu") -> tuple[dict[str, object], dict[str, object]]:
        raise FileNotFoundError("missing pinned comparator asset")

    monkeypatch.setattr(prior, "load_registered_estimators_with_provenance", missing_assets)
    assert prior.main([]) == 1
    assert "after the freeze gate" in capsys.readouterr().err


def test_recursive_tracked_seed_scan_sees_nested_json_and_ignores_untracked(
        tmp_path: Path) -> None:
    repo = _freeze_repo(tmp_path)
    nested = repo / "results" / "nested"
    nested.mkdir(parents=True)
    (nested / "artifact.json").write_text(json.dumps({"outer": {"data_seeds": [3, 1000]}}))
    (nested / "untracked.json").write_text(json.dumps({"seeds": [1001]}))
    _git(repo, "add", "results/nested/artifact.json")
    _git(repo, "commit", "-qm", "nested result")
    scan = prior.tracked_seed_scan(repo, "HEAD")
    assert scan["_seed_values"] == {3, 1000}
    assert scan["distinct_seed_value_count"] == 2
    assert scan["files"][0]["path"] == "results/nested/artifact.json"
    assert len(scan["manifest_sha256"]) == 64


def test_half_crossing_boundary_analysis_is_explicit_and_never_imputes_abstention() -> None:
    observed = prior._half_crossing_analysis([1.0, 2.0], [0.8, 0.2], 1.5, 0)
    right = prior._half_crossing_analysis([1.0, 2.0], [0.8, 0.9], None, 0)
    left = prior._half_crossing_analysis([1.0, 2.0], [0.2, 0.1], None, 0)
    missing = prior._half_crossing_analysis([1.0, 2.0], [0.8, None], None, 1)
    assert observed == (1.5, "observed")
    assert right == (2.0, "right_censored")
    assert left == (1.0, "left_boundary")
    assert missing == (None, "missing_after_abstention")


def test_positive_contrast_requires_complete_pairing_and_interval_above_zero() -> None:
    contrast = {"n": 20, "ci": [0.1, 2.0], "mean_difference": 1.0}
    assert prior._positive_contrast_decision(contrast, require_n=20)["status"] == "pass"
    assert prior._positive_contrast_decision({"n": 19, "ci": [0.1, 2.0]},
                                             require_n=20)["status"] == (
        "indeterminate_incomplete_pairing")
    assert prior._positive_contrast_decision({"n": 20, "ci": [-0.1, 2.0]},
                                             require_n=20)["status"] == (
        "indeterminate_interval_crosses_zero")


def test_cotracker_retention_requires_both_levels_and_counts_abstention_as_failure() -> None:
    rows = [
        {"translation_m_per_pair": 0.04, "gain": 0.95, "flow_returned_none": False},
        {"translation_m_per_pair": 0.06, "gain": None, "flow_returned_none": True},
    ]
    payload = {"per_seed": [{"seed": 1000, "rows": rows}]}
    decision = prior._cotracker_retention(payload)
    assert decision["n_seeds_passing"] == 0
    assert decision["status"] == "fail"
    assert decision["level_counts"]["0.06"]["abstained_or_below"] == 1


def test_cotracker_track_metrics_cover_visibility_finite_and_delta_thresholds() -> None:
    tracker, _ = _fake_cotracker(9)
    first = np.zeros((12, 12), dtype=np.uint8)
    field = tracker.flow(first, first)
    assert field is not None
    truth = np.zeros((12, 12, 2), dtype=np.float32)
    truth[:, :, 0] = 4.0
    mask = np.ones((12, 12), dtype=bool)
    case = prior.RenderedCase("v1", 0, 0.01, first, first.copy(), truth, truth, mask)
    row = prior.evaluate_estimator(tracker, case)
    metrics = row["track_metrics"]
    assert metrics["query_count"] == 9
    assert metrics["visible_fraction"] == 1.0
    assert metrics["finite_track_count"] == 9
    # x displacements are 0..8, truth is 4, so errors are 4,3,2,1,0,1,2,3,4.
    assert metrics["visible_finite"]["delta_accuracy"]["1"] == 0.3333
    assert metrics["visible_finite"]["delta_accuracy"]["2"] == 0.4444
    assert metrics["visible_finite"]["delta_accuracy"]["4"] == 1.0
    assert metrics["all_finite"]["median_endpoint_error_px"] == 2.0


def test_negative_controls_fail_closed_when_oracle_is_not_exact() -> None:
    def control(gain: float) -> dict[str, Any]:
        return {"v1": {"per_seed": [{"rows": [
            {"gain": gain, "translation_m_per_pair": 0.01}]}]}}

    arms = {"oracle": control(0.999), "zero_motion": control(0.0),
            "background_lock": control(0.18)}
    assert prior.negative_control_failures(arms, ("v1",)) == []
    arms["oracle"]["v1"]["per_seed"][0]["rows"][0]["gain"] = 0.99
    assert prior.negative_control_failures(arms, ("v1",))


def test_file_asset_and_licence_attestation_fail_closed_on_synthetic_bytes(tmp_path: Path) -> None:
    from comparator_assets import (
        AssetGovernanceError,
        FileAsset,
        licence_attestation,
        verify_file_asset,
    )

    asset = tmp_path / "asset.bin"
    asset.write_bytes(b"fake")
    spec = FileAsset("synthetic", Path("asset.bin"), "0" * 64, "rev", "blocked")
    with pytest.raises(AssetGovernanceError):
        verify_file_asset(tmp_path, spec)
    with pytest.raises(AssetGovernanceError):
        licence_attestation(tmp_path)


def test_fetch_script_pins_cotracker_revision_and_never_uses_mutable_weight_main() -> None:
    text = (ROOT / "scripts" / "fetch_comparators.sh").read_text()
    assert "bf55ea50d4390e1820a267f131cd6587240fb2c5" in text
    assert "2670d4562ed69326dda775a26e54883925cd11b6fc9b24cb7aa9f8078bce7834" in text
    assert "licence-attestation.json" in text
    assert "resolve/main/scaled_offline.pth" not in text
    assert "RAFT-small is not downloaded here" in text


def test_outcome_path_existing_is_a_prefreeze_style_refusal_not_overwrite(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(prior, "heldout_freeze_tag", _freeze_details)
    out = tmp_path / "already.json"
    out.write_text("{}\\n")
    assert prior.main(["--out", str(out)]) == 2
    assert out.read_text() == "{}\\n"


def test_asset_manifest_admits_only_pinned_synthetic_layouts(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import comparator_assets

    for relative in ("third_party/unimatch", "third_party/cotracker", "third_party/checkpoints"):
        (tmp_path / relative).mkdir(parents=True)
    (tmp_path / "third_party/checkpoints/gmflow-scale1-things-e9887eda.pth").write_bytes(b"g")
    (tmp_path / "third_party/checkpoints/cotracker3-scaled_offline-bf55ea50.pth").write_bytes(b"c")
    attestation = {
        "schema": "cyclegraph-comparator-licence-attestation-v1",
        "decision_id": "owner-decision-example",
        "decision_date": "2026-12-11",
        "cotracker_noncommercial_determination": True,
        "cotracker_attribution_recorded": True,
        "gmflow_checkpoint_permission_determination": True,
    }
    (tmp_path / "third_party/licence-attestation.json").write_text(json.dumps(attestation))

    def fake_hash(path: Path) -> tuple[str, int]:
        if "gmflow" in path.name:
            return comparator_assets.GMFLOW_CHECKPOINT_SHA256, 1
        if "cotracker3" in path.name:
            return comparator_assets.COTRACKER_CHECKPOINT_SHA256, 1
        return "4" * 64, 1

    def fake_head(path: Path) -> str:
        return (comparator_assets.UNIMATCH_COMMIT if "unimatch" in str(path)
                else comparator_assets.COTRACKER_COMMIT)

    monkeypatch.setattr(comparator_assets, "sha256_file", fake_hash)
    monkeypatch.setattr(comparator_assets, "_git_head", fake_head)
    monkeypatch.setattr(comparator_assets, "_git_status_porcelain", lambda path: "")
    manifest = comparator_assets.validate_comparator_assets(tmp_path)
    assert manifest["files"]["cotracker3_checkpoint"]["pinned_revision"] == (
        comparator_assets.COTRACKER_HF_REVISION)
    assert manifest["licence_attestation"]["decision_id"] == "owner-decision-example"
    assert "not resolved" in manifest["licence_attestation"]["legal_status"]

    bad = dict(attestation)
    bad["gmflow_checkpoint_permission_determination"] = False
    (tmp_path / "third_party/licence-attestation.json").write_text(json.dumps(bad))
    with pytest.raises(comparator_assets.AssetGovernanceError):
        comparator_assets.validate_comparator_assets(tmp_path)


def test_cotracker_malformed_output_is_infrastructure_failure_not_abstention() -> None:
    torch = _TorchlessTorch()

    class BadModel:
        def __call__(self, video: Any, queries: Any = None) -> tuple[Any, Any]:
            tracks = np.zeros((1, 2, 2), dtype=np.float32)
            visibility = np.zeros((1, 2, 2), dtype=bool)
            return torch.from_numpy(tracks), torch.from_numpy(visibility)

    box = HandBox(x=2.0, y=2.0, width=8.0, height=8.0, score=1.0)
    tracker = flow_arms.CoTrackerPair(BadModel(), torch, grid_size=3, hand_box=box)
    with pytest.raises(RuntimeError, match="malformed tracks"):
        tracker.flow(np.zeros((12, 12), dtype=np.uint8), np.zeros((12, 12), dtype=np.uint8))



def test_semantic_replication_audits_postfreeze_comparator_without_regenerating() -> None:
    text = Path("scripts/replicate_semantic.py").read_text()
    assert 'workspace / "results" / "flow_gain_prior_methods.json"' in text
    assert "never regenerated in this lane" in text
    assert 'measure_flow_gain_prior_methods.py", "--check"' in text


def test_real_renderer_integration_controls_pass_on_development_seeds_without_artifact() -> None:
    """Zero-cost real-geometry integration: development seeds only, no outcome file or model."""

    def zero(first: np.ndarray, second: np.ndarray) -> np.ndarray:
        return np.zeros((*first.shape, 2), dtype=np.float32)

    estimators = {name: zero
                  for name in ("farneback", "raft-small", "gmflow", "cotracker3", *KLT_ARMS)}
    payload = prior.run_measurement(
        estimators, seeds=(0, 1), translations=(0.01, 0.04, 0.06), renderers=prior.RENDERERS,
        farneback_reference=[1.0] * 20)
    assert not (ROOT / "results" / "flow_gain_prior_methods.json").exists()
    for renderer in prior.RENDERERS:
        for control, expected, tolerance in (
                ("oracle", 1.0, prior.ORACLE_TOLERANCE),
                ("zero_motion", 0.0, 0.0),
                ("background_lock", prior.FLOOR_RATIO, prior.BACKGROUND_LOCK_TOLERANCE)):
            gains = [row["gain"] for seed in payload["arms"][control][renderer]["per_seed"]
                     for row in seed["rows"]]
            assert len(gains) == 6  # two development seeds x three translations
            assert all(gain is not None and abs(float(gain) - expected) <= tolerance
                       for gain in gains)


def test_v2_continuous_geometry_truth_and_scoring_mask_edge_categories_agree() -> None:
    from cyclegraph.signal.gain import scaled_camera
    from cyclegraph.signal.synthetic import Scene, hand_box_for

    camera = scaled_camera(prior.WIDTH)
    scene = Scene(camera=camera, hand_box=hand_box_for(camera))
    _, valid, physical_mask, depth = prior.continuous_two_plane_geometry(scene)
    depth_hand = (depth == scene.hand_distance_m) & valid
    mismatch = depth_hand != physical_mask
    assert int(physical_mask.sum()) == prior.registered_geometry()["v2"]["scoring_mask_pixel_count"]
    assert int(depth_hand.sum()) == int(physical_mask.sum())
    assert int(mismatch.sum()) == 0
    case = prior.render_registered_case("v2", 0, 0.01)
    assert np.array_equal(case.mask, physical_mask)
    assert np.isfinite(case.truth[case.mask]).all()
    assert np.isnan(case.truth[~valid]).all()


def test_cotracker_extra_frame_output_is_infrastructure_failure_not_truncated() -> None:
    torch = _TorchlessTorch()

    class ExtraFrameModel:
        def __call__(self, video: Any, queries: Any = None) -> tuple[Any, Any]:
            assert queries is not None
            n = queries[0].detach().cpu().numpy().shape[0]
            tracks = np.zeros((1, 3, n, 2), dtype=np.float32)
            visibility = np.ones((1, 3, n), dtype=bool)
            return torch.from_numpy(tracks), torch.from_numpy(visibility)

    box = HandBox(x=2.0, y=2.0, width=8.0, height=8.0, score=1.0)
    tracker = flow_arms.CoTrackerPair(ExtraFrameModel(), torch, grid_size=3, hand_box=box)
    with pytest.raises(RuntimeError, match="exactly"):
        tracker.flow(np.zeros((12, 12), dtype=np.uint8), np.zeros((12, 12), dtype=np.uint8))


def test_seedlike_scan_ontology_includes_seed_values_and_seed_indices() -> None:
    payload = {"outer": {"seed_values": [{"nested": 1001}], "seed_indices": [1002],
                         "unrelated": [1003]}}
    assert set(prior._walk_seedlike_values(payload)) == {1001, 1002}


def _mutated_artifact(mutate: Any) -> dict[str, Any]:
    import copy

    payload = copy.deepcopy(_schema_artifact())
    mutate(payload)
    return payload


def _first_row(payload: dict[str, Any], arm: str = "gmflow") -> dict[str, Any]:
    return cast(dict[str, Any], payload["arms"][arm]["v1"]["per_seed"][0]["rows"][0])


@pytest.mark.parametrize(("label", "mutate", "expected"), [
    ("row seed", lambda p: p["arms"]["gmflow"]["v1"]["per_seed"][0].update({"seed": 999}),
     "row-level"),
    ("row translation", lambda p: _first_row(p).update({"translation_m_per_pair": 0.02}),
     "row-level"),
    ("row order", lambda p: p["arms"]["gmflow"]["v1"]["per_seed"][0]["rows"].reverse(),
     "row-level"),
    ("required row field", lambda p: _first_row(p).pop("gain"), "row-level"),
    ("abstention shape", lambda p: _first_row(p).update({
        "flow_returned_none": True, "gain": 0.95}), "row-level"),
    ("oracle gain", lambda p: _first_row(p, "oracle").update({"gain": 0.99}),
     "row-level"),
    ("v2 comparison", lambda p: p["paired_comparisons"]["v2"].pop(
        "gmflow_minus_raft_small_half_crossing_analysis_px"),
     "comparisons"),
    ("v1 decision", lambda p: p["decisions"]["v1"].pop("h3_farneback_replication"),
     "decisions"),
    ("canonical contract", lambda p: p["numerical_runtime"].update({"contract": "not-canonical"}),
     "canonical runtime contract"),
    ("torch threads", lambda p: p["numerical_runtime"].update({"torch_num_threads": 99}),
     "torch intraop thread count"),
    ("determinism", lambda p: p["numerical_runtime"].update({
        "torch_deterministic_algorithms": False}), "torch deterministic algorithms"),
    ("probe object", lambda p: p["numerical_runtime"].update({
        "numeric_probe_pre_measurement": {}}), "pre-measurement probe"),
    ("geometry", lambda p: p.update({"geometry": {"schema": "false"}}),
     "geometry provenance"),
    ("seed scan hash", lambda p: p["seed_scan"].update({"manifest_sha256": "9" * 64}),
     "seed scan schema/manifest"),
])
def test_check_artifact_rejects_adversarial_false_mutations(
        label: str, mutate: Any, expected: str) -> None:
    failures = prior.check_artifact(_mutated_artifact(mutate))
    assert failures, label
    assert any(expected in failure for failure in failures), (label, failures)
