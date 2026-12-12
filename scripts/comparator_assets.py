"""Fail-closed asset governance for the held-out comparator measurement.

The verifier inspects only local pinned inputs. It never downloads, never executes a model and
never treats a licence attestation as legal proof: the attestation is evidence that the owner
recorded a decision elsewhere, while the licence question remains an owner/legal input.
"""

from __future__ import annotations

import hashlib
import os
import stat
import subprocess
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Mapping

from artifact_io import StrictJsonError, strict_json_loads_file

ROOT = Path(__file__).resolve().parent.parent

UNIMATCH_COMMIT = "943a99006950ab6c84ea72a72beb147fdd03c19a"
COTRACKER_COMMIT = "82e02e8029753ad4ef13cf06be7f4fc5facdda4d"
COTRACKER_HF_REVISION = "bf55ea50d4390e1820a267f131cd6587240fb2c5"
GMFLOW_CHECKPOINT_SHA256 = "e9887eda6165e0813c03f35998d6af86e265aafce2e3349af93d691a59696088"
COTRACKER_CHECKPOINT_SHA256 = "2670d4562ed69326dda775a26e54883925cd11b6fc9b24cb7aa9f8078bce7834"
RAFT_CHECKPOINT_SHA256 = "01064c6dba73b0fc9fc8edf772248560a00a3acfd62ac6677e9eeebad9680e27"
RAFT_CHECKPOINT_NAME = "raft_small_C_T_V2-01064c6d.pth"
RAFT_CHECKPOINT_BYTES = 4006189

GMFLOW_CHECKPOINT = Path("third_party/checkpoints/gmflow-scale1-things-e9887eda.pth")
COTRACKER_CHECKPOINT = Path("third_party/checkpoints/cotracker3-scaled_offline-bf55ea50.pth")
LICENCE_ATTESTATION = Path("third_party/licence-attestation.json")
LICENCE_ATTESTATION_SCHEMA = "cyclegraph-comparator-licence-attestation-v2"

# Static upstream evidence opened during the issue-36 prefreeze audit. These constants are
# provenance pins only: they say exactly which public bytes were inspected, never what the law
# permits. The owner/legal determination remains external to this harness.
UPSTREAM_LICENSE_EVIDENCE: dict[str, dict[str, Any]] = {
    "cotracker_source_license": {
        "url": "https://github.com/facebookresearch/co-tracker",
        "revision": COTRACKER_COMMIT,
        "path": "LICENSE.md",
        "git_blob": "e395ca3e2cdebf48a6375a3c1022d10caabba7db",
        "sha256": "1d8ca66080a2701508a70be4ddad4be28c509bcc3397a682fb8edf767fdd7a00",
        "bytes": 19332,
        "inspection_date": "2026-12-12",
    },
    "unimatch_source_license": {
        "url": "https://github.com/autonomousvision/unimatch",
        "revision": UNIMATCH_COMMIT,
        "path": "LICENSE",
        "git_blob": "ba8baa58dafba728892f4ab0ffcdd097817b1786",
        "sha256": "94886913a534d84b82e9af9b962cf6520164cd3af0827206a78077e5ced8ca64",
        "bytes": 1073,
        "inspection_date": "2026-12-12",
    },
    "cotracker_source_readme": {
        "url": "https://github.com/facebookresearch/co-tracker",
        "revision": COTRACKER_COMMIT,
        "path": "README.md",
        "git_blob": "d7e05175054166c16aeaac5ddf937c5ffcc0f1b2",
        "sha256": "214ec02decccf2b5d10477398018f7b6b69d20e2b9e16d483f130595424adabf",
        "bytes": 17804,
        "inspection_date": "2026-12-12",
    },
    "unimatch_model_zoo": {
        "url": "https://github.com/autonomousvision/unimatch",
        "revision": UNIMATCH_COMMIT,
        "path": "MODEL_ZOO.md",
        "git_blob": "0872cd5a59231d0cd66893313d5ccfd5179704ca",
        "sha256": "a4858f6f6ce75a06460cbbdf9df4db341583ac9f8f8d9c2848153b13fc6589bb",
        "bytes": 7553,
        "inspection_date": "2026-12-12",
    },
    "torchvision_raft_source": {
        "url": "https://github.com/pytorch/vision",
        "revision": "v0.29.2",
        "path": "torchvision/models/optical_flow/raft.py",
        "git_blob": "644adc2dc5c67c3517b697e2c0a3f0e273ea7277",
        "sha256": "1d89f39616e3b8e89f56cbdc813e6707793a5116b331746cf80b0450e9e8cd38",
        "bytes": 39991,
        "inspection_date": "2026-12-12",
    },
    "cotracker_hf_model_card": {
        "url": "https://huggingface.co/facebook/cotracker3",
        "revision": COTRACKER_HF_REVISION,
        "path": "README.md",
        "sha256": "935b96e134cc8f60f9cb4aa8d295a41b2a4aa11ee7c58e6cc81608f0a30391d7",
        "bytes": 2389,
        "inspection_date": "2026-12-12",
    },
}

