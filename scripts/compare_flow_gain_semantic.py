"""Semantic numerical-replication comparator for the flow-gain headline artifacts.

This is not byte equality and is never labelled as such. Byte equality across arbitrary
heterogeneous hosts is falsified for this stack (docs/DECISIONS.md D119): a completed hosted
CI reproduction regenerated identical artifact length and provenance with exactly one
measurement scalar moved at one displayed unit, and an earlier hosted run failed a torch
probe before inference. The scientific reproduction question is separate: does an independent
regeneration agree with the immutable reference evidence within the governed semantic
contract? The D119 leaf tolerances were fixed from stored quantization before the completed
f9504ba outcome; the D120 consistency control is a later governed tightening.

The rules live in `scripts/semantic_reproduction_contract.json`, not in this file, so the
tolerance decision is a machine-readable frozen input rather than implementation detail.
The strictest coherent rule is applied:

* structural, identity, count, seed, model, weights, geometry-specification and arm-presence
  fields compare exactly; fixed numerical-probe output hashes declared `diagnostic` by the
  contract are exact-bit provenance rather than measurement values and are enumerated separately
  when different;
* quantized scalar fields tolerate at most one least-significant displayed unit, except
  where a spread statistic is computed over inputs whose underlying quantization is coarser
  than the displayed precision; there the tolerance is the underlying quantum, and the
  contract states that justification per field. That exception is never an independent
  leafwise pass: for the seeds artifact the comparator recomputes mean, standard deviation,
  extrema and counts from the per-seed rows inside each document, so an aggregate movement
  without the corresponding per-seed derivation fails;
* anything not covered by a rule, a missing or extra key, a NaN or infinity on either side,
  a type change, an internally inconsistent derived spread, or a comparator error is a
  failure. There is no path by which a crash, an absent tolerance or an unclassified leaf passes.

The D119 leaf tolerances were fixed before the completed f9504ba replication outcome; the
D120 aggregate/per-seed consistency control is a governed post-outcome tightening recorded
as such, not retroactive pre-outcome governance. D121 is a post-outcome lane-structure
correction: exact probe output hashes are diagnostic provenance only, while every scientific
measurement rule and the D120 consistency control remain in force.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from artifact_io import StrictJsonError, atomic_write_text, strict_json_loads_bytes

ROOT = Path(__file__).resolve().parent.parent
CONTRACT_RELATIVE_PATH = "scripts/semantic_reproduction_contract.json"
# D132 hash-pins the governed contract bytes. Changing the contract and this constant in the
# same commit is not circular when the commit carries a dated pre-outcome decision delta; any
# other mutation fails closed before adjudication.
SEMANTIC_CONTRACT_SHA256 = "a19c07b93d365a918fbd0bea30684628b0950896166dc958d6eea05f96f42d4c"


class SemanticContractError(RuntimeError):
    """The semantic reproduction contract cannot be parsed or is internally inconsistent."""


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def load_semantic_contract(path: Path, *, expected_sha256: str | None = SEMANTIC_CONTRACT_SHA256
                           ) -> tuple[dict[str, Any], str]:
    try:
        raw = path.read_bytes()
        contract = strict_json_loads_bytes(raw)
    except (OSError, StrictJsonError) as exc:
        raise SemanticContractError(f"semantic reproduction contract cannot be parsed: {exc}") from exc
    digest = _sha256_bytes(raw)
    if expected_sha256 is not None and digest != expected_sha256:
        raise SemanticContractError(
            "semantic reproduction contract hash is not the governed pinned bytes")
    if not isinstance(contract, dict):
        raise SemanticContractError("semantic reproduction contract is not a JSON object")
    allowed_top_level = {
        "artifacts", "contract_name", "decision", "quantization_basis",
        "schema_version", "what_this_is", "what_this_is_not",
    }
    if set(contract) != allowed_top_level:
        raise SemanticContractError(
            f"semantic reproduction contract keys are {sorted(contract)!r}, required exactly "
            f"{sorted(allowed_top_level)!r}")
    if contract.get("schema_version") != 2:
        raise SemanticContractError("semantic reproduction contract schema_version is not 2")
    artifacts = contract.get("artifacts")
    if not isinstance(artifacts, dict) or not artifacts:
        raise SemanticContractError("semantic reproduction contract has no artifacts object")
    for name, spec in artifacts.items():
        if isinstance(spec, dict):
            allowed_artifact_keys = {"default_rule", "rules", "derived_spread_consistency"}
            if not set(spec).issubset(allowed_artifact_keys):
                raise SemanticContractError(
                    f"artifact {name}: unknown contract keys "
                    f"{sorted(set(spec) - allowed_artifact_keys)!r}")
            if "derived_spread_consistency" in spec and spec["derived_spread_consistency"] is not True:
                raise SemanticContractError(
                    f"artifact {name}: derived_spread_consistency must be true when present")
        rules = spec.get("rules") if isinstance(spec, dict) else None
        if not isinstance(rules, list) or not rules:
            raise SemanticContractError(f"artifact {name}: no rules list")
        default_rule = spec.get("default_rule") if isinstance(spec, dict) else None
        if not isinstance(default_rule, dict) or set(default_rule) != {"rule"} or default_rule.get("rule") != "exact":
            raise SemanticContractError(
                f"artifact {name}: default_rule must be present and exact; an absent or "
                "tolerant default is not a fail-closed contract")
        seen_patterns: set[str] = set()
        for index, rule in enumerate(rules):
            if not isinstance(rule, dict) or not isinstance(rule.get("pattern"), str):
                raise SemanticContractError(f"artifact {name}: rule without a pattern")
            pattern = rule["pattern"]
            if pattern in seen_patterns:
                raise SemanticContractError(f"artifact {name}: duplicate rule pattern {pattern!r}")
            seen_patterns.add(pattern)
            for prior in rules[:index]:
                prior_pattern = prior.get("pattern") if isinstance(prior, dict) else None
                if (isinstance(prior_pattern, str)
                        and _patterns_overlap(prior_pattern, pattern)):
                    raise SemanticContractError(
                        f"artifact {name}: overlapping rule patterns {prior_pattern!r} and {pattern!r}")
            kind = rule.get("rule")
            allowed_rule_keys = {
                "exact": {"pattern", "rule"},
                "quantized": {"pattern", "rule", "tolerance", "justification"},
                "diagnostic": {"pattern", "rule", "justification"},
            }
            if isinstance(kind, str) and kind in allowed_rule_keys and set(rule) != allowed_rule_keys[kind]:
                raise SemanticContractError(
                    f"artifact {name}: rule {rule.get('pattern')!r} keys are {sorted(rule)!r}, "
                    f"required exactly {sorted(allowed_rule_keys[kind])!r} for {kind}")
            if kind not in ("exact", "quantized", "diagnostic"):
                raise SemanticContractError(f"artifact {name}: unknown rule kind {kind!r}")
            if kind == "diagnostic":
                if not isinstance(rule.get("justification"), str) or not rule["justification"]:
                    raise SemanticContractError(
                        f"artifact {name}: diagnostic rule {rule['pattern']!r} carries no justification")
                pattern = rule["pattern"]
                if not pattern.endswith("/output_sha256") or "numeric_probe" not in pattern:
                    raise SemanticContractError(
                        f"artifact {name}: diagnostic rule {pattern!r} is not a fixed numerical-probe "
                        "output-hash leaf")
            if kind == "quantized":
                tolerance = rule.get("tolerance")
                if not isinstance(tolerance, (int, float)) or isinstance(tolerance, bool):
                    raise SemanticContractError(
                        f"artifact {name}: quantized rule {rule['pattern']!r} has no numeric tolerance")
                if not math.isfinite(float(tolerance)) or float(tolerance) <= 0:
                    raise SemanticContractError(
                        f"artifact {name}: quantized rule {rule['pattern']!r} tolerance "
                        "must be positive and finite")
                if not isinstance(rule.get("justification"), str) or not rule["justification"]:
                    raise SemanticContractError(
                        f"artifact {name}: quantized rule {rule['pattern']!r} carries no justification")
    return contract, digest


def _patterns_overlap(left: str, right: str) -> bool:
    """Whether two one-segment-star patterns can both match one concrete leaf path."""
    left_parts = left.split("/")
    right_parts = right.split("/")
    return (len(left_parts) == len(right_parts)
            and all(a == b or a == "*" or b == "*"
                    for a, b in zip(left_parts, right_parts, strict=True)))


def _matches(pattern: str, path: str) -> bool:
    """One-segment-star matching only: `*` is exactly one path segment, never a subtree."""
    pattern_parts = pattern.split("/")
    path_parts = path.split("/")
    if len(pattern_parts) != len(path_parts):
        return False
    return all(star == "*" or star == part for star, part in zip(pattern_parts, path_parts, strict=True))


def _rule_for(spec: dict[str, Any], path: str) -> dict[str, Any] | None:
    for rule in spec["rules"]:
        if _matches(str(rule["pattern"]), path):
            return dict(rule)
    default = spec.get("default_rule")
    return dict(default) if isinstance(default, dict) else None


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_finite_number(value: Any) -> bool:
    return _is_number(value) and math.isfinite(float(value))


def _is_sha256_hex(value: Any) -> bool:
    return (isinstance(value, str) and len(value) == 64
            and all(character in "0123456789abcdef" for character in value))


def _exact_scalar(value: Any, expected: Any) -> bool:
    """Scalar equality with exact JSON type identity; `True` is not `1` or `1.0`."""
    return type(value) is type(expected) and value == expected


def _spread(values: list[float]) -> dict[str, float]:
    """The exact derived-spread calculation used by scripts/measure_flow_gain_seeds.py."""
    return {
        "mean": round(statistics.fmean(values), 4),
        "sd": round(statistics.stdev(values), 4) if len(values) > 1 else 0.0,
        "min": round(min(values), 4),
        "max": round(max(values), 4),
    }


def _spread_leaf_mismatches(
        actual: Any, values: list[float], path: str, side: str) -> list[str]:
    if not isinstance(actual, dict):
        return [f"{path}: {side} derived-spread consistency refusal: aggregate is not an object"]
    failures = []
    for key, expected in _spread(values).items():
        if not _exact_scalar(actual.get(key), expected):
            failures.append(
                f"{path}/{key}: {side} derived-spread consistency failure: "
                f"aggregate is {actual.get(key)!r}, recomputed from per-seed rows is {expected!r}")
    return failures


def _arm_spread_consistency_failures(node: Any, path: str, side: str) -> list[str]:
    """Check that the spread leaves are the deterministic function of per-seed rows.

    The tolerance contract may allow a 0.001 movement in a three-decimal per-seed position,
    and that movement can honestly propagate into a four-decimal aggregate. What may not pass
    is an aggregate moving as an independent leaf while the rows it is derived from do not
    move. This check is internal to each artifact, exact, and fail-closed for malformed rows.
    """
    if not isinstance(node, dict):
        return [f"{path}: {side} derived-spread consistency refusal: arm is not an object"]
    failures: list[str] = []
    per_seed = node.get("per_seed")
    by_displacement = node.get("by_displacement")
    if not isinstance(per_seed, list) or not isinstance(by_displacement, list):
        return [f"{path}: {side} derived-spread consistency refusal: "
                "per_seed or by_displacement is absent or not a list"]

    gain_rows: list[list[float] | None] = []
    rows: list[dict[str, Any] | None] = []
    for index, row in enumerate(per_seed):
        row_path = f"{path}/per_seed/{index}"
        if not isinstance(row, dict):
            failures.append(f"{row_path}: {side} derived-spread consistency refusal: row is not an object")
            gain_rows.append(None)
            rows.append(None)
            continue
        rows.append(row)
        gains = row.get("gains")
        if (not isinstance(gains, list) or len(gains) != len(by_displacement)
                or any(type(value) is not float or not math.isfinite(value) for value in gains)):
            failures.append(f"{row_path}/gains: {side} derived-spread consistency refusal: "
                            "gain row is absent, the wrong length, or contains a non-finite/non-producer-float value")
            gain_rows.append(None)
        else:
            gain_rows.append([float(value) for value in gains])

    for column_index, column in enumerate(by_displacement):
        column_path = f"{path}/by_displacement/{column_index}"
        if not isinstance(column, dict):
            failures.append(f"{column_path}: {side} derived-spread consistency refusal: "
                            "displacement column is not an object")
            continue
        if any(row is None for row in gain_rows):
            continue  # the malformed row already failed closed above
        column_values = [row[column_index] for row in gain_rows if row is not None]
        failures.extend(_spread_leaf_mismatches(column, column_values, column_path, side))

    for aggregate_key, source_key, count_key in (
            ("knee_px", "knee_px", "n_with_knee"),
            ("half_crossing_px", "half_crossing_px", "n_with_crossing"),
            ("floor_gain", "floor_gain", "n_with_floor")):
        aggregate_path = f"{path}/{aggregate_key}"
        aggregate_values: list[float] = []
        malformed = False
        for index, row in enumerate(rows):
            if row is None:
                malformed = True
                continue
            if source_key not in row:
                malformed = True
                failures.append(f"{path}/per_seed/{index}/{source_key}: {side} derived-spread "
                                "consistency refusal: source key is absent")
                continue
            value = row[source_key]
            if value is None:
                continue
            if type(value) is not float or not math.isfinite(value):
                malformed = True
                failures.append(f"{path}/per_seed/{index}/{source_key}: {side} derived-spread "
                                "consistency refusal: source value is non-finite or not a producer float")
                continue
            aggregate_values.append(float(value))
        aggregate = node.get(aggregate_key)
        if not isinstance(aggregate, dict):
            failures.append(f"{aggregate_path}: {side} derived-spread consistency refusal: "
                            "aggregate is absent or not an object")
            continue
        if not _exact_scalar(aggregate.get(count_key), len(aggregate_values)):
            failures.append(f"{aggregate_path}/{count_key}: {side} derived-spread consistency "
                            f"failure: count is {aggregate.get(count_key)!r}, per-seed rows yield "
                            f"{len(aggregate_values)!r}")
        if malformed:
            continue
        # The producer emits exactly the count key for an empty source and exactly the
        # count plus the four spread leaves for a nonempty one; any other key set is
        # producer-impossible, so a zero-source aggregate carrying spread leaves is an
        # internal inconsistency even though no recomputation is possible.
        spread_keys = {"mean", "sd", "min", "max"}
        unexpected = sorted(set(aggregate) - {count_key} - spread_keys)
        if unexpected:
            failures.append(f"{aggregate_path}: {side} derived-spread consistency refusal: "
                            f"aggregate carries keys the producer never emits: {unexpected!r}")
        if not aggregate_values:
            impossible = sorted(set(aggregate) & spread_keys)
            if impossible:
                failures.append(f"{aggregate_path}: {side} derived-spread consistency failure: "
                                f"zero-source aggregate carries producer-impossible spread leaves: "
                                f"{impossible!r}")
        else:
            missing = sorted(spread_keys - set(aggregate))
            if missing:
                failures.append(f"{aggregate_path}: {side} derived-spread consistency refusal: "
                                f"aggregate is missing spread leaves: {missing!r}")
            failures.extend(_spread_leaf_mismatches(aggregate, aggregate_values, aggregate_path, side))
    return failures


def derived_spread_consistency_failures(document: Any, side: str) -> list[str]:
    """Validate the seeds artifact's aggregate/per-seed derivation inside one document."""
    if not isinstance(document, dict):
        return [f"/: {side} derived-spread consistency refusal: document is not an object"]
    failures: list[str] = []
    farneback = document.get("farneback_by_width")
    if not isinstance(farneback, dict):
        failures.append(f"/farneback_by_width: {side} derived-spread consistency refusal: "
                        "width table is absent or not an object")
    else:
        for width, arm in farneback.items():
            failures.extend(_arm_spread_consistency_failures(
                arm, f"/farneback_by_width/{width}", side))
    failures.extend(_arm_spread_consistency_failures(
        document.get("farneback_fine_960"), "/farneback_fine_960", side))
    raft = document.get("raft")
    if not isinstance(raft, dict) or not isinstance(raft.get("by_width"), dict):
        failures.append(f"/raft/by_width: {side} derived-spread consistency refusal: "
                        "width table is absent or not an object")
    else:
        for width, arm in raft["by_width"].items():
            failures.extend(_arm_spread_consistency_failures(arm, f"/raft/by_width/{width}", side))
    return failures


