"""`make reproduce` either reruns the RAFT-inclusive headline or refuses loudly."""

from __future__ import annotations

import copy
import hashlib
import json
import shutil
import subprocess
import sys
import types
from pathlib import Path
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import reproduce  # noqa: E402
import reproduction_evidence  # noqa: E402
import canonical_numeric_probes as numeric_probes  # noqa: E402
import canonical_numeric_runtime as canonical_runtime  # noqa: E402
from tests.machine_fixtures import (  # noqa: E402
    canonical_runtime_corroboration_pass,
    fake_successful_command_record,
    passing_package_wheel_identities,
    passing_raft_checkpoint_preflight,
    synthetic_machine_fingerprint,
)
from canonical_numeric_runtime import (  # noqa: E402
    CANONICAL_CONTAINER,
    CANONICAL_ENV,
    provenance as canonical_provenance,
)

PROVENANCE_KEYS = ("torch_version", "weights_sha256")
REAL_GIT_TREE_PROBLEMS = reproduce.git_tree_problems


@pytest.fixture(autouse=True)
def _driver_tests_assume_a_clean_tree(monkeypatch: pytest.MonkeyPatch) -> None:
    """Driver-control tests are hermetic even while the development checkout is dirty.

    The adversarial custody tests below call the real status helper directly; they do not
    rely on this fixture bypassing the production refusal.
    """
    monkeypatch.setattr(reproduce, "git_tree_problems", lambda: [])


def _init_input_repository(path: Path) -> dict[str, bytes]:
    """Create a minimal committed input repository for custody negative controls."""
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    originals: dict[str, bytes] = {}
    inputs = [
        *reproduce.PROTECTED,
        "scripts/measure_flow_gain_seeds.py",
        "scripts/make_readme_figure.py",
        "scripts/compare_flow_gain_semantic.py",
        "src/cyclegraph/signal/gain.py",
    ]
    for relative in inputs:
        target = path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        data = f"committed {relative}\n".encode()
        originals[relative] = data
        target.write_bytes(data)
    subprocess.run(["git", "add", "."], cwd=path, check=True)
    subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", "init"], cwd=path, check=True)
    return originals


def _declared_raft_torch_version() -> str:
    payload = json.loads((ROOT / "results" / "flow_gain_seeds.json").read_text())
    version = payload["raft"]["torch_version"]
    assert isinstance(version, str) and version
    return version


