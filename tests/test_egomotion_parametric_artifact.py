"""Committed-artifact invariants for the issue-38 synthetic machinery evidence."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from cyclegraph.signal.egomotion_fixtures import contract_camera
from cyclegraph.signal.synthetic import unproject, valid_mask

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_egomotion_parametric  # noqa: E402
from measure_egomotion_parametric import (  # noqa: E402
    DuplicateKeyError,
    compare_payloads,
    load_json_strict,
    repository_relative_path,
)

ARTIFACT = ROOT / "results" / "egomotion_parametric.json"
CONTRACT = ROOT / "scripts" / "egomotion_parametric_contract.json"


def test_artifact_passes_the_read_only_adversarial_checker() -> None:
    assert check_egomotion_parametric.check(ARTIFACT, CONTRACT) == []


def test_artifact_labels_and_contract_binding_are_exact() -> None:
    artifact = load_json_strict(ARTIFACT)
    assert artifact["post_hoc"] is True
    assert artifact["synthetic_machinery_evidence"] is True
    assert artifact["corpus_evidence"] is False
    assert artifact["exposure_evidence"] is False
    assert artifact["registered_claim_impact"] == "none"
    assert artifact["deterministic"] is True
    assert artifact["protocol_contract_sha256"] == hashlib.sha256(CONTRACT.read_bytes()).hexdigest()
    assert artifact["inputs"]["contract_path"] == "scripts/egomotion_parametric_contract.json"
    assert not Path(artifact["inputs"]["contract_path"]).is_absolute()
    joined = json.dumps(artifact)
    assert "corpus evidence or exposure evidence" in joined
    assert "not validation of a production speed-rule replacement" in joined
    assert "retires A14" not in joined


def test_contract_identity_is_stable_for_absolute_input_and_refuses_outside_paths(tmp_path: Path) -> None:
    absolute_contract = (ROOT / "scripts" / "egomotion_parametric_contract.json").resolve()
    assert repository_relative_path(absolute_contract, "test contract") == (
        "scripts/egomotion_parametric_contract.json"
    )
    outside = tmp_path / "outside-contract.json"
    outside.write_text("{}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="inside the repository checkout"):
        repository_relative_path(outside, "test contract")


def test_row_contract_is_complete_and_structural_zero_is_not_a_false_ratio() -> None:
    artifact = load_json_strict(ARTIFACT)
    contract = load_json_strict(CONTRACT)
    rows = artifact["rows"]
    assert len(rows) == len(contract["exact_rows"]) + len(contract["rendered_rows"])
    assert {row["layer"] for row in rows} == {"exact_field", "rendered_farneback"}
    method_order = [m["id"] for m in contract["methods"]]
    for row in rows:
        assert [m["method_id"] for m in row["methods"]] == method_order
        assert row["resolution"] == [960, 540]
    rotation = next(row for row in rows if row["experiment_id"] == "nominal_rot_yaw_30")
    assert rotation["irreducible_depth_unaware_rms_px"] == 0.0
    assert rotation["residual_ratio_parametric_over_irreducible"] is None
    oracle = next(m for m in rotation["methods"] if m["method_id"] == "oracle_depth_not_deployable")
    assert oracle["residual_rms_px"] == 0.0


def test_negative_controls_and_violation_arms_are_present() -> None:
    artifact = load_json_strict(ARTIFACT)
    ids = {row["experiment_id"] for row in artifact["rows"]}
    required = {
        "mask_full_frame_moving",
        "rolling_shutter_rot",
        "rolling_shutter_comb",
        "calibration_focal_plus",
        "calibration_principal_shift",
        "calibration_radial_plus",
        "adversarial_parallax_ambiguity",
        "piecewise_comb",
        "smooth_nonplanar_comb",
    }
    assert required <= ids
    full = next(row for row in artifact["rows"] if row["experiment_id"] == "mask_full_frame_moving")
    statuses = {m["method_id"]: m["fit_status"] for m in full["methods"]}
    assert statuses["kb_rot3_planar_trans"] == "insufficient_background"
    assert statuses["kb_rot3_planar_trans_fit_with_hand"] == "ok"


def test_strict_json_rejects_duplicate_keys(tmp_path: Path) -> None:
    path = tmp_path / "duplicate.json"
    path.write_text('{"a": 1, "a": 2}\n', encoding="utf-8")
    with pytest.raises(DuplicateKeyError):
        load_json_strict(path)


def test_exact_comparison_fails_closed_on_leaf_type_or_value_changes() -> None:
    reference = {"a": [1, {"b": 2.0}], "c": None}
    assert compare_payloads(reference, json.loads(json.dumps(reference))) == []
    changed = {"a": [1, {"b": 2}], "c": None}
    assert compare_payloads(reference, changed)
    missing = {"a": [1], "c": None}
    assert compare_payloads(reference, missing)


def test_compare_mode_refuses_to_alias_the_reference_before_regeneration() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "scripts/measure_egomotion_parametric.py",
            "--out", "results/egomotion_parametric.json",
            "--compare", "results/egomotion_parametric.json",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == 2
    assert "must not overwrite the reference artifact" in result.stderr


def test_compare_mode_refuses_to_replace_an_existing_output(tmp_path: Path) -> None:
    out = tmp_path / "existing-comparison-output.json"
    out.write_text("sentinel\n", encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            "scripts/measure_egomotion_parametric.py",
            "--out", str(out),
            "--compare", "results/egomotion_parametric.json",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == 2
    assert "REFUSING: comparison output exists" in result.stderr
    assert out.read_text(encoding="utf-8") == "sentinel\n"


def test_writer_refuses_unmarked_replacement_of_an_existing_artifact(tmp_path: Path) -> None:
    out = tmp_path / "existing.json"
    out.write_text("{}\n", encoding="utf-8")
    result = subprocess.run(
        [
            sys.executable,
            "scripts/measure_egomotion_parametric.py",
            "--out", str(out),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    assert result.returncode == 2
    assert "REFUSING: output artifact exists" in result.stderr
    assert out.read_text(encoding="utf-8") == "{}\n"


def test_contract_rotation_labels_match_axis_components() -> None:
    contract = load_json_strict(CONTRACT)
    axis_for_label = {"pitch": 0, "yaw": 1, "roll": 2}
    motions = {row["id"]: row["rotation_deg_per_s"] for row in contract["motion_cases"]}
    for motion_id, vector in motions.items():
        labels = [label for label in axis_for_label if label in motion_id]
        if not labels:
            continue
        axis = axis_for_label[labels[0]]
        assert vector[axis] != 0.0, motion_id
        for other in range(3):
            if other != axis:
                assert vector[other] == 0.0, motion_id
    assert motions["rot_yaw_2"] == [0.0, 2.0, 0.0]
    assert motions["rot_yaw_30"] == [0.0, 30.0, 0.0]
    assert motions["rot_pitch_10"] == [10.0, 0.0, 0.0]
    assert motions["comb_yaw_trans"][0:2] == [0.0, 10.0]


def test_contract_piecewise_planes_intersect_every_valid_declared_ray_in_front() -> None:
    """Recompute the independent plane-intersection attack at contract resolution."""
    contract = load_json_strict(CONTRACT)
    cam = contract_camera(
        int(contract["resolution"]["width"]), int(contract["resolution"]["height"])
    )
    ys, xs = np.mgrid[0:cam.height, 0:cam.width].astype(np.float64)
    pixels = np.stack([xs, ys], axis=-1)
    rays = unproject(cam, pixels).astype(np.float64)
    xnorm = xs / max(cam.width - 1, 1)
    ynorm = ys / max(cam.height - 1, 1)
    valid = valid_mask(cam)
    for plane in contract["geometry"]["piecewise_planes"]:
        normal = np.asarray(plane["normal"], dtype=np.float64)
        normal /= float(np.linalg.norm(normal))
        with np.errstate(divide="ignore", invalid="ignore"):
            plane_depth = float(plane["distance_m"]) * rays[..., 2] / (rays @ normal)
        region = (
            (xnorm >= float(plane["x_range"][0])) & (xnorm <= float(plane["x_range"][1]))
            & (ynorm >= float(plane["y_range"][0])) & (ynorm <= float(plane["y_range"][1]))
        )
        selected = plane_depth[region & valid]
        assert selected.size > 0, plane["name"]
        assert np.isfinite(selected).all(), plane["name"]
        assert (selected > 0.0).all(), plane["name"]
