"""Reproduce the synthetic flow-gain headline exactly, or fail.

This is deliberately not part of `make validate`: validation is offline and torch-free, while
the RAFT arm is part of the published comparison and must be measured again. The driver uses
no carry-over RAFT path. A partial `--raft-seeds 0` run is useful for development, but it is
not reproduction of the headline and is never accepted here.

The measurement commands run in an isolated copy of the tracked tree. The real protected
artifacts are only read for their pre/post hashes; they are never rewrite targets. After the
isolated copy is verified, its protected copies are removed so a stale copied artifact cannot
masquerade as a regenerated one. Exactness is a byte comparison (sha256 plus size), not a
clean-diff coincidence: a mutation, omission or one appended byte in the isolated output
fails closed.

Exact reproduction is platform- and numerical-kernel-scoped (docs/DECISIONS.md D115, D116,
and the narrowed glibc/libm correction in D117), and after D119 it is machine-class-scoped
provenance only. Arbitrary heterogeneous-host byte equality is falsified for this stack: one
completed hosted reproduction regenerated the artifact with identical length and provenance
but exactly one measurement scalar moved at one displayed unit, and an earlier hosted run
failed a small torch probe before inference. A container pins userspace bytes, not CPUID,
vendor/model/stepping, microcode or cache topology. Byte equality therefore means
repeatability on the machine class it is measured on, and no fixed canonical runner currently
exists, so this driver is not a CI gate: hosted CI runs the independent semantic numerical
replication lane (`scripts/replicate_semantic.py`) instead. A byte pass here is one machine's
provenance evidence, never a portability theorem.

The protected artifact embeds the generating torch build's version string verbatim, PyTorch
publishes no `+cpu` macOS wheel, and numerical-library bytes differ across operating systems
and architectures, so byte-exact reproduction is pinned to Linux x86_64 with the torch build
the artifact itself declares. OpenCV, NumPy, ATen, oneDNN, MKL and glibc/libm also dispatch
floating-point kernels by host CPU/runtime, so the measurement runs under the canonical
environment in `canonical_numeric_runtime.py`. That environment narrows scalar libm
transcendentals to SSE2 and low vector-libm dispatch to the x86-64-v2 low-ISA boundary; it is
not a claim to control raw CPUID in dependencies, unexercised dispatch paths, MXCSR state or
CPU errata. The artifact records that contract plus exact bitwise probe readbacks, and the
measurement refuses to write byte-reproduction evidence outside it. A runtime outside the
platform/version pin is refused before any measurement, loudly and early, rather than failing
the byte comparison after the full sweep. The measurement also requires the pinned container
marker because its static provenance would otherwise falsely claim the canonical
operating-system boundary.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import platform
import subprocess
import sys
import tarfile
import tempfile
import time
from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path

from artifact_io import atomic_write_bytes, atomic_write_text_once
from protected_outputs import (
    PROTECTED as PROTECTED,
    install_isolated_capability,
    protected_output_alias,
    tracked_input_alias,
)
from reproduction_evidence import (
    BYTE_REPRODUCTION_LANE,
    custody_input_blobs,
    machine_class_evidence,
    machine_class_evidence_failures,
)
from raft_checkpoint import RAFT_CHECKPOINT_NAME, inspect_checkpoint

from diff_flow_gain_scalars import scalar_delta
from host_fingerprint import fingerprint_stability_mismatches, host_fingerprint
from canonical_numeric_probes import (
    ProbeContractError,
    exact_probe_json_equal,
    expected_probe_manifest,
)
from canonical_numeric_runtime import (
    CANONICAL_ENV,
    canonical_container_mismatches,
    canonical_cpu_mismatches,
    canonical_subprocess_env,
    provenance as canonical_provenance,
)

ROOT = Path(__file__).resolve().parent.parent

# The platform tuple exact reproduction is pinned to (D115). Outside it the byte comparison
# is unclaimable: the artifact embeds torch's platform-split version string, and no evidence
# covers numerical-library byte equality across operating systems or architectures.
PINNED_SYSTEM = "Linux"
PINNED_MACHINES = ("x86_64", "AMD64")
FLOW_GAIN_SEEDS = "results/flow_gain_seeds.json"

Fingerprint = tuple[str, int]  # (sha256 hex digest, exact byte length)


class ProtectedArtifactError(RuntimeError):
    """A protected artifact or the isolated tracked-tree copy is not exactly auditable."""


def run(argv: list[str], cwd: Path, env: dict[str, str] | None = None,
        evidence_dir: Path | None = None, step_name: str = "command") -> dict[str, object] | None:
    """Run one regeneration command, preserving raw output when evidence collection is on.

    Raw stdout and stderr are complete byte logs, not summaries. The machine-readable record
    stores their hashes and byte lengths beside the command, duration and exit status. No
    environment mapping is recorded: reproduction inputs must be auditable without copying
    secret-bearing process state into evidence.
    """
    print("+ " + " ".join(argv), flush=True)
    if evidence_dir is None:
        subprocess.run(argv, cwd=cwd, check=True, env=env)
        return None
    started_monotonic = time.monotonic()
    started_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    completed = subprocess.run(argv, cwd=cwd, check=False, env=env, capture_output=True)
    duration = time.monotonic() - started_monotonic
    stdout_name = f"{step_name}.stdout.log"
    stderr_name = f"{step_name}.stderr.log"
    atomic_write_bytes(evidence_dir / stdout_name, completed.stdout)
    atomic_write_bytes(evidence_dir / stderr_name, completed.stderr)
    if completed.stdout:
        sys.stdout.write(completed.stdout.decode("utf-8", "replace"))
        sys.stdout.flush()
    if completed.stderr:
        sys.stderr.write(completed.stderr.decode("utf-8", "replace"))
        sys.stderr.flush()
    record: dict[str, object] = {
        "argv": argv,
        "cwd": str(cwd),
        "started_at_utc": started_at,
        "duration_seconds": duration,
        "exit_code": completed.returncode,
        "stdout_log": {
            "path": stdout_name,
            "sha256": hashlib.sha256(completed.stdout).hexdigest(),
            "bytes": len(completed.stdout),
        },
        "stderr_log": {
            "path": stderr_name,
            "sha256": hashlib.sha256(completed.stderr).hexdigest(),
            "bytes": len(completed.stderr),
        },
        "environment_recorded": False,
        "environment_not_recorded_reason": "process environments can carry secrets; canonical inputs are declared separately",
    }
    return record


def prepare_evidence_dir(base: Path) -> Path:
    """Create a unique preserved evidence directory for one driver execution."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = base / f"byte-reproduction-{stamp}-{os.getpid()}-{time.time_ns()}"
    path.mkdir(parents=True, exist_ok=False)
    return path