def _pin_reproducing_runtime(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Shape runtime as pinned torch, Linux x86_64, and the canonical container marker."""
    fake_torch = types.SimpleNamespace(__version__=_declared_raft_torch_version())
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    monkeypatch.setattr(reproduce, "runtime_platform", lambda: ("Linux", "x86_64"))
    monkeypatch.setattr(reproduce, "host_fingerprint", synthetic_machine_fingerprint)
    monkeypatch.setattr(reproduction_evidence, "host_fingerprint", synthetic_machine_fingerprint)
    monkeypatch.setattr(reproduction_evidence.platform, "python_version",
                        lambda: CANONICAL_CONTAINER["python"])
    marker = tmp_path / "canonical-container.json"
    marker.write_text(json.dumps(CANONICAL_CONTAINER))
    monkeypatch.setattr(canonical_runtime, "CANONICAL_CONTAINER_FILE", marker)
    monkeypatch.setattr(canonical_runtime, "canonical_container_runtime_corroboration",
                         lambda: {"mismatches": []})
    monkeypatch.setattr(
        reproduction_evidence, "canonical_container_runtime_corroboration",
        lambda: canonical_runtime_corroboration_pass(CANONICAL_CONTAINER))
    monkeypatch.setattr(
        reproduction_evidence, "package_wheel_identities",
        lambda: passing_package_wheel_identities(reproduction_evidence.PACKAGE_IDENTITY_KEYS))
    monkeypatch.setattr(reproduce, "canonical_cpu_mismatches", lambda: [])
    monkeypatch.setattr(reproduce, "raft_checkpoint_preflight", lambda root: ([], passing_raft_checkpoint_preflight()))
    image_id = "sha256:" + "a" * 64
    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_ID", image_id)
    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_REPO_DIGESTS", "[]")
    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_CONFIG", json.dumps({"Env": ["PATH=/usr/local/bin"], "Labels": {}}))
    monkeypatch.setenv(
        "CYCLEGRAPH_REPRO_IMAGE_ROOTFS",
        json.dumps({"Type": "layers", "Layers": [image_id]}))
    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_METADATA", json.dumps({"LastTagTime": "test"}))
    monkeypatch.setenv("CYCLEGRAPH_REPRO_DOCKER_ENGINE_VERSION", json.dumps("test-engine"))


def _copy_protected_tree(destination: Path) -> None:
    """Copy only the public protected artifacts into an isolated test tree."""
    for relative in reproduce.PROTECTED:
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)


def _regenerate_expected_outputs(argv: list[str], cwd: Path) -> None:
    """Test-double generation: place the expected bytes where each real command would."""
    script = Path(argv[1]).name
    if script == "measure_flow_gain_seeds.py":
        shutil.copyfile(ROOT / "results/flow_gain_seeds.json",
                        cwd / "results/flow_gain_seeds.json")
    elif script == "summarise_seed_intervals.py":
        shutil.copyfile(ROOT / "results/flow_gain_seed_intervals.json",
                        cwd / "results/flow_gain_seed_intervals.json")
    elif script == "make_readme_figure.py":
        for name in ("fig-flow-gain-light.svg", "fig-flow-gain-dark.svg"):
            shutil.copyfile(ROOT / "docs/assets" / name, cwd / "docs/assets" / name)


def test_raft_provenance_and_numeric_runtime_are_the_enforced_contract() -> None:
    """The tracked artifact declares the exact low-level numerical runtime it was built under."""
    current = json.loads((ROOT / "results" / "flow_gain_seeds.json").read_text())
    raft = current["raft"]
    assert isinstance(raft, dict)
    for key in PROVENANCE_KEYS:
        assert isinstance(raft.get(key), str) and raft[key]
    expected_runtime = canonical_provenance(CANONICAL_ENV)
    expected_probes = numeric_probes.expected_probe_manifest(ROOT)
    expected_runtime["numeric_probe_pre_measurement"] = expected_probes
    expected_runtime["numeric_probe_pre_artifact_write"] = expected_probes
    assert current["numerical_runtime"] == expected_runtime
    assert raft["torch_num_threads"] == 1
    assert raft["torch_num_interop_threads"] == 1
    assert raft["torch_deterministic_algorithms"] is True
    assert raft["numeric_probe_torch"] == numeric_probes.expected_probe_manifest(
        ROOT, torch_only=True)


def test_numeric_runtime_comparison_negative_control_detects_contract_drift(tmp_path: Path) -> None:
    """The runtime-provenance gate is not vacuous: one changed value fails it."""
    current = json.loads((ROOT / "results" / "flow_gain_seeds.json").read_text())
    current["numerical_runtime"]["aten_cpu_capability"] = "avx2"
    target = tmp_path / "results" / "flow_gain_seeds.json"
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps(current) + "\n")
    assert reproduce.declared_numeric_runtime_refusals(tmp_path)


def test_canonical_container_marker_is_exact_and_negative_controlled(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The exact OS/libc boundary is checked, not inferred from merely running in Docker."""
    monkeypatch.setattr(canonical_runtime, "canonical_container_runtime_corroboration",
                         lambda: {"mismatches": []})
    missing = tmp_path / "absent.json"
    assert canonical_runtime.canonical_container_mismatches(missing)

    marker = tmp_path / "canonical-container.json"
    marker.write_text(json.dumps(CANONICAL_CONTAINER))
    assert canonical_runtime.canonical_container_mismatches(marker) == []

    wrong = dict(CANONICAL_CONTAINER)
    wrong["glibc"] = "2.35"
    marker.write_text(json.dumps(wrong))
    mismatches = canonical_runtime.canonical_container_mismatches(marker)
    assert mismatches and "glibc" in mismatches[0]


def test_canonical_cpu_baseline_is_exact_and_negative_controlled() -> None:
    """The kernel baseline is a checked execution requirement, not merely documentation."""
    cpuinfo = "processor\t: 0\nflags\t\t: pni ssse3 sse4_1 sse4_2 popcnt cx16 lahf_lm\n"
    assert canonical_runtime.canonical_cpu_mismatches(cpuinfo) == []
    missing = canonical_runtime.canonical_cpu_mismatches(
        "processor\t: 0\nflags\t\t: pni ssse3 sse4_1\n")
    assert missing and "sse4_2" in missing[0] and "popcnt" in missing[0]
    heterogeneous = canonical_runtime.canonical_cpu_mismatches(
        "processor\t: 0\nflags\t\t: pni ssse3 sse4_1 sse4_2 popcnt cx16 lahf_lm\n"
        "processor\t: 1\nflags\t\t: pni ssse3 sse4_1 sse4_2 popcnt cx16\n")
    assert heterogeneous and "cpu1" in heterogeneous[0] and "lahf_lm" in heterogeneous[0]


def test_reproduce_is_container_scoped_and_cache_is_explicit() -> None:
    """The public reproduction entrypoint cannot silently use the host's libc/BLAS bytes."""
    makefile = (ROOT / "Makefile").read_text()
    wrapper = (ROOT / "scripts" / "reproduce_container.sh").read_text()
    dockerfile = (ROOT / "Dockerfile.reproduce").read_text()
    assert "sh scripts/reproduce_container.sh" in makefile
    assert "python3 scripts/reproduce.py\n" not in makefile
    assert "/work:ro" in wrapper
    assert "TORCH_HOME=/torch-home" in wrapper
    assert "GIT_OPTIONAL_LOCKS=0" in wrapper
    assert "status --porcelain=v1 --untracked-files=all" not in wrapper
    assert "mutable local filter configuration" in wrapper
    assert wrapper.index("clone --no-local --no-checkout") < wrapper.index("docker build")
    assert "rev-parse --git-common-dir" not in wrapper
    assert "$GIT_MOUNT_ARGS" not in wrapper
    assert 'clone --no-local --no-checkout' in wrapper
    assert 'cat-file blob "$HEAD_COMMIT:scripts/audit_exact_worktree.py"' in wrapper
    assert 'python3 -I -S "$AUDIT_SCRIPT"' in wrapper
    assert 'python3 -I "$AUDIT_SCRIPT"' not in wrapper
    assert 'python3 "$ROOT/scripts/audit_exact_worktree.py"' not in wrapper
    assert 'docker build --iidfile "$IMAGE_ID_FILE"' in wrapper
    assert '"$IMAGE_ID" python scripts/' in wrapper
    assert '"$IMAGE" python scripts/' not in wrapper
    assert 'audit_exact_worktree.py' in wrapper
    assert '-v "$HARNESS:/work:ro"' in wrapper
    assert '-v "$ROOT:/work:ro"' not in wrapper
    assert '"$HARNESS/Dockerfile.reproduce"' in wrapper
    assert '"$ROOT/Dockerfile.reproduce"' not in wrapper
    assert wrapper.index('clone --no-local --no-checkout') < wrapper.index('docker build')
    assert wrapper.index('audit_exact_worktree.py') < wrapper.index('docker build')
    assert CANONICAL_CONTAINER["image"] in dockerfile
    assert "python:3.11.18-slim-bookworm@sha256:" in dockerfile
    reproduction_docs = (ROOT / "docs" / "REPRODUCTION.md").read_text()
    assert "docker build --iidfile" in reproduction_docs
    assert "fresh\nprivate `--no-local` clone" in reproduction_docs
    assert "linked-worktree common-git overlay exists" in reproduction_docs
    assert "handle a linked worktree by mounting" not in reproduction_docs
    assert "mount the repository read-only" not in reproduction_docs

    assert "cyclegraph-canonical-container.json" in dockerfile
    assert "pip uninstall -y cyclegraph" in dockerfile
    assert "PYTHONPATH" in (ROOT / "scripts" / "reproduce.py").read_text()


def test_reproduce_uses_the_full_raft_arm_and_never_the_carry_over_path() -> None:
    source = (ROOT / "scripts" / "reproduce.py").read_text()
    assert '"--seeds", "20", "--raft-seeds", "10"' in source
    assert "--raft-seeds\", \"0" not in source
    assert "import torch" in source
    assert '"diff", "--cached"' in source
    assert '"status", "--porcelain=v1"' in source
    assert "sha256_file" in source
    assert "TemporaryDirectory" in source
    assert "git_tree_problems()" in source
    assert '"git", "--no-replace-objects", "archive", "--format=tar", revision' in source
    assert 'working_tree_bytes_copied": False' in source
    assert 'untracked_files_copied": False' in source
    assert 'raft_checkpoint_preflight(ROOT)' in source
    assert 'execution-record.json' in source


def test_staged_only_protected_corruption_is_dirty(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The original false-pass shape fails: working tree and index both differ from HEAD."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    for relative in reproduce.PROTECTED:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(relative.encode() + b"\n")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", "init"], cwd=tmp_path, check=True)
    target = tmp_path / reproduce.PROTECTED[0]
    target.write_bytes(b"staged corruption\n")
    subprocess.run(["git", "add", reproduce.PROTECTED[0]], cwd=tmp_path, check=True)
    plain_diff_empty = subprocess.run(
        ["git", "diff", "--quiet", "--", *reproduce.PROTECTED], cwd=tmp_path,
        check=False).returncode == 0
    assert plain_diff_empty
    monkeypatch.setattr(reproduce, "ROOT", tmp_path)
    assert not reproduce.git_diff_quiet(*reproduce.PROTECTED)


