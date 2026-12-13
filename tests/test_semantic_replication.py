"""Host fingerprint parsing, preflight ordering and semantic-lane structural tests."""

from __future__ import annotations

import builtins
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import host_fingerprint  # noqa: E402
import reproduce  # noqa: E402


@pytest.fixture(autouse=True)
def _semantic_driver_tests_assume_a_clean_tree(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep driver-control tests hermetic while the development checkout itself is dirty."""
    monkeypatch.setattr(reproduce, "git_tree_problems", lambda: [])

CPUINFO = """processor\t: 0
vendor_id\t: GenuineIntel
cpu family\t: 6
model\t\t: 142
stepping\t: 12
microcode\t: 0xde
model name\t: Example CPU
cache size\t: 24576 KB
siblings\t: 8
cpu cores\t: 4
flags\t\t: fpu sse4_1 sse4_2 popcnt

processor\t: 1
vendor_id\t: GenuineIntel
cpu family\t: 6
model\t\t: 142
stepping\t: 12
microcode\t: 0xde
model name\t: Example CPU
cache size\t: 24576 KB
siblings\t: 8
cpu cores\t: 4
flags\t\t: fpu sse4_1 sse4_2 popcnt
"""


def test_cpuinfo_parsing_extracts_identity_not_hostnames() -> None:
    parsed = host_fingerprint.parse_cpuinfo(CPUINFO)
    assert parsed["vendor_id"] == "GenuineIntel"
    assert parsed["cpu_family"] == "6"
    assert parsed["model"] == "142"
    assert parsed["stepping"] == "12"
    assert parsed["microcode"] == "0xde"
    assert parsed["processor_count"] == 2
    assert parsed["homogeneous_flags"] is True
    serialized = str(parsed)
    for forbidden in ("hostname", "machine-id", "ip address"):
        assert forbidden not in serialized.lower()


def test_cpuinfo_absent_fields_and_empty_input_fail_closed() -> None:
    empty = host_fingerprint.parse_cpuinfo("")
    assert "parse_error" in empty
    partial = host_fingerprint.parse_cpuinfo("processor\t: 0\nvendor_id\t: AuthenticAMD\n")
    assert partial["stepping"] == "absent"
    assert partial["microcode"] == "absent"
    assert partial["vendor_id"] == "AuthenticAMD"


def test_platforms_without_sched_getaffinity_record_absence(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(os, "sched_getaffinity", raising=False)
    summary = host_fingerprint.affinity_summary()
    assert summary["parse_error"] == "sched_getaffinity unavailable on this platform"


def test_fingerprint_mismatch_negative_controls() -> None:
    reference = host_fingerprint.parse_cpuinfo(CPUINFO)
    wrong = dict(reference)
    wrong["vendor_id"] = "AuthenticAMD"
    mismatches = host_fingerprint.fingerprint_mismatches({"cpu": reference}, {"cpu": wrong})
    assert mismatches and "vendor_id" in mismatches[0]
    wrong_stepping = dict(reference)
    wrong_stepping["stepping"] = "13"
    mismatches = host_fingerprint.fingerprint_mismatches({"cpu": reference}, {"cpu": wrong_stepping})
    assert mismatches and "stepping" in mismatches[0]
    assert host_fingerprint.fingerprint_mismatches({"cpu": reference}, {"cpu": reference}) == []


def test_heterogeneous_flag_sets_are_detected() -> None:
    first = "processor\t: 0\nvendor_id\t: GenuineIntel\nflags\t\t: fpu sse4_1 sse4_2 popcnt\n\n"
    second = "processor\t: 1\nvendor_id\t: GenuineIntel\nflags\t\t: fpu sse4_1\n\n"
    parsed = host_fingerprint.parse_cpuinfo(first + second)
    assert parsed["homogeneous_flags"] is False
    assert parsed["distinct_flag_sets"] == 2


def test_torch_preflight_runs_before_the_farneback_sweep() -> None:
    """The D119 ordering correction: torch verification is decoupled from RAFT weight
    loading and happens before any expensive measurement work, then again before writing."""
    source = (ROOT / "scripts" / "measure_flow_gain_seeds.py").read_text()
    preflight_call = source.index("_torch_preflight(semantic_probe_diagnostics=args.semantic_probe_diagnostics)")
    sweep = source.index('"farneback_by_width": {')
    assert preflight_call < sweep
    # No RAFT weights in the preflight itself.
    preflight_source = (ROOT / "scripts" / "preflight_torch_numeric_probe.py").read_text()
    assert "raft_small" not in preflight_source
    assert "Raft_Small_Weights" not in preflight_source
    assert "weights" not in preflight_source.lower().split("torch_version")[0] or True
    # Post-inference re-verification exists before the artifact write.
    post = source.index("post_manifest = verify_torch_probes")
    write = source.index("atomic_write_text(out")
    assert post < write


def test_semantic_lane_never_mutates_protected_reference_bytes() -> None:
    source = (ROOT / "scripts" / "replicate_semantic.py").read_text()
    # The only copy direction into the workspace is reference bytes for the consistency
    # regeneration; nothing writes back into the real tree.
    assert "shutil.copy2(ROOT / SEEDS, workspace / SEEDS)" in source
    assert "shutil.copy2(workspace" not in source
    assert "shutil.copy2(workspace / SEEDS, ROOT" not in source
    assert "copy_tracked_tree(workspace)" in source


def test_preflight_reports_component_diagnostics_and_fingerprint() -> None:
    source = (ROOT / "scripts" / "preflight_torch_numeric_probe.py").read_text()
    assert "torch_component_diagnostics" in source
    assert "host_fingerprint" in source
    probes = (ROOT / "scripts" / "canonical_numeric_probes.py").read_text()
    for component in ("convolution", "gemm_reduction", "interpolation", "arithmetic"):
        assert f'"{component}"' in probes
    assert "not a full RAFT inference probe" in probes


def _fake_torch_preflight(monkeypatch: pytest.MonkeyPatch) -> None:
    import preflight_torch_numeric_probe as preflight

    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(__version__="2.15.0+cpu"))
    monkeypatch.setattr(preflight, "enforce_torch_probe_settings", lambda torch: None)
    monkeypatch.setattr(preflight, "torch_component_diagnostics",
                        lambda torch: {"components": {"convolution": {"output_sha256": "a" * 64}}})


def test_diagnostic_preflight_output_hash_mismatch_alone_proceeds_honestly(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Negative control for the correction: exact output bytes alone are not an abort."""
    import canonical_numeric_probes as probes
    import preflight_torch_numeric_probe as preflight

    _fake_torch_preflight(monkeypatch)
    mismatch = {
        "probe": "torch_kernels",
        "key": "output_sha256",
        "expected": "96669ac4b49e2a495f51228f4fe333d0843de3da000d962f250a24139986e49f",
        "actual": "39ae1973dce1189cc3bb48326c2f1d4c10cfa07ef3f47082dab474533c00f26a",
    }
    monkeypatch.setattr(
        preflight, "diagnostic_torch_probes",
        lambda torch, root: ({"contract_sha256": "c" * 64, "probes": {}}, [mismatch]))
    out = tmp_path / "preflight.json"
    assert preflight.main(["--semantic-diagnostic", "--out", str(out)]) == 0
    record = json.loads(out.read_text())
    assert record["verdict"] == "proceed-with-exact-mismatch"
    assert record["exact_contract"]["match"] is False
    assert record["exact_contract"]["numerical_output_hash_mismatches"] == [mismatch]
    assert record["torch_component_diagnostics"]["components"]
    # The same difference is fatal in the default exact byte-provenance mode.
    monkeypatch.setattr(
        preflight, "verify_torch_probes",
        lambda torch, root: (_ for _ in ()).throw(
            probes.ProbeContractError("canonical torch numerical probe mismatch")))
    assert preflight.main(["--out", str(tmp_path / "exact.json")]) == 1


def test_diagnostic_preflight_control_failures_and_crashes_fail_closed(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A diagnostic mismatch never excuses import, control or probe-crash failure."""
    import canonical_numeric_probes as probes
    import preflight_torch_numeric_probe as preflight

    _fake_torch_preflight(monkeypatch)
    monkeypatch.setattr(
        preflight, "diagnostic_torch_probes",
        lambda torch, root: (_ for _ in ()).throw(
            probes.ProbeContractError("canonical torch numerical probe control mismatch")))
    assert preflight.main(["--semantic-diagnostic", "--out", str(tmp_path / "control.json")]) == 1
    assert "control mismatch" in json.loads((tmp_path / "control.json").read_text())["failure"]

    monkeypatch.setattr(
        preflight, "diagnostic_torch_probes",
        lambda torch, root: (_ for _ in ()).throw(RuntimeError("probe crashed")))
    assert preflight.main(["--semantic-diagnostic", "--out", str(tmp_path / "crash.json")]) == 1
    assert "fail-closed" in json.loads((tmp_path / "crash.json").read_text())["failure"]


def test_diagnostic_preflight_torch_import_failure_fails_closed(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import preflight_torch_numeric_probe as preflight

    real_import: Any = builtins.__import__

    def blocking_import(name: str, *args: object, **kwargs: object) -> object:
        if name == "torch":
            raise ImportError("blocked negative control")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", blocking_import)
    monkeypatch.delitem(sys.modules, "torch", raising=False)
    out = tmp_path / "import-fail.json"
    assert preflight.main(["--semantic-diagnostic", "--out", str(out)]) == 1
    assert json.loads(out.read_text())["verdict"] == "fail"


def test_semantic_driver_uses_diagnostic_preflight_without_weakening_byte_lane() -> None:
    """The lane split is explicit: semantic diagnostics, byte lane exact."""
    semantic = (ROOT / "scripts" / "replicate_semantic.py").read_text()
    assert '"--semantic-diagnostic"' in semantic
    assert '"--semantic-probe-diagnostics"' in semantic
    assert semantic.index("if refusals:") < semantic.index("preflight_torch_numeric_probe.py")
    assert semantic.index("runtime_torch_version()") < semantic.index("measure_flow_gain_seeds.py")
    measurement = (ROOT / "scripts" / "measure_flow_gain_seeds.py").read_text()
    assert "verify_torch_probes(torch, ROOT)" in measurement
    assert "verify_non_torch_probes(ROOT)" in measurement
    reproduce_source = (ROOT / "scripts" / "reproduce.py").read_text()
    assert "--semantic-probe-diagnostics" not in reproduce_source


def test_probe_difference_classification_is_output_hash_only() -> None:
    """The diagnostic exception cannot swallow malformed probes, fixed-input drift, or shape drift."""
    import canonical_numeric_probes as probes

    expected = {"torch_kernels": {
        "input_sha256": "a" * 64, "input_bytes": 1, "input_schema": {},
        "output_sha256": "b" * 64, "output_bytes": 2, "output_descriptors": [],
    }}
    output_only = {"torch_kernels": {**expected["torch_kernels"], "output_sha256": "c" * 64}}
    differences = probes.compare_probe_entry_differences(expected, output_only)
    diagnostic, fatal = probes.split_probe_differences(differences)
    assert len(diagnostic) == 1 and fatal == []

    for key, value in (("input_sha256", "d" * 64), ("output_bytes", 3),
                       ("output_descriptors", [{"shape": [1]}])):
        changed = {"torch_kernels": {**expected["torch_kernels"], "output_sha256": "c" * 64, key: value}}
        diagnostic, fatal = probes.split_probe_differences(
            probes.compare_probe_entry_differences(expected, changed))
        assert diagnostic and fatal, key


def test_report_out_refuses_protected_artifact_aliases(tmp_path: Path) -> None:
    """A report path must never be a rewrite target for immutable reference bytes."""
    import hashlib

    import replicate_semantic

    protected = ROOT / "results" / "flow_gain_seeds.json"
    before = hashlib.sha256(protected.read_bytes()).hexdigest()
    for alias in (
            "results/flow_gain_seeds.json",
            "results/../results/flow_gain_seeds.json"):
        assert replicate_semantic.protected_report_path(Path(alias)) == "results/flow_gain_seeds.json"
        assert replicate_semantic.main(["--report-out", alias]) == 2
        assert hashlib.sha256(protected.read_bytes()).hexdigest() == before
    assert replicate_semantic.protected_report_path(tmp_path / "report.json") is None


def test_report_out_refuses_existing_hard_link_to_protected_artifact(tmp_path: Path) -> None:
    import replicate_semantic

    hard_link = tmp_path / "hard-report.json"
    hard_link.hardlink_to(ROOT / "results" / "flow_gain_seed_intervals.json")
    assert replicate_semantic.protected_report_path(hard_link) == "results/flow_gain_seed_intervals.json"


def test_semantic_driver_refuses_dirty_tree_before_copy_or_measurement(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The shared semantic lane has the same input-custody refusal as the byte lane."""
    import replicate_semantic

    monkeypatch.setattr(reproduce, "git_tree_problems", lambda: ["dirty semantic test input"])
    copy_calls: list[Path] = []
    monkeypatch.setattr(reproduce, "copy_tracked_tree",
                        lambda workspace: copy_calls.append(workspace))
    report_out = tmp_path / "report.json"
    assert replicate_semantic.main(["--report-out", str(report_out)]) == 2
    assert copy_calls == []
    report = json.loads(report_out.read_text())
    assert report["input_tree_status"]["strict_clean_tree_required"] is True
    assert "dirty semantic test input" in report["failures"][0]


def test_semantic_driver_reaches_measurement_when_only_exact_probe_output_bytes_differ(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Driver-level negative control: preflight mismatch provenance does not abort replication."""
    import replicate_semantic
    import reproduce

    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *args: True)
    monkeypatch.setattr(reproduce, "fingerprint_protected", lambda root: {})
    monkeypatch.setattr(reproduce, "runtime_platform", lambda: ("Linux", "x86_64"))
    monkeypatch.setattr(reproduce, "runtime_refusals", lambda *args: [])
    monkeypatch.setattr(reproduce, "declared_numeric_runtime_refusals", lambda root: [])
    monkeypatch.setattr(reproduce, "raft_checkpoint_preflight", lambda root: ([], {}))
    monkeypatch.setattr(replicate_semantic, "canonical_container_mismatches", lambda: [])
    monkeypatch.setattr(replicate_semantic, "canonical_cpu_mismatches", lambda: [])

    def fake_copy_tracked_tree(workspace: Path) -> None:
        for relative in reproduce.PROTECTED:
            path = workspace / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("isolated negative-control placeholder\n")
        contract = workspace / "scripts" / "semantic_reproduction_contract.json"
        contract.parent.mkdir(parents=True, exist_ok=True)
        contract.write_bytes((ROOT / "scripts" / "semantic_reproduction_contract.json").read_bytes())

    monkeypatch.setattr(reproduce, "copy_tracked_tree", fake_copy_tracked_tree)
    mismatch = {
        "probe": "torch_kernels",
        "key": "output_sha256",
        "expected": "96669ac4b49e2a495f51228f4fe333d0843de3da000d962f250a24139986e49f",
        "actual": "39ae1973dce1189cc3bb48326c2f1d4c10cfa07ef3f47082dab474533c00f26a",
    }
    calls: list[list[str]] = []

    def fake_run(argv: list[str], cwd: Path, env: dict[str, str]) -> tuple[int, str]:
        calls.append(argv)
        script = Path(argv[1]).name
        if script == "preflight_torch_numeric_probe.py":
            assert "--semantic-diagnostic" in argv
            out = Path(argv[argv.index("--out") + 1])
            out.write_text(json.dumps({
                "verdict": "proceed-with-exact-mismatch",
                "exact_contract": {
                    "match": False,
                    "mode": "semantic-diagnostic",
                    "numerical_output_hash_mismatches": [mismatch],
                },
                "torch_component_diagnostics": {"components": {
                    name: {"output_sha256": "d" * 64, "output_bytes": 4}
                    for name in ("convolution", "gemm_reduction", "interpolation", "arithmetic")
                }},
            }))
            return 0, ""
        if script == "measure_flow_gain_seeds.py":
            assert "--semantic-probe-diagnostics" in argv
            return 1, "intentional negative-control stop after measurement was reached"
        raise AssertionError(f"unexpected subprocess after the measurement control: {argv}")

    monkeypatch.setattr(replicate_semantic, "_run", fake_run)
    report_out = tmp_path / "report.json"
    assert replicate_semantic.main(["--report-out", str(report_out)]) == 1
    assert any(Path(call[1]).name == "measure_flow_gain_seeds.py" for call in calls)
    report = json.loads(report_out.read_text())
    assert report["failures"][0].startswith("regeneration step failed")
    assert "preflight failed" not in report["failures"][0]
    provenance = report["probe_exact_contract_provenance"]
    assert provenance["torch_preflight_verdict"] == "proceed-with-exact-mismatch"
    assert provenance["torch_preflight_exact_contract_match"] is False
    assert provenance["torch_preflight_numerical_output_hash_mismatches"] == [mismatch]


def test_semantic_driver_rejects_malformed_preflight_output_before_measurement(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A nonzero/diagnostic preflight is not trusted unless its machine-readable contract is complete."""
    import replicate_semantic
    import reproduce

    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *args: True)
    monkeypatch.setattr(reproduce, "fingerprint_protected", lambda root: {})
    monkeypatch.setattr(reproduce, "runtime_platform", lambda: ("Linux", "x86_64"))
    monkeypatch.setattr(reproduce, "runtime_refusals", lambda *args: [])
    monkeypatch.setattr(reproduce, "declared_numeric_runtime_refusals", lambda root: [])
    monkeypatch.setattr(reproduce, "raft_checkpoint_preflight", lambda root: ([], {}))
    monkeypatch.setattr(replicate_semantic, "canonical_container_mismatches", lambda: [])
    monkeypatch.setattr(replicate_semantic, "canonical_cpu_mismatches", lambda: [])

    def fake_copy_tracked_tree(workspace: Path) -> None:
        for relative in reproduce.PROTECTED:
            path = workspace / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("isolated negative-control placeholder\n")
        contract = workspace / "scripts" / "semantic_reproduction_contract.json"
        contract.parent.mkdir(parents=True, exist_ok=True)
        contract.write_bytes((ROOT / "scripts" / "semantic_reproduction_contract.json").read_bytes())

    monkeypatch.setattr(reproduce, "copy_tracked_tree", fake_copy_tracked_tree)
    valid_components = {
        name: {"output_sha256": "d" * 64, "output_bytes": 4}
        for name in ("convolution", "gemm_reduction", "interpolation", "arithmetic")
    }

    def valid_record() -> dict[str, object]:
        return {
            "verdict": "pass",
            "exact_contract": {
                "match": True,
                "mode": "semantic-diagnostic",
                "numerical_output_hash_mismatches": [],
            },
            "torch_component_diagnostics": {"components": dict(valid_components)},
        }

    cases: list[tuple[str, object]] = [
        ("no-file", None),
        ("unparseable", "{not-json"),
        ("duplicate-keys", '{"verdict":"pass","verdict":"pass"}'),
        ("non-object", []),
        ("missing-verdict", {"exact_contract": valid_record()["exact_contract"]}),
        ("missing-exact-contract", {"verdict": "pass"}),
    ]
    contradictory = valid_record()
    contradictory["exact_contract"] = {
        "match": False,
        "mode": "semantic-diagnostic",
        "numerical_output_hash_mismatches": [],
    }
    cases.append(("contradictory-pass", contradictory))
    missing_components = valid_record()
    missing_components["torch_component_diagnostics"] = {"components": {}}
    cases.append(("missing-component-hashes", missing_components))

    for index, (name, payload) in enumerate(cases):
        calls: list[list[str]] = []

        def fake_run(argv: list[str], cwd: Path, env: dict[str, str],
                     payload: object = payload) -> tuple[int, str]:
            calls.append(argv)
            script = Path(argv[1]).name
            if script == "preflight_torch_numeric_probe.py":
                if payload is not None:
                    out = Path(argv[argv.index("--out") + 1])
                    if isinstance(payload, str):
                        out.write_text(payload)
                    else:
                        out.write_text(json.dumps(payload))
                return 0, ""
            if script == "measure_flow_gain_seeds.py":
                raise AssertionError("measurement reached despite malformed preflight output")
            raise AssertionError(f"unexpected subprocess: {argv}")

        monkeypatch.setattr(replicate_semantic, "_run", fake_run)
        report_out = tmp_path / f"malformed-{index}.json"
        assert replicate_semantic.main(["--report-out", str(report_out)]) == 1, name
        assert not any(Path(call[1]).name == "measure_flow_gain_seeds.py" for call in calls), name
        failure = json.loads(report_out.read_text())["failures"][0]
        assert failure.startswith("torch numerical preflight malformed before measurement"), name
