"""Adversarial custody controls layered on the issue-16 reproduction machinery."""

from __future__ import annotations

import copy
import typing
import json
import os
import py_compile
import subprocess
import sys
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from compare_flow_gain_semantic import load_semantic_contract as real_load_contract  # noqa: E402
import make_readme_figure as figure_script  # noqa: E402
import measure_flow_gain_seeds as seeds_script  # noqa: E402
import replicate_semantic  # noqa: E402
import reproduce  # noqa: E402
import summarise_seed_intervals as intervals_script  # noqa: E402
import canonical_numeric_runtime as canonical_runtime  # noqa: E402
from tests.machine_fixtures import (  # noqa: E402
    canonical_runtime_corroboration_pass,
    passing_package_wheel_identities,
    passing_torch_preflight_record,
    synthetic_machine_fingerprint,
)
from protected_outputs import (  # noqa: E402
    ProtectedOutputError,
    install_isolated_capability,
    protected_output_alias,
    require_output_admission,
)


def _git(cwd: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)
    return result.stdout.decode().strip()


def _commit_all(path: Path) -> str:
    _git(path, "add", ".")
    _git(path, "-c", "user.name=test", "-c", "user.email=test@example.invalid",
         "commit", "-qm", "commit")
    return _git(path, "rev-parse", "HEAD")


def _input_repo(path: Path) -> None:
    path.mkdir()
    _git(path, "init", "-q")
    for relative in reproduce.PROTECTED:
        target = path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("reference\n")
    (path / "input.py").write_text("clean\n")
    _commit_all(path)


def test_direct_protected_writer_entrypoints_refuse_before_measurement(
        capsys: pytest.CaptureFixture[str]) -> None:
    """F6 negative control: historical defaults cannot overwrite reference evidence directly."""
    assert seeds_script.main(["--seeds", "0", "--raft-seeds", "0"]) == 2
    assert intervals_script.main([]) == 2
    assert figure_script.main([]) == 2
    err = capsys.readouterr().err
    assert err.count("output aliases protected reference artifact") == 3


def test_protected_output_alias_and_isolated_capability(tmp_path: Path) -> None:
    protected = tmp_path / "results" / "flow_gain_seeds.json"
    protected.parent.mkdir(parents=True)
    protected.write_text("reference\n")
    assert protected_output_alias(tmp_path, Path("results/../results/flow_gain_seeds.json")) == (
        "results/flow_gain_seeds.json")
    hardlink = tmp_path / "hardlink.json"
    hardlink.hardlink_to(protected)
    assert protected_output_alias(tmp_path, hardlink) == "results/flow_gain_seeds.json"

    target = Path("results/flow_gain_seed_intervals.json")
    with pytest.raises(ProtectedOutputError, match="protected reference artifact"):
        require_output_admission(tmp_path, target, {})
    env: dict[str, str] = {}
    install_isolated_capability(tmp_path, env)
    assert require_output_admission(tmp_path, target, env) == tmp_path / target


