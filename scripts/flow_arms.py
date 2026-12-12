"""Comparator arms for the registered held-out flow-gain measurement.

The model arms are adapters, not vendored implementations. torch, UniMatch/GMFlow and
CoTracker imports are lazy so the offline test suite remains torch-free. `None` is reserved
for comparator no-output/failure/abstention and is never coerced to zero. Harness misuse
outside the registered input contract remains loud in the measurement driver.
"""

from __future__ import annotations

import contextlib
import sys
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any, cast

import numpy as np
import numpy.typing as npt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from comparator_assets import (  # noqa: E402
    COTRACKER_CHECKPOINT_SHA256 as COTRACKER_CHECKPOINT_SHA256,
    COTRACKER_COMMIT as COTRACKER_COMMIT,
    GMFLOW_CHECKPOINT_SHA256 as GMFLOW_CHECKPOINT_SHA256,
    UNIMATCH_COMMIT as UNIMATCH_COMMIT,
    copy_tracked_source_to_measurement_custody,
    sha256_file,
)
from measure_flow_gain_sparse import _constant_field  # noqa: E402

from cyclegraph.signal.gain import scaled_camera  # noqa: E402
from cyclegraph.signal.ports import Flow, HandBox  # noqa: E402
from cyclegraph.signal.synthetic import hand_box_for  # noqa: E402

GMFLOW_PADDING_FACTOR = 16
GMFLOW_NUM_SCALES = 1
GMFLOW_UPSAMPLE_FACTOR = 8
GMFLOW_ATTN_SPLITS = [2]
GMFLOW_CORR_RADIUS = [-1]
GMFLOW_PROP_RADIUS = [-1]
GMFLOW_FEATURE_CHANNELS = 128
GMFLOW_NUM_HEAD = 1
GMFLOW_FFN_DIM_EXPANSION = 4
GMFLOW_NUM_TRANSFORMER_LAYERS = 6
GMFLOW_NUM_REG_REFINE = 1

REGISTERED_COMPARATOR_COMMITS = {
    "unimatch": UNIMATCH_COMMIT,
    "cotracker": COTRACKER_COMMIT,
}


@contextlib.contextmanager
def _source_import_without_bytecode_cache_writes() -> Iterator[None]:
    """Import copied pinned upstream sources without writing unbound bytecode into them.

    The import root is a fresh custody copy of exact tracked source bytes, not the upstream
    checkout. Ignored or untracked payloads in that checkout — including planted bytecode —
    are never copied, and this guard also keeps Python from writing new cache files into the
    private copy. `-B`/`sys.dont_write_bytecode` still cannot prevent reading a planted cache,
    which is why copy isolation rather than bytecode suppression is the execution boundary.
    Post-copy mutation by the host remains the documented hostile-host residual.
    """
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        yield
    finally:
        sys.dont_write_bytecode = previous


def _fresh_upstream_import_root(
        source_root: Path, expected_commit: str, package: str) -> tuple[Path, dict[str, Any]]:
    """Copy exact pinned upstream bytes and prevent preloaded modules from bypassing them."""
    custody_root, custody = copy_tracked_source_to_measurement_custody(
        source_root, expected_commit=expected_commit)
    for module_name in list(sys.modules):
        if module_name == package or module_name.startswith(f"{package}."):
            sys.modules.pop(module_name, None)
    return custody_root, custody


def _as_rgb(frame: npt.NDArray[np.uint8]) -> npt.NDArray[np.uint8]:
    if frame.ndim == 2:
        return np.repeat(frame[:, :, None], 3, axis=2)
    if frame.ndim == 3 and frame.shape[2] == 3:
        return frame
    raise ValueError(f"expected a grey or RGB frame, got shape {frame.shape}")


