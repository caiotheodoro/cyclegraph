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

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from diff_flow_gain_scalars import scalar_delta
from canonical_numeric_probes import (
    ProbeContractError,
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


def run(argv: list[str], cwd: Path, env: dict[str, str] | None = None) -> None:
    print("+ " + " ".join(argv), flush=True)
    subprocess.run(argv, cwd=cwd, check=True, env=env)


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
    if actual != expected:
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
        if actual_raft != expected_raft:
            reasons.append(
                f"the protected artifact {FLOW_GAIN_SEEDS} does not declare the pinned torch "
                f"execution values {expected_raft!r}; got {actual_raft!r}.")
        if expected_torch_probe is not None and raft.get("numeric_probe_torch") != expected_torch_probe:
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
    refusals.extend(declared_numeric_runtime_refusals(ROOT))
    refusals.extend(canonical_container_mismatches())
    refusals.extend(canonical_cpu_mismatches())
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

            canonical_env = canonical_subprocess_env()
            # `src` is a layout, not a self-importing package path. Import exactly the
            # isolated tracked copy rather than whichever source snapshot the dependency
            # image happened to install.
            canonical_env["PYTHONPATH"] = str(workspace / "src")
            run([py, "scripts/measure_flow_gain_seeds.py", "--seeds", "20", "--raft-seeds", "10"],
                workspace, env=canonical_env)
            run([py, "scripts/summarise_seed_intervals.py"], workspace, env=canonical_env)
            run([py, "scripts/make_readme_figure.py"], workspace, env=canonical_env)
            run([py, "scripts/export_paper_tables.py", "--check"], workspace, env=canonical_env)
            run([py, "scripts/export_zenodo_metadata.py", "--check"], workspace, env=canonical_env)
            # Issue #17 end-state hook: the committed stakes artifact must be exactly what
            # the reproduced measurement inputs recompute. `--check` only reads; it never
            # writes the artifact and never turns the blocked BLS partial into a complete
            # outcome. The check runs inside the isolated copy, so it is a statement about
            # the reproduced bytes, not about whichever inputs happen to be committed.
            run([py, "scripts/stakes.py", "--check"], workspace, env=canonical_env)
            # The held-out comparator outcome is never regenerated: its seeds are spent by
            # execution. When a post-freeze tracked artifact exists in the isolated copy,
            # reproduction audits its schema/provenance and otherwise leaves the prefreeze
            # absence untouched.
            if (workspace / "results" / "flow_gain_prior_methods.json").exists():
                run([py, "scripts/measure_flow_gain_prior_methods.py", "--check"],
                    workspace, env=canonical_env)
            reproduced = fingerprint_protected(workspace)
            flow_diagnostic = None
            if baseline.get(FLOW_GAIN_SEEDS) != reproduced.get(FLOW_GAIN_SEEDS):
                flow_diagnostic = flow_gain_scalar_diagnostic(
                    ROOT / FLOW_GAIN_SEEDS, workspace / FLOW_GAIN_SEEDS)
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
        message = ("REFUSING: isolated reproduction did not reproduce every protected headline "
                   "artifact byte-for-byte: " + "; ".join(mismatches))
        if flow_diagnostic is not None:
            message += "\nscalar diagnostic: " + flow_diagnostic
        print(message, file=sys.stderr)
        return 1
    print("reproduce: protected headline artifacts reproduced exactly in an isolated copy.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