def declared_raft_weights_sha256(root: Path) -> str | None:
    """The checkpoint hash committed in the protected artifact, when present."""
    try:
        payload = json.loads((root / FLOW_GAIN_SEEDS).read_text())
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("raft"), dict):
        return None
    value = payload["raft"].get("weights_sha256")
    return value if isinstance(value, str) and value else None


# Backwards-compatible test/import alias for the pinned checkpoint name. The operational
# constants live in raft_checkpoint.py so acquisition, preflight and measurement cannot drift.
RAFT_SMALL_CHECKPOINT_NAME = RAFT_CHECKPOINT_NAME


def raft_checkpoint_preflight(root: Path) -> tuple[list[str], dict[str, object]]:
    """Require exact verified RAFT checkpoint bytes before the reproduction sweep.

    Acquisition is a wrapper/preflight act. Once reproduction starts, an absent or wrong cache
    entry is a refusal rather than a reason to let torchvision download or substitute bytes.
    """
    expected = declared_raft_weights_sha256(root)
    torch_home = Path(os.environ.get("TORCH_HOME", str(Path.home() / ".cache" / "torch")))
    checkpoint = torch_home / "hub" / "checkpoints" / RAFT_CHECKPOINT_NAME
    refusals, record = inspect_checkpoint(checkpoint)
    record.update({
        "checkpoint_location": "TORCH_HOME/hub/checkpoints",
        "expected_artifact_sha256": expected,
        "acquisition_boundary": "wrapper preflight only; measurement has no network capability",
    })
    if expected is None:
        refusals.append(
            f"the protected artifact {FLOW_GAIN_SEEDS} declares no raft.weights_sha256; "
            "the checkpoint preflight has no committed reference")
    elif expected != record.get("registered_sha256"):
        refusals.append(
            f"the protected artifact raft.weights_sha256 {expected} is not the registered "
            f"checkpoint pin {record.get('registered_sha256')}")
    return refusals, record


def _git_environment() -> dict[str, str]:
    """Git environment with ambient repository-selection and config injection removed."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["GIT_NO_REPLACE_OBJECTS"] = "1"
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = "/dev/null"
    return env


def _completed(argv: list[str]) -> subprocess.CompletedProcess[bytes]:
    if argv and argv[0] == "git":
        argv = ["git", "--no-replace-objects", "-c", "core.fsmonitor=false", *argv[1:]]
    return subprocess.run(argv, cwd=ROOT, check=False, capture_output=True,
                          env=_git_environment())


def git_tree_problems() -> list[str]:
    """Every reason the source tree is not exactly `HEAD`, including relevant untracked input.

    Reproduction evidence must mean committed bytes, not whichever editable source snapshot
    happened to be mounted. Porcelain status is the closed-world gate: any tracked mutation,
    staged change, unmerged state, nonstandard index state, or non-ignored untracked path is a
    refusal. The diff checks are redundant defense for tracked content because status output is
    not a substitute for content comparison in every racy-index shape. Any git error is dirty.
    """
    problems: list[str] = []
    status = _completed(["git", "status", "--porcelain=v1", "--untracked-files=all"])
    if status.returncode != 0:
        detail = status.stderr.decode("utf-8", "replace").strip()
        problems.append(f"git status failed before reproduction: {detail or 'unknown git error'}")
    elif status.stdout.strip():
        lines = status.stdout.decode("utf-8", "replace").splitlines()
        shown = "; ".join(lines[:8])
        if len(lines) > 8:
            shown += f"; ... ({len(lines)} status entries total)"
        problems.append("git status is not clean; every non-ignored tracked or untracked "
                        f"path is reproduction input until proven otherwise: {shown}")
    flags = _completed(["git", "ls-files", "-v"])
    if flags.returncode != 0:
        problems.append("git ls-files -v failed; index custody flags cannot be audited")
    else:
        anomalous = [line.decode("utf-8", "replace") for line in flags.stdout.splitlines()
                     if line and not line.startswith(b"H ")]
        if anomalous:
            problems.append("git index custody flags are anomalous (for example assume-unchanged "
                            "or skip-worktree): " + "; ".join(anomalous[:8]))
    for label, command in (
            ("working tree", ["git", "diff", "--quiet", "HEAD", "--"]),
            ("index", ["git", "diff", "--cached", "--quiet", "HEAD", "--"])):
        result = _completed(command)
        if result.returncode != 0:
            detail = result.stderr.decode("utf-8", "replace").strip()
            suffix = f": {detail}" if detail else ""
            problems.append(f"the {label} differs from HEAD or git could not compare it{suffix}")
    return problems


def git_diff_quiet(*paths: str) -> bool:
    """True only when index, working tree and status agree with HEAD for `paths`.

    `git diff` alone compares the working tree with the index and misses corruption already
    staged into that index; `--cached` alone misses unstaged bytes. Both sides are checked,
    index flags must be ordinary cached files, and porcelain status is a final closed-world
    check. Any git error is dirty, never a pass.
    """
    commands = (
        ["git", "diff", "--quiet", "--", *paths],
        ["git", "diff", "--cached", "--quiet", "HEAD", "--", *paths],
    )
    for command in commands:
        if _completed(command).returncode != 0:
            return False
    flags = _completed(["git", "ls-files", "-v", "--", *paths])
    flag_lines = [line for line in flags.stdout.splitlines() if line]
    if flags.returncode != 0 or len(flag_lines) != len(paths):
        return False
    if any(not line.startswith(b"H ") for line in flag_lines):
        return False
    status = _completed(["git", "status", "--porcelain=v1", "--", *paths])
    return status.returncode == 0 and not status.stdout.strip()


def runtime_platform() -> tuple[str, str]:
    """The running platform as (system, machine); a seam the tests pin honestly."""
    return platform.system(), platform.machine()


def runtime_torch_version() -> str | None:
    """The importable torch build's version string, or None when torch is absent."""
    try:
        import torch
    except ImportError:
        return None
    version = getattr(torch, "__version__", None)
    return str(version) if version else None