def test_fingerprint_negative_controls_use_isolated_copies(tmp_path: Path) -> None:
    """Mutation, omission and appended bytes are all failures in artifact copies."""
    _copy_protected_tree(tmp_path)
    expected = reproduce.fingerprint_protected(tmp_path)

    mutated = tmp_path / "mutation"
    _copy_protected_tree(mutated)
    target = mutated / "results/flow_gain_seed_intervals.json"
    original = target.read_bytes()
    target.write_bytes(bytes([original[0] ^ 1]) + original[1:])
    assert reproduce.fingerprint_mismatches(expected, reproduce.fingerprint_protected(mutated))

    omitted = tmp_path / "omission"
    _copy_protected_tree(omitted)
    (omitted / "docs/assets/fig-flow-gain-dark.svg").unlink()
    with pytest.raises(reproduce.ProtectedArtifactError):
        reproduce.fingerprint_protected(omitted)

    appended = tmp_path / "appended"
    _copy_protected_tree(appended)
    with (appended / "docs/assets/fig-flow-gain-light.svg").open("ab") as handle:
        handle.write(b"\0")
    mismatches = reproduce.fingerprint_mismatches(
        expected, reproduce.fingerprint_protected(appended))
    assert mismatches and "size=" in mismatches[0]


def test_reproduce_refuses_a_dirty_protected_artifact(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *paths: False)
    assert reproduce.main() == 2
    assert "dirty in the index or working tree before reproduction" in capsys.readouterr().err


