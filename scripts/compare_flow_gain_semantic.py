"""Semantic numerical-replication comparator for the flow-gain headline artifacts.

This is not byte equality and is never labelled as such. Byte equality across arbitrary
heterogeneous hosts is falsified for this stack (docs/DECISIONS.md D119): a completed hosted
CI reproduction regenerated identical artifact length and provenance with exactly one
measurement scalar moved at one displayed unit, and an earlier hosted run failed a torch
probe before inference. The scientific reproduction question is separate: does an independent
regeneration agree with the immutable reference evidence within tolerances fixed in advance
from the stored quantization and reporting precision, before outcomes are inspected?

The rules live in `scripts/semantic_reproduction_contract.json`, not in this file, so the
tolerance decision is a machine-readable frozen input rather than implementation detail.
The strictest coherent rule is applied:

* structural, identity, count, seed, model, weights, geometry-specification and arm-presence
  fields compare exactly;
* quantized scalar fields tolerate at most one least-significant displayed unit, except
  where a spread statistic is computed over inputs whose underlying quantization is coarser
  than the displayed precision; there the tolerance is the underlying quantum, and the
  contract states that justification per field;
* anything not covered by a rule, a missing or extra key, a NaN or infinity on either side,
  a type change, or a comparator error is a failure. There is no path by which a crash,
  an absent tolerance or an unclassified leaf passes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from artifact_io import atomic_write_text

ROOT = Path(__file__).resolve().parent.parent
CONTRACT_RELATIVE_PATH = "scripts/semantic_reproduction_contract.json"


class SemanticContractError(RuntimeError):
    """The semantic reproduction contract cannot be parsed or is internally inconsistent."""


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def load_semantic_contract(path: Path) -> tuple[dict[str, Any], str]:
    try:
        raw = path.read_bytes()
        contract = json.loads(raw)
    except (OSError, json.JSONDecodeError) as exc:
        raise SemanticContractError(f"semantic reproduction contract cannot be parsed: {exc}") from exc
    if not isinstance(contract, dict):
        raise SemanticContractError("semantic reproduction contract is not a JSON object")
    if contract.get("schema_version") != 1:
        raise SemanticContractError("semantic reproduction contract schema_version is not 1")
    artifacts = contract.get("artifacts")
    if not isinstance(artifacts, dict) or not artifacts:
        raise SemanticContractError("semantic reproduction contract has no artifacts object")
    for name, spec in artifacts.items():
        rules = spec.get("rules") if isinstance(spec, dict) else None
        if not isinstance(rules, list) or not rules:
            raise SemanticContractError(f"artifact {name}: no rules list")
        default_rule = spec.get("default_rule") if isinstance(spec, dict) else None
        if not isinstance(default_rule, dict) or default_rule.get("rule") != "exact":
            raise SemanticContractError(
                f"artifact {name}: default_rule must be present and exact; an absent or "
                "tolerant default is not a fail-closed contract")
        for rule in rules:
            if not isinstance(rule, dict) or not isinstance(rule.get("pattern"), str):
                raise SemanticContractError(f"artifact {name}: rule without a pattern")
            kind = rule.get("rule")
            if kind not in ("exact", "quantized"):
                raise SemanticContractError(f"artifact {name}: unknown rule kind {kind!r}")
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
    return contract, _sha256_bytes(raw)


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


def compare_values(rule: dict[str, Any], path: str, reference: Any, regenerated: Any) -> str | None:
    """One leaf comparison; returns a failure string or None. Fail closed on every doubt."""
    kind = rule["rule"]
    if reference is None or regenerated is None:
        if reference is None and regenerated is None:
            return None
        return f"{path}: null mismatch ({reference!r} vs {regenerated!r})"
    if _is_number(reference) and _is_number(regenerated):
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
        spec: dict[str, Any], path: str = "") -> tuple[list[str], list[dict[str, Any]]]:
    """Walk both documents in lockstep. Returns (failures, tolerated movements).

    Missing keys, extra keys and unclassified leaves are all failures; a tolerated movement
    is never silent because every one is returned in the movements list for the report.
    """
    failures: list[str] = []
    movements: list[dict[str, Any]] = []
    if isinstance(reference, dict) and isinstance(regenerated, dict):
        missing = sorted(set(reference) - set(regenerated))
        extra = sorted(set(regenerated) - set(reference))
        for key in missing:
            failures.append(f"{path}/{key}: key absent in regenerated artifact")
        for key in extra:
            failures.append(f"{path}/{key}: unexpected extra key in regenerated artifact")
        for key in sorted(set(reference) & set(regenerated)):
            sub_failures, sub_movements = compare_documents(
                reference[key], regenerated[key], spec, f"{path}/{key}")
            failures.extend(sub_failures)
            movements.extend(sub_movements)
        return failures, movements
    if isinstance(reference, list) and isinstance(regenerated, list):
        if len(reference) != len(regenerated):
            failures.append(
                f"{path}: list length differs ({len(reference)} vs {len(regenerated)})")
            return failures, movements
        for index, (before, after) in enumerate(zip(reference, regenerated, strict=True)):
            sub_failures, sub_movements = compare_documents(
                before, after, spec, f"{path}/{index}")
            failures.extend(sub_failures)
            movements.extend(sub_movements)
        return failures, movements
    if isinstance(reference, (dict, list)) or isinstance(regenerated, (dict, list)):
        failures.append(f"{path}: container shape changed")
        return failures, movements
    rule = _rule_for(spec, path)
    if rule is None:
        failures.append(f"{path}: no semantic reproduction rule covers this leaf; refusing")
        return failures, movements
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
    return failures, movements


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
                       "movements": []})
        return report
    report["byte_equal"] = reference_raw == regenerated_raw
    report["reference_sha256"] = _sha256_bytes(reference_raw)
    report["regenerated_sha256"] = _sha256_bytes(regenerated_raw)
    try:
        reference = json.loads(reference_raw)
        regenerated = json.loads(regenerated_raw)
    except json.JSONDecodeError as exc:
        report.update({"verdict": "fail", "failures": [f"artifact cannot be parsed: {exc}"],
                       "movements": []})
        return report
    try:
        failures, movements = compare_documents(reference, regenerated, spec)
    except Exception as exc:  # a comparator crash is failure, never a pass
        report.update({"verdict": "fail",
                       "failures": [f"comparator error (fail-closed): {exc!r}"], "movements": []})
        return report
    report["movements"] = movements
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
          f"byte_equal={report['byte_equal']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
