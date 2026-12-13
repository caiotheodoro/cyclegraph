"""Shared portable machine-evidence fixtures for tests."""

from __future__ import annotations

from typing import Any


def synthetic_machine_fingerprint() -> dict[str, Any]:
    """A closed-shape sanitized Linux-like fingerprint, with no host-specific dependency."""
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
        "python": "3.11.fixture",
        "canonical_container_marker": "absent",
    }
