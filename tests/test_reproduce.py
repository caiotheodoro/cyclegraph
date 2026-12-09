"""`make reproduce` either reruns the RAFT-inclusive headline or refuses loudly."""

from __future__ import annotations

import copy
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

PROVENANCE_KEYS = ("torch_version", "weights_sha256")
BASE_ARTIFACT = "1fc395505dd07627c05c08a5fe8f6eb01dd558a6:results/flow_gain_seeds.json"


def _declared_raft_torch_version() -> str:
    payload = json.loads((ROOT / "results" / "flow_gain_seeds.json").read_text())
    version = payload["raft"]["torch_version"]
    assert isinstance(version, str) and version
    return version


def _pin_reproducing_runtime(monkeypatch: pytest.MonkeyPatch) -> None:
    """Shape the runtime as the pinned one: the artifact's declared torch, Linux x86_64.

    The suite runs on macOS too, so the pinned runtime is injected rather than assumed;
    the pure platform probes below are what exercise the Darwin-shaped refusal.
    """
    fake_torch = types.SimpleNamespace(__version__=_declared_raft_torch_version())
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    monkeypatch.setattr(reproduce, "runtime_platform", lambda: ("Linux", "x86_64"))


def _without_raft_provenance(payload: dict[str, object]) -> dict[str, object]:
    stripped = copy.deepcopy(payload)
    raft = stripped["raft"]
    assert isinstance(raft, dict)
    for key in PROVENANCE_KEYS:
        raft.pop(key, None)
    return stripped


def _base_flow_gain_seeds() -> dict[str, object]:
    raw = subprocess.check_output(["git", "show", BASE_ARTIFACT], cwd=ROOT, text=True)
    result = json.loads(raw)
    assert isinstance(result, dict)
    return result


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


def test_provenance_edit_changed_no_number() -> None:
    """The provenance edit adds exactly two keys and leaves every pre-existing value alone."""
    current = json.loads((ROOT / "results" / "flow_gain_seeds.json").read_text())
    raft = current["raft"]
    assert isinstance(raft, dict)
    for key in PROVENANCE_KEYS:
        assert isinstance(raft.get(key), str) and raft[key]
    assert _without_raft_provenance(current) == _base_flow_gain_seeds()


def test_provenance_comparison_negative_control_detects_numeric_drift() -> None:
    """The no-drift comparison is not vacuous: one changed measured gain fails it."""
    current = json.loads((ROOT / "results" / "flow_gain_seeds.json").read_text())
    stripped = _without_raft_provenance(current)
    raft = stripped["raft"]
    assert isinstance(raft, dict)
    by_width = raft["by_width"]
    assert isinstance(by_width, dict)
    width = by_width["960"]
    assert isinstance(width, dict)
    rows = width["by_displacement"]
    assert isinstance(rows, list)
    row = rows[0]
    assert isinstance(row, dict)
    assert isinstance(row["mean"], float)
    row["mean"] = row["mean"] + 0.0001
    assert stripped != _base_flow_gain_seeds()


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
    monkeypatch.setattr(reproduce, "run", lambda argv, cwd: calls.append(argv))
    assert reproduce.main() == 2
    assert calls == []
    err = capsys.readouterr().err
    assert "pinned to Linux" in err
    assert "does not match the artifact's declared torch_version" in err


def test_reproduce_command_order_isolated_copy_and_real_bytes_unchanged(
        monkeypatch: pytest.MonkeyPatch) -> None:
    commands: list[list[str]] = []
    workspaces: list[Path] = []
    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *paths: True)
    _pin_reproducing_runtime(monkeypatch)

    def fake_run(argv: list[str], cwd: Path) -> None:
        assert cwd != ROOT
        assert cwd.is_dir()
        commands.append(argv)
        workspaces.append(cwd)
        _regenerate_expected_outputs(argv, cwd)

    monkeypatch.setattr(reproduce, "run", fake_run)
    before = reproduce.fingerprint_protected(ROOT)
    assert reproduce.main() == 0
    assert reproduce.fingerprint_protected(ROOT) == before
    assert len(set(workspaces)) == 1
    rendered = [" ".join(command) for command in commands]
    assert rendered[0].endswith(
        "scripts/measure_flow_gain_seeds.py --seeds 20 --raft-seeds 10")
    assert rendered[1].endswith("scripts/summarise_seed_intervals.py")
    assert rendered[2].endswith("scripts/make_readme_figure.py")
    assert any(command.endswith("scripts/export_paper_tables.py --check")
               for command in rendered)
    assert any(command.endswith("scripts/export_zenodo_metadata.py --check")
               for command in rendered)


def test_reproduce_fails_closed_on_isolated_mutation_without_touching_real_bytes(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *paths: True)
    _pin_reproducing_runtime(monkeypatch)

    def fake_run(argv: list[str], cwd: Path) -> None:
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
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *paths: True)
    _pin_reproducing_runtime(monkeypatch)

    def fake_run(argv: list[str], cwd: Path) -> None:
        if Path(argv[1]).name != "make_readme_figure.py":
            _regenerate_expected_outputs(argv, cwd)

    monkeypatch.setattr(reproduce, "run", fake_run)
    before = reproduce.fingerprint_protected(ROOT)
    assert reproduce.main() == 1
    assert reproduce.fingerprint_protected(ROOT) == before
    assert "isolated reproduction failed closed" in capsys.readouterr().err
