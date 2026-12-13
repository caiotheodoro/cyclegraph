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
import os
import platform
import shutil
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, cast

from artifact_io import atomic_write_text_once
from canonical_numeric_runtime import (
    CANONICAL_CONTAINER,
    CANONICAL_CONTRACT,
    CANONICAL_ENV,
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


def stable_json_sha256(value: Any) -> str:
    """Digest of one canonical JSON serialization, for fixed environment identity."""
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def _entry_object_id(entries: Mapping[str, Mapping[str, str]], path: str) -> str:
    entry = entries.get(path)
    object_id = entry.get("object_id") if isinstance(entry, Mapping) else None
    return object_id if isinstance(object_id, str) else "absent"


def custody_input_blobs(entries: Mapping[str, Mapping[str, str]]) -> dict[str, str]:
    """Exact blob identities of the custody-relevant inputs in one committed tree."""
    return {
        "Dockerfile.reproduce": _entry_object_id(entries, "Dockerfile.reproduce"),
        "scripts/reproduce.py": _entry_object_id(entries, "scripts/reproduce.py"),
        "scripts/replicate_semantic.py": _entry_object_id(entries, "scripts/replicate_semantic.py"),
        "scripts/measure_flow_gain_seeds.py": _entry_object_id(
            entries, "scripts/measure_flow_gain_seeds.py"),
        "scripts/raft_checkpoint.py": _entry_object_id(entries, "scripts/raft_checkpoint.py"),
        "scripts/canonical_numeric_runtime.py": _entry_object_id(
            entries, "scripts/canonical_numeric_runtime.py"),
        "scripts/reproduction_evidence.py": _entry_object_id(
            entries, "scripts/reproduction_evidence.py"),
        "scripts/host_fingerprint.py": _entry_object_id(entries, "scripts/host_fingerprint.py"),
        "scripts/semantic_reproduction_contract.json": _entry_object_id(
            entries, "scripts/semantic_reproduction_contract.json"),
        ".dockerignore": _entry_object_id(entries, ".dockerignore"),
        "pyproject.toml": _entry_object_id(entries, "pyproject.toml"),
        "constraints.txt": _entry_object_id(entries, "constraints.txt"),
    }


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
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return "unparseable"
    if isinstance(parsed, list) and all(isinstance(item, str) for item in parsed):
        return parsed
    return "malformed"


def _json_env(value: str | None) -> Any:
    """Parse wrapper-supplied image metadata, retaining malformedness as typed evidence."""
    if value in (None, ""):
        return "absent"
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return "unparseable"


def _digest_string(value: str) -> dict[str, Any]:
    encoded = value.encode("utf-8", errors="surrogateescape")
    return {"sha256": hashlib.sha256(encoded).hexdigest(), "bytes": len(encoded)}


def _sanitized_image_config(config: Any) -> Any:
    """Image-config identity without publishing environment or label values.

    The pinned image is not expected to contain secrets, but evidence objects must be safe by
    construction rather than by inspection of one local build. Exact digests/lengths preserve
    machine-class identity while keeping values out of the emitted artifact.
    """
    if not isinstance(config, dict):
        return config
    sanitized = dict(config)
    env = config.get("Env")
    if isinstance(env, list):
        rows = []
        for item in env:
            if not isinstance(item, str):
                rows.append({"malformed_type": type(item).__name__})
                continue
            key, separator, value = item.partition("=")
            row: dict[str, Any] = {"key": key if separator else "malformed"}
            row["value" if separator else "entry"] = _digest_string(value if separator else item)
            rows.append(row)
        sanitized["Env"] = rows
    labels = config.get("Labels")
    if isinstance(labels, dict):
        sanitized["Labels"] = {
            str(key): _digest_string(str(value)) if value is not None else "absent"
            for key, value in labels.items()
        }
    sanitized["sensitive_values_redacted"] = True
    return sanitized


def image_identity() -> dict[str, Any]:
    """Declared image boundary plus locally inspected immutable/config/rootfs identity."""
    config = _json_env(os.environ.get(LOCAL_IMAGE_CONFIG_ENV))
    rootfs = _json_env(os.environ.get(LOCAL_IMAGE_ROOTFS_ENV))
    metadata = _json_env(os.environ.get(LOCAL_IMAGE_METADATA_ENV))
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


def machine_class_evidence(lane: str, source_tree: Any) -> dict[str, Any]:
    """The schema-bearing evidence object shared by byte and semantic reproduction lanes."""
    return {
        "schema_version": 2,
        "lane": lane,
        "what_this_is": (
            "Machine-class reproduction custody evidence for the synthetic flow-gain headline. "
            "It records source commit/tree/blob identity, container-image identity available to "
            "the lane, the fixed numerical environment, and a sanitized host fingerprint. It is "
            "not corpus evidence, not a scientific exposure result, and not arbitrary-host byte "
            "equality evidence."),
        "source_identity": source_identity(source_tree),
        "image_identity": image_identity(),
        "environment_identity": environment_identity(),
    }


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
    atomic_write_text_once(target, json.dumps(report, indent=1, sort_keys=True) + "\n")
    return target


def main() -> int:
    """Small development inspection path; it is not a reproduction claim."""
    print(json.dumps(environment_identity(), indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
