"""Machine-class evidence-object construction and write-once emission.

These records are evidence-custody provenance for the synthetic reproduction lanes. They
identify the immutable source commit/tree, the declared and locally observed container image
boundary, the canonical numerical environment, and the sanitized host fingerprint. They are
not scientific measurement outcomes and must not become a covert inventory of operator
environment variables, hostnames, paths, accounts, cloud instance identity, or secrets.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import math
import os
import platform
import shutil
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, cast

from artifact_io import StrictJsonError, atomic_write_text_once, strict_json_loads_bytes
from canonical_numeric_runtime import (
    CANONICAL_CONTAINER,
    CANONICAL_CONTRACT,
    CANONICAL_ENV,
    CANONICAL_CUSTODY_ENV,
    canonical_container_runtime_corroboration,
    canonical_environment_admission,
)
from host_fingerprint import host_fingerprint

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
    if not isinstance(value, str) or "@sha256:" not in value:
        return False
    suffix = value.rsplit("@sha256:", 1)[1]
    return bool(value.split("@sha256:", 1)[0]) and _sha256_hex(suffix)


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
PACKAGE_IDENTITY_KEYS = frozenset({
    "numpy",
    "opencv-python-headless",
    "torch",
    "torchvision",
})


def _redacted_digest_shape(value: Any) -> bool:
    return (isinstance(value, dict) and _sha256_hex(value.get("sha256"))
            and type(value.get("bytes")) is int)


def _image_config_shape_failures(config: Mapping[str, Any]) -> list[str]:
    failures: list[str] = []
    if "malformed_type" in config:
        failures.append("machine-class evidence image config is malformed")
    if type(config.get("key_count")) is not int or config.get("key_count", -1) < 0:
        failures.append("machine-class evidence image config key count is malformed")
    if not _sha256_hex(config.get("keys_sha256")):
        failures.append("machine-class evidence image config key digest is malformed")
    env = config.get("Env")
    if env is not None:
        if not isinstance(env, list):
            failures.append("machine-class evidence image config Env is malformed")
        else:
            for row in env:
                if not isinstance(row, dict) or "malformed_type" in row:
                    failures.append("machine-class evidence image config Env entry is malformed")
                    break
                digest = row.get("value")
                if not _redacted_digest_shape(row.get("key")) or not _redacted_digest_shape(digest):
                    failures.append("machine-class evidence image config Env entry is not redacted")
                    break
    labels = config.get("Labels")
    if labels is not None:
        if not isinstance(labels, dict) or not isinstance(labels.get("entries"), list):
            failures.append("machine-class evidence image config Labels is malformed")
        else:
            for row in labels["entries"]:
                if not isinstance(row, dict) or "malformed_type" in row:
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
        if not isinstance(admission.get(key), list) or not all(
                isinstance(item, str) for item in admission[key]):
            failures.append(f"machine-class evidence admission {key} is malformed")
    if set(admission.get("canonical_control_keys", [])) != set(CANONICAL_ENV):
        failures.append("machine-class evidence canonical control key list is incorrect")
    if set(admission.get("fixed_custody_control_keys", [])) != set(CANONICAL_CUSTODY_ENV):
        failures.append("machine-class evidence custody control key list is incorrect")
    values = admission.get("admitted_passthrough_values")
    if not isinstance(values, dict):
        failures.append("machine-class evidence admitted environment digests are malformed")
    else:
        for key, row in values.items():
            if (not isinstance(key, str) or not isinstance(row, dict)
                    or not _sha256_hex(row.get("value_sha256"))
                    or type(row.get("value_bytes")) is not int):
                failures.append("machine-class evidence admitted environment digest row is malformed")
                break
    if type(admission.get("dropped_parent_key_count")) is not int:
        failures.append("machine-class evidence dropped environment count is malformed")
    dropped = admission.get("dropped_parent_key_sha256")
    if not isinstance(dropped, list) or not all(_sha256_hex(item) for item in dropped):
        failures.append("machine-class evidence dropped environment digests are malformed")
    return failures


def _package_identity_failures(packages: Any) -> list[str]:
    if not isinstance(packages, dict) or set(packages) != PACKAGE_IDENTITY_KEYS:
        return ["machine-class evidence package identity keys are incomplete"]
    failures: list[str] = []
    for name, row in packages.items():
        if not isinstance(row, dict) or row.get("status") not in ("pass", "absent"):
            failures.append(f"machine-class evidence package {name} status is malformed")
            continue
        if row["status"] == "absent":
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
    stack: list[tuple[Any, str, int, bool]] = [(report, "$", 0, False)]
    while stack:
        value, path, depth, exiting = stack.pop()
        if exiting:
            active.discard(id(value))
            continue
        if value is None or isinstance(value, (str, bool)):
            continue
        if type(value) is int:
            if abs(value) >= 10 ** 4300:
                problems.append(f"machine-class evidence integer at {path} exceeds the representable range")
            continue
        if type(value) is float:
            if not math.isfinite(value):
                problems.append(f"machine-class evidence number at {path} is not finite")
            continue
        if isinstance(value, (list, tuple, dict)):
            if depth >= 64:
                problems.append(f"machine-class evidence value at {path} exceeds the admission depth boundary")
                continue
            marker = id(value)
            if marker in active:
                problems.append(f"machine-class evidence value at {path} is cyclic")
                continue
            active.add(marker)
            stack.append((value, path, depth, True))
            if isinstance(value, (list, tuple)):
                children = list(enumerate(value))
            else:
                children = list(value.items())
            for key, child in reversed(list(children)):
                if isinstance(value, dict) and not isinstance(key, str):
                    problems.append(f"machine-class evidence object key at {path} is not a string")
                    continue
                child_path = f"{path}[{key!r}]" if isinstance(value, dict) else f"{path}[{key}]"
                stack.append((child, child_path, depth + 1, False))
            continue
        problems.append(f"machine-class evidence value at {path} is not a JSON value")
    if problems:
        return list(dict.fromkeys(problems[:12]))
    return []


def machine_class_evidence_failures(
        report: Mapping[str, Any], expected_lane: str) -> list[str]:
    """Closed common schema-v2 custody admission required before any pass verdict.

    Lane-specific report fields may differ, but the shared machine-class evidence base may
    not. A pass without immutable local-image evidence is not weaker evidence; it is invalid
    evidence and must become a typed failure.
    """
    failures: list[str] = []
    failures.extend(_machine_json_value_failures(report))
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
        if not isinstance(digests, list) or not all(_repo_digest(item) for item in digests):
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
        if not _sha256_hex(image.get("local_image_rootfs_sha256")):
            failures.append("machine-class evidence rootfs digest is absent")
        rootfs_diff_ids = image.get("rootfs_diff_ids")
        if (not isinstance(rootfs_diff_ids, list) or not rootfs_diff_ids
                or not all(_image_sha256(value) for value in rootfs_diff_ids)):
            failures.append("machine-class evidence rootfs diff IDs are absent")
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
            if not isinstance(corroboration.get("mismatches"), list):
                failures.append("machine-class evidence runtime mismatch list is malformed")
            if corroboration.get("base_image_digest_independently_proven_inside_container") is not False:
                failures.append("machine-class evidence overclaims inside-container base-image proof")
        for key in ("python_version", "python_implementation"):
            if not isinstance(environment.get(key), str) or not environment.get(key):
                failures.append(f"machine-class evidence {key} is absent")
        for key in ("python_executable_sha256", "git_executable_sha256"):
            if not _sha256_hex(environment.get(key)):
                failures.append(f"machine-class evidence {key} is absent")
        failures.extend(_package_identity_failures(environment.get("package_wheel_identities")))
        fingerprint = environment.get("host_fingerprint")
        if (not isinstance(fingerprint, dict)
                or type(fingerprint.get("schema_version")) is not int
                or fingerprint.get("schema_version") != 2):
            failures.append("machine-class evidence host fingerprint schema is absent")
        if environment.get("ambient_environment_recorded") is not False:
            failures.append("machine-class evidence does not deny ambient environment capture")
        residuals = environment.get("environment_residuals")
        if not isinstance(residuals, list) or not residuals or not all(
                isinstance(item, str) and item for item in residuals):
            failures.append("machine-class evidence residual boundary list is absent")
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