def test_reproduce_refuses_when_torch_is_absent(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *paths: True)
    monkeypatch.delitem(sys.modules, "torch", raising=False)

    real_import = __import__

    def no_torch(name: str, *args: object, **kwargs: object) -> object:
        if name == "torch":
            raise ImportError("no torch in this test")
        return real_import(name, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("builtins.__import__", no_torch)
    assert reproduce.main() == 2
    assert "torch is not importable" in capsys.readouterr().err


def test_runtime_refusals_platform_semantics() -> None:
    """The platform contract is exact: one runtime reproduces, every other shape refuses."""
    declared = "2.15.0+cpu"
    assert reproduce.runtime_refusals("Linux", "x86_64", "2.15.0+cpu", declared) == []
    assert reproduce.runtime_refusals("Linux", "AMD64", "2.15.0+cpu", declared) == []

    # The exact rejected-CI shape: PyTorch publishes no +cpu macOS wheel, so an ordinary
    # macOS torch reports 2.15.0 and cannot regenerate the embedded provenance line. Both
    # the platform scope and the version mismatch must be named.
    darwin = reproduce.runtime_refusals("Darwin", "arm64", "2.15.0", declared)
    assert any("pinned to Linux" in reason for reason in darwin)
    assert any("2.15.0+cpu" in reason and "2.15.0" in reason for reason in darwin)

    # Even a version string that happens to match does not put a non-pinned platform inside
    # the claim: numerical-library byte equality outside the pin is unclaimed evidence.
    off_platform = reproduce.runtime_refusals("Darwin", "arm64", "2.15.0+cpu", declared)
    assert off_platform and all("does not match" not in reason for reason in off_platform)

    # A wrong torch build on the right platform still cannot match the provenance line.
    wrong_torch = reproduce.runtime_refusals("Linux", "x86_64", "2.15.0", declared)
    assert any("does not match the artifact's declared torch_version" in reason
               for reason in wrong_torch)

    missing_torch = reproduce.runtime_refusals("Linux", "x86_64", None, declared)
    assert any("torch is not importable" in reason for reason in missing_torch)

    undeclared = reproduce.runtime_refusals("Linux", "x86_64", "2.15.0+cpu", None)
    assert any("no runtime contract" in reason for reason in undeclared)


def test_declared_torch_version_is_read_from_the_protected_artifact() -> None:
    assert reproduce.declared_torch_version(ROOT) == "2.15.0+cpu"


def test_declared_torch_version_missing_is_none_not_an_error(tmp_path: Path) -> None:
    (tmp_path / "results").mkdir()
    assert reproduce.declared_torch_version(tmp_path) is None
    target = tmp_path / "results" / "flow_gain_seeds.json"
    target.write_text(json.dumps({"raft": {"estimator": "raft-small"}}))
    assert reproduce.declared_torch_version(tmp_path) is None
    target.write_text("not json")
    assert reproduce.declared_torch_version(tmp_path) is None


def test_reproduce_refuses_a_darwin_shaped_runtime_before_any_measurement(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """The rejected CI shape fails fast and honestly: no measurement child ever starts."""
    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *paths: True)
    monkeypatch.setattr(reproduce, "runtime_platform", lambda: ("Darwin", "arm64"))
    fake_torch = types.SimpleNamespace(__version__="2.15.0")
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    calls: list[list[str]] = []
    monkeypatch.setattr(reproduce, "run", lambda argv, cwd, env=None, **kwargs: calls.append(argv))
    assert reproduce.main() == 2
    assert calls == []
    err = capsys.readouterr().err
    assert "pinned to Linux" in err
    assert "does not match the artifact's declared torch_version" in err


def test_reproduce_command_order_isolated_copy_and_real_bytes_unchanged(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    commands: list[list[str]] = []
    workspaces: list[Path] = []
    envs: list[dict[str, str] | None] = []
    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *paths: True)
    _pin_reproducing_runtime(monkeypatch, tmp_path)

    def fake_run(argv: list[str], cwd: Path, env: dict[str, str] | None = None,
                 **kwargs: object) -> dict[str, object] | None:
        assert cwd != ROOT
        assert cwd.is_dir()
        commands.append(argv)
        workspaces.append(cwd)
        envs.append(env)
        _regenerate_expected_outputs(argv, cwd)
        return fake_successful_command_record(
            argv, cwd, kwargs.get("evidence_dir"), str(kwargs.get("step_name", "command")))

    monkeypatch.setattr(reproduce, "run", fake_run)
    before = reproduce.fingerprint_protected(ROOT)
    evidence_base = tmp_path / "evidence"
    assert reproduce.main(["--evidence-dir", str(evidence_base)]) == 0
    assert reproduce.fingerprint_protected(ROOT) == before
    assert len(set(workspaces)) == 1
    rendered = [" ".join(command) for command in commands]
    assert rendered[0].endswith(
        "scripts/measure_flow_gain_seeds.py --seeds 20 --raft-seeds 10")
    measurement_env = envs[0]
    assert measurement_env is not None
    for env in envs:
        assert env is not None
        assert env["PYTHONPATH"] == str(workspaces[0] / "src")
        for name, required in CANONICAL_ENV.items():
            assert env[name] == required
        assert env["GLIBC_TUNABLES"] == CANONICAL_ENV["GLIBC_TUNABLES"]
    evidence_runs = list(evidence_base.iterdir())
    assert len(evidence_runs) == 1
    execution_record = json.loads((evidence_runs[0] / "execution-record.json").read_text())
    assert execution_record["independence"] == "implementation-generated; independent verification not implied"
    assert execution_record["machine_class_scope_only"] is True
    assert execution_record["arbitrary_host_byte_equality_claimed"] is False
    assert execution_record["host_fingerprint"]["schema_version"] == 2
    assert "hostname" not in json.dumps(execution_record["host_fingerprint"]).lower()
    assert execution_record["input_custody"]["method"].startswith("git archive HEAD")
    assert execution_record["input_custody"]["working_tree_bytes_copied"] is False
    assert execution_record["input_custody"]["untracked_files_copied"] is False
    assert execution_record["input_custody"]["entries"]
    assert execution_record["input_custody"]["replacement_objects_disabled"] is True
    assert execution_record["input_custody"]["blob_object_hashes_verified"] is True
    assert len(execution_record["input_custody"]["head_commit"]) == 40
    assert len(execution_record["input_custody"]["head_tree"]) == 40
    assert len(execution_record["source_identity"]["commit"]) == 40
    assert len(execution_record["source_identity"]["tree"]) == 40
    assert execution_record["source_identity"]["replacement_objects_disabled"] is True
    assert "declared_base_image" in execution_record["image_identity"]
    assert "local_image_id" in execution_record["image_identity"]
    assert execution_record["environment_identity"]["ambient_environment_recorded"] is False
    assert "canonical_env_sha256" in execution_record["environment_identity"]
    assert execution_record["environment_identity"]["canonical_environment_admission"]["closed_world"] is True
    assert "package_wheel_identities" in execution_record["environment_identity"]
    assert execution_record["host_fingerprint_stability"]["stable"] is True
    assert reproduction_evidence.machine_class_evidence_failures(
        execution_record, reproduction_evidence.BYTE_REPRODUCTION_LANE) == []
    wrong_verdict = json.loads(json.dumps(execution_record))
    wrong_verdict["verdict"] = "pass"
    assert reproduction_evidence.machine_class_evidence_failures(
        wrong_verdict, reproduction_evidence.BYTE_REPRODUCTION_LANE)
    overclaiming = json.loads(json.dumps(execution_record))
    overclaiming["scientific_or_exposure_claimed"] = True
    assert reproduction_evidence.machine_class_evidence_failures(
        overclaiming, reproduction_evidence.BYTE_REPRODUCTION_LANE)
    reduced_host = json.loads(json.dumps(execution_record))
    reduced_host["host_fingerprint"]["cpu"].pop("cache_size")
    assert reproduction_evidence.machine_class_evidence_failures(
        reduced_host, reproduction_evidence.BYTE_REPRODUCTION_LANE)
    wrong_host_schema = json.loads(json.dumps(execution_record))
    wrong_host_schema["host_fingerprint"]["schema_version"] = True
    assert reproduction_evidence.machine_class_evidence_failures(
        wrong_host_schema, reproduction_evidence.BYTE_REPRODUCTION_LANE)
    unstable_host = json.loads(json.dumps(execution_record))
    unstable_host["host_fingerprint_stability"]["stable"] = False
    assert reproduction_evidence.machine_class_evidence_failures(
        unstable_host, reproduction_evidence.BYTE_REPRODUCTION_LANE)
    assert rendered[1].endswith("scripts/summarise_seed_intervals.py")
    assert rendered[2].endswith("scripts/make_readme_figure.py")
    assert any(command.endswith("scripts/export_paper_tables.py --check")
               for command in rendered)
    assert any(command.endswith("scripts/export_zenodo_metadata.py --check")
               for command in rendered)


def test_reproduce_fails_closed_on_isolated_mutation_without_touching_real_bytes(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *paths: True)
    _pin_reproducing_runtime(monkeypatch, tmp_path)

    def fake_run(argv: list[str], cwd: Path, env: dict[str, str] | None = None,
                 **kwargs: object) -> None:
        _regenerate_expected_outputs(argv, cwd)
        if Path(argv[1]).name == "export_zenodo_metadata.py":
            target = cwd / "results/flow_gain_seed_intervals.json"
            original = target.read_bytes()
            target.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))

    monkeypatch.setattr(reproduce, "run", fake_run)
    before = reproduce.fingerprint_protected(ROOT)
    assert reproduce.main() == 1
    assert reproduce.fingerprint_protected(ROOT) == before
    assert "did not reproduce every protected headline artifact byte-for-byte" in (
        capsys.readouterr().err)


