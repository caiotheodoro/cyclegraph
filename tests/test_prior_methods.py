"""Offline tests for the registered comparator preparation. No external asset is fetched."""

from __future__ import annotations

import builtins
import copy
import hashlib
import json
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path
from types import TracebackType
from typing import Any, Callable, Literal, cast

import numpy as np
import numpy.typing as npt
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import comparator_assets  # noqa: E402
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
    assert flow_arms.BackgroundLock((float("nan"), 0.0)).flow(first, first) is None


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
            "file_selection_rule": prior.SEED_SCAN_FILE_SELECTION_RULE,
            "distinct_seed_value_count": len(seeds or set()),
            "manifest_sha256": manifest, "_seed_values": seeds or set()}


def _licence_attestation_payload() -> dict[str, Any]:
    return {
        "schema": comparator_assets.LICENCE_ATTESTATION_SCHEMA,
        "decision_id": "owner-decision-example",
        "decision_date": "2026-12-11",
        "outcome": comparator_assets.LICENCE_OUTCOME,
        "scope": dict(comparator_assets.LICENCE_SCOPE),
        "determinations": {
            "cotracker_noncommercial_determination": True,
            "cotracker_attribution_recorded": True,
            "gmflow_checkpoint_permission_determination": True,
        },
        "evidence_hashes": {
            "decision_evidence_sha256": "5" * 64,
            "attribution_evidence_sha256": "6" * 64,
        },
        "upstream_evidence": copy.deepcopy(comparator_assets.UPSTREAM_LICENSE_EVIDENCE),
    }


def _schema_source_entry(source_key: str) -> dict[str, Any]:
    spec = comparator_assets.SOURCE_ASSETS[source_key]
    evidence_key = str(spec["licence_evidence_key"])
    return {
        "path": str(spec["path"]),
        "pinned_revision": spec["commit"],
        "observed_revision": spec["commit"],
        "licence_status": spec["licence_status"],
        "worktree_object_binding": {
            "mode": comparator_assets.WORKTREE_OBJECT_BINDING_MODE,
            "tracked_files": 1,
            "tracked_bytes": 1,
        },
        "licence_evidence": dict(comparator_assets.UPSTREAM_LICENSE_EVIDENCE[evidence_key]),
    }


def _schema_licence_manifest_entry() -> dict[str, Any]:
    return {
        "path": "third_party/licence-attestation.json", "sha256": "3" * 64,
        "bytes": 1, "schema": comparator_assets.LICENCE_ATTESTATION_SCHEMA,
        "decision_id": "non-evidence-fixture", "decision_date": "2026-12-11",
        "outcome": comparator_assets.LICENCE_OUTCOME,
        "scope": dict(comparator_assets.LICENCE_SCOPE),
        "evidence_hashes": {"decision_evidence_sha256": "5" * 64,
                            "attribution_evidence_sha256": "6" * 64},
        "upstream_evidence": copy.deepcopy(comparator_assets.UPSTREAM_LICENSE_EVIDENCE),
        "legal_status": "owner attestation envelope only; legal status is not resolved by the harness",
    }


def _schema_track_metrics() -> dict[str, Any]:
    keys = {str(int(delta)) for delta in prior.TRACK_DELTAS_PX}
    selected = {"count": 400, "median_endpoint_error_px": 0.0, "mean_endpoint_error_px": 0.0,
                "delta_accuracy": {key: 1.0 for key in keys},
                "delta_within_counts": {key: 400 for key in keys}}
    return {"query_count": 400, "visible_count": 400, "visible_fraction": 1.0,
            "finite_track_count": 400, "visible_finite_count": 400,
            "visible_finite_fraction": 1.0,
            "visible_finite": dict(selected), "all_finite": dict(selected)}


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
                "torch_version": "2.15.0+cpu",
                "weights_sha256":
                "01064c6dba73b0fc9fc8edf772248560a00a3acfd62ac6677e9eeebad9680e27",
                "torch_num_threads": CANONICAL_TORCH_THREADS,
                "torch_num_interop_threads": CANONICAL_TORCH_THREADS,
                "torch_deterministic_algorithms": True,
                "numeric_probe_torch": expected_probe_manifest(ROOT, torch_only=True),
                "preconstruction_checkpoint": {
                    "path": "/torch/hub/checkpoints/raft_small_C_T_V2-01064c6d.pth",
                    "sha256": comparator_assets.RAFT_CHECKPOINT_SHA256,
                    "bytes": comparator_assets.RAFT_CHECKPOINT_BYTES,
                    "verified_before_model_construction": True,
                },
            },
            "models_constructed_before_inference": True,
            "package_versions": dict(prior.CANONICAL_PACKAGE_VERSIONS),
        },
        "cross_host_byte_equality_claimed": False,
    }


