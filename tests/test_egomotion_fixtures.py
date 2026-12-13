"""Invariant tests for deterministic issue-38 synthetic fixtures."""

from __future__ import annotations

from typing import Literal

import numpy as np
import pytest

from cyclegraph.signal.synthetic import Scene, analytic_flow, unproject

from cyclegraph.signal.egomotion_fixtures import (
    PlaneSpec,
    SyntheticSceneFixture,
    degrade_hand_mask,
    exact_camera_flow,
    make_scene_fixture,
    render_pair_from_flow,
    rotation_matrix,
)


def _fixture(
    family: Literal[
        "nominal_planar", "sloped_planar", "piecewise_planar", "smooth_nonplanar",
        "rolling_shutter_nominal",
    ] = "nominal_planar",
    mask_operation: str = "exact",
) -> SyntheticSceneFixture:
    return make_scene_fixture(
        width=240,
        height=135,
        family=family,
        hand_offsets=(0.0, 0.0),
        hand_pose_id="centre",
        mask_operation=mask_operation,
        mask_radius_px=2,
        calibration={
            "fx_scale": 1.0,
            "fy_scale": 1.0,
            "cx_shift_px": 0.0,
            "cy_shift_px": 0.0,
            "radial_scale": 1.0,
        },
        calibration_case="nominal",
        hand_distance_m=0.45,
        background_distance_m=2.5,
        sloped_normal=(0.25, 0.1, 1.0),
        sloped_distance_m=2.5,
        piecewise_planes=(
            PlaneSpec("wall", (0.0, 0.0, 1.0), 2.7, (0.0, 1.0), (0.0, 1.0)),
        ),
        smooth_base_m=2.2,
        smooth_quadratic_m=0.5,
    )


def test_fixture_regeneration_is_exact_and_depth_is_positive_where_valid() -> None:
    first = _fixture()
    second = _fixture()
    np.testing.assert_array_equal(first.depth_m, second.depth_m)
    np.testing.assert_array_equal(first.hand_mask, second.hand_mask)
    finite = np.isfinite(first.depth_m)
    assert finite.sum() > 0
    assert (first.depth_m[finite] > 0.0).all()
    assert first.hand_mask.any()
    assert first.fit_mask.shape == first.depth_m.shape


def test_mask_degradations_have_expected_direction_and_full_frame_fails_closed_later() -> None:
    exact = _fixture().hand_mask
    eroded = degrade_hand_mask(exact, "erode", 2)
    dilated = degrade_hand_mask(exact, "dilate", 2)
    missed = degrade_hand_mask(exact, "missed_edge_strip", 2)
    full = degrade_hand_mask(exact, "full_frame", 0)
    assert int(eroded.sum()) < int(exact.sum())
    assert int(dilated.sum()) > int(exact.sum())
    assert int(missed.sum()) < int(exact.sum())
    assert bool(full.all())


def test_rolling_shutter_fixture_is_row_dependent() -> None:
    fixture = _fixture(family="rolling_shutter_nominal")
    depth = fixture.background_depth_m
    rotation = [0.02, 0.0, 0.0]
    rolling = exact_camera_flow(
        fixture.camera, depth, rotation, [0.0, 0.0, 0.0], rolling_shutter=True
    )
    global_flow = exact_camera_flow(fixture.camera, depth, rotation, [0.0, 0.0, 0.0])
    top = rolling[10, 120]
    bottom = rolling[124, 120]
    centre = global_flow[67, 120]
    assert np.isfinite(top).all() and np.isfinite(bottom).all() and np.isfinite(centre).all()
    assert not np.allclose(top, bottom)
    assert not np.allclose(rolling, global_flow)


