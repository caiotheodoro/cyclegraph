"""Sanitized host fingerprint for numerical-replication provenance.

Byte equality is at most machine-class-scoped provenance (docs/DECISIONS.md D119), and a
machine class is only meaningful if it is measured, not inferred from a marketing label.
This module records what a Linux x86_64 host exposes about its CPU implementation: vendor,
family/model/stepping, microcode where readable, topology and cache summary, feature-flag
multiset digest, kernel release, and the canonical container marker when present.

It deliberately does not record hostname, IP addresses, machine-id, cloud instance identity,
user or tenant identifiers, or anything outside CPU/kernel/container numerical fact. It also
does not overclaim: inside a container or VM, /proc/cpuinfo is whatever the host or hypervisor
exposes, and qemu-user translation can disagree with it. The fingerprint is provenance
evidence, never proof of virtualized fixed hardware.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
from pathlib import Path
from typing import Any

from artifact_io import StrictJsonError, strict_json_loads_bytes

CPU_FIELDS = ("vendor_id", "cpu family", "model", "stepping", "microcode", "cache size")


def parse_cpuinfo(text: str) -> dict[str, Any]:
    """The first processor's identity plus a whole-topology summary, or fail-closed absent fields."""
    processors: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip():
            if current:
                processors.append(current)
                current = {}
            continue
        if ":" in line:
            key, _, value = line.partition(":")
            current[key.strip()] = value.strip()
    if current:
        processors.append(current)
    if not processors:
        return {"parse_error": "no processor entries"}
    first = processors[0]
    identity: dict[str, Any] = {}
    for field in CPU_FIELDS:
        identity[field.replace(" ", "_")] = first.get(field, "absent")
    flag_sets = {frozenset(p.get("flags", "").split()) for p in processors}
    flags_digest = hashlib.sha256(
        "\n".join(sorted(" ".join(sorted(flags)) for flags in flag_sets)).encode()).hexdigest()
    model_names = sorted({p.get("model name", "absent") for p in processors})
    siblings = sorted({p.get("siblings", "absent") for p in processors})
    cores = sorted({p.get("cpu cores", "absent") for p in processors})
    identity_fields = {
        field: {p.get(field, "absent") for p in processors}
        for field in CPU_FIELDS
    }
    homogeneous_identity = all(len(values) == 1 for values in identity_fields.values())
    heterogeneous_identity = {
        field.replace(" ", "_"): sorted(values)
        for field, values in identity_fields.items()
        if len(values) != 1
    }
    return {
        **identity,
        "model_name": model_names[0] if len(model_names) == 1 else model_names,
        "processor_count": len(processors),
        "distinct_flag_sets": len(flag_sets),
        "flags_sha256": flags_digest,
        "siblings_values": siblings,
        "cpu_cores_values": cores,
        "homogeneous_flags": len(flag_sets) == 1,
        "homogeneous_identity": homogeneous_identity,
        "heterogeneous_identity_fields": heterogeneous_identity,
    }


def cache_topology_summary(sysfs: Path = Path("/sys/devices/system/cpu/cpu0/cache")) -> dict[str, Any]:
    """A level/type/size summary of cpu0's cache hierarchy; absence is reported, not hidden."""
    try:
        entries = sorted(sysfs.iterdir())
    except OSError as exc:
        return {"parse_error": f"cache sysfs unreadable: {exc}"}
    rows = []
    for entry in entries:
        if not entry.name.startswith("index"):
            continue
        row: dict[str, str] = {}
        for field in ("level", "type", "size", "shared_cpu_list"):
            try:
                row[field] = (entry / field).read_text().strip()
            except OSError:
                row[field] = "absent"
        rows.append(row)
    return {"cpu0_cache": rows}


def affinity_summary() -> dict[str, Any]:
    """Process CPU affinity facts, with absence represented rather than hidden."""
    sched_getaffinity = getattr(os, "sched_getaffinity", None)
    if sched_getaffinity is None:
        return {"parse_error": "sched_getaffinity unavailable on this platform"}
    try:
        cpus = sorted(sched_getaffinity(0))
    except OSError as exc:
        return {"parse_error": f"sched_getaffinity unavailable: {exc}"}
    return {
        "count": len(cpus),
        "cpus_sha256": hashlib.sha256(",".join(str(cpu) for cpu in cpus).encode()).hexdigest(),
        "exact_cpus_recorded": False,
    }