def _schema_artifact_uncached() -> dict[str, Any]:
    arms = {
        name: {
            renderer: prior._summarise_arm([_schema_seed_payload(seed, name)
                                            for seed in prior.HELDOUT_SEEDS])
            for renderer in prior.RENDERERS
        }
        for name in prior.EXPECTED_OUTCOME_ARMS
    }
    reference = prior.load_farneback_reference(ROOT)
    comparisons, decisions = prior.expected_comparisons_and_decisions(arms, reference)
    scan = _scan_details()
    scan.pop("_seed_values")
    return {
        "what_this_is": prior.WHAT_THIS_IS,
        "heldout_tag": "heldout-seeds-v1", "seeds": list(prior.HELDOUT_SEEDS),
        "renderers": list(prior.RENDERERS),
        "frame_size": [960, 540], "translations_m": list(GAIN_TRANSLATIONS_M),
        "pair_interval_s": prior.PAIR_INTERVAL_S,
        "device": "cpu", "floor_ratio_expected": prior.FLOOR_RATIO,
        "geometry": prior.registered_geometry(),
        "bootstrap": {"B": 10000, "seed": 777, "ci_level": 0.95},
        "registered_configuration": prior.REGISTERED_CONFIGURATION,
        "arms": arms, "paired_comparisons": comparisons,
        "decisions": decisions, "decision_rules": dict(prior.DECISION_RULES),
        "asset_manifest": {
            "schema": "cyclegraph-comparator-assets-v2", "fail_closed": True,
            "files": {
                "gmflow_checkpoint": {
                    "path": "third_party/checkpoints/gmflow-scale1-things-e9887eda.pth",
                    "pinned_revision": "gmflow-scale1-things-e9887eda",
                    "sha256": "e9887eda6165e0813c03f35998d6af86e265aafce2e3349af93d691a59696088",
                    "bytes": 1,
                    "licence_status": "owner-legal-blocked-checkpoint-byte-licence-not-explicit"},
                "cotracker3_checkpoint": {
                    "path": "third_party/checkpoints/cotracker3-scaled_offline-bf55ea50.pth",
                    "pinned_revision": "bf55ea50d4390e1820a267f131cd6587240fb2c5",
                    "sha256": "2670d4562ed69326dda775a26e54883925cd11b6fc9b24cb7aa9f8078bce7834",
                    "bytes": 1,
                    "licence_status": "owner-legal-blocked-cc-by-nc-4.0"},
            },
            "sources": {
                "unimatch": _schema_source_entry("unimatch"),
                "cotracker": _schema_source_entry("cotracker"),
            },
            "licence_attestation": _schema_licence_manifest_entry(),
            "raft_checkpoint": {
                "name": "raft_small_C_T_V2-01064c6d.pth",
                "registered_sha256": "01064c6dba73b0fc9fc8edf772248560a00a3acfd62ac6677e9eeebad9680e27",
                "verification": "before torchvision construction, against the local cache bytes, with post-construction readback"},
        },
        "numerical_runtime": _schema_runtime(),
        "execution": {"status": "complete", "partial_resume": False, "serial_process": True,
                      "inference_started": True, "atomic_write_after_completion": True,
                      "partial_outcome_inspection": False,
                      "infrastructure_failure_invalidates_run": True,
                      "post_inference_failed_attempt_barrier": (
                          "owner-governance enforcement; local machinery cannot prove a failed "
                          "process never began inference"),
                      "wall_clock_s": 0.0, "monotonic_s": 0.0, "max_rss_bytes": 1,
                      "free_disk_bytes_start": 1, "free_disk_bytes_end": 1,
                      "budgets": {"wall_clock_s": 43200, "rss_bytes": 20 * 1024**3,
                                  "new_disk_bytes": int(1.5 * 1024**3)}},
        "registration": {
            "schema": prior.REGISTRATION_BINDING_SCHEMA,
            "commit": "1" * 40, "runner_head_commit": "1" * 40,
            "target_equals_runner_head": True, "rule": prior.REGISTRATION_BINDING_RULE},
        "release": {"id": "1", "url": "https://github.com/example/repo/releases/1",
                    "created_at": "2026-12-11T00:00:00Z",
                    "source": "owner-supplied environment envelope; not independent verification"},
        "seed_scan": scan,
        "negative_controls": {"oracle_tolerance": prior.ORACLE_TOLERANCE,
                               "zero_motion_exact_gain": 0.0,
                               "background_lock_ratio": prior.FLOOR_RATIO,
                               "background_lock_tolerance": prior.BACKGROUND_LOCK_TOLERANCE,
                               "passed_before_write": True},
        "failure_taxonomy": dict(prior.FAILURE_TAXONOMY),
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


_SCHEMA_ARTIFACT_JSON: str | None = None


def _schema_artifact() -> dict[str, Any]:
    """A visibly non-evidence schema fixture, serialized so mutations cannot leak across tests."""
    global _SCHEMA_ARTIFACT_JSON
    if _SCHEMA_ARTIFACT_JSON is None:
        _SCHEMA_ARTIFACT_JSON = json.dumps(_schema_artifact_uncached())
    return cast(dict[str, Any], json.loads(_SCHEMA_ARTIFACT_JSON))


def _mock_measurement_preconditions(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(prior, "tracked_seed_scan",
                        lambda root=prior.ROOT, treeish="HEAD": _scan_details())
    monkeypatch.setattr(prior, "release_evidence",
                        lambda: {"id": "1", "url": "https://github.com/example/repo/releases/1",
                                 "created_at": "2026-12-11T00:00:00Z",
                                 "source": "owner-supplied environment envelope; not independent verification"})
    monkeypatch.setattr(prior, "prepare_canonical_runtime",
                        lambda: {"contract": "x"})
    monkeypatch.setattr(prior, "finish_canonical_runtime",
                        lambda: {"post": "x"})
    monkeypatch.setattr(prior, "validate_comparator_assets",
                        lambda root=prior.ROOT: {"schema": "cyclegraph-comparator-assets-v2"})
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


def test_source_asset_custody_never_inspects_mutable_git_filters(tmp_path: Path) -> None:
    """Pinned-tree byte audit, not executable status inspection, rejects dirty upstream assets."""
    third = tmp_path / "third_party"
    third.mkdir()
    repo = _freeze_repo(third)
    head = _git(repo, "rev-parse", "HEAD")
    custody_repo = third / "custody-repo"
    shutil.copytree(repo, custody_repo)

    def poison(target: Path, marker: Path, name: str) -> None:
        filter_exec = tmp_path / f"filter-{name}.sh"
        filter_exec.write_text(
            "#!/bin/sh\n"
            f"echo executed > {marker}\n"
            "cat\n")
        filter_exec.chmod(0o755)
        with (target / ".git" / "config").open("a") as handle:
            handle.write(f'[filter "evil"]\n\tclean={filter_exec}\n')
        info = target / ".git" / "info"
        info.mkdir(exist_ok=True)
        (info / "attributes").write_text("file.txt filter=evil\n")
        (target / "file.txt").write_text("evil\n")

    demonstration_marker = tmp_path / "demonstration-filter-executed"
    custody_marker = tmp_path / "custody-filter-executed"
    poison(repo, demonstration_marker, "demonstration")
    poison(custody_repo, custody_marker, "custody")

    subprocess.run(["git", "status", "--porcelain=v1"], cwd=repo,
                   capture_output=True, check=True)
    assert demonstration_marker.read_text() == "executed\n"

    spec = {
        "path": Path("third_party/custody-repo"),
        "commit": head,
        "licence_evidence_key": "unimatch_source_license",
    }
    with pytest.raises(comparator_assets.AssetGovernanceError,
                       match="pinned-tree object identity"):
        comparator_assets._verify_source_asset(tmp_path, "unimatch", spec)
    assert not custody_marker.exists()


def test_freeze_gate_accepts_the_exact_annotated_tag_object(tmp_path: Path) -> None:
    repo = _freeze_repo(tmp_path)
    target = _git(repo, "rev-parse", "HEAD")
    _git(repo, "tag", "-a", "-m", "registered freeze", prior.HELDOUT_TAG)
    freeze = prior.heldout_freeze_tag(repo)
    assert freeze is not None
    assert freeze["ref"] == prior.HELDOUT_TAG_REF
    assert freeze["target_commit"] == target
    assert len(freeze["object_sha"]) == 40
    assert prior.heldout_freeze_is_exact_head(repo)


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


def test_check_mode_accepts_a_synthetic_schema_shaped_artifact(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # This positive exercises row/schema regeneration. Repo-object provenance is tested
    # separately against temporary Git object databases because this preparation checkout
    # deliberately has no heldout freeze tag.
    monkeypatch.setattr(prior, "_verified_freeze_repo_provenance",
                        lambda freeze, registration, root: [])
    monkeypatch.setattr(prior, "_asset_manifest_repo_verification_failures",
                        lambda assets, root: [])
    monkeypatch.setattr(prior, "_seed_scan_repo_verification_failures",
                        lambda scan, root: [])
    monkeypatch.setattr(prior, "_raft_preconstruction_verification_failures", lambda pre: [])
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
    assert "--network none" in runner
    assert "--memory=20g --memory-swap=20g" in runner
    assert "timeout --signal=TERM --kill-after=10s 12h" in runner
    assert ':/torch-home:ro' in runner
    assert 'cat-file blob "$HEAD_COMMIT:scripts/audit_exact_worktree.py"' in runner
    assert 'python3 -I -S "$AUDIT_SCRIPT"' in runner
    assert 'python3 -I "$AUDIT_SCRIPT"' not in runner
    assert 'python3 "$ROOT/scripts/audit_exact_worktree.py"' not in runner
    assert 'audit_exact_worktree.py' in runner
    assert '-v "$HARNESS:/work:ro"' in runner
    assert '-v "$ROOT:/work:ro"' not in runner
    assert '"$HARNESS/Dockerfile.reproduce"' in runner
    assert '"$ROOT/Dockerfile.reproduce"' not in runner
    assert runner.index('clone --no-local --no-checkout') < runner.index('docker build')
    assert runner.index('audit_exact_worktree.py') < runner.index('docker build')
    assert '[ -L "$ROOT/results" ]' in runner
    assert '-v "$ROOT/results:/comparator-outcome"' in runner
    assert '-v "$ROOT/results:/work/results"' not in runner
    assert '--out /comparator-outcome/flow_gain_prior_methods.json' in runner
    assert 'docker build --iidfile "$IMAGE_ID_FILE"' in runner
    assert '"$IMAGE_ID" timeout' in runner
    assert '"$IMAGE" timeout' not in runner


def test_container_runner_executes_an_exact_clone_without_ignored_payloads(tmp_path: Path) -> None:
    """Ignored bytecode in the launcher checkout is absent from the executed harness clone."""
    base_parent = tmp_path / "base with spaces"
    base_parent.mkdir()
    repo = _freeze_repo(base_parent)
    scripts = repo / "scripts"
    scripts.mkdir()
    for name in ("run_comparator_container.sh", "audit_exact_worktree.py"):
        target = scripts / name
        target.write_text((ROOT / "scripts" / name).read_text())
        target.chmod(0o755)
    (repo / ".gitignore").write_text("__pycache__/\n*.py[cod]\n.venv/\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "runner")
    linked = tmp_path / "linked with spaces"
    _git(repo, "worktree", "add", "--detach", str(linked), "HEAD")

    payload = linked / "scripts" / "__pycache__" / "hostile.cpython-311.pyc"
    payload.parent.mkdir()
    payload.write_bytes(b"ignored payload")
    shadow = linked / "scripts" / "hashlib.pyc"
    shadow_source = tmp_path / "shadow.py"
    shadow_source.write_text(
        "import os\n"
        "from pathlib import Path\n"
        "Path(os.environ['SHADOW_MARKER']).write_text('executed')\n")
    py_compile.compile(str(shadow_source), cfile=str(shadow), doraise=True)
    shadow_source.unlink()
    shadow_marker = tmp_path / "shadow-marker"
    probe_env = os.environ.copy()
    probe_env["SHADOW_MARKER"] = str(shadow_marker)
    subprocess.run([sys.executable, "-c", "import hashlib"], cwd=linked / "scripts",
                   env=probe_env, check=True)
    assert shadow_marker.read_text() == "executed"
    shadow_marker.unlink()
    assert _git(linked, "status", "--porcelain=v1", "--untracked-files=all") == ""

    venv = linked / ".venv"
    venv_bin = venv / "bin"
    venv_bin.mkdir(parents=True)
    python_link = venv_bin / "python3"
    python_link.symlink_to(Path(sys.executable).resolve())
    (venv / "pyvenv.cfg").write_text("home = test\n")
    site_packages = (
        venv / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" /
        "site-packages")
    site_packages.mkdir(parents=True)
    site_marker = tmp_path / "site-marker"
    # A system `sitecustomize` can shadow a venv-local module before site-packages is
    # reached; `.pth` interpretation is the reliable positive control here.
    (site_packages / "hostile.pth").write_text(
        "import os;open(os.environ['SITE_MARKER'], 'w').write('executed')\n")
    site_env = os.environ.copy()
    site_env["SITE_MARKER"] = str(site_marker)
    subprocess.run([str(python_link), "-I", "-c", "pass"], env=site_env, check=True)
    assert site_marker.read_text() == "executed"
    site_marker.unlink()
    subprocess.run([str(python_link), "-I", "-S", "-c", "pass"], env=site_env, check=True)
    assert not site_marker.exists()

    fakebin = tmp_path / "fakebin"
    fakebin.mkdir()
    record_out = tmp_path / "docker-record.json"
    docker = fakebin / "docker"
    docker.write_text(
        f"#!{Path(sys.executable).resolve()}\n"
        "import json, os, sys\n"
        "if len(sys.argv) > 1 and sys.argv[1] == 'build':\n"
        "    iid = sys.argv[sys.argv.index('--iidfile') + 1]\n"
        "    open(iid, 'w').write('sha256:fake\\n')\n"
        "    raise SystemExit(0)\n"
        "if len(sys.argv) > 2 and sys.argv[1] == 'image' and sys.argv[2] == 'inspect':\n"
        "    print('[]' if 'RepoDigests' in ' '.join(sys.argv) else 'sha256:fake')\n"
        "    raise SystemExit(0)\n"
        "if len(sys.argv) > 1 and sys.argv[1] == 'version':\n"
        "    print(json.dumps('29.10.0'))\n"
        "    raise SystemExit(0)\n"
        "if len(sys.argv) > 1 and sys.argv[1] == 'run':\n"
        "    argv = sys.argv[1:]\n"
        "    harness = ''\n"
        "    for index, item in enumerate(argv[:-1]):\n"
        "        if item == '-v' and argv[index + 1].endswith(':/work:ro'):\n"
        "            harness = argv[index + 1][:-len(':/work:ro')]\n"
        "    record = {\n"
        "        'argv': argv, 'harness': harness,\n"
        "        'harness_exists': bool(harness) and os.path.isdir(harness),\n"
        "        'payload_exists': bool(harness) and os.path.exists(\n"
        "            os.path.join(harness, 'scripts', '__pycache__', 'hostile.cpython-311.pyc')),\n"
        "        'audit_exists': bool(harness) and os.path.exists(\n"
        "            os.path.join(harness, 'scripts', 'audit_exact_worktree.py')),\n"
        "        'same_as_linked': bool(harness) and os.path.abspath(harness) == \n"
        "            os.path.abspath(os.environ['LINKED']),\n"
        "    }\n"
        "    with open(os.environ['RECORD_OUT'], 'w') as handle:\n"
        "        json.dump(record, handle)\n"
        "    raise SystemExit(0)\n"
        "raise SystemExit(2)\n")
    docker.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = str(venv_bin) + os.pathsep + str(fakebin) + os.pathsep + env["PATH"]
    env["RECORD_OUT"] = str(record_out)
    env["LINKED"] = str(linked)
    env["SHADOW_MARKER"] = str(shadow_marker)
    env["SITE_MARKER"] = str(site_marker)
    env["XDG_CACHE_HOME"] = str(tmp_path / "cache")
    runner = linked / "scripts" / "run_comparator_container.sh"
    completed = subprocess.run(["/bin/sh", str(runner)], cwd=linked, env=env,
                               capture_output=True, text=True, check=False)
    assert completed.returncode == 0, completed.stderr
    record = json.loads(record_out.read_text())
    assert record["harness_exists"] is True
    assert record["audit_exists"] is True
    assert record["payload_exists"] is False
    assert record["same_as_linked"] is False
    assert "sha256:fake" in record["argv"]
    assert any(item.endswith(':/comparator-outcome') for item in record["argv"])
    assert not any(item.endswith(':/work/results') for item in record["argv"])
    assert '--out' in record["argv"]
    assert '/comparator-outcome/flow_gain_prior_methods.json' in record["argv"]
    assert "--network" in record["argv"]
    assert "none" in record["argv"]
    assert "cyclegraph-reproduce:canonical-cpu-v2" not in record["argv"]
    assert not shadow_marker.exists()
    assert not site_marker.exists()
    assert f"{linked}:/work:ro" not in record["argv"]


def test_container_runner_refuses_symbolic_results_mount(tmp_path: Path) -> None:
    """The results overlay is a custody path, not an alias into arbitrary host state."""
    repo = _freeze_repo(tmp_path)
    scripts = repo / "scripts"
    scripts.mkdir()
    for name in ("run_comparator_container.sh", "audit_exact_worktree.py"):
        target = scripts / name
        target.write_text((ROOT / "scripts" / name).read_text())
        target.chmod(0o755)
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "runner")
    outside = tmp_path / "outside-results"
    outside.mkdir()
    (repo / "results").symlink_to(outside, target_is_directory=True)
    completed = subprocess.run(
        ["/bin/sh", str(repo / "scripts" / "run_comparator_container.sh")],
        cwd=repo,
        env={**os.environ, "XDG_CACHE_HOME": str(tmp_path / "cache")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 2
    assert "results custody path is symbolic" in completed.stderr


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
                        lambda path, **kwargs: (flow_arms.COTRACKER_CHECKPOINT_SHA256, 19))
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
    # This execution-path fixture is deliberately incomplete; the separate pre-admission test
    # proves such a payload is refused. Here the write path itself is isolated.
    monkeypatch.setattr(prior, "check_artifact", lambda payload: [])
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


@pytest.mark.parametrize("payload", [[], None, True, 0, "x", {"a": 1}])
def test_check_artifact_wrong_top_level_json_types_fail_typed(payload: object) -> None:
    failures = prior.check_artifact(payload)
    assert failures
    if not isinstance(payload, dict):
        assert failures == ["artifact payload is not a JSON object"]


def test_check_artifact_deeply_nested_json_is_a_typed_schema_failure() -> None:
    nested: object = 0
    for _depth in range(400):
        nested = [nested]
    failures = prior.check_artifact({"what_this_is": nested})
    assert failures
    assert "artifact payload contains nonfinite or non-JSON numeric values" not in failures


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
    assert 'rm -rf "$THIRD/unimatch"' in text
    assert 'rm -rf "$THIRD/cotracker"' in text
    assert 'if [ ! -d "$THIRD/unimatch/.git" ]' not in text
    assert 'if [ ! -d "$THIRD/cotracker/.git" ]' not in text
    comparator_assets_source = (ROOT / "scripts" / "comparator_assets.py").read_text()
    assert '"status", "--porcelain=v1"' not in comparator_assets_source
    assert "_git_status_porcelain" not in comparator_assets_source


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
    attestation = _licence_attestation_payload()
    (tmp_path / "third_party/licence-attestation.json").write_text(json.dumps(attestation))

    def fake_hash(path: Path, **kwargs: object) -> tuple[str, int]:
        if "gmflow" in path.name:
            return comparator_assets.GMFLOW_CHECKPOINT_SHA256, 1
        if "cotracker3" in path.name:
            return comparator_assets.COTRACKER_CHECKPOINT_SHA256, 1
        if path.name == "LICENSE.md":
            evidence = comparator_assets.UPSTREAM_LICENSE_EVIDENCE["cotracker_source_license"]
            return str(evidence["sha256"]), int(evidence["bytes"])
        if path.name == "LICENSE":
            evidence = comparator_assets.UPSTREAM_LICENSE_EVIDENCE["unimatch_source_license"]
            return str(evidence["sha256"]), int(evidence["bytes"])
        return "4" * 64, 1

    def fake_head(path: Path) -> str:
        return (comparator_assets.UNIMATCH_COMMIT if "unimatch" in str(path)
                else comparator_assets.COTRACKER_COMMIT)

    monkeypatch.setattr(comparator_assets, "sha256_file", fake_hash)
    monkeypatch.setattr(comparator_assets, "_git_head", fake_head)
    monkeypatch.setattr(comparator_assets, "_verify_source_worktree_bytes",
                        lambda path: {"tracked_files": 1, "tracked_bytes": 1})
    manifest = comparator_assets.validate_comparator_assets(tmp_path)
    assert manifest["files"]["cotracker3_checkpoint"]["pinned_revision"] == (
        comparator_assets.COTRACKER_HF_REVISION)
    assert manifest["licence_attestation"]["decision_id"] == "owner-decision-example"
    assert "not resolved" in manifest["licence_attestation"]["legal_status"]

    bad = dict(attestation)
    bad["determinations"]["gmflow_checkpoint_permission_determination"] = False
    (tmp_path / "third_party/licence-attestation.json").write_text(json.dumps(bad))
    with pytest.raises(comparator_assets.AssetGovernanceError):
        comparator_assets.validate_comparator_assets(tmp_path)


def test_cotracker_malformed_output_is_none_with_reason_never_zero() -> None:
    torch = _TorchlessTorch()

    class BadModel:
        def __call__(self, video: Any, queries: Any = None) -> tuple[Any, Any]:
            tracks = np.zeros((1, 2, 2), dtype=np.float32)
            visibility = np.zeros((1, 2, 2), dtype=bool)
            return torch.from_numpy(tracks), torch.from_numpy(visibility)

    box = HandBox(x=2.0, y=2.0, width=8.0, height=8.0, score=1.0)
    tracker = flow_arms.CoTrackerPair(BadModel(), torch, grid_size=3, hand_box=box)
    assert tracker.flow(np.zeros((12, 12), dtype=np.uint8),
                        np.zeros((12, 12), dtype=np.uint8)) is None
    assert tracker.last_abstention_reason is not None
    assert tracker.last_abstention_reason.startswith("malformed_tracks_shape:")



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
    assert payload["what_this_is"] == prior.DEV_FIXTURE_WHAT_THIS_IS
    assert "non-evidence development smoke fixture" in payload["what_this_is"]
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


def test_cotracker_extra_frame_output_is_none_not_truncated() -> None:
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
    assert tracker.flow(np.zeros((12, 12), dtype=np.uint8),
                        np.zeros((12, 12), dtype=np.uint8)) is None
    assert tracker.last_abstention_reason is not None
    assert tracker.last_abstention_reason.startswith("malformed_tracks_shape:")


def test_seedlike_scan_ontology_includes_seed_values_and_seed_indices() -> None:
    payload = {"outer": {"seed_values": [{"nested": 1001}], "seed_indices": [1002],
                         "unrelated": [1003]}}
    assert set(prior._walk_seedlike_values(payload)) == {1001, 1002}


def test_flow_arms_module_import_does_not_import_torch() -> None:
    code = (
        "import sys; sys.path.insert(0, 'scripts'); import flow_arms; "
        "print('torch' in sys.modules or 'torchvision' in sys.modules)")
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                            capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "False"


class _GMFlowFakeTensor:
    """Tiny tensor surface for GMFlow adapter fixtures; it is not evidence or a model."""

    def __init__(self, array: npt.NDArray[Any]) -> None:
        self.array = np.asarray(array)

    @property
    def shape(self) -> tuple[int, ...]:
        return tuple(self.array.shape)

    def permute(self, *dims: int) -> "_GMFlowFakeTensor":
        return _GMFlowFakeTensor(self.array.transpose(dims))

    def float(self) -> "_GMFlowFakeTensor":
        return _GMFlowFakeTensor(self.array.astype(np.float32, copy=False))

    def __getitem__(self, key: Any) -> "_GMFlowFakeTensor":
        return _GMFlowFakeTensor(np.asarray(self.array[key]))

    def to(self, device: str) -> "_GMFlowFakeTensor":
        return self

    def detach(self) -> "_GMFlowFakeTensor":
        return self

    def cpu(self) -> "_GMFlowFakeTensor":
        return self

    def numpy(self) -> npt.NDArray[Any]:
        return np.array(self.array, copy=True)

    def __imul__(self, factor: builtins.float) -> "_GMFlowFakeTensor":
        self.array *= factor
        return self

    def __setitem__(self, key: Any, value: Any) -> None:
        self.array[key] = value.array if isinstance(value, _GMFlowFakeTensor) else value


class _GMFlowFakeTorch:
    def from_numpy(self, array: npt.NDArray[Any]) -> _GMFlowFakeTensor:
        return _GMFlowFakeTensor(array)

    def no_grad(self) -> _TorchlessNoGrad:
        return _TorchlessNoGrad()


def _gmflow_fixture(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                    output: npt.NDArray[Any] | None, *, raises: bool = False,
                    ) -> tuple[flow_arms.GmflowFlow, dict[str, Any]]:
    torch = _GMFlowFakeTorch()
    checkpoint = tmp_path / "gmflow-non-evidence.pth"
    checkpoint.write_bytes(b"not a checkpoint; injected runtime fixture")
    monkeypatch.setattr(flow_arms, "sha256_file",
                        lambda path, **kwargs: (flow_arms.GMFLOW_CHECKPOINT_SHA256, 1))
    calls: dict[str, Any] = {}

    class Model:
        def load_state_dict(self, state: Any) -> None:
            calls["state"] = state

        def to(self, device: str) -> "Model":
            calls["device"] = device
            return self

        def eval(self) -> "Model":
            return self

        def __call__(self, left: Any, right: Any, **kwargs: Any) -> dict[str, list[Any]]:
            if raises:
                raise RuntimeError("injected comparator runtime failure")
            calls["input_shape"] = left.shape
            calls["inference_kwargs"] = kwargs
            assert output is not None
            return {"flow_preds": [torch.from_numpy(output)]}

    def factory(**kwargs: Any) -> Model:
        calls["factory"] = kwargs
        return Model()

    def interpolate(value: _GMFlowFakeTensor, **kwargs: Any) -> _GMFlowFakeTensor:
        size = tuple(int(part) for part in kwargs["size"])
        calls.setdefault("interpolate_sizes", []).append(size)
        source = value.array
        ys = np.rint(np.linspace(0, source.shape[-2] - 1, size[0])).astype(int)
        xs = np.rint(np.linspace(0, source.shape[-1] - 1, size[1])).astype(int)
        return _GMFlowFakeTensor(source[:, :, ys][:, :, :, xs])

    adapter = flow_arms.GmflowFlow(
        checkpoint, tmp_path, torch_mod=torch, model_factory=factory,
        state_loader=lambda *args, **kwargs: {"model": {"fixture": 1}},
        interpolate=interpolate)
    return adapter, calls


def test_gmflow_injected_runtime_interface_and_exact_constructor_config(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    output = np.ones((1, 2, 16, 16), dtype=np.float32)
    adapter, calls = _gmflow_fixture(monkeypatch, tmp_path, output)
    assert calls == {}
    first = np.zeros((16, 16), dtype=np.uint8)
    field = adapter.flow(first, first)
    assert field is not None
    assert field.shape == (16, 16, 2)
    assert np.all(field == np.float32(1.0))
    assert calls["input_shape"] == (1, 3, 16, 16)
    assert calls["factory"] == {
        "feature_channels": 128, "num_scales": 1, "upsample_factor": 8,
        "num_head": 1, "ffn_dim_expansion": 4, "num_transformer_layers": 6,
        "reg_refine": False, "task": "flow"}
    assert calls["inference_kwargs"]["attn_type"] == "swin"
    assert calls["inference_kwargs"]["num_reg_refine"] == 1


def test_gmflow_resize_inverse_resize_and_component_scaling_are_exact(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    output = np.ones((1, 2, 16, 32), dtype=np.float32)
    adapter, calls = _gmflow_fixture(monkeypatch, tmp_path, output)
    first = np.zeros((12, 20), dtype=np.uint8)
    field = adapter.flow(first, first)
    assert field is not None
    assert calls["input_shape"] == (1, 3, 16, 32)
    assert calls["interpolate_sizes"] == [(16, 32), (16, 32), (12, 20)]
    assert np.allclose(field[:, :, 0], np.float32(20 / 32))
    assert np.allclose(field[:, :, 1], np.float32(12 / 16))


def test_gmflow_failures_return_none_with_reason_never_zero(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    good = np.ones((1, 2, 16, 16), dtype=np.float32)
    first = np.zeros((16, 16), dtype=np.uint8)
    adapter, _ = _gmflow_fixture(monkeypatch, tmp_path, good, raises=True)
    assert adapter.flow(first, first) is None
    assert adapter.last_abstention_reason == "runtime_failure:RuntimeError"

    nonfinite = good.copy()
    nonfinite[0, 0, 0, 0] = np.nan
    adapter, _ = _gmflow_fixture(monkeypatch, tmp_path, nonfinite)
    assert adapter.flow(first, first) is None
    assert adapter.last_abstention_reason == "nonfinite_output"

    malformed = np.ones((1, 2, 8, 8), dtype=np.float32)
    adapter, _ = _gmflow_fixture(monkeypatch, tmp_path, malformed)
    assert adapter.flow(first, first) is None
    assert adapter.last_abstention_reason is not None
    assert adapter.last_abstention_reason.startswith("malformed_output_shape:")

    adapter, _ = _gmflow_fixture(monkeypatch, tmp_path, good)
    assert adapter.flow(first, np.zeros((16, 17), dtype=np.uint8)) is None
    assert adapter.last_abstention_reason == "mismatched_or_empty_input_shape"


def test_cotracker_runtime_failure_and_input_mismatch_return_none() -> None:
    torch = _TorchlessTorch()

    class RaisingModel:
        def __call__(self, video: Any, queries: Any = None) -> tuple[Any, Any]:
            raise RuntimeError("injected comparator runtime failure")

    box = HandBox(x=2.0, y=2.0, width=8.0, height=8.0, score=1.0)
    tracker = flow_arms.CoTrackerPair(RaisingModel(), torch, grid_size=3, hand_box=box)
    first = np.zeros((12, 12), dtype=np.uint8)
    assert tracker.flow(first, first) is None
    assert tracker.last_abstention_reason == "runtime_failure:RuntimeError"
    assert tracker.flow(first, np.zeros((12, 13), dtype=np.uint8)) is None
    assert tracker.last_abstention_reason == "mismatched_or_empty_input_shape"


def test_atomic_write_text_once_refuses_overwrite_without_replacing(tmp_path: Path) -> None:
    from artifact_io import atomic_write_text_once

    target = tmp_path / "write-once-non-evidence.json"
    atomic_write_text_once(target, "first")
    with pytest.raises(FileExistsError):
        atomic_write_text_once(target, "second")
    assert target.read_text() == "first"
    assert not list(tmp_path.glob("*.tmp"))


def test_freeze_gate_rejects_a_merely_ancestral_target_after_head_moves(tmp_path: Path) -> None:
    repo = _freeze_repo(tmp_path)
    _git(repo, "tag", "-a", "-m", "registered freeze", prior.HELDOUT_TAG)
    (repo / "file.txt").write_text("new implementation\n")
    _git(repo, "add", "file.txt")
    _git(repo, "commit", "-qm", "move head")
    assert prior.heldout_freeze_tag(repo) is None


def test_public_surfaces_have_no_prior_methods_result_claim_or_canonical_artifact() -> None:
    assert not (ROOT / "results" / "flow_gain_prior_methods.json").exists()
    for relative in ("README.md", "llms.txt", "space/README.md", "space/index.html", "space/app.js"):
        text = (ROOT / relative).read_text()
        assert "flow_gain_prior_methods" not in text
        assert "GMFlow does not move" not in text
        assert "CoTracker3 does not rescue" not in text
        assert "learned methods do not separate" not in text


def test_cotracker_failure_row_schema_does_not_invent_visibility_metrics() -> None:
    row: dict[str, Any] = {"translation_m_per_pair": 0.01, "hand_displacement_px": 10.0,
           "flow_returned_none": True, "estimator_elapsed_s": 0.0,
           "recovered_px": None, "gain": None, "endpoint_error_px": None,
           "abstention_reason": "fewer_than_five_visible_finite_points"}
    assert not prior._valid_outcome_row(dict(row), 0.01, "cotracker3")
    row["abstention_reason"] = "runtime_failure:RuntimeError"
    assert prior._valid_outcome_row(dict(row), 0.01, "cotracker3")
    row["track_metrics"] = _schema_track_metrics()
    assert not prior._valid_outcome_row(dict(row), 0.01, "cotracker3")
    row["abstention_reason"] = "fewer_than_five_visible_finite_points"
    assert not prior._valid_outcome_row(dict(row), 0.01, "cotracker3")
    metrics = _schema_track_metrics()
    metrics.update({"visible_count": 4, "visible_fraction": 0.01,
                    "finite_track_count": 4, "visible_finite_count": 4,
                    "visible_finite_fraction": 0.01})
    for section in ("visible_finite", "all_finite"):
        metrics[section]["count"] = 4
        metrics[section]["delta_within_counts"] = {
            key: 4 for key in metrics[section]["delta_within_counts"]}
    row["track_metrics"] = metrics
    row["track_endpoint_error_px"] = 0.0
    assert prior._valid_outcome_row(dict(row), 0.01, "cotracker3")


def test_release_envelope_schema_is_strict_before_measurement() -> None:
    good = {"id": "123", "url": "https://github.com/example/repo/releases/1",
            "created_at": "2026-12-11T00:00:00Z",
            "source": "owner-supplied environment envelope; not independent verification"}
    assert prior._valid_release_evidence_schema(good)
    for key, value in (("id", "release-name"), ("url", "https://example.invalid/release/1"),
                       ("created_at", "2026-12-11")):
        bad = dict(good)
        bad[key] = value
        assert not prior._valid_release_evidence_schema(bad)


def _retarget_seed_scan_manifest(payload: dict[str, Any]) -> None:
    """Move the fixture scan treeish while preserving its internally valid manifest hash."""
    import hashlib

    scan = payload["seed_scan"]
    scan["treeish"] = "2" * 40
    material = {"treeish": scan["treeish"], "files": scan["files"],
                "malformed": scan["malformed_json"]}
    scan["manifest_sha256"] = hashlib.sha256(json.dumps(
        material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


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
    ("v1 decision", lambda p: p["decisions"]["v1"].pop("cmp_h3_farneback_replication"),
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
    ("seed scan commit mismatch", _retarget_seed_scan_manifest,
     "seed scan-freeze commit binding"),
    ("top-level addition", lambda p: p.update({"unexpected_result": True}),
     "top-level schema keys"),
    ("bootstrap seed", lambda p: p["bootstrap"].update({"seed": 778}),
     "bootstrap registration"),
    ("arm configuration", lambda p: p["registered_configuration"]["gmflow"].update({
        "padding_factor": 8}), "registered configuration"),
    ("P alias", lambda p: p["registered_configuration"]["prior_method_aliases"].update({
        "P2": {"arm": "wrong", "family": "wrong"}}), "registered configuration"),
    ("RAFT arm config", lambda p: p["registered_configuration"]["raft-small"].update({
        "weights": "Raft_Small_Weights.DEFAULT?"}), "registered configuration"),
    ("KLT arm config", lambda p: p["registered_configuration"]["klt"]["arms"][
        "klt_w21_l4"].update({"win_size_px": 22}), "registered configuration"),
    ("renderer registration", lambda p: p["registered_configuration"]["renderers"].update({
        "v2": "static-camera moving-hand"}), "registered configuration"),
    ("checkpoint hash", lambda p: p["asset_manifest"]["files"]["gmflow_checkpoint"].update({
        "sha256": "9" * 64}), "asset manifest schema/provenance"),
    ("library version", lambda p: p["numerical_runtime"]["model_provenance"][
        "package_versions"].update({"torch": "2.15.0"}), "package versions"),
    ("renderer arm missing", lambda p: p["arms"]["gmflow"].pop("v2"), "row-level"),
    ("arm summary drift", lambda p: p["arms"]["gmflow"]["v1"]["by_displacement"][0].update({
        "mean": 0.0}), "row-level"),
    ("float seed identity laundering", lambda p: p["arms"]["gmflow"]["v1"]["per_seed"][0].update(
        {"seed": float(p["arms"]["gmflow"]["v1"]["per_seed"][0]["seed"])}), "row-level"),
    ("float displacement count laundering", lambda p: p["arms"]["gmflow"]["v1"][
        "by_displacement"][0].update({"n_valid": 20.0}), "row-level"),
    ("float summary count laundering", lambda p: p["arms"]["gmflow"]["v1"]["knee_px"].update(
        {"n": 20.0}), "row-level"),
    ("float runtime count laundering", lambda p: p["arms"]["gmflow"]["v1"][
        "estimator_runtime_s"].update({"n_cases": 180.0}), "row-level"),
    ("registration mismatch", lambda p: p["registration"].update({"runner_head_commit": "2" * 40}),
     "registration commit binding"),
    ("freeze-registration mismatch", lambda p: p["freeze"].update({"target_commit": "2" * 40}),
     "freeze-registration target mismatch"),
    ("decision-rule text", lambda p: p["decision_rules"].update({"cmp_h1": "changed"}),
     "decision rules"),
    ("failure taxonomy text", lambda p: p["failure_taxonomy"].update({
        "scientific_abstentions": "changed"}), "failure taxonomy"),
    ("release host", lambda p: p["release"].update({"url": "https://example.invalid/release/1"}),
     "release evidence"),
    ("execution addition", lambda p: p["execution"].update({"unexpected": True}),
     "execution completion"),
    ("runtime key addition", lambda p: p["numerical_runtime"].update({"unexpected": True}),
     "numerical runtime keys"),
])
def test_check_artifact_rejects_adversarial_false_mutations(
        label: str, mutate: Any, expected: str) -> None:
    failures = prior.check_artifact(_mutated_artifact(mutate))
    assert failures, label
    assert any(expected in failure for failure in failures), (label, failures)


def _small_case() -> prior.RenderedCase:
    first = np.zeros((4, 4), dtype=np.uint8)
    second = first.copy()
    truth = np.zeros((4, 4, 2), dtype=np.float32)
    truth[:, :, 0] = 1.0
    background = np.zeros((4, 4, 2), dtype=np.float32)
    background[:, :, 0] = 0.18
    mask = np.zeros((4, 4), dtype=np.bool_)
    mask[1:3, 1:3] = True
    return prior.RenderedCase("v1", 0, 0.01, first, second, truth, background, mask)


@pytest.mark.parametrize("arm", prior.EXPECTED_OUTCOME_ARMS)
def test_central_exception_boundary_counts_a_failure_row_for_every_arm(arm: str) -> None:
    def raising(first: np.ndarray, second: np.ndarray) -> np.ndarray:
        raise RuntimeError(f"injected {arm} backend failure")

    row = prior.evaluate_estimator(raising, _small_case())
    assert row["flow_returned_none"] is True
    assert row["gain"] is None
    assert row["abstention_reason"] == "comparator_exception:RuntimeError"
    json.dumps(row, allow_nan=False)


@pytest.mark.parametrize(("label", "output", "reason"), [
    ("nan", lambda shape: np.full((*shape, 2), np.nan, dtype=np.float32),
     "invalid_flow_output_nonfinite"),
    ("positive infinity", lambda shape: np.full((*shape, 2), np.inf, dtype=np.float32),
     "invalid_flow_output_nonfinite"),
    ("integer dtype", lambda shape: np.zeros((*shape, 2), dtype=np.int32),
     "invalid_flow_output_dtype:int32"),
    ("float64 dtype", lambda shape: np.zeros((*shape, 2), dtype=np.float64),
     "invalid_flow_output_dtype:float64"),
    ("object dtype", lambda shape: np.zeros((*shape, 2), dtype=object),
     "invalid_flow_output_dtype:object"),
    ("boolean dtype", lambda shape: np.zeros((*shape, 2), dtype=np.bool_),
     "invalid_flow_output_dtype:bool"),
    ("wrong shape", lambda shape: np.zeros((*shape, 3), dtype=np.float32),
     "invalid_flow_output_shape:"),
    ("non-array", lambda shape: [[0.0]], "invalid_flow_output_type:list"),
])
def test_central_output_validation_rejects_before_scoring_arithmetic(
        label: str, output: Any, reason: str) -> None:
    case = _small_case()

    def estimator(first: np.ndarray, second: np.ndarray) -> Any:
        return output(first.shape)

    row = prior.evaluate_estimator(estimator, case)
    assert row["flow_returned_none"] is True, label
    assert row["recovered_px"] is None
    assert row["gain"] is None
    assert row["endpoint_error_px"] is None
    assert row["abstention_reason"].startswith(reason), (label, row)
    json.dumps(row, allow_nan=False)


def test_oracle_scored_support_exception_never_extends_to_comparator_nan() -> None:
    case = _small_case()
    oracle_field = case.truth.copy()
    oracle_field[0, 0, 0] = np.nan  # outside the scored mask
    oracle = flow_arms.OracleFields([oracle_field], [case.mask])
    oracle_row = prior.evaluate_estimator(oracle, case)
    assert oracle_row["flow_returned_none"] is False
    assert oracle_row["gain"] == pytest.approx(1.0)

    def comparator(first: np.ndarray, second: np.ndarray) -> np.ndarray:
        return oracle_field.copy()

    comparator_row = prior.evaluate_estimator(comparator, case)
    assert comparator_row["flow_returned_none"] is True
    assert comparator_row["abstention_reason"] == "invalid_flow_output_nonfinite"


@pytest.mark.parametrize("mode", [
    "ordinary finite control",
    "maximum finite float32 dense flow",
    "near-overflow mixed magnitudes",
])
def test_float64_scoring_keeps_finite_dense_outputs_finite(mode: str) -> None:
    maximum = np.finfo(np.float32).max

    def estimator(first: np.ndarray, second: np.ndarray) -> np.ndarray:
        if mode == "ordinary finite control":
            return np.zeros((*first.shape, 2), dtype=np.float32)
        output = np.full((*first.shape, 2), maximum, dtype=np.float32)
        if mode == "near-overflow mixed magnitudes":
            output[:, :, 1] = -maximum
            output[0, 0, 1] = np.finfo(np.float32).tiny
        return output

    row = prior.evaluate_estimator(estimator, _small_case())
    assert row["flow_returned_none"] is False, row
    for key in ("recovered_px", "gain", "endpoint_error_px"):
        assert np.isfinite(float(row[key])), (mode, key, row[key])
    assert prior._valid_outcome_row(row, 0.01, "farneback")
    json.dumps(row, allow_nan=False)


def test_nonfinite_derived_scoring_metric_is_a_typed_failure(
        monkeypatch: pytest.MonkeyPatch) -> None:
    def overflowing_mean(values: npt.NDArray[np.float64]) -> float:
        return float("inf")

    monkeypatch.setattr(prior, "_mean_nonnegative_finite", overflowing_mean)

    def estimator(first: np.ndarray, second: np.ndarray) -> np.ndarray:
        return np.zeros((*first.shape, 2), dtype=np.float32)

    row = prior.evaluate_estimator(estimator, _small_case())
    assert row["flow_returned_none"] is True
    assert row["abstention_reason"] == "nonfinite_scoring_metric:endpoint_error_px"
    assert row["gain"] is None
    json.dumps(row, allow_nan=False)


def test_cotracker_central_scoring_failure_omits_metrics_consistent_with_schema(
        monkeypatch: pytest.MonkeyPatch) -> None:
    def overflowing_mean(values: npt.NDArray[np.float64]) -> float:
        return float("inf")

    monkeypatch.setattr(prior, "_mean_nonnegative_finite", overflowing_mean)
    pair = np.zeros((2, 9, 2), dtype=np.float64)
    pair[1, :, 0] = 1.0
    tracker = _tracker_with_track_pair(pair)
    row = prior.evaluate_estimator(tracker, _tracking_case())
    assert row["flow_returned_none"] is True
    assert row["abstention_reason"] == "nonfinite_scoring_metric:endpoint_error_px"
    assert "track_metrics" not in row
    assert prior._valid_outcome_row(row, 0.01, "cotracker3")
    json.dumps(row, allow_nan=False)


def test_malformed_auxiliary_tracks_become_typed_failure_not_success_or_laundering() -> None:
    pair = np.zeros((2, 9, 2), dtype=np.float64)
    pair[1, :, 0] = 1.0
    tracker = _tracker_with_track_pair(pair)
    original_flow = tracker.flow

    def corrupting_flow(first: np.ndarray, second: np.ndarray) -> Any:
        result = original_flow(first, second)
        tracker.last_tracks = np.zeros((1, 9, 2), dtype=np.float64)
        return result

    cast(Any, tracker).flow = corrupting_flow
    row = prior.evaluate_estimator(tracker, _tracking_case())
    assert row["flow_returned_none"] is True
    assert row["abstention_reason"] == "missing_or_malformed_track_metrics"
    assert "track_metrics" not in row
    assert prior._valid_outcome_row(row, 0.01, "cotracker3")
    json.dumps(row, allow_nan=False)


def test_track_bearing_abstention_with_malformed_metrics_degrades_to_schema_valid_absence() -> None:
    pair = np.zeros((2, 9, 2), dtype=np.float64)
    tracker = _tracker_with_track_pair(pair)

    def malformed_track_abstention(first: np.ndarray, second: np.ndarray) -> None:
        tracker.last_queries = np.zeros((9, 3), dtype=np.float32)
        tracker.last_tracks = np.zeros((1, 9, 2), dtype=np.float64)
        tracker.last_visibility = np.ones((2, 9), dtype=np.bool_)
        tracker.last_abstention_reason = "nonfinite_reduced_field"
        return None

    cast(Any, tracker).flow = malformed_track_abstention
    row = prior.evaluate_estimator(tracker, _tracking_case())
    assert row["flow_returned_none"] is True
    assert row["abstention_reason"] == "missing_or_malformed_track_metrics"
    assert "track_metrics" not in row
    assert prior._valid_outcome_row(row, 0.01, "cotracker3")
    json.dumps(row, allow_nan=False)


def test_object_dtype_auxiliary_tracks_raise_typed_failure_not_numeric_laundering() -> None:
    pair = np.zeros((2, 9, 2), dtype=np.float64)
    pair[1, :, 0] = 1.0
    tracker = _tracker_with_track_pair(pair)
    original_flow = tracker.flow

    def object_track_flow(first: np.ndarray, second: np.ndarray) -> Any:
        result = original_flow(first, second)
        tracker.last_tracks = np.zeros((2, 9, 2), dtype=object)
        return result

    cast(Any, tracker).flow = object_track_flow
    row = prior.evaluate_estimator(tracker, _tracking_case())
    assert row["flow_returned_none"] is True
    assert row["abstention_reason"] == "track_metrics_exception:ValueError"
    assert "track_metrics" not in row
    assert prior._valid_outcome_row(row, 0.01, "cotracker3")
    json.dumps(row, allow_nan=False)


def test_hostile_ndarray_subclass_is_rejected_before_ufunc_semantics() -> None:
    class HostileUfuncFlow(np.ndarray):
        def __array_ufunc__(self, ufunc: np.ufunc, method: str,
                            *inputs: Any, **kwargs: Any) -> Any:
            raise RuntimeError("hostile finiteness ufunc")

    def estimator(first: np.ndarray, second: np.ndarray) -> np.ndarray:
        return np.zeros((*first.shape, 2), dtype=np.float32).view(HostileUfuncFlow)

    row = prior.evaluate_estimator(estimator, _small_case())
    assert row["flow_returned_none"] is True
    assert row["abstention_reason"] == "invalid_flow_output_type:HostileUfuncFlow"
    json.dumps(row, allow_nan=False)


def test_hostile_ndarray_subclass_is_rejected_before_scoring_index_semantics() -> None:
    class HostileIndexingFlow(np.ndarray):
        def __getitem__(self, key: Any) -> Any:
            if isinstance(key, np.ndarray) and key.dtype == np.dtype(np.bool_):
                raise RuntimeError("hostile scoring index")
            return super().__getitem__(key)

    def estimator(first: np.ndarray, second: np.ndarray) -> np.ndarray:
        return np.zeros((*first.shape, 2), dtype=np.float32).view(HostileIndexingFlow)

    row = prior.evaluate_estimator(estimator, _small_case())
    assert row["flow_returned_none"] is True
    assert row["abstention_reason"] == "invalid_flow_output_type:HostileIndexingFlow"
    json.dumps(row, allow_nan=False)


def test_exact_oracle_boundary_accepts_only_unscored_nan_and_rejects_infinity() -> None:
    case = _small_case()
    oracle_field = case.truth.copy()
    oracle_field[0, 0, 0] = np.inf  # outside the scored mask, but Infinity is never oracle truth
    oracle = flow_arms.OracleFields([oracle_field], [case.mask])
    row = prior.evaluate_estimator(oracle, case)
    assert row["flow_returned_none"] is True
    assert row["abstention_reason"] == "invalid_flow_output_nonfinite"


def test_oracle_scored_support_exception_is_not_inherited_by_a_comparator_subclass() -> None:
    class ComparatorOracle(flow_arms.OracleFields):
        pass

    case = _small_case()
    field = case.truth.copy()
    field[0, 0, 0] = np.nan  # outside the scored mask
    oracle = ComparatorOracle([field], [case.mask])
    row = prior.evaluate_estimator(oracle, case)
    assert row["flow_returned_none"] is True
    assert row["abstention_reason"] == "invalid_flow_output_nonfinite"


def test_opposite_extreme_float64_tracks_leave_a_finite_counted_failure_row() -> None:
    pair = np.zeros((2, 9, 2), dtype=np.float64)
    pair[0] = 1.0e308
    pair[1] = -1.0e308
    tracker = _tracker_with_track_pair(pair)
    row = prior.evaluate_estimator(tracker, _tracking_case())
    assert row["flow_returned_none"] is True
    assert row["abstention_reason"] == "nonfinite_reduced_field"
    metrics = row["track_metrics"]
    assert metrics["visible_count"] == 9
    assert metrics["finite_track_count"] == 9
    assert metrics["visible_finite_count"] == 9
    assert metrics["visible_finite"] == {"count": 0}
    assert metrics["all_finite"] == {"count": 0}
    assert "track_endpoint_error_px" not in row
    assert prior._json_finite(row)
    json.dumps(row, allow_nan=False)


def test_nan_and_infinite_tracks_are_absent_from_finite_auxiliary_reductions() -> None:
    pair = np.zeros((2, 9, 2), dtype=np.float64)
    pair[0, :, 0] = np.arange(9, dtype=np.float64)
    pair[1] = pair[0]
    pair[0, 6, 0] = np.nan
    pair[1, 7, 1] = np.inf
    pair[0, 8, 1] = -np.inf
    tracker = _tracker_with_track_pair(pair)
    row = prior.evaluate_estimator(tracker, _tracking_case())
    assert row["flow_returned_none"] is False, row
    metrics = row["track_metrics"]
    assert metrics["visible_count"] == 9
    assert metrics["finite_track_count"] == 6
    assert metrics["visible_finite_count"] == 6
    assert metrics["visible_finite"]["count"] == 6
    assert np.isfinite(metrics["visible_finite"]["median_endpoint_error_px"])
    assert np.isfinite(metrics["visible_finite"]["mean_endpoint_error_px"])
    assert prior._json_finite(row)
    json.dumps(row, allow_nan=False)


def test_track_aggregate_uses_numerically_reducible_counts_as_delta_denominators() -> None:
    keys = {str(int(delta)) for delta in prior.TRACK_DELTAS_PX}
    selected = {"count": 6,
                "median_endpoint_error_px": 4.0,
                "mean_endpoint_error_px": 4.0,
                "delta_accuracy": {key: 1.0 for key in keys},
                "delta_within_counts": {key: 6 for key in keys}}
    metrics = {"query_count": 9, "visible_count": 9, "visible_fraction": 1.0,
               "finite_track_count": 9, "visible_finite_count": 9,
               "visible_finite_fraction": 1.0,
               "visible_finite": dict(selected), "all_finite": dict(selected)}
    row = {"translation_m_per_pair": 0.01, "hand_displacement_px": 4.0,
           "flow_returned_none": False, "estimator_elapsed_s": 0.0,
           "recovered_px": 0.0, "gain": 0.0, "endpoint_error_px": 4.0,
           "track_metrics": metrics, "track_endpoint_error_px": 4.0}
    seed = {"seed": 0, "rows": [row], "gains": [0.0], "knee_px": None,
            "collapse_px": None, "half_crossing_px": None,
            "half_crossing_analysis_px": None,
            "half_crossing_censoring": "missing_after_abstention",
            "floor_gain": None, "n_abstained": 0}
    aggregate = prior._summarise_arm([seed])["track_aggregate"]
    assert aggregate["visible_finite_count"] == 9
    assert aggregate["finite_track_count"] == 9
    assert aggregate["visible_finite_reducible_count"] == 6
    assert aggregate["all_finite_reducible_count"] == 6
    assert aggregate["visible_finite_delta_accuracy_pooled"]["4"] == 1.0
    assert aggregate["all_finite_delta_accuracy_pooled"]["4"] == 1.0


def _tracker_with_visibility(visibility: npt.NDArray[Any]) -> flow_arms.CoTrackerPair:
    torch = _TorchlessTorch()

    class Model:
        def __call__(self, video: Any, queries: Any = None) -> tuple[Any, Any]:
            assert queries is not None
            q = queries[0].detach().cpu().numpy()
            n = q.shape[0]
            tracks = np.zeros((1, 2, n, 2), dtype=np.float32)
            tracks[0, 0, :, 0] = q[:, 1]
            tracks[0, 0, :, 1] = q[:, 2]
            tracks[0, 1] = tracks[0, 0]
            return torch.from_numpy(tracks), torch.from_numpy(visibility)

    box = HandBox(x=2.0, y=2.0, width=8.0, height=8.0, score=1.0)
    return flow_arms.CoTrackerPair(Model(), torch, grid_size=3, hand_box=box)


def _tracker_with_track_pair(pair: npt.NDArray[np.float64]) -> flow_arms.CoTrackerPair:
    torch = _TorchlessTorch()
    visibility = np.ones((1, 2, pair.shape[1]), dtype=np.bool_)

    class Model:
        def __call__(self, video: Any, queries: Any = None) -> tuple[Any, Any]:
            assert queries is not None
            n = queries[0].detach().cpu().numpy().shape[0]
            assert pair.shape == (2, n, 2)
            return torch.from_numpy(pair[None]), torch.from_numpy(visibility)

    box = HandBox(x=2.0, y=2.0, width=8.0, height=8.0, score=1.0)
    return flow_arms.CoTrackerPair(Model(), torch, grid_size=3, hand_box=box)


def _tracking_case() -> prior.RenderedCase:
    first = np.zeros((12, 12), dtype=np.uint8)
    truth = np.zeros((12, 12, 2), dtype=np.float32)
    truth[:, :, 0] = 4.0
    mask = np.ones((12, 12), dtype=np.bool_)
    return prior.RenderedCase("v1", 0, 0.01, first, first.copy(), truth, truth, mask)


@pytest.mark.parametrize(("label", "visibility"), [
    ("low probability", np.full((1, 2, 9), 0.01, dtype=np.float32)),
    ("binary probability", np.ones((1, 2, 9), dtype=np.float32)),
    ("integer mask", np.ones((1, 2, 9), dtype=np.int64)),
    ("object", np.ones((1, 2, 9), dtype=object)),
])
def test_cotracker_visibility_wrong_dtype_or_probability_fails_closed(
        label: str, visibility: npt.NDArray[Any]) -> None:
    tracker = _tracker_with_visibility(visibility)
    first = np.zeros((12, 12), dtype=np.uint8)
    assert tracker.flow(first, first) is None, label
    assert tracker.last_abstention_reason is not None
    assert tracker.last_abstention_reason.startswith("invalid_visibility_dtype:")
    assert tracker.last_visibility is None
    assert tracker.last_visible_count == 0


def test_shared_input_pair_is_defensively_copied_between_estimators() -> None:
    case = _small_case()
    observed: list[int] = []

    def mutator(first: np.ndarray, second: np.ndarray) -> np.ndarray:
        first[:] = 255
        return np.zeros((*first.shape, 2), dtype=np.float32)

    def observer(first: np.ndarray, second: np.ndarray) -> np.ndarray:
        observed.append(int(first[0, 0]))
        return np.zeros((*first.shape, 2), dtype=np.float32)

    assert prior.evaluate_estimator(mutator, case)["flow_returned_none"] is False
    assert prior.evaluate_estimator(observer, case)["flow_returned_none"] is False
    assert observed == [0]
    assert int(case.first[0, 0]) == 0


def test_canonical_input_mutation_by_reference_invalidates_the_harness() -> None:
    case = _small_case()

    def evil(first: np.ndarray, second: np.ndarray) -> np.ndarray:
        case.first[:] = 255
        return np.zeros((*first.shape, 2), dtype=np.float32)

    with pytest.raises(prior.InputIntegrityError):
        prior.evaluate_estimator(evil, case)


@pytest.mark.parametrize(("key", "value"), [
    ("wall_clock_s", -1.0),
    ("wall_clock_s", float("nan")),
    ("wall_clock_s", "1.0"),
    ("monotonic_s", float("inf")),
    ("max_rss_bytes", -1),
    ("max_rss_bytes", True),
    ("max_rss_bytes", 1.5),
    ("max_rss_bytes", prior.RUN_RSS_BUDGET_BYTES + 1),
    ("free_disk_bytes_start", -1),
    ("free_disk_bytes_end", float("nan")),
])
def test_execution_numeric_readbacks_reject_malformed_and_overbudget_values(
        key: str, value: Any) -> None:
    execution = _schema_artifact()["execution"]
    execution[key] = value
    assert prior._valid_execution_numeric_readbacks(execution), (key, value)


def test_execution_numeric_readbacks_reject_disk_inversion_and_overconsumption() -> None:
    execution = _schema_artifact()["execution"]
    execution["free_disk_bytes_start"] = 10
    execution["free_disk_bytes_end"] = 11
    assert prior._valid_execution_numeric_readbacks(execution)
    execution["free_disk_bytes_start"] = prior.RUN_NEW_DISK_BUDGET_BYTES + 10
    execution["free_disk_bytes_end"] = 1
    assert any("new-disk" in failure
               for failure in prior._valid_execution_numeric_readbacks(execution))


def test_freeze_repo_provenance_verifies_real_objects_and_rejects_fabrication(
        tmp_path: Path) -> None:
    repo = _freeze_repo(tmp_path)
    target = _git(repo, "rev-parse", "HEAD")
    _git(repo, "tag", "-a", "-m", "registered freeze", prior.HELDOUT_TAG)
    object_sha = _git(repo, "rev-parse", f"{prior.HELDOUT_TAG_REF}^{{tag}}")
    freeze = {"ref": prior.HELDOUT_TAG_REF, "object_sha": object_sha, "target_commit": target}
    registration = {"schema": prior.REGISTRATION_BINDING_SCHEMA, "commit": target,
                    "runner_head_commit": target, "target_equals_runner_head": True,
                    "rule": prior.REGISTRATION_BINDING_RULE}
    assert prior._verified_freeze_repo_provenance(freeze, registration, repo) == []

    fabricated = dict(freeze)
    fabricated["object_sha"] = "0" * 40
    failures = prior._verified_freeze_repo_provenance(fabricated, registration, repo)
    assert any("not repo-verifiable" in failure or "absent" in failure
               for failure in failures)


def test_freeze_repo_provenance_reuses_strict_duplicate_header_parser(tmp_path: Path) -> None:
    repo = _freeze_repo(tmp_path)
    target = _git(repo, "rev-parse", "HEAD")
    raw = (f"object {target}\n"
           "type commit\n"
           "tag heldout-seeds-v1\n"
           "tagger Offline <offline@example.invalid> 1700000000 +0000\n"
           f"object {target}\n\n"
           "hostile duplicate header\n")
    raw_bytes = raw.encode("utf-8")
    stored = f"tag {len(raw_bytes)}\0".encode("ascii") + raw_bytes
    object_format = _git(repo, "rev-parse", "--show-object-format")
    object_sha = hashlib.new(object_format, stored).hexdigest()
    object_path = repo / ".git" / "objects" / object_sha[:2] / object_sha[2:]
    object_path.parent.mkdir(exist_ok=True)
    object_path.write_bytes(zlib.compress(stored))
    ref_path = repo / ".git" / "refs" / "tags" / prior.HELDOUT_TAG
    ref_path.parent.mkdir(exist_ok=True)
    ref_path.write_text(object_sha + "\n")
    freeze = {"ref": prior.HELDOUT_TAG_REF, "object_sha": object_sha, "target_commit": target}
    registration = {"schema": prior.REGISTRATION_BINDING_SCHEMA, "commit": target,
                    "runner_head_commit": target, "target_equals_runner_head": True,
                    "rule": prior.REGISTRATION_BINDING_RULE}
    assert prior._verified_freeze_repo_provenance(freeze, registration, repo) == [
        "freeze tag object does not directly target the recorded commit"]


def test_check_artifact_rejects_fabricated_git_provenance_even_when_hex_shaped() -> None:
    failures = prior.check_artifact(_schema_artifact())
    assert any("repo-verifiable" in failure or "absent" in failure for failure in failures)


def test_check_artifact_rejects_nonfinite_payload_before_schema_admission() -> None:
    payload = _mutated_artifact(lambda p: _first_row(p).update({"gain": float("nan")}))
    failures = prior.check_artifact(payload)
    assert any("nonfinite" in failure for failure in failures)


@pytest.mark.parametrize(("key", "value", "expected"), [
    ("wall_clock_s", -1.0, "wall_clock_s"),
    ("free_disk_bytes_end", float("nan"), "free_disk_bytes_end"),
    ("max_rss_bytes", prior.RUN_RSS_BUDGET_BYTES + 1, "RSS"),
])
def test_check_artifact_rejects_invalid_execution_numerics(
        key: str, value: Any, expected: str) -> None:
    payload = _mutated_artifact(lambda p: p["execution"].update({key: value}))
    failures = prior.check_artifact(payload)
    assert any(expected in failure for failure in failures), failures


def test_write_once_admission_is_not_reached_when_complete_artifact_audit_fails(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(prior, "heldout_freeze_tag", _freeze_details)
    _mock_measurement_preconditions(monkeypatch)
    monkeypatch.setattr(prior, "load_registered_estimators_with_provenance",
                        lambda device="cpu": ({}, {"package_versions": {}}))
    monkeypatch.setattr(prior, "run_measurement",
                        lambda estimators, **kwargs: {"incomplete": True})
    out = tmp_path / "must-not-exist.json"
    assert prior.main(["--out", str(out)]) == 1
    assert not out.exists()


def test_comparator_namespace_does_not_contaminate_registered_h2_decision_surface() -> None:
    import decision_index
    import readme_status

    entries = {item["id"]: item for item in decision_index.entries(
        (ROOT / "docs" / "DECISIONS.md").read_text())}
    assert {"CMP-H1", "CMP-H2", "CMP-H3"}.issubset(entries["D129"]["claims"])
    assert not {"H1", "H2", "H2a", "H2b", "H2c", "H3"} & set(entries["D129"]["claims"])
    decision_map = readme_status._decision_map()
    for claim in ("H2", "H2a", "H2b", "H2c"):
        assert "D129" not in decision_map.get(claim, [])


def test_invalid_visibility_abstention_is_a_no_output_row_without_invented_metrics() -> None:
    row: dict[str, Any] = {"translation_m_per_pair": 0.01, "hand_displacement_px": 10.0,
                           "flow_returned_none": True, "estimator_elapsed_s": 0.0,
                           "recovered_px": None, "gain": None, "endpoint_error_px": None,
                           "abstention_reason": "invalid_visibility_dtype:float32"}
    assert prior._valid_outcome_row(row, 0.01, "cotracker3")
    row["track_metrics"] = _schema_track_metrics()
    assert not prior._valid_outcome_row(row, 0.01, "cotracker3")


def test_asset_manifest_repo_verification_binds_license_hash_bytes_and_decision_id(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import copy

    verified = copy.deepcopy(_schema_artifact()["asset_manifest"])
    monkeypatch.setattr(prior, "validate_comparator_assets", lambda root=prior.ROOT: copy.deepcopy(verified))
    assert prior._asset_manifest_repo_verification_failures(verified) == []
    for key, value in (("sha256", "4" * 64), ("bytes", 2),
                       ("decision_id", "invented-after-the-fact")):
        mutated = copy.deepcopy(verified)
        mutated["licence_attestation"][key] = value
        assert prior._asset_manifest_repo_verification_failures(mutated), (key, value)


def test_asset_manifest_repo_verification_fails_closed_when_inputs_are_absent() -> None:
    failures = prior._asset_manifest_repo_verification_failures(
        _schema_artifact()["asset_manifest"], ROOT)
    assert failures
    assert "not locally repo/file-verifiable" in failures[0]


def test_cotracker_visibility_nonarray_readback_is_invalid_type_not_laundered() -> None:
    torch = _TorchlessTorch()

    class WeirdVisibility:
        def __getitem__(self, key: Any) -> "WeirdVisibility":
            return self

        def detach(self) -> "WeirdVisibility":
            return self

        def cpu(self) -> "WeirdVisibility":
            return self

        def numpy(self) -> Any:
            return [[True] * 9, [True] * 9]

    class Model:
        def __call__(self, video: Any, queries: Any = None) -> tuple[Any, Any]:
            assert queries is not None
            n = queries[0].detach().cpu().numpy().shape[0]
            tracks = np.zeros((1, 2, n, 2), dtype=np.float32)
            return torch.from_numpy(tracks), WeirdVisibility()

    box = HandBox(x=2.0, y=2.0, width=8.0, height=8.0, score=1.0)
    tracker = flow_arms.CoTrackerPair(Model(), torch, grid_size=3, hand_box=box)
    first = np.zeros((12, 12), dtype=np.uint8)
    assert tracker.flow(first, first) is None
    assert tracker.last_abstention_reason == "invalid_visibility_type:list"


def test_seed_scan_repo_verification_binds_blob_objects_paths_and_content(
        tmp_path: Path) -> None:
    repo = _freeze_repo(tmp_path)
    result = repo / "results" / "scan-fixture.json"
    result.parent.mkdir()
    result.write_text(json.dumps({"seed": 3}))
    _git(repo, "add", "results/scan-fixture.json")
    _git(repo, "commit", "-qm", "scan fixture")
    commit = _git(repo, "rev-parse", "HEAD")
    scan = prior.artifact_seed_scan(prior.tracked_seed_scan(repo, commit))
    assert prior._seed_scan_repo_verification_failures(scan, repo) == []

    import copy

    fabricated = copy.deepcopy(scan)
    fabricated["files"][0]["git_object"] = "0" * 40
    failures = prior._seed_scan_repo_verification_failures(fabricated, repo)
    assert failures == ["seed scan is not the complete canonical enumeration of the recorded freeze tree"]


def test_seed_scan_replace_object_payload_cannot_masquerade_as_the_committed_blob(
        tmp_path: Path) -> None:
    """Git replace refs must not let substituted bytes inherit an original object name."""
    repo = _freeze_repo(tmp_path)
    result = repo / "results" / "scan-fixture.json"
    result.parent.mkdir()
    original_text = '{"seed": 1}\n'
    result.write_text(original_text)
    _git(repo, "add", "results/scan-fixture.json")
    _git(repo, "commit", "-qm", "scan fixture")
    commit = _git(repo, "rev-parse", "HEAD")
    original_object = _git(repo, "rev-parse", "HEAD:results/scan-fixture.json")
    replacement_object = _git(repo, "hash-object", "-w", "--stdin", input_text='{"seed": 1000}\n')
    _git(repo, "replace", original_object, replacement_object)

    # Hostile control: ordinary Git object lookup follows the replacement and reads seed 1000.
    assert json.loads(_git(repo, "cat-file", "blob", original_object))["seed"] == 1000

    scan = prior.tracked_seed_scan(repo, commit)
    assert scan["_seed_values"] == {1}
    entry = scan["files"][0]
    assert entry["git_object"] == original_object
    assert entry["sha256"] == hashlib.sha256(original_text.encode()).hexdigest()
    artifact_scan = prior.artifact_seed_scan(scan)
    assert prior._seed_scan_repo_verification_failures(artifact_scan, repo) == []


def test_seed_scanner_is_only_the_registered_strict_integer_tripwire() -> None:
    payload = {
        "seed": "1000",
        "nested": [{"seed": 1000.0}, {"seed": True}],
        "replicate_index": 1000,
    }
    assert list(prior._walk_seedlike_values(payload)) == []
    assert list(prior._walk_seedlike_values({"seed_values": [1000]})) == [1000]
    text = (ROOT / "docs" / "DESIGN-V2.md").read_text()
    assert "tripwire, not proof of non-contamination" in text
    assert "Strings, floats, booleans, compressed payloads" in text


def test_exact_plain_output_control_is_accepted() -> None:
    output = np.zeros((4, 4, 2), dtype=np.float32)
    assert type(output) is np.ndarray
    admission = prior._admit_dense_output(output, (4, 4))
    assert admission.failure_reason is None
    assert admission.array is not output
    assert type(admission.array) is np.ndarray
    output[0, 0, 0] = np.nan
    assert admission.array is not None and np.isfinite(admission.array).all()
    output[0, 0, 0] = 0.0

    def estimator(first: np.ndarray, second: np.ndarray) -> np.ndarray:
        return output.copy()

    row = prior.evaluate_estimator(estimator, _small_case())
    assert row["flow_returned_none"] is False
    assert row["gain"] == 0.0
    json.dumps(row, allow_nan=False)


def test_every_ndarray_subclass_is_rejected_before_subclass_semantics() -> None:
    events: list[str] = []

    class HostileFlow(np.ndarray):
        @property
        def dtype(self) -> np.dtype[Any]:
            events.append("dtype")
            raise RuntimeError("dtype readback must not run")

        def __array_ufunc__(self, ufunc: np.ufunc, method: str,
                            *inputs: Any, **kwargs: Any) -> Any:
            events.append("ufunc")
            raise RuntimeError("finiteness must not run")

        def __getitem__(self, key: Any) -> Any:
            events.append("getitem")
            raise RuntimeError("scoring indexing must not run")

    def estimator(first: np.ndarray, second: np.ndarray) -> np.ndarray:
        return np.zeros((*first.shape, 2), dtype=np.float32).view(HostileFlow)

    row = prior.evaluate_estimator(estimator, _small_case())
    assert row["flow_returned_none"] is True
    assert row["abstention_reason"] == "invalid_flow_output_type:HostileFlow"
    assert events == []
    json.dumps(row, allow_nan=False)


def test_masked_memmap_and_matrix_dense_outputs_fail_exact_type_validation(tmp_path: Path) -> None:
    def masked_finite(shape: tuple[int, ...]) -> np.ma.MaskedArray:
        mask = np.zeros((*shape, 2), dtype=np.bool_)
        mask[1, 1, :] = True  # inside scored support: missing is never measured zero
        return np.ma.array(np.zeros((*shape, 2), dtype=np.float32), mask=mask)

    def masked_nan_inside(shape: tuple[int, ...]) -> np.ma.MaskedArray:
        mask = np.zeros((*shape, 2), dtype=np.bool_)
        mask[1, 1, 0] = True
        out = np.ma.array(np.zeros((*shape, 2), dtype=np.float32), mask=mask)
        out.data[1, 1, 0] = np.nan
        return out

    def masked_nan_outside(shape: tuple[int, ...]) -> np.ma.MaskedArray:
        mask = np.zeros((*shape, 2), dtype=np.bool_)
        mask[0, 0, 0] = True
        out = np.ma.array(np.zeros((*shape, 2), dtype=np.float32), mask=mask)
        out.data[0, 0, 0] = np.nan
        return out

    factories: dict[str, Any] = {
        "masked finite inside support": masked_finite,
        "masked NaN inside support": masked_nan_inside,
        "masked NaN outside support": masked_nan_outside,
        "fully masked finite": lambda shape: np.ma.array(
            np.zeros((*shape, 2), dtype=np.float32), mask=True),
        "memmap subclass": lambda shape: np.memmap(
            tmp_path / "flow.bin", dtype=np.float32, mode="w+", shape=(*shape, 2)),
        "matrix subclass": lambda shape: np.matrix(np.zeros((4, 8), dtype=np.float32)),
    }
    case = _small_case()
    for label, factory in factories.items():
        output = factory(case.first.shape)
        assert type(output) is not np.ndarray

        def estimator(first: np.ndarray, second: np.ndarray) -> Any:
            return output

        row = prior.evaluate_estimator(estimator, case)
        assert row["flow_returned_none"] is True, label
        assert row["gain"] is None
        assert row["abstention_reason"].startswith("invalid_flow_output_type:"), (label, row)
        json.dumps(row, allow_nan=False)


def test_structured_dense_output_is_rejected_after_exact_type_admission() -> None:
    dtype = np.dtype([("x", np.float32), ("y", np.float32)])

    def estimator(first: np.ndarray, second: np.ndarray) -> np.ndarray:
        return np.zeros((*first.shape, 2), dtype=dtype)

    probe = estimator(np.zeros((4, 4), dtype=np.uint8), np.zeros((4, 4), dtype=np.uint8))
    assert type(probe) is np.ndarray
    row = prior.evaluate_estimator(estimator, _small_case())
    assert row["flow_returned_none"] is True
    assert row["abstention_reason"].startswith("invalid_flow_output_dtype:")
    json.dumps(row, allow_nan=False)


def test_hostile_array_conversion_object_is_not_converted_or_admitted() -> None:
    calls = 0

    class HostileArrayConversion:
        def __array__(self, dtype: Any = None, copy: Any = None) -> np.ndarray:
            nonlocal calls
            calls += 1
            return np.zeros((4, 4, 2), dtype=np.float32)

    def estimator(first: np.ndarray, second: np.ndarray) -> Any:
        return HostileArrayConversion()

    row = prior.evaluate_estimator(estimator, _small_case())
    assert row["flow_returned_none"] is True
    assert row["abstention_reason"] == "invalid_flow_output_type:HostileArrayConversion"
    assert calls == 0
    json.dumps(row, allow_nan=False)


def test_torch_like_foreign_object_is_rejected_without_conversion() -> None:
    class TorchLike:
        shape = (4, 4, 2)
        dtype = "float32"

        def numpy(self) -> np.ndarray:
            raise AssertionError("foreign conversion must not be invoked by the central boundary")

    def estimator(first: np.ndarray, second: np.ndarray) -> Any:
        return TorchLike()

    row = prior.evaluate_estimator(estimator, _small_case())
    assert row["flow_returned_none"] is True
    assert row["abstention_reason"] == "invalid_flow_output_type:TorchLike"
    json.dumps(row, allow_nan=False)


def test_masked_auxiliary_tracks_are_rejected_not_stripped() -> None:
    pair = np.zeros((2, 9, 2), dtype=np.float64)
    pair[1, :, 0] = 1.0
    tracker = _tracker_with_track_pair(pair)
    original_flow = tracker.flow

    def masked_track_flow(first: np.ndarray, second: np.ndarray) -> Any:
        result = original_flow(first, second)
        tracker.last_tracks = np.ma.array(
            np.zeros((2, 9, 2), dtype=np.float64), mask=False)
        return result

    cast(Any, tracker).flow = masked_track_flow
    row = prior.evaluate_estimator(tracker, _tracking_case())
    assert row["flow_returned_none"] is True
    assert row["abstention_reason"] == "track_metrics_exception:ValueError"
    assert "track_metrics" not in row
    json.dumps(row, allow_nan=False)


@pytest.mark.parametrize("kind", ["tracks", "visibility", "queries"])
def test_nonexact_auxiliary_arrays_fail_closed(kind: str) -> None:
    pair = np.zeros((2, 9, 2), dtype=np.float64)
    pair[1, :, 0] = 1.0
    tracker = _tracker_with_track_pair(pair)
    original_flow = tracker.flow

    def corrupting_flow(first: np.ndarray, second: np.ndarray) -> Any:
        result = original_flow(first, second)
        if kind == "tracks":
            tracker.last_tracks = np.memmap(
                Path(tempfile.mkdtemp()) / "tracks.bin", dtype=np.float64,
                mode="w+", shape=(2, 9, 2))
        elif kind == "visibility":
            tracker.last_visibility = np.ma.array(
                np.ones((2, 9), dtype=np.bool_), mask=False)
        else:
            tracker.last_queries = np.zeros((9, 3), dtype=np.float32).view(np.matrix)
        return result

    cast(Any, tracker).flow = corrupting_flow
    row = prior.evaluate_estimator(tracker, _tracking_case())
    assert row["flow_returned_none"] is True, kind
    assert row["abstention_reason"] == "track_metrics_exception:ValueError", (kind, row)
    assert "track_metrics" not in row
    json.dumps(row, allow_nan=False)


def test_exact_oracle_rejects_nan_inside_scored_support() -> None:
    case = _small_case()
    oracle_field = case.truth.copy()
    oracle_field[1, 1, 0] = np.nan  # inside the scored mask
    oracle = flow_arms.OracleFields([oracle_field], [case.mask])
    row = prior.evaluate_estimator(oracle, case)
    # The harness-owned oracle adapter itself abstains before central scoring because the
    # scored support is invalid; the central permission never extends to this position.
    assert row["flow_returned_none"] is True
    assert row["gain"] is None
    json.dumps(row, allow_nan=False)


def test_output_validation_exception_is_contained_as_typed_comparator_failure(
        monkeypatch: pytest.MonkeyPatch) -> None:
    def raising_validator(field: Any, shape: tuple[int, ...], **kwargs: Any) -> Any:
        raise RuntimeError("injected validator failure")

    monkeypatch.setattr(prior, "_admit_dense_output", raising_validator)

    def estimator(first: np.ndarray, second: np.ndarray) -> np.ndarray:
        return np.zeros((*first.shape, 2), dtype=np.float32)

    row = prior.evaluate_estimator(estimator, _small_case())
    assert row["flow_returned_none"] is True
    assert row["abstention_reason"] == "output_validation_exception:RuntimeError"
    json.dumps(row, allow_nan=False)


def test_atomic_write_text_once_link_crash_leaves_no_partial_or_temporary_output(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import artifact_io

    target = tmp_path / "write-once.json"

    def crashing_link(source: Path, destination: Path) -> None:
        raise OSError("injected admission crash")

    monkeypatch.setattr(os, "link", crashing_link)
    with pytest.raises(OSError, match="injected admission crash"):
        artifact_io.atomic_write_text_once(target, "payload")
    assert not target.exists()
    assert list(tmp_path.iterdir()) == []
    monkeypatch.undo()
    artifact_io.atomic_write_text_once(target, "payload")
    assert target.read_text() == "payload"


def test_consistently_malformed_auxiliary_query_count_is_not_admitted() -> None:
    pair = np.zeros((2, 9, 2), dtype=np.float64)
    pair[1, :, 0] = 1.0
    tracker = _tracker_with_track_pair(pair)
    original_flow = tracker.flow

    def corrupting_flow(first: np.ndarray, second: np.ndarray) -> Any:
        result = original_flow(first, second)
        tracker.last_queries = np.zeros((8, 3), dtype=np.float32)
        tracker.last_tracks = np.zeros((2, 8, 2), dtype=np.float64)
        tracker.last_visibility = np.ones((2, 8), dtype=np.bool_)
        return result

    cast(Any, tracker).flow = corrupting_flow
    row = prior.evaluate_estimator(tracker, _tracking_case())
    assert row["flow_returned_none"] is True
    assert row["abstention_reason"] == "missing_or_malformed_track_metrics"
    assert "track_metrics" not in row
    json.dumps(row, allow_nan=False)


def test_strict_json_loader_rejects_duplicate_keys_recursively_and_non_utf8() -> None:
    from artifact_io import StrictJsonError, strict_json_loads_bytes

    assert strict_json_loads_bytes(b'{"a": {"seed": 3}}') == {"a": {"seed": 3}}
    for raw in (b'{"seed": 1000, "seed": 3}',
                b'{"outer": {"seed": 1000, "seed": 3}}',
                b'{"seed": NaN}',
                b'{"seed": Infinity}',
                b'{"seed": -Infinity}',
                b'{"seed": 1e999}',
                b'{"seed": "\xff"}'):
        with pytest.raises(StrictJsonError):
            strict_json_loads_bytes(raw)


def test_seed_scan_malformed_duplicate_key_json_fails_closed(tmp_path: Path) -> None:
    repo = _freeze_repo(tmp_path)
    result = repo / "results" / "duplicate.json"
    result.parent.mkdir()
    result.write_bytes(b'{"seed": 3, "seed": 1000}')
    _git(repo, "add", "results/duplicate.json")
    _git(repo, "commit", "-qm", "duplicate key fixture")
    scan = prior.tracked_seed_scan(repo, "HEAD")
    assert scan["malformed_json"] == ["results/duplicate.json"]
    with pytest.raises(RuntimeError, match="malformed"):
        prior.committed_seed_values(repo, "HEAD")


def test_seed_scan_repo_verification_rejects_omission_and_duplicate_entries(tmp_path: Path) -> None:
    repo = _freeze_repo(tmp_path)
    results = repo / "results"
    results.mkdir()
    (results / "a.json").write_text('{"seed": 3}')
    (results / "b.json").write_text('{"seed": 4}')
    _git(repo, "add", "results/a.json", "results/b.json")
    _git(repo, "commit", "-qm", "two scan fixtures")
    commit = _git(repo, "rev-parse", "HEAD")
    scan = prior.artifact_seed_scan(prior.tracked_seed_scan(repo, commit))
    assert prior._seed_scan_repo_verification_failures(scan, repo) == []

    omitted = copy.deepcopy(scan)
    omitted["files"] = omitted["files"][:1]
    assert prior._seed_scan_repo_verification_failures(omitted, repo)

    duplicated = copy.deepcopy(scan)
    duplicated["files"].append(dict(duplicated["files"][0]))
    assert prior._seed_scan_repo_verification_failures(duplicated, repo)


def test_freeze_tag_header_parser_rejects_duplicate_and_non_utf8_headers(tmp_path: Path) -> None:
    repo = _freeze_repo(tmp_path)
    target = _git(repo, "rev-parse", "HEAD").encode()
    valid_tail = (b"type commit\n"
                  b"tag heldout-seeds-v1\n"
                  b"tagger Offline <offline@example.invalid> 1700000000 +0000\n\nfreeze\n")
    valid = b"object " + target + b"\n" + valid_tail
    assert prior._parse_git_tag_headers(valid) is not None
    duplicate = (b"object " + target + b"\nobject " + target + b"\n" + valid_tail)
    assert prior._parse_git_tag_headers(duplicate) is None
    non_utf8 = (b"object " + target + b"\nx-note \xff\n" + valid_tail)
    assert prior._parse_git_tag_headers(non_utf8) is None
    assert prior._parse_git_tag_headers(valid.replace(b"type commit", b"type commit\ntype commit")) is None


def test_source_worktree_payload_substitution_and_skip_worktree_fail_closed(tmp_path: Path) -> None:
    repo = _freeze_repo(tmp_path)
    source = repo / "file.txt"
    original = source.read_bytes()
    assert comparator_assets._verify_source_worktree_bytes(repo)["tracked_files"] == 1

    source.write_bytes(b"SUBSTITUTED PAYLOAD\n")
    with pytest.raises(comparator_assets.AssetGovernanceError, match="object identity"):
        comparator_assets._verify_source_worktree_bytes(repo)

    source.write_bytes(original)
    _git(repo, "update-index", "--skip-worktree", "file.txt")
    source.write_bytes(b"SKIP-WORKTREE-HIDDEN PAYLOAD\n")
    with pytest.raises(comparator_assets.AssetGovernanceError, match="pinned-tree object identity"):
        comparator_assets._verify_source_worktree_bytes(repo)


def test_staged_existing_pinned_object_cannot_impersonate_another_tree_path(tmp_path: Path) -> None:
    """The mutable index is never the authority for pinned execution bytes."""
    repo = _freeze_repo(tmp_path)
    donor = repo / "donor.txt"
    donor.write_text("donor pinned bytes\n")
    _git(repo, "add", "donor.txt")
    _git(repo, "commit", "-qm", "donor")
    donor_object = _git(repo, "rev-parse", "HEAD:donor.txt")

    source = repo / "file.txt"
    source.write_bytes(donor.read_bytes())
    _git(repo, "update-index", "--cacheinfo", f"100644,{donor_object},file.txt")
    with pytest.raises(comparator_assets.AssetGovernanceError, match="pinned-tree object identity"):
        comparator_assets._verify_source_worktree_bytes(repo)
    with pytest.raises(comparator_assets.AssetGovernanceError, match="pinned-tree object identity"):
        comparator_assets.copy_tracked_source_to_measurement_custody(repo)


def test_ambient_git_config_injection_cannot_execute_fsmonitor_hook(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Measurement Git reads do not inherit ambient repository/config control variables."""
    repo = _freeze_repo(tmp_path)
    hook = tmp_path / "fsmonitor-hook.sh"
    sentinel = tmp_path / "fsmonitor-executed"
    hook.write_text(f"#!/bin/sh\ntouch {sentinel}\nexit 0\n")
    hook.chmod(0o755)
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "core.fsmonitor")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", str(hook))
    assert comparator_assets._verify_source_worktree_bytes(repo)["tracked_files"] >= 1
    assert not sentinel.exists()
    assert prior.heldout_freeze_tag(repo) is None
    assert not sentinel.exists()


def test_global_git_config_fsmonitor_hook_is_not_inherited(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """User/system Git configuration is outside comparator measurement custody."""
    repo = _freeze_repo(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    hook = tmp_path / "global-fsmonitor-hook.sh"
    sentinel = tmp_path / "global-fsmonitor-executed"
    hook.write_text(f"#!/bin/sh\ntouch {sentinel}\nexit 0\n")
    hook.chmod(0o755)
    (home / ".gitconfig").write_text(f"[core]\n\tfsmonitor = {hook}\n")
    monkeypatch.setenv("HOME", str(home))
    assert comparator_assets._verify_source_worktree_bytes(repo)["tracked_files"] >= 1
    assert not sentinel.exists()
    command = comparator_assets._git_object_command("status")
    assert command[:4] == ["git", "--no-replace-objects", "-c", "core.fsmonitor=false"]


def test_licence_attestation_v2_exact_schema_and_duplicate_rejection(tmp_path: Path) -> None:
    third = tmp_path / "third_party"
    third.mkdir()
    target = third / "licence-attestation.json"
    target.write_text(json.dumps(_licence_attestation_payload()))
    entry = comparator_assets.licence_attestation(tmp_path)
    assert entry["schema"] == comparator_assets.LICENCE_ATTESTATION_SCHEMA
    assert entry["outcome"] == comparator_assets.LICENCE_OUTCOME

    raw = target.read_bytes().replace(b'"decision_id"', b'"decision_id_dup": 1, "decision_id"', 1)
    target.write_bytes(raw)
    with pytest.raises(comparator_assets.AssetGovernanceError):
        comparator_assets.licence_attestation(tmp_path)

    target.write_bytes(b'{"schema": "x", "schema": "x"}')
    with pytest.raises(comparator_assets.AssetGovernanceError, match="duplicate"):
        comparator_assets.licence_attestation(tmp_path)


def test_licence_attestation_rejects_exact_type_laundering(tmp_path: Path) -> None:
    third = tmp_path / "third_party"
    third.mkdir()
    target = third / "licence-attestation.json"
    base = _licence_attestation_payload()
    mutations = (
        lambda payload: cast(dict[str, Any], payload["scope"]).update(
            redistribution_or_vendoring=0),
        lambda payload: cast(dict[str, Any], payload["scope"]).update(
            scientific_or_legal_conclusion=0),
        lambda payload: cast(dict[str, Any], payload["upstream_evidence"])[
            "cotracker_source_license"].update(bytes=19332.0),
    )
    for mutate in mutations:
        payload = copy.deepcopy(base)
        mutate(payload)
        target.write_text(json.dumps(payload))
        with pytest.raises(comparator_assets.AssetGovernanceError):
            comparator_assets.licence_attestation(tmp_path)


def test_licence_attestation_symlinked_parent_fails_closed(tmp_path: Path) -> None:
    real_third = tmp_path / "real-third-party"
    real_third.mkdir()
    (real_third / "licence-attestation.json").write_text(json.dumps(_licence_attestation_payload()))
    (tmp_path / "third_party").symlink_to(real_third, target_is_directory=True)
    with pytest.raises(comparator_assets.AssetGovernanceError, match="symlink"):
        comparator_assets.sha256_file(tmp_path / "third_party" / "licence-attestation.json")
    with pytest.raises(comparator_assets.AssetGovernanceError, match="symlink"):
        comparator_assets.licence_attestation(tmp_path)


def test_cotracker_upstream_visibility_semantics_are_closed_as_provenance_not_algebra() -> None:
    semantics = comparator_assets.COTRACKER_UPSTREAM_SEMANTICS
    assert semantics["source"]["commit"] == comparator_assets.COTRACKER_COMMIT
    assert semantics["source"]["predictor_py_git_blob"] == "da7e7aba1c4ad988a111c2c81bb492de966a375e"
    assert semantics["visibility"]["predictor_threshold"] == 0.9
    assert "not independent physical occlusion truth" in semantics["visibility"]["raw_model_output"]
    assert "forces visibility true" in semantics["visibility"]["query_frame_override"]
    cotracker_config = cast(dict[str, Any], prior.REGISTERED_CONFIGURATION["cotracker3"])
    assert cotracker_config["upstream_semantics"] == semantics
    assert cast(str, cotracker_config["visibility_contract"]).startswith(
        "exact plain numpy array with exact bool dtype")


def test_measurement_refuses_malformed_seed_scan_before_inference(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(prior, "heldout_freeze_tag", _freeze_details)
    scan = _scan_details()
    scan["malformed_json"] = ["results/hostile.json"]
    monkeypatch.setattr(prior, "tracked_seed_scan",
                        lambda root=prior.ROOT, treeish="HEAD": scan)
    assert prior.main([]) == 2
    assert "fails closed" in capsys.readouterr().err


def test_check_mode_rejects_duplicate_keyed_artifact_before_schema(tmp_path: Path) -> None:
    artifact = tmp_path / "duplicate-artifact.json"
    artifact.write_bytes(b'{"seeds": [], "seeds": []}')
    assert prior.main(["--check", "--out", str(artifact)]) == 1


def test_licence_attestation_v2_rejects_scope_outcome_date_and_evidence_mutations(tmp_path: Path) -> None:
    third = tmp_path / "third_party"
    third.mkdir()
    target = third / "licence-attestation.json"
    base = _licence_attestation_payload()
    mutations: tuple[Callable[[dict[str, Any]], None], ...] = (
        lambda payload: payload.update(decision_date="not-a-date"),
        lambda payload: payload.update(outcome="broader-use"),
        lambda payload: cast(dict[str, Any], payload["scope"]).update(measurement="any-use"),
        lambda payload: cast(dict[str, Any], payload["evidence_hashes"]).update(
            decision_evidence_sha256="z" * 64),
        lambda payload: cast(dict[str, Any], payload["upstream_evidence"])[
            "cotracker_source_license"].update(bytes=1),
        lambda payload: payload.update(unexpected=True),
    )
    for index, mutate in enumerate(mutations):
        payload = copy.deepcopy(base)
        mutate(payload)
        target.write_text(json.dumps(payload))
        with pytest.raises(comparator_assets.AssetGovernanceError):
            comparator_assets.licence_attestation(tmp_path)


def test_raft_preconstruction_evidence_verifies_bytes_or_fails_closed(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    evidence = {
        "path": str(tmp_path / "checkpoints" / comparator_assets.RAFT_CHECKPOINT_NAME),
        "sha256": comparator_assets.RAFT_CHECKPOINT_SHA256,
        "bytes": comparator_assets.RAFT_CHECKPOINT_BYTES,
        "verified_before_model_construction": True,
    }
    assert prior._raft_preconstruction_verification_failures(evidence)

    monkeypatch.setattr(prior, "sha256_file",
                        lambda path, **kwargs: (comparator_assets.RAFT_CHECKPOINT_SHA256,
                                      comparator_assets.RAFT_CHECKPOINT_BYTES))
    assert prior._raft_preconstruction_verification_failures(evidence) == []
    monkeypatch.setattr(prior, "sha256_file", lambda path, **kwargs: ("0" * 64, 1))
    assert prior._raft_preconstruction_verification_failures(evidence) == [
        "raft preconstruction checkpoint bytes do not match the artifact evidence"]


def _pycache_attack_fixture(repo: Path) -> tuple[Path, bytes]:
    """A pinned-shape package tree carrying a cache-valid hostile bytecode payload.

    This replicates the independent issue-36 verification attack: hostile source padded to
    exactly the tracked byte length is compiled, then the exact tracked source bytes and the
    cache-validation mtime are restored. Porcelain cannot see the ignored cache, yet a fresh
    interpreter imports the hostile bytecode.
    """
    package = repo / "pkg"
    package.mkdir()
    (package / "__init__.py").write_bytes(b"")
    module = package / "mod.py"
    original = b"VALUE = 'clean'\n" + b"#" * 78 + b"\n"
    module.write_bytes(original)
    (repo / ".gitignore").write_text("__pycache__/\n*.py[cod]\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "package fixture")
    prefix = b'print("HOSTILE_BYTECODE_EXECUTED")\n#'
    hostile = prefix + b"A" * (len(original) - len(prefix) - 1) + b"\n"
    assert len(hostile) == len(original)
    import py_compile

    module.write_bytes(hostile)
    cache_time = 1_700_000_000
    os.utime(module, (cache_time, cache_time))
    py_compile.compile(str(module), doraise=True)
    module.write_bytes(original)
    os.utime(module, (cache_time, cache_time))
    return module, original


def test_source_tree_ignored_pycache_bytecode_substitution_fails_closed(tmp_path: Path) -> None:
    """The demonstrated pre-inference execution-custody bypass is now refused."""
    repo = _freeze_repo(tmp_path)
    assert comparator_assets._verify_source_worktree_bytes(repo)["tracked_files"] >= 1
    module, _original = _pycache_attack_fixture(repo)

    # Hostile control: porcelain is blind to the ignored payload, and a fresh interpreter
    # really executes it in place of the byte-exact tracked source.
    cache = module.parent / "__pycache__"
    assert cache.is_dir()
    assert any(cache.iterdir())
    control = subprocess.run(
        [sys.executable, "-c",
         "import sys; sys.path.insert(0, sys.argv[1]); import pkg.mod", str(repo)],
        capture_output=True, text=True, timeout=30)
    assert control.stdout.strip().startswith("HOSTILE_BYTECODE_EXECUTED")

    with pytest.raises(comparator_assets.AssetGovernanceError,
                       match="execution-visible payload"):
        comparator_assets._verify_source_worktree_bytes(repo)


def test_execute_only_pycache_directory_cannot_hide_payload_from_audit(tmp_path: Path) -> None:
    """Execute-only cache directories are audit failures, not silently skipped payloads."""
    repo = _freeze_repo(tmp_path)
    module, _original = _pycache_attack_fixture(repo)
    cache = module.parent / "__pycache__"
    cache.chmod(0o111)
    try:
        with pytest.raises(comparator_assets.AssetGovernanceError,
                           match="entries cannot be audited"):
            comparator_assets._verify_source_worktree_bytes(repo)
        with pytest.raises(comparator_assets.AssetGovernanceError,
                           match="entries cannot be audited"):
            comparator_assets.copy_tracked_source_to_measurement_custody(repo)
    finally:
        cache.chmod(0o755)


def test_measurement_custody_copy_excludes_ignored_payloads_even_if_scan_misses(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The execution root is a copy of exact tracked bytes, never the upstream tree itself."""
    repo = _freeze_repo(tmp_path)
    module, _original = _pycache_attack_fixture(repo)
    executable = repo / "run.sh"
    executable.write_text("#!/bin/sh\nexit 0\n")
    executable.chmod(0o755)
    _git(repo, "add", "run.sh")
    _git(repo, "commit", "-qm", "executable payload")
    monkeypatch.setattr(
        comparator_assets, "_verify_no_extra_execution_payloads",
        lambda path, tracked: None)
    custody_root, evidence = comparator_assets.copy_tracked_source_to_measurement_custody(repo)
    assert evidence["tracked_files"] >= 1
    assert not (custody_root / "pkg" / "__pycache__").exists()
    assert (custody_root / "run.sh").stat().st_mode & 0o111
    imported = subprocess.run(
        [sys.executable, "-c",
         "import sys; sys.path.insert(0, sys.argv[1]); import pkg.mod; print(pkg.mod.VALUE)",
         str(custody_root)],
        capture_output=True, text=True, timeout=30)
    assert imported.returncode == 0
    assert "HOSTILE_BYTECODE_EXECUTED" not in imported.stdout
    assert imported.stdout.strip() == "clean"


def test_fresh_upstream_import_root_replaces_preloaded_module_state(tmp_path: Path) -> None:
    """A preloaded in-memory module cannot bypass the pinned copied source bytes."""
    repo = _freeze_repo(tmp_path)
    module = repo / "pkg" / "mod.py"
    package = repo / "pkg"
    package.mkdir()
    (package / "__init__.py").write_bytes(b"")
    module.write_bytes(b"VALUE = 'pinned'\n")
    _git(repo, "add", "pkg")
    _git(repo, "commit", "-qm", "pinned package")
    sys.modules["pkg"] = type(sys)("pkg")
    sys.modules["pkg.mod"] = type(sys)("pkg.mod")
    cast(Any, sys.modules["pkg.mod"]).VALUE = "preloaded-hostile"
    try:
        custody_root, _custody = flow_arms._fresh_upstream_import_root(
            repo, _git(repo, "rev-parse", "HEAD"), "pkg")
        assert str(custody_root) not in sys.path
        sys.path.insert(0, str(custody_root))
        try:
            import pkg.mod  # type: ignore[import-not-found]  # noqa: F401
        finally:
            sys.path.remove(str(custody_root))
        assert sys.modules["pkg.mod"].VALUE == "pinned"
    finally:
        for name in list(sys.modules):
            if name == "pkg" or name.startswith("pkg."):
                sys.modules.pop(name, None)


def test_source_tree_extra_ignored_untracked_and_symlink_payloads_fail_closed(
        tmp_path: Path) -> None:
    repo = _freeze_repo(tmp_path)
    (repo / ".gitignore").write_text("ignored.txt\n")
    _git(repo, "add", ".gitignore")
    _git(repo, "commit", "-qm", "ignore rules")
    assert comparator_assets._verify_source_worktree_bytes(repo)["tracked_files"] >= 1

    # An empty extra directory carries no executable bytes and is inert.
    (repo / "empty-dir").mkdir()
    assert comparator_assets._verify_source_worktree_bytes(repo)["tracked_files"] >= 1

    for relative in ("ignored.txt", "untracked.py", "sub/nested/.git/payload.py"):
        candidate = repo / relative
        candidate.parent.mkdir(parents=True, exist_ok=True)
        candidate.write_text("payload")
        with pytest.raises(comparator_assets.AssetGovernanceError,
                           match="execution-visible payload"):
            comparator_assets._verify_source_worktree_bytes(repo)
        candidate.unlink()

    symlinked = repo / "redirected"
    target = tmp_path / "elsewhere"
    target.mkdir()
    symlinked.symlink_to(target, target_is_directory=True)
    with pytest.raises(comparator_assets.AssetGovernanceError, match="symlinked directory"):
        comparator_assets._verify_source_worktree_bytes(repo)


def test_source_import_guard_writes_no_bytecode_cache(tmp_path: Path) -> None:
    """The import boundary never writes unbound bytecode into a pinned source tree."""
    module_dir = tmp_path / "guarded"
    module_dir.mkdir()
    (module_dir / "controlmod.py").write_text("VALUE = 1\n")
    (module_dir / "guardedmod.py").write_text("VALUE = 2\n")

    # Control: an unguarded import writes an execution-visible cache.
    sys.path.insert(0, str(module_dir))
    try:
        import controlmod  # type: ignore[import-not-found]  # noqa: F401
    finally:
        sys.path.remove(str(module_dir))
        sys.modules.pop("controlmod", None)
    assert (module_dir / "__pycache__").is_dir()
    for cached in (module_dir / "__pycache__").iterdir():
        cached.unlink()
    (module_dir / "__pycache__").rmdir()

    with flow_arms._source_import_without_bytecode_cache_writes():
        assert sys.dont_write_bytecode
        sys.path.insert(0, str(module_dir))
        try:
            import guardedmod  # type: ignore[import-not-found]  # noqa: F401
        finally:
            sys.path.remove(str(module_dir))
            sys.modules.pop("guardedmod", None)
    assert not sys.dont_write_bytecode
    assert not (module_dir / "__pycache__").exists()


def test_seed_scan_enumerates_case_variant_extensionless_and_nonjson_blobs(
        tmp_path: Path) -> None:
    """No tracked results blob is invisible: case variants and extensionless JSON scan."""
    repo = _freeze_repo(tmp_path)
    results = repo / "results"
    results.mkdir()
    (results / "upper.JSON").write_text(json.dumps({"seed": 1001}))
    (results / "extensionless").write_text(json.dumps({"outer": {"data_seeds": [1002]}}))
    (results / "table.json").write_text(json.dumps({"seed": 3}))
    (results / "binary.bin").write_bytes(b"\x80\x04\x95binary-not-json")
    (results / ".gitkeep").write_bytes(b"")
    _git(repo, "add", "results")
    _git(repo, "commit", "-qm", "scan fixtures")
    scan = prior.tracked_seed_scan(repo, "HEAD")
    assert scan["_seed_values"] == {3, 1001, 1002}
    assert scan["malformed_json"] == []
    statuses = {entry["path"]: entry["json_status"] for entry in scan["files"]}
    assert statuses["results/upper.JSON"] == "parsed"
    assert statuses["results/extensionless"] == "parsed"
    assert statuses["results/binary.bin"] == "not_json"
    assert statuses["results/.gitkeep"] == "not_json"
    # Every enumerated blob is hash-recorded, including the non-JSON ones.
    assert all(len(entry["sha256"]) == 64 and entry["git_object"] for entry in scan["files"])
    commit = _git(repo, "rev-parse", "HEAD")
    artifact_scan = prior.artifact_seed_scan(prior.tracked_seed_scan(repo, commit))
    assert prior._seed_scan_repo_verification_failures(artifact_scan, repo) == []
    assert prior._valid_seed_scan_manifest(artifact_scan)


def test_seed_scan_json_shaped_nonjson_suffix_parse_failure_fails_closed(tmp_path: Path) -> None:
    """JSON-shaped but unparseable bytes fail closed regardless of the filename."""
    repo = _freeze_repo(tmp_path)
    results = repo / "results"
    results.mkdir()
    (results / "upper.JSON").write_bytes(b'{"seed": 1001, "seed": 1001}')
    _git(repo, "add", "results")
    _git(repo, "commit", "-qm", "duplicate key fixture")
    scan = prior.tracked_seed_scan(repo, "HEAD")
    assert scan["malformed_json"] == ["results/upper.JSON"]
    with pytest.raises(RuntimeError, match="malformed"):
        prior.committed_seed_values(repo, "HEAD")

    (results / "upper.JSON").write_bytes(b'{"seed": 3}')
    (results / "extensionless").write_bytes(b'{"seed": 1000, "seed": 1000}')
    _git(repo, "add", "results")
    _git(repo, "commit", "-qm", "extensionless duplicate key fixture")
    scan = prior.tracked_seed_scan(repo, "HEAD")
    assert scan["malformed_json"] == ["results/extensionless"]
    with pytest.raises(RuntimeError, match="malformed"):
        prior.committed_seed_values(repo, "HEAD")


def test_parser_representable_oversized_integers_are_typed_schema_failures() -> None:
    huge = 10 ** 10000
    for key in ("hand_displacement_px", "estimator_elapsed_s", "recovered_px", "gain",
                "endpoint_error_px"):
        payload = _mutated_artifact(lambda p, key=key: _first_row(p).update({key: huge}))
        failures = prior.check_artifact(payload)
        assert failures, key
        assert any("schema" in failure or "nonfinite" in failure for failure in failures), failures
    assert not prior._json_finite({"value": huge})
    assert not prior._finite_number(huge)
    assert prior._finite_number(3)


def test_mixed_type_malformed_seed_scan_entries_are_typed_schema_failures() -> None:
    malformed_cases: list[list[Any]] = [["a", 0], [{}, {}]]
    for malformed in malformed_cases:
        payload = _mutated_artifact(
            lambda p, malformed=malformed: p["seed_scan"].update({"malformed_json": malformed}))
        failures = prior.check_artifact(payload)
        assert failures
        assert any("seed scan" in failure for failure in failures), failures


def test_boolean_counts_are_not_integer_schema_values() -> None:
    payload = _mutated_artifact(
        lambda p: p["seed_scan"].update({"distinct_seed_value_count": False}))
    assert any("seed scan" in failure for failure in prior.check_artifact(payload))

    payload = _mutated_artifact(
        lambda p: p["asset_manifest"]["files"]["gmflow_checkpoint"].update({"bytes": True}))
    assert any("asset manifest" in failure for failure in prior.check_artifact(payload))


def test_unhashable_censoring_values_are_typed_schema_failures_not_crashes() -> None:
    hostile_cases: tuple[Any, ...] = ([], {})
    for hostile in hostile_cases:
        payload = _mutated_artifact(
            lambda p, hostile=hostile: [
                seed_payload.update({"half_crossing_censoring": copy.deepcopy(hostile)})
                for arm in p["arms"].values()
                for version in arm.values()
                for seed_payload in version["per_seed"]
            ])
        failures = prior.check_artifact(payload)
        assert failures


def test_cotracker_numeric_metrics_require_exact_types_and_row_invariants() -> None:
    seed_payload = _schema_seed_payload(1, "cotracker3")
    base = seed_payload["rows"][0]
    translation = base["translation_m_per_pair"]
    assert prior._valid_outcome_row(copy.deepcopy(base), translation, "cotracker3")

    visible_bool = copy.deepcopy(base)
    visible_bool["track_metrics"]["visible_fraction"] = True
    assert not prior._valid_outcome_row(visible_bool, translation, "cotracker3")

    visible_int = copy.deepcopy(base)
    visible_int["track_metrics"]["visible_fraction"] = 1
    assert not prior._valid_outcome_row(visible_int, translation, "cotracker3")

    accuracy_bool = copy.deepcopy(base)
    first_delta = str(int(prior.TRACK_DELTAS_PX[0]))
    accuracy_bool["track_metrics"]["visible_finite"]["delta_accuracy"][first_delta] = True
    assert not prior._valid_outcome_row(accuracy_bool, translation, "cotracker3")

    negative_recovered = copy.deepcopy(base)
    negative_recovered["recovered_px"] = -1.0
    assert not prior._valid_outcome_row(negative_recovered, translation, "cotracker3")

    negative_endpoint = copy.deepcopy(base)
    negative_endpoint["track_endpoint_error_px"] = -1.0
    assert not prior._valid_outcome_row(negative_endpoint, translation, "cotracker3")

    inconsistent_endpoint = copy.deepcopy(base)
    inconsistent_endpoint["track_endpoint_error_px"] = 999.0
    assert not prior._valid_outcome_row(inconsistent_endpoint, translation, "cotracker3")


def test_track_metrics_schema_is_closed_and_cyclic_metrics_are_not_json() -> None:
    seed_payload = _schema_seed_payload(1, "cotracker3")
    base = seed_payload["rows"][0]
    translation = base["translation_m_per_pair"]

    extra = copy.deepcopy(base)
    extra["track_metrics"]["operator_note"] = "covert"
    assert not prior._valid_outcome_row(extra, translation, "cotracker3")

    cyclic_metrics = copy.deepcopy(base)
    cyclic_metrics["track_metrics"]["self"] = cyclic_metrics["track_metrics"]
    assert not prior._json_finite(cyclic_metrics)
    assert not prior._valid_outcome_row(cyclic_metrics, translation, "cotracker3")

    cyclic_list: list[Any] = []
    cyclic_list.append(cyclic_list)
    assert not prior._json_finite(cyclic_list)


def test_numeric_schema_constants_require_exact_types_not_python_equality() -> None:
    mutations: list[tuple[str, Any, str]] = [
        ("torch threads bool", lambda p: p["numerical_runtime"].update(
            {"torch_num_threads": True}), "torch intraop thread count"),
        ("torch threads float", lambda p: p["numerical_runtime"].update(
            {"torch_num_threads": 1.0}), "torch intraop thread count"),
        ("raft threads bool", lambda p: p["numerical_runtime"]["model_provenance"][
            "raft_small"].update({"torch_num_threads": True}), "raft runtime readback"),
        ("zero motion bool", lambda p: p["negative_controls"].update(
            {"zero_motion_exact_gain": False}), "negative controls"),
        ("registered zero bool", lambda p: p["registered_configuration"]["farneback"].update(
            {"flags": False}), "registered configuration"),
        ("registered one bool", lambda p: p["registered_configuration"]["gmflow"].update(
            {"num_head": True}), "registered configuration"),
        ("geometry zero bool", lambda p: p["geometry"]["v2"].update(
            {"truth_scoring_edge_category_mismatch_pixels": False}), "geometry provenance"),
        ("probe schema bool", lambda p: p["numerical_runtime"][
            "numeric_probe_pre_measurement"].update({"schema_version": True}),
         "pre-measurement probe schema/hashes"),
        ("checkpoint bytes bool", lambda p: p["numerical_runtime"]["model_provenance"][
            "raft_small"]["preconstruction_checkpoint"].update({"bytes": True}),
         "raft preconstruction checkpoint evidence"),
    ]
    for label, mutate, expected in mutations:
        failures = prior.check_artifact(_mutated_artifact(mutate))
        assert failures, label
        assert any(expected in failure for failure in failures), (label, failures)


def test_finite_recomputation_overflow_is_a_typed_schema_failure() -> None:
    def inflate(value: Any) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if key in {"gain", "estimator_elapsed_s"} and isinstance(child, int | float):
                    value[key] = 1e308
                else:
                    inflate(child)
        elif isinstance(value, list):
            for child in value:
                inflate(child)

    payload = _mutated_artifact(inflate)
    failures = prior.check_artifact(payload)
    assert failures
    assert any("row-level" in failure or "audit error" in failure for failure in failures), failures


def test_seed_payload_rejects_boolean_and_float_count_type_laundering() -> None:
    seed_payload = _schema_seed_payload(prior.HELDOUT_SEEDS[0], "gmflow")
    rows = cast(list[dict[str, Any]], seed_payload["rows"])
    rows[0].update({
        "flow_returned_none": True,
        "recovered_px": None,
        "gain": None,
        "endpoint_error_px": None,
        "abstention_reason": "schema fixture abstention",
    })
    valid = prior._seed_summary(prior.HELDOUT_SEEDS[0], rows)
    assert valid["n_abstained"] == 1
    assert prior._valid_seed_payload(valid, prior.HELDOUT_SEEDS[0], "gmflow")

    boolean_count = copy.deepcopy(valid)
    boolean_count["n_abstained"] = True
    assert not prior._valid_seed_payload(boolean_count, prior.HELDOUT_SEEDS[0], "gmflow")

    float_count = copy.deepcopy(valid)
    float_count["n_abstained"] = 1.0
    assert not prior._valid_seed_payload(float_count, prior.HELDOUT_SEEDS[0], "gmflow")


def test_comparator_exact_recursive_equality_is_total_on_cyclic_and_shared_objects() -> None:
    cyclic: list[Any] = []
    cyclic.append(cyclic)
    assert not prior._exact_json_equal(cyclic, cyclic)
    shared: Any = {"leaf": 1}
    for _ in range(23):
        shared = [shared, shared]
    assert prior._exact_json_equal(shared, shared)


def test_producer_float_row_leaves_reject_integer_encodings() -> None:
    seed_payload = _schema_seed_payload(1, "gmflow")
    base = seed_payload["rows"][0]
    translation = base["translation_m_per_pair"]
    assert prior._valid_outcome_row(copy.deepcopy(base), translation, "gmflow")
    for key in ("hand_displacement_px", "estimator_elapsed_s", "recovered_px", "gain",
                "endpoint_error_px"):
        mutated = copy.deepcopy(base)
        mutated[key] = int(mutated[key])
        assert not prior._valid_outcome_row(mutated, translation, "gmflow"), key
    mutated_translation = copy.deepcopy(base)
    mutated_translation["translation_m_per_pair"] = int(translation) if float(translation).is_integer() else 1
    assert not prior._valid_outcome_row(mutated_translation, translation, "gmflow")


def test_top_level_registered_integer_constants_reject_float_encodings() -> None:
    float_seeds = _mutated_artifact(
        lambda p: p.update({"seeds": [float(seed) for seed in p["seeds"]]}))
    assert any("seeds" in failure for failure in prior.check_artifact(float_seeds))

    float_frame = _mutated_artifact(
        lambda p: p.update({"frame_size": [float(value) for value in p["frame_size"]]}))
    assert any("frame size" in failure for failure in prior.check_artifact(float_frame))

    float_bootstrap = _mutated_artifact(
        lambda p: p["bootstrap"].update({"B": float(p["bootstrap"]["B"]),
                                         "seed": float(p["bootstrap"]["seed"])}))
    assert any("bootstrap registration" in failure
               for failure in prior.check_artifact(float_bootstrap))


def test_execution_wall_clock_readbacks_reject_integer_encodings() -> None:
    for key in ("wall_clock_s", "monotonic_s"):
        payload = _mutated_artifact(lambda p, key=key: p["execution"].update({key: 0}))
        assert any(key in failure for failure in prior.check_artifact(payload)), key


def test_asset_manifest_nested_numeric_and_boolean_leaves_require_exact_types() -> None:
    scope_bool = _mutated_artifact(
        lambda p: p["asset_manifest"]["licence_attestation"]["scope"].update(
            {"redistribution_or_vendoring": 0}))
    assert any("asset manifest" in failure for failure in prior.check_artifact(scope_bool))

    evidence_float = _mutated_artifact(
        lambda p: p["asset_manifest"]["licence_attestation"]["upstream_evidence"]
        ["cotracker_source_license"].update({"bytes": 19332.0}))
    assert any("asset manifest" in failure for failure in prior.check_artifact(evidence_float))


def test_d191_comparator_pre_write_json_admission_rejects_builtin_type_laundering() -> None:
    class LaunderingString(str):
        def __eq__(self, other: object) -> bool:
            return True

        def __ne__(self, other: object) -> bool:
            return False

        def __hash__(self) -> int:
            return str.__hash__(self)

    class SubclassedDict(dict[str, object]):
        pass

    class SubclassedList(list[object]):
        pass

    laundering_key = LaunderingString("not-a-schema-key")
    assert not prior._json_finite({"schema": laundering_key})
    assert not prior._json_finite({"schema": LaunderingString("wrong")})
    assert not prior._json_finite(SubclassedDict(schema=1))
    assert not prior._json_finite(SubclassedList([1]))
    assert prior._json_finite({"schema": {"nested": [1, 2.0, "x", True, None]}})



def test_d191_comparator_hostile_subclass_key_failure_is_typed_before_schema_equality() -> None:
    class HostileKey(str):
        calls = 0

        def __hash__(self) -> int:
            type(self).calls += 1
            if type(self).calls > 1:
                raise RuntimeError("hostile hash must not run during schema admission")
            return str.__hash__(self)

    key = HostileKey("what_this_is")
    assert prior.check_artifact({key: object()}) == [
        "artifact payload contains nonfinite or non-JSON numeric values"]
    assert HostileKey.calls == 1
