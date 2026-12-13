"""Shared portable machine-evidence fixtures for tests."""

from __future__ import annotations

import copy
from collections.abc import Iterable
from pathlib import Path
from typing import Any


def synthetic_machine_fingerprint() -> dict[str, Any]:
    """A closed-shape sanitized Linux-like fingerprint, with no host-specific dependency."""
    from canonical_numeric_runtime import CANONICAL_CONTAINER

    return {
        "schema_version": 2,
        "what_this_is": "synthetic machine identity fixture",
        "cpu": {
            "vendor_id": "fixture", "cpu_family": "1", "model": "1", "stepping": "1",
            "microcode": "fixture", "cache_size": "1 KB", "model_name": "fixture cpu",
            "processor_count": 1, "distinct_flag_sets": 1, "flags_sha256": "a" * 64,
            "siblings_values": ["1"], "cpu_cores_values": ["1"],
            "homogeneous_flags": True, "homogeneous_identity": True,
            "heterogeneous_identity_fields": {},
        },
        "cache": {"cpu0_cache": [{
            "level": "1", "type": "Data", "size": "32K", "shared_cpu_list": "0",
        }]},
        "affinity": {"count": 1, "cpus_sha256": "b" * 64, "exact_cpus_recorded": False},
        "cgroup": {"entries": [{
            "hierarchy": "0", "controllers": [], "path_sha256": "c" * 64,
            "path_recorded": False,
        }]},
        "numa": {"node_count": 1, "nodes": [{
            "node": "node0", "cpulist_sha256": "d" * 64, "cpulist_recorded": False,
        }]},
        "kernel": {"system": "Linux", "release": "fixture", "machine": "x86_64"},
        "python": "3.11.18",
        "canonical_container_marker": dict(CANONICAL_CONTAINER),
    }


def canonical_runtime_corroboration_pass(canonical: dict[str, str]) -> dict[str, Any]:
    """A complete canonical-runtime corroboration object for hermetic positive fixtures."""
    return {
        "python": canonical["python"],
        "glibc": canonical["glibc"],
        "system": "Linux",
        "machine": "x86_64",
        "mismatches": [],
        "corroborated_fields": ["python", "glibc", "system", "machine"],
        "self_attested_residual_fields": ["image", "platform"],
        "base_image_digest_independently_proven_inside_container": False,
    }


def passing_package_wheel_identities(keys: Iterable[str]) -> dict[str, Any]:
    """Complete pass-shaped package rows for hermetic positive fixtures."""
    return {
        name: {
            "status": "pass",
            "version": "fixture",
            "metadata_sha256": "e" * 64,
            "record_sha256": "f" * 64,
            "file_count": 1,
        }
        for name in keys
    }


def passing_raft_checkpoint_preflight() -> dict[str, Any]:
    """The exact passing registered RAFT checkpoint preflight shape."""
    digest = "01064c6dba73b0fc9fc8edf772248560a00a3acfd62ac6677e9eeebad9680e27"
    return {
        "acquisition_boundary": "wrapper preflight only; measurement has no network capability",
        "actual_bytes": 4006189,
        "actual_sha256": digest,
        "checkpoint_location": "TORCH_HOME/hub/checkpoints",
        "checkpoint_name": "raft_small_C_T_V2-01064c6d.pth",
        "expected_artifact_sha256": digest,
        "registered_bytes": 4006189,
        "registered_sha256": digest,
        "sha256_computed": True,
        "status": "pass",
        "verified_before_model_construction": True,
    }


def passing_input_custody(commit: str, tree: str) -> dict[str, Any]:
    """A compact internally consistent committed-input custody fixture."""
    import hashlib
    import json

    entries = [{
        "archive_mode": "0644",
        "git_mode": "100644",
        "git_object_id": "7" * 40,
        "mode": "0644",
        "object_hash_verified": True,
        "path": "input.py",
        "sha256": "8" * 64,
        "size": 1,
    }]
    manifest = hashlib.sha256(
        json.dumps(entries, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {
        "archive_bytes": 100,
        "archive_sha256": "9" * 64,
        "blob_object_hashes_verified": True,
        "entries": entries,
        "head_commit": commit,
        "head_revision": commit,
        "head_tree": tree,
        "input_manifest_sha256": manifest,
        "method": "fixture committed-input copy",
        "object_format": "sha1",
        "replacement_objects_disabled": True,
        "tracked_file_count": 1,
        "untracked_files_copied": False,
        "working_tree_bytes_copied": False,
    }


def fake_successful_command_record(
        argv: list[str], cwd: Any, evidence_dir: Any, step_name: str) -> dict[str, Any] | None:
    """A schema-valid successful command fixture, including empty raw-log files."""
    if evidence_dir is None:
        return None
    import hashlib
    from datetime import datetime, timezone
    from pathlib import Path

    evidence = Path(evidence_dir)
    stdout_name = f"{step_name}.stdout.log"
    stderr_name = f"{step_name}.stderr.log"
    (evidence / stdout_name).write_bytes(b"")
    (evidence / stderr_name).write_bytes(b"")
    empty = hashlib.sha256(b"").hexdigest()
    return {
        "argv": list(argv),
        "cwd": str(cwd),
        "duration_seconds": 0.0,
        "environment_not_recorded_reason": "process environments can carry secrets",
        "environment_recorded": False,
        "exit_code": 0,
        "started_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "stderr_log": {"bytes": 0, "path": stderr_name, "sha256": empty},
        "stdout_log": {"bytes": 0, "path": stdout_name, "sha256": empty},
    }


def passing_torch_preflight_record(fingerprint: dict[str, Any]) -> dict[str, Any]:
    """A compact passing torch-probe preflight fixture with exact closed shapes."""
    from canonical_numeric_probes import load_contract

    contract, _digest = load_contract(Path(__file__).resolve().parent.parent)
    probe = copy.deepcopy(contract["probes"]["torch_kernels"])
    return {
        "contract_sha256": "95171900fca2f31c15b8bd41585a58a3003ad3c32e47caec7f62c8c305ef1044",
        "exact_contract": {
            "match": True,
            "mode": "semantic-diagnostic",
            "numerical_output_hash_mismatches": [],
            "what_this_is": "probe provenance",
        },
        "host_fingerprint": fingerprint,
        "schema_version": 1,
        "torch_component_diagnostics": {
            "components": {
                name: {"output_bytes": 1, "output_sha256": "5" * 64}
                for name in ("arithmetic", "convolution", "gemm_reduction", "interpolation")
            },
            "purpose": "diagnostic",
        },
        "torch_probe_manifest": {
            "contract_path": "scripts/canonical_numeric_probe_contract.json",
            "contract_sha256": "95171900fca2f31c15b8bd41585a58a3003ad3c32e47caec7f62c8c305ef1044",
            "probes": {"torch_kernels": probe},
            "schema_version": 1,
        },
        "torch_version": "fixture",
        "verdict": "pass",
        "what_this_is": "preflight",
    }


def passing_semantic_comparison(byte_equal: bool = False) -> dict[str, Any]:
    """A passing semantic comparison row; byte equality is provenance, not the semantic gate."""
    return {
        "byte_equal": byte_equal,
        "diagnostics": [],
        "failures": [],
        "movements": [],
        "reference": "/work/results/x.json",
        "reference_sha256": "1" * 64,
        "regenerated": "/tmp/results/x.json",
        "regenerated_sha256": "1" * 64 if byte_equal else "2" * 64,
        "verdict": "pass",
    }