def compare_values(rule: dict[str, Any], path: str, reference: Any, regenerated: Any) -> str | None:
    """One leaf comparison; returns a failure string or None. Fail closed on every doubt."""
    kind = rule["rule"]
    if reference is None or regenerated is None:
        if reference is None and regenerated is None:
            return None
        return f"{path}: null mismatch ({reference!r} vs {regenerated!r})"
    if _is_number(reference) and _is_number(regenerated):
        if type(reference) is not type(regenerated):
            return f"{path}: type changed ({type(reference).__name__} vs {type(regenerated).__name__})"
        if math.isnan(float(reference)) or math.isnan(float(regenerated)):
            return f"{path}: NaN is never reproduction evidence"
        if math.isinf(float(reference)) or math.isinf(float(regenerated)):
            return f"{path}: non-finite value is never reproduction evidence"
        if kind == "exact":
            if type(reference) is not type(regenerated) or reference != regenerated:
                return f"{path}: exact field differs ({reference!r} vs {regenerated!r})"
            return None
        # Decimal comparison: the stored values are decimal-quantized, and binary float
        # subtraction of two decimal-representable values can land one representation epsilon
        # across the tolerance boundary. The tolerance is a decimal quantity, so the
        # comparison is decimal.
        try:
            difference = abs(Decimal(str(reference)) - Decimal(str(regenerated)))
            tolerance = Decimal(str(rule["tolerance"]))
        except InvalidOperation:
            return f"{path}: non-decimal numeric value is never reproduction evidence"
        if difference <= tolerance:
            return None
        return (f"{path}: quantized movement {reference!r} -> {regenerated!r} exceeds "
                f"tolerance {rule['tolerance']!r}")
    if type(reference) is not type(regenerated):
        return f"{path}: type changed ({type(reference).__name__} vs {type(regenerated).__name__})"
    if reference != regenerated:
        return f"{path}: exact field differs ({reference!r} vs {regenerated!r})"
    return None