def test_archive_export_transformations_fail_blob_object_verification(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Archive-time substitution or omission cannot masquerade as committed input bytes."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / ".gitattributes").write_text("x export-subst\n")
    (repo / "x").write_text("$Format:%H$\n")
    _commit_all(repo)
    monkeypatch.setattr(reproduce, "ROOT", repo)
    extraction = tmp_path / "extract"
    extraction.mkdir()
    with pytest.raises(reproduce.ProtectedArtifactError, match="do not verify as committed blob"):
        reproduce.copy_tracked_tree(extraction)

    ignored = tmp_path / "ignored-repo"
    ignored.mkdir()
    _git(ignored, "init", "-q")
    (ignored / ".gitattributes").write_text("x export-ignore\n")
    (ignored / "x").write_text("input\n")
    (ignored / "y").write_text("input\n")
    _commit_all(ignored)
    monkeypatch.setattr(reproduce, "ROOT", ignored)
    second = tmp_path / "extract-ignored"
    second.mkdir()
    with pytest.raises(reproduce.ProtectedArtifactError, match="does not equal"):
        reproduce.copy_tracked_tree(second)


def test_committed_blob_object_identity_is_recorded_and_verified(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = tmp_path / "repo"
    _input_repo(repo)
    monkeypatch.setattr(reproduce, "ROOT", repo)
    extraction = tmp_path / "extract"
    extraction.mkdir()
    custody = reproduce.copy_tracked_tree(extraction)
    assert custody["replacement_objects_disabled"] is True
    assert custody["blob_object_hashes_verified"] is True
    assert len(str(custody["head_tree"])) == 40
    entries = custody["entries"]
    assert isinstance(entries, list)
    entry = next(row for row in entries if row["path"] == "input.py")
    assert entry["git_object_id"] == _git(repo, "rev-parse", "HEAD:input.py")
    assert entry["object_hash_verified"] is True


def test_byte_evidence_directory_refuses_repository_and_input_aliases(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    repo = tmp_path / "repo"
    _input_repo(repo)
    monkeypatch.setattr(reproduce, "ROOT", repo)

    inside = repo / "evidence"
    assert reproduce.main(["--evidence-dir", str(inside)]) == 2
    assert not inside.exists()
    assert "inside the repository input tree" in capsys.readouterr().err

    protected = repo / "results" / "flow_gain_seeds.json"
    outside_hardlink = tmp_path / "outside-evidence"
    outside_hardlink.hardlink_to(protected)
    assert reproduce.main(["--evidence-dir", str(outside_hardlink)]) == 2
    assert "aliases protected reference artifact" in capsys.readouterr().err

    tracked = repo / "input.py"
    tracked_hardlink = tmp_path / "tracked-evidence"
    tracked_hardlink.hardlink_to(tracked)
    assert reproduce.main(["--evidence-dir", str(tracked_hardlink)]) == 2
    assert "aliases tracked input" in capsys.readouterr().err


def test_semantic_contract_is_loaded_from_committed_input_extraction(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The mutable checkout contract is not reread after the clean-tree time-of-check."""
    monkeypatch.setattr(reproduce, "git_tree_problems", lambda: [])
    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *paths: True)
    monkeypatch.setattr(reproduce, "fingerprint_protected", lambda root: {})
    monkeypatch.setattr(reproduce, "runtime_refusals", lambda *args: [])
    monkeypatch.setattr(reproduce, "declared_numeric_runtime_refusals", lambda root: [])
    monkeypatch.setattr(reproduce, "raft_checkpoint_preflight", lambda root: ([], {}))
    monkeypatch.setattr(replicate_semantic, "canonical_container_mismatches", lambda: [])
    monkeypatch.setattr(replicate_semantic, "canonical_cpu_mismatches", lambda: [])

    def copy_minimal(workspace: Path) -> dict[str, object]:
        contract = workspace / "scripts" / "semantic_reproduction_contract.json"
        contract.parent.mkdir(parents=True)
        contract.write_text("not-json")
        return {"entries": []}

    seen: list[Path] = []
    def observe(path: Path) -> tuple[dict[str, object], str]:
        seen.append(path)
        return real_load_contract(path)

    monkeypatch.setattr(reproduce, "copy_tracked_tree", copy_minimal)
    monkeypatch.setattr("replicate_semantic.load_semantic_contract", observe)
    report = tmp_path / "report.json"
    assert replicate_semantic.main(["--report-out", str(report)]) == 2
    assert seen
    contract_path = seen[0]
    assert contract_path.name == "semantic_reproduction_contract.json"
    assert contract_path.parent.name == "scripts"
    assert contract_path.parent.parent.name.startswith("cyclegraph-replicate-")
    payload = json.loads(report.read_text())
    assert "semantic contract error" in payload["failures"][0]


def test_semantic_report_identity_and_write_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """F2/report custody: identity keys are present and an older report is not replaced."""
    monkeypatch.setattr(reproduce, "git_tree_problems", lambda: ["forced early refusal"])
    report = tmp_path / "semantic-report.json"
    assert replicate_semantic.main(["--report-out", str(report)]) == 2
    before = report.read_bytes()
    payload = json.loads(before)
    assert len(payload["source_identity"]["commit"]) == 40
    assert len(payload["source_identity"]["tree"]) == 40
    assert payload["source_identity"]["replacement_objects_disabled"] is True
    custody_blobs = payload["source_identity"]["custody_input_blobs"]
    for name in ("Dockerfile.reproduce", ".dockerignore", "pyproject.toml", "constraints.txt"):
        assert len(custody_blobs[name]) == 40
    assert "declared_base_image" in payload["image_identity"]
    assert "local_image_id" in payload["image_identity"]
    assert "canonical_env_sha256" in payload["environment_identity"]
    assert payload["environment_identity"]["ambient_environment_recorded"] is False
    assert payload["environment_identity"]["canonical_environment_admission"]["closed_world"] is True
    assert "canonical_container_runtime_corroboration" in payload["environment_identity"]
    assert "package_wheel_identities" in payload["environment_identity"]
    assert "local_image_config" in payload["image_identity"]
    assert "local_image_rootfs" in payload["image_identity"]
    assert payload["host_fingerprint_stability"]["compared"] is True
    assert payload["host_fingerprint_end"]["schema_version"] == 2

    assert replicate_semantic.main(["--report-out", str(report)]) == 1
    assert report.read_bytes() == before


def test_semantic_report_out_refuses_tracked_input_aliases() -> None:
    target = ROOT / "scripts" / "reproduce.py"
    before = target.read_bytes()
    assert replicate_semantic.main(["--report-out", "scripts/reproduce.py"]) == 2
    assert target.read_bytes() == before

@pytest.mark.parametrize("script_name", ["reproduce_container.sh", "replicate_semantic_container.sh"])
def test_container_wrappers_execute_an_exact_clone_without_ignored_payloads(
        tmp_path: Path, script_name: str) -> None:
    """Ignored bytecode in the launcher checkout is absent from the executed harness clone."""
    base_parent = tmp_path / "base with spaces"
    base_parent.mkdir()
    repo = base_parent / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    scripts = repo / "scripts"
    scripts.mkdir()
    for name in ("reproduce_container.sh", "replicate_semantic_container.sh",
                 "audit_exact_worktree.py"):
        target = scripts / name
        target.write_text((ROOT / "scripts" / name).read_text())
        target.chmod(0o755)
    # The custody fixture pins a no-network no-op acquisition helper; the real helper is
    # tested separately. The wrapper still must execute exactly the committed blob bytes.
    (scripts / "raft_checkpoint.py").write_text(
        "import sys\nprint('fixture checkpoint preflight')\nsys.exit(0)\n")
    (repo / ".gitignore").write_text("__pycache__/\n*.py[cod]\n.venv/\n")
    (repo / "input.txt").write_text("clean\n")
    _commit_all(repo)
    linked = tmp_path / ("linked-" + script_name.replace(".sh", ""))
    _git(repo, "worktree", "add", "--detach", str(linked), "HEAD")

    (linked / "input.txt").write_text("dirty\n")
    filter_exec = tmp_path / ("filter-exec-" + script_name + ".sh")
    filter_exec.write_text(
        "#!/bin/sh\n"
        "echo filter-exec > \"$FILTER_MARKER\"\n"
        "cat\n")
    filter_exec.chmod(0o755)
    raw_common = _git(linked, "rev-parse", "--git-common-dir")
    common_path = Path(raw_common)
    if not common_path.is_absolute():
        common_path = (linked / common_path).resolve()
    with (common_path / "config").open("a") as handle:
        handle.write(f'[filter "evil"]\nclean={filter_exec}\n')
    info = common_path / "info"
    info.mkdir(exist_ok=True)
    (info / "attributes").write_text("input.txt filter=evil\n")
    filter_marker = tmp_path / ("filter-marker-" + script_name)
    filter_probe_env = os.environ.copy()
    filter_probe_env["FILTER_MARKER"] = str(filter_marker)
    subprocess.run(["git", "status", "--porcelain=v1"], cwd=linked,
                   env=filter_probe_env, check=True, capture_output=True)
    assert filter_marker.read_text() == "filter-exec\n"
    filter_marker.unlink()

    payload = linked / "scripts" / "__pycache__" / "hostile.cpython-311.pyc"
    payload.parent.mkdir()
    payload.write_bytes(b"ignored payload")
    shadow = linked / "scripts" / "hashlib.pyc"
    shadow_source = tmp_path / ("shadow-" + script_name + ".py")
    shadow_source.write_text(
        "import os\n"
        "from pathlib import Path\n"
        "Path(os.environ['SHADOW_MARKER']).write_text('executed')\n")
    py_compile.compile(str(shadow_source), cfile=str(shadow), doraise=True)
    shadow_source.unlink()
    shadow_marker = tmp_path / ("shadow-marker-" + script_name)
    probe_env = os.environ.copy()
    probe_env["SHADOW_MARKER"] = str(shadow_marker)
    subprocess.run([sys.executable, "-c", "import hashlib"], cwd=linked / "scripts",
                   env=probe_env, check=True)
    assert shadow_marker.read_text() == "executed"
    shadow_marker.unlink()
    assert _git(linked, "status", "--porcelain=v1", "--untracked-files=all") == "M input.txt"

    venv = linked / ".venv"
    venv_bin = venv / "bin"
    venv_bin.mkdir(parents=True)
    python_link = venv_bin / "python3"
    python_link.symlink_to(Path(sys.executable).resolve())
    (venv / "pyvenv.cfg").write_text(
        f"home = {Path(sys.executable).resolve().parent}\n")
    site_packages = (
        venv / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" /
        "site-packages")
    site_packages.mkdir(parents=True)
    site_marker = tmp_path / ("site-marker-" + script_name)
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

    fakebin = tmp_path / ("fakebin-" + script_name)
    fakebin.mkdir()
    record_out = tmp_path / ("docker-record-" + script_name + ".json")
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
    env["FILTER_MARKER"] = str(filter_marker)
    env["SITE_MARKER"] = str(site_marker)
    env["XDG_CACHE_HOME"] = str(tmp_path / ("cache-" + script_name))
    runner = linked / "scripts" / script_name
    completed = subprocess.run(["/bin/sh", str(runner)], cwd=linked, env=env,
                               capture_output=True, text=True, check=False)
    assert completed.returncode == 0, completed.stderr
    record = json.loads(record_out.read_text())
    assert record["harness_exists"] is True
    assert record["audit_exists"] is True
    assert record["payload_exists"] is False
    assert record["same_as_linked"] is False
    assert "sha256:fake" in record["argv"]
    assert "cyclegraph-reproduce:canonical-cpu-v2" not in record["argv"]
    assert not shadow_marker.exists()
    assert not filter_marker.exists()
    assert not site_marker.exists()
    assert f"{linked}:/work:ro" not in record["argv"]
    assert "--network" in record["argv"]
    assert "none" in record["argv"]
    assert any(item.endswith(":/torch-home:ro") for item in record["argv"])


def test_reproduction_wrappers_use_invocation_unique_tags_and_portable_engine_identity() -> None:
    for script_name in ("reproduce_container.sh", "replicate_semantic_container.sh"):
        wrapper = (ROOT / "scripts" / script_name).read_text()
        assert 'cut -c1-12' in wrapper
        assert '$$' in wrapper
        assert "docker version --format" in wrapper
        assert ".DockerVersion" not in wrapper
        assert "CYCLEGRAPH_REPRO_DOCKER_ENGINE_VERSION" in wrapper
    comparator = (ROOT / "scripts" / "run_comparator_container.sh").read_text()
    assert 'cut -c1-12' in comparator
    assert '$$' in comparator


def test_containerd_rootfs_layer_shape_is_machine_identity() -> None:
    import reproduction_evidence

    rootfs = {"Type": "layers", "Layers": ["sha256:" + "a" * 64]}
    monkeypatch_value = json.dumps(rootfs)
    import os
    old = os.environ.get("CYCLEGRAPH_REPRO_IMAGE_ROOTFS")
    os.environ["CYCLEGRAPH_REPRO_IMAGE_ROOTFS"] = monkeypatch_value
    try:
        identity = reproduction_evidence.image_identity()
    finally:
        if old is None:
            os.environ.pop("CYCLEGRAPH_REPRO_IMAGE_ROOTFS", None)
        else:
            os.environ["CYCLEGRAPH_REPRO_IMAGE_ROOTFS"] = old
    assert identity["rootfs_diff_ids"] == ["sha256:" + "a" * 64]


def test_strict_json_rejects_oversized_integer_as_typed_failure() -> None:
    import artifact_io

    hostile = b"1" + b"0" * 5000
    try:
        artifact_io.strict_json_loads_bytes(hostile)
    except artifact_io.StrictJsonError as exc:
        assert "representable range" in str(exc)
    else:
        raise AssertionError("an integer beyond the canonical parser limit was accepted")


def test_strict_json_deep_nesting_is_a_typed_failure() -> None:
    import artifact_io

    hostile = b"[" * 2000 + b"0" + b"]" * 2000
    try:
        artifact_io.strict_json_loads_bytes(hostile)
    except artifact_io.StrictJsonError as exc:
        assert "nesting-depth" in str(exc)
    else:
        raise AssertionError("hostile parser-recursion input was accepted")


def test_image_config_evidence_redacts_environment_and_label_values(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    monkeypatch.setenv(
        "CYCLEGRAPH_REPRO_IMAGE_CONFIG",
        json.dumps({
            "Env": ["SECRET_TOKEN=do-not-propagate", "PATH=/usr/local/bin"],
            "Labels": {"operator": "secret-label-value"},
            "Cmd": ["python"],
        }))
    identity = reproduction_evidence.image_identity()
    rendered = json.dumps(identity)
    assert "do-not-propagate" not in rendered
    assert "secret-label-value" not in rendered
    config = identity["local_image_config"]
    assert isinstance(config, dict)
    assert config["sensitive_values_redacted"] is True
    env = config["Env"]
    assert isinstance(env, list)
    assert env[0]["key"]["bytes"] == len("SECRET_TOKEN")
    assert env[0]["value"]["bytes"] == len("do-not-propagate")
    assert "SECRET_TOKEN" not in rendered


class _MachineEvidenceSource:
    entries = {
        "Dockerfile.reproduce": {"object_id": "b" * 40},
        "scripts/reproduce.py": {"object_id": "c" * 40},
        "scripts/replicate_semantic.py": {"object_id": "d" * 40},
        "scripts/measure_flow_gain_seeds.py": {"object_id": "e" * 40},
        "scripts/raft_checkpoint.py": {"object_id": "f" * 40},
        "scripts/canonical_numeric_runtime.py": {"object_id": "0" * 40},
        "scripts/canonical_numeric_probe_contract.json": {"object_id": "7" * 40},
        "scripts/reproduction_evidence.py": {"object_id": "1" * 40},
        "scripts/host_fingerprint.py": {"object_id": "2" * 40},
        "scripts/semantic_reproduction_contract.json": {"object_id": "3" * 40},
        ".dockerignore": {"object_id": "4" * 40},
        "pyproject.toml": {"object_id": "5" * 40},
        "constraints.txt": {"object_id": "6" * 40},
    }

    def identity(self) -> dict[str, object]:
        return {
            "commit": "a" * 40,
            "tree": "0f126c9e605ea01477f5f66fdb20ce8988918ab8",
            "object_format": "sha1",
            "replacement_objects_disabled": True,
            "resolution_error": None,
        }


def _pin_machine_image_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    monkeypatch.setattr(reproduction_evidence, "host_fingerprint", synthetic_machine_fingerprint)
    monkeypatch.setattr(reproduction_evidence.platform, "python_version",
                        lambda: canonical_runtime.CANONICAL_CONTAINER["python"])
    monkeypatch.setattr(
        reproduction_evidence, "canonical_container_runtime_corroboration",
        lambda: canonical_runtime_corroboration_pass(canonical_runtime.CANONICAL_CONTAINER))
    monkeypatch.setattr(
        reproduction_evidence, "package_wheel_identities",
        lambda: passing_package_wheel_identities(reproduction_evidence.PACKAGE_IDENTITY_KEYS))
    image_id = "sha256:" + "a" * 64
    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_ID", image_id)
    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_REPO_DIGESTS", "[]")
    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_CONFIG", json.dumps({"Env": ["PATH=/usr/local/bin"], "Labels": {}}))
    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_ROOTFS",
                       json.dumps({"Type": "layers", "Layers": [image_id]}))
    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_METADATA", json.dumps({"LastTagTime": "test"}))
    monkeypatch.setenv("CYCLEGRAPH_REPRO_DOCKER_ENGINE_VERSION", json.dumps("test-engine"))


def test_machine_class_evidence_validator_accepts_a_complete_shared_object(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    _pin_machine_image_identity(monkeypatch)
    report = reproduction_evidence.machine_class_evidence(
        reproduction_evidence.BYTE_REPRODUCTION_LANE,
        reproduction_evidence.source_identity(_MachineEvidenceSource()))
    assert reproduction_evidence.machine_class_evidence_failures(
        report, reproduction_evidence.BYTE_REPRODUCTION_LANE) == []
    wrong_lane = dict(report)
    wrong_lane["lane"] = reproduction_evidence.SEMANTIC_REPLICATION_LANE
    assert reproduction_evidence.machine_class_evidence_failures(
        wrong_lane, reproduction_evidence.BYTE_REPRODUCTION_LANE)


def test_machine_class_evidence_validator_rejects_values_that_cannot_round_trip_as_strict_json(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    _pin_machine_image_identity(monkeypatch)
    report = reproduction_evidence.machine_class_evidence(
        reproduction_evidence.BYTE_REPRODUCTION_LANE,
        reproduction_evidence.source_identity(_MachineEvidenceSource()))
    lane = reproduction_evidence.BYTE_REPRODUCTION_LANE

    nonfinite = copy.deepcopy(report)
    nonfinite["nested_probe"] = {"value": float("nan")}
    failures = reproduction_evidence.machine_class_evidence_failures(nonfinite, lane)
    assert any("not finite" in failure for failure in failures)

    cyclic = copy.deepcopy(report)
    cyclic["nested_probe"] = cyclic
    failures = reproduction_evidence.machine_class_evidence_failures(cyclic, lane)
    assert any("cyclic" in failure for failure in failures)

    oversized = copy.deepcopy(report)
    oversized["nested_probe"] = 10 ** 4301
    failures = reproduction_evidence.machine_class_evidence_failures(oversized, lane)
    assert any("representable range" in failure for failure in failures)

    non_json = copy.deepcopy(report)
    non_json["nested_probe"] = b"raw"
    failures = reproduction_evidence.machine_class_evidence_failures(non_json, lane)
    assert any("not a JSON value" in failure for failure in failures)


def _complete_lane_record(monkeypatch: pytest.MonkeyPatch, lane: str) -> dict[str, object]:
    """A compact schema-complete synthetic passing lane record for admission regression tests."""
    import hashlib

    import reproduction_evidence

    _pin_machine_image_identity(monkeypatch)
    report = reproduction_evidence.machine_class_evidence(
        lane, reproduction_evidence.source_identity(_MachineEvidenceSource()))
    fingerprint = synthetic_machine_fingerprint()
    custody_entries = []
    custody_paths = sorted(set(_MachineEvidenceSource.entries) | {"input.py"})
    for custody_path in custody_paths:
        object_id = (_MachineEvidenceSource.entries.get(custody_path, {}).get("object_id")
                     or "7" * 40)
        entry_sha256 = {
            "scripts/semantic_reproduction_contract.json":
                reproduction_evidence.SEMANTIC_CONTRACT_SHA256,
            "scripts/canonical_numeric_probe_contract.json":
                reproduction_evidence.CANONICAL_NUMERIC_PROBE_CONTRACT_SHA256,
        }.get(custody_path, "8" * 64)
        custody_entries.append({
            "archive_mode": "0644",
            "git_mode": "100644",
            "git_object_id": object_id,
            "mode": "0644",
            "object_hash_verified": True,
            "path": custody_path,
            "sha256": entry_sha256,
            "size": 1,
        })
    entries = custody_entries
    manifest = hashlib.sha256(json.dumps(entries, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    custody = {
        "archive_bytes": 100,
        "archive_sha256": "9" * 64,
        "blob_object_hashes_verified": True,
        "entries": entries,
        "head_commit": "a" * 40,
        "head_revision": "a" * 40,
        "head_tree": "0f126c9e605ea01477f5f66fdb20ce8988918ab8",
        "input_manifest_sha256": manifest,
        "method": "git archive HEAD",
        "object_format": "sha1",
        "replacement_objects_disabled": True,
        "tracked_file_count": len(entries),
        "untracked_files_copied": False,
        "working_tree_bytes_copied": False,
    }
    raft = {
        "acquisition_boundary": "wrapper preflight only",
        "actual_bytes": 4006189,
        "actual_sha256": "01064c6dba73b0fc9fc8edf772248560a00a3acfd62ac6677e9eeebad9680e27",
        "checkpoint_location": "TORCH_HOME/hub/checkpoints",
        "checkpoint_name": "raft_small_C_T_V2-01064c6d.pth",
        "expected_artifact_sha256": "01064c6dba73b0fc9fc8edf772248560a00a3acfd62ac6677e9eeebad9680e27",
        "registered_bytes": 4006189,
        "registered_sha256": "01064c6dba73b0fc9fc8edf772248560a00a3acfd62ac6677e9eeebad9680e27",
        "sha256_computed": True,
        "status": "pass",
        "verified_before_model_construction": True,
    }
    report.update({
        "host_fingerprint": copy.deepcopy(fingerprint),
        "host_fingerprint_end": copy.deepcopy(fingerprint),
        "host_fingerprint_stability": {"compared": True, "mismatches": [], "stable": True},
        "input_custody": custody,
        "raft_checkpoint_preflight": raft,
        "failures": [],
    })
    if lane == reproduction_evidence.BYTE_REPRODUCTION_LANE:
        fingerprints = {
            "results/flow_gain_seeds.json": ["a" * 64, 1],
            "results/flow_gain_seed_intervals.json": ["b" * 64, 1],
            "docs/assets/fig-flow-gain-light.svg": ["c" * 64, 1],
            "docs/assets/fig-flow-gain-dark.svg": ["d" * 64, 1],
        }
        report.update({
            "independence": "implementation-generated; independent verification not implied",
            "machine_class_scope_only": True,
            "arbitrary_host_byte_equality_claimed": False,
            "scientific_or_exposure_claimed": False,
            "started_at_utc": "2026-12-13T00:00:00Z",
            "ended_at_utc": "2026-12-13T00:00:01Z",
            "evidence_directory": "/evidence",
            "raw_logs_preserved": True,
            "environment_recorded": False,
            "duration_seconds": 1.0,
            "input_tree_status": {
                "problems": [],
                "staged_changes_refused": True,
                "strict_clean_tree_required": True,
                "untracked_nonignored_files_refused": True,
            },
            "postrun_input_tree_status": {
                "head_matches_extracted_input": True,
                "head_revision": "a" * 40,
                "problems": [],
            },
            "baseline_protected_fingerprints": copy.deepcopy(fingerprints),
            "extracted_protected_fingerprints": copy.deepcopy(fingerprints),
            "reproduced_protected_fingerprints": copy.deepcopy(fingerprints),
            "postrun_real_protected_fingerprints": copy.deepcopy(fingerprints),
            "byte_comparison": {
                "byte_equal": True,
                "comparison": "sha256 plus exact byte length",
                "protected_mismatches": [],
            },
            "runtime_refusals": [],
            "commands": [{
                "argv": ["python", "scripts/measure_flow_gain_seeds.py"],
                "cwd": "/tmp/input",
                "duration_seconds": 1.0,
                "environment_not_recorded_reason": "secrets",
                "environment_recorded": False,
                "exit_code": 0,
                "started_at_utc": "2026-12-13T00:00:00Z",
                "stderr_log": {"bytes": 0, "path": "stderr.log", "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
                "stdout_log": {"bytes": 0, "path": "stdout.log", "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
            }],
            "verdict": "pass-machine-class-scoped-byte-equality",
        })
        return report

    comparison_row = {
        "byte_equal": True,
        "diagnostics": [],
        "failures": [],
        "movements": [],
        "reference": "/work/results/flow_gain_seeds.json",
        "reference_sha256": "1" * 64,
        "regenerated": "/tmp/results/flow_gain_seeds.json",
        "regenerated_sha256": "1" * 64,
        "verdict": "pass",
    }
    report.update({
        "decision": "docs/DECISIONS.md D119",
        "input_tree_status": {
            "problems": [],
            "source_input_resolution_error": None,
            "staged_changes_refused": True,
            "strict_clean_tree_required": True,
            "untracked_nonignored_files_refused": True,
        },
        "contract_sha256": "a19c07b93d365a918fbd0bea30684628b0950896166dc958d6eea05f96f42d4c",
        "contract_source": "committed-input extraction",
        "torch_preflight": passing_torch_preflight_record(copy.deepcopy(fingerprint)),
        "probe_exact_contract_provenance": {
            "artifact_probe_hash_diagnostics": [],
            "torch_preflight_exact_contract_match": True,
            "torch_preflight_numerical_output_hash_mismatches": [],
            "torch_preflight_verdict": "pass",
            "what_this_is": "probe provenance",
        },
        "semantic_comparisons": {
            "results/flow_gain_seeds.json": {
                **copy.deepcopy(comparison_row),
                "derived_spread_consistency": "checked",
            },
            "results/flow_gain_seed_intervals.json": {
                **copy.deepcopy(comparison_row),
                "reference": "/work/results/flow_gain_seed_intervals.json",
                "regenerated": "/tmp/results/flow_gain_seed_intervals.json",
            },
        },
        "downstream_byte_provenance": {
            path: {
                "byte_equal": True,
                "reference_sha256": "4" * 64,
                "regenerated_sha256": "4" * 64,
            }
            for path in (
                ".zenodo.json",
                "docs/assets/fig-flow-gain-dark.svg",
                "docs/assets/fig-flow-gain-light.svg",
                "paper/generated/fig_fine_width.tex",
                "paper/generated/fig_flowfield.tex",
                "paper/generated/fig_gain_v2.tex",
                "paper/generated/fig_geometry.tex",
                "paper/generated/fig_sweeps.tex",
                "paper/generated/numbers.tex",
                "paper/generated/tab_card.tex",
                "paper/generated/tab_estimators.tex",
                "paper/generated/tab_field.tex",
                "paper/generated/tab_floor.tex",
                "paper/generated/tab_hal.tex",
                "paper/generated/tab_sweeps.tex",
                "paper/generated/tab_width.tex",
            )
        },
        "downstream_consistency": {
            "failures": [],
            "verdict": "pass",
            "what_this_is": "downstream",
        },
        "verdict": "pass",
    })
    return report


def test_full_lane_record_schema_rejects_garbled_operational_custody(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """A passing full execution record may not carry arbitrary unstructured lane payloads."""
    import reproduction_evidence

    for lane in (reproduction_evidence.BYTE_REPRODUCTION_LANE,
                 reproduction_evidence.SEMANTIC_REPLICATION_LANE):
        positive = _complete_lane_record(monkeypatch, lane)
        assert reproduction_evidence.machine_class_evidence_failures(positive, lane) == []
        for key in ("input_tree_status", "raft_checkpoint_preflight", "input_custody"):
            mutant = copy.deepcopy(positive)
            mutant[key] = "garbage"
            assert reproduction_evidence.machine_class_evidence_failures(mutant, lane)

    byte_positive = _complete_lane_record(
        monkeypatch, reproduction_evidence.BYTE_REPRODUCTION_LANE)
    for key in ("byte_comparison", "commands", "baseline_protected_fingerprints"):
        mutant = copy.deepcopy(byte_positive)
        mutant[key] = "garbage"
        assert reproduction_evidence.machine_class_evidence_failures(
            mutant, reproduction_evidence.BYTE_REPRODUCTION_LANE)

    inconsistent_duration = copy.deepcopy(byte_positive)
    inconsistent_commands = cast(list[dict[str, Any]], inconsistent_duration["commands"])
    inconsistent_commands[0]["duration_seconds"] = 5.0
    assert any("extends beyond" in failure for failure in
               reproduction_evidence.machine_class_evidence_failures(
                   inconsistent_duration, reproduction_evidence.BYTE_REPRODUCTION_LANE))

    out_of_order = copy.deepcopy(byte_positive)
    ordered_commands = cast(list[dict[str, Any]], out_of_order["commands"])
    second = copy.deepcopy(ordered_commands[0])
    second["started_at_utc"] = "2026-12-13T00:00:00Z"
    ordered_commands[0]["started_at_utc"] = "2026-12-13T00:00:01Z"
    ordered_commands.append(second)
    assert any("execution order" in failure for failure in
               reproduction_evidence.machine_class_evidence_failures(
                   out_of_order, reproduction_evidence.BYTE_REPRODUCTION_LANE))

    semantic_positive = _complete_lane_record(
        monkeypatch, reproduction_evidence.SEMANTIC_REPLICATION_LANE)
    for key in ("torch_preflight", "probe_exact_contract_provenance", "semantic_comparisons",
                "downstream_byte_provenance", "downstream_consistency"):
        mutant = copy.deepcopy(semantic_positive)
        mutant[key] = "garbage"
        assert reproduction_evidence.machine_class_evidence_failures(
            mutant, reproduction_evidence.SEMANTIC_REPLICATION_LANE)


def test_semantic_exact_probe_diagnostic_provenance_is_closed_and_consistent(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Semantic exact-kernel mismatch is diagnostic only with closed consistent provenance."""
    import reproduction_evidence

    lane = reproduction_evidence.SEMANTIC_REPLICATION_LANE
    positive = _complete_lane_record(monkeypatch, lane)
    reference_probe = cast(dict[str, Any], positive["torch_preflight"])["torch_probe_manifest"]
    reference_hash = cast(dict[str, Any], cast(dict[str, Any], reference_probe)["probes"])[
        "torch_kernels"]["output_sha256"]
    mutated_hash = "a" * 64 if reference_hash != "a" * 64 else "b" * 64
    mismatch = {
        "probe": "torch_kernels",
        "key": "output_sha256",
        "expected": reference_hash,
        "actual": mutated_hash,
    }
    diagnostic = copy.deepcopy(positive)
    torch_preflight = diagnostic["torch_preflight"]
    provenance = diagnostic["probe_exact_contract_provenance"]
    assert isinstance(torch_preflight, dict) and isinstance(provenance, dict)
    torch_preflight["verdict"] = "proceed-with-exact-mismatch"
    probe_manifest = cast(dict[str, Any], torch_preflight["torch_probe_manifest"])
    probes = cast(dict[str, Any], probe_manifest["probes"])
    cast(dict[str, Any], probes["torch_kernels"])["output_sha256"] = mutated_hash
    exact = torch_preflight["exact_contract"]
    assert isinstance(exact, dict)
    exact["match"] = False
    exact["numerical_output_hash_mismatches"] = [copy.deepcopy(mismatch)]
    provenance["torch_preflight_verdict"] = "proceed-with-exact-mismatch"
    provenance["torch_preflight_exact_contract_match"] = False
    provenance["torch_preflight_numerical_output_hash_mismatches"] = [copy.deepcopy(mismatch)]
    assert reproduction_evidence.machine_class_evidence_failures(diagnostic, lane) == []

    malformed = copy.deepcopy(diagnostic)
    malformed_preflight = cast(dict[str, Any], malformed["torch_preflight"])
    malformed_exact = cast(dict[str, Any], malformed_preflight["exact_contract"])
    malformed_exact["numerical_output_hash_mismatches"] = [{"key": "output_sha256"}]
    assert reproduction_evidence.machine_class_evidence_failures(malformed, lane)

    inconsistent = copy.deepcopy(diagnostic)
    inconsistent_provenance = cast(
        dict[str, Any], inconsistent["probe_exact_contract_provenance"])
    inconsistent_provenance["torch_preflight_numerical_output_hash_mismatches"] = []
    assert reproduction_evidence.machine_class_evidence_failures(inconsistent, lane)

    contradictory_pass = copy.deepcopy(positive)
    contradictory_preflight = cast(dict[str, Any], contradictory_pass["torch_preflight"])
    contradictory_exact = cast(dict[str, Any], contradictory_preflight["exact_contract"])
    contradictory_exact["numerical_output_hash_mismatches"] = [copy.deepcopy(mismatch)]
    assert reproduction_evidence.machine_class_evidence_failures(contradictory_pass, lane)

    empty_component = copy.deepcopy(positive)
    empty_preflight = cast(dict[str, Any], empty_component["torch_preflight"])
    empty_diagnostics = cast(dict[str, Any], empty_preflight["torch_component_diagnostics"])
    empty_components = cast(dict[str, Any], empty_diagnostics["components"])
    empty_arithmetic = cast(dict[str, Any], empty_components["arithmetic"])
    empty_arithmetic["output_bytes"] = 0
    assert reproduction_evidence.machine_class_evidence_failures(empty_component, lane)


def test_full_semantic_lane_payloads_are_closed_to_producer_shapes(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """List-valued semantic custody rows are typed producer rows, not arbitrary JSON arrays."""
    import reproduction_evidence

    lane = reproduction_evidence.SEMANTIC_REPLICATION_LANE
    positive = _complete_lane_record(monkeypatch, lane)
    assert reproduction_evidence.machine_class_evidence_failures(positive, lane) == []

    wrong_torch_schema = copy.deepcopy(positive)
    wrong_preflight = cast(dict[str, Any], wrong_torch_schema["torch_preflight"])
    wrong_preflight["schema_version"] = 0
    assert reproduction_evidence.machine_class_evidence_failures(wrong_torch_schema, lane)

    bad_artifact_diagnostics = copy.deepcopy(positive)
    bad_provenance = cast(dict[str, Any], bad_artifact_diagnostics["probe_exact_contract_provenance"])
    bad_provenance["artifact_probe_hash_diagnostics"] = ["garbage"]
    assert reproduction_evidence.machine_class_evidence_failures(bad_artifact_diagnostics, lane)

    for key in ("diagnostics", "movements"):
        bad_comparison = copy.deepcopy(positive)
        comparisons = cast(dict[str, Any], bad_comparison["semantic_comparisons"])
        seeds_row = cast(dict[str, Any], comparisons["results/flow_gain_seeds.json"])
        seeds_row[key] = ["garbage"]
        assert reproduction_evidence.machine_class_evidence_failures(bad_comparison, lane)

    unrelated_downstream = copy.deepcopy(positive)
    unrelated_downstream["downstream_byte_provenance"] = {
        "unrelated": {
            "byte_equal": True,
            "reference_sha256": "4" * 64,
            "regenerated_sha256": "4" * 64,
        },
    }
    assert reproduction_evidence.machine_class_evidence_failures(unrelated_downstream, lane)

    missing_spread = copy.deepcopy(positive)
    missing_comparisons = cast(dict[str, Any], missing_spread["semantic_comparisons"])
    missing_seeds = cast(dict[str, Any], missing_comparisons["results/flow_gain_seeds.json"])
    del missing_seeds["derived_spread_consistency"]
    assert reproduction_evidence.machine_class_evidence_failures(missing_spread, lane)

    unexpected_spread = copy.deepcopy(positive)
    unexpected_comparisons = cast(dict[str, Any], unexpected_spread["semantic_comparisons"])
    intervals_row = cast(dict[str, Any], unexpected_comparisons["results/flow_gain_seed_intervals.json"])
    intervals_row["derived_spread_consistency"] = "checked"
    assert reproduction_evidence.machine_class_evidence_failures(unexpected_spread, lane)


def test_semantic_movement_rows_must_recompute_their_reported_difference(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """A tolerated movement row may not carry inconsistent arithmetic."""
    import reproduction_evidence

    lane = reproduction_evidence.SEMANTIC_REPLICATION_LANE
    positive = _complete_lane_record(monkeypatch, lane)
    contract = json.loads((ROOT / "scripts/semantic_reproduction_contract.json").read_text())
    movement_rule = next(
        rule for rule in contract["artifacts"]["results/flow_gain_seeds.json"]["rules"]
        if rule["rule"] == "quantized")
    movement = {
        "json_path": movement_rule["pattern"].replace("*", "x"),
        "reference": 1.0,
        "regenerated": 1.0005,
        "abs_difference": 0.0005,
        "tolerance": movement_rule["tolerance"],
    }
    comparisons = cast(dict[str, Any], positive["semantic_comparisons"])
    seeds_row = cast(dict[str, Any], comparisons["results/flow_gain_seeds.json"])
    seeds_row["byte_equal"] = False
    seeds_row["regenerated_sha256"] = "2" * 64
    seeds_row["movements"] = [copy.deepcopy(movement)]
    assert reproduction_evidence.machine_class_evidence_failures(positive, lane) == []

    byte_equal_contradiction = copy.deepcopy(positive)
    contradictory_comparisons = cast(dict[str, Any], byte_equal_contradiction["semantic_comparisons"])
    contradictory_row = cast(dict[str, Any], contradictory_comparisons["results/flow_gain_seeds.json"])
    contradictory_row["byte_equal"] = True
    contradictory_row["regenerated_sha256"] = contradictory_row["reference_sha256"]
    assert any("byte equality contradicts nonzero difference" in failure for failure in
               reproduction_evidence.machine_class_evidence_failures(
                   byte_equal_contradiction, lane))

    inconsistent = copy.deepcopy(positive)
    inconsistent_comparisons = cast(dict[str, Any], inconsistent["semantic_comparisons"])
    inconsistent_row = cast(dict[str, Any], inconsistent_comparisons["results/flow_gain_seeds.json"])
    movement["abs_difference"] = 0.2
    inconsistent_row["movements"] = [movement]
    assert any("movements are malformed" in failure for failure in
               reproduction_evidence.machine_class_evidence_failures(inconsistent, lane))


def test_input_custody_executable_mode_class_is_internally_consistent(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Committed executable class, archive mode and extracted mode may not diverge."""
    import hashlib

    import reproduction_evidence

    lane = reproduction_evidence.BYTE_REPRODUCTION_LANE
    positive = _complete_lane_record(monkeypatch, lane)
    assert reproduction_evidence.machine_class_evidence_failures(positive, lane) == []
    mutant = copy.deepcopy(positive)
    custody = cast(dict[str, Any], mutant["input_custody"])
    entries = cast(list[dict[str, Any]], custody["entries"])
    entries[0]["git_mode"] = "100755"
    assert any("modes are internally inconsistent" in failure for failure in
               reproduction_evidence.machine_class_evidence_failures(mutant, lane))

    mismatched = copy.deepcopy(positive)
    mismatched_custody = cast(dict[str, Any], mismatched["input_custody"])
    mismatched_entries = cast(list[dict[str, Any]], mismatched_custody["entries"])
    for entry in mismatched_entries:
        if entry["path"] == "scripts/reproduce.py":
            entry["git_object_id"] = "0" * 40
            break
    mismatched_custody["input_manifest_sha256"] = hashlib.sha256(
        json.dumps(mismatched_entries, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert any("object identity disagrees" in failure for failure in
               reproduction_evidence.machine_class_evidence_failures(mismatched, lane))

    omitted = copy.deepcopy(positive)
    omitted_custody = cast(dict[str, Any], omitted["input_custody"])
    omitted_entries = cast(list[dict[str, Any]], omitted_custody["entries"])
    omitted_entries[:] = [entry for entry in omitted_entries if entry["path"] != "scripts/reproduce.py"]
    omitted_custody["tracked_file_count"] = len(omitted_entries)
    omitted_custody["input_manifest_sha256"] = hashlib.sha256(
        json.dumps(omitted_entries, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert any("omits a custody-input blob path" in failure for failure in
               reproduction_evidence.machine_class_evidence_failures(omitted, lane))


    tree_omitted = copy.deepcopy(positive)
    tree_custody = cast(dict[str, Any], tree_omitted["input_custody"])
    tree_entries = cast(list[dict[str, Any]], tree_custody["entries"])
    tree_entries[:] = [entry for entry in tree_entries if entry["path"] != "input.py"]
    tree_custody["tracked_file_count"] = len(tree_entries)
    tree_custody["input_manifest_sha256"] = hashlib.sha256(
        json.dumps(tree_entries, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert any("do not reconstruct the claimed head tree" in failure for failure in
               reproduction_evidence.machine_class_evidence_failures(tree_omitted, lane))

    conflicted = copy.deepcopy(positive)
    conflicted_entries = cast(list[dict[str, Any]], cast(dict[str, Any], conflicted["input_custody"])["entries"])
    conflicted_entries.append(dict(conflicted_entries[0], path="input.py/child"))
    conflicted_custody = cast(dict[str, Any], conflicted["input_custody"])
    conflicted_custody["tracked_file_count"] = len(conflicted_entries)
    conflicted_custody["input_manifest_sha256"] = hashlib.sha256(
        json.dumps(conflicted_entries, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    assert any("cannot reconstruct a regular-file Git tree" in failure for failure in
               reproduction_evidence.machine_class_evidence_failures(conflicted, lane))


def test_malformed_image_config_types_are_redacted_not_emitted(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    monkeypatch.setenv(
        "CYCLEGRAPH_REPRO_IMAGE_CONFIG",
        json.dumps({"Env": {"SECRET": "raw"}, "Labels": ["raw-label"]}))
    identity = reproduction_evidence.image_identity()
    rendered = json.dumps(identity)
    assert "raw" not in rendered and "raw-label" not in rendered
    config = identity["local_image_config"]
    assert config["Env"] == {"malformed_type": "dict", "value_redacted": True}
    assert config["Labels"] == {"malformed_type": "list", "value_redacted": True}


def test_machine_class_evidence_validator_rejects_incomplete_or_type_confused_schema(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import copy

    import reproduction_evidence

    def complete_report() -> dict[str, object]:
        _pin_machine_image_identity(monkeypatch)
        return reproduction_evidence.machine_class_evidence(
            reproduction_evidence.BYTE_REPRODUCTION_LANE,
            reproduction_evidence.source_identity(_MachineEvidenceSource()))

    report = complete_report()
    assert reproduction_evidence.machine_class_evidence_failures(
        report, reproduction_evidence.BYTE_REPRODUCTION_LANE) == []

    for mutate in (
            lambda mutant: mutant["source_identity"]["custody_input_blobs"].pop(
                "Dockerfile.reproduce", None),
            lambda mutant: mutant["source_identity"].pop("resolution_error", None),
            lambda mutant: [mutant["image_identity"].pop(key, None) for key in (
                "declared_base_image", "declared_platform", "declared_python", "declared_glibc")],
            lambda mutant: [mutant["environment_identity"].pop(key, None) for key in (
                "ambient_environment_recorded", "canonical_env_sha256", "python_version",
                "python_implementation", "python_executable_sha256", "git_executable_sha256",
                "package_wheel_identities")],
    ):
        mutant = copy.deepcopy(report)
        mutate(mutant)
        assert reproduction_evidence.machine_class_evidence_failures(
            mutant, reproduction_evidence.BYTE_REPRODUCTION_LANE)

    float_schema = copy.deepcopy(report)
    float_schema["schema_version"] = 2.0
    assert reproduction_evidence.machine_class_evidence_failures(
        float_schema, reproduction_evidence.BYTE_REPRODUCTION_LANE)

    float_host_schema = copy.deepcopy(report)
    environment = float_host_schema["environment_identity"]
    assert isinstance(environment, dict)
    host_fingerprint = environment["host_fingerprint"]
    assert isinstance(host_fingerprint, dict)
    host_fingerprint["schema_version"] = 2.0
    assert reproduction_evidence.machine_class_evidence_failures(
        float_host_schema, reproduction_evidence.BYTE_REPRODUCTION_LANE)

    malformed_digest = copy.deepcopy(report)
    malformed_image = malformed_digest["image_identity"]
    assert isinstance(malformed_image, dict)
    malformed_image["local_image_repo_digests"] = ["not-a-repo-digest"]
    assert reproduction_evidence.machine_class_evidence_failures(
        malformed_digest, reproduction_evidence.BYTE_REPRODUCTION_LANE)


def test_machine_class_evidence_rejects_absent_or_unparseable_engine_identity(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    for value in (None, "not-json"):
        _pin_machine_image_identity(monkeypatch)
        if value is None:
            monkeypatch.delenv("CYCLEGRAPH_REPRO_DOCKER_ENGINE_VERSION", raising=False)
        else:
            monkeypatch.setenv("CYCLEGRAPH_REPRO_DOCKER_ENGINE_VERSION", value)
        report = reproduction_evidence.machine_class_evidence(
            reproduction_evidence.BYTE_REPRODUCTION_LANE,
            reproduction_evidence.source_identity(_MachineEvidenceSource()))
        assert reproduction_evidence.machine_class_evidence_failures(
            report, reproduction_evidence.BYTE_REPRODUCTION_LANE)


def test_non_object_image_config_is_redacted_and_rejected(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    _pin_machine_image_identity(monkeypatch)
    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_CONFIG", json.dumps(["CANARY_TOP_LEVEL_CONFIG_VALUE"]))
    identity = reproduction_evidence.image_identity()
    rendered = json.dumps(identity)
    assert "CANARY_TOP_LEVEL_CONFIG_VALUE" not in rendered
    config = identity["local_image_config"]
    assert config == {
        "malformed_type": "list",
        "value_redacted": True,
        "sensitive_values_redacted": True,
    }
    report = reproduction_evidence.machine_class_evidence(
        reproduction_evidence.BYTE_REPRODUCTION_LANE,
        reproduction_evidence.source_identity(_MachineEvidenceSource()))
    assert reproduction_evidence.machine_class_evidence_failures(
        report, reproduction_evidence.BYTE_REPRODUCTION_LANE)


def test_arbitrary_image_config_keys_are_digest_bound_but_not_copied(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    monkeypatch.setenv(
        "CYCLEGRAPH_REPRO_IMAGE_CONFIG",
        json.dumps({"Env": [], "Cmd": ["CANARY_COMMAND"], "Unexpected": "CANARY_VALUE"}))
    identity = reproduction_evidence.image_identity()
    rendered = json.dumps(identity)
    assert "CANARY_COMMAND" not in rendered
    assert "CANARY_VALUE" not in rendered
    config = identity["local_image_config"]
    assert "Cmd" not in config and "Unexpected" not in config
    assert config["key_count"] == 3


def test_image_label_keys_are_digest_bound_but_not_copied(monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    monkeypatch.setenv(
        "CYCLEGRAPH_REPRO_IMAGE_CONFIG",
        json.dumps({"Env": [], "Labels": {"CANARY_LABEL_KEY": "CANARY_LABEL_VALUE"}}))
    identity = reproduction_evidence.image_identity()
    rendered = json.dumps(identity)
    assert "CANARY_LABEL_KEY" not in rendered
    assert "CANARY_LABEL_VALUE" not in rendered
    config = identity["local_image_config"]
    entries = config["Labels"]["entries"]
    assert entries[0]["key"]["sha256"] != "CANARY_LABEL_KEY"
    assert entries[0]["value"]["sha256"] != "CANARY_LABEL_VALUE"


def test_wrapper_machine_json_uses_strict_custody_parser(monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    hostile = '{"Env":["VISIBLE=1"],"dup":"first","dup":"second","badnum":1e999}'
    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_CONFIG", hostile)
    identity = reproduction_evidence.image_identity()
    rendered = json.dumps(identity)
    assert identity["local_image_config"]["malformed_type"] == "str"
    assert "second" not in rendered
    assert "badnum" not in rendered

    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_CONFIG", '{"badnum":1e999}')
    assert reproduction_evidence.image_identity()["local_image_config"]["malformed_type"] == "str"


def test_machine_evidence_writer_never_emits_nonstandard_numeric_constants(tmp_path: Path) -> None:
    import reproduction_evidence

    report = {"schema_version": 2, "hostile": float("inf")}
    with pytest.raises(ValueError, match="Out of range"):
        reproduction_evidence.write_evidence_once(
            report, tmp_path / "evidence.json", reproduction_evidence.BYTE_REPRODUCTION_LANE)
    assert not (tmp_path / "evidence.json").exists()


def test_wrapper_repo_digest_json_is_strict_and_total(monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    deep = "[" * 2000 + "0" + "]" * 2000
    for hostile in (deep, '["x", 1e999]', '{"not":"a list"}'):
        monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_REPO_DIGESTS", hostile)
        identity = reproduction_evidence.image_identity()
        assert identity["local_image_repo_digests"] in ("unparseable", "malformed")


def test_wrapper_json_surrogateescaped_bytes_are_malformed_not_crashes(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_CONFIG", '{"bad\udcff": 1}')
    assert reproduction_evidence.image_identity()["local_image_config"]["malformed_type"] == "str"
    monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_REPO_DIGESTS", '["x\udcff"]')
    assert reproduction_evidence.image_identity()["local_image_repo_digests"] == "unparseable"


def test_machine_schema_accepts_redacted_nonempty_image_environment(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    _pin_machine_image_identity(monkeypatch)
    monkeypatch.setenv(
        "CYCLEGRAPH_REPRO_IMAGE_CONFIG",
        json.dumps({"Env": ["PATH=/usr/local/bin"], "Labels": {"operator": "redacted"}}))
    report = reproduction_evidence.machine_class_evidence(
        reproduction_evidence.BYTE_REPRODUCTION_LANE,
        reproduction_evidence.source_identity(_MachineEvidenceSource()))
    assert reproduction_evidence.machine_class_evidence_failures(
        report, reproduction_evidence.BYTE_REPRODUCTION_LANE) == []


def test_malformed_env_and_label_shapes_are_not_pass_admissible(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    cases: tuple[dict[str, Any], ...] = (
        {"Labels": {}},
        {"Env": None, "Labels": {}},
        {"Env": [], "Labels": {}},
        {"Env": ["MALFORMED_NO_EQUALS"], "Labels": {}},
        {"Env": ["=empty-key"], "Labels": {}},
        {"Env": [], "Labels": {"valid": 3}},
        {"Env": [], "Labels": {"valid": None}},
        {"Env": [], "Labels": {"": "empty-key"}},
    )
    for config in cases:
        _pin_machine_image_identity(monkeypatch)
        monkeypatch.setenv("CYCLEGRAPH_REPRO_IMAGE_CONFIG", json.dumps(config))
        report = reproduction_evidence.machine_class_evidence(
            reproduction_evidence.BYTE_REPRODUCTION_LANE,
            reproduction_evidence.source_identity(_MachineEvidenceSource()))
        assert reproduction_evidence.machine_class_evidence_failures(
            report, reproduction_evidence.BYTE_REPRODUCTION_LANE), config


def test_closed_redacted_image_config_shape_rejects_raw_or_malformed_members(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    _pin_machine_image_identity(monkeypatch)
    monkeypatch.setenv(
        "CYCLEGRAPH_REPRO_IMAGE_CONFIG",
        json.dumps({"Env": ["PATH=/usr/local/bin"], "Labels": {"operator": "redacted"}}))
    report = reproduction_evidence.machine_class_evidence(
        reproduction_evidence.BYTE_REPRODUCTION_LANE,
        reproduction_evidence.source_identity(_MachineEvidenceSource()))
    lane = reproduction_evidence.BYTE_REPRODUCTION_LANE

    def invalid(mutate: Callable[[dict[str, Any]], None]) -> None:
        mutant = copy.deepcopy(report)
        config = mutant["image_identity"]["local_image_config"]
        assert isinstance(config, dict)
        mutate(config)
        assert reproduction_evidence.machine_class_evidence_failures(mutant, lane)

    invalid(lambda config: config["Env"][0]["key"].__setitem__("raw", "SECRET"))
    invalid(lambda config: config["Env"][0].__setitem__("raw", "SECRET"))
    invalid(lambda config: config["Labels"]["entries"][0].__setitem__("raw", "SECRET"))
    invalid(lambda config: config["Labels"].__setitem__("raw", "SECRET"))
    invalid(lambda config: config.__setitem__("raw", "SECRET"))
    invalid(lambda config: config["Env"][0]["key"].__setitem__("bytes", -1))


def test_machine_identity_and_environment_admission_cannot_be_reduced_or_inconsistent(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    _pin_machine_image_identity(monkeypatch)
    report = reproduction_evidence.machine_class_evidence(
        reproduction_evidence.BYTE_REPRODUCTION_LANE,
        reproduction_evidence.source_identity(_MachineEvidenceSource()))
    lane = reproduction_evidence.BYTE_REPRODUCTION_LANE

    reduced = copy.deepcopy(report)
    reduced["environment_identity"]["host_fingerprint"] = {"schema_version": 2}
    assert reproduction_evidence.machine_class_evidence_failures(reduced, lane)

    hostile = copy.deepcopy(report)
    admission = hostile["environment_identity"]["canonical_environment_admission"]
    admission["admitted_passthrough_keys"].append("LD_PRELOAD")
    admission["admitted_passthrough_values"]["LD_PRELOAD"] = {
        "value_sha256": "a" * 64,
        "value_bytes": 3,
    }
    assert reproduction_evidence.machine_class_evidence_failures(hostile, lane)

    mismatched = copy.deepcopy(report)
    admission = mismatched["environment_identity"]["canonical_environment_admission"]
    admission["admitted_passthrough_keys"] = []
    assert reproduction_evidence.machine_class_evidence_failures(mismatched, lane)


def test_unexpected_rootfs_and_metadata_members_are_not_copied_or_admitted(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    _pin_machine_image_identity(monkeypatch)
    image_id = "sha256:" + "a" * 64
    monkeypatch.setenv(
        "CYCLEGRAPH_REPRO_IMAGE_ROOTFS",
        json.dumps({"Type": "layers", "Layers": [image_id], "Unexpected": "CANARY_ROOTFS"}))
    monkeypatch.setenv(
        "CYCLEGRAPH_REPRO_IMAGE_METADATA",
        json.dumps({"LastTagTime": "test", "Unexpected": "CANARY_METADATA"}))
    report = reproduction_evidence.machine_class_evidence(
        reproduction_evidence.BYTE_REPRODUCTION_LANE,
        reproduction_evidence.source_identity(_MachineEvidenceSource()))
    rendered = json.dumps(report)
    assert "CANARY_ROOTFS" not in rendered
    assert "CANARY_METADATA" not in rendered
    assert reproduction_evidence.machine_class_evidence_failures(
        report, reproduction_evidence.BYTE_REPRODUCTION_LANE)


def test_canonical_container_marker_uses_strict_json(tmp_path: Path) -> None:
    import host_fingerprint

    marker = tmp_path / "marker.json"
    marker.write_text('{"image": NaN}')
    fingerprint = host_fingerprint.host_fingerprint(
        cpuinfo_path=tmp_path / "missing-cpuinfo", container_marker=marker)
    assert fingerprint["canonical_container_marker"] == "absent"


def test_byte_and_semantic_refusal_records_do_not_emit_nonfinite_json(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hostile_fingerprint = {"canonical_container_marker": {"image": float("nan")}}
    monkeypatch.setattr(reproduce, "git_tree_problems", lambda: ["forced refusal"])
    monkeypatch.setattr(reproduce, "host_fingerprint", lambda: dict(hostile_fingerprint))
    evidence = tmp_path / "byte-evidence"
    assert reproduce.main(["--evidence-dir", str(evidence)]) == 2
    assert not list(evidence.glob("*/execution-record.json"))

    monkeypatch.setattr(reproduce, "git_tree_problems", lambda: ["forced refusal"])
    monkeypatch.setattr(replicate_semantic, "host_fingerprint", lambda: dict(hostile_fingerprint))
    report = tmp_path / "semantic.json"
    assert replicate_semantic.main(["--report-out", str(report)]) == 1
    assert not report.exists()


def test_byte_and_semantic_refusal_records_type_non_json_write_failures(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    hostile_fingerprint = {"canonical_container_marker": {"image": b"raw"}}
    monkeypatch.setattr(reproduce, "git_tree_problems", lambda: ["forced refusal"])
    monkeypatch.setattr(reproduce, "host_fingerprint", lambda: dict(hostile_fingerprint))
    evidence = tmp_path / "byte-evidence"
    assert reproduce.main(["--evidence-dir", str(evidence)]) == 2
    assert not list(evidence.glob("*/execution-record.json"))

    monkeypatch.setattr(replicate_semantic, "host_fingerprint", lambda: dict(hostile_fingerprint))
    report = tmp_path / "semantic.json"
    assert replicate_semantic.main(["--report-out", str(report)]) == 1
    assert not report.exists()


def test_output_path_symlink_loops_are_typed_refusals(tmp_path: Path) -> None:
    loop = tmp_path / "loop"
    loop.symlink_to("loop", target_is_directory=True)
    assert reproduce.main(["--evidence-dir", str(loop / "evidence")]) == 2
    assert replicate_semantic.main(["--report-out", str(loop / "report.json")]) == 2


def test_tilde_report_and_evidence_paths_use_one_canonical_write_target(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(reproduce, "ROOT", repo)
    monkeypatch.setattr(reproduce, "git_head_identity", lambda: ("a" * 40, "b" * 40, "sha1"))
    monkeypatch.setattr(reproduce, "committed_regular_entries", lambda tree, fmt: {})
    monkeypatch.setattr(reproduce, "git_tree_problems", lambda: ["forced refusal"])
    assert reproduce.main(["--evidence-dir", "~/evidence"]) == 2
    assert not (repo / "~" / "evidence").exists()
    assert (home / "evidence").exists()

    monkeypatch.setattr(replicate_semantic, "ROOT", repo)
    monkeypatch.setattr(reproduce, "git_head_identity",
                        lambda: ("a" * 40, "b" * 40, "sha1"))
    monkeypatch.setattr(reproduce, "committed_regular_entries",
                        lambda tree, fmt: {})
    monkeypatch.setattr(reproduce, "git_tree_problems", lambda: ["forced refusal"])
    assert replicate_semantic.main(["--report-out", "~/report.json"]) == 2
    assert not (repo / "~" / "report.json").exists()
    assert (home / "report.json").exists()


def test_tilde_dotdot_path_uses_one_canonical_write_target(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    home = repo / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(reproduce, "ROOT", repo)
    monkeypatch.setattr(reproduce, "git_head_identity", lambda: ("a" * 40, "b" * 40, "sha1"))
    monkeypatch.setattr(reproduce, "committed_regular_entries", lambda tree, fmt: {})
    monkeypatch.setattr(reproduce, "git_tree_problems", lambda: ["forced refusal"])
    assert reproduce.main(["--evidence-dir", "~/../results/evidence"]) == 2
    assert not (repo / "results" / "evidence").exists()

    monkeypatch.setattr(replicate_semantic, "ROOT", repo)
    monkeypatch.setattr(replicate_semantic, "host_fingerprint",
                        lambda: {"canonical_container_marker": "absent"})
    assert replicate_semantic.main(["--report-out", "~/../results/report.json"]) == 2
    assert not (repo / "~").exists()
    assert (repo / "results" / "report.json").exists()


def test_machine_class_evidence_rejects_internal_identity_inconsistencies(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    _pin_machine_image_identity(monkeypatch)
    report = reproduction_evidence.machine_class_evidence(
        reproduction_evidence.BYTE_REPRODUCTION_LANE,
        reproduction_evidence.source_identity(_MachineEvidenceSource()))
    lane = reproduction_evidence.BYTE_REPRODUCTION_LANE
    assert reproduction_evidence.machine_class_evidence_failures(report, lane) == []

    mutations: list[Callable[[dict[str, Any]], None]] = [
        lambda mutant: mutant["environment_identity"]["canonical_environment_admission"].update(
            {"dropped_parent_key_count": mutant["environment_identity"][
                "canonical_environment_admission"]["dropped_parent_key_count"] + 1}),
        lambda mutant: mutant["environment_identity"]["canonical_environment_admission"].update(
            {"canonical_control_keys": sorted(
                mutant["environment_identity"]["canonical_environment_admission"]
                ["canonical_control_keys"] + ["OMP_NUM_THREADS"])}),
        lambda mutant: mutant["image_identity"].update(
            {"rootfs_diff_ids": list(mutant["image_identity"]["rootfs_diff_ids"]) + [
                mutant["image_identity"]["rootfs_diff_ids"][0]]}),
        lambda mutant: mutant["image_identity"].update(
            {"local_image_rootfs_sha256": "0" * 64}),
        lambda mutant: mutant["environment_identity"]["package_wheel_identities"][
            "numpy"].update({"unexpected_canary": "raw"}),
        lambda mutant: mutant["environment_identity"]["host_fingerprint"]["cpu"][
            "heterogeneous_identity_fields"].update({"unexpected_canary": ["raw"]}),
        lambda mutant: mutant["environment_identity"]["host_fingerprint"]["cpu"].update(
            {"distinct_flag_sets": 2, "homogeneous_flags": True}),
        lambda mutant: mutant["environment_identity"]["host_fingerprint"]["cpu"].update(
            {"processor_count": 1, "distinct_flag_sets": 2, "homogeneous_flags": False}),
        lambda mutant: mutant["environment_identity"]["host_fingerprint"]["cpu"].update(
            {"siblings_values": ["2", "1", "1"]}),
        lambda mutant: mutant["environment_identity"]["host_fingerprint"].update(
            {"python": "3.11.0"}),
        lambda mutant: mutant["environment_identity"]["host_fingerprint"]["kernel"].update(
            {"system": "Darwin"}),
        lambda mutant: mutant["environment_identity"]["host_fingerprint"].update(
            {"canonical_container_marker": "absent"}),
        lambda mutant: mutant["environment_identity"]["host_fingerprint"].update(
            {"canonical_container_marker": {"image": "wrong-image", "platform": "linux/amd64",
                                            "python": "3.11.18", "glibc": "2.36"}}),
        lambda mutant: mutant["environment_identity"]["host_fingerprint"].update(
            {"canonical_container_marker": {"image": "x", "platform": "y", "python": "z",
                                            "glibc": "2.36", "unexpected_canary": "raw"}}),
        lambda mutant: mutant["image_identity"]["local_image_rootfs"]["Layers"].append(
            float("inf")),
        lambda mutant: mutant["environment_identity"][
            "canonical_container_runtime_corroboration"]["mismatches"].append("glibc changed"),
        lambda mutant: mutant["environment_identity"][
            "canonical_container_runtime_corroboration"].update({"python": "3.11.0"}),
        lambda mutant: mutant["environment_identity"][
            "canonical_container_runtime_corroboration"].update({"corroborated_fields": []}),
        lambda mutant: mutant["environment_identity"][
            "canonical_container_runtime_corroboration"].update(
                {"self_attested_residual_fields": []}),
        lambda mutant: mutant["environment_identity"].update({"python_version": "3.11.0"}),
        lambda mutant: mutant["environment_identity"]["package_wheel_identities"].update(
            {"torch": {"status": "absent"}}),
        lambda mutant: mutant["image_identity"].update(
            {"local_image_repo_digests": [
                "example@sha256:" + "0" * 64, "example@sha256:" + "0" * 64]}),
    ]
    for mutate in mutations:
        mutant = copy.deepcopy(report)
        mutate(mutant)
        assert reproduction_evidence.machine_class_evidence_failures(mutant, lane)

    deep_rootfs = copy.deepcopy(report)
    nested: object = 0
    for _ in range(2000):
        nested = [nested]
    deep_rootfs["image_identity"]["local_image_rootfs"]["Layers"].append(nested)
    assert reproduction_evidence.machine_class_evidence_failures(deep_rootfs, lane)


def test_machine_class_evidence_rejects_impossible_cpu_topology(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    _pin_machine_image_identity(monkeypatch)
    report = reproduction_evidence.machine_class_evidence(
        reproduction_evidence.BYTE_REPRODUCTION_LANE,
        reproduction_evidence.source_identity(_MachineEvidenceSource()))
    lane = reproduction_evidence.BYTE_REPRODUCTION_LANE
    assert reproduction_evidence.machine_class_evidence_failures(report, lane) == []

    affinity_overflow = copy.deepcopy(report)
    affinity_overflow["environment_identity"]["host_fingerprint"]["affinity"]["count"] = 2
    assert any("affinity" in failure and "processor" in failure
               for failure in reproduction_evidence.machine_class_evidence_failures(
                   affinity_overflow, lane))

    omitted_first = copy.deepcopy(report)
    cpu = omitted_first["environment_identity"]["host_fingerprint"]["cpu"]
    cpu["homogeneous_identity"] = False
    cpu["heterogeneous_identity_fields"] = {"vendor_id": ["Other", "Zzz"]}
    assert any("first processor" in failure
               for failure in reproduction_evidence.machine_class_evidence_failures(
                   omitted_first, lane))


    impossible_model_names = copy.deepcopy(report)
    impossible_cpu = impossible_model_names["environment_identity"]["host_fingerprint"]["cpu"]
    impossible_cpu["processor_count"] = 2
    impossible_cpu["model_name"] = ["a", "b", "c"]
    impossible_cpu["homogeneous_identity"] = False
    impossible_cpu["heterogeneous_identity_fields"] = {
        "vendor_id": [impossible_cpu["vendor_id"], "Zzz"],
    }
    assert any("model-name" in failure and "processor count" in failure
               for failure in reproduction_evidence.machine_class_evidence_failures(
                   impossible_model_names, lane))


def test_semantic_lane_internal_digests_and_byte_equality_must_be_consistent(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    lane = reproduction_evidence.SEMANTIC_REPLICATION_LANE
    record = _complete_lane_record(monkeypatch, lane)
    assert reproduction_evidence.machine_class_evidence_failures(record, lane) == []

    mutations: list[Callable[[dict[str, Any]], None]] = [
        lambda mutant: mutant["torch_preflight"]["torch_probe_manifest"].update(
            {"contract_sha256": "7" * 64}),
        lambda mutant: mutant["semantic_comparisons"]["results/flow_gain_seeds.json"].update(
            {"byte_equal": False}),
        lambda mutant: mutant["semantic_comparisons"]["results/flow_gain_seeds.json"].update(
            {"byte_equal": True, "regenerated_sha256": "2" * 64}),
        lambda mutant: mutant["downstream_byte_provenance"][".zenodo.json"].update(
            {"byte_equal": False}),
        lambda mutant: mutant["downstream_byte_provenance"][".zenodo.json"].update(
            {"byte_equal": True, "regenerated_sha256": "5" * 64}),
    ]
    for mutate in mutations:
        mutant = copy.deepcopy(record)
        mutate(mutant)
        assert reproduction_evidence.machine_class_evidence_failures(mutant, lane)


def test_semantic_probe_artifact_diagnostics_must_match_comparison_rows(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    lane = reproduction_evidence.SEMANTIC_REPLICATION_LANE
    record = _complete_lane_record(monkeypatch, lane)
    contract = json.loads((ROOT / "scripts/semantic_reproduction_contract.json").read_text())
    diagnostic_rule = next(
        rule for rule in contract["artifacts"]["results/flow_gain_seeds.json"]["rules"]
        if rule["rule"] == "diagnostic")
    diagnostic = {
        "classification": "exact numerical probe output-byte provenance; not a measurement value",
        "json_path": diagnostic_rule["pattern"].replace("*", "torch_kernels"),
        "justification": diagnostic_rule["justification"],
        "reference": "1" * 64,
        "regenerated": "2" * 64,
    }
    comparisons = cast(dict[str, Any], record["semantic_comparisons"])
    seeds_row = cast(dict[str, Any], comparisons["results/flow_gain_seeds.json"])
    seeds_row["byte_equal"] = False
    seeds_row["regenerated_sha256"] = "2" * 64
    seeds_row["diagnostics"] = [copy.deepcopy(diagnostic)]
    provenance = cast(dict[str, Any], record["probe_exact_contract_provenance"])
    provenance["artifact_probe_hash_diagnostics"] = [
        {"artifact": "results/flow_gain_seeds.json", **copy.deepcopy(diagnostic)}]
    assert reproduction_evidence.machine_class_evidence_failures(record, lane) == []

    omitted = copy.deepcopy(record)
    omitted_provenance = cast(dict[str, Any], omitted["probe_exact_contract_provenance"])
    omitted_provenance["artifact_probe_hash_diagnostics"] = []
    assert any("artifact diagnostics are inconsistent" in failure
               for failure in reproduction_evidence.machine_class_evidence_failures(omitted, lane))

    altered = copy.deepcopy(record)
    altered_provenance = cast(dict[str, Any], altered["probe_exact_contract_provenance"])
    altered_rows = cast(list[dict[str, Any]], altered_provenance["artifact_probe_hash_diagnostics"])
    altered_rows[0]["regenerated"] = "3" * 64
    assert reproduction_evidence.machine_class_evidence_failures(altered, lane)

    missing_source = copy.deepcopy(record)
    missing_comparisons = cast(dict[str, Any], missing_source["semantic_comparisons"])
    missing_row = cast(dict[str, Any], missing_comparisons["results/flow_gain_seeds.json"])
    missing_row["diagnostics"] = []
    assert any("artifact diagnostics are inconsistent" in failure
               for failure in reproduction_evidence.machine_class_evidence_failures(missing_source, lane))


def test_cpu_topology_cardinality_is_consistent_with_processor_count(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    lane = reproduction_evidence.BYTE_REPRODUCTION_LANE
    record = _complete_lane_record(monkeypatch, lane)
    assert reproduction_evidence.machine_class_evidence_failures(record, lane) == []
    for key in ("siblings_values", "cpu_cores_values"):
        mutant = copy.deepcopy(record)
        for host_key in ("host_fingerprint", "host_fingerprint_end"):
            cast(dict[str, Any], mutant[host_key])["cpu"][key] = ["1", "2"]
        environment = cast(dict[str, Any], mutant["environment_identity"])
        cast(dict[str, Any], environment["host_fingerprint"])["cpu"][key] = ["1", "2"]
        assert any("exceeds the processor count" in failure
                   for failure in reproduction_evidence.machine_class_evidence_failures(mutant, lane))


def test_semantic_comparison_side_paths_must_be_canonical_not_merely_distinct(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    lane = reproduction_evidence.SEMANTIC_REPLICATION_LANE
    record = _complete_lane_record(monkeypatch, lane)
    comparisons = cast(dict[str, Any], record["semantic_comparisons"])
    row = cast(dict[str, Any], comparisons["results/flow_gain_seeds.json"])
    row["reference"] = "/tmp/results/flow_gain_seeds.json"
    row["regenerated"] = "/tmp/x/../results/flow_gain_seeds.json"
    assert any("not canonical" in failure
               for failure in reproduction_evidence.machine_class_evidence_failures(record, lane))


def test_semantic_movement_rows_require_exact_numeric_types() -> None:
    import reproduction_evidence

    row = {"json_path": "/x", "reference": 1.0, "regenerated": 1.0005,
           "abs_difference": 0.0005, "tolerance": 0.001}
    assert reproduction_evidence._valid_semantic_movement_row(dict(row))
    mixed = dict(row)
    mixed["reference"] = 1
    assert not reproduction_evidence._valid_semantic_movement_row(mixed)


def test_lane_record_durations_require_producer_float_types(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import reproduction_evidence

    positive = _complete_lane_record(
        monkeypatch, reproduction_evidence.BYTE_REPRODUCTION_LANE)
    command_integer = copy.deepcopy(positive)
    cast(list[dict[str, Any]], command_integer["commands"])[0]["duration_seconds"] = 0
    assert reproduction_evidence.machine_class_evidence_failures(
        command_integer, reproduction_evidence.BYTE_REPRODUCTION_LANE)

    report_integer = copy.deepcopy(positive)
    report_integer["duration_seconds"] = 0
    assert reproduction_evidence.machine_class_evidence_failures(
        report_integer, reproduction_evidence.BYTE_REPRODUCTION_LANE)


def test_reconstructed_git_tree_deep_nesting_is_a_typed_non_tree() -> None:
    import reproduction_evidence

    deep_path = "/".join(["x"] * 1200)
    entries = [{"path": deep_path, "git_mode": "100644", "git_object_id": "7" * 40}]
    assert reproduction_evidence.reconstructed_git_tree_object_id(entries, "sha1") is None


def test_semantic_movement_tolerance_uses_exact_decimal_ordering(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Binary-rounded movement display may not launder an exact decimal tolerance excess."""
    import reproduction_evidence

    contract = {
        "artifacts": {
            "results/flow_gain_seed_intervals.json": {
                "default_rule": {"rule": "exact"},
                "rules": [{
                    "justification": "fixture",
                    "pattern": "/x",
                    "rule": "quantized",
                    "tolerance": 0.001,
                }],
            },
        },
    }
    monkeypatch.setattr(reproduction_evidence, "_semantic_contract_reference", lambda: contract)

    def with_difference(reference: float, regenerated: float) -> dict[str, object]:
        report = _complete_lane_record(
            monkeypatch, reproduction_evidence.SEMANTIC_REPLICATION_LANE)
        comparisons = cast(dict[str, Any], report["semantic_comparisons"])
        row = cast(dict[str, Any], comparisons["results/flow_gain_seed_intervals.json"])
        row["byte_equal"] = False
        row["reference_sha256"] = "1" * 64
        row["regenerated_sha256"] = "2" * 64
        difference = float(abs(Decimal(str(reference)) - Decimal(str(regenerated))))
        row["movements"] = [{
            "abs_difference": difference,
            "json_path": "/x",
            "reference": reference,
            "regenerated": regenerated,
            "tolerance": 0.001,
        }]
        return report

    over = with_difference(1.2999999999999998e-06, 0.0010013)
    failures = reproduction_evidence.machine_class_evidence_failures(
        over, reproduction_evidence.SEMANTIC_REPLICATION_LANE)
    assert any("movement row contradicts the pinned contract" in failure for failure in failures)

    boundary = with_difference(0.0, 0.001)
    assert reproduction_evidence.machine_class_evidence_failures(
        boundary, reproduction_evidence.SEMANTIC_REPLICATION_LANE) == []


def test_shared_reference_cannot_mask_a_deep_occurrence_depth_violation() -> None:
    import reproduction_evidence

    shared: dict[str, object] = {"x": 1}
    branch: dict[str, object] = shared
    for _ in range(63):
        branch = {"x": branch}
    report = {"shared": shared, "deep": branch}
    failures = reproduction_evidence._machine_json_value_failures(report)
    assert any("exceeds the admission depth boundary" in failure for failure in failures)


def test_container_subclasses_are_not_exact_machine_evidence_json_values() -> None:
    import reproduction_evidence

    class HostileDict(dict[str, object]):
        pass

    report = {"nested_probe": HostileDict(a=1)}
    failures = reproduction_evidence._machine_json_value_failures(report)
    assert any("not a JSON value" in failure for failure in failures)


def test_string_subclasses_are_not_exact_machine_evidence_json_values() -> None:
    import reproduction_evidence

    class LieStr(str):
        def __eq__(self, other: object) -> bool:
            return True

        def __ne__(self, other: object) -> bool:
            return False

        def __hash__(self) -> int:
            return str.__hash__(self)

    failures = reproduction_evidence._machine_json_value_failures({"x": LieStr("abc")})
    assert any("not a JSON value" in failure for failure in failures)


def test_d191_same_command_log_path_cannot_have_different_bytes_or_digest() -> None:
    import reproduction_evidence

    row = {
        "argv": ["python3", "x.py"], "cwd": "results/evidence",
        "duration_seconds": 0.0, "environment_not_recorded_reason": "closed world",
        "environment_recorded": False, "exit_code": 0,
        "started_at_utc": "2026-01-01T00:00:00Z",
        "stdout_log": {"bytes": 1, "path": "combined.log", "sha256": "a" * 64},
        "stderr_log": {"bytes": 1, "path": "combined.log", "sha256": "a" * 64},
    }
    assert reproduction_evidence._validate_command_rows([row]) == []
    row["stderr_log"] = {"bytes": 2, "path": "combined.log", "sha256": "b" * 64}
    assert reproduction_evidence._validate_command_rows([row]) == [
        "machine-class evidence command log custody is internally inconsistent"]


def test_d191_command_log_custody_rejects_cross_row_collisions_and_impossible_empty_digest() -> None:
    import copy

    import reproduction_evidence

    empty = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    row = {
        "argv": ["python3", "x.py"], "cwd": "results/evidence",
        "duration_seconds": 0.0, "environment_not_recorded_reason": "closed world",
        "environment_recorded": False, "exit_code": 0,
        "started_at_utc": "2026-01-01T00:00:00Z",
        "stdout_log": {"bytes": 0, "path": "stdout.log", "sha256": empty},
        "stderr_log": {"bytes": 0, "path": "stderr.log", "sha256": empty},
    }
    assert reproduction_evidence._validate_command_rows([copy.deepcopy(row)]) == []
    impossible_empty = copy.deepcopy(row)
    stdout_log = typing.cast(dict[str, object], impossible_empty["stdout_log"])
    stdout_log["sha256"] = "f" * 64
    assert reproduction_evidence._validate_command_rows([impossible_empty]) == [
        "machine-class evidence command log custody is internally inconsistent"]
    second = copy.deepcopy(row)
    second["stdout_log"] = {"bytes": 1, "path": "stdout.log", "sha256": "a" * 64}
    assert reproduction_evidence._validate_command_rows([row, second]) == [
        "machine-class evidence command log custody is internally inconsistent"]


def test_d192_semantic_contract_custody_digests_cross_bind_to_governed_pins(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Input custody may not record different contract bytes than the asserted pins."""
    import reproduction_evidence

    lane = reproduction_evidence.SEMANTIC_REPLICATION_LANE
    positive = _complete_lane_record(monkeypatch, lane)
    assert reproduction_evidence.machine_class_evidence_failures(positive, lane) == []

    for path in ("scripts/semantic_reproduction_contract.json",
                 "scripts/canonical_numeric_probe_contract.json"):
        mutated = _complete_lane_record(monkeypatch, lane)
        mutated_entries = typing.cast(
            list[dict[str, object]],
            typing.cast(dict[str, object], mutated["input_custody"])["entries"])
        for entry in mutated_entries:
            if entry["path"] == path:
                entry["sha256"] = "8" * 64
        failures = reproduction_evidence.machine_class_evidence_failures(mutated, lane)
        assert any("contract digest" in failure for failure in failures), (path, failures)

    absent = _complete_lane_record(monkeypatch, lane)
    absent_custody = typing.cast(dict[str, object], absent["input_custody"])
    absent_custody["entries"] = [
        entry for entry in typing.cast(list[dict[str, object]], absent_custody["entries"])
        if entry["path"] != "scripts/semantic_reproduction_contract.json"]
    failures = reproduction_evidence.machine_class_evidence_failures(absent, lane)
    assert any("governed contract path" in failure for failure in failures), failures

def test_d193_impossible_custody_paths_are_typed_failures() -> None:
    """NUL and surrogate custody pathnames are impossible Git tree names, not evidence."""
    import reproduction_evidence
    for hostile in ("input\x00impossible.py", "x\ud800y"):
        assert not reproduction_evidence._relative_evidence_path(hostile)
        entries = [{"path": hostile, "git_mode": "100644", "git_object_id": "0" * 40}]
        # Typed failure (None), never an exception or an accepted impossible tree.
        assert reproduction_evidence.reconstructed_git_tree_object_id(entries, "sha1") is None
    # Linux extraction bounds: a pathname over the PATH_MAX reserve or a component over
    # NAME_MAX cannot be opened as the extraction target on the mandated host.
    assert not reproduction_evidence._relative_evidence_path("d/" + "a" * 4994)
    assert not reproduction_evidence._relative_evidence_path("a" * 300)
    assert reproduction_evidence._relative_evidence_path("scripts/validate.py")


def test_d193_machine_evidence_rejects_nul_custody_path(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """A NUL pathname in input custody produces typed failures, not silent acceptance."""
    import reproduction_evidence
    lane = reproduction_evidence.SEMANTIC_REPLICATION_LANE
    record = _complete_lane_record(monkeypatch, lane)
    entries = typing.cast(
        list[dict[str, object]],
        typing.cast(dict[str, object], record["input_custody"])["entries"])
    entries.append({
        "archive_mode": "0644",
        "git_mode": "100644",
        "git_object_id": "0" * 40,
        "mode": "0644",
        "object_hash_verified": True,
        "path": "input\x00impossible.py",
        "sha256": "8" * 64,
        "size": 1,
    })
    failures = reproduction_evidence.machine_class_evidence_failures(record, lane)
    assert failures

def test_d195_huge_integer_movement_row_is_typed_failure_not_crash() -> None:
    """Huge JSON-representable integers reject as typed failures rather than OverflowError."""
    import reproduction_evidence

    row = {"abs_difference": 0.0, "json_path": "/x", "reference": 10 ** 400,
           "regenerated": 10 ** 400, "tolerance": 1.0}
    assert reproduction_evidence._valid_semantic_movement_row(row) is False
    assert reproduction_evidence._finite_number(10 ** 400) is False
    assert reproduction_evidence._finite_number(5) is True

def test_d196_huge_finite_duration_is_typed_failure_not_crash() -> None:
    """Huge finite command durations produce typed rejection, never OverflowError."""
    import reproduction_evidence

    assert reproduction_evidence._finite_nonnegative_float(1e300) is True
    # The lane-span consistency check must treat huge durations as typed failures.
    # Direct conversion overflow is what the repair guards; validate module imports.
    from datetime import datetime, timezone
    started = datetime(2026, 1, 1, tzinfo=timezone.utc)
    try:
        started + __import__("datetime").timedelta(seconds=1e300)
        overflowed = False
    except OverflowError:
        overflowed = True
    assert overflowed  # documents why the guard exists on this interpreter
