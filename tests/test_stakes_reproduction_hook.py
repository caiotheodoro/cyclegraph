"""Regression tests for the issue #17 `scripts/stakes.py --check` reproduction hook.

The hook is harness/provenance completion only: it must exist in both reproduction drivers,
it must run over the reproduced or reference bytes inside the isolated copy, it must fail
closed when the committed stakes artifact is not what those bytes recompute, and it must
never write the artifact.
"""

from __future__ import annotations

import hashlib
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
import reproduction_evidence  # noqa: E402
import replicate_semantic  # noqa: E402
import stakes  # noqa: E402
import canonical_numeric_runtime as canonical_runtime  # noqa: E402
from tests.machine_fixtures import (  # noqa: E402
    canonical_runtime_corroboration_pass,
    fake_successful_command_record,
    passing_input_custody,
    passing_package_wheel_identities,
    passing_raft_checkpoint_preflight,
    passing_semantic_comparison,
    passing_torch_preflight_record,
    synthetic_machine_fingerprint,
)
from canonical_numeric_runtime import CANONICAL_CONTAINER  # noqa: E402


@pytest.fixture(autouse=True)
def _reproduction_hook_tests_assume_a_clean_tree(monkeypatch: pytest.MonkeyPatch) -> None:
    """Driver-control tests stay hermetic while the development checkout itself is dirty."""
    monkeypatch.setattr(reproduce, "git_tree_problems", lambda: [])


def _declared_raft_torch_version() -> str:
    payload = json.loads((ROOT / "results" / "flow_gain_seeds.json").read_text())
    version = payload["raft"]["torch_version"]
    assert isinstance(version, str) and version
    return version