def declared_torch_version(root: Path) -> str | None:
    """The torch build the protected artifact declares as its generator, or None.

    D113 put `raft.torch_version` into the evidence bytes; D115 makes that declaration the
    reproduction contract. A runtime torch whose version string differs cannot regenerate the
    artifact's own provenance line, so byte equality is impossible before numerics are even
    considered, and the driver says so instead of discovering it after the sweep.
    """
    try:
        payload = json.loads((root / FLOW_GAIN_SEEDS).read_text())
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    raft = payload.get("raft")
    if not isinstance(raft, dict):
        return None
    version = raft.get("torch_version")
    return version if isinstance(version, str) and version else None


def declared_numeric_runtime_refusals(root: Path) -> list[str]:
    """Reasons the protected artifact's numeric-runtime provenance is not the pinned contract.

    Exact package versions do not imply exact floating-point kernels: OpenCV, oneDNN and
    glibc/libm dispatch by CPU feature, and reduction order can follow thread count. The
    artifact must therefore declare the narrowed x86-64-v2 numerical runtime and exact probe
    readbacks it was generated under.
    """
    try:
        payload = json.loads((root / FLOW_GAIN_SEEDS).read_text())
    except (OSError, json.JSONDecodeError):
        return [f"the protected artifact {FLOW_GAIN_SEEDS} cannot be parsed for numeric runtime"]
    expected = canonical_provenance(CANONICAL_ENV)
    probe_error = None
    try:
        expected_probes = expected_probe_manifest(root)
        expected_torch_probe = expected_probe_manifest(root, torch_only=True)
    except ProbeContractError as exc:
        probe_error = str(exc)
        expected_probes = None
        expected_torch_probe = None
    if expected_probes is not None:
        expected["numeric_probe_pre_measurement"] = expected_probes
        expected["numeric_probe_pre_artifact_write"] = expected_probes
    actual = payload.get("numerical_runtime") if isinstance(payload, dict) else None
    reasons = []
    if probe_error is not None:
        reasons.append(f"the canonical numerical probe contract cannot be enforced: {probe_error}")
    if not exact_probe_json_equal(actual, expected):
        reasons.append(
            f"the protected artifact {FLOW_GAIN_SEEDS} does not declare exact numerical_runtime "
            "provenance for the canonical CPU ISA/thread contract; its measured bytes are not "
            "a portable exact reproduction boundary.")
    raft = payload.get("raft") if isinstance(payload, dict) else None
    if not isinstance(raft, dict):
        reasons.append(f"the protected artifact {FLOW_GAIN_SEEDS} has no raft arm")
    else:
        expected_raft = {
            "torch_num_threads": 1,
            "torch_num_interop_threads": 1,
            "torch_deterministic_algorithms": True,
        }
        actual_raft = {key: raft.get(key) for key in expected_raft}
        if not exact_probe_json_equal(actual_raft, expected_raft):
            reasons.append(
                f"the protected artifact {FLOW_GAIN_SEEDS} does not declare the pinned torch "
                f"execution values {expected_raft!r}; got {actual_raft!r}.")
        if (expected_torch_probe is not None
                and not exact_probe_json_equal(raft.get("numeric_probe_torch"), expected_torch_probe)):
            reasons.append(
                f"the protected artifact {FLOW_GAIN_SEEDS} does not declare exact torch "
                "numerical-probe readbacks for the committed probe contract.")
    return reasons


