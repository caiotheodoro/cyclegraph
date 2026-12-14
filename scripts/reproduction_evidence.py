"""Machine-class evidence-object construction and write-once emission.

These records are evidence-custody provenance for the synthetic reproduction lanes. They
identify the immutable source commit/tree, the declared and locally observed container image
boundary, the canonical numerical environment, and the sanitized host fingerprint. They are
not scientific measurement outcomes and must not become a covert inventory of operator
environment variables, hostnames, paths, accounts, cloud instance identity, or secrets.
"""

from __future__ import annotations

import functools
import hashlib
import importlib.metadata
import json
import math
import os
import platform as platform
import re
import shutil
import secrets
import sys
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Mapping, cast

from artifact_io import StrictJsonError, atomic_write_text_once, strict_json_loads_bytes
from canonical_numeric_probes import (
    CONTRACT_RELATIVE_PATH,
    CONTRACT_SCHEMA_VERSION,
    CANONICAL_NUMERIC_PROBE_CONTRACT_SHA256 as GOVERNED_PROBE_CONTRACT_SHA256,
    exact_probe_json_equal,
    probe_entry_shape_failures,
)
from compare_flow_gain_semantic import SEMANTIC_CONTRACT_SHA256 as SEMANTIC_CONTRACT_SHA256
from compare_flow_gain_semantic import load_semantic_contract
from canonical_numeric_runtime import (
    CANONICAL_CONTAINER,
    CANONICAL_CONTRACT,
    CANONICAL_ENV,
    CANONICAL_CUSTODY_ENV,
    CANONICAL_PASSTHROUGH_ENV_KEYS,
    canonical_container_runtime_corroboration,
    canonical_environment_admission,
)
from host_fingerprint import fingerprint_stability_mismatches, host_fingerprint
from protected_outputs import PROTECTED
from raft_checkpoint import RAFT_CHECKPOINT_BYTES, RAFT_CHECKPOINT_NAME, RAFT_CHECKPOINT_SHA256

LOCAL_IMAGE_ID_ENV = "CYCLEGRAPH_REPRO_IMAGE_ID"
LOCAL_IMAGE_REPO_DIGESTS_ENV = "CYCLEGRAPH_REPRO_IMAGE_REPO_DIGESTS"
LOCAL_IMAGE_CONFIG_ENV = "CYCLEGRAPH_REPRO_IMAGE_CONFIG"
LOCAL_IMAGE_ROOTFS_ENV = "CYCLEGRAPH_REPRO_IMAGE_ROOTFS"
LOCAL_IMAGE_METADATA_ENV = "CYCLEGRAPH_REPRO_IMAGE_METADATA"
LOCAL_DOCKER_ENGINE_VERSION_ENV = "CYCLEGRAPH_REPRO_DOCKER_ENGINE_VERSION"

BYTE_REPRODUCTION_LANE = "machine-class-scoped byte reproduction"
SEMANTIC_REPLICATION_LANE = "machine-class-scoped semantic replication"


def stable_json_sha256(value: Any) -> str:
    """Digest of one canonical JSON serialization, for fixed environment identity."""
    encoded = json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def _entry_object_id(entries: Mapping[str, Mapping[str, str]], path: str) -> str:
    entry = entries.get(path)
    object_id = entry.get("object_id") if isinstance(entry, Mapping) else None
    return object_id if isinstance(object_id, str) else "absent"


CUSTODY_INPUT_BLOB_PATHS = (
    "Dockerfile.reproduce",
    "scripts/reproduce.py",
    "scripts/replicate_semantic.py",
    "scripts/measure_flow_gain_seeds.py",
    "scripts/raft_checkpoint.py",
    "scripts/canonical_numeric_runtime.py",
    "scripts/canonical_numeric_probe_contract.json",
    "scripts/reproduction_evidence.py",
    "scripts/host_fingerprint.py",
    "scripts/semantic_reproduction_contract.json",
    ".dockerignore",
    "pyproject.toml",
    "constraints.txt",
)


def custody_input_blobs(entries: Mapping[str, Mapping[str, str]]) -> dict[str, str]:
    """Exact blob identities of the custody-relevant inputs in one committed tree."""
    return {path: _entry_object_id(entries, path) for path in CUSTODY_INPUT_BLOB_PATHS}


def source_identity(source_tree: Any) -> dict[str, Any]:
    """Commit/tree identity plus exact custody-input blob identities for tree-like test doubles."""
    identity = cast(dict[str, Any], source_tree.identity())
    entries = cast(Mapping[str, Mapping[str, str]], source_tree.entries)
    identity["custody_input_blobs"] = custody_input_blobs(entries)
    return identity


def _valid_local_image_id(value: str | None) -> str:
    if (isinstance(value, str) and value.startswith("sha256:")
            and len(value) == len("sha256:") + 64
            and all(character in "0123456789abcdef" for character in value[len("sha256:"):])):
        return value
    return "absent"


def _repo_digests(value: str | None) -> list[str] | str:
    if not value:
        return []
    try:
        parsed = strict_json_loads_bytes(value.encode("utf-8", errors="surrogateescape"))
    except StrictJsonError:
        return "unparseable"
    if isinstance(parsed, list) and all(isinstance(item, str) for item in parsed):
        return parsed
    return "malformed"


def _json_env(value: str | None) -> Any:
    """Parse wrapper-supplied image metadata, retaining malformedness as typed evidence."""
    if value in (None, ""):
        return "absent"
    try:
        return strict_json_loads_bytes(value.encode("utf-8", errors="surrogateescape"))
    except StrictJsonError:
        return "unparseable"


def _digest_string(value: str) -> dict[str, Any]:
    encoded = value.encode("utf-8", errors="surrogateescape")
    return {"sha256": hashlib.sha256(encoded).hexdigest(), "bytes": len(encoded)}


def _sanitized_image_config(config: Any) -> Any:
    """Image-config identity without publishing environment, label, or arbitrary values.

    Only the redacted `Env`/`Labels` shapes and key-count/key-digest metadata are emitted.
    Other operator-controlled config keys are represented by the whole-config digest recorded
    beside this object, not copied into evidence. Exact value digests/lengths preserve
    machine-class identity while keeping values out of the emitted artifact.
    """
    if not isinstance(config, dict):
        return {
            "malformed_type": type(config).__name__,
            "value_redacted": True,
            "sensitive_values_redacted": True,
        }
    sanitized: dict[str, Any] = {
        "key_count": len(config),
        "keys_sha256": stable_json_sha256(sorted(str(key) for key in config)),
    }
    env = config.get("Env")
    if isinstance(env, list):
        rows: list[dict[str, Any]] = []
        for item in env:
            if not isinstance(item, str):
                rows.append({"malformed_type": type(item).__name__})
                continue
            key, separator, value = item.partition("=")
            if separator and key:
                row: dict[str, Any] = {"key": _digest_string(key)}
                row["value"] = _digest_string(value)
            else:
                row = {"key": "malformed", "entry": _digest_string(item)}
            rows.append(row)
        sanitized["Env"] = rows
    elif env is not None:
        sanitized["Env"] = {"malformed_type": type(env).__name__, "value_redacted": True}
    else:
        sanitized["Env"] = "absent"
    labels = config.get("Labels")
    if isinstance(labels, dict):
        entries: list[dict[str, Any]] = []
        for key, value in sorted(labels.items(), key=lambda item: str(item[0])):
            if isinstance(key, str) and key and isinstance(value, str):
                entries.append({"key": _digest_string(key), "value": _digest_string(value)})
            else:
                entries.append({"malformed_type": "label-entry", "value_redacted": True})
        sanitized["Labels"] = {"entries": entries}
    elif labels is not None:
        sanitized["Labels"] = {"malformed_type": type(labels).__name__, "value_redacted": True}
    else:
        sanitized["Labels"] = "absent"
    sanitized["sensitive_values_redacted"] = True
    return sanitized


def _projected_image_object(value: Any, admitted_keys: tuple[str, ...]) -> Any:
    """Project a Docker-inspect object to required identity keys and mark any extras.

    Unknown nested wrapper members may carry operator/host text, so they are never copied. A
    digest of their names is retained only as failure evidence that admission must reject.
    """
    if not isinstance(value, dict):
        return value
    projected = {key: value[key] for key in admitted_keys if key in value}
    extras = sorted(str(key) for key in value if key not in admitted_keys)
    if extras:
        projected["unexpected_key_count"] = len(extras)
        projected["unexpected_keys_sha256"] = stable_json_sha256(extras)
    return projected


def image_identity() -> dict[str, Any]:
    """Declared image boundary plus locally inspected immutable/config/rootfs identity."""
    config = _json_env(os.environ.get(LOCAL_IMAGE_CONFIG_ENV))
    rootfs = _projected_image_object(
        _json_env(os.environ.get(LOCAL_IMAGE_ROOTFS_ENV)), ("Type", "Layers"))
    metadata = _projected_image_object(
        _json_env(os.environ.get(LOCAL_IMAGE_METADATA_ENV)), ("LastTagTime",))
    docker_engine_version = _json_env(os.environ.get(LOCAL_DOCKER_ENGINE_VERSION_ENV))
    return {
        "declared_base_image": CANONICAL_CONTAINER["image"],
        "declared_platform": CANONICAL_CONTAINER["platform"],
        "declared_python": CANONICAL_CONTAINER["python"],
        "declared_glibc": CANONICAL_CONTAINER["glibc"],
        "local_image_id": _valid_local_image_id(os.environ.get(LOCAL_IMAGE_ID_ENV)),
        "local_image_repo_digests": _repo_digests(os.environ.get(LOCAL_IMAGE_REPO_DIGESTS_ENV)),
        "local_image_config": _sanitized_image_config(config),
        "local_image_rootfs": rootfs,
        "local_image_metadata": metadata,
        "local_docker_engine_version": docker_engine_version,
        "local_image_config_sha256": (
            stable_json_sha256(config) if isinstance(config, (dict, list)) else "absent"),
        "local_image_config_values_redacted": isinstance(config, dict),
        "local_image_rootfs_sha256": (
            stable_json_sha256(rootfs) if isinstance(rootfs, (dict, list)) else "absent"),
        "rootfs_diff_ids": (
            rootfs.get("diff_ids") if isinstance(rootfs, dict) and isinstance(rootfs.get("diff_ids"), list)
            else rootfs.get("Layers") if isinstance(rootfs, dict) and isinstance(rootfs.get("Layers"), list)
            else "absent"),
        "identity_boundary": (
            "The declared digest is the numerical operating-system input. local_image_id is "
            "the Docker image ID observed by the wrapper on this machine; a locally built tag "
            "commonly has no registry RepoDigest. Config and rootfs metadata are evidence of "
            "the image object launched by this lane, not independent proof that those bytes "
            "were built from the declared base or that the registry digest still names the "
            "same mutable reference."),
    }


def _package_wheel_identity(name: str) -> dict[str, Any]:
    """Distribution and wheel RECORD digests for one numerical dependency."""
    try:
        distribution = importlib.metadata.distribution(name)
    except importlib.metadata.PackageNotFoundError:
        return {"status": "absent"}
    record: dict[str, Any] = {
        "status": "pass",
        "version": distribution.version,
    }
    for filename in ("METADATA", "RECORD"):
        try:
            text = distribution.read_text(filename)
        except (FileNotFoundError, OSError, UnicodeDecodeError):
            text = None
        key = filename.lower()
        record[f"{key}_sha256"] = (
            hashlib.sha256(text.encode("utf-8")).hexdigest() if isinstance(text, str) else "absent")
    files = list(distribution.files or [])
    record["file_count"] = len(files)
    return record


def package_wheel_identities() -> dict[str, Any]:
    """Pinned wheel/package custody without dumping full file inventories into evidence."""
    return {
        name: _package_wheel_identity(name)
        for name in ("numpy", "opencv-python-headless", "torch", "torchvision")
    }


def _python_executable_sha256() -> str:
    try:
        executable = Path(sys.executable).resolve(strict=True)
        return hashlib.sha256(executable.read_bytes()).hexdigest()
    except (OSError, ValueError):
        return "unavailable"