def _pin_reproducing_runtime(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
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


def _regenerate_expected_outputs(argv: list[str], cwd: Path) -> None:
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


def test_both_reproduction_drivers_carry_the_exact_issue_hook() -> None:
    """Issue #17's end state: the reproduction path runs `python3 scripts/stakes.py --check`."""
    reproduce_source = (ROOT / "scripts" / "reproduce.py").read_text()
    assert '"scripts/stakes.py", "--check"' in reproduce_source
    semantic_source = (ROOT / "scripts" / "replicate_semantic.py").read_text()
    assert '"scripts/stakes.py", "--check"' in semantic_source


def test_neither_driver_ever_writes_or_regenerates_the_stakes_artifact() -> None:
    """`--check` is read-only. A write-mode stakes invocation in a reproduction driver
    would let the reproduction path mint or overwrite evidence, which is exactly the
    laundering the hook must never do."""
    for script in ("reproduce.py", "replicate_semantic.py"):
        source = (ROOT / "scripts" / script).read_text()
        for line in source.splitlines():
            if "stakes.py" in line and not line.lstrip().startswith("#"):
                assert "--check" in line or "never" in line or "hook" in line, (
                    f"{script}: stakes invocation without --check: {line}")


def test_semantic_hook_is_in_the_reference_input_consistency_phase_not_regeneration() -> None:
    """The semantic lane tolerates governed measurement movement, so the committed stakes
    artifact is only meaningfully checked against the immutable reference bytes, after they
    are copied over the regenerated workspace copy."""
    source = (ROOT / "scripts" / "replicate_semantic.py").read_text()
    regeneration_steps = source.index("steps = [")
    consistency = source.index("consistency_steps = [")
    reference_copy = source.index("shutil.copy2(ROOT / SEEDS, workspace / SEEDS)")
    hook = source.index('[py, "scripts/stakes.py", "--check"]')
    assert regeneration_steps < reference_copy < consistency < hook
    regeneration_block = source[regeneration_steps:reference_copy]
    assert "stakes" not in regeneration_block


def test_reproduce_hook_runs_inside_the_isolated_copy_after_the_export_checks(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    commands: list[list[str]] = []
    workspaces: list[Path] = []
    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *paths: True)
    _pin_reproducing_runtime(monkeypatch, tmp_path)

    def fake_run(argv: list[str], cwd: Path, env: dict[str, str] | None = None,
                 **kwargs: object) -> dict[str, object] | None:
        assert cwd != ROOT
        commands.append(argv)
        workspaces.append(cwd)
        _regenerate_expected_outputs(argv, cwd)
        return fake_successful_command_record(
            argv, cwd, kwargs.get("evidence_dir"), str(kwargs.get("step_name", "command")))

    monkeypatch.setattr(reproduce, "run", fake_run)
    before = reproduce.fingerprint_protected(ROOT)
    assert reproduce.main() == 0
    assert reproduce.fingerprint_protected(ROOT) == before
    rendered = [" ".join(command) for command in commands]
    hook_index = next(i for i, command in enumerate(rendered)
                      if command.endswith("scripts/stakes.py --check"))
    assert rendered[hook_index - 1].endswith("scripts/export_zenodo_metadata.py --check")
    # The hook never ran against the real tree: every command shared one isolated workspace.
    assert len(set(workspaces)) == 1


def test_reproduce_fails_closed_when_the_stakes_check_fails(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    """A stakes artifact that the reproduced measurement bytes do not recompute is a
    reproduction failure, not a tolerated difference."""
    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *paths: True)
    _pin_reproducing_runtime(monkeypatch, tmp_path)

    def fake_run(argv: list[str], cwd: Path, env: dict[str, str] | None = None,
                 **kwargs: object) -> None:
        _regenerate_expected_outputs(argv, cwd)
        if Path(argv[1]).name == "stakes.py":
            raise subprocess.CalledProcessError(1, argv)

    monkeypatch.setattr(reproduce, "run", fake_run)
    before = reproduce.fingerprint_protected(ROOT)
    assert reproduce.main() == 1
    assert reproduce.fingerprint_protected(ROOT) == before
    err = capsys.readouterr().err
    assert "isolated reproduction failed closed" in err
    assert "stakes.py" in err


def _fake_semantic_driver(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    image_id = "sha256:" + "a" * 64
    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_ID", image_id)
    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_REPO_DIGESTS", "[]")
    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_CONFIG", json.dumps({"Env": ["PATH=/usr/local/bin"], "Labels": {}}))
    monkeypatch.setenv(
        "CYCLEGRAPH_REPRO_IMAGE_ROOTFS",
        json.dumps({"Type": "layers", "Layers": [image_id]}))
    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_METADATA", json.dumps({"LastTagTime": "test"}))
    monkeypatch.setenv("CYCLEGRAPH_REPRO_DOCKER_ENGINE_VERSION", json.dumps("test-engine"))
    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *args: True)
    monkeypatch.setattr(reproduce, "host_fingerprint", synthetic_machine_fingerprint)
    monkeypatch.setattr(replicate_semantic, "host_fingerprint", synthetic_machine_fingerprint)
    monkeypatch.setattr(reproduction_evidence, "host_fingerprint", synthetic_machine_fingerprint)
    monkeypatch.setattr(reproduction_evidence.platform, "python_version",
                        lambda: CANONICAL_CONTAINER["python"])
    monkeypatch.setattr(
        reproduction_evidence, "canonical_container_runtime_corroboration",
        lambda: canonical_runtime_corroboration_pass(CANONICAL_CONTAINER))
    monkeypatch.setattr(
        reproduction_evidence, "package_wheel_identities",
        lambda: passing_package_wheel_identities(reproduction_evidence.PACKAGE_IDENTITY_KEYS))
    # The drift gate flags any protected entry absent from the post-run fingerprint, so the
    # double must return a complete fingerprint shape rather than an empty dict. The real
    # artifacts never move during the test, so one frozen snapshot is honest here.
    frozen_fingerprints = reproduce.fingerprint_protected(ROOT)
    monkeypatch.setattr(reproduce, "fingerprint_protected",
                        lambda root: dict(frozen_fingerprints))
    monkeypatch.setattr(reproduce, "runtime_platform", lambda: ("Linux", "x86_64"))
    monkeypatch.setattr(reproduce, "runtime_refusals", lambda *args: [])
    monkeypatch.setattr(reproduce, "declared_numeric_runtime_refusals", lambda root: [])
    monkeypatch.setattr(reproduce, "raft_checkpoint_preflight", lambda root: ([], passing_raft_checkpoint_preflight()))
    monkeypatch.setattr(replicate_semantic, "canonical_container_mismatches", lambda: [])
    monkeypatch.setattr(replicate_semantic, "canonical_cpu_mismatches", lambda: [])
    def fake_compare(reference: Path, regenerated: Path, spec: dict[str, object]) -> dict[str, object]:
        comparison = passing_semantic_comparison(byte_equal=False)
        comparison["reference"] = str(reference)
        comparison["regenerated"] = str(regenerated)
        if spec.get("derived_spread_consistency") is True:
            comparison["derived_spread_consistency"] = "checked"
        return comparison

    monkeypatch.setattr(replicate_semantic, "compare_artifact_files", fake_compare)

    def fake_copy_tracked_tree(workspace: Path) -> dict[str, object]:
        for relative in reproduce.PROTECTED:
            path = workspace / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("isolated negative-control placeholder\n")
        contract = workspace / "scripts" / "semantic_reproduction_contract.json"
        contract.parent.mkdir(parents=True, exist_ok=True)
        contract.write_bytes((ROOT / "scripts" / "semantic_reproduction_contract.json").read_bytes())
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=ROOT, text=True).strip()
        custody = passing_input_custody(commit, tree)
        committed = reproduce.committed_regular_entries(tree, "sha1")
        entries = []
        for custody_path in sorted(committed):
            expected = committed[custody_path]
            executable = expected["mode"] == "100755"
            governed_digests = {
                "scripts/semantic_reproduction_contract.json":
                    reproduction_evidence.SEMANTIC_CONTRACT_SHA256,
                "scripts/canonical_numeric_probe_contract.json":
                    reproduction_evidence.CANONICAL_NUMERIC_PROBE_CONTRACT_SHA256,
            }
            entries.append({
                "archive_mode": "0755" if executable else "0644",
                "git_mode": expected["mode"],
                "git_object_id": expected["object_id"],
                "mode": "0755" if executable else "0644",
                "object_hash_verified": True,
                "path": custody_path,
                "sha256": governed_digests.get(custody_path, "8" * 64),
                "size": 1,
            })
        manifest = hashlib.sha256(
            json.dumps(entries, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        custody.update({
            "entries": entries,
            "input_manifest_sha256": manifest,
            "tracked_file_count": len(entries),
        })
        return custody

    monkeypatch.setattr(reproduce, "copy_tracked_tree", fake_copy_tracked_tree)
    valid_record = passing_torch_preflight_record(synthetic_machine_fingerprint())
    calls: list[list[str]] = []

    def fake_run(argv: list[str], cwd: Path, env: dict[str, str]) -> tuple[int, str]:
        calls.append(argv)
        script = Path(argv[1]).name
        if script == "preflight_torch_numeric_probe.py":
            out = Path(argv[argv.index("--out") + 1])
            out.write_text(json.dumps(valid_record))
            return 0, ""
        if script == "make_readme_figure.py":
            for name in ("fig-flow-gain-light.svg", "fig-flow-gain-dark.svg"):
                target = cwd / "docs/assets" / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / "docs/assets" / name, target)
            return 0, ""
        if script == "export_zenodo_metadata.py":
            shutil.copyfile(ROOT / ".zenodo.json", cwd / ".zenodo.json")
            return 0, ""
        if script == "export_paper_tables.py":
            real_dir = ROOT / "paper" / "generated"
            target_dir = cwd / "paper" / "generated"
            target_dir.mkdir(parents=True, exist_ok=True)
            for generated in real_dir.iterdir():
                shutil.copyfile(generated, target_dir / generated.name)
            return 0, ""
        if script in ("measure_flow_gain_seeds.py", "summarise_seed_intervals.py"):
            return 0, ""
        if script == "stakes.py":
            assert "--check" in argv
            return 0, ""
        raise AssertionError(f"unexpected subprocess: {argv}")

    monkeypatch.setattr(replicate_semantic, "_run", fake_run)
    return calls


def test_semantic_driver_passes_when_the_reference_input_stakes_check_passes(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls = _fake_semantic_driver(monkeypatch)
    report_out = tmp_path / "report.json"
    assert replicate_semantic.main(["--report-out", str(report_out)]) == 0
    report = json.loads(report_out.read_text())
    assert report["downstream_consistency"]["verdict"] == "pass"
    assert reproduction_evidence.machine_class_evidence_failures(
        report, reproduction_evidence.SEMANTIC_REPLICATION_LANE) == []
    wrong_verdict = json.loads(json.dumps(report))
    wrong_verdict["verdict"] = "pass-machine-class-scoped-byte-equality"
    assert reproduction_evidence.machine_class_evidence_failures(
        wrong_verdict, reproduction_evidence.SEMANTIC_REPLICATION_LANE)
    reduced_host = json.loads(json.dumps(report))
    reduced_host["host_fingerprint_end"]["cpu"].pop("stepping")
    assert reproduction_evidence.machine_class_evidence_failures(
        reduced_host, reproduction_evidence.SEMANTIC_REPLICATION_LANE)
    unstable_host = json.loads(json.dumps(report))
    unstable_host["host_fingerprint_stability"]["mismatches"] = ["cpu changed"]
    assert reproduction_evidence.machine_class_evidence_failures(
        unstable_host, reproduction_evidence.SEMANTIC_REPLICATION_LANE)
    contradictory_host = json.loads(json.dumps(report))
    contradictory_host["host_fingerprint_end"]["cpu"]["vendor_id"] = "changed-after-start"
    assert reproduction_evidence.machine_class_evidence_failures(
        contradictory_host, reproduction_evidence.SEMANTIC_REPLICATION_LANE)
    stakes_calls = [call for call in calls if Path(call[1]).name == "stakes.py"]
    assert len(stakes_calls) == 1


def test_semantic_driver_fails_when_the_reference_input_stakes_check_fails(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A stale or inconsistent committed stakes artifact is a consistency finding in the
    semantic lane, never a tolerated measurement movement."""
    calls = _fake_semantic_driver(monkeypatch)
    real_run = replicate_semantic._run

    def failing_stakes(argv: list[str], cwd: Path, env: dict[str, str]) -> tuple[int, str]:
        if Path(argv[1]).name == "stakes.py":
            return 1, "stale or missing: results/stakes.json"
        return real_run(argv, cwd, env)

    monkeypatch.setattr(replicate_semantic, "_run", failing_stakes)
    report_out = tmp_path / "report.json"
    assert replicate_semantic.main(["--report-out", str(report_out)]) == 1
    report = json.loads(report_out.read_text())
    consistency = report["downstream_consistency"]
    assert consistency["verdict"] == "fail"
    assert any("stakes.py" in failure for failure in consistency["failures"])
    assert any("stakes.py" in failure for failure in report["failures"])
    assert calls  # the driver reached the consistency phase through the measurement path


def test_stakes_check_is_read_only_and_never_writes_the_artifact(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`--check` against missing, stale or current bytes never writes anything."""
    missing = tmp_path / "missing" / "stakes.json"
    monkeypatch.setattr(stakes, "OUT", missing)
    assert stakes.main(["--check"]) == 1
    assert not missing.exists()

    stale = tmp_path / "stale" / "stakes.json"
    stale.parent.mkdir(parents=True)
    stale.write_text('{"status": "complete_arithmetic"}\n')
    before = stale.read_bytes()
    monkeypatch.setattr(stakes, "OUT", stale)
    assert stakes.main(["--check"]) == 1
    assert stale.read_bytes() == before

    current = tmp_path / "current" / "stakes.json"
    current.parent.mkdir(parents=True)
    current.write_text(stakes.render())
    before = current.read_bytes()
    monkeypatch.setattr(stakes, "OUT", current)
    assert stakes.main(["--check"]) == 0
    assert current.read_bytes() == before

    committed = json.loads((ROOT / "results" / "stakes.json").read_text())
    assert committed["status"] == "complete_arithmetic"
    assert committed["complete"] is True
    assert committed["blocking_inputs"] == []