def test_reproduce_fails_closed_on_isolated_omission(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *paths: True)
    _pin_reproducing_runtime(monkeypatch, tmp_path)

    def fake_run(argv: list[str], cwd: Path, env: dict[str, str] | None = None,
                 **kwargs: object) -> None:
        if Path(argv[1]).name != "make_readme_figure.py":
            _regenerate_expected_outputs(argv, cwd)

    monkeypatch.setattr(reproduce, "run", fake_run)
    before = reproduce.fingerprint_protected(ROOT)
    assert reproduce.main() == 1
    assert reproduce.fingerprint_protected(ROOT) == before
    assert "isolated reproduction failed closed" in capsys.readouterr().err


def test_flow_gain_scalar_diagnostic_classifies_counts_and_examples(tmp_path: Path) -> None:
    before = {
        "farneback_by_width": {"480": {"floor_gain": {"mean": 0.2}}},
        "numerical_runtime": {"glibc_tunables": "old"},
        "published_seed": 7,
    }
    after = {
        "farneback_by_width": {"480": {"floor_gain": {"mean": 0.2000000001}}},
        "numerical_runtime": {"glibc_tunables": "new"},
        "published_seed": 7,
        "other_added": True,
    }
    before_path = tmp_path / "before.json"
    after_path = tmp_path / "after.json"
    before_path.write_text(json.dumps(before))
    after_path.write_text(json.dumps(after))

    diagnostic = reproduce.flow_gain_scalar_diagnostic(before_path, after_path)

    assert "measurement: differences=1 additions=0 removals=0" in diagnostic
    assert "provenance: differences=1 additions=0 removals=0" in diagnostic
    assert "other: differences=0 additions=1 removals=0" in diagnostic
    assert "/farneback_by_width/480/floor_gain/mean" in diagnostic
    assert "/numerical_runtime/glibc_tunables" in diagnostic
    assert "/other_added=True" in diagnostic


@pytest.mark.parametrize("relative", [
    "scripts/measure_flow_gain_seeds.py",
    "scripts/make_readme_figure.py",
    "scripts/compare_flow_gain_semantic.py",
    "src/cyclegraph/signal/gain.py",
])
def test_dirty_tracked_measurement_renderer_source_and_comparator_are_refused_and_excluded(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, relative: str) -> None:
    """Dirty implementation bytes are both a status refusal and impossible archive input."""
    repository = tmp_path / "repo"
    repository.mkdir()
    originals = _init_input_repository(repository)
    monkeypatch.setattr(reproduce, "ROOT", repository)

    (repository / relative).write_bytes(b"dirty uncommitted implementation\n")
    problems = REAL_GIT_TREE_PROBLEMS()
    assert problems
    assert any("git status is not clean" in problem for problem in problems)

    extraction = tmp_path / "extract"
    extraction.mkdir()
    custody = reproduce.copy_tracked_tree(extraction)
    assert (extraction / relative).read_bytes() == originals[relative]
    assert b"dirty uncommitted implementation" not in (extraction / relative).read_bytes()
    assert custody["working_tree_bytes_copied"] is False
    assert custody["untracked_files_copied"] is False
    entries = cast(list[dict[str, object]], custody["entries"])
    entry = next(item for item in entries if item["path"] == relative)
    assert entry["sha256"] == hashlib.sha256(originals[relative]).hexdigest()


