"""Fail-closed asset governance for the held-out comparator measurement.

The verifier inspects only local pinned inputs. It never downloads, never executes a model and
never treats a licence attestation as legal proof: the attestation is evidence that the owner
recorded a decision elsewhere, while the licence question remains an owner/legal input.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parent.parent

UNIMATCH_COMMIT = "943a99006950ab6c84ea72a72beb147fdd03c19a"
COTRACKER_COMMIT = "82e02e8029753ad4ef13cf06be7f4fc5facdda4d"
COTRACKER_HF_REVISION = "bf55ea50d4390e1820a267f131cd6587240fb2c5"
GMFLOW_CHECKPOINT_SHA256 = "e9887eda6165e0813c03f35998d6af86e265aafce2e3349af93d691a59696088"
COTRACKER_CHECKPOINT_SHA256 = "2670d4562ed69326dda775a26e54883925cd11b6fc9b24cb7aa9f8078bce7834"
RAFT_CHECKPOINT_SHA256 = "01064c6dba73b0fc9fc8edf772248560a00a3acfd62ac6677e9eeebad9680e27"
RAFT_CHECKPOINT_NAME = "raft_small_C_T_V2-01064c6d.pth"

GMFLOW_CHECKPOINT = Path("third_party/checkpoints/gmflow-scale1-things-e9887eda.pth")
COTRACKER_CHECKPOINT = Path("third_party/checkpoints/cotracker3-scaled_offline-bf55ea50.pth")
LICENCE_ATTESTATION = Path("third_party/licence-attestation.json")


class AssetGovernanceError(RuntimeError):
    """A pinned comparator input is absent, mutable, wrong or unattested."""


@dataclass(frozen=True, slots=True)
class FileAsset:
    key: str
    relative_path: Path
    sha256: str
    upstream_revision: str
    licence_status: str


FILE_ASSETS = (
    FileAsset(
        key="gmflow_checkpoint",
        relative_path=GMFLOW_CHECKPOINT,
        sha256=GMFLOW_CHECKPOINT_SHA256,
        upstream_revision="gmflow-scale1-things-e9887eda",
        licence_status="owner-legal-blocked-checkpoint-byte-licence-not-explicit",
    ),
    FileAsset(
        key="cotracker3_checkpoint",
        relative_path=COTRACKER_CHECKPOINT,
        sha256=COTRACKER_CHECKPOINT_SHA256,
        upstream_revision=COTRACKER_HF_REVISION,
        licence_status="owner-legal-blocked-cc-by-nc-4.0",
    ),
)

SOURCE_ASSETS = {
    "unimatch": {
        "path": Path("third_party/unimatch"),
        "commit": UNIMATCH_COMMIT,
        "licence_status": "MIT-repository-code-pinned; checkpoint bytes separately blocked",
    },
    "cotracker": {
        "path": Path("third_party/cotracker"),
        "commit": COTRACKER_COMMIT,
        "licence_status": "owner-legal-blocked-cc-by-nc-4.0-mixed-components",
    },
}


def sha256_file(path: Path) -> tuple[str, int]:
    """sha256 and byte length of a regular non-symlink file, failing closed otherwise."""
    if path.is_symlink() or not path.is_file():
        raise AssetGovernanceError(f"asset is absent, a symlink, or not a regular file: {path}")
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _git_head(path: Path) -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=path, capture_output=True, text=True, check=False
    )
    revision = result.stdout.strip()
    if result.returncode != 0 or len(revision) != 40 or any(
            character not in "0123456789abcdef" for character in revision):
        raise AssetGovernanceError(f"source asset has no auditable git HEAD: {path}")
    return revision


def _git_status_porcelain(path: Path) -> str | None:
    result = subprocess.run(
        ["git", "status", "--porcelain=v1", "--untracked-files=all"],
        cwd=path, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        return "git-status-failed"
    return result.stdout


def _verify_source_asset(root: Path, key: str, spec: Mapping[str, Any]) -> dict[str, Any]:
    relative = spec["path"]
    if not isinstance(relative, Path):
        raise AssetGovernanceError(f"source asset {key} has a malformed path specification")
    path = root / relative
    if path.is_symlink() or not path.is_dir():
        raise AssetGovernanceError(f"source asset {key} is absent or mutable through a symlink: {path}")
    head = _git_head(path)
    if _git_status_porcelain(path):
        raise AssetGovernanceError(f"source asset {key} is dirty or has an unauditable status")
    expected = str(spec["commit"])
    if head != expected:
        raise AssetGovernanceError(
            f"source asset {key} is at {head}, not the registered commit {expected}")
    return {
        "path": str(relative),
        "pinned_revision": expected,
        "observed_revision": head,
        "licence_status": spec["licence_status"],
    }


def verify_file_asset(root: Path, spec: FileAsset) -> dict[str, Any]:
    path = root / spec.relative_path
    actual, size = sha256_file(path)
    if actual != spec.sha256:
        raise AssetGovernanceError(
            f"asset {spec.key} sha256 is {actual}, not the registered {spec.sha256}")
    return {
        "path": str(spec.relative_path),
        "pinned_revision": spec.upstream_revision,
        "sha256": actual,
        "bytes": size,
        "licence_status": spec.licence_status,
    }


def licence_attestation(root: Path) -> dict[str, Any]:
    """Validate the owner decision envelope without treating it as legal advice or proof."""
    path = root / LICENCE_ATTESTATION
    actual, size = sha256_file(path)
    try:
        payload = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise AssetGovernanceError(f"licence attestation is not JSON: {exc}") from exc
    if payload.get("schema") != "cyclegraph-comparator-licence-attestation-v1":
        raise AssetGovernanceError("licence attestation schema is not v1")
    for key in ("decision_id", "decision_date"):
        if not isinstance(payload.get(key), str) or not payload[key]:
            raise AssetGovernanceError(f"licence attestation fails closed at {key}")
    for key in ("cotracker_noncommercial_determination",
                "cotracker_attribution_recorded",
                "gmflow_checkpoint_permission_determination"):
        if payload.get(key) is not True:
            raise AssetGovernanceError(f"licence attestation fails closed at {key}")
    return {
        "path": str(LICENCE_ATTESTATION),
        "sha256": actual,
        "bytes": size,
        "schema": payload["schema"],
        "decision_id": payload["decision_id"],
        "decision_date": payload["decision_date"],
        "legal_status": "owner attestation envelope only; legal status is not resolved by the harness",
    }


def validate_comparator_assets(root: Path = ROOT) -> dict[str, Any]:
    """The machine-readable asset manifest, or an exception before any inference."""
    files = {spec.key: verify_file_asset(root, spec) for spec in FILE_ASSETS}
    sources = {key: _verify_source_asset(root, key, spec)
               for key, spec in SOURCE_ASSETS.items()}
    return {
        "schema": "cyclegraph-comparator-assets-v1",
        "fail_closed": True,
        "files": files,
        "sources": sources,
        "licence_attestation": licence_attestation(root),
        "raft_checkpoint": {
            "name": RAFT_CHECKPOINT_NAME,
            "registered_sha256": RAFT_CHECKPOINT_SHA256,
            "verification": "after torchvision construction, against the local cache bytes",
        },
    }