def test_piecewise_plane_behind_the_camera_fails_closed() -> None:
    """A declared plane with no positive-depth intersection is invalid, not a NaN hole."""
    with pytest.raises(ValueError, match="bad_left_wall.*in front of the camera"):
        make_scene_fixture(
            width=240,
            height=135,
            family="piecewise_planar",
            hand_offsets=(0.0, 0.0),
            hand_pose_id="centre",
            mask_operation="exact",
            mask_radius_px=0,
            calibration={
                "fx_scale": 1.0,
                "fy_scale": 1.0,
                "cx_shift_px": 0.0,
                "cy_shift_px": 0.0,
                "radial_scale": 1.0,
            },
            calibration_case="nominal",
            hand_distance_m=0.45,
            background_distance_m=2.5,
            sloped_normal=(0.25, 0.1, 1.0),
            sloped_distance_m=2.5,
            piecewise_planes=(
                PlaneSpec("bad_left_wall", (1.0, 0.0, 0.2), 1.6, (0.0, 0.34), (0.0, 1.0)),
                PlaneSpec("wall", (0.0, 0.0, 1.0), 2.7, (0.34, 1.0), (0.0, 1.0)),
            ),
            smooth_base_m=2.2,
            smooth_quadratic_m=0.5,
        )


def test_sloped_plane_depth_is_the_exact_plane_in_camera_coordinates() -> None:
    fixture = _fixture(family="sloped_planar")
    normal = np.asarray((0.25, 0.1, 1.0), dtype=np.float64)
    normal /= float(np.linalg.norm(normal))
    ys, xs = np.mgrid[0:fixture.camera.height, 0:fixture.camera.width].astype(np.float64)
    pixels = np.stack([xs, ys], axis=-1)
    rays = unproject(fixture.camera, pixels)
    finite = np.isfinite(fixture.background_depth_m)
    points = rays * (fixture.background_depth_m / rays[..., 2])[..., None]
    violation = np.abs((points @ normal) - 2.5)[finite]
    assert float(np.max(violation)) < 1e-10


def test_rotation_vector_components_match_the_repository_yaw_pitch_roll_semantics() -> None:
    fixture = _fixture()
    cases: tuple[tuple[Literal["yaw", "pitch", "roll"], list[float]], ...] = (
        ("yaw", [0.0, 0.013, 0.0]),
        ("pitch", [0.013, 0.0, 0.0]),
        ("roll", [0.0, 0.0, 0.013]),
    )
    for axis, vector in cases:
        expected = analytic_flow(Scene(fixture.camera, fixture.hand_box), rotation_rad=0.013, axis=axis)
        got = exact_camera_flow(fixture.camera, fixture.depth_m, vector, [0.0, 0.0, 0.0])
        finite = np.isfinite(expected).all(axis=-1) & np.isfinite(got).all(axis=-1)
        np.testing.assert_allclose(got[finite], expected[finite], rtol=0.0, atol=2e-6)


def test_rotation_matrix_deterministic_identity_and_axis_angle() -> None:
    np.testing.assert_array_equal(rotation_matrix([0.0, 0.0, 0.0]), np.eye(3))
    first = rotation_matrix([0.01, -0.02, 0.03])
    second = rotation_matrix([0.01, -0.02, 0.03])
    np.testing.assert_array_equal(first, second)
    np.testing.assert_allclose(first @ first.T, np.eye(3), atol=1e-12)
    assert abs(float(np.linalg.det(first)) - 1.0) < 1e-12


def test_rendered_pair_is_deterministic_and_marks_invalid_lens_regions() -> None:
    fixture = _fixture()
    flow = exact_camera_flow(
        fixture.camera, fixture.depth_m, [0.01, 0.0, 0.0], [0.001, 0.0, 0.0]
    )
    a1, b1 = render_pair_from_flow(flow, texture_family="octave", seed=3)
    a2, b2 = render_pair_from_flow(flow, texture_family="octave", seed=3)
    np.testing.assert_array_equal(a1, a2)
    np.testing.assert_array_equal(b1, b2)
    invalid = ~np.isfinite(flow).all(axis=-1)
    assert invalid.any()
    assert (a1[invalid] == 0).all()
    assert (b1[invalid] == 0).all()
