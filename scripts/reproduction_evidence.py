"""Machine-class evidence-object construction and write-once emission.

These records are evidence-custody provenance for the synthetic reproduction lanes. They
identify the immutable source commit/tree, the declared and locally observed container image
boundary, the canonical numerical environment, and the sanitized host fingerprint. They are
not scientific measurement outcomes and must not become a covert inventory of operator
environment variables, hostnames, paths, accounts, cloud instance identity, or secrets.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, cast

from artifact_io import atomic_write_text_once
from canonical_numeric_runtime import CANONICAL_CONTAINER, CANONICAL_CONTRACT, CANONICAL_ENV
from host_fingerprint import host_fingerprint

LOCAL_IMAGE_ID_ENV = "CYCLEGRAPH_REPRO_IMAGE_ID"
LOCAL_IMAGE_REPO_DIGESTS_ENV = "CYCLEGRAPH_REPRO_IMAGE_REPO_DIGESTS"


def stable_json_sha256(value: Any) -> str:
    """Digest of one canonical JSON serialization, for fixed environment identity."""
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def _entry_object_id(entries: dict[str, Any], path: str) -> str:
    entry = entries.get(path)
    object_id = getattr(entry, "object_id", None)
    return object_id if isinstance(object_id, str) else "absent"


def source_identity(source_tree: Any) -> dict[str, Any]:
    """Commit/tree identity plus exact blob identities of the custody-relevant inputs."""
    identity = cast(dict[str, Any], source_tree.identity())
    entries = source_tree.entries
    identity["custody_input_blobs"] = {
        "Dockerfile.reproduce": _entry_object_id(entries, "Dockerfile.reproduce"),
        "scripts/reproduce.py": _entry_object_id(entries, "scripts/reproduce.py"),
        "scripts/replicate_semantic.py": _entry_object_id(entries, "scripts/replicate_semantic.py"),
        "scripts/measure_flow_gain_seeds.py": _entry_object_id(
            entries, "scripts/measure_flow_gain_seeds.py"),
        "scripts/semantic_reproduction_contract.json": _entry_object_id(
            entries, "scripts/semantic_reproduction_contract.json"),
    }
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


def image_identity() -> dict[str, Any]:
    """Declared image boundary plus the locally inspected image identity when the wrapper supplies it."""
    return {
        "declared_base_image": CANONICAL_CONTAINER["image"],
        "declared_platform": CANONICAL_CONTAINER["platform"],
        "declared_python": CANONICAL_CONTAINER["python"],
        "declared_glibc": CANONICAL_CONTAINER["glibc"],
        "local_image_id": _valid_local_image_id(os.environ.get(LOCAL_IMAGE_ID_ENV)),
        "local_image_repo_digests": _repo_digests(os.environ.get(LOCAL_IMAGE_REPO_DIGESTS_ENV)),
        "identity_boundary": (
            "The declared digest is the numerical operating-system input. local_image_id is "
            "the Docker image ID observed by the wrapper on this machine; a locally built tag "
            "commonly has no registry RepoDigest. This is machine-class custody evidence, not "
            "independent proof that the image bytes were built from the declared inputs."),
    }


def _python_executable_sha256() -> str:
    try:
        executable = Path(sys.executable).resolve(strict=True)
        return hashlib.sha256(executable.read_bytes()).hexdigest()
    except (OSError, ValueError):
        return "unavailable"


def environment_identity() -> dict[str, Any]:
    """Fixed numerical environment and sanitized host identity, without ambient env capture."""
    return {
        "canonical_contract": CANONICAL_CONTRACT,
        "canonical_env": dict(sorted(CANONICAL_ENV.items())),
        "canonical_env_sha256": stable_json_sha256(dict(sorted(CANONICAL_ENV.items()))),
        "python_version": platform.python_version(),
        "python_executable_sha256": _python_executable_sha256(),
        "host_fingerprint": host_fingerprint(),
        "ambient_environment_recorded": False,
    }


def machine_class_evidence(lane: str, source_tree: Any) -> dict[str, Any]:
    """The schema-bearing evidence object shared by byte and semantic reproduction lanes."""
    return {
        "schema_version": 1,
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