class GmflowFlow:
    """GMFlow scale1 behind the pair-flow port, CPU-only in the registered measurement.

    The tensor runtime, model factory, checkpoint loader and interpolation function may be
    injected for offline fixtures. When they are absent the adapter imports torch and the
    pinned UniMatch tree lazily. Comparator inference failures return `None` with
    `last_abstention_reason`; model construction is a pre-inference precondition and remains
    loud.
    """

    def __init__(self, checkpoint: Path, unimatch_root: Path, device: str = "cpu", *,
                 torch_mod: Any | None = None, model_factory: Callable[..., Any] | None = None,
                 state_loader: Callable[..., Any] | None = None,
                 interpolate: Callable[..., Any] | None = None) -> None:
        self._checkpoint = checkpoint
        self._root = unimatch_root
        self._device = device
        self._model: Any = None
        self._torch: Any = torch_mod
        self._model_factory = model_factory
        self._state_loader = state_loader
        self._interpolate = interpolate
        self.source_custody: dict[str, Any] | None = None
        self.last_abstention_reason: str | None = None

    def load(self) -> Any:
        """Construct and load the model before inference; failures are precondition failures."""
        if self._model is not None:
            return self._model
        actual, _ = sha256_file(self._checkpoint, symlink_boundary=self._root.parent)
        if actual != GMFLOW_CHECKPOINT_SHA256:
            raise RuntimeError(
                f"GMFlow checkpoint sha256 is {actual}, not {GMFLOW_CHECKPOINT_SHA256}")
        torch = self._torch
        if torch is None:
            import torch as torch_runtime

            torch = torch_runtime
        factory = self._model_factory
        if factory is None:
            custody_root, custody = _fresh_upstream_import_root(
                self._root, UNIMATCH_COMMIT, "unimatch")
            sys.path.insert(0, str(custody_root))
            with _source_import_without_bytecode_cache_writes():
                from unimatch.unimatch import UniMatch  # type: ignore[import-not-found]

            self.source_custody = custody
            factory = UniMatch
        model = factory(feature_channels=GMFLOW_FEATURE_CHANNELS,
                        num_scales=GMFLOW_NUM_SCALES,
                        upsample_factor=GMFLOW_UPSAMPLE_FACTOR, num_head=GMFLOW_NUM_HEAD,
                        ffn_dim_expansion=GMFLOW_FFN_DIM_EXPANSION,
                        num_transformer_layers=GMFLOW_NUM_TRANSFORMER_LAYERS,
                        reg_refine=False, task="flow")
        loader = self._state_loader
        if loader is None:
            loader = torch.load
        state = loader(self._checkpoint, map_location=self._device)
        model.load_state_dict(state["model"] if isinstance(state, dict) and "model" in state else state)
        self._model = model.to(self._device).eval()
        self._torch = torch
        return self._model

    def _interpolation(self) -> Callable[..., Any]:
        if self._interpolate is not None:
            return self._interpolate
        torch = self._torch
        functional = getattr(getattr(torch, "nn", None), "functional", None)
        interpolate = getattr(functional, "interpolate", None)
        if interpolate is not None:
            return cast(Callable[..., Any], interpolate)
        import torch.nn.functional as F

        return cast(Callable[..., Any], F.interpolate)

    def flow(self, first: npt.NDArray[np.uint8],
             second: npt.NDArray[np.uint8]) -> Flow | None:
        self.last_abstention_reason = None
        if first.shape != second.shape or first.size == 0:
            self.last_abstention_reason = "mismatched_or_empty_input_shape"
            return None
        model = self.load()
        torch = self._torch
        interpolate = self._interpolation()

        try:
            # UniMatch's own inference geometry: resize to the nearest stride multiple, then
            # resize back and rescale flow components. This is deliberately not replicate padding.
            # Input intensities remain the unnormalized float32 conversion of uint8, as registered.
            left = torch.from_numpy(_as_rgb(first)).permute(2, 0, 1).float()[None].to(self._device)
            right = torch.from_numpy(_as_rgb(second)).permute(2, 0, 1).float()[None].to(self._device)
            original = left.shape[-2:]
            nearest = [int(np.ceil(original[0] / GMFLOW_PADDING_FACTOR)) * GMFLOW_PADDING_FACTOR,
                       int(np.ceil(original[1] / GMFLOW_PADDING_FACTOR)) * GMFLOW_PADDING_FACTOR]
            if list(original) != nearest:
                left = interpolate(left, size=nearest, mode="bilinear", align_corners=True)
                right = interpolate(right, size=nearest, mode="bilinear", align_corners=True)
            with torch.no_grad():
                result = model(left, right, attn_type="swin",
                               attn_splits_list=GMFLOW_ATTN_SPLITS,
                               corr_radius_list=GMFLOW_CORR_RADIUS,
                               prop_radius_list=GMFLOW_PROP_RADIUS,
                               num_reg_refine=GMFLOW_NUM_REG_REFINE, task="flow")
            prediction = result["flow_preds"][-1]
            if list(original) != nearest:
                prediction = interpolate(prediction, size=original, mode="bilinear",
                                         align_corners=True)
                prediction[:, 0] *= original[-1] / nearest[-1]
                prediction[:, 1] *= original[-2] / nearest[-2]
            field = prediction[0].permute(1, 2, 0).detach().cpu().numpy().astype(np.float32)
        except Exception as error:
            self.last_abstention_reason = f"runtime_failure:{type(error).__name__}"
            return None
        expected = (*first.shape[:2], 2)
        if field.shape != expected:
            self.last_abstention_reason = (
                f"malformed_output_shape:{field.shape}!={expected}")
            return None
        if not np.isfinite(field).all():
            self.last_abstention_reason = "nonfinite_output"
            return None
        out: Flow = field
        return out