def compare_documents(
        reference: Any, regenerated: Any,
        spec: dict[str, Any], path: str = "") -> tuple[
            list[str], list[dict[str, Any]], list[dict[str, Any]]]:
    """Walk both documents in lockstep. Returns (failures, tolerated movements, diagnostics).

    Missing keys, extra keys and unclassified leaves are all failures; a tolerated movement
    is never silent because every one is returned in the movements list for the report.
    `diagnostic` leaves are exactly the contract-declared numerical-probe hash provenance:
    they are enumerated when different, but are never measurement numerics and never satisfy
    or excuse a scientific comparison.
    """
    failures: list[str] = []
    movements: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []
    if isinstance(reference, dict) and isinstance(regenerated, dict):
        missing = sorted(set(reference) - set(regenerated))
        extra = sorted(set(regenerated) - set(reference))
        for key in missing:
            failures.append(f"{path}/{key}: key absent in regenerated artifact")
        for key in extra:
            failures.append(f"{path}/{key}: unexpected extra key in regenerated artifact")
        for key in sorted(set(reference) & set(regenerated)):
            sub_failures, sub_movements, sub_diagnostics = compare_documents(
                reference[key], regenerated[key], spec, f"{path}/{key}")
            failures.extend(sub_failures)
            movements.extend(sub_movements)
            diagnostics.extend(sub_diagnostics)
        return failures, movements, diagnostics
    if isinstance(reference, list) and isinstance(regenerated, list):
        if len(reference) != len(regenerated):
            failures.append(
                f"{path}: list length differs ({len(reference)} vs {len(regenerated)})")
            return failures, movements, diagnostics
        for index, (before, after) in enumerate(zip(reference, regenerated, strict=True)):
            sub_failures, sub_movements, sub_diagnostics = compare_documents(
                before, after, spec, f"{path}/{index}")
            failures.extend(sub_failures)
            movements.extend(sub_movements)
            diagnostics.extend(sub_diagnostics)
        return failures, movements, diagnostics
    if isinstance(reference, (dict, list)) or isinstance(regenerated, (dict, list)):
        failures.append(f"{path}: container shape changed")
        return failures, movements, diagnostics
    rule = _rule_for(spec, path)
    if rule is None:
        failures.append(f"{path}: no semantic reproduction rule covers this leaf; refusing")
        return failures, movements, diagnostics
    if rule["rule"] == "diagnostic":
        if not _is_sha256_hex(reference) or not _is_sha256_hex(regenerated):
            failures.append(f"{path}: diagnostic provenance hash is absent, malformed, or changed type")
        elif reference != regenerated:
            diagnostics.append({
                "json_path": path,
                "reference": reference,
                "regenerated": regenerated,
                "classification": "exact numerical probe output-byte provenance; not a measurement value",
                "justification": rule["justification"],
            })
        return failures, movements, diagnostics
    failure = compare_values(rule, path, reference, regenerated)
    if failure is not None:
        failures.append(failure)
    elif (rule["rule"] == "quantized" and _is_number(reference) and _is_number(regenerated)
            and reference != regenerated):
        movements.append({
            "json_path": path,
            "reference": reference,
            "regenerated": regenerated,
            "abs_difference": float(abs(Decimal(str(reference)) - Decimal(str(regenerated)))),
            "tolerance": rule["tolerance"],
        })
    return failures, movements, diagnostics


