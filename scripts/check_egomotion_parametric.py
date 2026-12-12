#!/usr/bin/env python3
"""Read-only structural and deletion-table checks for the issue-38 synthetic artifact."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from measure_egomotion_parametric import load_json_strict  # noqa: E402

JsonObject = dict[str, Any]


def _walk_keys(value: Any, path: str = "") -> list[str]:
    if isinstance(value, dict):
        out: list[str] = []
        for key, child in value.items():
            here = f"{path}.{key}" if path else str(key)
            out.append(here)
            out.extend(_walk_keys(child, here))
        return out
    if isinstance(value, list):
        out = []
        for index, child in enumerate(value):
            out.extend(_walk_keys(child, f"{path}[{index}]"))
        return out
    return []


def _method(row: JsonObject, method_id: str) -> JsonObject:
    matches = [m for m in row["methods"] if m["method_id"] == method_id]
    if len(matches) != 1:
        raise ValueError(f"{row['experiment_id']} does not carry exactly one {method_id}")
    return cast(JsonObject, matches[0])


def check(artifact_path: Path, contract_path: Path) -> list[str]:
    failures: list[str] = []
    try:
        artifact = load_json_strict(artifact_path)
    except (ValueError, json.JSONDecodeError) as exc:
        return [f"artifact does not parse strictly: {exc}"]
    try:
        contract = load_json_strict(contract_path)
    except (ValueError, json.JSONDecodeError) as exc:
        return [f"contract does not parse strictly: {exc}"]

    expected_flags = {
        "post_hoc": True,
        "synthetic_machinery_evidence": True,
        "corpus_evidence": False,
        "exposure_evidence": False,
        "registered_claim_impact": "none",
        "deterministic": True,
    }
    for key, expected in expected_flags.items():
        if artifact.get(key) != expected:
            failures.append(f"top-level {key} is {artifact.get(key)!r}, expected {expected!r}")
    digest = hashlib.sha256(contract_path.read_bytes()).hexdigest()
    if artifact.get("protocol_contract_sha256") != digest:
        failures.append("contract hash binding does not match the governed contract bytes")
    inputs = artifact.get("inputs")
    contract_input = inputs.get("contract_path") if isinstance(inputs, dict) else None
    if contract_input != "scripts/egomotion_parametric_contract.json":
        failures.append("contract path is not the stable checkout-independent repository-relative path")

    rows = artifact.get("rows")
    if not isinstance(rows, list):
        return failures + ["rows is not a list"]
    expected_count = len(contract["exact_rows"]) + len(contract["rendered_rows"])
    if len(rows) != expected_count:
        failures.append(f"row count {len(rows)} != frozen contract count {expected_count}")
    ids = [row.get("experiment_id") for row in rows]
    if len(ids) != len(set(ids)):
        failures.append("duplicate experiment_id in rows")
    method_ids = [str(m["id"]) for m in contract["methods"]]
    for row in rows:
        got = [m.get("method_id") for m in row.get("methods", [])]
        if got != method_ids:
            failures.append(f"{row.get('experiment_id')}: method order/content differs from contract")

    key_paths = _walk_keys(artifact)
    forbidden = [key for key in key_paths if "worker_id" in key or "factory_id" in key or "clip_id" in key]
    if forbidden:
        failures.append(f"identifier-shaped keys present: {forbidden[:5]}")
    text = json.dumps(artifact)
    for phrase in ("corpus evidence\": true", "exposure evidence\": true", "retires A14", "validated production"):
        if phrase in text:
            failures.append(f"forbidden overclaim phrase present: {phrase}")

    def row_by_id(experiment_id: str) -> JsonObject | None:
        matches = [row for row in rows if row.get("experiment_id") == experiment_id]
        return matches[0] if len(matches) == 1 else None

    rotation = row_by_id("nominal_rot_yaw_30")
    if rotation is not None:
        pinhole = _method(rotation, "pinhole_rot3")["residual_rms_px"]
        candidate = _method(rotation, "kb_rot3_planar_trans")["residual_rms_px"]
        planar_only = _method(rotation, "kb_planar_only")["residual_rms_px"]
        if not (isinstance(pinhole, (int, float)) and isinstance(candidate, (int, float))
                and pinhole > candidate):
            failures.append("lens deletion is not worse than the candidate on nominal_rot_yaw_30")
        if not (isinstance(planar_only, (int, float)) and isinstance(candidate, (int, float))
                and planar_only > candidate):
            failures.append("rotation-term deletion is not worse on nominal_rot_yaw_30")
    else:
        failures.append("nominal_rot_yaw_30 missing")

    translation = row_by_id("nominal_trans_x_010")
    if translation is not None:
        rotation_only = _method(translation, "kb_rot3")["residual_rms_px"]
        candidate = _method(translation, "kb_rot3_planar_trans")["residual_rms_px"]
        if not (isinstance(rotation_only, (int, float)) and isinstance(candidate, (int, float))
                and rotation_only >= candidate):
            failures.append("translation-term deletion is not at least candidate residual on nominal_trans_x_010")
    else:
        failures.append("nominal_trans_x_010 missing")

    full_frame = row_by_id("mask_full_frame_moving")
    if full_frame is not None:
        statuses = {m["method_id"]: m["fit_status"] for m in full_frame["methods"]}
        if statuses.get("kb_rot3_planar_trans") != "insufficient_background":
            failures.append("full-frame hand mask does not fail closed for the candidate")
        if statuses.get("kb_rot3_planar_trans_fit_with_hand") != "ok":
            failures.append("hand-inclusion negative control no longer exercises the forbidden fit")
    else:
        failures.append("mask_full_frame_moving missing")

    adversarial = row_by_id("adversarial_parallax_ambiguity")
    if adversarial is not None:
        candidate = adversarial.get("parametric_residual_rms_px")
        irreducible = adversarial.get("irreducible_depth_unaware_rms_px")
        oracle = adversarial.get("oracle_depth_residual_rms_px")
        if not (isinstance(candidate, (int, float)) and isinstance(irreducible, (int, float))
                and candidate > irreducible):
            failures.append("adversarial parallax row does not preserve the ambiguity contrast")
        if oracle != irreducible:
            failures.append("adversarial oracle residual does not expose the injected parallax magnitude")
        if adversarial.get("residual_ratio_parametric_over_irreducible") is not None:
            failures.append("moving/adversarial hand row emits a non-like-for-like irreducible ratio")
    else:
        failures.append("adversarial_parallax_ambiguity missing")

    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", default="results/egomotion_parametric.json")
    parser.add_argument("--contract", default="scripts/egomotion_parametric_contract.json")
    args = parser.parse_args(argv)
    failures = check(ROOT / args.artifact, ROOT / args.contract)
    if failures:
        for failure in failures:
            print(f"FAIL: {failure}", file=sys.stderr)
        return 1
    print("egomotion-parametric artifact checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