def _executable_sha256(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        return "absent"
    try:
        return hashlib.sha256(Path(path).resolve(strict=True).read_bytes()).hexdigest()
    except (OSError, ValueError):
        return "unavailable"


def environment_identity() -> dict[str, Any]:
    """Fixed numerical environment and sanitized host identity, without ambient env capture."""
    corroboration = canonical_container_runtime_corroboration()
    return {
        "canonical_contract": CANONICAL_CONTRACT,
        "canonical_env": dict(sorted(CANONICAL_ENV.items())),
        "canonical_env_sha256": stable_json_sha256(dict(sorted(CANONICAL_ENV.items()))),
        "canonical_environment_admission": canonical_environment_admission(),
        "canonical_container_runtime_corroboration": corroboration,
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "python_executable_sha256": _python_executable_sha256(),
        "git_executable_sha256": _executable_sha256("git"),
        "package_wheel_identities": package_wheel_identities(),
        "host_fingerprint": host_fingerprint(),
        "ambient_environment_recorded": False,
        "environment_residuals": [
            "The Linux kernel and hypervisor remain outside the image boundary and are fingerprinted, not proven.",
            "Environment admission records digests/counts rather than values so accidental secrets are not published.",
            "The base-image digest cannot be independently proven from inside the running container.",
            "Python distributions are version-pinned and their installed metadata/RECORD digests are recorded, but upstream wheel bytes are not hash-locked in constraints.txt; package evidence is local-image provenance, not independent supply-chain proof.",
            "Heterogeneous exposed CPU identity is part of the machine-class evidence boundary; a pass on such a host is not evidence for a homogeneous CPU class.",
        ],
    }


def machine_class_evidence(
        lane: str,
        source_identity_value: Mapping[str, Any],
        what_this_is: str | None = None) -> dict[str, Any]:
    """The schema-bearing custody-evidence base shared by both reproduction lanes."""
    return {
        "schema_version": 2,
        "lane": lane,
        "what_this_is": what_this_is or (
            "Machine-class reproduction custody evidence for the synthetic flow-gain headline. "
            "It records source commit/tree/blob identity, container-image identity available to "
            "the lane, the fixed numerical environment, and a sanitized host fingerprint. It is "
            "not corpus evidence, not a scientific exposure result, and not arbitrary-host byte "
            "equality evidence."),
        "source_identity": dict(source_identity_value),
        "image_identity": image_identity(),
        "environment_identity": environment_identity(),
    }


def _sha256_hex(value: Any) -> bool:
    return (isinstance(value, str) and len(value) == 64
            and all(character in "0123456789abcdef" for character in value))


def _object_name(value: Any, object_format: str | None = None) -> bool:
    if not isinstance(value, str) or not all(
            character in "0123456789abcdef" for character in value):
        return False
    if object_format == "sha1":
        return len(value) == 40
    if object_format == "sha256":
        return len(value) == 64
    return len(value) in (40, 64)


def _image_sha256(value: Any) -> bool:
    return (isinstance(value, str) and value.startswith("sha256:")
            and _sha256_hex(value[len("sha256:"):]))


def _repo_digest(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    match = re.fullmatch(
        r"[a-z0-9]+(?:[._-][a-z0-9]+)*(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*)*"
        r"@sha256:[0-9a-f]{64}",
        value)
    return match is not None


SOURCE_IDENTITY_KEYS = frozenset({
    "commit",
    "tree",
    "object_format",
    "replacement_objects_disabled",
    "resolution_error",
    "custody_input_blobs",
})
IMAGE_IDENTITY_KEYS = frozenset({
    "declared_base_image",
    "declared_platform",
    "declared_python",
    "declared_glibc",
    "local_image_id",
    "local_image_repo_digests",
    "local_image_config",
    "local_image_rootfs",
    "local_image_metadata",
    "local_docker_engine_version",
    "local_image_config_sha256",
    "local_image_config_values_redacted",
    "local_image_rootfs_sha256",
    "rootfs_diff_ids",
    "identity_boundary",
})
ENVIRONMENT_IDENTITY_KEYS = frozenset({
    "canonical_contract",
    "canonical_env",
    "canonical_env_sha256",
    "canonical_environment_admission",
    "canonical_container_runtime_corroboration",
    "python_version",
    "python_implementation",
    "python_executable_sha256",
    "git_executable_sha256",
    "package_wheel_identities",
    "host_fingerprint",
    "ambient_environment_recorded",
    "environment_residuals",
})
ENVIRONMENT_ADMISSION_KEYS = frozenset({
    "closed_world",
    "admitted_passthrough_keys",
    "admitted_passthrough_values",
    "canonical_control_keys",
    "fixed_custody_control_keys",
    "dropped_parent_key_count",
    "dropped_parent_key_sha256",
    "unexpected_variables_propagated",
    "values_recorded",
})
CORROBORATION_KEYS = frozenset({
    "python",
    "glibc",
    "system",
    "machine",
    "mismatches",
    "corroborated_fields",
    "self_attested_residual_fields",
    "base_image_digest_independently_proven_inside_container",
})
MACHINE_EVIDENCE_BASE_KEYS = frozenset({
    "schema_version",
    "lane",
    "what_this_is",
    "source_identity",
    "image_identity",
    "environment_identity",
})
BYTE_REPRODUCTION_RECORD_KEYS = MACHINE_EVIDENCE_BASE_KEYS | frozenset({
    "independence",
    "machine_class_scope_only",
    "arbitrary_host_byte_equality_claimed",
    "scientific_or_exposure_claimed",
    "started_at_utc",
    "evidence_directory",
    "raw_logs_preserved",
    "environment_recorded",
    "host_fingerprint",
    "host_fingerprint_end",
    "host_fingerprint_stability",
    "input_tree_status",
    "postrun_input_tree_status",
    "raft_checkpoint_preflight",
    "input_custody",
    "baseline_protected_fingerprints",
    "extracted_protected_fingerprints",
    "reproduced_protected_fingerprints",
    "postrun_real_protected_fingerprints",
    "byte_comparison",
    "runtime_refusals",
    "commands",
    "verdict",
    "failures",
    "ended_at_utc",
    "duration_seconds",
})
SEMANTIC_REPLICATION_RECORD_KEYS = MACHINE_EVIDENCE_BASE_KEYS | frozenset({
    "decision",
    "host_fingerprint",
    "host_fingerprint_end",
    "host_fingerprint_stability",
    "input_tree_status",
    "raft_checkpoint_preflight",
    "input_custody",
    "contract_sha256",
    "contract_source",
    "torch_preflight",
    "probe_exact_contract_provenance",
    "semantic_comparisons",
    "downstream_byte_provenance",
    "downstream_consistency",
    "verdict",
    "failures",
})
SEMANTIC_COMPARISON_ARTIFACTS = frozenset({
    "results/flow_gain_seeds.json",
    "results/flow_gain_seed_intervals.json",
})
SEMANTIC_DERIVED_SPREAD_ARTIFACT = "results/flow_gain_seeds.json"
SEMANTIC_DOWNSTREAM_BYTE_PROVENANCE_KEYS = frozenset({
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
})
SEMANTIC_DIAGNOSTIC_CLASSIFICATION = (
    "exact numerical probe output-byte provenance; not a measurement value")
CANONICAL_NUMERIC_PROBE_CONTRACT_SHA256 = GOVERNED_PROBE_CONTRACT_SHA256
PACKAGE_IDENTITY_KEYS = frozenset({
    "numpy",
    "opencv-python-headless",
    "torch",
    "torchvision",
})
HOST_FINGERPRINT_KEYS = frozenset({
    "schema_version",
    "what_this_is",
    "cpu",
    "cache",
    "affinity",
    "cgroup",
    "numa",
    "kernel",
    "python",
    "canonical_container_marker",
})
CPU_IDENTITY_KEYS = frozenset({
    "vendor_id",
    "cpu_family",
    "model",
    "stepping",
    "microcode",
    "cache_size",
    "model_name",
    "processor_count",
    "distinct_flag_sets",
    "flags_sha256",
    "siblings_values",
    "cpu_cores_values",
    "homogeneous_flags",
    "homogeneous_identity",
    "heterogeneous_identity_fields",
})


def _host_fingerprint_failures(fingerprint: Mapping[str, Any]) -> list[str]:
    """Closed shape admission for the machine identity carried in passing evidence."""
    if set(fingerprint) != HOST_FINGERPRINT_KEYS:
        return ["machine-class evidence host fingerprint keys are incomplete"]
    failures: list[str] = []
    if not isinstance(fingerprint.get("what_this_is"), str) or not fingerprint.get("what_this_is"):
        failures.append("machine-class evidence host fingerprint boundary statement is absent")
    cpu = fingerprint.get("cpu")
    if not isinstance(cpu, dict) or set(cpu) != CPU_IDENTITY_KEYS:
        failures.append("machine-class evidence CPU identity is incomplete")
    else:
        for key in ("vendor_id", "cpu_family", "model", "stepping", "microcode", "cache_size"):
            if not isinstance(cpu.get(key), str) or not cpu.get(key):
                failures.append(f"machine-class evidence CPU {key} is absent")
        model_name = cpu.get("model_name")
        if ((not isinstance(model_name, str) or not model_name)
                and not (isinstance(model_name, list) and model_name
                         and all(isinstance(item, str) and item for item in model_name))):
            failures.append("machine-class evidence CPU model name is absent")
        for key in ("processor_count", "distinct_flag_sets"):
            if type(cpu.get(key)) is not int or cpu.get(key, 0) <= 0:
                failures.append(f"machine-class evidence CPU {key} is malformed")
        if (type(cpu.get("processor_count")) is int
                and type(cpu.get("distinct_flag_sets")) is int
                and cpu["distinct_flag_sets"] > cpu["processor_count"]):
            failures.append("machine-class evidence CPU distinct flag sets exceed the processor count")
        if not _sha256_hex(cpu.get("flags_sha256")):
            failures.append("machine-class evidence CPU flag digest is absent")
        for key in ("siblings_values", "cpu_cores_values"):
            if (not isinstance(cpu.get(key), list)
                    or not all(isinstance(item, str) for item in cpu[key])
                    or cpu[key] != sorted(set(cpu[key]))):
                failures.append(f"machine-class evidence CPU {key} is malformed")
            elif (type(cpu.get("processor_count")) is int
                    and len(cpu[key]) > cpu["processor_count"]):
                failures.append(f"machine-class evidence CPU {key} exceeds the processor count")
        if (cpu.get("homogeneous_identity") is True
                and not isinstance(cpu.get("model_name"), str)):
            failures.append("machine-class evidence homogeneous CPU identity carries ambiguous model names")
        if isinstance(model_name, list) and model_name != sorted(set(model_name)):
            failures.append("machine-class evidence CPU model-name list is malformed")
        elif (isinstance(model_name, list) and type(cpu.get("processor_count")) is int
                and len(model_name) > cpu["processor_count"]):
            failures.append("machine-class evidence CPU model-name list exceeds the processor count")
        for key in ("homogeneous_flags", "homogeneous_identity"):
            if type(cpu.get(key)) is not bool:
                failures.append(f"machine-class evidence CPU {key} is malformed")
        if (type(cpu.get("homogeneous_flags")) is bool
                and type(cpu.get("distinct_flag_sets")) is int
                and cpu["homogeneous_flags"] != (cpu["distinct_flag_sets"] == 1)):
            failures.append("machine-class evidence CPU flag homogeneity is internally inconsistent")
        heterogeneous = cpu.get("heterogeneous_identity_fields")
        allowed_heterogeneous = {
            "vendor_id", "cpu_family", "model", "stepping", "microcode", "cache_size",
        }
        if not isinstance(heterogeneous, dict):
            failures.append("machine-class evidence heterogeneous CPU identity is malformed")
        else:
            if any(key not in allowed_heterogeneous for key in heterogeneous):
                failures.append("machine-class evidence heterogeneous CPU identity has unexpected fields")
            for key, values in heterogeneous.items():
                if (not isinstance(values, list) or len(values) < 2
                        or values != sorted(set(values))
                        or not all(isinstance(item, str) and item for item in values)):
                    failures.append("machine-class evidence heterogeneous CPU identity values are malformed")
                    break
                if key in allowed_heterogeneous and cpu.get(key) not in values:
                    failures.append("machine-class evidence heterogeneous CPU identity omits the first processor value")
                    break
                if (type(cpu.get("processor_count")) is int
                        and len(values) > cpu["processor_count"]):
                    failures.append("machine-class evidence heterogeneous CPU identity exceeds the processor count")
                    break
            if cpu.get("homogeneous_identity") is True and heterogeneous:
                failures.append("machine-class evidence homogeneous CPU identity is inconsistent")
            if cpu.get("homogeneous_identity") is False and not heterogeneous:
                failures.append("machine-class evidence heterogeneous CPU identity is absent")
    cache = fingerprint.get("cache")
    if not isinstance(cache, dict) or set(cache) != {"cpu0_cache"}:
        failures.append("machine-class evidence cache topology is incomplete")
    else:
        rows = cache.get("cpu0_cache")
        if not isinstance(rows, list) or not rows:
            failures.append("machine-class evidence cache topology rows are absent")
        else:
            for row in rows:
                if (not isinstance(row, dict) or set(row) != {"level", "type", "size", "shared_cpu_list"}
                        or not all(isinstance(row.get(key), str) and row.get(key)
                                   for key in ("level", "type", "size", "shared_cpu_list"))):
                    failures.append("machine-class evidence cache topology row is malformed")
                    break
    affinity = fingerprint.get("affinity")
    if (not isinstance(affinity, dict)
            or set(affinity) != {"count", "cpus_sha256", "exact_cpus_recorded"}
            or type(affinity.get("count")) is not int or affinity.get("count", 0) <= 0
            or not _sha256_hex(affinity.get("cpus_sha256"))
            or affinity.get("exact_cpus_recorded") is not False):
        failures.append("machine-class evidence CPU affinity identity is incomplete")
    elif (isinstance(cpu, dict) and type(cpu.get("processor_count")) is int
            and affinity["count"] > cpu["processor_count"]):
        failures.append("machine-class evidence CPU affinity exceeds the visible processor count")
    cgroup = fingerprint.get("cgroup")
    if not isinstance(cgroup, dict) or set(cgroup) != {"entries"}:
        failures.append("machine-class evidence cgroup identity is incomplete")
    else:
        entries = cgroup.get("entries")
        if not isinstance(entries, list) or not entries:
            failures.append("machine-class evidence cgroup entries are absent")
        else:
            for row in entries:
                if (not isinstance(row, dict)
                        or set(row) != {"hierarchy", "controllers", "path_sha256", "path_recorded"}
                        or not isinstance(row.get("hierarchy"), str)
                        or not isinstance(row.get("controllers"), list)
                        or not all(isinstance(item, str) for item in row["controllers"])
                        or not _sha256_hex(row.get("path_sha256"))
                        or row.get("path_recorded") is not False):
                    failures.append("machine-class evidence cgroup entry is malformed")
                    break
    numa = fingerprint.get("numa")
    if (not isinstance(numa, dict) or set(numa) != {"nodes", "node_count"}
            or not isinstance(numa.get("nodes"), list)
            or type(numa.get("node_count")) is not int
            or numa.get("node_count") != len(numa.get("nodes", []))
            or numa.get("node_count", 0) <= 0):
        failures.append("machine-class evidence NUMA identity is incomplete")
    elif numa["nodes"]:
        for row in numa["nodes"]:
            if (not isinstance(row, dict)
                    or set(row) != {"node", "cpulist_sha256", "cpulist_recorded"}
                    or not isinstance(row.get("node"), str) or not row.get("node")
                    or not _sha256_hex(row.get("cpulist_sha256"))
                    or row.get("cpulist_recorded") is not False):
                failures.append("machine-class evidence NUMA entry is malformed")
                break
    kernel = fingerprint.get("kernel")
    if (not isinstance(kernel, dict) or set(kernel) != {"system", "release", "machine"}
            or not all(isinstance(kernel.get(key), str) and kernel.get(key)
                       for key in ("system", "release", "machine"))):
        failures.append("machine-class evidence kernel identity is incomplete")
    elif kernel.get("system") != "Linux" or kernel.get("machine") not in ("x86_64", "AMD64"):
        failures.append("machine-class evidence kernel identity is inconsistent with the canonical platform")
    if not isinstance(fingerprint.get("python"), str) or not fingerprint.get("python"):
        failures.append("machine-class evidence Python version is absent")
    elif fingerprint.get("python") != CANONICAL_CONTAINER["python"]:
        failures.append("machine-class evidence fingerprint Python version contradicts the canonical contract")
    marker = fingerprint.get("canonical_container_marker")
    if (not isinstance(marker, dict)
            or set(marker) != {"glibc", "image", "platform", "python"}
            or not all(isinstance(marker.get(key), str) and marker.get(key)
                       for key in ("glibc", "image", "platform", "python"))):
        failures.append("machine-class evidence canonical container marker is absent or malformed")
    elif any(marker.get(key) != CANONICAL_CONTAINER[key]
             for key in ("glibc", "image", "platform", "python")):
        failures.append("machine-class evidence canonical container marker contradicts the canonical contract")
    return failures


def _redacted_digest_shape(value: Any) -> bool:
    return (isinstance(value, dict) and set(value) == {"sha256", "bytes"}
            and _sha256_hex(value.get("sha256"))
            and type(value.get("bytes")) is int and value.get("bytes", -1) >= 0)


def _image_config_shape_failures(config: Mapping[str, Any]) -> list[str]:
    failures: list[str] = []
    allowed_keys = {"key_count", "keys_sha256", "Env", "Labels",
                    "sensitive_values_redacted", "malformed_type", "value_redacted"}
    if set(config) - allowed_keys:
        failures.append("machine-class evidence image config contains unexpected members")
    if "malformed_type" in config:
        failures.append("machine-class evidence image config is malformed")
    if type(config.get("key_count")) is not int or config.get("key_count", -1) < 0:
        failures.append("machine-class evidence image config key count is malformed")
    if not _sha256_hex(config.get("keys_sha256")):
        failures.append("machine-class evidence image config key digest is malformed")
    env = config.get("Env")
    if env == "absent":
        failures.append("machine-class evidence image config Env identity is absent")
    elif not isinstance(env, list) or not env:
        failures.append("machine-class evidence image config Env is malformed")
    else:
        for row in env:
            if not isinstance(row, dict) or "malformed_type" in row or set(row) != {"key", "value"}:
                failures.append("machine-class evidence image config Env entry is malformed")
                break
            digest = row.get("value")
            if not _redacted_digest_shape(row.get("key")) or not _redacted_digest_shape(digest):
                failures.append("machine-class evidence image config Env entry is not redacted")
                break
    labels = config.get("Labels")
    if labels != "absent":
        if (not isinstance(labels, dict) or set(labels) != {"entries"}
                or not isinstance(labels.get("entries"), list)):
            failures.append("machine-class evidence image config Labels is malformed")
        else:
            for row in labels["entries"]:
                if not isinstance(row, dict) or "malformed_type" in row or set(row) != {"key", "value"}:
                    failures.append("machine-class evidence image config label is malformed")
                    break
                if not _redacted_digest_shape(row.get("key")) or not _redacted_digest_shape(row.get("value")):
                    failures.append("machine-class evidence image config label is not redacted")
                    break
    return failures


def _unexpected_projection_failures(value: Mapping[str, Any], admitted_keys: tuple[str, ...],
                                    label: str) -> list[str]:
    allowed = set(admitted_keys) | {"unexpected_key_count", "unexpected_keys_sha256"}
    if set(value) - allowed:
        return [f"machine-class evidence {label} object keys are malformed"]
    if "unexpected_key_count" in value or "unexpected_keys_sha256" in value:
        return [f"machine-class evidence {label} object contains unexpected wrapper members"]
    return []


def _rootfs_shape_failures(rootfs: Mapping[str, Any]) -> list[str]:
    failures = _unexpected_projection_failures(rootfs, ("Type", "Layers"), "rootfs")
    if rootfs.get("Type") != "layers":
        failures.append("machine-class evidence rootfs type is absent or incorrect")
    layers = rootfs.get("Layers")
    if not isinstance(layers, list) or not layers or not all(_image_sha256(item) for item in layers):
        failures.append("machine-class evidence rootfs layer object is malformed")
    return failures


def _metadata_shape_failures(metadata: Mapping[str, Any]) -> list[str]:
    failures = _unexpected_projection_failures(metadata, ("LastTagTime",), "image metadata")
    if not isinstance(metadata.get("LastTagTime"), str) or not metadata.get("LastTagTime"):
        failures.append("machine-class evidence image metadata timestamp is absent")
    return failures


def _environment_admission_failures(admission: Mapping[str, Any]) -> list[str]:
    if set(admission) != ENVIRONMENT_ADMISSION_KEYS:
        return ["machine-class evidence canonical environment admission keys are incomplete"]
    failures: list[str] = []
    if admission.get("closed_world") is not True:
        failures.append("machine-class evidence closed-world environment admission is absent")
    if admission.get("unexpected_variables_propagated") is not False:
        failures.append("machine-class evidence admits unexpected environment propagation")
    if admission.get("values_recorded") is not False:
        failures.append("machine-class evidence records admitted environment values")
    for key in ("admitted_passthrough_keys", "canonical_control_keys", "fixed_custody_control_keys"):
        if (not isinstance(admission.get(key), list) or not all(
                isinstance(item, str) for item in admission[key])
                or admission[key] != sorted(set(admission[key]))):
            failures.append(f"machine-class evidence admission {key} is malformed")
    if admission.get("canonical_control_keys") != sorted(CANONICAL_ENV):
        failures.append("machine-class evidence canonical control key list is incorrect")
    if admission.get("fixed_custody_control_keys") != sorted(CANONICAL_CUSTODY_ENV):
        failures.append("machine-class evidence custody control key list is incorrect")
    values = admission.get("admitted_passthrough_values")
    passthrough_keys = admission.get("admitted_passthrough_keys")
    if (isinstance(passthrough_keys, list)
            and all(isinstance(item, str) for item in passthrough_keys)):
        if any(key not in CANONICAL_PASSTHROUGH_ENV_KEYS for key in passthrough_keys):
            failures.append("machine-class evidence admits a non-allowlisted passthrough variable")
        if isinstance(values, dict) and set(values) != set(passthrough_keys):
            failures.append("machine-class evidence admitted environment keys and digests disagree")
    if not isinstance(values, dict):
        failures.append("machine-class evidence admitted environment digests are malformed")
    else:
        for key, row in values.items():
            if (not isinstance(key, str) or key not in CANONICAL_PASSTHROUGH_ENV_KEYS
                    or not isinstance(row, dict) or set(row) != {"value_sha256", "value_bytes"}
                    or not _sha256_hex(row.get("value_sha256"))
                    or type(row.get("value_bytes")) is not int or row.get("value_bytes", -1) < 0):
                failures.append("machine-class evidence admitted environment digest row is malformed")
                break
    dropped_count = admission.get("dropped_parent_key_count")
    if type(dropped_count) is not int or dropped_count < 0:
        failures.append("machine-class evidence dropped environment count is malformed")
    dropped = admission.get("dropped_parent_key_sha256")
    if (not isinstance(dropped, list) or not all(_sha256_hex(item) for item in dropped)
            or dropped != sorted(set(dropped))):
        failures.append("machine-class evidence dropped environment digests are malformed")
    elif type(dropped_count) is int and dropped_count != len(dropped):
        failures.append("machine-class evidence dropped environment count and digests disagree")
    return failures


def _package_identity_failures(packages: Any) -> list[str]:
    if not isinstance(packages, dict) or set(packages) != PACKAGE_IDENTITY_KEYS:
        return ["machine-class evidence package identity keys are incomplete"]
    failures: list[str] = []
    pass_keys = {"status", "version", "metadata_sha256", "record_sha256", "file_count"}
    for name, row in packages.items():
        if not isinstance(row, dict) or row.get("status") not in ("pass", "absent"):
            failures.append(f"machine-class evidence package {name} status is malformed")
            continue
        expected_keys = pass_keys if row["status"] == "pass" else {"status"}
        if set(row) != expected_keys:
            failures.append(f"machine-class evidence package {name} keys are malformed")
            continue
        if row["status"] == "absent":
            failures.append(f"machine-class evidence package {name} is absent")
            continue
        if (not isinstance(row.get("version"), str) or not row["version"]
                or not _sha256_hex(row.get("metadata_sha256"))
                or not _sha256_hex(row.get("record_sha256"))
                or type(row.get("file_count")) is not int or row["file_count"] < 0):
            failures.append(f"machine-class evidence package {name} identity is incomplete")
    return failures


def _machine_json_value_failures(report: Mapping[str, Any]) -> list[str]:
    """Typed in-memory admission for values that must serialize as strict custody JSON."""
    problems: list[str] = []
    active: set[int] = set()
    heights: dict[int, int] = {}
    stack: list[tuple[Any, str, int, bool]] = [(report, "$", 0, False)]
    while stack:
        value, path, depth, exiting = stack.pop()
        if exiting:
            marker = id(value)
            active.discard(marker)
            if isinstance(value, (list, tuple)):
                children = list(value)
            elif isinstance(value, dict):
                children = list(value.values())
            else:
                children = []
            child_heights = [heights.get(id(child), 0) for child in children
                             if type(child) in (list, tuple, dict)]
            height = max(child_heights, default=0) + (1 if child_heights else 0)
            heights[marker] = height
            if depth + height >= 64:
                problems.append(f"machine-class evidence value at {path} exceeds the admission depth boundary")
            continue
        if value is None or type(value) in (str, bool):
            continue
        if type(value) is int:
            if abs(value) >= 10 ** 4300:
                problems.append(f"machine-class evidence integer at {path} exceeds the representable range")
            continue
        if type(value) is float:
            if not math.isfinite(value):
                problems.append(f"machine-class evidence number at {path} is not finite")
            continue
        if type(value) in (list, tuple, dict):
            marker = id(value)
            if marker in active:
                problems.append(f"machine-class evidence value at {path} is cyclic")
                continue
            if marker in heights:
                continue
            active.add(marker)
            stack.append((value, path, depth, True))
            if isinstance(value, (list, tuple)):
                children = list(enumerate(value))
            else:
                children = list(value.items())
            for key, child in reversed(list(children)):
                if isinstance(value, dict) and type(key) is not str:
                    problems.append(f"machine-class evidence object key at {path} is not a string")
                    continue
                child_path = f"{path}[{key!r}]" if isinstance(value, dict) else f"{path}[{key}]"
                stack.append((child, child_path, depth + 1, False))
            continue
        problems.append(f"machine-class evidence value at {path} is not a JSON value")
    if problems:
        return list(dict.fromkeys(problems[:12]))
    return []


def _finite_checked(value: Any) -> bool:
    """Whether a JSON number is finite without raising on huge integer conversion.

    Arbitrary-precision integers beyond float range are not finite machine-evidence
    numbers for custody purposes; they are rejected as typed validation failures rather
    than crashing the admission path.
    """
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _finite_nonnegative_number(value: Any) -> bool:
    return _finite_checked(value) and value >= 0


def _finite_nonnegative_float(value: Any) -> bool:
    return type(value) is float and math.isfinite(value) and value >= 0


def _utc_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.endswith("Z"):
        return None
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        return None
    if parsed.utcoffset() != timedelta(0):
        return None
    return parsed


def _relative_evidence_path(value: Any) -> bool:
    # NUL cannot appear in a Git tree filename (names are NUL-terminated in the
    # serialization), and lone surrogates cannot encode to filesystem bytes; either shape
    # is impossible committed-input custody rather than a valid path.
    if not isinstance(value, str) or not value or "\x00" in value:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    if value.startswith("/"):
        return False
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return False
    # The mandated extraction host is Linux: filesystem syscalls bound a single
    # pathname component to NAME_MAX (255 bytes) and the assembled target pathname to
    # PATH_MAX (4096 bytes) including the extraction-directory prefix. A custody path
    # that cannot be opened as the extraction target describes an impossible successful
    # execution of the custody mechanism, so the boundary is enforced here with a
    # conservative reserve for the temporary extraction prefix rather than at write
    # time where the failure would be silent.
    encoded = value.encode("utf-8")
    if len(encoded) > 3900:
        return False
    if any(len(part.encode("utf-8")) > 255 for part in parts):
        return False
    return True


def _validate_raft_preflight(value: Any) -> list[str]:
    keys = {
        "acquisition_boundary", "actual_bytes", "actual_sha256", "checkpoint_location",
        "checkpoint_name", "expected_artifact_sha256", "registered_bytes", "registered_sha256",
        "sha256_computed", "status", "verified_before_model_construction",
    }
    if not isinstance(value, dict) or set(value) != keys:
        return ["machine-class evidence RAFT checkpoint preflight keys are incomplete"]
    failures: list[str] = []
    if value.get("status") != "pass":
        failures.append("machine-class evidence RAFT checkpoint preflight is not a pass")
    if value.get("verified_before_model_construction") is not True:
        failures.append("machine-class evidence RAFT checkpoint was not verified before model construction")
    if value.get("sha256_computed") is not True:
        failures.append("machine-class evidence RAFT checkpoint digest was not computed")
    if value.get("checkpoint_name") != RAFT_CHECKPOINT_NAME:
        failures.append("machine-class evidence RAFT checkpoint name is incorrect")
    for key in ("registered_bytes", "actual_bytes"):
        if type(value.get(key)) is not int or value.get(key) != RAFT_CHECKPOINT_BYTES:
            failures.append("machine-class evidence RAFT checkpoint byte count is incorrect")
    for key in ("registered_sha256", "actual_sha256", "expected_artifact_sha256"):
        if value.get(key) != RAFT_CHECKPOINT_SHA256:
            failures.append("machine-class evidence RAFT checkpoint digest is incorrect")
    for key in ("checkpoint_location", "acquisition_boundary"):
        if not isinstance(value.get(key), str) or not value.get(key):
            failures.append(f"machine-class evidence RAFT checkpoint {key} is absent")
    return failures


def reconstructed_git_tree_object_id(entries: Iterable[Mapping[str, Any]], object_format: Any) -> str | None:
    """Reconstruct the root Git tree object ID claimed by regular-file custody entries.

    This is pure content-address verification: no mutable repository, object database or Git
    executable is trusted. It returns ``None`` when the entries cannot form a valid regular-
    file-only Git tree (including a file/directory path conflict).
    """
    if not isinstance(object_format, str) or object_format not in ("sha1", "sha256"):
        return None

    def object_id(payload: bytes) -> str:
        digest = hashlib.new(object_format)
        digest.update(f"tree {len(payload)}\0".encode("ascii") + payload)
        return digest.hexdigest()

    root: dict[bytes, object] = {}
    for entry in entries:
        path = entry.get("path")
        mode = entry.get("git_mode")
        object_hex = entry.get("git_object_id")
        if (not isinstance(path, str) or mode not in ("100644", "100755")
                or not _object_name(object_hex, object_format)):
            return None
        if "\x00" in path:
            return None
        try:
            parts = [os.fsencode(part) for part in path.split("/")]
        except UnicodeEncodeError:
            return None
        if any(not part or part in (b".", b"..") for part in parts):
            return None
        node = root
        for directory in parts[:-1]:
            child = node.setdefault(directory, {})
            if not isinstance(child, dict):
                return None
            node = child
        leaf = parts[-1]
        if leaf in node:
            return None
        node[leaf] = (str(mode), str(object_hex))

    def tree_id(node: dict[bytes, object]) -> str | None:
        rows: list[tuple[bytes, bytes, bytes]] = []
        for name, child in node.items():
            if isinstance(child, dict):
                child_id = tree_id(child)
                if child_id is None:
                    return None
                mode_raw = b"40000"
                object_raw = bytes.fromhex(child_id)
                sort_name = name + b"/"
            else:
                if type(child) is not tuple or len(child) != 2:
                    return None
                mode_text, object_hex = child
                mode_raw = mode_text.encode("ascii")
                object_raw = bytes.fromhex(object_hex)
                sort_name = name
            rows.append((sort_name, mode_raw, name + b"\0" + object_raw))
        payload = b"".join(mode_raw + b" " + suffix
                           for _sort, mode_raw, suffix in sorted(rows))
        return object_id(payload)

    try:
        return tree_id(root)
    except RecursionError:
        return None


def _validate_input_custody(value: Any, source: Mapping[str, Any]) -> list[str]:
    keys = {
        "archive_bytes", "archive_sha256", "blob_object_hashes_verified", "entries",
        "head_commit", "head_revision", "head_tree", "input_manifest_sha256", "method",
        "object_format", "replacement_objects_disabled", "tracked_file_count",
        "untracked_files_copied", "working_tree_bytes_copied",
    }
    if not isinstance(value, dict) or set(value) != keys:
        return ["machine-class evidence input custody keys are incomplete"]
    failures: list[str] = []
    object_format = source.get("object_format")
    if value.get("object_format") != object_format:
        failures.append("machine-class evidence input custody object format disagrees with source identity")
    for key in ("head_revision", "head_commit"):
        if (type(value.get(key)) is not str or type(source.get("commit")) is not str
                or value.get(key) != source.get("commit")):
            failures.append(f"machine-class evidence input custody {key} disagrees with source identity")
    if (type(value.get("head_tree")) is not str or type(source.get("tree")) is not str
            or value.get("head_tree") != source.get("tree")):
        failures.append("machine-class evidence input custody tree disagrees with source identity")
    if value.get("replacement_objects_disabled") is not True:
        failures.append("machine-class evidence input custody does not record replace-object isolation")
    if value.get("blob_object_hashes_verified") is not True:
        failures.append("machine-class evidence input custody does not verify blob object identity")
    if value.get("working_tree_bytes_copied") is not False:
        failures.append("machine-class evidence input custody may include mutable working-tree bytes")
    if value.get("untracked_files_copied") is not False:
        failures.append("machine-class evidence input custody may include untracked bytes")
    if not _sha256_hex(value.get("archive_sha256")):
        failures.append("machine-class evidence input archive digest is malformed")
    if type(value.get("archive_bytes")) is not int or value.get("archive_bytes", 0) <= 0:
        failures.append("machine-class evidence input archive byte count is malformed")
    if not isinstance(value.get("method"), str) or not value.get("method"):
        failures.append("machine-class evidence input custody method is absent")
    entries = value.get("entries")
    if not isinstance(entries, list) or not entries:
        failures.append("machine-class evidence input custody entries are absent")
        entries = []
    if type(value.get("tracked_file_count")) is not int or value.get("tracked_file_count") != len(entries):
        failures.append("machine-class evidence input custody tracked count disagrees with entries")
    entry_keys = {
        "archive_mode", "git_mode", "git_object_id", "mode", "object_hash_verified",
        "path", "sha256", "size",
    }
    paths: list[str] = []
    entry_object_ids: dict[str, Any] = {}
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict) or set(entry) != entry_keys:
            failures.append("machine-class evidence input custody entry keys are incomplete")
            break
        path = entry.get("path")
        if not isinstance(path, str) or not _relative_evidence_path(path):
            failures.append("machine-class evidence input custody entry path is unsafe")
            break
        paths.append(path)
        entry_object_ids[path] = entry.get("git_object_id")
        if not _sha256_hex(entry.get("sha256")):
            failures.append("machine-class evidence input custody entry sha256 is malformed")
            break
        if type(entry.get("size")) is not int or entry.get("size", -1) < 0:
            failures.append("machine-class evidence input custody entry size is malformed")
            break
        if not _object_name(entry.get("git_object_id"), object_format):
            failures.append("machine-class evidence input custody entry object identity is malformed")
            break
        if entry.get("git_mode") not in ("100644", "100755"):
            failures.append("machine-class evidence input custody entry Git mode is malformed")
            break
        modes_valid = True
        for key in ("mode", "archive_mode"):
            if not isinstance(entry.get(key), str) or re.fullmatch(r"[0-7]{4}", entry[key]) is None:
                failures.append("machine-class evidence input custody entry mode is malformed")
                modes_valid = False
                break
        if not modes_valid:
            break
        expected_executable = entry.get("git_mode") == "100755"
        expected_mode = "0755" if expected_executable else "0644"
        archive_mode = int(str(entry["archive_mode"]), 8)
        if (entry.get("mode") != expected_mode
                or bool(archive_mode & 0o111) != expected_executable):
            failures.append("machine-class evidence input custody entry modes are internally inconsistent")
            break
        if entry.get("object_hash_verified") is not True:
            failures.append("machine-class evidence input custody entry blob object is unverified")
            break
    else:
        if paths != sorted(paths) or len(paths) != len(set(paths)):
            failures.append("machine-class evidence input custody entry paths are not sorted distinct paths")
        try:
            manifest_payload = json.dumps(entries, sort_keys=True, separators=(",", ":"))
        except (TypeError, ValueError):
            failures.append("machine-class evidence input custody manifest does not serialize")
        else:
            if value.get("input_manifest_sha256") != hashlib.sha256(manifest_payload.encode()).hexdigest():
                failures.append("machine-class evidence input custody manifest digest does not recompute")
        try:
            reconstructed_tree = reconstructed_git_tree_object_id(entries, object_format)
        except RecursionError:
            reconstructed_tree = None
        if reconstructed_tree is None:
            failures.append("machine-class evidence input custody entries cannot reconstruct a regular-file Git tree")
        elif reconstructed_tree != value.get("head_tree"):
            failures.append("machine-class evidence input custody entries do not reconstruct the claimed head tree")
    custody_blobs = source.get("custody_input_blobs")
    if isinstance(custody_blobs, dict):
        for custody_path, expected_object_id in custody_blobs.items():
            if custody_path not in entry_object_ids:
                failures.append("machine-class evidence input custody omits a custody-input blob path")
                break
            if entry_object_ids[custody_path] != expected_object_id:
                failures.append("machine-class evidence input custody object identity disagrees with source identity")
                break
    return failures


def _validate_input_tree_status(value: Any, lane: str) -> list[str]:
    byte_keys = {"problems", "staged_changes_refused", "strict_clean_tree_required",
                 "untracked_nonignored_files_refused"}
    semantic_keys = byte_keys | {"source_input_resolution_error"}
    keys = semantic_keys if lane == SEMANTIC_REPLICATION_LANE else byte_keys
    if not isinstance(value, dict) or set(value) != keys:
        return ["machine-class evidence input tree status keys are incomplete"]
    failures: list[str] = []
    if value.get("problems") != []:
        failures.append("machine-class evidence pass carries input tree problems")
    for key in ("staged_changes_refused", "strict_clean_tree_required", "untracked_nonignored_files_refused"):
        if value.get(key) is not True:
            failures.append("machine-class evidence input tree refusal boundary is absent")
    if lane == SEMANTIC_REPLICATION_LANE and value.get("source_input_resolution_error") is not None:
        failures.append("machine-class evidence pass carries a semantic input-resolution error")
    return failures


def _validate_protected_fingerprints(value: Any, label: str) -> list[str]:
    if not isinstance(value, dict) or set(value) != set(PROTECTED):
        return [f"machine-class evidence {label} protected artifact keys are incomplete"]
    for fingerprint in value.values():
        if (not isinstance(fingerprint, (list, tuple)) or len(fingerprint) != 2
                or not _sha256_hex(fingerprint[0])
                or type(fingerprint[1]) is not int or fingerprint[1] < 0):
            return [f"machine-class evidence {label} protected artifact fingerprint is malformed"]
    return []


def _validate_command_rows(value: Any) -> list[str]:
    if not isinstance(value, list) or not value:
        return ["machine-class evidence command rows are absent"]
    row_keys = {
        "argv", "cwd", "duration_seconds", "environment_not_recorded_reason",
        "environment_recorded", "exit_code", "started_at_utc", "stderr_log", "stdout_log",
    }
    log_keys = {"bytes", "path", "sha256"}
    log_identities: dict[str, tuple[int, str]] = {}
    for row in value:
        if not isinstance(row, dict) or set(row) != row_keys:
            return ["machine-class evidence command row keys are incomplete"]
        if (not isinstance(row.get("argv"), list) or not row["argv"]
                or not all(isinstance(item, str) and item for item in row["argv"])):
            return ["machine-class evidence command argv is malformed"]
        if type(row.get("exit_code")) is not int or row.get("exit_code") != 0:
            return ["machine-class evidence pass carries a failed command"]
        if row.get("environment_recorded") is not False:
            return ["machine-class evidence command environment was recorded"]
        if not _finite_nonnegative_float(row.get("duration_seconds")):
            return ["machine-class evidence command duration is malformed"]
        for key in ("cwd", "environment_not_recorded_reason"):
            if not isinstance(row.get(key), str) or not row.get(key):
                return ["machine-class evidence command metadata is absent"]
        if _utc_timestamp(row.get("started_at_utc")) is None:
            return ["machine-class evidence command start timestamp is malformed"]
        for key in ("stderr_log", "stdout_log"):
            log = row.get(key)
            if (not isinstance(log, dict) or set(log) != log_keys
                    or type(log.get("bytes")) is not int or log.get("bytes", -1) < 0
                    or not _sha256_hex(log.get("sha256"))
                    or not _relative_evidence_path(log.get("path"))):
                return ["machine-class evidence command log custody is malformed"]
        stdout_log = row["stdout_log"]
        stderr_log = row["stderr_log"]
        if (stdout_log["path"] == stderr_log["path"]
                and (stdout_log["bytes"] != stderr_log["bytes"]
                     or stdout_log["sha256"] != stderr_log["sha256"])):
            return ["machine-class evidence command log custody is internally inconsistent"]
        for log in (stdout_log, stderr_log):
            identity = (log["bytes"], log["sha256"])
            prior = log_identities.setdefault(log["path"], identity)
            if prior != identity:
                return ["machine-class evidence command log custody is internally inconsistent"]
            if (log["bytes"] == 0 and log["sha256"] !=
                    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"):
                return ["machine-class evidence command log custody is internally inconsistent"]
    return []


def _validate_byte_lane_details(report: Mapping[str, Any], source: Mapping[str, Any]) -> list[str]:
    failures: list[str] = []
    for key in ("evidence_directory", "independence"):
        if not isinstance(report.get(key), str) or not report.get(key):
            failures.append(f"machine-class evidence byte-lane {key} is absent")
    started = _utc_timestamp(report.get("started_at_utc"))
    ended = _utc_timestamp(report.get("ended_at_utc"))
    elapsed_seconds: float | None = None
    if started is None or ended is None:
        failures.append("machine-class evidence byte-lane timestamps are malformed")
    elif ended < started:
        failures.append("machine-class evidence byte-lane end precedes start")
    else:
        elapsed_seconds = (ended - started).total_seconds()
    if not _finite_nonnegative_float(report.get("duration_seconds")):
        failures.append("machine-class evidence byte-lane duration is malformed")
    elif elapsed_seconds is not None and abs(float(report["duration_seconds"]) - elapsed_seconds) > 1.0:
        failures.append("machine-class evidence byte-lane duration is inconsistent with its timestamps")
    failures.extend(_validate_input_tree_status(report.get("input_tree_status"), BYTE_REPRODUCTION_LANE))
    postrun = report.get("postrun_input_tree_status")
    if (not isinstance(postrun, dict)
            or set(postrun) != {"head_matches_extracted_input", "head_revision", "problems"}):
        failures.append("machine-class evidence postrun input tree keys are incomplete")
    else:
        if postrun.get("head_matches_extracted_input") is not True:
            failures.append("machine-class evidence postrun input head no longer matches measurement input")
        if postrun.get("head_revision") != source.get("commit"):
            failures.append("machine-class evidence postrun input head disagrees with source identity")
        if postrun.get("problems") != []:
            failures.append("machine-class evidence pass carries postrun input problems")
    failures.extend(_validate_raft_preflight(report.get("raft_checkpoint_preflight")))
    failures.extend(_validate_input_custody(report.get("input_custody"), source))
    fingerprint_keys = (
        "baseline_protected_fingerprints", "extracted_protected_fingerprints",
        "reproduced_protected_fingerprints", "postrun_real_protected_fingerprints")
    maps: list[Any] = []
    for key in fingerprint_keys:
        failures.extend(_validate_protected_fingerprints(report.get(key), key))
        maps.append(report.get(key))
    if all(isinstance(item, dict) for item in maps) and len({json.dumps(item, sort_keys=True) for item in maps}) != 1:
        failures.append("machine-class evidence protected artifact fingerprints are inconsistent")
    comparison = report.get("byte_comparison")
    if (not isinstance(comparison, dict)
            or set(comparison) != {"byte_equal", "comparison", "protected_mismatches"}):
        failures.append("machine-class evidence byte comparison keys are incomplete")
    else:
        if comparison.get("byte_equal") is not True:
            failures.append("machine-class evidence byte comparison is not exact")
        if comparison.get("protected_mismatches") != []:
            failures.append("machine-class evidence byte comparison carries protected mismatches")
        if not isinstance(comparison.get("comparison"), str) or not comparison.get("comparison"):
            failures.append("machine-class evidence byte comparison method is absent")
    if report.get("runtime_refusals") != []:
        failures.append("machine-class evidence byte-lane pass carries runtime refusals")
    failures.extend(_validate_command_rows(report.get("commands")))
    commands = report.get("commands")
    if isinstance(commands, list) and started is not None and ended is not None:
        previous_started: datetime | None = None
        for row in commands:
            if not isinstance(row, dict):
                break
            command_started = _utc_timestamp(row.get("started_at_utc"))
            if command_started is not None and not (started <= command_started <= ended):
                failures.append("machine-class evidence command timestamp lies outside the lane execution span")
                break
            if command_started is not None and previous_started is not None and command_started < previous_started:
                failures.append("machine-class evidence command timestamps are not in execution order")
                break
            if command_started is not None:
                previous_started = command_started
            command_duration = row.get("duration_seconds")
            if command_started is not None and _finite_nonnegative_float(command_duration):
                # Huge finite durations overflow timedelta conversion; a duration that
                # large necessarily extends beyond any real lane execution span, so it is
                # typed rejection evidence rather than an admission crash.
                try:
                    command_end = command_started + timedelta(
                        seconds=float(cast(int | float, command_duration)))
                    overflows = False
                except OverflowError:
                    overflows = True
                if overflows or command_end > ended + timedelta(seconds=1.0):
                    failures.append("machine-class evidence command duration extends beyond the lane execution span")
                    break
    return failures


def _finite_number(value: Any) -> bool:
    return _finite_checked(value)


def _semantic_movement_decimal_difference(value: Mapping[str, Any]) -> Decimal | None:
    """The exact decimal movement whose ordering the pinned semantic contract governs."""
    try:
        return abs(Decimal(str(value["reference"])) - Decimal(str(value["regenerated"])))
    except (InvalidOperation, ValueError, OverflowError, KeyError, TypeError):
        return None


def _valid_semantic_movement_row(value: Any) -> bool:
    if not isinstance(value, dict) or set(value) != {
            "abs_difference", "json_path", "reference", "regenerated", "tolerance"}:
        return False
    if not (isinstance(value.get("json_path"), str) and bool(value.get("json_path"))
            and _finite_number(value.get("reference"))
            and _finite_number(value.get("regenerated"))
            and type(value.get("reference")) is type(value.get("regenerated"))
            and type(value.get("abs_difference")) is float
            and _finite_nonnegative_number(value.get("abs_difference"))
            and _finite_nonnegative_number(value.get("tolerance"))):
        return False
    try:
        expected_difference = float(abs(
            Decimal(str(value["reference"])) - Decimal(str(value["regenerated"]))))
    except (InvalidOperation, ValueError, OverflowError):
        return False
    return value.get("abs_difference") == expected_difference


def _valid_semantic_diagnostic_row(value: Any, *, artifact_required: bool) -> bool:
    keys = {"classification", "json_path", "justification", "reference", "regenerated"}
    if artifact_required:
        keys |= {"artifact"}
    if not isinstance(value, dict) or set(value) != keys:
        return False
    if artifact_required and value.get("artifact") not in SEMANTIC_COMPARISON_ARTIFACTS:
        return False
    return (isinstance(value.get("json_path"), str) and bool(value.get("json_path"))
            and _sha256_hex(value.get("reference"))
            and _sha256_hex(value.get("regenerated"))
            and value.get("reference") != value.get("regenerated")
            and value.get("classification") == SEMANTIC_DIAGNOSTIC_CLASSIFICATION
            and isinstance(value.get("justification"), str) and bool(value.get("justification")))


def _valid_probe_output_mismatch_rows(value: Any) -> bool:
    """Exact well-formed numerical-output-only probe mismatch row shape."""
    if not isinstance(value, list):
        return False
    for row in value:
        if (not isinstance(row, dict)
                or set(row) != {"actual", "expected", "key", "probe"}
                or row.get("key") != "output_sha256"
                or row.get("probe") != "torch_kernels"
                or not _sha256_hex(row.get("expected"))
                or not _sha256_hex(row.get("actual"))
                or row.get("expected") == row.get("actual")):
            return False
    return True


@functools.lru_cache(maxsize=1)
def _canonical_torch_probe_reference() -> dict[str, Any] | None:
    """The pinned contract's torch reference entry, or None when custody input is unavailable."""
    path = Path(__file__).resolve().parent / "canonical_numeric_probe_contract.json"
    try:
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != CANONICAL_NUMERIC_PROBE_CONTRACT_SHA256:
            return None
        contract = strict_json_loads_bytes(raw)
    except (OSError, StrictJsonError):
        return None
    if not isinstance(contract, dict):
        return None
    probes = contract.get("probes")
    entry = probes.get("torch_kernels") if isinstance(probes, dict) else None
    reference = {"torch_kernels": entry}
    if probe_entry_shape_failures(reference, "canonical torch probe contract"):
        return None
    return cast(dict[str, Any], entry)


@functools.lru_cache(maxsize=1)
def _semantic_contract_reference() -> dict[str, Any] | None:
    """The pinned semantic contract object used to validate producer row provenance."""
    path = Path(__file__).resolve().parent / "semantic_reproduction_contract.json"
    try:
        contract, digest = load_semantic_contract(path)
    except Exception:
        return None
    if digest != SEMANTIC_CONTRACT_SHA256:
        return None
    return contract


def _contract_pattern_matches(pattern: str, path: str) -> bool:
    pattern_parts = pattern.split("/")
    path_parts = path.split("/")
    return (len(pattern_parts) == len(path_parts)
            and all(star == "*" or star == part
                    for star, part in zip(pattern_parts, path_parts, strict=True)))


def _semantic_contract_rule(contract: Mapping[str, Any], artifact_path: str, json_path: str) -> Mapping[str, Any] | None:
    artifacts = contract.get("artifacts")
    spec = artifacts.get(artifact_path) if isinstance(artifacts, Mapping) else None
    if not isinstance(spec, Mapping):
        return None
    rules = spec.get("rules")
    if isinstance(rules, list):
        for rule in rules:
            if (isinstance(rule, Mapping) and isinstance(rule.get("pattern"), str)
                    and _contract_pattern_matches(rule["pattern"], json_path)):
                return rule
    default = spec.get("default_rule")
    return default if isinstance(default, Mapping) else None


def _validate_semantic_contract_custody_binding(report: Mapping[str, Any]) -> list[str]:
    """Cross-bind governed contract custody-entry digests to the asserted contract pins.

    Input custody and contract provenance are validated separately; this closes the seam where
    a record simultaneously asserts the governed digest and records different committed-input
    bytes at the contract's own path. Missing or malformed objects are reported by the shape
    validators, so this check stays quiet unless the shapes are present.
    """
    custody = report.get("input_custody")
    if not isinstance(custody, dict) or not isinstance(custody.get("entries"), list):
        return []
    digests: dict[str, Any] = {}
    for entry in custody["entries"]:
        if isinstance(entry, dict) and type(entry.get("path")) is str:
            digests[entry["path"]] = entry.get("sha256")
    torch_preflight = report.get("torch_preflight")
    canonical = (torch_preflight.get("contract_sha256")
                 if isinstance(torch_preflight, dict) else None)
    pairs = (
        ("scripts/semantic_reproduction_contract.json",
         report.get("contract_sha256"), SEMANTIC_CONTRACT_SHA256),
        ("scripts/canonical_numeric_probe_contract.json",
         canonical, CANONICAL_NUMERIC_PROBE_CONTRACT_SHA256),
    )
    failures: list[str] = []
    for path, asserted, pin in pairs:
        if asserted != pin:
            continue
        recorded = digests.get(path)
        if recorded is None:
            failures.append(
                "machine-class evidence semantic input custody lacks the governed contract path")
        elif recorded != pin:
            failures.append(
                "machine-class evidence semantic input custody contract digest "
                "disagrees with the asserted governed pin")
    return failures


def _validate_semantic_lane_details(report: Mapping[str, Any], source: Mapping[str, Any]) -> list[str]:
    failures: list[str] = []
    if not _sha256_hex(report.get("contract_sha256")):
        failures.append("machine-class evidence semantic contract digest is malformed")
    elif report.get("contract_sha256") != SEMANTIC_CONTRACT_SHA256:
        failures.append("machine-class evidence semantic contract digest is not the governed pin")
    if report.get("contract_source") != "committed-input extraction":
        failures.append("machine-class evidence semantic contract source is not committed input")
    if not isinstance(report.get("decision"), str) or not report.get("decision"):
        failures.append("machine-class evidence semantic decision provenance is absent")
    failures.extend(_validate_input_tree_status(report.get("input_tree_status"), SEMANTIC_REPLICATION_LANE))
    failures.extend(_validate_raft_preflight(report.get("raft_checkpoint_preflight")))
    failures.extend(_validate_input_custody(report.get("input_custody"), source))
    failures.extend(_validate_semantic_contract_custody_binding(report))

    torch_preflight = report.get("torch_preflight")
    torch_keys = {
        "contract_sha256", "exact_contract", "host_fingerprint", "schema_version",
        "torch_component_diagnostics", "torch_probe_manifest", "torch_version", "verdict",
        "what_this_is",
    }
    torch_preflight_verdict: Any = None
    exact_match_value: Any = None
    exact_mismatch_rows: Any = None
    exact_rows_well_formed = False
    actual_torch_probe_entry: Any = None
    artifact_diagnostics_copy: Any = None
    artifact_diagnostics_copy_well_formed = False
    if not isinstance(torch_preflight, dict) or set(torch_preflight) != torch_keys:
        failures.append("machine-class evidence semantic torch preflight keys are incomplete")
    else:
        torch_preflight_verdict = torch_preflight.get("verdict")
        if torch_preflight_verdict not in ("pass", "proceed-with-exact-mismatch"):
            failures.append("machine-class evidence semantic torch preflight verdict is malformed")
        if not _sha256_hex(torch_preflight.get("contract_sha256")):
            failures.append("machine-class evidence semantic torch contract digest is malformed")
        elif torch_preflight.get("contract_sha256") != CANONICAL_NUMERIC_PROBE_CONTRACT_SHA256:
            failures.append("machine-class evidence semantic torch contract digest is not the governed pin")
        if type(torch_preflight.get("schema_version")) is not int or torch_preflight.get("schema_version") != 1:
            failures.append("machine-class evidence semantic torch schema version is incorrect")
        if not isinstance(torch_preflight.get("what_this_is"), str) or not torch_preflight.get("what_this_is"):
            failures.append("machine-class evidence semantic torch boundary statement is absent")
        if not isinstance(torch_preflight.get("torch_version"), str) or not torch_preflight.get("torch_version"):
            failures.append("machine-class evidence semantic torch version is absent")
        manifest = torch_preflight.get("torch_probe_manifest")
        if (not isinstance(manifest, dict)
                or set(manifest) != {"contract_path", "contract_sha256", "probes", "schema_version"}):
            failures.append("machine-class evidence semantic torch probe manifest keys are incomplete")
        else:
            if manifest.get("contract_path") != CONTRACT_RELATIVE_PATH:
                failures.append("machine-class evidence semantic torch probe contract path is incorrect")
            if not _sha256_hex(manifest.get("contract_sha256")):
                failures.append("machine-class evidence semantic torch probe contract digest is malformed")
            elif (_sha256_hex(torch_preflight.get("contract_sha256"))
                    and manifest.get("contract_sha256") != torch_preflight.get("contract_sha256")):
                failures.append("machine-class evidence semantic torch contract digests are inconsistent")
            if type(manifest.get("schema_version")) is not int or manifest.get("schema_version") != CONTRACT_SCHEMA_VERSION:
                failures.append("machine-class evidence semantic torch probe schema version is incorrect")
            probes = manifest.get("probes")
            if not isinstance(probes, dict) or set(probes) != {"torch_kernels"}:
                failures.append("machine-class evidence semantic torch probe membership is incorrect")
            elif probe_entry_shape_failures(probes, "semantic torch manifest"):
                failures.append("machine-class evidence semantic torch probe entries are malformed")
            else:
                actual_torch_probe_entry = probes["torch_kernels"]
                input_schema = probes["torch_kernels"].get("input_schema")
                if (not isinstance(input_schema, dict)
                        or set(input_schema) != {"cases", "construction", "not_a_full_raft_inference_probe"}
                        or not isinstance(input_schema.get("cases"), list)
                        or not input_schema.get("cases")
                        or not all(isinstance(case, str) and case for case in input_schema.get("cases", []))
                        or not isinstance(input_schema.get("construction"), str)
                        or not input_schema.get("construction")
                        or input_schema.get("not_a_full_raft_inference_probe") is not True):
                    failures.append("machine-class evidence semantic torch probe input schema is malformed")
        diagnostics = torch_preflight.get("torch_component_diagnostics")
        if (not isinstance(diagnostics, dict)
                or set(diagnostics) != {"components", "purpose"}
                or not isinstance(diagnostics.get("purpose"), str)
                or not diagnostics.get("purpose")):
            failures.append("machine-class evidence semantic torch diagnostics keys are incomplete")
        else:
            components = diagnostics.get("components")
            expected_components = {"arithmetic", "convolution", "gemm_reduction", "interpolation"}
            if not isinstance(components, dict) or set(components) != expected_components:
                failures.append("machine-class evidence semantic torch component membership is incorrect")
            else:
                for component in components.values():
                    if (not isinstance(component, dict)
                            or set(component) != {"output_bytes", "output_sha256"}
                            or type(component.get("output_bytes")) is not int
                            or component.get("output_bytes", 0) <= 0
                            or not _sha256_hex(component.get("output_sha256"))):
                        failures.append("machine-class evidence semantic torch component row is malformed")
                        break
        fingerprint = torch_preflight.get("host_fingerprint")
        if not isinstance(fingerprint, dict):
            failures.append("machine-class evidence semantic torch host fingerprint is absent")
        else:
            failures.extend(_host_fingerprint_failures(fingerprint))
            lane_start = report.get("host_fingerprint")
            if (not isinstance(lane_start, dict)
                    or stable_json_sha256(fingerprint) != stable_json_sha256(lane_start)):
                failures.append("machine-class evidence semantic torch host fingerprint is inconsistent with lane start")
        exact = torch_preflight.get("exact_contract")
        if (not isinstance(exact, dict)
                or set(exact) != {"match", "mode", "numerical_output_hash_mismatches", "what_this_is"}):
            failures.append("machine-class evidence semantic exact-probe contract keys are incomplete")
        else:
            exact_match_value = exact.get("match")
            exact_mismatch_rows = exact.get("numerical_output_hash_mismatches")
            exact_rows_well_formed = _valid_probe_output_mismatch_rows(exact_mismatch_rows)
            if type(exact_match_value) is not bool:
                failures.append("machine-class evidence semantic exact-probe match is malformed")
            if exact.get("mode") != "semantic-diagnostic":
                failures.append("machine-class evidence semantic exact-probe mode is incorrect")
            if not exact_rows_well_formed:
                failures.append("machine-class evidence semantic exact-probe mismatch rows are malformed")
            if exact_match_value is True and exact_mismatch_rows != []:
                failures.append("machine-class evidence semantic exact-probe match carries mismatches")
            if exact_match_value is False and exact_mismatch_rows == []:
                failures.append("machine-class evidence semantic exact-probe mismatch carries no mismatch evidence")
            if torch_preflight_verdict == "pass" and (
                    exact_match_value is not True or exact_mismatch_rows != []):
                failures.append("machine-class evidence semantic torch pass contradicts exact-probe provenance")
            if torch_preflight_verdict == "proceed-with-exact-mismatch" and (
                    exact_match_value is not False or exact_mismatch_rows == []):
                failures.append("machine-class evidence semantic torch mismatch verdict contradicts exact-probe provenance")
            if not isinstance(exact.get("what_this_is"), str) or not exact.get("what_this_is"):
                failures.append("machine-class evidence semantic exact-probe boundary statement is absent")
            reference_entry = _canonical_torch_probe_reference()
            if reference_entry is None:
                failures.append("machine-class evidence canonical torch probe reference is unavailable")
            elif isinstance(actual_torch_probe_entry, dict) and exact_rows_well_formed:
                actual_without_output = dict(actual_torch_probe_entry)
                reference_without_output = dict(reference_entry)
                actual_output = actual_without_output.pop("output_sha256", None)
                reference_output = reference_without_output.pop("output_sha256", None)
                if not exact_probe_json_equal(reference_without_output, actual_without_output):
                    failures.append("machine-class evidence semantic torch probe control fields differ from the pinned contract")
                expected_rows: list[dict[str, Any]] = []
                if actual_output != reference_output:
                    expected_rows = [{
                        "probe": "torch_kernels",
                        "key": "output_sha256",
                        "expected": reference_output,
                        "actual": actual_output,
                    }]
                if exact_mismatch_rows != expected_rows:
                    failures.append("machine-class evidence semantic exact-probe mismatches do not correspond to the torch readback")

    provenance = report.get("probe_exact_contract_provenance")
    provenance_keys = {
        "artifact_probe_hash_diagnostics", "torch_preflight_exact_contract_match",
        "torch_preflight_numerical_output_hash_mismatches", "torch_preflight_verdict", "what_this_is",
    }
    if not isinstance(provenance, dict) or set(provenance) != provenance_keys:
        failures.append("machine-class evidence semantic probe provenance keys are incomplete")
    else:
        provenance_verdict = provenance.get("torch_preflight_verdict")
        if provenance_verdict not in ("pass", "proceed-with-exact-mismatch"):
            failures.append("machine-class evidence semantic probe preflight verdict is malformed")
        if torch_preflight_verdict in ("pass", "proceed-with-exact-mismatch") and (
                provenance_verdict != torch_preflight_verdict):
            failures.append("machine-class evidence semantic probe preflight verdict is inconsistent")
        provenance_match = provenance.get("torch_preflight_exact_contract_match")
        if type(provenance_match) is not bool:
            failures.append("machine-class evidence semantic probe exact match is malformed")
        elif type(exact_match_value) is bool and provenance_match != exact_match_value:
            failures.append("machine-class evidence semantic probe exact match is inconsistent")
        provenance_mismatches = provenance.get("torch_preflight_numerical_output_hash_mismatches")
        if not _valid_probe_output_mismatch_rows(provenance_mismatches):
            failures.append("machine-class evidence semantic probe mismatch rows are malformed")
        elif exact_rows_well_formed and provenance_mismatches != exact_mismatch_rows:
            failures.append("machine-class evidence semantic probe mismatch rows are inconsistent")
        artifact_diagnostics_copy = provenance.get("artifact_probe_hash_diagnostics")
        artifact_diagnostics_copy_well_formed = (
            isinstance(artifact_diagnostics_copy, list)
            and all(_valid_semantic_diagnostic_row(row, artifact_required=True)
                    for row in artifact_diagnostics_copy))
        if not artifact_diagnostics_copy_well_formed:
            failures.append("machine-class evidence semantic probe artifact diagnostics are malformed")
        if not isinstance(provenance.get("what_this_is"), str) or not provenance.get("what_this_is"):
            failures.append("machine-class evidence semantic probe boundary statement is absent")
        if provenance_match is True and provenance_mismatches != []:
            failures.append("machine-class evidence semantic probe exact match carries mismatches")
        if provenance_match is False and provenance_mismatches == []:
            failures.append("machine-class evidence semantic probe mismatch carries no mismatch evidence")

    comparisons = report.get("semantic_comparisons")
    expected_comparison_paths = {"results/flow_gain_seeds.json", "results/flow_gain_seed_intervals.json"}
    required_comparison_keys = {
        "byte_equal", "diagnostics", "failures", "movements", "reference", "reference_sha256",
        "regenerated", "regenerated_sha256", "verdict",
    }
    if not isinstance(comparisons, dict) or set(comparisons) != expected_comparison_paths:
        failures.append("machine-class evidence semantic comparison artifact keys are incomplete")
    else:
        for artifact_path, row in comparisons.items():
            if (not isinstance(row, dict) or not required_comparison_keys.issubset(row)
                    or not set(row).issubset(required_comparison_keys | {"derived_spread_consistency"})):
                failures.append("machine-class evidence semantic comparison row keys are incomplete")
                continue
            if artifact_path == SEMANTIC_DERIVED_SPREAD_ARTIFACT:
                if row.get("derived_spread_consistency") != "checked":
                    failures.append("machine-class evidence semantic derived-spread consistency was not checked")
            elif "derived_spread_consistency" in row:
                failures.append("machine-class evidence semantic derived-spread marker is unexpected")
            if row.get("verdict") != "pass" or row.get("failures") != []:
                failures.append("machine-class evidence semantic comparison row is not a clean pass")
            if type(row.get("byte_equal")) is not bool:
                failures.append("machine-class evidence semantic byte-provenance flag is malformed")
            for key in ("reference_sha256", "regenerated_sha256"):
                if not _sha256_hex(row.get(key)):
                    failures.append("machine-class evidence semantic comparison digest is malformed")
            reference_path = row.get("reference")
            regenerated_path = row.get("regenerated")
            comparison_paths_well_formed = True
            for key in ("reference", "regenerated"):
                if not isinstance(row.get(key), str) or not row.get(key):
                    failures.append("machine-class evidence semantic comparison path is absent")
                    comparison_paths_well_formed = False
            if comparison_paths_well_formed:
                def canonical_side(value: str) -> bool:
                    return (value.startswith("/")
                            and all(part not in ("", ".", "..") for part in value.split("/")[1:]))
                if (not canonical_side(cast(str, reference_path))
                        or not canonical_side(cast(str, regenerated_path))):
                    failures.append("machine-class evidence semantic comparison path is not canonical")
                elif (not cast(str, reference_path).endswith("/" + artifact_path)
                        or not cast(str, regenerated_path).endswith("/" + artifact_path)):
                    failures.append("machine-class evidence semantic comparison path does not name its artifact")
                if reference_path == regenerated_path:
                    failures.append("machine-class evidence semantic comparison sides are not distinct paths")
            if (type(row.get("byte_equal")) is bool
                    and _sha256_hex(row.get("reference_sha256"))
                    and _sha256_hex(row.get("regenerated_sha256"))
                    and row["byte_equal"] != (row["reference_sha256"] == row["regenerated_sha256"])):
                failures.append("machine-class evidence semantic byte equality contradicts artifact digests")
            if row.get("byte_equal") is True and (row.get("movements") or row.get("diagnostics")):
                failures.append("machine-class evidence semantic byte equality contradicts nonzero difference rows")
            diagnostics = row.get("diagnostics")
            diagnostics_well_formed = (isinstance(diagnostics, list)
                                       and all(_valid_semantic_diagnostic_row(item, artifact_required=False)
                                               for item in diagnostics))
            if not diagnostics_well_formed:
                failures.append("machine-class evidence semantic comparison diagnostics are malformed")
            movements = row.get("movements")
            movements_well_formed = (isinstance(movements, list)
                                     and all(_valid_semantic_movement_row(item) for item in movements))
            if not movements_well_formed:
                failures.append("machine-class evidence semantic comparison movements are malformed")
            contract = _semantic_contract_reference()
            if contract is None:
                failures.append("machine-class evidence semantic comparison contract reference is unavailable")
            elif movements_well_formed and diagnostics_well_formed:
                for movement in cast(list[dict[str, Any]], movements):
                    rule = _semantic_contract_rule(contract, artifact_path, movement["json_path"])
                    exact_difference = _semantic_movement_decimal_difference(movement)
                    if (rule is None or rule.get("rule") != "quantized"
                            or type(movement["tolerance"]) is not type(rule.get("tolerance"))
                            or movement["tolerance"] != rule.get("tolerance")
                            or movement["abs_difference"] == 0
                            or exact_difference is None
                            or exact_difference > Decimal(str(rule["tolerance"]))):
                        failures.append("machine-class evidence semantic movement row contradicts the pinned contract")
                        break
                for diagnostic in cast(list[dict[str, Any]], diagnostics):
                    rule = _semantic_contract_rule(contract, artifact_path, diagnostic["json_path"])
                    if (rule is None or rule.get("rule") != "diagnostic"
                            or diagnostic["justification"] != rule.get("justification")):
                        failures.append("machine-class evidence semantic diagnostic row contradicts the pinned contract")
                        break

    if artifact_diagnostics_copy_well_formed and isinstance(comparisons, dict):
        expected_artifact_diagnostics: list[dict[str, Any]] = []
        comparison_rows_well_formed = True
        for artifact_path in (
                "results/flow_gain_seeds.json", "results/flow_gain_seed_intervals.json"):
            row = comparisons.get(artifact_path)
            if not isinstance(row, dict) or not isinstance(row.get("diagnostics"), list):
                comparison_rows_well_formed = False
                break
            for diagnostic in row["diagnostics"]:
                if not _valid_semantic_diagnostic_row(diagnostic, artifact_required=False):
                    comparison_rows_well_formed = False
                    break
                expected_artifact_diagnostics.append({"artifact": artifact_path, **diagnostic})
            if not comparison_rows_well_formed:
                break
        if (comparison_rows_well_formed
                and artifact_diagnostics_copy != expected_artifact_diagnostics):
            failures.append("machine-class evidence semantic probe artifact diagnostics are inconsistent")

    downstream = report.get("downstream_consistency")
    if (not isinstance(downstream, dict)
            or set(downstream) != {"failures", "verdict", "what_this_is"}):
        failures.append("machine-class evidence semantic downstream consistency keys are incomplete")
    else:
        if downstream.get("verdict") != "pass" or downstream.get("failures") != []:
            failures.append("machine-class evidence semantic downstream consistency is not a clean pass")
        if not isinstance(downstream.get("what_this_is"), str) or not downstream.get("what_this_is"):
            failures.append("machine-class evidence semantic downstream boundary statement is absent")

    provenance_rows = report.get("downstream_byte_provenance")
    if (not isinstance(provenance_rows, dict)
            or set(provenance_rows) != SEMANTIC_DOWNSTREAM_BYTE_PROVENANCE_KEYS):
        failures.append("machine-class evidence semantic downstream byte-provenance keys are incomplete")
    else:
        for row in provenance_rows.values():
            if (not isinstance(row, dict)
                    or set(row) != {"byte_equal", "reference_sha256", "regenerated_sha256"}
                    or type(row.get("byte_equal")) is not bool
                    or not _sha256_hex(row.get("reference_sha256"))
                    or not _sha256_hex(row.get("regenerated_sha256"))):
                failures.append("machine-class evidence semantic downstream byte-provenance row is malformed")
                break
            if row["byte_equal"] != (row["reference_sha256"] == row["regenerated_sha256"]):
                failures.append("machine-class evidence semantic downstream byte equality contradicts artifact digests")
                break
    return failures


def _lane_record_evidence_failures(report: Mapping[str, Any], expected_lane: str) -> list[str]:
    """Lane-completion consistency required when a full passing execution record is admitted."""
    failures: list[str] = []
    expected_verdict = ("pass-machine-class-scoped-byte-equality"
                        if expected_lane == BYTE_REPRODUCTION_LANE else "pass")
    if report.get("verdict") != expected_verdict:
        failures.append("machine-class evidence pass verdict is absent or incorrect")
    if report.get("failures") != []:
        failures.append("machine-class evidence pass carries nonempty failures")
    for key in ("host_fingerprint", "host_fingerprint_end"):
        fingerprint = report.get(key)
        if not isinstance(fingerprint, dict):
            failures.append(f"machine-class evidence {key} is absent")
        else:
            if (type(fingerprint.get("schema_version")) is not int
                    or fingerprint.get("schema_version") != 2):
                failures.append(f"machine-class evidence {key} schema is absent")
            failures.extend(_host_fingerprint_failures(fingerprint))
    stability = report.get("host_fingerprint_stability")
    if (not isinstance(stability, dict)
            or set(stability) != {"compared", "mismatches", "stable"}
            or stability.get("compared") is not True
            or stability.get("stable") is not True
            or stability.get("mismatches") != []):
        failures.append("machine-class evidence host stability is absent or unstable")
    start_fingerprint = report.get("host_fingerprint")
    end_fingerprint = report.get("host_fingerprint_end")
    if isinstance(start_fingerprint, dict) and isinstance(end_fingerprint, dict):
        actual_mismatches = fingerprint_stability_mismatches(start_fingerprint, end_fingerprint)
        if actual_mismatches:
            failures.append("machine-class evidence start/end host fingerprints are inconsistent")
        environment = report.get("environment_identity")
        environment_fingerprint = (environment.get("host_fingerprint")
                                   if isinstance(environment, Mapping) else None)
        if (not isinstance(environment_fingerprint, dict)
                or stable_json_sha256(environment_fingerprint) != stable_json_sha256(start_fingerprint)):
            failures.append("machine-class evidence environment host fingerprint is inconsistent with lane start")
    if expected_lane == BYTE_REPRODUCTION_LANE:
        if report.get("machine_class_scope_only") is not True:
            failures.append("machine-class evidence does not enforce machine-class scope")
        if report.get("arbitrary_host_byte_equality_claimed") is not False:
            failures.append("machine-class evidence overclaims arbitrary-host byte equality")
        if report.get("scientific_or_exposure_claimed") is not False:
            failures.append("machine-class evidence overclaims scientific or exposure evidence")
        if report.get("raw_logs_preserved") is not True:
            failures.append("machine-class evidence does not record raw-log preservation")
        if report.get("environment_recorded") is not False:
            failures.append("machine-class evidence records raw ambient environment")
        if report.get("independence") != "implementation-generated; independent verification not implied":
            failures.append("machine-class evidence independence boundary is absent")
    source = report.get("source_identity")
    if isinstance(source, Mapping):
        if expected_lane == BYTE_REPRODUCTION_LANE:
            failures.extend(_validate_byte_lane_details(report, source))
        else:
            failures.extend(_validate_semantic_lane_details(report, source))
    return failures


def machine_class_evidence_failures(
        report: Mapping[str, Any], expected_lane: str) -> list[str]:
    """Closed common schema-v2 custody admission required before any pass verdict.

    Lane-specific report fields may differ, but the shared machine-class evidence base may
    not. A pass without immutable local-image evidence is not weaker evidence; it is invalid
    evidence and must become a typed failure.
    """
    failures: list[str] = []
    serialization_failures = _machine_json_value_failures(report)
    if serialization_failures:
        return serialization_failures
    admitted_keysets = {
        MACHINE_EVIDENCE_BASE_KEYS,
        BYTE_REPRODUCTION_RECORD_KEYS if expected_lane == BYTE_REPRODUCTION_LANE
        else SEMANTIC_REPLICATION_RECORD_KEYS,
    }
    if set(report) not in admitted_keysets:
        failures.append("machine-class evidence top-level schema keys are incomplete")
    if type(report.get("schema_version")) is not int or report.get("schema_version") != 2:
        failures.append("machine-class evidence schema version is not integer 2")
    if report.get("lane") != expected_lane:
        failures.append("machine-class evidence lane discriminator is absent or incorrect")
    if not isinstance(report.get("what_this_is"), str) or not report.get("what_this_is"):
        failures.append("machine-class evidence boundary statement is absent")
    for key in ("source_identity", "image_identity", "environment_identity"):
        if not isinstance(report.get(key), dict):
            failures.append(f"machine-class evidence {key} is absent or is not an object")

    source = report.get("source_identity")
    if isinstance(source, dict):
        if set(source) != SOURCE_IDENTITY_KEYS:
            failures.append("machine-class evidence source identity keys are incomplete")
        object_format = source.get("object_format")
        if object_format not in ("sha1", "sha256"):
            failures.append("machine-class evidence source object format is invalid")
            object_format = None
        if not _object_name(source.get("commit"), object_format):
            failures.append("machine-class evidence source commit is not an exact object ID")
        if not _object_name(source.get("tree"), object_format):
            failures.append("machine-class evidence source tree is not an exact object ID")
        if source.get("replacement_objects_disabled") is not True:
            failures.append("machine-class evidence does not record replace-object isolation")
        if source.get("resolution_error") is not None:
            failures.append("machine-class evidence source identity is unresolved")
        blobs = source.get("custody_input_blobs")
        if not isinstance(blobs, dict) or set(blobs) != set(CUSTODY_INPUT_BLOB_PATHS):
            failures.append("machine-class evidence custody input blob keys are incomplete")
        elif not all(_object_name(value, object_format) for value in blobs.values()):
            failures.append("machine-class evidence custody input blob identity is malformed")

    image = report.get("image_identity")
    if isinstance(image, dict):
        if set(image) != IMAGE_IDENTITY_KEYS:
            failures.append("machine-class evidence image identity keys are incomplete")
        declared = {
            "declared_base_image": CANONICAL_CONTAINER["image"],
            "declared_platform": CANONICAL_CONTAINER["platform"],
            "declared_python": CANONICAL_CONTAINER["python"],
            "declared_glibc": CANONICAL_CONTAINER["glibc"],
        }
        for key, expected in declared.items():
            if image.get(key) != expected:
                failures.append(f"machine-class evidence {key} is absent or incorrect")
        if not _image_sha256(image.get("local_image_id")):
            failures.append("machine-class evidence immutable local image ID is absent")
        digests = image.get("local_image_repo_digests")
        if (not isinstance(digests, list) or not all(_repo_digest(item) for item in digests)
                or len(digests) != len(set(digests))):
            failures.append("machine-class evidence repository digest readback is malformed")
        config = image.get("local_image_config")
        if (not isinstance(config, dict)
                or config.get("sensitive_values_redacted") is not True
                or image.get("local_image_config_values_redacted") is not True):
            failures.append("machine-class evidence image config is absent or not safely redacted")
        elif _image_config_shape_failures(config):
            failures.extend(_image_config_shape_failures(config))
        if not _sha256_hex(image.get("local_image_config_sha256")):
            failures.append("machine-class evidence image config digest is absent")
        if not isinstance(image.get("local_image_rootfs"), dict):
            failures.append("machine-class evidence rootfs object is absent")
        else:
            failures.extend(_rootfs_shape_failures(image["local_image_rootfs"]))
            try:
                rootfs_sha256 = stable_json_sha256(image["local_image_rootfs"])
            except (TypeError, ValueError, RecursionError):
                failures.append("machine-class evidence rootfs object is not strict JSON")
            else:
                if image.get("local_image_rootfs_sha256") != rootfs_sha256:
                    failures.append("machine-class evidence rootfs digest does not recompute")
        if not _sha256_hex(image.get("local_image_rootfs_sha256")):
            failures.append("machine-class evidence rootfs digest is absent")
        rootfs_diff_ids = image.get("rootfs_diff_ids")
        if (not isinstance(rootfs_diff_ids, list) or not rootfs_diff_ids
                or not all(_image_sha256(value) for value in rootfs_diff_ids)):
            failures.append("machine-class evidence rootfs diff IDs are absent")
        elif (isinstance(image.get("local_image_rootfs"), dict)
                and rootfs_diff_ids != image["local_image_rootfs"].get("Layers")):
            failures.append("machine-class evidence rootfs diff IDs do not match launched layers")
        if not isinstance(image.get("local_image_metadata"), dict):
            failures.append("machine-class evidence image metadata is absent")
        else:
            failures.extend(_metadata_shape_failures(image["local_image_metadata"]))
        if (not isinstance(image.get("local_docker_engine_version"), str)
                or not image.get("local_docker_engine_version")
                or image.get("local_docker_engine_version") in ("absent", "unparseable", "malformed")):
            failures.append("machine-class evidence Docker engine version is absent")
        if not isinstance(image.get("identity_boundary"), str) or not image.get("identity_boundary"):
            failures.append("machine-class evidence image identity boundary is absent")

    environment = report.get("environment_identity")
    if isinstance(environment, dict):
        if set(environment) != ENVIRONMENT_IDENTITY_KEYS:
            failures.append("machine-class evidence environment identity keys are incomplete")
        if environment.get("canonical_contract") != CANONICAL_CONTRACT:
            failures.append("machine-class evidence canonical contract is absent or incorrect")
        if environment.get("canonical_env") != dict(sorted(CANONICAL_ENV.items())):
            failures.append("machine-class evidence canonical environment is absent or incorrect")
        if environment.get("canonical_env_sha256") != stable_json_sha256(dict(sorted(CANONICAL_ENV.items()))):
            failures.append("machine-class evidence canonical environment digest is incorrect")
        admission = environment.get("canonical_environment_admission")
        if not isinstance(admission, dict):
            failures.append("machine-class evidence closed-world environment admission is absent")
        else:
            failures.extend(_environment_admission_failures(admission))
        corroboration = environment.get("canonical_container_runtime_corroboration")
        if not isinstance(corroboration, dict) or set(corroboration) != CORROBORATION_KEYS:
            failures.append("machine-class evidence runtime corroboration is incomplete")
        else:
            if (not isinstance(corroboration.get("mismatches"), list)
                    or not all(isinstance(item, str) for item in corroboration["mismatches"])):
                failures.append("machine-class evidence runtime mismatch list is malformed")
            elif corroboration["mismatches"] != []:
                failures.append("machine-class evidence canonical runtime does not corroborate the contract")
            if (corroboration.get("python") != CANONICAL_CONTAINER["python"]
                    or corroboration.get("glibc") != CANONICAL_CONTAINER["glibc"]
                    or corroboration.get("system") != "Linux"
                    or corroboration.get("machine") not in ("x86_64", "AMD64")):
                failures.append("machine-class evidence runtime corroboration facts are inconsistent with the canonical contract")
            if corroboration.get("corroborated_fields") != ["python", "glibc", "system", "machine"]:
                failures.append("machine-class evidence corroborated runtime fields are inconsistent with the canonical contract")
            if corroboration.get("self_attested_residual_fields") != ["image", "platform"]:
                failures.append("machine-class evidence self-attested runtime residual fields are inconsistent with the canonical contract")
            if corroboration.get("base_image_digest_independently_proven_inside_container") is not False:
                failures.append("machine-class evidence overclaims inside-container base-image proof")
        for key in ("python_version", "python_implementation"):
            if not isinstance(environment.get(key), str) or not environment.get(key):
                failures.append(f"machine-class evidence {key} is absent")
        if environment.get("python_version") != CANONICAL_CONTAINER["python"]:
            failures.append("machine-class evidence python version does not match the canonical contract")
        for key in ("python_executable_sha256", "git_executable_sha256"):
            if not _sha256_hex(environment.get(key)):
                failures.append(f"machine-class evidence {key} is absent")
        failures.extend(_package_identity_failures(environment.get("package_wheel_identities")))
        fingerprint = environment.get("host_fingerprint")
        if (not isinstance(fingerprint, dict)
                or type(fingerprint.get("schema_version")) is not int
                or fingerprint.get("schema_version") != 2):
            failures.append("machine-class evidence host fingerprint schema is absent")
        else:
            failures.extend(_host_fingerprint_failures(fingerprint))
        if environment.get("ambient_environment_recorded") is not False:
            failures.append("machine-class evidence does not deny ambient environment capture")
        residuals = environment.get("environment_residuals")
        if not isinstance(residuals, list) or not residuals or not all(
                isinstance(item, str) and item for item in residuals):
            failures.append("machine-class evidence residual boundary list is absent")
    lane_record_keys = (BYTE_REPRODUCTION_RECORD_KEYS if expected_lane == BYTE_REPRODUCTION_LANE
                        else SEMANTIC_REPLICATION_RECORD_KEYS)
    if set(report) == lane_record_keys:
        failures.extend(_lane_record_evidence_failures(report, expected_lane))
    return failures


def evidence_target(requested: Path, lane: str) -> Path:
    """Resolve a file target; an existing directory receives a fresh UTC/random file name."""
    if requested.exists() and requested.is_dir():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        return requested / f"{lane}-evidence-{stamp}-{secrets.token_hex(4)}.json"
    return requested


def write_evidence_once(report: dict[str, Any], requested: Path, lane: str) -> Path:
    """Write one evidence object through no-replace admission and return its exact path."""
    target = evidence_target(requested, lane)
    target.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text_once(
        target, json.dumps(report, allow_nan=False, indent=1, sort_keys=True) + "\n")
    return target


def main() -> int:
    """Small development inspection path; it is not a reproduction claim."""
    print(json.dumps(environment_identity(), indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
