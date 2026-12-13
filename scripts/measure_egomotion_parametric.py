#!/usr/bin/env python3
"""Run the frozen issue-38 synthetic ego-motion experiment and write its labelled artifact.

The exact-field layer is primary machinery evidence. Rendered Farneback rows are a secondary
estimator-interaction layer. Nothing here is corpus evidence, exposure evidence, NC-f, NC-dc,
H1a, the licensed Ego4D control, or validation of a production speed-rule replacement.

Usage:
    python3 scripts/measure_egomotion_parametric.py \
      --contract scripts/egomotion_parametric_contract.json \
      --out results/egomotion_parametric.json

    python3 scripts/measure_egomotion_parametric.py \
      --contract scripts/egomotion_parametric_contract.json \
      --out /tmp/egomotion_parametric.regenerated.json \
      --compare results/egomotion_parametric.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any, Literal, cast

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from artifact_io import atomic_write_text, atomic_write_text_once  # noqa: E402

from cyclegraph.signal.egomotion_fixtures import (  # noqa: E402
    PlaneSpec,
    exact_camera_flow,
    make_scene_fixture,
    render_pair_from_flow,
)
from cyclegraph.signal.egomotion_parametric import (  # noqa: E402
    ParametricModelSpec,
    fit_parametric_egomotion,
    rms_in_mask,
)
from cyclegraph.signal.ports import Flow  # noqa: E402
from cyclegraph.signal.speed import ego_motion  # noqa: E402

JsonObject = dict[str, Any]


class DuplicateKeyError(ValueError):
    pass


def _no_duplicate_object(pairs: list[tuple[str, Any]]) -> JsonObject:
    out: JsonObject = {}
    for key, value in pairs:
        if key in out:
            raise DuplicateKeyError(f"duplicate JSON object key: {key}")
        out[key] = value
    return out


def load_json_strict(path: Path) -> JsonObject:
    """Load the frozen contract/artifact while rejecting duplicate keys loudly."""
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_no_duplicate_object)
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path} is not UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a top-level JSON object")
    return value


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def repository_relative_path(path: Path, description: str) -> str:
    """Stable checkout-independent identity for a governed input inside this repository.

    Absolute host paths are implementation-machine facts, not artifact semantics. Resolving
    the path also prevents a symlink inside the tree from silently depending on bytes outside
    the governed checkout.
    """
    resolved = path.resolve()
    try:
        return resolved.relative_to(ROOT.resolve()).as_posix()
    except ValueError as exc:
        raise ValueError(f"{description} must resolve inside the repository checkout") from exc


def rounded(value: float | None, places: int) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return round(float(value), places)


def ratio(numerator: float | None, denominator: float | None, places: int) -> float | None:
    if numerator is None or denominator is None or denominator == 0.0:
        return None
    return round(float(numerator / denominator), places)


def vector_list(values: list[float] | tuple[float, ...], places: int) -> list[float]:
    return [round(float(v), places) for v in values]


def _motion_per_pair(motion: JsonObject, dt_s: float) -> tuple[list[float], list[float]]:
    rotation = [math.radians(float(v)) * dt_s for v in motion["rotation_deg_per_s"]]
    translation = [float(v) * dt_s for v in motion["translation_m_per_s"]]
    return rotation, translation


def _plane_specs(contract: JsonObject) -> tuple[PlaneSpec, ...]:
    return tuple(
        PlaneSpec(
            name=str(row["name"]),
            normal=cast(tuple[float, float, float], tuple(float(x) for x in row["normal"])),
            distance_m=float(row["distance_m"]),
            x_range=cast(tuple[float, float], tuple(float(x) for x in row["x_range"])),
            y_range=cast(tuple[float, float], tuple(float(x) for x in row["y_range"])),
        )
        for row in contract["geometry"]["piecewise_planes"]
    )


def _scene(contract: JsonObject, row: JsonObject) -> Any:
    resolution = contract["resolution"]
    pose = contract["hand_poses"][row["hand_pose_id"]]
    mask = contract["mask_conditions"][row["mask_condition"]]
    calibration = contract["camera"]["calibration_cases"][row["calibration_case"]]
    geometry = contract["geometry"]
    return make_scene_fixture(
        width=int(resolution["width"]),
        height=int(resolution["height"]),
        family=row["scene_family"],
        hand_offsets=(float(pose["x_offset_fraction"]), float(pose["y_offset_fraction"])),
        hand_pose_id=str(row["hand_pose_id"]),
        mask_operation=str(mask["operation"]),
        mask_radius_px=int(mask["radius_px"]),
        calibration={str(k): float(v) for k, v in calibration.items()},
        calibration_case=str(row["calibration_case"]),
        hand_distance_m=float(geometry["hand_distance_m"]),
        background_distance_m=float(geometry["background_distance_m"]),
        sloped_normal=cast(
            tuple[float, float, float],
            tuple(float(x) for x in geometry["sloped_plane"]["normal"]),
        ),
        sloped_distance_m=float(geometry["sloped_plane"]["distance_m"]),
        piecewise_planes=_plane_specs(contract),
        smooth_base_m=float(geometry["smooth_depth"]["base_m"]),
        smooth_quadratic_m=float(geometry["smooth_depth"]["quadratic_m"]),
    )


def _fields_for_row(contract: JsonObject, row: JsonObject) -> tuple[Any, Flow, Flow, Flow, Flow]:
    """Scene, camera-only flow, total flow, background reference flow and truth hand motion."""
    scene = _scene(contract, row)
    motion = next(m for m in contract["motion_cases"] if m["id"] == row["motion_case_id"])
    rotation, translation = _motion_per_pair(motion, float(contract["pair_interval_s"]))
    rolling = row["scene_family"] == "rolling_shutter_nominal"
    camera_flow = exact_camera_flow(
        scene.camera, scene.depth_m, rotation, translation, rolling_shutter=rolling
    )
    background_flow = exact_camera_flow(
        scene.camera, scene.background_depth_m, rotation, translation, rolling_shutter=rolling
    )
    independent = np.zeros_like(camera_flow, dtype=np.float64)
    hand_case = contract["hand_motion_cases"][row["hand_motion_case"]]
    if hand_case["type"] == "rigid":
        independent[scene.hand_mask] = np.asarray(hand_case["vector_px_per_pair"], dtype=np.float64)
    elif hand_case["type"] == "adversarial_parallax":
        # A structural ambiguity fixture: the independent hand motion exactly equals the
        # depth-unaware parallax signature of a static near hand. It is not patchable evidence.
        independent = (
            camera_flow.astype(np.float64) - background_flow.astype(np.float64)
        )
        independent[~scene.hand_mask] = 0.0
    total = camera_flow.astype(np.float64) + independent
    return scene, camera_flow, total.astype(np.float32), background_flow, independent.astype(np.float32)


def _dense_constant(shape: tuple[int, int], vector: tuple[float, float]) -> Flow:
    out = np.zeros(shape + (2,), dtype=np.float32)
    out[..., 0] = vector[0]
    out[..., 1] = vector[1]
    return out


def _rms64(values: np.ndarray[Any, np.dtype[np.float64]]) -> float | None:
    finite = values[np.isfinite(values).all(axis=-1)]
    if finite.size == 0:
        return None
    return float(np.sqrt((finite * finite).sum(axis=-1).mean()))


def _endpoint_error(predicted: Flow, truth: Flow, mask: np.ndarray[Any, np.dtype[np.bool_]]) -> float | None:
    diff = predicted[mask].astype(np.float64) - truth[mask].astype(np.float64)
    return _rms64(diff)


def _method_metrics(
    method: JsonObject,
    total_flow: Flow,
    camera_flow: Flow,
    independent_truth: Flow,
    scene: Any,
    contract: JsonObject,
) -> JsonObject:
    fit_cfg = contract["fit"]
    places = int(contract["rounding"]["decimal_places"])
    kind = str(method["kind"])
    fit_status = "ok"
    fit_reason: str | None = None
    coefficients: list[float] | None = None
    n_fit_pixels = 0
    n_inliers = 0
    median_weight: float | None = None
    condition_number: float | None = None
    fit_region_rms: float | None = None
    background = ~scene.hand_mask
    endpoint_stride = int(fit_cfg["endpoint_stride_px"])
    strided_background = np.zeros_like(background)
    strided_background[::endpoint_stride, ::endpoint_stride] = True
    strided_background &= background
    evaluation_support = scene.hand_mask | strided_background

    if kind == "scalar":
        try:
            vector = ego_motion(total_flow, scene.fit_mask)
            predicted = _dense_constant(total_flow.shape[:2], vector)
        except ValueError as exc:
            fit_status = "insufficient_background"
            fit_reason = str(exc)
            predicted = np.full_like(total_flow, np.nan, dtype=np.float32)
    elif kind == "oracle":
        predicted = camera_flow.copy()
    else:
        spec = ParametricModelSpec(
            model_variant=str(method["id"]),
            rotation=bool(method.get("rotation", False)),
            translation=cast(
                Literal["none", "fronto_parallel", "planar"],
                str(method.get("translation", "none")),
            ),
            lens=cast(
                Literal["kannala_brandt", "pinhole"],
                str(method.get("lens", "kannala_brandt")),
            ),
            robust=bool(method.get("robust", True)),
            include_hand=bool(method.get("include_hand", False)),
        )
        estimate = fit_parametric_egomotion(
            total_flow,
            scene.fit_mask,
            scene.fitting_camera,
            spec,
            stride=int(fit_cfg["stride_px"]),
            huber_delta_px=float(fit_cfg["huber_delta_px"]),
            irls_iterations=int(fit_cfg["irls_iterations"]),
            minimum_fit_pixels=int(fit_cfg["minimum_fit_pixels"]),
            maximum_condition_number=float(fit_cfg["maximum_condition_number"]),
        )
        fit_status = estimate.status
        fit_reason = estimate.status_reason
        n_fit_pixels = estimate.n_fit_pixels
        n_inliers = estimate.n_inliers
        median_weight = estimate.median_weight
        condition_number = estimate.condition_number
        fit_region_rms = estimate.residual_rms_fit_region_px
        if estimate.coefficients is None:
            predicted = np.full_like(total_flow, np.nan, dtype=np.float32)
        else:
            coefficients = vector_list(estimate.coefficients, places)
            from cyclegraph.signal.egomotion_parametric import predict_flow_on_mask  # noqa: PLC0415
            predicted = predict_flow_on_mask(
                scene.fitting_camera, spec, estimate.coefficients, evaluation_support
            )

    # Hand-region residual metrics are computed only on the hand support. Dense temporary
    # residual frames would be orders of magnitude larger without changing any value.
    hand_residual = (
        total_flow[scene.hand_mask].astype(np.float64)
        - predicted[scene.hand_mask].astype(np.float64)
    )
    residual_rms = _rms64(hand_residual)
    independent_error = hand_residual - independent_truth[scene.hand_mask].astype(np.float64)
    independent_error_rms = _rms64(independent_error)
    truth_rms = rms_in_mask(independent_truth, scene.hand_mask)
    return {
        "method_id": str(method["id"]),
        "role": str(method["role"]),
        "fit_status": fit_status,
        "fit_status_reason": fit_reason,
        "coefficients": coefficients,
        "n_fit_pixels": n_fit_pixels,
        "n_inliers": n_inliers,
        "median_weight": rounded(median_weight, places),
        "condition_number": rounded(condition_number, places),
        "residual_rms_fit_region_px": rounded(fit_region_rms, places),
        "residual_rms_px": rounded(residual_rms, places),
        "independent_motion_recovery_error_rms_px": rounded(independent_error_rms, places),
        "independent_motion_recovery_ratio": ratio(independent_error_rms, truth_rms, places),
        "ego_field_endpoint_error_px_background": rounded(
            _endpoint_error(predicted, camera_flow, strided_background), places
        ),
        "ego_field_endpoint_error_px_hand": rounded(
            _endpoint_error(predicted, camera_flow, scene.hand_mask), places
        ),
    }


def _evaluate_row(contract: JsonObject, row: JsonObject, layer: str) -> JsonObject:
    scene, camera_flow, total_flow, background_flow, independent_truth = _fields_for_row(contract, row)
    motion = next(m for m in contract["motion_cases"] if m["id"] == row["motion_case_id"])
    rotation, translation = _motion_per_pair(motion, float(contract["pair_interval_s"]))
    estimator_note = "exact analytic finite-motion field"
    if layer == "rendered_farneback":
        from cyclegraph.signal.flow_farneback import FarnebackFlow  # noqa: PLC0415

        first, second = render_pair_from_flow(
            total_flow,
            texture_family=row["texture_family"],
            seed=int(row["texture_seed"]),
        )
        estimated = FarnebackFlow().flow(first, second)
        if estimated is None:
            raise ValueError(f"Farneback failed closed on governed synthetic row {row['experiment_id']}")
        total_flow = estimated
        estimator_note = (
            "secondary estimator-interaction field; exact truth references remain the analytic inputs"
        )

    methods = [
        _method_metrics(method, total_flow, camera_flow, independent_truth, scene, contract)
        for method in contract["methods"]
    ]
    by_id = {m["method_id"]: m for m in methods}
    scalar = by_id["scalar_median_baseline"]["residual_rms_px"]
    candidate = by_id["kb_rot3_planar_trans"]["residual_rms_px"]
    irreducible: float | None
    if all(float(v) == 0.0 for v in translation):
        # Rotation is exactly depth-independent in the geometry (D137). Floating-point noise
        # from subtracting two independently projected finite-motion fields is not a parallax
        # floor, and ratios against it would be numerical artefacts rather than machinery evidence.
        irreducible = 0.0
    else:
        irreducible = rms_in_mask(
            (camera_flow.astype(np.float64) - background_flow.astype(np.float64)).astype(np.float32),
            scene.hand_mask,
        )
    oracle = by_id["oracle_depth_not_deployable"]["residual_rms_px"]
    places = int(contract["rounding"]["decimal_places"])
    for method in methods:
        method["residual_ratio_over_scalar"] = ratio(method["residual_rms_px"], scalar, places)
        method["residual_ratio_over_irreducible"] = ratio(
            method["residual_rms_px"], irreducible, places
        )
    result: JsonObject = {
        "experiment_id": str(row["experiment_id"]),
        "layer": layer,
        "scene_family": str(row["scene_family"]),
        "motion_case_id": str(row["motion_case_id"]),
        "rotation_rad_per_pair": vector_list(rotation, places),
        "translation_m_per_pair": vector_list(translation, places),
        "hand_motion_case": str(row["hand_motion_case"]),
        "hand_pose_id": str(row["hand_pose_id"]),
        "mask_condition": str(row["mask_condition"]),
        "calibration_case": str(row["calibration_case"]),
        "resolution": [int(contract["resolution"]["width"]), int(contract["resolution"]["height"])],
        "pair_interval_s": float(contract["pair_interval_s"]),
        "field_source": estimator_note,
        "scalar_residual_rms_px": scalar,
        "parametric_residual_rms_px": candidate,
        "irreducible_depth_unaware_rms_px": rounded(irreducible, places),
        "oracle_depth_residual_rms_px": oracle,
        "residual_ratio_parametric_over_scalar": ratio(candidate, scalar, places),
        # The irreducible reference is a camera-motion floor. On rows with injected independent
        # hand motion, total residual contains that independent component by design, so the ratio
        # is not a like-for-like machinery comparison and is explicit absence. Independent-motion
        # recovery metrics remain populated on those rows.
        "residual_ratio_parametric_over_irreducible": (
            ratio(candidate, irreducible, places)
            if row["hand_motion_case"] == "static" else None
        ),
        "methods": methods,
    }
    if layer == "rendered_farneback":
        result["texture_family"] = str(row["texture_family"])
        result["texture_seed"] = int(row["texture_seed"])
    return result


def _aggregate(rows: list[JsonObject]) -> JsonObject:
    exact = [r for r in rows if r["layer"] == "exact_field"]
    rendered = [r for r in rows if r["layer"] == "rendered_farneback"]

    def ratios(subset: list[JsonObject], key: str) -> JsonObject:
        values = [float(r[key]) for r in subset if r[key] is not None]
        if not values:
            return {"count": 0, "min": None, "median": None, "max": None}
        return {
            "count": len(values),
            "min": round(min(values), 6),
            "median": round(float(np.median(values)), 6),
            "max": round(max(values), 6),
        }

    failure_counts: dict[str, int] = {}
    for row in rows:
        for method in row["methods"]:
            key = f"{method['method_id']}:{method['fit_status']}"
            failure_counts[key] = failure_counts.get(key, 0) + 1
    return {
        "description": "Descriptive statistics over the fixed synthetic design only; not population inference.",
        "exact_rows": len(exact),
        "rendered_rows": len(rendered),
        "candidate_over_scalar_exact": ratios(exact, "residual_ratio_parametric_over_scalar"),
        "candidate_over_irreducible_exact": ratios(exact, "residual_ratio_parametric_over_irreducible"),
        "candidate_over_scalar_rendered": ratios(rendered, "residual_ratio_parametric_over_scalar"),
        "fit_status_counts": dict(sorted(failure_counts.items())),
    }


def build_payload(contract_path: Path) -> JsonObject:
    contract_identity = repository_relative_path(contract_path, "the experiment contract")
    contract = load_json_strict(contract_path)
    rows = [
        _evaluate_row(contract, row, "exact_field")
        for row in contract["exact_rows"]
    ]
    rows.extend(
        _evaluate_row(contract, row, "rendered_farneback")
        for row in contract["rendered_rows"]
    )
    contract_hash = sha256_file(contract_path)
    payload: JsonObject = {
        "schema_version": 1,
        "post_hoc": True,
        "synthetic_machinery_evidence": True,
        "corpus_evidence": False,
        "exposure_evidence": False,
        "registered_claim_impact": "none",
        "generated": "deterministic-contract-output-no-wall-clock",
        "what_this_is": (
            "Exact synthetic machinery evidence about lens-aware parametric ego-motion "
            "mitigation under the frozen issue-38 contract. Exact finite-motion analytic "
            "fields are primary; deterministic rendered Farneback rows are secondary "
            "estimator-interaction evidence."
        ),
        "what_this_is_not": [
            "not corpus evidence or exposure evidence",
            "not NC-f, NC-dc, H1a, or the licensed Ego4D control",
            "not validation of a production speed-rule replacement",
            "not evidence retiring A11 or A14",
            "not metric camera translation or scene-depth recovery",
            "not population inference over factories, workers, clips, or real head motion"
        ],
        "protocol_contract_sha256": contract_hash,
        "deterministic": True,
        "seed_policy": (
            "No implementation-time random draws. Rendered texture seeds are fixed contract inputs."
        ),
        "inputs": {
            "contract_path": contract_identity,
            "resolution": contract["resolution"],
            "pair_interval_s": contract["pair_interval_s"],
            "fit": contract["fit"],
        },
        "models": contract["methods"],
        "rows": rows,
        "aggregates": _aggregate(rows),
        "deletion_tests": contract["deletion_expectations"],
        "limitations": [
            "within this fixed depth-unaware parametric model class, translation parallax cannot be driven exactly to zero when depth varies; the measured floor is model-class evidence, not a universal impossibility proof",
            "planar coefficients are algebraic full-rank reparameterisations with exact projective redundancies removed, never metric translation or plane-normal parameters",
            "oracle-depth cancellation is an information upper bound, never deployable machinery",
            "planar synthetic scenes are not factory scenes",
            "independent hand motion can imitate parallax exactly",
            "calibration perturbations are sensitivity fixtures, not fleet calibration evidence",
            "rendered pairs use backward first-order warping and are secondary evidence",
            "rolling-shutter rows measure violation of a global model and validate no correction",
            "no scientific, exposure, corpus, licence, or negative-control gate is advanced"
        ],
    }
    return payload


def canonical_json(payload: JsonObject) -> str:
    return json.dumps(payload, indent=2, allow_nan=False) + "\n"


def compare_payloads(reference: JsonObject, regenerated: JsonObject) -> list[str]:
    # No `==` fast path: Python considers 1 and 1.0 equal even though this comparison mode is
    # exact about JSON leaf types as well as values.
    differences: list[str] = []

    def walk(a: Any, b: Any, path: str) -> None:
        if type(a) is not type(b):
            differences.append(f"{path}: type {type(a).__name__} != {type(b).__name__}")
            return
        if isinstance(a, dict):
            if set(a) != set(b):
                differences.append(f"{path}: keys differ")
                return
            for key in a:
                walk(a[key], b[key], f"{path}.{key}" if path else key)
        elif isinstance(a, list):
            if len(a) != len(b):
                differences.append(f"{path}: list length {len(a)} != {len(b)}")
                return
            for index, (x, y) in enumerate(zip(a, b, strict=True)):
                walk(x, y, f"{path}[{index}]")
        elif a != b:
            differences.append(f"{path}: {a!r} != {b!r}")

    walk(reference, regenerated, "")
    return differences[:100]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", default="scripts/egomotion_parametric_contract.json")
    parser.add_argument("--out", default="results/egomotion_parametric.json")
    parser.add_argument("--compare", default=None)
    parser.add_argument(
        "--overwrite-reference",
        action="store_true",
        help="permit replacing an existing output artifact; comparison regeneration never needs it",
    )
    args = parser.parse_args(argv)

    contract_path = ROOT / args.contract
    out = ROOT / args.out
    if args.compare is not None:
        compare_path = ROOT / args.compare
        if compare_path.resolve() == out.resolve():
            print("REFUSING: comparison output must not overwrite the reference artifact", file=sys.stderr)
            return 2
        if out.exists() and not args.overwrite_reference:
            print(
                "REFUSING: comparison output exists; choose a fresh output path or pass "
                "--overwrite-reference for an explicitly governed replacement",
                file=sys.stderr,
            )
            return 2
    elif out.exists() and not args.overwrite_reference:
        print(
            "REFUSING: output artifact exists; use --compare for reproduction or "
            "--overwrite-reference for an explicitly governed replacement",
            file=sys.stderr,
        )
        return 2
    payload = build_payload(contract_path)
    text = canonical_json(payload)

    if args.compare is not None:
        compare_path = ROOT / args.compare
        reference = load_json_strict(compare_path)
        differences = compare_payloads(reference, payload)
        if differences:
            print("comparison failed:", file=sys.stderr)
            for difference in differences:
                print(f"  {difference}", file=sys.stderr)
            return 1
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            if args.overwrite_reference:
                atomic_write_text(out, text)
            else:
                atomic_write_text_once(out, text)
        except FileExistsError:
            print("REFUSING: comparison output appeared during regeneration", file=sys.stderr)
            return 2
        print("comparison passed: exact contract-rounded artifact equality")
        print(f"wrote regenerated comparison copy {args.out}")
        return 0

    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        if args.overwrite_reference:
            atomic_write_text(out, text)
        else:
            atomic_write_text_once(out, text)
    except FileExistsError:
        print("REFUSING: output artifact appeared during generation", file=sys.stderr)
        return 2
    print(f"wrote {args.out}")
    print(f"  rows: {len(payload['rows'])}; contract sha256 {payload['protocol_contract_sha256']}")
    print("  labels: synthetic machinery evidence only; corpus/exposure evidence false")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
