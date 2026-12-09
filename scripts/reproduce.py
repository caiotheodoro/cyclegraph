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

Exact reproduction is platform-scoped (docs/DECISIONS.md D115). The protected artifact embeds
the generating torch build's version string verbatim, PyTorch publishes no `+cpu` macOS wheel,
and numerical-library bytes differ across operating systems and architectures, so byte-exact
reproduction is pinned to Linux x86_64 with the torch build the artifact itself declares. A
runtime outside that pin is refused before any measurement, loudly and early, rather than
failing the byte comparison after the full sweep. The measurement scripts remain directly
runnable anywhere as an ungated development path; what they produce there is a measurement,
never reproduction of the protected bytes.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROTECTED = (
    "results/flow_gain_seeds.json",
    "results/flow_gain_seed_intervals.json",
    "docs/assets/fig-flow-gain-light.svg",
    "docs/assets/fig-flow-gain-dark.svg",
)

# The platform tuple exact reproduction is pinned to (D115). Outside it the byte comparison
# is unclaimable: the artifact embeds torch's platform-split version string, and no evidence
# covers numerical-library byte equality across operating systems or architectures.
PINNED_SYSTEM = "Linux"
PINNED_MACHINES = ("x86_64", "AMD64")
FLOW_GAIN_SEEDS = "results/flow_gain_seeds.json"

Fingerprint = tuple[str, int]  # (sha256 hex digest, exact byte length)


class ProtectedArtifactError(RuntimeError):
    """A protected artifact or the isolated tracked-tree copy is not exactly auditable."""


def run(argv: list[str], cwd: Path) -> None:
    print("+ " + " ".join(argv), flush=True)
    subprocess.run(argv, cwd=cwd, check=True)


def _completed(argv: list[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(argv, cwd=ROOT, check=False, capture_output=True)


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


def _tracked_files() -> list[str]:
    result = _completed(["git", "ls-files", "-z"])
    if result.returncode != 0:
        raise ProtectedArtifactError("git ls-files failed; the tracked tree cannot be copied")
    names = []
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        name = os.fsdecode(raw)
        path = Path(name)
        if path.is_absolute() or ".." in path.parts:
            raise ProtectedArtifactError(f"unsafe tracked path: {name!r}")
        names.append(name)
    return names


def copy_tracked_tree(destination: Path) -> None:
    """Copy tracked file bytes into `destination`; untracked private/result data is excluded."""
    for name in _tracked_files():
        source = ROOT / name
        target = destination / name
        if source.is_symlink() or not source.is_file():
            raise ProtectedArtifactError(f"tracked path is absent or not a regular file: {name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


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


def main() -> int:
    if not git_diff_quiet(*PROTECTED):
        print("REFUSING: a protected headline artifact is dirty in the index or working tree "
              "before reproduction; commit or restore it first.", file=sys.stderr)
        return 2
    try:
        baseline = fingerprint_protected(ROOT)
    except ProtectedArtifactError as exc:
        print(f"REFUSING: {exc}", file=sys.stderr)
        return 2
    system, machine = runtime_platform()
    refusals = runtime_refusals(system, machine, runtime_torch_version(),
                                declared_torch_version(ROOT))
    if refusals:
        for reason in refusals:
            print(f"REFUSING: {reason}", file=sys.stderr)
        return 2

    py = sys.executable
    try:
        with tempfile.TemporaryDirectory(prefix="cyclegraph-reproduce-") as temporary:
            workspace = Path(temporary)
            copy_tracked_tree(workspace)
            copied = fingerprint_protected(workspace)
            copy_mismatches = fingerprint_mismatches(baseline, copied)
            if copy_mismatches:
                raise ProtectedArtifactError(
                    "isolated pre-copy is not byte-identical: " + "; ".join(copy_mismatches))
            for relative in PROTECTED:
                (workspace / relative).unlink()

            run([py, "scripts/measure_flow_gain_seeds.py", "--seeds", "20", "--raft-seeds", "10"],
                workspace)
            run([py, "scripts/summarise_seed_intervals.py"], workspace)
            run([py, "scripts/make_readme_figure.py"], workspace)
            run([py, "scripts/export_paper_tables.py", "--check"], workspace)
            run([py, "scripts/export_zenodo_metadata.py", "--check"], workspace)
            reproduced = fingerprint_protected(workspace)
    except (OSError, ProtectedArtifactError, subprocess.CalledProcessError) as exc:
        print(f"REFUSING: isolated reproduction failed closed: {exc}", file=sys.stderr)
        return 1

    try:
        current = fingerprint_protected(ROOT)
    except ProtectedArtifactError as exc:
        print(f"REFUSING: {exc}", file=sys.stderr)
        return 1
    real_mismatches = fingerprint_mismatches(baseline, current)
    if real_mismatches:
        print("REFUSING: a real protected headline artifact changed during reproduction: "
              + "; ".join(real_mismatches), file=sys.stderr)
        return 1

    mismatches = fingerprint_mismatches(baseline, reproduced)
    if mismatches:
        print("REFUSING: isolated reproduction did not reproduce every protected headline "
              "artifact byte-for-byte: " + "; ".join(mismatches), file=sys.stderr)
        return 1
    print("reproduce: protected headline artifacts reproduced exactly in an isolated copy.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