COTRACKER_MIN_VISIBLE_POINTS = 5


def hand_box_grid(shape: tuple[int, ...], box: HandBox, grid_size: int) -> npt.NDArray[np.float32]:
    """A `grid_size` by `grid_size` lattice inside `box`, as CoTracker query rows.

    Query rows are `(t, x, y)` with `t=0`. The lattice is centred in its cells rather than
    placed on the box edge, so every query is strictly inside the registered hand region.
    """
    if len(shape) < 2 or shape[0] <= 0 or shape[1] <= 0:
        raise ValueError(f"frame shape has no image extent: {shape}")
    if grid_size <= 0:
        raise ValueError("grid_size is positive")
    height, width = shape[:2]
    if (box.x < 0 or box.y < 0 or box.x + box.width > width
            or box.y + box.height > height):
        raise ValueError("the hand box is not inside the frame")
    steps = (np.arange(grid_size, dtype=np.float32) + np.float32(0.5)) / np.float32(grid_size)
    xs = box.x + steps * box.width
    ys = box.y + steps * box.height
    xx, yy = np.meshgrid(xs, ys)
    count = grid_size * grid_size
    queries = np.zeros((count, 3), dtype=np.float32)
    queries[:, 1] = xx.reshape(-1)
    queries[:, 2] = yy.reshape(-1)
    return queries


