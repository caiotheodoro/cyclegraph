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
   canonical numerical runtime, with the torch diagnostic preflight before any expensive work.
   Import, crash, malformed output, wrong-version/runtime-control failures, fixed-input drift
   and probe-shape/membership failures stop there. A well-formed numerical probe output-hash
   mismatch alone is exact-bit provenance (`proceed-with-exact-mismatch`), not an exact pass
   and not the scientific gate.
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
from collections.abc import Iterable
from pathlib import Path

import reproduce
from artifact_io import StrictJsonError, atomic_write_text_once, strict_json_loads_file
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
from host_fingerprint import fingerprint_stability_mismatches, host_fingerprint
from protected_outputs import install_isolated_capability, tracked_input_alias
from reproduction_evidence import (
    SEMANTIC_REPLICATION_LANE,
    custody_input_blobs,
    machine_class_evidence,
    machine_class_evidence_failures,
)

ROOT = Path(__file__).resolve().parent.parent
SEEDS = "results/flow_gain_seeds.json"
INTERVALS = "results/flow_gain_seed_intervals.json"
FIGURES = ("docs/assets/fig-flow-gain-light.svg", "docs/assets/fig-flow-gain-dark.svg")
CONTRACT_RELATIVE = "scripts/semantic_reproduction_contract.json"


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

    try:
        report_path = Path(args.report_out).expanduser().resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        print(f"REFUSING: --report-out cannot be canonicalized: {exc}", file=sys.stderr)
        return 2
    source_input_paths: Iterable[str]
    source_commit = None
    source_entries: dict[str, dict[str, str]] = {}
    try:
        source_commit, source_tree_id, source_object_format = reproduce.git_head_identity()
        source_entries = reproduce.committed_regular_entries(source_tree_id, source_object_format)
        source_input_paths = source_entries.keys()
        source_input_error = None
    except reproduce.ProtectedArtifactError as exc:
        source_input_paths = ()
        source_input_error = str(exc)
    if source_input_error is not None:
        print(f"REFUSING: committed input identity cannot be resolved, so a derived report "
              f"output cannot be admitted safely: {source_input_error}", file=sys.stderr)
        return 2
    protected_target = protected_report_path(report_path)
    if protected_target is not None:
        print(f"REFUSING: --report-out aliases protected artifact {protected_target}; "
              "reference bytes are never report rewrite targets", file=sys.stderr)
        return 2
    tracked_target = tracked_input_alias(ROOT, report_path, source_input_paths)
    if tracked_target is not None:
        print(f"REFUSING: --report-out aliases tracked input {tracked_target}; derived "
              "reports are never source or governance rewrite targets", file=sys.stderr)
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
    report: dict[str, object] = machine_class_evidence(
        SEMANTIC_REPLICATION_LANE,
        source_identity,
        what_this_is=(
            "Independent semantic numerical replication report for the synthetic flow-gain "
            "headline. The comparison contract is scripts/semantic_reproduction_contract.json. "
            "The D119 leaf tolerances were fixed from stored quantization before the completed "
            "f9504ba replication outcome; the D120 aggregate/per-seed consistency control is a "
            "governed post-outcome tightening recorded as such; the D121 diagnostic-probe "
            "correction is post-outcome lane-structure governance recorded as such. This is not "
            "byte reproduction and never claims it; byte equality flags and exact probe output "
            "hashes are provenance only."))
    report.update({
        "decision": "docs/DECISIONS.md D119, D120, D121 and D134",
        "host_fingerprint": started_host_fingerprint,
    })
    def finish(verdict: str, failures: list[str], code: int) -> int:
        ended_host_fingerprint = host_fingerprint()
        stability_mismatches = fingerprint_stability_mismatches(
            started_host_fingerprint, ended_host_fingerprint)
        report["host_fingerprint_end"] = ended_host_fingerprint
        report["host_fingerprint_stability"] = {
            "compared": True,
            "mismatches": stability_mismatches,
            "stable": not stability_mismatches,
        }
        if stability_mismatches and verdict == "pass":
            failures = list(failures) + [
                "machine-class fingerprint changed during replication: "
                + "; ".join(stability_mismatches)]
            verdict = "fail-machine-class-changed-during-run"
            code = 1
        report["verdict"] = verdict
        report["failures"] = failures
        if verdict == "pass":
            evidence_failures = machine_class_evidence_failures(report, SEMANTIC_REPLICATION_LANE)
            if evidence_failures:
                failures = list(failures) + evidence_failures
                verdict = "fail-machine-class-evidence-incomplete"
                code = 1
                report["verdict"] = verdict
                report["failures"] = failures
        write_protected = protected_report_path(report_path)
        write_tracked = tracked_input_alias(ROOT, report_path, source_input_paths)
        if write_protected is not None or write_tracked is not None:
            alias = write_protected if write_protected is not None else write_tracked
            kind = "protected artifact" if write_protected is not None else "tracked input"
            print(f"REFUSING: semantic replication report aliases {kind} {alias} at write "
                  "time; derived evidence was not written", file=sys.stderr)
            return 1
        report_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            atomic_write_text_once(
                report_path, json.dumps(report, allow_nan=False, indent=1, sort_keys=True) + "\n")
        except (OSError, FileExistsError, ValueError, TypeError, RecursionError) as exc:
            print(f"REFUSING: semantic replication report cannot be written once: {exc}",
                  file=sys.stderr)
            return 1
        for failure in failures[:12]:
            print(f"semantic replication: {failure}", file=sys.stderr)
        print(f"semantic replication report written to {report_path}")
        return code

    failures: list[str] = []
    tree_problems = reproduce.git_tree_problems()
    report["input_tree_status"] = {
        "strict_clean_tree_required": True,
        "problems": tree_problems,
        "untracked_nonignored_files_refused": True,
        "staged_changes_refused": True,
        "source_input_resolution_error": source_input_error,
    }
    if tree_problems:
        return finish("fail", ["the replication source tree is not exactly HEAD; commit, restore "
                               "or remove every tracked/untracked input change first: "
                               + " | ".join(tree_problems)], 2)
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
    checkpoint_refusals, checkpoint_record = reproduce.raft_checkpoint_preflight(ROOT)
    refusals.extend(checkpoint_refusals)
    report["raft_checkpoint_preflight"] = checkpoint_record
    if refusals:
        return finish("fail", [f"runtime refusal: {reason}" for reason in refusals], 2)
    py = sys.executable
    try:
        with tempfile.TemporaryDirectory(prefix="cyclegraph-replicate-") as temporary:
            workspace = Path(temporary)
            custody = reproduce.copy_tracked_tree(workspace)
            if isinstance(custody, dict):
                report["input_custody"] = custody
            try:
                # The comparison contract is read from the immutable committed-input extraction,
                # never reread from mutable checkout bytes after the cleanliness check.
                contract, contract_sha256 = load_semantic_contract(workspace / CONTRACT_RELATIVE)
                seeds_spec = spec_for_artifact(contract, SEEDS)
                intervals_spec = spec_for_artifact(contract, INTERVALS)
            except SemanticContractError as exc:
                return finish("fail", [f"semantic contract error: {exc}"], 2)
            report["contract_sha256"] = contract_sha256
            report["contract_source"] = "committed-input extraction"
            for relative in reproduce.PROTECTED:
                (workspace / relative).unlink()

            # Torch diagnostic preflight before any expensive work. Exact output-hash equality
            # is provenance here, not the scientific gate; controls and malformed output fail closed.
            preflight_out = workspace / "preflight_torch_probe.json"
            rc, tail = _run([py, "scripts/preflight_torch_numeric_probe.py",
                             "--semantic-diagnostic", "--out", str(preflight_out)], workspace,
                            canonical_subprocess_env())
            preflight_record: dict[str, object] | None = None
            preflight_malformed: str | None = None
            if not preflight_out.is_file():
                preflight_malformed = "preflight wrote no machine-readable record"
            else:
                try:
                    parsed_preflight = strict_json_loads_file(preflight_out)
                except StrictJsonError as exc:
                    preflight_malformed = f"preflight record is not strict machine-readable JSON: {exc}"
                else:
                    if isinstance(parsed_preflight, dict):
                        preflight_record = parsed_preflight
                        report["torch_preflight"] = preflight_record
                    else:
                        preflight_malformed = "preflight record is not a JSON object"
            if preflight_malformed is not None:
                report["torch_preflight"] = "malformed"
                return finish("fail", [f"torch numerical preflight malformed before measurement: "
                                       f"{preflight_malformed}"], 1)
            assert preflight_record is not None
            exact_contract = preflight_record.get("exact_contract")
            exact_match = exact_contract.get("match") if isinstance(exact_contract, dict) else None
            exact_mismatches = (exact_contract.get("numerical_output_hash_mismatches")
                                if isinstance(exact_contract, dict) else None)
            preflight_verdict = preflight_record.get("verdict")
            if preflight_verdict not in ("pass", "proceed-with-exact-mismatch", "fail"):
                return finish("fail", ["torch numerical preflight malformed before measurement: "
                                       "missing or unknown verdict"], 1)
            if rc != 0 or preflight_verdict == "fail":
                detail = preflight_record.get("failure") or tail
                return finish("fail", [f"torch numerical preflight failed before measurement: {detail}"], 1)
            if (not isinstance(exact_contract, dict)
                    or exact_contract.get("mode") != "semantic-diagnostic"
                    or not isinstance(exact_match, bool)
                    or not isinstance(exact_mismatches, list)):
                return finish("fail", ["torch numerical preflight malformed before measurement: "
                                       "missing semantic-diagnostic exact-contract provenance"], 1)
            def valid_hash(value: object) -> bool:
                return (isinstance(value, str) and len(value) == 64
                        and all(character in "0123456789abcdef" for character in value))
            mismatch_entries_valid = all(
                isinstance(entry, dict)
                and entry.get("key") == "output_sha256"
                and isinstance(entry.get("probe"), str)
                and valid_hash(entry.get("expected"))
                and valid_hash(entry.get("actual"))
                and entry.get("expected") != entry.get("actual")
                for entry in exact_mismatches)
            if not mismatch_entries_valid:
                return finish("fail", ["torch numerical preflight malformed before measurement: "
                                       "exact-contract mismatch entries are malformed"], 1)
            components = preflight_record.get("torch_component_diagnostics")
            component_entries = components.get("components") if isinstance(components, dict) else None
            expected_components = {"convolution", "gemm_reduction", "interpolation", "arithmetic"}
            component_entries_valid = (
                isinstance(component_entries, dict)
                and set(component_entries) == expected_components
                and all(isinstance(entry, dict)
                        and valid_hash(entry.get("output_sha256"))
                        and isinstance(entry.get("output_bytes"), int)
                        and not isinstance(entry.get("output_bytes"), bool)
                        and entry.get("output_bytes", 0) > 0
                        for entry in component_entries.values()))
            if not component_entries_valid:
                return finish("fail", ["torch numerical preflight malformed before measurement: "
                                       "missing or malformed per-component probe hashes"], 1)
            if ((preflight_verdict == "proceed-with-exact-mismatch")
                    and (exact_match or not exact_mismatches)):
                return finish("fail", ["torch numerical preflight malformed before measurement: "
                                       "contradictory exact-match provenance"], 1)
            if preflight_verdict == "pass" and (not exact_match or exact_mismatches):
                return finish("fail", ["torch numerical preflight malformed before measurement: "
                                       "pass verdict contradicts exact-match provenance"], 1)
            report["probe_exact_contract_provenance"] = {
                "torch_preflight_verdict": preflight_verdict,
                "torch_preflight_exact_contract_match": exact_match,
                "torch_preflight_numerical_output_hash_mismatches": exact_mismatches,
                "what_this_is": (
                    "Exact fixed-probe output-byte equality is host-dependent provenance in the "
                    "semantic lane. A mismatch is recorded, never called an exact pass and never "
                    "hides measurement movement; runtime and fixed-probe structural controls still "
                    "fail before measurement."),
            }

            env = canonical_subprocess_env()
            install_isolated_capability(workspace, env)
            env["PYTHONPATH"] = str(workspace / "src")
            steps = [
                [py, "scripts/measure_flow_gain_seeds.py", "--seeds", "20", "--raft-seeds", "10",
                 "--semantic-probe-diagnostics"],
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
            probe_diagnostics: list[dict[str, object]] = []
            for artifact, comparison in comparisons.items():
                raw_diagnostics = comparison.get("diagnostics", [])
                if isinstance(raw_diagnostics, list):
                    for diagnostic in raw_diagnostics:
                        if isinstance(diagnostic, dict):
                            probe_diagnostics.append({"artifact": artifact, **diagnostic})
            provenance = report.get("probe_exact_contract_provenance")
            if isinstance(provenance, dict):
                provenance["artifact_probe_hash_diagnostics"] = probe_diagnostics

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
                # Issue #17 end-state hook: the committed stakes artifact must be exactly
                # what the reference measurement bytes recompute. It belongs to this
                # reference-input consistency phase, never to the regeneration phase: the
                # semantic lane tolerates governed measurement movement, and the committed
                # stakes artifact is a pure downstream function of the immutable reference
                # evidence. `--check` only reads and never writes the artifact; a failure here
                # is a consistency finding, not a tolerated movement.
                [py, "scripts/stakes.py", "--check"],
            ]
            consistency_failures: list[str] = []
            for step in consistency_steps:
                rc, tail = _run(step, workspace, env)
                if rc != 0:
                    consistency_failures.append(f"consistency regeneration failed: {' '.join(step)}: {tail}")
            # The held-out comparator is never regenerated in this lane: its seeds are spent
            # by execution. When a post-freeze tracked artifact is present in the isolated
            # copy, semantic replication can still audit schema/provenance without reading it
            # as a numeric reproducibility claim.
            comparator = workspace / "results" / "flow_gain_prior_methods.json"
            if comparator.exists():
                rc, tail = _run([py, "scripts/measure_flow_gain_prior_methods.py", "--check"],
                                workspace, env)
                if rc != 0:
                    consistency_failures.append(
                        f"comparator artifact schema/provenance audit failed: {tail}")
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
    probe_provenance = report.get("probe_exact_contract_provenance", {})
    exact_probe_match = (probe_provenance.get("torch_preflight_exact_contract_match")
                         if isinstance(probe_provenance, dict) else "unrecorded")
    result = finish("pass", [], 0)
    if result == 0:
        print("semantic replication pass: measurement artifacts agree within the governed "
              f"contract; byte equality provenance: {byte_flags}; "
              f"exact torch probe contract match provenance: {exact_probe_match}")
    return result


if __name__ == "__main__":
    raise SystemExit(main())
