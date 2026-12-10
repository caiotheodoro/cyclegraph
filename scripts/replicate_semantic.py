"""Independent semantic numerical replication of the synthetic flow-gain headline.

This driver exists because arbitrary heterogeneous-host byte reproduction is falsified for
this stack (docs/DECISIONS.md D119): one completed hosted CI reproduction regenerated the
protected artifact with identical length and provenance but exactly one measurement scalar
moved at one displayed unit, and an earlier hosted run failed a small torch probe before any
inference. Byte equality is therefore at most machine-class-scoped provenance, and no fixed
canonical runner currently exists. What CI can honestly establish on hosted heterogeneous
hardware is the separate scientific question: does an independent regeneration agree with the
immutable reference evidence within the governed semantic contract
(`scripts/semantic_reproduction_contract.json`)?

The gate, exactly:

1. The reference protected artifacts are never rewrite targets and never mutated; they are
   the immutable evidence the regeneration is compared against.
2. The full measurement regenerates in an isolated copy of the tracked tree under the
   canonical numerical runtime, with the torch probe preflight before any expensive work.
3. `results/flow_gain_seeds.json` and `results/flow_gain_seed_intervals.json` must agree with
   the reference under `scripts/compare_flow_gain_semantic.py`. Every tolerated movement is
   enumerated in the machine-readable report; nothing tolerated is invisible. Derived spread
   statistics are additionally recomputed from per-seed rows inside each artifact, so an
   aggregate cannot pass as an unexplained independent leaf movement.
4. Downstream consistency: the figures, paper tables and metadata are pure downstream
   functions of the measurement artifacts. Re-running them over the *reference* measurement
   bytes must regenerate the reference downstream bytes exactly (the figure generator is
   standard-library only) and the reference-input seed intervals must agree semantically;
   a failure there is pipeline nondeterminism, a finding, never a tolerated movement.
5. Byte equality of every regenerated file is recorded in the report as provenance. It is
   not the gate on a heterogeneous host, and a byte-equal result here is one host sample,
   not a portability theorem.

Exit 0 is semantic numerical replication within the frozen contract. It is never labelled
byte reproduction.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import reproduce
from artifact_io import atomic_write_text
from compare_flow_gain_semantic import (
    SemanticContractError,
    compare_artifact_files,
    load_semantic_contract,
    spec_for_artifact,
)
from canonical_numeric_runtime import (
    canonical_container_mismatches,
    canonical_cpu_mismatches,
    canonical_subprocess_env,
)
from host_fingerprint import host_fingerprint

ROOT = Path(__file__).resolve().parent.parent
SEEDS = "results/flow_gain_seeds.json"
INTERVALS = "results/flow_gain_seed_intervals.json"
FIGURES = ("docs/assets/fig-flow-gain-light.svg", "docs/assets/fig-flow-gain-dark.svg")
CONTRACT = ROOT / "scripts" / "semantic_reproduction_contract.json"


def _run(argv: list[str], cwd: Path, env: dict[str, str]) -> tuple[int, str]:
    print("+ " + " ".join(argv), flush=True)
    proc = subprocess.run(argv, cwd=cwd, check=False, env=env,
                          capture_output=True, text=True)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "")[-2000:]
        return proc.returncode, tail
    return 0, ""


def _sha256_or_absent(path: Path) -> str:
    if not path.is_file() or path.is_symlink():
        return "absent"
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


def protected_report_path(path: Path) -> str | None:
    """Return the protected artifact `path` aliases, or None when it is safe as a report target.

    Exact path equality is not enough: `results/../results/flow_gain_seeds.json`, a symlinked
    parent, or an existing hard link must not become a write target for immutable evidence.
    """
    expanded = path.expanduser()
    resolved = expanded.resolve(strict=False)
    for relative in reproduce.PROTECTED:
        protected = (ROOT / relative).resolve(strict=False)
        if resolved == protected:
            return relative
        try:
            if expanded.exists() and protected.exists() and os.path.samefile(expanded, protected):
                return relative
        except OSError:
            # An unreadable candidate is not proof of safety here, but the subsequent atomic
            # write will fail closed rather than silently replacing protected bytes.
            pass
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-out", default="semantic_replication_report.json",
                        help="where the machine-readable comparison report is written")
    args = parser.parse_args(argv)

    report_path = Path(args.report_out)
    protected_target = protected_report_path(report_path)
    if protected_target is not None:
        print(f"REFUSING: --report-out aliases protected artifact {protected_target}; "
              "reference bytes are never report rewrite targets", file=sys.stderr)
        return 2

    report: dict[str, object] = {
        "schema_version": 1,
        "what_this_is": (
            "Independent semantic numerical replication report for the synthetic flow-gain "
            "headline. The comparison contract is scripts/semantic_reproduction_contract.json. "
            "The D119 leaf tolerances were fixed from stored quantization before the completed "
            "f9504ba replication outcome; the D120 aggregate/per-seed consistency control is a "
            "governed post-outcome tightening recorded as such. This is not byte reproduction "
            "and never claims it; byte equality flags are provenance only."),
        "decision": "docs/DECISIONS.md D119 and D120",
        "host_fingerprint": host_fingerprint(),
    }
    def finish(verdict: str, failures: list[str], code: int) -> int:
        report["verdict"] = verdict
        report["failures"] = failures
        report_path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(report_path, json.dumps(report, indent=1, sort_keys=True) + "\n")
        for failure in failures[:12]:
            print(f"semantic replication: {failure}", file=sys.stderr)
        print(f"semantic replication report written to {report_path}")
        return code

    failures: list[str] = []
    if not reproduce.git_diff_quiet(*reproduce.PROTECTED):
        return finish("fail", ["a protected headline artifact is dirty in the index or "
                               "working tree before replication; commit or restore it first"], 2)
    try:
        baseline = reproduce.fingerprint_protected(ROOT)
    except reproduce.ProtectedArtifactError as exc:
        return finish("fail", [str(exc)], 2)
    system, machine = reproduce.runtime_platform()
    refusals = reproduce.runtime_refusals(
        system, machine, reproduce.runtime_torch_version(), reproduce.declared_torch_version(ROOT))
    refusals.extend(reproduce.declared_numeric_runtime_refusals(ROOT))
    refusals.extend(canonical_container_mismatches())
    refusals.extend(canonical_cpu_mismatches())
    if refusals:
        return finish("fail", [f"runtime refusal: {reason}" for reason in refusals], 2)
    try:
        contract, contract_sha256 = load_semantic_contract(CONTRACT)
        seeds_spec = spec_for_artifact(contract, SEEDS)
        intervals_spec = spec_for_artifact(contract, INTERVALS)
    except SemanticContractError as exc:
        return finish("fail", [f"semantic contract error: {exc}"], 2)
    report["contract_sha256"] = contract_sha256

    py = sys.executable
    try:
        with tempfile.TemporaryDirectory(prefix="cyclegraph-replicate-") as temporary:
            workspace = Path(temporary)
            reproduce.copy_tracked_tree(workspace)
            for relative in reproduce.PROTECTED:
                (workspace / relative).unlink()

            # Torch preflight before any expensive work, with the diagnostic record captured.
            preflight_out = workspace / "preflight_torch_probe.json"
            rc, tail = _run([py, "scripts/preflight_torch_numeric_probe.py",
                             "--out", str(preflight_out)], workspace,
                            canonical_subprocess_env())
            if preflight_out.is_file():
                try:
                    report["torch_preflight"] = json.loads(preflight_out.read_text())
                except json.JSONDecodeError:
                    report["torch_preflight"] = "unparseable"
            if rc != 0:
                return finish("fail", [f"torch numerical preflight failed before measurement: {tail}"], 1)

            env = canonical_subprocess_env()
            env["PYTHONPATH"] = str(workspace / "src")
            steps = [
                [py, "scripts/measure_flow_gain_seeds.py", "--seeds", "20", "--raft-seeds", "10"],
                [py, "scripts/summarise_seed_intervals.py"],
                [py, "scripts/make_readme_figure.py"],
                [py, "scripts/export_paper_tables.py"],
                [py, "scripts/export_zenodo_metadata.py"],
            ]
            for step in steps:
                rc, tail = _run(step, workspace, env)
                if rc != 0:
                    return finish("fail", [f"regeneration step failed: {' '.join(step)}: {tail}"], 1)

            # Semantic comparison of the measurement artifacts: the hard gate.
            comparisons: dict[str, dict[str, object]] = {}
            for artifact, spec in ((SEEDS, seeds_spec), (INTERVALS, intervals_spec)):
                comparison = compare_artifact_files(ROOT / artifact, workspace / artifact, spec)
                comparisons[artifact] = comparison
                failures.extend(f"{artifact}: {failure}" for failure in comparison["failures"])
            report["semantic_comparisons"] = comparisons

            # Downstream byte equality over the regenerated inputs: provenance, not the gate.
            downstream: dict[str, object] = {}
            paper_dir = workspace / "paper" / "generated"
            real_paper_dir = ROOT / "paper" / "generated"
            downstream_files = list(FIGURES) + [".zenodo.json"]
            if paper_dir.is_dir() and real_paper_dir.is_dir():
                for generated_input in sorted(paper_dir.iterdir()):
                    downstream_files.append(f"paper/generated/{generated_input.name}")
            for relative in downstream_files:
                regenerated_hash = _sha256_or_absent(workspace / relative)
                reference_hash = _sha256_or_absent(ROOT / relative)
                downstream[relative] = {
                    "byte_equal": regenerated_hash == reference_hash,
                    "reference_sha256": reference_hash,
                    "regenerated_sha256": regenerated_hash,
                }
            report["downstream_byte_provenance"] = downstream

            # Downstream pipeline consistency: re-run every downstream generator over the
            # *reference* measurement bytes. Pure downstream functions of identical input must
            # regenerate identical bytes; the numpy-bootstrap interval artifact is compared
            # semantically because it is the numerical pipeline's own output.
            # copy2 mirrors copy_tracked_tree's byte copy of ephemeral isolated inputs; the
            # real reference bytes are only ever read, never written.
            shutil.copy2(ROOT / SEEDS, workspace / SEEDS)
            consistency_steps = [
                [py, "scripts/summarise_seed_intervals.py"],
                [py, "scripts/make_readme_figure.py"],
                [py, "scripts/export_paper_tables.py"],
                [py, "scripts/export_zenodo_metadata.py"],
            ]
            consistency_failures: list[str] = []
            for step in consistency_steps:
                rc, tail = _run(step, workspace, env)
                if rc != 0:
                    consistency_failures.append(f"consistency regeneration failed: {' '.join(step)}: {tail}")
            if not consistency_failures:
                for relative in list(FIGURES) + [".zenodo.json"]:
                    if _sha256_or_absent(workspace / relative) != _sha256_or_absent(ROOT / relative):
                        consistency_failures.append(
                            f"{relative}: pure downstream regeneration over reference input is "
                            "not byte-identical; pipeline nondeterminism is a finding")
                if real_paper_dir.is_dir():
                    for generated_file in sorted(real_paper_dir.iterdir()):
                        regenerated_path = workspace / "paper" / "generated" / generated_file.name
                        if _sha256_or_absent(regenerated_path) != _sha256_or_absent(generated_file):
                            consistency_failures.append(
                                f"paper/generated/{generated_file.name}: downstream regeneration "
                                "over reference input is not byte-identical")
                intervals_consistency = compare_artifact_files(
                    ROOT / INTERVALS, workspace / INTERVALS, intervals_spec)
                for failure in intervals_consistency["failures"]:
                    consistency_failures.append(
                        f"reference-input intervals pipeline inconsistency: {failure}")
            report["downstream_consistency"] = {
                "verdict": "fail" if consistency_failures else "pass",
                "failures": consistency_failures,
                "what_this_is": (
                    "Re-running the downstream generators over the immutable reference measurement "
                    "bytes. A pure downstream function of identical input must be byte-identical; "
                    "the bootstrap interval artifact is numerical and is compared semantically."),
            }
            failures.extend(consistency_failures)

            # The real protected artifacts must not have moved during any of this.
            try:
                current = reproduce.fingerprint_protected(ROOT)
            except reproduce.ProtectedArtifactError as exc:
                return finish("fail", [str(exc)], 1)
            drift = reproduce.fingerprint_mismatches(baseline, current)
            if drift:
                failures.extend(f"protected artifact drift: {row}" for row in drift)
    except (OSError, reproduce.ProtectedArtifactError) as exc:
        return finish("fail", [f"isolated replication failed closed: {exc}"], 1)

    if failures:
        return finish("fail", failures, 1)
    byte_flags = {
        relative: comparisons.get(relative, {}).get("byte_equal")
        for relative in (SEEDS, INTERVALS)
    }
    print("semantic replication pass: measurement artifacts agree within the governed "
          f"contract; byte equality provenance: {byte_flags}")
    return finish("pass", [], 0)


if __name__ == "__main__":
    raise SystemExit(main())
