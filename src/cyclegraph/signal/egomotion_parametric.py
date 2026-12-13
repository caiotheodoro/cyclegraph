"""Lens-aware parametric ego-motion fitting for the issue-38 synthetic machinery experiment.

This module is deliberately outside the production speed path. It consumes explicit dense
synthetic flow fields, camera geometry and masks; it performs no file I/O, no detector or flow
inference, and no corpus access. Its fitted translation coefficients are scaled algebraic
quantities, not metric camera translation: monocular inverse depth and translation scale are
not separately identifiable.

The coefficient order is frozen by ``scripts/egomotion_parametric_contract.json``::

    rot_x, rot_y, rot_z,
    tx_rx, tx_ry, tx_rz, ty_rx, ty_ry, ty_rz, tz_rx, tz_ry, tz_rz

Rotation coefficients multiply a lens-dependent rotational Jacobian. Translation coefficients
multiply translation Jacobians factored by unit-ray coordinates, so a planar inverse-depth
field is representable without observing depth. Oracle-depth subtraction is implemented only
in the measurement layer and is never a deployable model here.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

import math

import numpy as np
import numpy.typing as npt

from cyclegraph.signal.ports import Flow, Mask
from cyclegraph.signal.synthetic import Camera, project, unproject, valid_mask

FloatArray = npt.NDArray[np.float64]
BoolArray = npt.NDArray[np.bool_]

COEFFICIENT_ORDER: tuple[str, ...] = (
    "rot_x", "rot_y", "rot_z",
    "tx_rx", "tx_ry", "tx_rz",
    "ty_rx", "ty_ry", "ty_rz",
    "tz_rx", "tz_ry", "tz_rz",
)
"""Frozen coefficient names. JSON rows must use this order and never a mapping-dependent one."""

FitStatus = Literal["ok", "insufficient_background", "ill_conditioned", "invalid_input", "model_not_finite"]


@dataclass(frozen=True, slots=True)
class ParametricModelSpec:
    """A governed model variant. Deletions are explicit variants, not toggles in production."""

    model_variant: str
    rotation: bool
    translation: Literal["none", "fronto_parallel", "planar"]
    lens: Literal["kannala_brandt", "pinhole"] = "kannala_brandt"
    robust: bool = True
    include_hand: bool = False


@dataclass(frozen=True, slots=True)
class ParametricEgoMotionEstimate:
    """Fit result with explicit failure status. Absence is never represented as zero."""

    status: FitStatus
    status_reason: str | None
    model_variant: str
    coefficients: tuple[float, ...] | None
    n_fit_pixels: int
    n_inliers: int
    median_weight: float | None
    condition_number: float | None
    residual_rms_fit_region_px: float | None


@dataclass(frozen=True, slots=True)
class LensBasis:
    """Numerically differentiated projection Jacobians and unit rays for one camera."""

    rotation: FloatArray
    """Pixel rotational Jacobian, shape (h, w, 3, 2)."""

    translation: FloatArray
    """Unit-depth translation Jacobian before inverse-depth factoring, shape (h, w, 3, 2)."""

    rays: FloatArray
    """Unit rays per pixel, shape (h, w, 3)."""

    finite: BoolArray
    """Pixels whose projection derivatives and inverse rays are finite."""

    algebraic_rays: FloatArray
    """Unnormalized ray coordinates (x/z, y/z, 1), shape (h, w, 3)."""


def scaled_camera(base: Camera, width: int, height: int) -> Camera:
    """Scale a pinhole-style intrinsic matrix to a smaller frame without changing distortion."""
    if width <= 0 or height <= 0 or width > base.width or height > base.height:
        raise ValueError("the scaled frame is positive and no larger than the base frame")
    sx = width / base.width
    sy = height / base.height
    return Camera(
        fx=base.fx * sx,
        fy=base.fy * sy,
        cx=base.cx * sx,
        cy=base.cy * sy,
        k=base.k,
        width=width,
        height=height,
    )


def _central_derivative(plus: FloatArray, minus: FloatArray, epsilon: float) -> FloatArray:
    return (plus - minus) / (2.0 * epsilon)


def _rotate_unit_vectors(vectors: FloatArray, axis: int, angle: float) -> FloatArray:
    """Rotate vectors by a small right-handed angle about one coordinate axis."""
    c, s = np.cos(angle), np.sin(angle)
    out = vectors.copy()
    if axis == 0:
        out[..., 1] = c * vectors[..., 1] - s * vectors[..., 2]
        out[..., 2] = s * vectors[..., 1] + c * vectors[..., 2]
    elif axis == 1:
        out[..., 0] = c * vectors[..., 0] + s * vectors[..., 2]
        out[..., 2] = -s * vectors[..., 0] + c * vectors[..., 2]
    else:
        out[..., 0] = c * vectors[..., 0] - s * vectors[..., 1]
        out[..., 1] = s * vectors[..., 0] + c * vectors[..., 1]
    return out


@lru_cache(maxsize=8)
def kannala_brandt_basis(cam: Camera) -> LensBasis:
    """Lens-dependent local flow basis from central finite differences of the exact projection.

    This is a local linear basis, not a claim that finite camera motion is exactly linear. The
    experiment evaluates it against finite-motion fields and reports the remaining nonlinearity
    rather than treating solver self-consistency as evidence.
    """
    ys, xs = np.mgrid[0:cam.height, 0:cam.width]
    pixels = np.stack([xs.astype(np.float64), ys.astype(np.float64)], axis=-1)
    rays = unproject(cam, pixels).astype(np.float64)
    epsilon = 1.0e-5
    rotation = np.empty((cam.height, cam.width, 3, 2), dtype=np.float64)
    translation = np.empty((cam.height, cam.width, 3, 2), dtype=np.float64)
    for axis in range(3):
        rp = _rotate_unit_vectors(rays, axis, epsilon)
        rm = _rotate_unit_vectors(rays, axis, -epsilon)
        rotation[:, :, axis, :] = _central_derivative(
            project(cam, rp), project(cam, rm), epsilon
        )
    # Translation derivatives are evaluated at unit camera-frame z. Projection itself is
    # scale-invariant, but translation is not: using the unit ray rather than the unnormalized
    # ray q=(x/z,y/z,1) would scale every derivative by the spatially varying unit-ray z
    # component and would not be the planar inverse-depth basis the contract specifies.
    with np.errstate(divide="ignore", invalid="ignore"):
        unit_z_points = rays / rays[..., 2, None]
    for axis in range(3):
        delta = np.zeros(3, dtype=np.float64)
        delta[axis] = epsilon
        tp = project(cam, unit_z_points + delta)
        tm = project(cam, unit_z_points - delta)
        translation[:, :, axis, :] = _central_derivative(tp, tm, epsilon)
    finite = np.isfinite(rays).all(axis=-1)
    finite &= np.isfinite(rotation).all(axis=(-1, -2))
    finite &= np.isfinite(translation).all(axis=(-1, -2))
    finite &= valid_mask(cam)
    rotation[~finite] = np.nan
    translation[~finite] = np.nan
    with np.errstate(divide="ignore", invalid="ignore"):
        ax = rays[..., 0] / rays[..., 2]
        ay = rays[..., 1] / rays[..., 2]
    algebraic = np.stack([ax, ay, np.ones_like(ax)], axis=-1)
    return LensBasis(
        rotation=rotation, translation=translation, rays=rays, finite=finite,
        algebraic_rays=algebraic,
    )


@lru_cache(maxsize=8)
def pinhole_basis(cam: Camera) -> LensBasis:
    """The pinhole deletion basis at the same pixel grid and intrinsics.

    The signs are fixed by the repository's row-vector camera-motion convention and are not
    arbitrary solver conventions: a global sign would be absorbable into a coefficient, but a
    componentwise sign error changes the deletion model. What matters is that this deletion
    omits the Kannala-Brandt distortion derivatives rather than merely changing solver settings.
    """
    ys, xs = np.mgrid[0:cam.height, 0:cam.width].astype(np.float64)
    x = (xs - cam.cx) / cam.fx
    y = (ys - cam.cy) / cam.fy
    rotation = np.empty((cam.height, cam.width, 3, 2), dtype=np.float64)
    rotation[:, :, 0, 0] = cam.fx * x * y
    rotation[:, :, 0, 1] = cam.fy * (1.0 + y * y)
    rotation[:, :, 1, 0] = -cam.fx * (1.0 + x * x)
    rotation[:, :, 1, 1] = -cam.fy * x * y
    rotation[:, :, 2, 0] = cam.fx * y
    rotation[:, :, 2, 1] = -cam.fy * x

    translation = np.zeros((cam.height, cam.width, 3, 2), dtype=np.float64)
    translation[:, :, 0, 0] = cam.fx
    translation[:, :, 1, 1] = cam.fy
    translation[:, :, 2, 0] = -cam.fx * x
    translation[:, :, 2, 1] = -cam.fy * y

    rays = np.stack([x, y, np.ones_like(x)], axis=-1)
    rays /= np.linalg.norm(rays, axis=-1, keepdims=True)
    finite = np.ones((cam.height, cam.width), dtype=np.bool_)
    algebraic = np.stack([x, y, np.ones_like(x)], axis=-1)
    return LensBasis(
        rotation=rotation, translation=translation, rays=rays, finite=finite,
        algebraic_rays=algebraic,
    )


def basis_for_model(cam: Camera, spec: ParametricModelSpec) -> LensBasis:
    if spec.lens == "pinhole":
        return pinhole_basis(cam)
    return kannala_brandt_basis(cam)


def active_coefficients(spec: ParametricModelSpec) -> BoolArray:
    """Boolean activity over the frozen 12-coefficient ordering."""
    active = np.zeros(len(COEFFICIENT_ORDER), dtype=np.bool_)
    if spec.rotation:
        active[0:3] = True
    if spec.translation == "planar":
        # Rotation plus an unconstrained translation/plane outer product spans the eight-
        # dimensional planar homography Lie algebra. The fixed columns below are one full-rank
        # basis for that span under the corrected unit-z Jacobian; the omitted columns are exact
        # linear redundancies, not a degraded model. Coefficients therefore remain algebraic
        # prediction coefficients and are never interpreted as metric translation or plane normal.
        for slot in (3, 4, 5, 7, 8):
            active[slot] = True
    elif spec.translation == "fronto_parallel":
        # Fronto-parallel inverse depth is proportional to the z ray coordinate only.
        for slot in (5, 8, 11):
            active[slot] = True
    return active


def coefficient_fields_at(basis: LensBasis, mask: Mask) -> FloatArray:
    """Coefficient fields at selected pixels, shape (n, 12, 2), without materialising a frame-sized basis product."""
    if mask.shape != basis.finite.shape:
        raise ValueError("selection mask and basis cover different frames")
    count = int(mask.sum())
    fields = np.zeros((count, len(COEFFICIENT_ORDER), 2), dtype=np.float64)
    fields[:, 0:3, :] = basis.rotation[mask]
    unit_rays = basis.rays[mask]
    # Plane inverse depth is affine in unnormalized ray coordinates (x/z, y/z, 1).
    # Using normalized unit-ray components instead makes the columns nearly dependent because
    # the unit norm is a nonlinear constraint; that numerical artefact is not the planar model.
    with np.errstate(divide="ignore", invalid="ignore"):
        ax = unit_rays[:, 0] / unit_rays[:, 2]
        ay = unit_rays[:, 1] / unit_rays[:, 2]
    algebraic_rays = np.stack([ax, ay, np.ones_like(ax)], axis=1)
    translation = basis.translation[mask]
    for direction in range(3):
        for ray_axis in range(3):
            slot = 3 + direction * 3 + ray_axis
            fields[:, slot, :] = translation[:, direction, :] * algebraic_rays[:, ray_axis, None]
    return fields


def algebraic_ray_grid(basis: LensBasis) -> FloatArray:
    """Unnormalized ray coordinates (x/z, y/z, 1) on the dense grid."""
    return basis.algebraic_rays


def _predict_from_basis(basis: LensBasis, coefficients: FloatArray) -> FloatArray:
    dense = np.zeros(basis.finite.shape + (2,), dtype=np.float64)
    for axis in range(3):
        value = float(coefficients[axis])
        if value != 0.0:
            dense += basis.rotation[:, :, axis, :] * value
    algebraic = algebraic_ray_grid(basis)
    # Group the translation outer product before multiplying by the image-sized derivative:
    # sum_ij C_ij D_i r_j == sum_i D_i (sum_j C_ij r_j). This is exact algebra and halves the
    # dense temporaries without changing the model or coefficient ordering.
    translation_coefficients = coefficients[3:].reshape(3, 3)
    for direction in range(3):
        weight = np.zeros(basis.finite.shape, dtype=np.float64)
        for ray_axis in range(3):
            coefficient = float(translation_coefficients[direction, ray_axis])
            if coefficient != 0.0:
                weight += algebraic[:, :, ray_axis] * coefficient
        if np.any(weight != 0.0):
            dense += basis.translation[:, :, direction, :] * weight[:, :, None]
    dense[~basis.finite] = np.nan
    return dense


def predict_flow(cam: Camera, spec: ParametricModelSpec, coefficients: tuple[float, ...]) -> Flow:
    """Dense predicted ego-motion in pixels per pair under one fitted coefficient vector."""
    if len(coefficients) != len(COEFFICIENT_ORDER):
        raise ValueError("coefficients follow the frozen 12-slot ordering")
    basis = basis_for_model(cam, spec)
    coef = np.asarray(coefficients, dtype=np.float64)
    coef[~active_coefficients(spec)] = 0.0
    return _predict_from_basis(basis, coef).astype(np.float32)


def predict_flow_on_mask(
    cam: Camera,
    spec: ParametricModelSpec,
    coefficients: tuple[float, ...],
    evaluation_mask: Mask,
) -> Flow:
    """Predict only a deterministic evaluation support, returned in a frame-shaped NaN field.

    The experiment's metrics never need ego predictions outside hand and strided background
    supports. Computing just those pixels is exact evaluation, not subsampled fitting.
    Positions outside `evaluation_mask` are NaN absence markers and must not be read as zero.
    """
    if evaluation_mask.shape != (cam.height, cam.width):
        raise ValueError("evaluation mask and camera dimensions differ")
    if len(coefficients) != len(COEFFICIENT_ORDER):
        raise ValueError("coefficients follow the frozen 12-slot ordering")
    basis = basis_for_model(cam, spec)
    fields = coefficient_fields_at(basis, evaluation_mask)
    coef = np.asarray(coefficients, dtype=np.float64)
    coef[~active_coefficients(spec)] = 0.0
    values = np.tensordot(fields, coef, axes=([1], [0]))
    out = np.full((cam.height, cam.width, 2), np.nan, dtype=np.float32)
    out[evaluation_mask] = values.astype(np.float32)
    out[~basis.finite] = np.nan
    return out


def _selected_indices(shape: tuple[int, int], stride: int) -> tuple[FloatArray, BoolArray]:
    if stride <= 0:
        raise ValueError("the deterministic fit stride is positive")
    ys, xs = np.mgrid[0:shape[0]:stride, 0:shape[1]:stride]
    return np.stack([ys.ravel().astype(np.float64), xs.ravel().astype(np.float64)], axis=1), np.ones(
        ys.size, dtype=np.bool_
    )


def fit_parametric_egomotion(
    flow: Flow,
    hand_mask: Mask,
    cam: Camera,
    spec: ParametricModelSpec,
    *,
    stride: int,
    huber_delta_px: float,
    irls_iterations: int,
    minimum_fit_pixels: int,
    maximum_condition_number: float,
) -> ParametricEgoMotionEstimate:
    """Deterministic robust linear fit on background pixels.

    The fit is intentionally ordinary least squares plus fixed-iteration Huber IRLS. There is
    no random sampling, adaptive iteration count, or data-dependent model reordering. Invalid
    lens rays are excluded; converting them to zero is a separate negative-control fixture and
    never silent behaviour here.
    """
    if flow.ndim != 3 or flow.shape[2] != 2 or flow.shape[:2] != hand_mask.shape:
        return ParametricEgoMotionEstimate(
            "invalid_input", "flow is not (h,w,2) or does not match the hand mask",
            spec.model_variant, None, 0, 0, None, None, None
        )
    if cam.height != flow.shape[0] or cam.width != flow.shape[1]:
        return ParametricEgoMotionEstimate(
            "invalid_input", "camera dimensions do not match the flow field",
            spec.model_variant, None, 0, 0, None, None, None
        )
    if huber_delta_px <= 0 or irls_iterations <= 0 or minimum_fit_pixels <= 0:
        return ParametricEgoMotionEstimate(
            "invalid_input", "fitting controls are positive", spec.model_variant,
            None, 0, 0, None, None, None
        )
    try:
        basis = basis_for_model(cam, spec)
    except (ValueError, FloatingPointError) as exc:
        return ParametricEgoMotionEstimate(
            "invalid_input", f"basis construction failed: {exc}", spec.model_variant,
            None, 0, 0, None, None, None
        )

    fit_region = ~hand_mask if not spec.include_hand else np.ones_like(hand_mask, dtype=np.bool_)
    fit_region &= basis.finite
    fit_region &= np.isfinite(flow).all(axis=-1)
    sub = np.zeros_like(fit_region)
    sub[::stride, ::stride] = True
    fit_region &= sub
    n_fit = int(fit_region.sum())
    if n_fit < minimum_fit_pixels:
        return ParametricEgoMotionEstimate(
            "insufficient_background", "fewer finite background fit pixels than the frozen floor",
            spec.model_variant, None, n_fit, 0, None, None, None
        )

    active = active_coefficients(spec)
    fsel = coefficient_fields_at(basis, fit_region)[:, active, :]
    ysel = flow[fit_region].astype(np.float64)
    nrows = fsel.shape[0] * 2
    ncols = int(active.sum())
    design = np.zeros((nrows, ncols), dtype=np.float64)
    response = np.empty(nrows, dtype=np.float64)
    design[0::2, :] = fsel[:, :, 0]
    design[1::2, :] = fsel[:, :, 1]
    response[0::2] = ysel[:, 0]
    response[1::2] = ysel[:, 1]
    if not np.isfinite(design).all() or not np.isfinite(response).all():
        return ParametricEgoMotionEstimate(
            "invalid_input", "non-finite selected flow or basis values", spec.model_variant,
            None, n_fit, 0, None, None, None
        )

    weights = np.ones(nrows, dtype=np.float64)
    coef_active = np.zeros(ncols, dtype=np.float64)
    try:
        normal_unweighted = design.T @ design
        eigvals = np.linalg.eigvalsh(normal_unweighted)
        positive = eigvals[eigvals > 0.0]
        condition = (
            float(math.sqrt(float(eigvals[-1]) / float(positive[0])))
            if positive.size == eigvals.size else float("inf")
        )
    except np.linalg.LinAlgError:
        condition = float("inf")
    if not np.isfinite(condition) or condition > maximum_condition_number:
        return ParametricEgoMotionEstimate(
            "ill_conditioned", "selected basis exceeds the frozen condition-number ceiling",
            spec.model_variant, None, n_fit, 0, None, condition, None
        )

    iterations = irls_iterations if spec.robust else 1
    for _ in range(iterations):
        try:
            weighted_design = design * weights[:, None]
            normal = design.T @ weighted_design
            right = design.T @ (response * weights)
            solved = np.linalg.solve(normal, right)
        except np.linalg.LinAlgError:
            return ParametricEgoMotionEstimate(
                "ill_conditioned", "weighted normal-equation solve failed", spec.model_variant,
                None, n_fit, 0, None, condition, None
            )
        coef_active = np.asarray(solved, dtype=np.float64)
        residual = response - design @ coef_active
        pair_residual = np.hypot(residual[0::2], residual[1::2])
        pair_weights = np.ones_like(pair_residual)
        if spec.robust:
            large = pair_residual > huber_delta_px
            pair_weights[large] = huber_delta_px / pair_residual[large]
        weights[0::2] = pair_weights
        weights[1::2] = pair_weights

    if not np.isfinite(coef_active).all():
        return ParametricEgoMotionEstimate(
            "model_not_finite", "the solver produced a non-finite coefficient", spec.model_variant,
            None, n_fit, 0, float(np.median(weights)), condition, None
        )
    residual = response - design @ coef_active
    pair_residual = np.hypot(residual[0::2], residual[1::2])
    coefficients = np.zeros(len(COEFFICIENT_ORDER), dtype=np.float64)
    coefficients[active] = coef_active
    return ParametricEgoMotionEstimate(
        status="ok",
        status_reason=None,
        model_variant=spec.model_variant,
        coefficients=tuple(float(x) for x in coefficients),
        n_fit_pixels=n_fit,
        n_inliers=int((pair_residual <= huber_delta_px).sum()),
        median_weight=float(np.median(weights)),
        condition_number=condition,
        residual_rms_fit_region_px=float(np.sqrt(np.mean(pair_residual * pair_residual))),
    )


def subtract_field(flow: Flow, ego: Flow) -> Flow:
    """Residual after subtracting a dense or broadcastable ego field, preserving invalid NaNs."""
    if flow.shape != ego.shape:
        raise ValueError("dense subtraction requires equal shapes")
    out = flow.astype(np.float64) - ego.astype(np.float64)
    return out.astype(np.float32)


def rms_in_mask(field: Flow, mask: Mask) -> float | None:
    """Finite RMS vector magnitude in a mask, or explicit absence for an empty support."""
    if field.shape[:2] != mask.shape or field.ndim != 3 or field.shape[2] != 2:
        raise ValueError("field and mask shapes are inconsistent")
    values = field[mask]
    values = values[np.isfinite(values).all(axis=-1)]
    if values.size == 0:
        return None
    return float(np.sqrt((values.astype(np.float64) ** 2).sum(axis=-1).mean()))