class CoTrackerPair:
    """CoTracker3 offline point tracks inside the hand box, reduced to one median vector.

    CoTracker is sequence-native. The registered pair arm uses the shortest possible sequence
    (two frames), explicit queries forming a regular grid inside the synthetic hand box, and
    the median displacement of grid points visible in both frames. Visibility is accepted only
    as an exact plain numpy array with exact Boolean dtype/form; probabilistic, integer,
    object, subclassed or otherwise wrong-typed visibility is never nonzero-cast into
    visibility. Fewer than five such points, malformed
    external outputs, non-finite reductions and inference runtime failures are counted
    comparator failures (`None`), never zero or filled fields.
    """

    def __init__(self, model: Any, torch_mod: Any, device: str = "cpu", grid_size: int = 20,
                 hand_box: HandBox | None = None) -> None:
        if grid_size <= 0:
            raise ValueError("grid_size is positive")
        self._model = model
        self._torch = torch_mod
        self._device = device
        self.grid_size = grid_size
        self._hand_box = hand_box
        self.last_queries: npt.NDArray[np.float32] | None = None
        self.last_tracks: npt.NDArray[np.float64] | None = None
        self.last_visibility: npt.NDArray[np.bool_] | None = None
        self.last_visible_count = 0
        self.source_custody: dict[str, Any] | None = None
        self.last_abstention_reason: str | None = None

    @classmethod
    def local(cls, cotracker_root: Path, checkpoint: Path, device: str = "cpu",
              grid_size: int = 20, torch_mod: Any | None = None,
              predictor_factory: Any | None = None) -> "CoTrackerPair":
        """Load the pinned local source tree and hash-verified local checkpoint.

        This deliberately avoids torch.hub's mutable URL download path. The HF revision is
        registered in the artifact manifest and the bytes are hash-checked before construction.
        """
        actual, _ = sha256_file(checkpoint, symlink_boundary=cotracker_root.parent)
        if actual != COTRACKER_CHECKPOINT_SHA256:
            raise RuntimeError(
                f"CoTracker checkpoint sha256 is {actual}, not {COTRACKER_CHECKPOINT_SHA256}")
        if torch_mod is None:
            import torch

            torch_mod = torch
        custody: dict[str, Any] | None = None
        if predictor_factory is None:
            custody_root, custody = _fresh_upstream_import_root(
                cotracker_root, COTRACKER_COMMIT, "cotracker")
            sys.path.insert(0, str(custody_root))
            with _source_import_without_bytecode_cache_writes():
                from cotracker.predictor import CoTrackerPredictor  # type: ignore[import-not-found]

            predictor_factory = CoTrackerPredictor
        model = predictor_factory(checkpoint=str(checkpoint), offline=True,
                                  v2=False, window_len=60)
        pair = cls(model.to(device).eval(), torch_mod, device=device, grid_size=grid_size)
        pair.source_custody = custody
        return pair

    def _box_for(self, shape: tuple[int, ...]) -> HandBox:
        if self._hand_box is not None:
            return self._hand_box
        if len(shape) < 2:
            raise ValueError(f"frame shape has no image extent: {shape}")
        camera = scaled_camera(int(shape[1]))
        if (camera.height, camera.width) != (int(shape[0]), int(shape[1])):
            raise ValueError(
                "no explicit hand box was supplied and the frame is not the corpus aspect")
        return hand_box_for(camera)

    def flow(self, first: npt.NDArray[np.uint8],
             second: npt.NDArray[np.uint8]) -> Flow | None:
        self.last_queries = None
        self.last_tracks = None
        self.last_visibility = None
        self.last_visible_count = 0
        self.last_abstention_reason = None
        if first.shape != second.shape or first.size == 0:
            self.last_abstention_reason = "mismatched_or_empty_input_shape"
            return None
        torch = self._torch
        queries_np = hand_box_grid(first.shape, self._box_for(first.shape), self.grid_size)
        try:
            frames = np.stack([_as_rgb(first), _as_rgb(second)])
            video = torch.from_numpy(frames).permute(0, 3, 1, 2).float()[None].to(self._device)
            queries = torch.from_numpy(queries_np)[None].to(self._device)
            with torch.no_grad():
                tracks, visibility = self._model(video, queries=queries)
            xy = tracks[0].detach().cpu().numpy()  # [T, N, 2]
            visible_raw = visibility[0].detach().cpu().numpy()  # [T, N]
        except Exception as error:
            self.last_abstention_reason = f"runtime_failure:{type(error).__name__}"
            return None
        expected_tracks = (2, int(queries_np.shape[0]), 2)
        expected_visibility = (2, int(queries_np.shape[0]))
        if type(xy) is not np.ndarray:
            self.last_abstention_reason = f"invalid_tracks_type:{type(xy).__name__}"
            return None
        if xy.ndim != 3 or xy.shape != expected_tracks:
            self.last_abstention_reason = (
                f"malformed_tracks_shape:{xy.shape}!={expected_tracks}")
            return None
        if not np.issubdtype(xy.dtype, np.floating):
            self.last_abstention_reason = f"invalid_tracks_dtype:{xy.dtype}"
            return None
        if type(visible_raw) is not np.ndarray:
            self.last_abstention_reason = (
                f"invalid_visibility_type:{type(visible_raw).__name__}")
            return None
        if visible_raw.shape != expected_visibility:
            self.last_abstention_reason = (
                f"malformed_visibility_shape:{visible_raw.shape}!={expected_visibility}")
            return None
        if visible_raw.dtype != np.dtype(np.bool_):
            self.last_abstention_reason = f"invalid_visibility_dtype:{visible_raw.dtype}"
            return None
        visible = visible_raw.copy()
        both_visible = visible[0] & visible[1]
        finite = np.isfinite(xy[0]).all(axis=1) & np.isfinite(xy[1]).all(axis=1)
        usable = both_visible & finite
        self.last_queries = queries_np.copy()
        # Numeric dtype conversion happens only after exact plain-array admission. It is an
        # explicit NumPy copy/view operation, never abstraction stripping of a subclass.
        self.last_tracks = xy.astype(np.float64, copy=True)
        self.last_visibility = visible.copy()
        self.last_visible_count = int(usable.sum())
        if self.last_visible_count < COTRACKER_MIN_VISIBLE_POINTS:
            self.last_abstention_reason = "fewer_than_five_visible_finite_points"
            return None
        with np.errstate(over="ignore", invalid="ignore"):
            delta = xy[1, usable] - xy[0, usable]
            field = _constant_field(np.median(delta, axis=0), first.shape)
        if not np.isfinite(field).all():
            self.last_abstention_reason = "nonfinite_reduced_field"
            return None
        out: Flow = field
        return out