def test_staged_input_change_is_refused_and_head_bytes_are_extracted(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The index is not a side channel for uncommitted measurement implementation bytes."""
    repository = tmp_path / "repo"
    repository.mkdir()
    originals = _init_input_repository(repository)
    monkeypatch.setattr(reproduce, "ROOT", repository)
    relative = "scripts/measure_flow_gain_seeds.py"
    (repository / relative).write_bytes(b"staged measurement corruption\n")
    subprocess.run(["git", "add", relative], cwd=repository, check=True)

    problems = REAL_GIT_TREE_PROBLEMS()
    assert problems
    assert any("index differs from HEAD" in problem or "git status is not clean" in problem
               for problem in problems)

    extraction = tmp_path / "extract"
    extraction.mkdir()
    reproduce.copy_tracked_tree(extraction)
    assert (extraction / relative).read_bytes() == originals[relative]


def test_assume_unchanged_measurement_input_is_a_status_anomaly_and_not_measurement_input(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Index flags cannot launder dirty source past the closed-world custody audit."""
    repository = tmp_path / "repo"
    repository.mkdir()
    originals = _init_input_repository(repository)
    monkeypatch.setattr(reproduce, "ROOT", repository)
    relative = "scripts/measure_flow_gain_seeds.py"
    (repository / relative).write_bytes(b"hidden assume-unchanged corruption\n")
    subprocess.run(["git", "update-index", "--assume-unchanged", relative],
                   cwd=repository, check=True)

    problems = REAL_GIT_TREE_PROBLEMS()
    assert any("index custody flags are anomalous" in problem for problem in problems)

    extraction = tmp_path / "extract"
    extraction.mkdir()
    reproduce.copy_tracked_tree(extraction)
    assert (extraction / relative).read_bytes() == originals[relative]


def test_relevant_untracked_input_is_refused_and_never_extracted(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An untracked Python input cannot ride into the isolated measurement workspace."""
    repository = tmp_path / "repo"
    repository.mkdir()
    _init_input_repository(repository)
    monkeypatch.setattr(reproduce, "ROOT", repository)
    untracked = repository / "scripts" / "hostile_untracked_input.py"
    untracked.write_text("print('must never enter measurement')\n")

    problems = REAL_GIT_TREE_PROBLEMS()
    assert problems
    assert any("hostile_untracked_input.py" in problem for problem in problems)

    extraction = tmp_path / "extract"
    extraction.mkdir()
    reproduce.copy_tracked_tree(extraction)
    assert not (extraction / "scripts" / "hostile_untracked_input.py").exists()


def test_protected_output_corruption_is_refused_and_head_bytes_are_extracted(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Protected-output corruption is an input-custody failure before measurement starts."""
    repository = tmp_path / "repo"
    repository.mkdir()
    originals = _init_input_repository(repository)
    monkeypatch.setattr(reproduce, "ROOT", repository)
    relative = reproduce.PROTECTED[0]
    (repository / relative).write_bytes(b"protected output corruption\n")

    assert REAL_GIT_TREE_PROBLEMS()
    extraction = tmp_path / "extract"
    extraction.mkdir()
    reproduce.copy_tracked_tree(extraction)
    assert (extraction / relative).read_bytes() == originals[relative]


def test_immutable_extraction_refuses_a_nonempty_measurement_destination(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Preexisting bytes are never admitted as part of the isolated input workspace."""
    repository = tmp_path / "repo"
    repository.mkdir()
    _init_input_repository(repository)
    monkeypatch.setattr(reproduce, "ROOT", repository)
    extraction = tmp_path / "extract"
    extraction.mkdir()
    (extraction / "scripts").mkdir()
    (extraction / "scripts" / "preexisting_input.py").write_text("hostile\n")
    with pytest.raises(reproduce.ProtectedArtifactError, match="must already exist and be empty"):
        reproduce.copy_tracked_tree(extraction)


def test_driver_main_refuses_dirty_tree_before_runtime_or_measurement(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """The production ordering is strict input refusal first; no runtime or sweep is spent."""
    monkeypatch.setattr(reproduce, "git_tree_problems", lambda: ["dirty test input"])
    calls: list[list[str]] = []
    monkeypatch.setattr(reproduce, "run", lambda *args, **kwargs: calls.append(list(args)))
    assert reproduce.main() == 2
    assert calls == []
    err = capsys.readouterr().err
    assert "source tree is not exactly HEAD" in err
    assert "torch is not importable" not in err


def test_run_preserves_raw_stdout_stderr_logs_and_machine_record_fields(tmp_path: Path) -> None:
    """A full-run claim has byte-identical raw command logs to audit, not only prose."""
    outcome = reproduce.run(
        [sys.executable, "-c",
         "import sys; sys.stdout.write('raw stdout\\n'); sys.stderr.write('raw stderr\\n')"],
        ROOT,
        evidence_dir=tmp_path,
        step_name="01-negative-control")
    assert outcome is not None
    assert outcome["exit_code"] == 0
    stdout_log = (tmp_path / "01-negative-control.stdout.log").read_bytes()
    stderr_log = (tmp_path / "01-negative-control.stderr.log").read_bytes()
    assert stdout_log == b"raw stdout\n"
    assert stderr_log == b"raw stderr\n"
    stdout_record = outcome["stdout_log"]
    stderr_record = outcome["stderr_log"]
    assert isinstance(stdout_record, dict) and isinstance(stderr_record, dict)
    assert stdout_record["sha256"] == hashlib.sha256(stdout_log).hexdigest()
    assert stderr_record["sha256"] == hashlib.sha256(stderr_log).hexdigest()
    assert stdout_record["bytes"] == len(stdout_log)
    assert stderr_record["bytes"] == len(stderr_log)
    assert outcome["environment_recorded"] is False


def test_raft_checkpoint_preflight_wrong_bytes_fail_before_measurement(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A poisoned cache is a cheap preflight refusal, not a post-sweep byte surprise."""
    checkpoint = (tmp_path / "hub" / "checkpoints" / reproduce.RAFT_SMALL_CHECKPOINT_NAME)
    checkpoint.parent.mkdir(parents=True)
    checkpoint.write_bytes(b"wrong checkpoint bytes")
    monkeypatch.setenv("TORCH_HOME", str(tmp_path))
    monkeypatch.setattr(reproduce, "declared_raft_weights_sha256", lambda root: "0" * 64)
    refusals, record = reproduce.raft_checkpoint_preflight(ROOT)
    assert refusals
    assert "not registered" in refusals[0]
    assert record["status"] == "mismatch"

    data = b"checkpoint bytes for the positive control"
    checkpoint.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    import raft_checkpoint
    monkeypatch.setattr(raft_checkpoint, "RAFT_CHECKPOINT_SHA256", digest)
    monkeypatch.setattr(raft_checkpoint, "RAFT_CHECKPOINT_BYTES", len(data))
    monkeypatch.setattr(reproduce, "declared_raft_weights_sha256", lambda root: digest)
    refusals, record = reproduce.raft_checkpoint_preflight(ROOT)
    assert refusals == []
    assert record["status"] == "pass"
    assert record["actual_sha256"] == digest

    checkpoint.unlink()
    refusals, record = reproduce.raft_checkpoint_preflight(ROOT)
    assert refusals
    assert "absent before model construction" in refusals[0]
    assert record["status"] == "absent"


def test_canonical_numeric_runtime_covers_each_dynamic_dispatch_family() -> None:
    """The reproduction contract names the kernel/thread controls it depends on."""
    for key in (
            "GLIBC_TUNABLES",
            "OPENCV_CPU_DISABLE",
            "OPENCV_IPP",
            "DNNL_MAX_CPU_ISA",
            "ATEN_CPU_CAPABILITY",
            "NPY_DISABLE_CPU_FEATURES",
            "OMP_NUM_THREADS",
            "MKL_NUM_THREADS",
            "MKL_CBWR",
            "MKL_ENABLE_INSTRUCTIONS",
            "OPENBLAS_NUM_THREADS",
            "OPENBLAS_CORETYPE",
            "NUMEXPR_NUM_THREADS",
            "OPENCV_NUM_THREADS",
            "PYTHONHASHSEED"):
        assert CANONICAL_ENV[key]
    measurement = (ROOT / "scripts" / "measure_flow_gain_seeds.py").read_text()
    assert "canonical_env_mismatches" in measurement
    assert "torch.use_deterministic_algorithms(True)" in measurement
    assert "cv2.setNumThreads" in measurement
    assert "cv2.getNumThreads() != CANONICAL_OPENCV_THREADS" in measurement
    assert "requires one OpenCV thread" in measurement


def test_raft_checkpoint_admission_is_before_construction_and_write_once(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The pinned checkpoint reader verifies local bytes before any model object exists."""
    import raft_checkpoint

    payload = b"synthetic checkpoint fixture"
    digest = hashlib.sha256(payload).hexdigest()
    monkeypatch.setattr(raft_checkpoint, "RAFT_CHECKPOINT_SHA256", digest)
    monkeypatch.setattr(raft_checkpoint, "RAFT_CHECKPOINT_BYTES", len(payload))
    target = raft_checkpoint.checkpoint_path(tmp_path)
    target.parent.mkdir(parents=True)

    refusals, record = raft_checkpoint.inspect_checkpoint(target)
    assert refusals and record["status"] == "absent"

    target.write_bytes(payload + b"corrupt")
    refusals, record = raft_checkpoint.inspect_checkpoint(target)
    assert refusals and record["status"] == "mismatch"

    target.write_bytes(payload)
    refusals, record = raft_checkpoint.inspect_checkpoint(target)
    assert refusals == []
    assert record["verified_before_model_construction"] is True
    loaded, loaded_record = raft_checkpoint.verified_checkpoint_bytes(tmp_path)
    assert loaded == payload
    assert loaded_record["actual_sha256"] == digest

    target.unlink()
    target.symlink_to(tmp_path / "elsewhere")
    refusals, record = raft_checkpoint.inspect_checkpoint(target)
    assert refusals and record["status"] == "not-regular-file"


def test_raft_checkpoint_write_once_admission_never_replaces_existing_bytes(tmp_path: Path) -> None:
    import raft_checkpoint

    target = tmp_path / "checkpoint.pth"
    assert raft_checkpoint._write_once(target, b"first") is True
    assert raft_checkpoint._write_once(target, b"second") is False
    assert target.read_bytes() == b"first"



@pytest.mark.parametrize("component", ["hub", "checkpoints"])
def test_raft_checkpoint_rejects_symlinked_cache_parent_components(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, component: str) -> None:
    import raft_checkpoint

    payload = b"parent symlink fixture"
    digest = hashlib.sha256(payload).hexdigest()
    monkeypatch.setattr(raft_checkpoint, "RAFT_CHECKPOINT_SHA256", digest)
    monkeypatch.setattr(raft_checkpoint, "RAFT_CHECKPOINT_BYTES", len(payload))
    cache = tmp_path / "cache"
    outside = tmp_path / "outside"
    target_tree = outside / "hub" / "checkpoints"
    target_tree.mkdir(parents=True)
    (target_tree / raft_checkpoint.RAFT_CHECKPOINT_NAME).write_bytes(payload)
    if component == "hub":
        cache.mkdir()
        (cache / "hub").symlink_to(outside / "hub", target_is_directory=True)
    else:
        (cache / "hub").mkdir(parents=True)
        (cache / "hub" / "checkpoints").symlink_to(target_tree, target_is_directory=True)

    refusals, record = raft_checkpoint.inspect_checkpoint(
        raft_checkpoint.checkpoint_path(cache), cache)

    assert refusals
    assert record["status"] == "invalid-cache-component"


def test_raft_preflight_refuses_parent_symlink_without_writing_outside_cache(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import raft_checkpoint

    payload = b"preflight parent symlink fixture"
    digest = hashlib.sha256(payload).hexdigest()
    monkeypatch.setattr(raft_checkpoint, "RAFT_CHECKPOINT_SHA256", digest)
    monkeypatch.setattr(raft_checkpoint, "RAFT_CHECKPOINT_BYTES", len(payload))
    cache = tmp_path / "cache"
    outside_hub = tmp_path / "outside" / "hub"
    outside_hub.mkdir(parents=True)
    cache.mkdir()
    (cache / "hub").symlink_to(outside_hub, target_is_directory=True)

    class Response:
        def __enter__(self) -> "Response":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def read(self, _length: int) -> bytes:
            return payload

    monkeypatch.setattr("urllib.request.urlopen", lambda *_args, **_kwargs: Response())

    refusals, record = raft_checkpoint.ensure_checkpoint(cache)

    assert refusals
    assert record["status"] == "invalid-cache-component"
    assert record["acquisition"] == "refused-existing-invalid-cache-entry"
    assert not (outside_hub / "checkpoints" / raft_checkpoint.RAFT_CHECKPOINT_NAME).exists()


def test_machine_class_instability_turns_a_byte_pass_into_a_typed_failure(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _pin_reproducing_runtime(monkeypatch, tmp_path)
    before_fp = cast(Any, reproduce).host_fingerprint()
    changed_fp = json.loads(json.dumps(before_fp))
    changed_fp["cpu"]["stepping"] = "changed-during-run"
    fingerprints = iter([before_fp, changed_fp])
    monkeypatch.setattr(cast(Any, reproduce), "host_fingerprint", lambda: next(fingerprints))

    def fake_run(argv: list[str], cwd: Path, env: dict[str, str] | None = None,
                 **kwargs: object) -> None:
        _regenerate_expected_outputs(argv, cwd)

    monkeypatch.setattr(reproduce, "run", fake_run)
    evidence_base = tmp_path / "evidence"
    assert reproduce.main(["--evidence-dir", str(evidence_base)]) == 1
    execution_record = json.loads(
        (next(evidence_base.iterdir()) / "execution-record.json").read_text())
    assert execution_record["verdict"] == "fail-machine-class-changed-during-run"
    assert execution_record["host_fingerprint_stability"]["stable"] is False
    assert any("machine-class fingerprint changed" in failure
               for failure in execution_record["failures"])


def test_missing_image_identity_turns_a_byte_pass_into_typed_evidence_failure(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    _pin_reproducing_runtime(monkeypatch, tmp_path)
    monkeypatch.delenv("CYCLEGRAPH_REPRO_IMAGE_ID", raising=False)

    def fake_run(argv: list[str], cwd: Path, env: dict[str, str] | None = None,
                 **kwargs: object) -> None:
        _regenerate_expected_outputs(argv, cwd)

    monkeypatch.setattr(reproduce, "run", fake_run)
    evidence_base = tmp_path / "evidence"
    assert reproduce.main(["--evidence-dir", str(evidence_base)]) == 1
    execution_record = json.loads(
        (next(evidence_base.iterdir()) / "execution-record.json").read_text())
    assert execution_record["verdict"] == "fail-machine-class-evidence-incomplete"
    assert any("immutable local image ID is absent" in failure
               for failure in execution_record["failures"])
    assert "protected headline artifacts reproduced exactly" not in capsys.readouterr().out


def test_raft_dangling_symlink_is_refused_before_acquisition(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import raft_checkpoint

    cache = tmp_path / "cache"
    target = raft_checkpoint.checkpoint_path(cache)
    target.parent.mkdir(parents=True)
    target.symlink_to(tmp_path / "missing-target")

    def forbidden_urlopen(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("dangling cache symlink must not enter acquisition")

    monkeypatch.setattr("urllib.request.urlopen", forbidden_urlopen)
    refusals, record = raft_checkpoint.ensure_checkpoint(cache)

    assert refusals
    assert record["status"] == "not-regular-file"
    assert record["acquisition"] == "refused-existing-invalid-cache-entry"


def test_raft_oversized_checkpoint_read_is_bounded_before_rejection(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import raft_checkpoint

    payload = b"short checkpoint fixture"
    monkeypatch.setattr(raft_checkpoint, "RAFT_CHECKPOINT_BYTES", len(payload))
    monkeypatch.setattr(raft_checkpoint, "RAFT_CHECKPOINT_SHA256", hashlib.sha256(payload).hexdigest())
    target = raft_checkpoint.checkpoint_path(tmp_path)
    target.parent.mkdir(parents=True)
    target.write_bytes(payload + b"extra")

    refusals, record = raft_checkpoint.inspect_checkpoint(target)

    assert refusals and "length exceeds" in refusals[0]
    assert record["status"] == "mismatch"
    assert record["sha256_computed"] is False
    assert record["actual_bytes"] == len(payload) + len(b"extra")
    assert "actual_sha256" not in record


@pytest.mark.parametrize("component", ["cache", "hub", "checkpoints"])
def test_raft_invalid_parent_cache_component_is_refused_before_acquisition(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, component: str) -> None:
    import raft_checkpoint

    cache = tmp_path / "cache"
    outside = tmp_path / "outside"
    if component == "cache":
        outside.mkdir()
        cache.symlink_to(outside, target_is_directory=True)
    elif component == "hub":
        target = outside / "hub"
        (target / "checkpoints").mkdir(parents=True)
        cache.mkdir()
        (cache / "hub").symlink_to(target, target_is_directory=True)
    else:
        target = outside / "checkpoints"
        target.mkdir(parents=True)
        (cache / "hub").mkdir(parents=True)
        (cache / "hub" / "checkpoints").symlink_to(target, target_is_directory=True)

    def forbidden_urlopen(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("invalid cache parent must not enter acquisition")

    monkeypatch.setattr("urllib.request.urlopen", forbidden_urlopen)
    refusals, record = raft_checkpoint.ensure_checkpoint(cache)

    assert refusals
    assert record["status"] == "invalid-cache-component"
    assert record["acquisition"] == "refused-existing-invalid-cache-entry"


def test_numeric_runtime_comparison_rejects_exact_type_laundering(tmp_path: Path) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    shutil.copyfile(ROOT / "scripts/canonical_numeric_probe_contract.json",
                    scripts / "canonical_numeric_probe_contract.json")
    current = json.loads((ROOT / "results" / "flow_gain_seeds.json").read_text())
    target = tmp_path / "results" / "flow_gain_seeds.json"
    target.parent.mkdir(parents=True)

    baseline = copy.deepcopy(current)
    target.write_text(json.dumps(baseline) + "\n")
    assert reproduce.declared_numeric_runtime_refusals(tmp_path) == []

    laundered_probe = copy.deepcopy(current)
    probe = laundered_probe["numerical_runtime"]["numeric_probe_pre_measurement"]["probes"][
        "control_state_behavior"]
    probe["input_bytes"] = float(probe["input_bytes"])
    target.write_text(json.dumps(laundered_probe) + "\n")
    assert reproduce.declared_numeric_runtime_refusals(tmp_path)

    laundered_torch = copy.deepcopy(current)
    laundered_torch["raft"]["torch_deterministic_algorithms"] = 1
    target.write_text(json.dumps(laundered_torch) + "\n")
    assert reproduce.declared_numeric_runtime_refusals(tmp_path)
