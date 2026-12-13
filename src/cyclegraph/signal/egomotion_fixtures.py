"""Deterministic synthetic fixtures for the issue-38 ego-motion machinery experiment.

These fixtures are exact synthetic machinery inputs. They are not corpus scenes, not sampled
human behaviour, and not evidence about real camera-motion distributions. Every family,
position, degradation and seed is selected by the frozen contract rather than by an
implementation-time random draw.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal, cast

import numpy as np
import numpy.typing as npt

from cyclegraph.signal.egomotion_parametric import scaled_camera
from cyclegraph.signal.ports import Flow, HandBox, Mask, box_mask
from cyclegraph.signal.synthetic import (
    CORPUS_CAMERA,
    Camera,
    hand_box_for,
    pink_texture,
    project,
    texture,
    unproject,
    valid_mask,
)

FloatArray = npt.NDArray[np.float64]

SceneFamily = Literal[
    "nominal_planar",
    "sloped_planar",
    "piecewise_planar",
    "smooth_nonplanar",
    "rolling_shutter_nominal",
]


@lru_cache(maxsize=16)
def _pixel_rays(cam: Camera) -> FloatArray:
    """Cached inverse projection for a frozen camera object; callers never mutate the result."""
    ys, xs = np.mgrid[0:cam.height, 0:cam.width]
    pixels = np.stack([xs.astype(np.float64), ys.astype(np.float64)], axis=-1)
    return unproject(cam, pixels).astype(np.float64)


@dataclass(frozen=True, slots=True)
class PlaneSpec:
    name: str
    normal: tuple[float, float, float]
    distance_m: float
    x_range: tuple[float, float]
    y_range: tuple[float, float]


@dataclass(frozen=True, slots=True)
class SyntheticSceneFixture:
    """One exact scene input. `hand_mask` is truth; `fit_mask` is the declared/degraded mask."""

    camera: Camera
    fitting_camera: Camera
    hand_box: HandBox
    depth_m: FloatArray
    background_depth_m: FloatArray
    hand_mask: Mask
    fit_mask: Mask
    scene_family: str
    hand_pose_id: str
    mask_condition: str
    calibration_case: str


def contract_camera(width: int, height: int) -> Camera:
    """Nominal corpus Kannala-Brandt intrinsics scaled to the contract resolution."""
    return scaled_camera(CORPUS_CAMERA, width, height)


def perturb_camera(
    cam: Camera,
    *,
    fx_scale: float,
    fy_scale: float,
    cx_shift_px: float,
    cy_shift_px: float,
    radial_scale: float,
) -> Camera:
    """Fixed calibration sensitivity perturbation. This is never a fleet-calibration claim."""
    return Camera(
        fx=cam.fx * fx_scale,
        fy=cam.fy * fy_scale,
        cx=cam.cx + cx_shift_px,
        cy=cam.cy + cy_shift_px,
        k=cast(tuple[float, float, float, float], tuple(float(x) * radial_scale for x in cam.k)),
        width=cam.width,
        height=cam.height,
    )


def posed_hand_box(cam: Camera, x_offset_fraction: float, y_offset_fraction: float) -> HandBox:
    """Move the geometric centre hand box by fixed fractions of frame extent."""
    base = hand_box_for(cam)
    x = base.x + x_offset_fraction * cam.width
    y = base.y + y_offset_fraction * cam.height
    x = min(max(1.0, x), cam.width - base.width - 1.0)
    y = min(max(1.0, y), cam.height - base.height - 1.0)
    return HandBox(x=x, y=y, width=base.width, height=base.height, score=1.0)


def _normalised_grid(cam: Camera) -> tuple[FloatArray, FloatArray]:
    ys, xs = np.mgrid[0:cam.height, 0:cam.width].astype(np.float64)
    return xs / max(cam.width - 1, 1), ys / max(cam.height - 1, 1)


def _require_positive_on_valid_rays(depth: FloatArray, valid: Mask, label: str) -> None:
    """Fail loudly when declared scene geometry does not exist in front of the camera."""
    selected = depth[valid]
    if selected.size == 0 or not np.isfinite(selected).all() or not (selected > 0.0).all():
        raise ValueError(f"{label} does not have finite positive depth on every valid ray")


def background_depth(
    cam: Camera,
    family: SceneFamily,
    *,
    background_distance_m: float,
    sloped_normal: tuple[float, float, float],
    sloped_distance_m: float,
    piecewise_planes: tuple[PlaneSpec, ...],
    smooth_base_m: float,
    smooth_quadratic_m: float,
) -> FloatArray:
    """Exact positive depth for every valid ray in a declared synthetic scene family."""
    rays = _pixel_rays(cam)
    xnorm, ynorm = _normalised_grid(cam)
    valid = valid_mask(cam)
    depth = np.full((cam.height, cam.width), background_distance_m, dtype=np.float64)

    if family in {"sloped_planar", "piecewise_planar"}:
        if family == "sloped_planar":
            normal = np.asarray(sloped_normal, dtype=np.float64)
            normal /= float(np.linalg.norm(normal))
            denom = rays @ normal
            with np.errstate(divide="ignore", invalid="ignore"):
                depth = sloped_distance_m * rays[..., 2] / denom
            _require_positive_on_valid_rays(depth, valid, "sloped plane")
        else:
            depth.fill(np.nan)
            for plane in piecewise_planes:
                normal = np.asarray(plane.normal, dtype=np.float64)
                normal /= float(np.linalg.norm(normal))
                denom = rays @ normal
                with np.errstate(divide="ignore", invalid="ignore"):
                    plane_depth = plane.distance_m * rays[..., 2] / denom
                region = (
                    (xnorm >= plane.x_range[0]) & (xnorm <= plane.x_range[1])
                    & (ynorm >= plane.y_range[0]) & (ynorm <= plane.y_range[1])
                )
                declared_valid = region & valid
                if not declared_valid.any():
                    raise ValueError(f"piecewise plane {plane.name} covers no valid image rays")
                selected = plane_depth[declared_valid]
                if not np.isfinite(selected).all() or not (selected > 0.0).all():
                    raise ValueError(
                        f"piecewise plane {plane.name} does not intersect every valid declared ray in front of the camera"
                    )
                depth[region] = plane_depth[region]
            missing = ~np.isfinite(depth) | (depth <= 0.0)
            depth[missing] = background_distance_m
    elif family == "smooth_nonplanar":
        centred_x = 2.0 * xnorm - 1.0
        centred_y = 2.0 * ynorm - 1.0
        depth = smooth_base_m + smooth_quadratic_m * (centred_x * centred_x + centred_y * centred_y)

    depth = np.asarray(depth, dtype=np.float64)
    depth[~valid] = np.nan
    depth[depth <= 0.0] = np.nan
    _require_positive_on_valid_rays(depth, valid, f"{family} scene")
    return depth


def _shifted(mask: Mask, dy: int, dx: int, fill: bool) -> Mask:
    out = np.full_like(mask, fill)
    ysrc0 = max(0, -dy)
    ysrc1 = min(mask.shape[0], mask.shape[0] - dy)
    xsrc0 = max(0, -dx)
    xsrc1 = min(mask.shape[1], mask.shape[1] - dx)
    ydst0 = max(0, dy)
    ydst1 = min(mask.shape[0], mask.shape[0] + dy)
    xdst0 = max(0, dx)
    xdst1 = min(mask.shape[1], mask.shape[1] + dx)
    if ysrc1 > ysrc0 and xsrc1 > xsrc0:
        out[ydst0:ydst1, xdst0:xdst1] = mask[ysrc0:ysrc1, xsrc0:xsrc1]
    return out


def dilate_mask(mask: Mask, radius_px: int) -> Mask:
    """Deterministic square structuring-element dilation in pure numpy."""
    if radius_px < 0:
        raise ValueError("radius is nonnegative")
    out = mask.copy()
    for dy in range(-radius_px, radius_px + 1):
        for dx in range(-radius_px, radius_px + 1):
            if dy == 0 and dx == 0:
                continue
            out |= _shifted(mask, dy, dx, False)
    return out


def erode_mask(mask: Mask, radius_px: int) -> Mask:
    """Deterministic square structuring-element erosion in pure numpy."""
    if radius_px < 0:
        raise ValueError("radius is nonnegative")
    return ~dilate_mask(~mask, radius_px)


def degrade_hand_mask(
    exact: Mask,
    operation: str,
    radius_px: int,
) -> Mask:
    """Apply one frozen mask degradation. A full-frame mask must fail downstream, not vanish."""
    if operation == "exact":
        return exact.copy()
    if operation == "erode":
        return erode_mask(exact, radius_px)
    if operation == "dilate":
        return dilate_mask(exact, radius_px)
    if operation == "false_positive_patch":
        out = exact.copy()
        ys, xs = np.where(exact)
        if ys.size == 0:
            return out
        y0, y1 = int(ys.min()), int(ys.max()) + 1
        x1 = int(xs.max()) + 1
        out[y0:y1, x1:min(out.shape[1], x1 + 2 * radius_px)] = True
        return out
    if operation == "missed_edge_strip":
        out = exact.copy()
        ys, xs = np.where(exact)
        if ys.size:
            edge = xs >= int(xs.max()) + 1 - radius_px
            out[ys[edge], xs[edge]] = False
        return out
    if operation == "full_frame":
        return np.ones_like(exact)
    raise ValueError(f"unknown mask operation: {operation}")


def make_scene_fixture(
    *,
    width: int,
    height: int,
    family: SceneFamily,
    hand_offsets: tuple[float, float],
    hand_pose_id: str,
    mask_operation: str,
    mask_radius_px: int,
    calibration: dict[str, float],
    calibration_case: str,
    hand_distance_m: float,
    background_distance_m: float,
    sloped_normal: tuple[float, float, float],
    sloped_distance_m: float,
    piecewise_planes: tuple[PlaneSpec, ...],
    smooth_base_m: float,
    smooth_quadratic_m: float,
) -> SyntheticSceneFixture:
    """Construct one frozen scene, separating truth geometry from the fitting calibration."""
    fitting = contract_camera(width, height)
    truth = perturb_camera(fitting, **calibration)
    geometric_family: SceneFamily = (
        "nominal_planar" if family == "rolling_shutter_nominal" else family
    )
    box = posed_hand_box(truth, hand_offsets[0], hand_offsets[1])
    exact_hand = box_mask((height, width), [box])
    bg_depth = background_depth(
        truth,
        geometric_family,
        background_distance_m=background_distance_m,
        sloped_normal=sloped_normal,
        sloped_distance_m=sloped_distance_m,
        piecewise_planes=piecewise_planes,
        smooth_base_m=smooth_base_m,
        smooth_quadratic_m=smooth_quadratic_m,
    )
    depth = bg_depth.copy()
    depth[exact_hand] = hand_distance_m
    return SyntheticSceneFixture(
        camera=truth,
        fitting_camera=fitting,
        hand_box=box,
        depth_m=depth,
        background_depth_m=bg_depth,
        hand_mask=exact_hand,
        fit_mask=degrade_hand_mask(exact_hand, mask_operation, mask_radius_px),
        scene_family=family,
        hand_pose_id=hand_pose_id,
        mask_condition=mask_operation,
        calibration_case=calibration_case,
    )


def rotation_matrix(rotation_rad: tuple[float, float, float] | list[float]) -> FloatArray:
    """Axis-angle rotation matrix for a finite rotation vector in radians per pair."""
    vector = np.asarray(rotation_rad, dtype=np.float64)
    angle = float(np.linalg.norm(vector))
    if angle == 0.0:
        return np.eye(3, dtype=np.float64)
    axis = vector / angle
    x, y, z = (float(v) for v in axis)
    c = math.cos(angle)
    s = math.sin(angle)
    one_c = 1.0 - c
    return np.array([
        [c + x * x * one_c, x * y * one_c - z * s, x * z * one_c + y * s],
        [y * x * one_c + z * s, c + y * y * one_c, y * z * one_c - x * s],
        [z * x * one_c - y * s, z * y * one_c + x * s, c + z * z * one_c],
    ], dtype=np.float64)


def exact_camera_flow(
    cam: Camera,
    depth_m: FloatArray,
    rotation_rad: tuple[float, float, float] | list[float],
    translation_m: tuple[float, float, float] | list[float],
    *,
    rolling_shutter: bool = False,
) -> Flow:
    """Exact finite-motion flow for arbitrary rotation and translation, in pixels per pair.

    Rolling-shutter rows use a fixed deterministic motion ramp centred on the global motion.
    That is a violation fixture, not a rolling-shutter correction model.
    """
    if depth_m.shape != (cam.height, cam.width):
        raise ValueError("depth and camera dimensions differ")
    ys, xs = np.mgrid[0:cam.height, 0:cam.width]
    pixels = np.stack([xs.astype(np.float64), ys.astype(np.float64)], axis=-1)
    rays = _pixel_rays(cam)
    with np.errstate(divide="ignore", invalid="ignore"):
        points = rays * (depth_m / rays[..., 2])[..., None]
    rot = rotation_matrix(rotation_rad)
    trans = np.asarray(translation_m, dtype=np.float64)
    flow = np.full((cam.height, cam.width, 2), np.nan, dtype=np.float64)
    if not rolling_shutter:
        moved = (points - trans) @ rot
        flow = project(cam, moved) - pixels
    else:
        for row in range(cam.height):
            scale = 0.5 + row / max(cam.height - 1, 1)
            row_rot = rotation_matrix([float(v) * scale for v in rotation_rad])
            row_trans = trans * scale
            moved = (points[row] - row_trans) @ row_rot
            flow[row] = project(cam, moved) - pixels[row]
    flow[~valid_mask(cam)] = np.nan
    return flow.astype(np.float32)


def add_independent_hand_motion(
    camera_flow: Flow,
    hand_mask: Mask,
    vector_px: tuple[float, float] | list[float],
) -> Flow:
    """Composite a known rigid independent hand displacement over exact camera flow."""
    out = camera_flow.astype(np.float64).copy()
    out[hand_mask] += np.asarray(vector_px, dtype=np.float64)
    return out.astype(np.float32)


def render_pair_from_flow(
    flow: Flow,
    *,
    texture_family: Literal["octave", "pink"],
    seed: int,
) -> tuple[npt.NDArray[np.uint8], npt.NDArray[np.uint8]]:
    """Deterministic backward first-order pair for the estimator-interaction layer.

    This uses the same approximation posture as the existing synthetic renderer: it is not
    exact image formation, and rendered evidence remains secondary to exact analytic fields.
    """
    height, width = flow.shape[:2]
    first = (
        texture(height, width, seed=seed) if texture_family == "octave"
        else pink_texture(height, width, seed=seed)
    ).astype(np.float64)
    ys, xs = np.mgrid[0:height, 0:width].astype(np.float64)
    finite = np.isfinite(flow).all(axis=-1)
    sx = np.clip(np.where(finite, xs - flow[..., 0], xs), 0, width - 1)
    sy = np.clip(np.where(finite, ys - flow[..., 1], ys), 0, height - 1)
    x0 = np.floor(sx).astype(np.int64)
    y0 = np.floor(sy).astype(np.int64)
    fx = sx - x0
    fy = sy - y0
    x1 = np.clip(x0 + 1, 0, width - 1)
    y1 = np.clip(y0 + 1, 0, height - 1)
    x0 = np.clip(x0, 0, width - 1)
    y0 = np.clip(y0, 0, height - 1)
    top = first[y0, x0] * (1.0 - fx) + first[y0, x1] * fx
    bottom = first[y1, x0] * (1.0 - fx) + first[y1, x1] * fx
    second = top * (1.0 - fy) + bottom * fy
    first = np.where(finite, first, 0.0)
    second = np.where(finite, second, 0.0)
    return first.round().astype(np.uint8), second.round().astype(np.uint8)