COTRACKER_UPSTREAM_SEMANTICS: dict[str, Any] = {
    "source": {
        "url": "https://github.com/facebookresearch/co-tracker",
        "commit": COTRACKER_COMMIT,
        "predictor_py_git_blob": "da7e7aba1c4ad988a111c2c81bb492de966a375e",
        "cotracker3_offline_py_git_blob": "01990373612a7440ac6147acf5efd7f24e4dd5e2",
        "cotracker3_online_py_git_blob": "8748a4f7eb59b63e717914cc2d1b54af0ad891ae",
    },
    "adapter_entrypoint": "CoTrackerPredictor with offline=True, v2=False, window_len=60",
    "visibility": {
        "raw_model_output": "sigmoid visibility prediction; learned predicted visibility, not independent physical occlusion truth",
        "predictor_threshold": 0.9,
        "returned_type": "Boolean hard thresholded predicted-visibility bit",
        "query_frame_override": "upstream predictor forces visibility true at each query frame; registered queries all have t=0",
        "effective_two_frame_rule": "visibility[0] & visibility[1] is operationally the frame-one thresholded prediction because frame zero is forced true",
        "source_references": [
            "cotracker/models/core/cotracker/cotracker3_offline.py lines 204-216 and 233",
            "cotracker/predictor.py lines 170-185",
        ],
    },
    "internal_inference_shape": {
        "model_resolution_hw": [384, 512],
        "registered_input_hw": [540, 960],
        "interpolation": "bilinear, align_corners=True; queries scaled into and tracks scaled out of model resolution",
        "refinement_iterations": 6,
        "implicit_support_grid": "6x6 zero-frame support grid concatenated for explicit queries and stripped before return",
        "source_references": [
            "cotracker/models/core/cotracker/cotracker3_online.py lines 42-70",
            "cotracker/predictor.py lines 23-24, 58-64, 110-127, 147-169 and 187-189",
        ],
    },
}

LICENCE_SCOPE = {
    "measurement": "registered-heldout-comparator-only",
    "asset_keys": ["cotracker3_checkpoint", "gmflow_checkpoint"],
    "redistribution_or_vendoring": False,
    "scientific_or_legal_conclusion": False,
}
LICENCE_OUTCOME = "owner-legal-precondition-attested"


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
        "licence_evidence_key": "unimatch_source_license",
    },
    "cotracker": {
        "path": Path("third_party/cotracker"),
        "commit": COTRACKER_COMMIT,
        "licence_status": "owner-legal-blocked-cc-by-nc-4.0-mixed-components",
        "licence_evidence_key": "cotracker_source_license",
    },
}


def _has_symlink_component_below(path: Path, boundary: Path) -> bool:
    """True when `boundary` or a component below it down to `path` is a symlink.

    The caller chooses the measurement-controlled boundary. Ancestors above that boundary are
    host-environment location facts rather than asset custody components; this matters on
    platforms whose temporary roots conventionally pass through a system symlink. `abspath`
    normalizes dot segments without following symlinks, so comparison remains lexical rather
    than a trusted resolved-path comparison.
    """
    root = Path(os.path.abspath(boundary))
    lexical = Path(os.path.abspath(path))
    try:
        relative = lexical.relative_to(root)
    except ValueError as exc:
        raise AssetGovernanceError(f"asset path escapes its custody boundary: {path}") from exc
    if root.is_symlink():
        return True
    current = root
    for part in relative.parts:
        current /= part
        if current.is_symlink():
            return True
    return False