def runtime_refusals(system: str, machine: str, torch_version: str | None,
                     declared: str | None) -> list[str]:
    """Every reason this runtime cannot exactly reproduce the protected headline; empty is a go.

    Pure and platform-injected so the validate lane exercises the macOS-shaped refusal on
    macOS itself without torch. The refusal is deliberately not overridable: outside the
    pinned tuple the gate simply does not adjudicate, and the measurement scripts remain
    directly runnable as a development path.
    """
    reasons = []
    if torch_version is None:
        reasons.append(
            "torch is not importable. Install the `flow` extra; a missing RAFT runtime "
            "cannot masquerade as reproduction through the carry-over path.")
    if declared is None:
        reasons.append(
            f"the protected artifact {FLOW_GAIN_SEEDS} declares no raft.torch_version "
            "provenance, so exact reproduction has no runtime contract to enforce.")
    if system != PINNED_SYSTEM or machine not in PINNED_MACHINES:
        machines = " or ".join(PINNED_MACHINES)
        reasons.append(
            f"exact reproduction is pinned to {PINNED_SYSTEM} ({machines}) "
            f"(docs/DECISIONS.md D115); this runtime is {system}/{machine}. PyTorch publishes "
            "no +cpu wheel for every platform, so the artifact's embedded torch provenance is "
            "platform-split by construction, and numerical-library byte equality outside the "
            "pin is unclaimed evidence, not a result. The measurement scripts remain runnable "
            "directly as a development path; their output there is not reproduction.")
    if torch_version is not None and declared is not None and torch_version != declared:
        reasons.append(
            f"runtime torch {torch_version} does not match the artifact's declared "
            f"torch_version {declared}; the embedded provenance line alone makes byte "
            "equality impossible, before any numerical behavior is considered.")
    return reasons


def sha256_file(path: Path) -> Fingerprint:
    """Hash a regular file without following a symlink, or fail closed."""
    if path.is_symlink() or not path.is_file():
        raise ProtectedArtifactError(f"protected artifact is absent or not a regular file: {path}")
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def fingerprint_protected(root: Path) -> dict[str, Fingerprint]:
    """Fingerprint every protected artifact; an omission is an exception, not a pass."""
    return {relative: sha256_file(root / relative) for relative in PROTECTED}


def _git_identity_text(argv: list[str], description: str) -> str:
    result = _completed(["git", *argv])
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise ProtectedArtifactError(f"{description} failed: {detail or 'git error'}")
    return result.stdout.decode("ascii", "strict").strip()


def _valid_object_id(value: str, object_format: str) -> bool:
    expected_length = 40 if object_format == "sha1" else 64
    return (len(value) == expected_length
            and all(character in "0123456789abcdef" for character in value))


def git_head_revision() -> str:
    """The immutable commit whose bytes are the reproduction input."""
    revision = _git_identity_text(["rev-parse", "--verify", "HEAD^{commit}"],
                                  "HEAD commit resolution")
    object_format = git_object_format()
    if not _valid_object_id(revision, object_format):
        raise ProtectedArtifactError(f"malformed git HEAD commit object id: {revision!r}")
    return revision


def git_object_format() -> str:
    """The repository object format, restricted to the two formats git content-addresses."""
    result = _completed(["git", "rev-parse", "--show-object-format"])
    object_format = result.stdout.decode("ascii", "replace").strip()
    if result.returncode != 0 or object_format not in ("sha1", "sha256"):
        raise ProtectedArtifactError(f"unsupported or unreadable git object format: {object_format!r}")
    return object_format


def git_head_identity() -> tuple[str, str, str]:
    """Exact `(commit, tree, object_format)` identity with replacement refs disabled."""
    object_format = git_object_format()
    commit = git_head_revision()
    tree = _git_identity_text(["rev-parse", "--verify", f"{commit}^{{tree}}"],
                              "HEAD tree resolution")
    if not _valid_object_id(tree, object_format):
        raise ProtectedArtifactError(f"malformed git HEAD tree object id: {tree!r}")
    return commit, tree, object_format


def committed_regular_entries(tree: str, object_format: str) -> dict[str, dict[str, str]]:
    """Regular-file blob identity in the exact committed tree; malformed shapes fail closed."""
    listing = _completed(["git", "ls-tree", "-r", "-z", "--full-tree", tree])
    if listing.returncode != 0:
        detail = listing.stderr.decode("utf-8", "replace").strip()
        raise ProtectedArtifactError(f"committed tree enumeration failed: {detail or 'git error'}")
    entries: dict[str, dict[str, str]] = {}
    for record in listing.stdout.split(b"\0"):
        if not record:
            continue
        try:
            meta, raw_name = record.split(b"\t", 1)
            mode_raw, type_raw, object_raw = meta.split(b" ", 2)
            mode = mode_raw.decode("ascii")
            entry_type = type_raw.decode("ascii")
            object_id = object_raw.decode("ascii")
        except (ValueError, UnicodeDecodeError) as exc:
            raise ProtectedArtifactError("malformed git ls-tree record") from exc
        name = os.fsdecode(raw_name)
        path = Path(name)
        if (not name or name.startswith(("/", "\\")) or path.is_absolute()
                or ".." in path.parts or "\\" in name):
            raise ProtectedArtifactError(f"unsafe committed path: {name!r}")
        if entry_type != "blob" or mode not in ("100644", "100755"):
            raise ProtectedArtifactError(
                f"committed path is not a regular blob file: {name!r} mode={mode} type={entry_type}")
        if not _valid_object_id(object_id, object_format):
            raise ProtectedArtifactError(f"malformed blob object id for {name!r}")
        if name in entries:
            raise ProtectedArtifactError(f"duplicate committed tree path: {name!r}")
        entries[name] = {"mode": mode, "object_id": object_id}
    return entries


def _git_blob_object_id(payload: bytes, object_format: str) -> str:
    digest = hashlib.new(object_format)
    digest.update(f"blob {len(payload)}\0".encode("ascii") + payload)
    return digest.hexdigest()