class ZeroMotion:
    """Trivial floor: every pixel is assigned exactly zero motion."""

    def flow(self, first: npt.NDArray[np.uint8],
             second: npt.NDArray[np.uint8]) -> Flow | None:
        if first.shape != second.shape or first.ndim != 2 or first.size == 0:
            return None
        out: Flow = np.zeros((*first.shape, 2), dtype=np.float32)
        return out


class BackgroundLock:
    """Trivial floor: one constant vector everywhere, supplied by the measurement harness.

    In the registered synthetic the vector is the background plane's analytic displacement for
    that translation. It is a floor on the failure mechanism, not a claim that a real estimator
    can know the vector without measuring it.
    """

    def __init__(self, vector: tuple[float, float]) -> None:
        self.vector = vector

    def flow(self, first: npt.NDArray[np.uint8],
             second: npt.NDArray[np.uint8]) -> Flow | None:
        if first.shape != second.shape or first.ndim != 2 or first.size == 0:
            return None
        vector = np.asarray(self.vector, dtype=np.float32)
        if vector.shape != (2,) or not np.isfinite(vector).all():
            return None
        return _constant_field(vector, first.shape)


class OracleFields:
    """Oracle floor: exact fields supplied in measurement order by the harness.

    The oracle may consume each field once. Shape mismatches, exhaustion, or non-finite truth
    at a scored pixel return `None`; they are harness defects and are never converted into
    zeros. When the measurement supplies parallel scored masks, truth outside those masks may
    carry the renderer's deliberate invalid-ray NaNs: scoring never reads those pixels. The
    exact in-mask field is otherwise unaltered rather than repaired.
    """

    def __init__(self, fields: Iterable[Flow],
                 scored_masks: Iterable[npt.NDArray[np.bool_]] | None = None) -> None:
        self._fields = iter(fields)
        self._scored_masks = None if scored_masks is None else iter(scored_masks)

    def flow(self, first: npt.NDArray[np.uint8],
             second: npt.NDArray[np.uint8]) -> Flow | None:
        if first.shape != second.shape or first.ndim != 2 or first.size == 0:
            return None
        try:
            field = next(self._fields)
        except StopIteration:
            return None
        if field.shape != (*first.shape, 2):
            return None
        if self._scored_masks is None:
            if not np.isfinite(field).all():
                return None
        else:
            try:
                mask = next(self._scored_masks)
            except StopIteration:
                return None
            if mask.shape != first.shape or not np.isfinite(field[mask]).all():
                return None
        return field.astype(np.float32, copy=True)
