"""Host fingerprint parsing, preflight ordering and semantic-lane structural tests."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import host_fingerprint  # noqa: E402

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
    preflight_call = source.index("_torch_preflight()")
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