def copy_tracked_tree(destination: Path) -> dict[str, object]:
    """Extract immutable `HEAD` bytes into `destination` and return their custody manifest.

    This deliberately does not copy working-tree files. `git archive HEAD` remains the extraction
    mechanism, but custody is not tar bytes or file count alone: replacement-object resolution is
    disabled, the exact commit/tree/object format is resolved, every regular archive file is
    compared by path, mode, size and re-computed git blob object id with the committed tree, and
    path duplication/traversal/links/nonregular entries fail closed. Archive transformations such
    as export-ignore/export-subst therefore cannot silently alter evidence input bytes. The git
    executable and object database remain trusted machinery; that residual is documented rather
    than claimed away.
    """
    if not destination.is_dir() or any(destination.iterdir()):
        raise ProtectedArtifactError(
            "isolated measurement destination must already exist and be empty; refusing to "
            "overlay immutable HEAD input onto preexisting bytes")
    revision, tree, object_format = git_head_identity()
    committed = committed_regular_entries(tree, object_format)
    archive_result = subprocess.run(
        ["git", "--no-replace-objects", "archive", "--format=tar", revision],
        cwd=ROOT,
        check=False,
        capture_output=True,
        env=_git_environment(),
    )
    if archive_result.returncode != 0:
        detail = archive_result.stderr.decode("utf-8", "replace").strip()
        raise ProtectedArtifactError(
            f"git archive HEAD failed with exit {archive_result.returncode}: "
            f"{detail or 'no stderr'}")
    archive_bytes = archive_result.stdout
    entries: list[dict[str, object]] = []
    seen: set[str] = set()
    try:
        with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:") as archive:
            for member in archive:
                name = member.name
                path = Path(name)
                if (not name or name.startswith(("/", "\\")) or path.is_absolute()
                        or ".." in path.parts or "\\" in name):
                    raise ProtectedArtifactError(f"unsafe git archive path: {name!r}")
                if member.isdir():
                    (destination / name).mkdir(parents=True, exist_ok=True)
                    continue
                if not member.isreg():
                    raise ProtectedArtifactError(
                        f"git archive member is not a regular file and is refused: {name!r}")
                if name in seen:
                    raise ProtectedArtifactError(f"duplicate git archive member: {name!r}")
                if name not in committed:
                    raise ProtectedArtifactError(f"git archive member is absent from the committed tree: {name!r}")
                seen.add(name)
                target = destination / name
                target.parent.mkdir(parents=True, exist_ok=True)
                source = archive.extractfile(member)
                if source is None:
                    raise ProtectedArtifactError(f"git archive member cannot be read: {name!r}")
                with source:
                    payload = source.read()
                size = len(payload)
                object_id = _git_blob_object_id(payload, object_format)
                expected = committed[name]
                if object_id != expected["object_id"]:
                    raise ProtectedArtifactError(
                        f"git archive bytes do not verify as committed blob {expected['object_id']} "
                        f"for {name!r}; archive transformation or object substitution is refused")
                archive_mode = member.mode & 0o777
                # Git stores only the executable bit. Its tar writer commonly emits 0664 for
                # non-executable files and 0775 for executable files, so exact permission bits
                # are archive encoding, not committed input identity. The executable class must
                # match exactly; extraction normalizes the ordinary write bit away.
                expected_executable = expected["mode"] == "100755"
                archive_executable = bool(archive_mode & 0o111)
                if archive_executable != expected_executable:
                    raise ProtectedArtifactError(
                        f"git archive executable mode {archive_mode:o} does not match committed mode "
                        f"{expected['mode']} for {name!r}")
                mode = 0o755 if expected_executable else 0o644
                atomic_write_bytes(target, payload)
                target.chmod(mode)
                entries.append({
                    "path": name,
                    "sha256": hashlib.sha256(payload).hexdigest(),
                    "size": size,
                    "mode": format(mode, "04o"),
                    "archive_mode": format(archive_mode, "04o"),
                    "git_object_id": object_id,
                    "git_mode": expected["mode"],
                    "object_hash_verified": True,
                })
    except (OSError, tarfile.TarError, ProtectedArtifactError) as exc:
        raise ProtectedArtifactError(f"git archive HEAD extraction failed closed: {exc}") from exc
    missing = sorted(set(committed) - seen)
    extra = sorted(seen - set(committed))
    if missing or extra:
        raise ProtectedArtifactError(
            "git archive file set does not equal the committed regular-file tree; "
            f"missing={missing[:4]} extra={extra[:4]}")
    entries.sort(key=lambda entry: str(entry["path"]))
    manifest_payload = json.dumps(entries, sort_keys=True, separators=(",", ":"))
    return {
        "method": "git archive HEAD, audited regular-file extraction with blob-object verification",
        "head_revision": revision,
        "head_commit": revision,
        "head_tree": tree,
        "object_format": object_format,
        "replacement_objects_disabled": True,
        "blob_object_hashes_verified": True,
        "archive_sha256": hashlib.sha256(archive_bytes).hexdigest(),
        "archive_bytes": len(archive_bytes),
        "tracked_file_count": len(entries),
        "input_manifest_sha256": hashlib.sha256(manifest_payload.encode()).hexdigest(),
        "entries": entries,
        "working_tree_bytes_copied": False,
        "untracked_files_copied": False,
    }