def compare_artifact_files(
        reference_path: Path, regenerated_path: Path,
        spec: dict[str, Any]) -> dict[str, Any]:
    """Compare one artifact pair; a parse error or crash is failure, never a pass."""
    report: dict[str, Any] = {"reference": str(reference_path), "regenerated": str(regenerated_path)}
    try:
        reference_raw = reference_path.read_bytes()
        regenerated_raw = regenerated_path.read_bytes()
    except OSError as exc:
        report.update({"verdict": "fail", "failures": [f"artifact cannot be read: {exc}"],
                       "movements": [], "diagnostics": []})
        return report
    report["byte_equal"] = reference_raw == regenerated_raw
    report["reference_sha256"] = _sha256_bytes(reference_raw)
    report["regenerated_sha256"] = _sha256_bytes(regenerated_raw)
    try:
        reference = strict_json_loads_bytes(reference_raw)
        regenerated = strict_json_loads_bytes(regenerated_raw)
    except StrictJsonError as exc:
        report.update({"verdict": "fail", "failures": [f"artifact cannot be parsed: {exc}"],
                       "movements": [], "diagnostics": []})
        return report
    try:
        failures = []
        if spec.get("derived_spread_consistency") is True:
            failures.extend(derived_spread_consistency_failures(reference, "reference"))
            failures.extend(derived_spread_consistency_failures(regenerated, "regenerated"))
            report["derived_spread_consistency"] = "checked"
        document_failures, movements, diagnostics = compare_documents(reference, regenerated, spec)
        failures.extend(document_failures)
    except Exception as exc:  # a comparator crash is failure, never a pass
        report.update({"verdict": "fail",
                       "failures": [f"comparator error (fail-closed): {exc!r}"],
                       "movements": [], "diagnostics": []})
        return report
    report["movements"] = movements
    report["diagnostics"] = diagnostics
    report["failures"] = failures
    report["verdict"] = "fail" if failures else "pass"
    return report