def sha256_file(path: Path, *, symlink_boundary: Path | None = None) -> tuple[str, int]:
    """sha256 and byte length of a regular file, with bounded symlink-component refusal.

    Without an explicit boundary the immediate parent is the minimum custody boundary, so a
    symlinked direct parent cannot substitute storage even when the final component is regular.
    Governed asset callers pass their wider measurement-controlled roots.
    """
    boundary = symlink_boundary if symlink_boundary is not None else path.parent
    if _has_symlink_component_below(path, boundary) or not path.is_file():
        raise AssetGovernanceError(f"asset is absent, a symlink, or not a regular file: {path}")
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _git_object_command(*args: str) -> list[str]:
    """A Git command in the disabled-replacement object view.

    Local replace refs must never let substituted payloads masquerade under a pinned commit or
    blob identity. The worktree byte verifier independently recomputes blob IDs; this option
    keeps revision resolution and index/object metadata in the same exact-object view. Direct
    object-database mutation and post-check host mutation remain documented residuals.
    """
    return ["git", "--no-replace-objects", *args]


def _git_head(path: Path) -> str:
    result = subprocess.run(
        _git_object_command("rev-parse", "HEAD"), cwd=path, capture_output=True, text=True, check=False
    )
    revision = result.stdout.strip()
    if result.returncode != 0 or len(revision) != 40 or any(
            character not in "0123456789abcdef" for character in revision):
        raise AssetGovernanceError(f"source asset has no auditable git HEAD: {path}")
    return revision