def fingerprint_mismatches(expected: dict[str, Fingerprint],
                           actual: dict[str, Fingerprint]) -> list[str]:
    """List protected paths whose byte fingerprints differ, including absence as a mismatch."""
    mismatches = []
    for relative in PROTECTED:
        if relative not in actual:
            mismatches.append(f"{relative}: omitted")
        elif actual[relative] != expected.get(relative):
            before = expected.get(relative)
            after = actual[relative]
            mismatches.append(
                f"{relative}: expected sha256={before[0] if before else '<absent>'} "
                f"size={before[1] if before else '<absent>'}, "
                f"got sha256={after[0]} size={after[1]}")
    for relative in actual:
        if relative not in PROTECTED:
            mismatches.append(f"{relative}: unexpected protected fingerprint entry")
    return mismatches


def _compact_scalar(value: object) -> str:
    text = repr(value)
    return text if len(text) <= 96 else text[:93] + "..."


def flow_gain_scalar_diagnostic(expected_path: Path, actual_path: Path, *, limit: int = 4) -> str:
    """Bounded machine-readable scalar diff summary for CI failure diagnosis.

    This is diagnostic output only; byte equality remains the gate. It cannot prove which
    dependency caused a mismatch, but it prevents every cross-host failure from being reduced
    to two opaque SHA256 strings while the temporary isolated tree is still available.
    """
    try:
        before = json.loads(expected_path.read_text())
        after = json.loads(actual_path.read_text())
        delta = scalar_delta(before, after)
    except (OSError, TypeError, json.JSONDecodeError) as exc:
        return f"scalar diagnostic unavailable: {exc}"
    parts = []
    for kind in ("measurement", "provenance", "other"):
        differences = delta[f"{kind}_scalar_differences"]
        additions = delta[f"{kind}_key_additions"]
        removals = delta[f"{kind}_key_removals"]
        parts.append(
            f"{kind}: differences={len(differences)} additions={len(additions)} removals={len(removals)}")
        examples = []
        for row in differences[:limit]:
            examples.append(
                f"diff {row['json_path']} {_compact_scalar(row.get('before'))} -> "
                f"{_compact_scalar(row.get('after'))}")
        for row in additions[:limit]:
            examples.append(f"add {row['json_path']}={_compact_scalar(row.get('after'))}")
        for row in removals[:limit]:
            examples.append(f"remove {row['json_path']}={_compact_scalar(row.get('before'))}")
        if examples:
            parts.append(f"{kind} examples: " + " | ".join(examples))
    return "; ".join(parts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--evidence-dir",
        default=os.environ.get("CYCLEGRAPH_REPRODUCE_EVIDENCE_DIR",
                               "/tmp/cyclegraph-reproduction-evidence"),
        help="preserved output directory for raw command logs and the execution record")
    args = parser.parse_args([] if argv is None else argv)

    source_input_paths: Iterable[str]
    source_commit = None
    source_tree_id = None
    source_object_format = None
    source_entries: dict[str, dict[str, str]] = {}
    try:
        source_commit, source_tree_id, source_object_format = git_head_identity()
        source_entries = committed_regular_entries(source_tree_id, source_object_format)
        source_input_paths = source_entries.keys()
        source_input_error = None
    except ProtectedArtifactError as exc:
        source_input_paths = ()
        source_input_error = str(exc)
    try:
        evidence_base = Path(args.evidence_dir).expanduser().resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        print(f"REFUSING: reproduction evidence output is not admitted: path cannot be "
              f"canonicalized: {exc}", file=sys.stderr)
        return 2
    try:
        evidence_base.relative_to(ROOT.resolve(strict=False))
        inside_repository = True
    except ValueError:
        inside_repository = False
    protected_alias = protected_output_alias(ROOT, evidence_base)
    tracked_alias = tracked_input_alias(ROOT, evidence_base, source_input_paths)
    if (source_input_error is not None or protected_alias is not None or tracked_alias is not None
            or inside_repository):
        if inside_repository:
            detail = "evidence directory is inside the repository input tree"
        elif source_input_error is not None:
            detail = f"committed input identity cannot be resolved: {source_input_error}"
        else:
            alias = protected_alias if protected_alias is not None else tracked_alias
            kind = "protected reference artifact" if protected_alias is not None else "tracked input"
            detail = f"evidence directory aliases {kind} {alias}"
        print(f"REFUSING: reproduction evidence output is not admitted: {detail}; derived "
              "evidence is never a rewrite target for inputs or reference evidence", file=sys.stderr)
        return 2

    started_monotonic = time.monotonic()
    started_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    try:
        evidence_dir = prepare_evidence_dir(evidence_base)
    except OSError as exc:
        print(f"REFUSING: reproduction evidence directory cannot be created before measurement: {exc}",
              file=sys.stderr)
        return 2

    started_host_fingerprint = host_fingerprint()
    source_identity = {
        "commit": source_commit or "unresolved",
        "tree": source_tree_id or "unresolved",
        "object_format": source_object_format or "unresolved",
        "replacement_objects_disabled": True,
        "resolution_error": source_input_error,
        "custody_input_blobs": custody_input_blobs(source_entries),
    }
    record: dict[str, object] = machine_class_evidence(
        BYTE_REPRODUCTION_LANE,
        source_identity,
        what_this_is=(
            "Implementation-generated execution record for one byte-reproduction driver invocation. "
            "It preserves raw command stdout/stderr byte logs, immutable HEAD input-custody metadata, "
            "protected before/after fingerprints, command exit codes, durations and the final verdict. "
            "It is not independent verification: an independent auditor must inspect it or regenerate "
            "under the same declared boundary. A pass is repeatability evidence only for the machine "
            "class and exact runtime on which it ran; it is not arbitrary-host evidence, not macOS "
            "evidence, and not a scientific, exposure or corpus measurement claim."))
    record.update({
        "independence": "implementation-generated; independent verification not implied",
        "machine_class_scope_only": True,
        "arbitrary_host_byte_equality_claimed": False,
        "scientific_or_exposure_claimed": False,
        "started_at_utc": started_at,
        "evidence_directory": str(evidence_dir),
        "raw_logs_preserved": True,
        "environment_recorded": False,
        "host_fingerprint": started_host_fingerprint,
    })
    command_records: list[dict[str, object]] = []
    failures: list[str] = []

    def finish(verdict: str, code: int) -> int:
        ended_host_fingerprint = host_fingerprint()
        stability_mismatches = fingerprint_stability_mismatches(
            started_host_fingerprint, ended_host_fingerprint)
        record["host_fingerprint_end"] = ended_host_fingerprint
        record["host_fingerprint_stability"] = {
            "compared": True,
            "mismatches": stability_mismatches,
            "stable": not stability_mismatches,
        }
        if stability_mismatches and verdict == "pass-machine-class-scoped-byte-equality":
            failures.append(
                "machine-class fingerprint changed during reproduction: "
                + "; ".join(stability_mismatches))
            verdict = "fail-machine-class-changed-during-run"
            code = 1
        record["verdict"] = verdict
        record["failures"] = failures
        record["commands"] = command_records
        record["ended_at_utc"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        record["duration_seconds"] = time.monotonic() - started_monotonic
        if verdict == "pass-machine-class-scoped-byte-equality":
            evidence_failures = machine_class_evidence_failures(record, BYTE_REPRODUCTION_LANE)
            if evidence_failures:
                failures.extend(evidence_failures)
                verdict = "fail-machine-class-evidence-incomplete"
                code = 1
                record["verdict"] = verdict
                record["failures"] = failures
        record_path = evidence_dir / "execution-record.json"
        write_protected = protected_output_alias(ROOT, record_path)
        write_tracked = tracked_input_alias(ROOT, record_path, source_input_paths)
        if write_protected is not None or write_tracked is not None:
            alias = write_protected if write_protected is not None else write_tracked
            kind = "protected reference artifact" if write_protected is not None else "tracked input"
            print(f"REFUSING: execution record aliases {kind} {alias} at write time; derived "
                  "evidence was not written", file=sys.stderr)
            return 1
        try:
            atomic_write_text_once(
                record_path, json.dumps(record, allow_nan=False, indent=1, sort_keys=True) + "\n")
        except (OSError, ValueError, TypeError, RecursionError) as exc:
            print(f"REFUSING: execution record could not be written: {exc}", file=sys.stderr)
            return 1 if code == 0 else code
        print(f"reproduce execution evidence written to {evidence_dir}", file=sys.stderr)
        return code

    tree_problems = git_tree_problems()
    record["input_tree_status"] = {
        "strict_clean_tree_required": True,
        "problems": tree_problems,
        "untracked_nonignored_files_refused": True,
        "staged_changes_refused": True,
    }
    if tree_problems:
        failures.extend(tree_problems)
        print("REFUSING: the reproduction source tree is not exactly HEAD; commit, restore or "
              "remove every tracked/untracked input change first.", file=sys.stderr)
        return finish("refused-dirty-input-tree", 2)

    if not git_diff_quiet(*PROTECTED):
        failures.append("a protected headline artifact is dirty in the index or working tree")
        print("REFUSING: a protected headline artifact is dirty in the index or working tree "
              "before reproduction; commit or restore it first.", file=sys.stderr)
        return finish("refused-dirty-protected-artifact", 2)
    try:
        baseline = fingerprint_protected(ROOT)
    except ProtectedArtifactError as exc:
        failures.append(str(exc))
        print(f"REFUSING: {exc}", file=sys.stderr)
        return finish("refused-protected-artifact-unreadable", 2)
    record["baseline_protected_fingerprints"] = baseline

    system, machine = runtime_platform()
    refusals = runtime_refusals(system, machine, runtime_torch_version(),
                                declared_torch_version(ROOT))
    refusals.extend(declared_numeric_runtime_refusals(ROOT))
    refusals.extend(canonical_container_mismatches())
    refusals.extend(canonical_cpu_mismatches())
    checkpoint_refusals, checkpoint_record = raft_checkpoint_preflight(ROOT)
    refusals.extend(checkpoint_refusals)
    record["raft_checkpoint_preflight"] = checkpoint_record
    record["runtime_refusals"] = refusals
    if refusals:
        failures.extend(refusals)
        for reason in refusals:
            print(f"REFUSING: {reason}", file=sys.stderr)
        return finish("refused-runtime-or-input-preflight", 2)

    py = sys.executable
    step_counter = 0

    def execute(command: list[str], workspace: Path, env: dict[str, str]) -> None:
        nonlocal step_counter
        step_counter += 1
        script = Path(command[1]).stem if len(command) > 1 else "command"
        outcome = run(command, workspace, env=env, evidence_dir=evidence_dir,
                      step_name=f"{step_counter:02d}-{script}")
        if outcome is not None:
            command_records.append(outcome)
            exit_code = outcome.get("exit_code")
            if exit_code != 0:
                raise subprocess.CalledProcessError(
                    int(exit_code) if isinstance(exit_code, int) else 1, command)

    try:
        with tempfile.TemporaryDirectory(prefix="cyclegraph-reproduce-") as temporary:
            workspace = Path(temporary)
            custody = copy_tracked_tree(workspace)
            record["input_custody"] = custody
            copied = fingerprint_protected(workspace)
            copy_mismatches = fingerprint_mismatches(baseline, copied)
            record["extracted_protected_fingerprints"] = copied
            if copy_mismatches:
                raise ProtectedArtifactError(
                    "isolated HEAD extraction is not byte-identical to the clean protected baseline: "
                    + "; ".join(copy_mismatches))
            for relative in PROTECTED:
                (workspace / relative).unlink()

            canonical_env = canonical_subprocess_env()
            install_isolated_capability(workspace, canonical_env)
            # `src` is a layout, not a self-importing package path. Import exactly the
            # isolated immutable HEAD extraction rather than whichever source snapshot the dependency
            # image happened to install.
            canonical_env["PYTHONPATH"] = str(workspace / "src")
            execute([py, "scripts/measure_flow_gain_seeds.py", "--seeds", "20", "--raft-seeds", "10"],
                    workspace, canonical_env)
            execute([py, "scripts/summarise_seed_intervals.py"], workspace, canonical_env)
            execute([py, "scripts/make_readme_figure.py"], workspace, canonical_env)
            execute([py, "scripts/export_paper_tables.py", "--check"], workspace, canonical_env)
            execute([py, "scripts/export_zenodo_metadata.py", "--check"], workspace, canonical_env)
            # Issue #17 end-state hook: the committed stakes artifact must be exactly what
            # the reproduced measurement inputs recompute. `--check` only reads; it never
            # writes the artifact. The check runs inside the isolated copy, so it is a
            # statement about the reproduced bytes, not about whichever inputs happen to be committed.
            execute([py, "scripts/stakes.py", "--check"], workspace, canonical_env)
            # The held-out comparator outcome is never regenerated: its seeds are spent by
            # execution. When a post-freeze tracked artifact exists in the isolated copy,
            # reproduction audits its schema/provenance and otherwise leaves the prefreeze
            # absence untouched.
            if (workspace / "results" / "flow_gain_prior_methods.json").exists():
                execute([py, "scripts/measure_flow_gain_prior_methods.py", "--check"],
                        workspace, canonical_env)
            reproduced = fingerprint_protected(workspace)
            record["reproduced_protected_fingerprints"] = reproduced
            flow_diagnostic = None
            if baseline.get(FLOW_GAIN_SEEDS) != reproduced.get(FLOW_GAIN_SEEDS):
                flow_diagnostic = flow_gain_scalar_diagnostic(
                    ROOT / FLOW_GAIN_SEEDS, workspace / FLOW_GAIN_SEEDS)
                record["flow_gain_scalar_diagnostic"] = flow_diagnostic
    except (OSError, ProtectedArtifactError, subprocess.CalledProcessError) as exc:
        failures.append(f"isolated reproduction failed closed: {exc}")
        print(f"REFUSING: isolated reproduction failed closed: {exc}", file=sys.stderr)
        return finish("fail-isolated-reproduction", 1)

    try:
        current = fingerprint_protected(ROOT)
    except ProtectedArtifactError as exc:
        failures.append(str(exc))
        print(f"REFUSING: {exc}", file=sys.stderr)
        return finish("fail-protected-artifact-postcheck", 1)
    record["postrun_real_protected_fingerprints"] = current
    postrun_tree_problems = git_tree_problems()
    try:
        postrun_head = git_head_revision()
    except ProtectedArtifactError as exc:
        postrun_head = None
        postrun_tree_problems.append(str(exc))
    input_custody_record = record.get("input_custody")
    extraction_head = (input_custody_record.get("head_revision")
                       if isinstance(input_custody_record, dict) else None)
    record["postrun_input_tree_status"] = {
        "problems": postrun_tree_problems,
        "head_revision": postrun_head,
        "head_matches_extracted_input": postrun_head == extraction_head,
    }
    if postrun_tree_problems or postrun_head != extraction_head:
        custody_failure = (
            "the source tree or HEAD changed during reproduction; the isolated measurement is "
            "still immutable-input evidence for its recorded revision, but this invocation cannot "
            "be admitted as clean reproduction of the checkout")
        failures.append(custody_failure)
        print(f"REFUSING: {custody_failure}", file=sys.stderr)
        return finish("fail-input-custody-changed-during-run", 1)
    real_mismatches = fingerprint_mismatches(baseline, current)
    if real_mismatches:
        failures.extend("real protected artifact changed: " + mismatch
                        for mismatch in real_mismatches)
        print("REFUSING: a real protected headline artifact changed during reproduction: "
              + "; ".join(real_mismatches), file=sys.stderr)
        return finish("fail-real-protected-artifact-changed", 1)

    mismatches = fingerprint_mismatches(baseline, reproduced)
    record["byte_comparison"] = {
        "protected_mismatches": mismatches,
        "byte_equal": not mismatches,
        "comparison": "sha256 plus exact byte length for every protected artifact",
    }
    if mismatches:
        failures.extend(mismatches)
        message = ("REFUSING: isolated reproduction did not reproduce every protected headline "
                   "artifact byte-for-byte: " + "; ".join(mismatches))
        if flow_diagnostic is not None:
            message += "\nscalar diagnostic: " + flow_diagnostic
        print(message, file=sys.stderr)
        return finish("fail-byte-mismatch", 1)
    result = finish("pass-machine-class-scoped-byte-equality", 0)
    if result == 0:
        print("reproduce: protected headline artifacts reproduced exactly in an isolated immutable-HEAD copy.")
    return result

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