def spec_for_artifact(contract: dict[str, Any], artifact: str) -> dict[str, Any]:
    spec = contract["artifacts"].get(artifact)
    if not isinstance(spec, dict):
        raise SemanticContractError(f"semantic reproduction contract does not cover {artifact}")
    return dict(spec)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", required=True,
                        help="artifact name key in the semantic reproduction contract")
    parser.add_argument("--reference", required=True)
    parser.add_argument("--regenerated", required=True)
    parser.add_argument("--contract", default=str(ROOT / CONTRACT_RELATIVE_PATH))
    parser.add_argument("--out", default=None, help="write the machine-readable report here")
    args = parser.parse_args(argv)
    try:
        contract, contract_sha256 = load_semantic_contract(Path(args.contract))
        spec = spec_for_artifact(contract, args.artifact)
    except SemanticContractError as exc:
        print(f"REFUSING: {exc}", file=sys.stderr)
        return 2
    report = compare_artifact_files(Path(args.reference), Path(args.regenerated), spec)
    report["artifact"] = args.artifact
    report["contract_path"] = args.contract
    report["contract_sha256"] = contract_sha256
    payload = json.dumps(report, indent=1, sort_keys=True) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(out_path, payload)
    if report["verdict"] != "pass":
        print("SEMANTIC REPLICATION FAIL: " + "; ".join(report["failures"][:8]), file=sys.stderr)
        return 1
    print(f"semantic replication pass for {args.artifact}: "
          f"{len(report['movements'])} tolerated movement(s), "
          f"{len(report['diagnostics'])} exact-probe diagnostic difference(s), "
          f"byte_equal={report['byte_equal']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