def cgroup_summary(path: Path = Path("/proc/self/cgroup")) -> dict[str, Any]:
    """Cgroup membership hashes. Paths can embed orchestration IDs, so only digests are kept."""
    try:
        lines = path.read_text().splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        return {"parse_error": f"/proc/self/cgroup unreadable: {exc}"}
    rows: list[dict[str, Any]] = []
    for line in lines:
        parts = line.split(":", 2)
        if len(parts) != 3:
            rows.append({"malformed_sha256": hashlib.sha256(line.encode()).hexdigest()})
            continue
        hierarchy, controllers, cgroup_path = parts
        rows.append({
            "hierarchy": hierarchy,
            "controllers": sorted(controller for controller in controllers.split(",") if controller),
            "path_sha256": hashlib.sha256(cgroup_path.encode()).hexdigest(),
            "path_recorded": False,
        })
    return {"entries": rows}


def numa_summary(sysfs: Path = Path("/sys/devices/system/node")) -> dict[str, Any]:
    """NUMA node CPU-list count/digests when sysfs exposes them; paths themselves stay out."""
    try:
        nodes = sorted(entry for entry in sysfs.iterdir() if entry.name.startswith("node"))
    except OSError as exc:
        return {"parse_error": f"NUMA sysfs unreadable: {exc}"}
    rows = []
    for node in nodes:
        try:
            cpulist = (node / "cpulist").read_text().strip()
        except (OSError, UnicodeDecodeError):
            cpulist = "absent"
        rows.append({
            "node": node.name,
            "cpulist_sha256": hashlib.sha256(cpulist.encode()).hexdigest(),
            "cpulist_recorded": False,
        })
    return {"nodes": rows, "node_count": len(rows)}


def host_fingerprint(
        cpuinfo_path: Path = Path("/proc/cpuinfo"),
        container_marker: Path = Path("/etc/cyclegraph-canonical-container.json")) -> dict[str, Any]:
    """The sanitized fingerprint record. Missing inputs are recorded as absent, never fatal."""
    try:
        cpu = parse_cpuinfo(cpuinfo_path.read_text())
    except OSError as exc:
        cpu = {"parse_error": f"/proc/cpuinfo unreadable: {exc}"}
    try:
        marker: Any = strict_json_loads_bytes(container_marker.read_bytes())
    except (OSError, StrictJsonError):
        marker = "absent"
    return {
        "schema_version": 2,
        "what_this_is": (
            "Sanitized host fingerprint for numerical-replication provenance: CPU vendor/family/"
            "model/stepping, microcode where visible, homogeneous/heterogeneous CPU identity, "
            "topology and cache summary, affinity/cgroup/NUMA facts where visible, kernel and "
            "the canonical container marker. Not proof of fixed hardware; a VM or translator "
            "controls what is visible here."),
        "cpu": cpu,
        "cache": cache_topology_summary(),
        "affinity": affinity_summary(),
        "cgroup": cgroup_summary(),
        "numa": numa_summary(),
        "kernel": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
        },
        "python": platform.python_version(),
        "canonical_container_marker": marker,
    }


def fingerprint_mismatches(expected: dict[str, Any], actual: dict[str, Any]) -> list[str]:
    """Identity-field mismatches between two fingerprints; used by machine-class refusal tests."""
    mismatches = []
    for field in ("vendor_id", "cpu_family", "model", "stepping"):
        before = expected.get("cpu", {}).get(field, "absent")
        after = actual.get("cpu", {}).get(field, "absent")
        if before != after:
            mismatches.append(f"cpu {field}: {before!r} vs {after!r}")
    return mismatches


def fingerprint_stability_mismatches(expected: dict[str, Any], actual: dict[str, Any]) -> list[str]:
    """Top-level start/end instability facts without exposing raw fingerprint values."""
    keys = sorted(set(expected) | set(actual))
    keys = [key for key in keys if key not in {"what_this_is"}]
    return [
        f"{key}: changed"
        for key in keys
        if expected.get(key, "absent") != actual.get(key, "absent")
    ]


def main() -> int:
    print(json.dumps(host_fingerprint(), indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
