"""`make reproduce` either reruns the RAFT-inclusive headline or refuses loudly."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import reproduce  # noqa: E402
import canonical_numeric_probes as numeric_probes  # noqa: E402
import canonical_numeric_runtime as canonical_runtime  # noqa: E402
from canonical_numeric_runtime import (  # noqa: E402
    CANONICAL_CONTAINER,
    CANONICAL_ENV,
    provenance as canonical_provenance,
)

PROVENANCE_KEYS = ("torch_version", "weights_sha256")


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
    marker = tmp_path / "canonical-container.json"
    marker.write_text(json.dumps(CANONICAL_CONTAINER))
    monkeypatch.setattr(canonical_runtime, "CANONICAL_CONTAINER_FILE", marker)
    monkeypatch.setattr(reproduce, "canonical_cpu_mismatches", lambda: [])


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


def test_canonical_container_marker_is_exact_and_negative_controlled(tmp_path: Path) -> None:
    """The exact OS/libc boundary is checked, not inferred from merely running in Docker."""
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
    assert "rev-parse --git-common-dir" in wrapper
    assert "$GIT_MOUNT_ARGS" in wrapper
    assert CANONICAL_CONTAINER["image"] in dockerfile
    assert "python:3.11.18-slim-bookworm@sha256:" in dockerfile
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
    monkeypatch.setattr(reproduce, "run", lambda argv, cwd, env=None: calls.append(argv))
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

    def fake_run(argv: list[str], cwd: Path, env: dict[str, str] | None = None) -> None:
        assert cwd != ROOT
        assert cwd.is_dir()
        commands.append(argv)
        workspaces.append(cwd)
        envs.append(env)
        _regenerate_expected_outputs(argv, cwd)

    monkeypatch.setattr(reproduce, "run", fake_run)
    before = reproduce.fingerprint_protected(ROOT)
    assert reproduce.main() == 0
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

    def fake_run(argv: list[str], cwd: Path, env: dict[str, str] | None = None) -> None:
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

    def fake_run(argv: list[str], cwd: Path, env: dict[str, str] | None = None) -> None:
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
