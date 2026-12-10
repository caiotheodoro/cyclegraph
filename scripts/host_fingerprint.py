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
import platform
from pathlib import Path
from typing import Any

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
    return {
        **identity,
        "model_name": model_names[0] if len(model_names) == 1 else model_names,
        "processor_count": len(processors),
        "distinct_flag_sets": len(flag_sets),
        "flags_sha256": flags_digest,
        "siblings_values": siblings,
        "cpu_cores_values": cores,
        "homogeneous_flags": len(flag_sets) == 1,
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


def host_fingerprint(
        cpuinfo_path: Path = Path("/proc/cpuinfo"),
        container_marker: Path = Path("/etc/cyclegraph-canonical-container.json")) -> dict[str, Any]:
    """The sanitized fingerprint record. Missing inputs are recorded as absent, never fatal."""
    try:
        cpu = parse_cpuinfo(cpuinfo_path.read_text())
    except OSError as exc:
        cpu = {"parse_error": f"/proc/cpuinfo unreadable: {exc}"}
    try:
        marker: Any = json.loads(container_marker.read_text())
    except (OSError, json.JSONDecodeError):
        marker = "absent"
    return {
        "schema_version": 1,
        "what_this_is": (
            "Sanitized host fingerprint for numerical-replication provenance: CPU vendor/family/"
            "model/stepping, microcode where visible, topology and cache summary, kernel and the "
            "canonical container marker. Not proof of fixed hardware; a VM or translator controls "
            "what is visible here."),
        "cpu": cpu,
        "cache": cache_topology_summary(),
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


def main() -> int:
    print(json.dumps(host_fingerprint(), indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