def _git_status_porcelain(path: Path) -> str | None:
    result = subprocess.run(
        _git_object_command("status", "--porcelain=v1", "--untracked-files=all"),
        cwd=path, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        return "git-status-failed"
    return result.stdout


def _git_object_format(path: Path) -> str:
    result = subprocess.run(_git_object_command("rev-parse", "--show-object-format"), cwd=path,
                            capture_output=True, text=True, check=False)
    fmt = result.stdout.strip()
    if result.returncode != 0 or fmt not in ("sha1", "sha256"):
        raise AssetGovernanceError(f"source asset object format is unauditable: {path}")
    return fmt


def _git_index_entries(path: Path) -> dict[bytes, tuple[str, str]]:
    """Tracked-index entries as `{path bytes: (mode, object id)}`, exact and duplicate-free."""
    result = subprocess.run(_git_object_command("ls-files", "-s", "-z"), cwd=path,
                            capture_output=True, check=False)
    if result.returncode != 0:
        raise AssetGovernanceError(f"source asset index cannot be enumerated: {path}")
    entries: dict[bytes, tuple[str, str]] = {}
    for record in result.stdout.split(b"\0"):
        if not record:
            continue
        meta, separator, name = record.partition(b"\t")
        parts = meta.split()
        if not separator or len(parts) != 3 or parts[2] != b"0":
            raise AssetGovernanceError(f"source asset index has a malformed or unmerged entry: {path}")
        if name in entries:
            raise AssetGovernanceError(f"source asset index has a duplicate path entry: {path}")
        entries[name] = (parts[0].decode("ascii"), parts[1].decode("ascii"))
    return entries


def _git_index_tags(path: Path) -> dict[bytes, str]:
    """`git ls-files -v` tags; lowercase tags expose assume-unchanged state."""
    result = subprocess.run(_git_object_command("ls-files", "-v", "-z"), cwd=path,
                            capture_output=True, check=False)
    if result.returncode != 0:
        raise AssetGovernanceError(f"source asset index tags cannot be enumerated: {path}")
    tags: dict[bytes, str] = {}
    for record in result.stdout.split(b"\0"):
        if not record:
            continue
        if len(record) < 3 or record[1:2] != b" ":
            raise AssetGovernanceError(f"source asset index tag record is malformed: {path}")
        tags[record[2:]] = record[:1].decode("ascii")
    return tags


def _git_blob_digest(data: bytes, object_format: str) -> str:
    digest = hashlib.new(object_format)
    digest.update(f"blob {len(data)}\0".encode("ascii"))
    digest.update(data)
    return digest.hexdigest()


def _verify_no_extra_execution_payloads(path: Path, tracked: set[bytes]) -> None:
    """Refuse any execution-visible filesystem entry that is not an exact tracked source file.

    Git's untracked-file reporting honors ignore rules, so an ignored `__pycache__` bytecode
    cache or any other ignored extra module is invisible to porcelain while remaining visible
    to the Python import system. Source custody therefore cannot depend on ignore semantics:
    every non-directory entry under the tree — ignored or not — must be exactly a tracked
    regular file already recomputed as its pinned blob object. Symlinked directories redirect
    module resolution and are refused even when empty. The top-level `.git` entry (directory
    or worktree pointer file) is object-database storage rather than source payload and is the
    only exclusion; a `.git` name at any deeper level is not special-cased, so its contents
    are ordinary extra payloads. Empty directories carry no executable bytes and are inert.
    """
    root = os.fsencode(path)
    for current, dirnames, filenames in os.walk(root):
        at_root = current == root
        kept: list[bytes] = []
        for dirname in dirnames:
            full = os.path.join(current, dirname)
            if at_root and dirname == b".git":
                continue
            if os.path.islink(full):
                raise AssetGovernanceError(
                    "source asset contains a symlinked directory outside measurement custody")
            kept.append(dirname)
        dirnames[:] = kept
        for filename in filenames:
            if at_root and filename == b".git":
                continue
            full = os.path.join(current, filename)
            relative = os.path.relpath(full, root)
            if relative not in tracked:
                raise AssetGovernanceError(
                    "source asset contains an untracked or ignored execution-visible payload "
                    f"outside the pinned upstream byte binding: {os.fsdecode(relative)}")


def _verify_source_worktree_bytes(path: Path) -> dict[str, int]:
    """Bind every tracked worktree byte to its exact Git index blob object.

    Porcelain cleanliness alone is not payload provenance: skip-worktree or assume-unchanged
    can hide a substituted source payload behind the pinned commit name, and ignored files are
    invisible to porcelain while remaining execution-visible. This verifier refuses those
    index states, unmerged/duplicate paths, submodules, symlinks and non-regular files,
    recomputes every blob object ID from the bytes that would be executed/imported, and then
    refuses any untracked or ignored non-directory payload anywhere in the source tree.
    """
    object_format = _git_object_format(path)
    expected_length = 40 if object_format == "sha1" else 64
    entries = _git_index_entries(path)
    tags = _git_index_tags(path)
    if set(entries) != set(tags):
        raise AssetGovernanceError(f"source asset index/tag enumeration is inconsistent: {path}")
    count = 0
    total_bytes = 0
    for name, (mode, object_id) in sorted(entries.items()):
        tag = tags[name]
        if tag != "H":
            raise AssetGovernanceError(
                f"source asset index uses mutable hide state {tag!r}; skip-worktree or "
                "assume-unchanged is outside measurement custody")
        if len(object_id) != expected_length or any(
                character not in "0123456789abcdef" for character in object_id):
            raise AssetGovernanceError("source asset index object name is malformed")
        if mode == "160000":
            raise AssetGovernanceError("source asset submodules are outside measurement custody")
        if mode not in ("100644", "100755"):
            raise AssetGovernanceError("source asset contains a symlink or non-regular tracked object")
        relative = os.fsdecode(name)
        candidate = path / relative
        try:
            stat_result = candidate.lstat()
        except OSError as exc:
            raise AssetGovernanceError(f"tracked source payload is unreadable: {relative}") from exc
        if not stat.S_ISREG(stat_result.st_mode) or stat.S_ISLNK(stat_result.st_mode):
            raise AssetGovernanceError(f"tracked source payload is not a regular file: {relative}")
        try:
            data = candidate.read_bytes()
        except OSError as exc:
            raise AssetGovernanceError(f"tracked source payload is unreadable: {relative}") from exc
        if _git_blob_digest(data, object_format) != object_id:
            raise AssetGovernanceError(
                f"tracked source payload bytes do not match their Git object identity: {relative}")
        count += 1
        total_bytes += len(data)
    _verify_no_extra_execution_payloads(path, set(entries))
    return {"tracked_files": count, "tracked_bytes": total_bytes}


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
    byte_binding = _verify_source_worktree_bytes(path)
    evidence_key = str(spec["licence_evidence_key"])
    licence_evidence = dict(UPSTREAM_LICENSE_EVIDENCE[evidence_key])
    licence_path = path / str(licence_evidence["path"])
    licence_sha256, licence_bytes = sha256_file(licence_path, symlink_boundary=root)
    if (licence_sha256 != licence_evidence["sha256"]
            or licence_bytes != licence_evidence["bytes"]):
        raise AssetGovernanceError(f"source asset {key} licence evidence bytes do not match the pin")
    return {
        "path": str(relative),
        "pinned_revision": expected,
        "observed_revision": head,
        "licence_status": spec["licence_status"],
        "worktree_object_binding": {
            "mode": ("every tracked regular file recomputed as its exact Git blob object; "
                     "H-only index tags; no untracked or ignored execution-visible payload "
                     "anywhere in the source tree"),
            **byte_binding,
        },
        "licence_evidence": licence_evidence,
    }


def verify_file_asset(root: Path, spec: FileAsset) -> dict[str, Any]:
    path = root / spec.relative_path
    actual, size = sha256_file(path, symlink_boundary=root)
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


def _valid_sha256_hex(value: Any) -> bool:
    return (isinstance(value, str) and len(value) == 64
            and all(character in "0123456789abcdef" for character in value))


def _valid_iso_date(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != 10:
        return False
    try:
        return value == date.fromisoformat(value).isoformat()
    except ValueError:
        return False


def licence_attestation(root: Path) -> dict[str, Any]:
    """Validate the exact owner-decision custody envelope, never legal proof.

    Version 2 is intentionally narrow: exact keys, strict UTF-8/duplicate-key JSON, a valid
    decision date, an explicit outcome and measurement scope, evidence-object hashes, and the
    governed upstream licence-evidence pins. It can bind which attestation bytes were present;
    it cannot manufacture owner authority, legal permission, attribution sufficiency, or a
    scientific conclusion.
    """
    path = root / LICENCE_ATTESTATION
    actual, size = sha256_file(path, symlink_boundary=root)
    try:
        payload = strict_json_loads_file(path)
    except StrictJsonError as exc:
        raise AssetGovernanceError(f"licence attestation is not strict duplicate-free JSON: {exc}") from exc
    required = {"schema", "decision_id", "decision_date", "outcome", "scope",
                "determinations", "evidence_hashes", "upstream_evidence"}
    if not isinstance(payload, dict) or set(payload) != required:
        raise AssetGovernanceError("licence attestation does not have the exact v2 key set")
    if payload.get("schema") != LICENCE_ATTESTATION_SCHEMA:
        raise AssetGovernanceError("licence attestation schema is not v2")
    if not isinstance(payload.get("decision_id"), str) or not payload["decision_id"].strip():
        raise AssetGovernanceError("licence attestation fails closed at decision_id")
    if not _valid_iso_date(payload.get("decision_date")):
        raise AssetGovernanceError("licence attestation decision_date is not a valid exact ISO date")
    if payload.get("outcome") != LICENCE_OUTCOME:
        raise AssetGovernanceError("licence attestation outcome is not the registered attestation outcome")
    if payload.get("scope") != LICENCE_SCOPE:
        raise AssetGovernanceError("licence attestation scope does not match the registered measurement scope")
    determinations = payload.get("determinations")
    if (not isinstance(determinations, dict)
            or set(determinations) != {"cotracker_noncommercial_determination",
                                       "cotracker_attribution_recorded",
                                       "gmflow_checkpoint_permission_determination"}
            or any(value is not True for value in determinations.values())):
        raise AssetGovernanceError("licence attestation determinations are absent, malformed, or not affirmative")
    evidence_hashes = payload.get("evidence_hashes")
    if (not isinstance(evidence_hashes, dict)
            or set(evidence_hashes) != {"decision_evidence_sha256", "attribution_evidence_sha256"}
            or not all(_valid_sha256_hex(value) for value in evidence_hashes.values())):
        raise AssetGovernanceError("licence attestation evidence hashes are absent or malformed")
    if payload.get("upstream_evidence") != UPSTREAM_LICENSE_EVIDENCE:
        raise AssetGovernanceError("licence attestation upstream evidence does not match governed pins")
    return {
        "path": str(LICENCE_ATTESTATION),
        "sha256": actual,
        "bytes": size,
        "schema": payload["schema"],
        "decision_id": payload["decision_id"],
        "decision_date": payload["decision_date"],
        "outcome": payload["outcome"],
        "scope": dict(payload["scope"]),
        "evidence_hashes": dict(evidence_hashes),
        "upstream_evidence": payload["upstream_evidence"],
        "legal_status": "owner attestation envelope only; legal status is not resolved by the harness",
    }


def validate_comparator_assets(root: Path = ROOT) -> dict[str, Any]:
    """The machine-readable asset manifest, or an exception before any inference."""
    files = {spec.key: verify_file_asset(root, spec) for spec in FILE_ASSETS}
    sources = {key: _verify_source_asset(root, key, spec)
               for key, spec in SOURCE_ASSETS.items()}
    return {
        "schema": "cyclegraph-comparator-assets-v2",
        "fail_closed": True,
        "files": files,
        "sources": sources,
        "licence_attestation": licence_attestation(root),
        "raft_checkpoint": {
            "name": RAFT_CHECKPOINT_NAME,
            "registered_sha256": RAFT_CHECKPOINT_SHA256,
            "verification": "before torchvision construction, against the local cache bytes, with post-construction readback",
        },
    }
