"""Held-out comparator measurement harness.

The measurement is freeze-gated, not impossible: before the exact annotated tag object at
`refs/tags/heldout-seeds-v1` targets an ancestor of HEAD the script refuses with exit 2. After
that precondition and the seed-disjointness precondition pass, missing external assets,
missing renderer support, model-load failures or arithmetic failures are ordinary loud
failures; there is no intentional post-freeze refusal. The offline tests inject renderers and
estimators, so no held-out seed is rendered here and no external asset is fetched by the test
suite.
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Protocol

import numpy as np
import numpy.typing as npt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from artifact_io import atomic_write_text  # noqa: E402
from flow_arms import (  # noqa: E402
    BackgroundLock,
    CoTrackerPair,
    GmflowFlow,
    OracleFields,
    ZeroMotion,
)
from measure_flow_gain_sparse import KLT_ARMS, make_klt  # noqa: E402

from cyclegraph.estimation.bootstrap import BOOTSTRAP_B, BOOTSTRAP_SEED, CI_LEVEL  # noqa: E402
from cyclegraph.signal.flow_farneback import FarnebackFlow  # noqa: E402
from cyclegraph.signal.gain import (  # noqa: E402
    TRANSLATIONS_M,
    curve_from_rows,
    scaled_camera,
)
from cyclegraph.signal.ports import Flow, box_mask  # noqa: E402
from cyclegraph.signal.speed import HAND_BREADTH_MM  # noqa: E402
from cyclegraph.signal.synthetic import (  # noqa: E402
    BACKGROUND_DISTANCE_M,
    HAND_DISTANCE_M,
    Scene,
    analytic_flow,
    hand_box_for,
    pink_texture,
    project,
    render_pair,
    texture,
    unproject,
    valid_mask,
)

HELDOUT_TAG = "heldout-seeds-v1"
HELDOUT_TAG_REF = f"refs/tags/{HELDOUT_TAG}"
HELDOUT_SEEDS = tuple(range(1000, 1020))
OUT = ROOT / "results" / "flow_gain_prior_methods.json"
WIDTH = 960
PAIR_INTERVAL_S = 1.0 / 30.0
FLOOR_RATIO = HAND_DISTANCE_M / BACKGROUND_DISTANCE_M
RENDERERS = ("v1", "v2")


class Estimator(Protocol):
    def flow(self, first: npt.NDArray[np.uint8],
             second: npt.NDArray[np.uint8]) -> Flow | None: ...


EstimatorLike = Estimator | Callable[
    [npt.NDArray[np.uint8], npt.NDArray[np.uint8]], Flow | None]


@dataclass(frozen=True, slots=True)
class RenderedCase:
    """One rendered pair plus the exact hand and background fields the harness scores against."""

    renderer: str
    seed: int
    translation_m: float
    first: npt.NDArray[np.uint8]
    second: npt.NDArray[np.uint8]
    truth: Flow
    background_truth: Flow
    mask: npt.NDArray[np.bool_]


RendererFn = Callable[[str, int, float], RenderedCase]


def _object_name(value: Any) -> bool:
    """True for a lowercase hex Git object name in either supported object format."""
    return (isinstance(value, str) and len(value) in (40, 64)
            and all(character in "0123456789abcdef" for character in value))


def heldout_freeze_tag(root: Path = ROOT) -> dict[str, str] | None:
    """The exact annotated freeze tag object, or None when any gate fails.

    The ref must be exactly `refs/tags/heldout-seeds-v1`; a branch or any other
    ref merely carrying that name is not evidence. The ref must name an annotated
    tag object, that object's direct target must be a commit, and the commit must
    be ancestral to HEAD. The returned object name is recorded in the outcome so
    the measured freeze object can be audited byte-for-byte after the run.
    """
    tag = subprocess.run(["git", "rev-parse", "--verify", "--quiet",
                          f"{HELDOUT_TAG_REF}^{{tag}}"],
                         cwd=root, capture_output=True, check=False, text=True)
    object_sha = tag.stdout.strip()
    if tag.returncode != 0 or not _object_name(object_sha):
        return None
    raw = subprocess.run(["git", "cat-file", "-p", object_sha],
                         cwd=root, capture_output=True, check=False, text=True)
    if raw.returncode != 0:
        return None
    headers: dict[str, str] = {}
    for line in raw.stdout.splitlines():
        if not line:
            break
        key, separator, value = line.partition(" ")
        if separator:
            headers[key] = value
    target = headers.get("object", "")
    if headers.get("type") != "commit" or not _object_name(target):
        return None
    commit = subprocess.run(["git", "cat-file", "-e", f"{target}^{{commit}}"],
                            cwd=root, capture_output=True, check=False)
    if commit.returncode != 0:
        return None
    ancestor = subprocess.run(["git", "merge-base", "--is-ancestor", target, "HEAD"],
                              cwd=root, capture_output=True, check=False)
    if ancestor.returncode != 0:
        return None
    return {"ref": HELDOUT_TAG_REF, "object_sha": object_sha, "target_commit": target}


def heldout_freeze_is_ancestor(root: Path = ROOT) -> bool:
    """True only for the exact ancestral annotated-tag freeze object."""
    return heldout_freeze_tag(root) is not None


def _walk_seeds(value: Any) -> Iterable[int]:
    if isinstance(value, dict):
        for key, child in value.items():
            if key == "seeds" and isinstance(child, list):
                for item in child:
                    if isinstance(item, int):
                        yield item
            else:
                yield from _walk_seeds(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_seeds(child)


def committed_seed_values(root: Path = ROOT) -> set[int]:
    """Every integer in any `seeds` list in tracked result JSONs, for the disjointness gate."""
    seeds: set[int] = set()
    results = root / "results"
    if not results.exists():
        return seeds
    for path in results.glob("*.json"):
        try:
            payload = json.loads(path.read_text())
        except json.JSONDecodeError:
            continue
        seeds.update(_walk_seeds(payload))
    return seeds


def paired_bootstrap_difference(
        left: npt.NDArray[np.float64], right: npt.NDArray[np.float64], *,
        B: int = BOOTSTRAP_B, seed: int = BOOTSTRAP_SEED,
        ci_level: float = CI_LEVEL) -> dict[str, Any]:
    """Percentile interval for `mean(left) - mean(right)` over paired seed indices.

    One index vector is drawn per replicate and applied to both arms. Resampling the arms
    independently would erase the pairing and widen the interval for a reason that has nothing
    to do with estimator performance.
    """
    a = np.asarray(left, dtype=np.float64)
    b = np.asarray(right, dtype=np.float64)
    if a.shape != b.shape or a.ndim != 1 or a.size < 2:
        raise ValueError("paired bootstrap needs matching one-dimensional arrays of at least two")
    if not (np.isfinite(a).all() and np.isfinite(b).all()):
        raise ValueError("paired bootstrap inputs are finite; abstentions are excluded before pairing")
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, a.size, size=(B, a.size))
    differences = a[indices].mean(axis=1) - b[indices].mean(axis=1)
    lo, hi = np.percentile(differences, [100 * (1 - ci_level) / 2,
                                         100 * (1 + ci_level) / 2])
    return {"n": int(a.size), "mean_difference": round(float(a.mean() - b.mean()), 4),
            "ci": [round(float(lo), 4), round(float(hi), 4)],
            "B": B, "seed": seed, "ci_level": ci_level}


def _bilinear_sample(image: npt.NDArray[np.float64], xs: npt.NDArray[np.float64],
                     ys: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    """Bilinearly sample `image`, clamping at the border like the v1 warp does."""
    height, width = image.shape
    xs = np.where(np.isfinite(xs), xs, 0.0)
    ys = np.where(np.isfinite(ys), ys, 0.0)
    x0 = np.floor(xs).astype(np.int64)
    y0 = np.floor(ys).astype(np.int64)
    fx, fy = xs - x0, ys - y0
    x0c, x1c = np.clip(x0, 0, width - 1), np.clip(x0 + 1, 0, width - 1)
    y0c, y1c = np.clip(y0, 0, height - 1), np.clip(y0 + 1, 0, height - 1)
    top = image[y0c, x0c] * (1.0 - fx) + image[y0c, x1c] * fx
    bottom = image[y1c, x0c] * (1.0 - fx) + image[y1c, x1c] * fx
    return top * (1.0 - fy) + bottom * fy


def render_v2_occlusion_pair(scene: Scene, *, translation_m: float,
                             seed: int) -> tuple[npt.NDArray[np.uint8], npt.NDArray[np.uint8]]:
    """Ray-cast the two-plane scene at the first and translated camera positions.

    Unlike v1's first-order backward warp, the hand is an opaque physical rectangle at the
    hand-plane distance. Camera translation moves its projection across the background, so the
    second frame contains real occlusion and disocclusion rather than a depth-blended warp. The
    foreground and background are different texture families. Rolling-shutter scanline delay,
    articulated hand shape and illumination shift remain outside this renderer.
    """
    camera = scene.camera
    height, width = camera.height, camera.width
    background_image = texture(height, width, seed=seed).astype(np.float64)
    foreground_image = pink_texture(height, width, seed=seed).astype(np.float64)
    ys, xs = np.mgrid[0:height, 0:width].astype(np.float64)
    pixels = np.stack([xs, ys], axis=-1)
    directions = unproject(camera, pixels)
    valid = valid_mask(camera) & np.isfinite(directions).all(axis=-1) \
        & (directions[:, :, 2] > 1e-12)
    half_hand_m = (HAND_BREADTH_MM / 1000.0) / 2.0

    def render_at(camera_x_m: float) -> npt.NDArray[np.uint8]:
        dir_z = directions[:, :, 2]
        hand_scale = scene.hand_distance_m / dir_z
        hand_x = camera_x_m + directions[:, :, 0] * hand_scale
        hand_y = directions[:, :, 1] * hand_scale
        on_hand = (valid & (np.abs(hand_x) <= half_hand_m)
                   & (np.abs(hand_y) <= half_hand_m))
        plane_z = np.where(on_hand, scene.hand_distance_m, scene.background_distance_m)
        scale = plane_z / dir_z
        points = np.stack([camera_x_m + directions[:, :, 0] * scale,
                           directions[:, :, 1] * scale,
                           plane_z], axis=-1)
        if camera_x_m == 0.0:
            sampled_background = background_image
            sampled_foreground = foreground_image
        else:
            reference_pixels = project(camera, points)
            sampled_background = _bilinear_sample(background_image, reference_pixels[:, :, 0],
                                                  reference_pixels[:, :, 1])
            sampled_foreground = _bilinear_sample(foreground_image, reference_pixels[:, :, 0],
                                                  reference_pixels[:, :, 1])
        image = np.where(on_hand, sampled_foreground, sampled_background)
        image = np.where(valid, image, 0.0)
        return image.round().astype(np.uint8)

    return render_at(0.0), render_at(translation_m)


def render_registered_case(renderer: str, seed: int, translation_m: float) -> RenderedCase:
    """Render one registered synthetic case without running any estimator.

    `v1` is the published two-plane backward-warped renderer. `v2` is the ray-cast
    occlusion-aware two-layer renderer in this harness, with distinct foreground and
    background texture families and no rolling-shutter or illumination model.
    """
    camera = scaled_camera(WIDTH)
    box = hand_box_for(camera)
    scene = Scene(camera=camera, hand_box=box,
                  hand_distance_m=HAND_DISTANCE_M, background_distance_m=BACKGROUND_DISTANCE_M)
    background_scene = Scene(camera=camera, hand_box=box,
                             hand_distance_m=BACKGROUND_DISTANCE_M,
                             background_distance_m=BACKGROUND_DISTANCE_M)
    translation = (translation_m, 0.0, 0.0)
    truth = analytic_flow(scene, translation_m=translation)
    background_truth = analytic_flow(background_scene, translation_m=translation)
    if renderer == "v1":
        first, second = render_pair(scene, translation_m=translation, seed=seed)
    elif renderer == "v2":
        first, second = render_v2_occlusion_pair(scene, translation_m=translation_m, seed=seed)
    else:
        raise ValueError(f"unknown renderer {renderer}")
    mask = box_mask((camera.height, camera.width), [box])
    return RenderedCase(renderer=renderer, seed=seed, translation_m=translation_m,
                        first=first, second=second, truth=truth,
                        background_truth=background_truth, mask=mask)


def load_registered_estimators(device: str = "cpu") -> dict[str, EstimatorLike]:
    """Construct the registered arms. External/model imports happen only after the freeze gate."""
    unimatch_root = ROOT / "third_party" / "unimatch"
    gmflow_checkpoint = ROOT / "third_party" / "checkpoints" / "gmflow-scale1-things-e9887eda.pth"
    if not unimatch_root.is_dir():
        raise FileNotFoundError(f"UniMatch is not fetched at {unimatch_root}")
    if not gmflow_checkpoint.is_file():
        raise FileNotFoundError(f"GMFlow checkpoint is not fetched at {gmflow_checkpoint}")

    from measure_flow_gain_v2 import _load_raft

    estimators: dict[str, EstimatorLike] = {
        "farneback": FarnebackFlow(),
        "raft-small": _load_raft("small", device),
        "gmflow": GmflowFlow(gmflow_checkpoint, unimatch_root, device=device),
        "cotracker3": CoTrackerPair.torch_hub(device=device),
    }
    klt_factories: dict[str, EstimatorLike] = {
        "klt_w21_l4": make_klt(21, 4, False),
        "klt_w21_l4_fb": make_klt(21, 4, True),
        "klt_w41_l5": make_klt(41, 5, False),
        "klt_w41_l5_fb": make_klt(41, 5, True),
    }
    if tuple(klt_factories) != KLT_ARMS:
        raise ValueError("the registered sparse-arm tuple no longer matches its factories")
    estimators.update(klt_factories)
    return estimators


def _call(estimator: EstimatorLike, first: npt.NDArray[np.uint8],
          second: npt.NDArray[np.uint8]) -> Flow | None:
    if hasattr(estimator, "flow"):
        return estimator.flow(first, second)
    return estimator(first, second)


def _median_vector(field: Flow, mask: npt.NDArray[np.bool_]) -> npt.NDArray[np.float64]:
    values = field[mask]
    return np.median(values.astype(np.float64), axis=0)


def _half_crossing_px(displacements: list[float], gains: list[float | None]) -> float | None:
    pairs = list(zip(displacements, gains, strict=True))
    for (d0, g0), (d1, g1) in zip(pairs, pairs[1:]):
        if g0 is None or g1 is None:
            continue
        if g0 >= 0.5 > g1:
            return round(d0 + (g0 - 0.5) * (d1 - d0) / (g0 - g1), 3)
    return None


def _track_endpoint_error(estimator: EstimatorLike, truth: Flow) -> float | None:
    """CoTracker's visible-track endpoint error when the adapter exposes its last tracks."""
    if not isinstance(estimator, CoTrackerPair):
        return None
    queries = estimator.last_queries
    tracks = estimator.last_tracks
    visible = estimator.last_visibility
    if queries is None or tracks is None or visible is None or tracks.shape[0] < 2:
        return None
    usable = visible[0] & visible[1]
    usable &= np.isfinite(tracks[0]).all(axis=1) & np.isfinite(tracks[1]).all(axis=1)
    if int(usable.sum()) == 0:
        return None
    starts = tracks[0, usable]
    ends = tracks[1, usable]
    height, width = truth.shape[:2]
    xs = np.clip(np.rint(starts[:, 0]).astype(int), 0, width - 1)
    ys = np.clip(np.rint(starts[:, 1]).astype(int), 0, height - 1)
    expected = truth[ys, xs].astype(np.float64)
    finite = np.isfinite(expected).all(axis=1)
    if not finite.any():
        return None
    error = np.linalg.norm((ends - starts)[finite] - expected[finite], axis=1)
    return round(float(np.median(error)), 4)


def evaluate_estimator(estimator: EstimatorLike, case: RenderedCase) -> dict[str, Any]:
    """Evaluate one arm on one case. `None` stays an abstention, never a zero."""
    field = _call(estimator, case.first, case.second)
    true_values = case.truth[case.mask]
    true_px = float(np.median(np.linalg.norm(true_values, axis=-1)))
    row: dict[str, Any] = {
        "translation_m_per_pair": case.translation_m,
        "hand_displacement_px": round(true_px, 3),
        "flow_returned_none": field is None,
    }
    if field is None:
        row.update(recovered_px=None, gain=None, endpoint_error_px=None)
    else:
        if field.shape != (*case.first.shape, 2):
            raise ValueError(f"estimator returned shape {field.shape} for {case.first.shape}")
        estimated = field[case.mask]
        got_px = float(np.median(np.linalg.norm(estimated, axis=-1)))
        endpoint = np.linalg.norm(estimated.astype(np.float64) - true_values.astype(np.float64),
                                  axis=-1)
        row.update(recovered_px=round(got_px, 3), gain=round(got_px / true_px, 4),
                   endpoint_error_px=round(float(np.mean(endpoint)), 4))
    track_error = _track_endpoint_error(estimator, case.truth)
    if track_error is not None:
        row["track_endpoint_error_px"] = track_error
    return row


def _case_estimators(estimators: Mapping[str, EstimatorLike],
                     case: RenderedCase) -> dict[str, EstimatorLike]:
    """Registered estimator arms plus the two truth-dependent floors for exactly this case."""
    arms = dict(estimators)
    arms["zero_motion"] = ZeroMotion()
    background = _median_vector(case.background_truth, case.mask)
    arms["background_lock"] = BackgroundLock((float(background[0]), float(background[1])))
    arms["oracle"] = OracleFields([case.truth])
    return arms


def _spread(values: list[float]) -> dict[str, float]:
    return {"mean": round(statistics.fmean(values), 4),
            "sd": round(statistics.stdev(values), 4) if len(values) > 1 else 0.0,
            "min": round(min(values), 4), "max": round(max(values), 4)}


def _seed_summary(seed: int, rows: list[dict[str, Any]]) -> dict[str, Any]:
    curve = curve_from_rows(rows, FLOOR_RATIO)
    gains = [row["gain"] for row in rows]
    displacements = [float(row["hand_displacement_px"]) for row in rows]
    return {"seed": seed, "rows": rows, "gains": gains,
            "knee_px": curve.knee_px, "collapse_px": curve.collapse_px,
            "half_crossing_px": _half_crossing_px(displacements, gains),
            "floor_gain": None if curve.floor_gain is None else round(curve.floor_gain, 4),
            "n_abstained": sum(bool(row["flow_returned_none"]) for row in rows)}


def _summarise_arm(per_seed: list[dict[str, Any]]) -> dict[str, Any]:
    columns = []
    for index, row in enumerate(per_seed[0]["rows"]):
        gains = [float(seed["gains"][index]) for seed in per_seed
                 if seed["gains"][index] is not None]
        abstained = len(per_seed) - len(gains)
        column: dict[str, Any] = {
            "translation_m": row["translation_m_per_pair"],
            "hand_displacement_px": row["hand_displacement_px"],
            "n_valid": len(gains), "n_abstained": abstained,
        }
        if gains:
            column.update(_spread(gains))
        columns.append(column)
    summary: dict[str, Any] = {"by_displacement": columns, "per_seed": per_seed}
    for key in ("knee_px", "collapse_px", "half_crossing_px", "floor_gain"):
        values = [float(seed[key]) for seed in per_seed if seed[key] is not None]
        summary[key] = {"n": len(values), **(_spread(values) if values else {})}
    return summary


def _finite_pair(left_values: list[float | None],
                 right_values: list[float | None]) -> tuple[np.ndarray, np.ndarray, int]:
    left: list[float] = []
    right: list[float] = []
    excluded = 0
    for a, b in zip(left_values, right_values, strict=True):
        if a is None or b is None:
            excluded += 1
            continue
        left.append(float(a))
        right.append(float(b))
    return (np.asarray(left, dtype=np.float64), np.asarray(right, dtype=np.float64), excluded)


def _metric(payload: Mapping[str, Any], key: str) -> list[float | None]:
    return [seed[key] for seed in payload["per_seed"]]


def _best_sparse_half_crossings(arm_payloads: Mapping[str, Mapping[str, Any]]) -> list[float | None]:
    if not KLT_ARMS:
        return []
    count = len(arm_payloads[KLT_ARMS[0]]["per_seed"])
    best: list[float | None] = []
    for index in range(count):
        values = [float(arm_payloads[name]["per_seed"][index]["half_crossing_px"])
                  for name in KLT_ARMS
                  if arm_payloads[name]["per_seed"][index]["half_crossing_px"] is not None]
        best.append(max(values) if values else None)
    return best


def _comparison(arm_payloads: Mapping[str, Mapping[str, Any]], left_name: str, key: str,
                right_name: str | None = None,
                right_values: list[float | None] | None = None) -> dict[str, Any]:
    left_values = _metric(arm_payloads[left_name], key)
    if right_values is None:
        if right_name is None:
            raise ValueError("a comparison needs a right arm or explicit right values")
        right_values = _metric(arm_payloads[right_name], key)
    left, right, excluded = _finite_pair(left_values, right_values)
    out: dict[str, Any] = {"n_excluded_pairwise": excluded}
    if left.size >= 2:
        out.update(paired_bootstrap_difference(left, right))
    return out


def run_measurement(estimators: Mapping[str, EstimatorLike], *,
                    render_case: RendererFn = render_registered_case,
                    seeds: tuple[int, ...] = HELDOUT_SEEDS,
                    translations: tuple[float, ...] = TRANSLATIONS_M,
                    renderers: tuple[str, ...] = RENDERERS) -> dict[str, Any]:
    """Run the registered paired measurement with the estimators and renderer injected.

    Rendering happens once per renderer/seed/translation and every arm sees the same pair.
    That shared rendering is what makes the seed pairing real rather than a comparison of two
    independently sampled textures.
    """
    by_renderer_arm: dict[str, dict[str, dict[str, Any]]] = {}
    arm_names = list(estimators) + ["zero_motion", "background_lock", "oracle"]
    for renderer in renderers:
        arm_seed_rows: dict[str, list[dict[str, Any]]] = {name: [] for name in arm_names}
        for seed in seeds:
            rows_by_arm: dict[str, list[dict[str, Any]]] = {name: [] for name in arm_names}
            for translation in translations:
                case = render_case(renderer, seed, translation)
                for name, estimator in _case_estimators(estimators, case).items():
                    rows_by_arm[name].append(evaluate_estimator(estimator, case))
            for name, rows in rows_by_arm.items():
                arm_seed_rows[name].append(_seed_summary(seed, rows))
        by_renderer_arm[renderer] = {name: _summarise_arm(seed_rows)
                                     for name, seed_rows in arm_seed_rows.items()}

    arms: dict[str, Any] = {}
    for name in arm_names:
        arms[name] = {renderer: by_renderer_arm[renderer][name] for renderer in renderers}

    comparisons: dict[str, Any] = {}
    for renderer in renderers:
        payloads = by_renderer_arm[renderer]
        sparse_best = _best_sparse_half_crossings(payloads)
        comparisons[renderer] = {
            "gmflow_minus_farneback_half_crossing_px": _comparison(
                payloads, "gmflow", "half_crossing_px", "farneback"),
            "cotracker3_minus_best_sparse_half_crossing_px": _comparison(
                payloads, "cotracker3", "half_crossing_px", right_values=sparse_best),
            "gmflow_minus_background_lock_floor_gain": _comparison(
                payloads, "gmflow", "floor_gain", "background_lock"),
            "cotracker3_minus_background_lock_floor_gain": _comparison(
                payloads, "cotracker3", "floor_gain", "background_lock"),
        }

    return {
        "what_this_is": (
            "The registered held-out comparator measurement over synthetic seeds 1000-1019. "
            "It exists only after the exact annotated freeze tag targets an ancestor of the runner."),
        "heldout_tag": HELDOUT_TAG,
        "seeds": list(seeds),
        "renderers": list(renderers),
        "frame_size": [WIDTH, scaled_camera(WIDTH).height],
        "translations_m": list(translations),
        "pair_interval_s": PAIR_INTERVAL_S,
        "device": "cpu",
        "floor_ratio_expected": FLOOR_RATIO,
        "bootstrap": {"B": BOOTSTRAP_B, "seed": BOOTSTRAP_SEED, "ci_level": CI_LEVEL},
        "arms": arms,
        "paired_comparisons": comparisons,
    }


def check_artifact(payload: Mapping[str, Any]) -> list[str]:
    """Schema checks for the future outcome artifact. This is not a measurement result."""
    failures: list[str] = []
    if payload.get("heldout_tag") != HELDOUT_TAG:
        failures.append("heldout_tag")
    if tuple(payload.get("seeds", ())) != HELDOUT_SEEDS:
        failures.append("seeds")
    if not isinstance(payload.get("arms"), dict) or not payload["arms"]:
        failures.append("arms")
    if not isinstance(payload.get("paired_comparisons"), dict):
        failures.append("paired_comparisons")
    freeze = payload.get("freeze")
    if (not isinstance(freeze, dict) or freeze.get("ref") != HELDOUT_TAG_REF
            or not _object_name(freeze.get("object_sha"))
            or not _object_name(freeze.get("target_commit"))):
        failures.append("freeze")
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(OUT.relative_to(ROOT)))
    parser.add_argument("--check", action="store_true",
                        help="validate an already-produced artifact; never measure")
    args = parser.parse_args(argv)

    out = ROOT / args.out
    if args.check:
        if not out.exists():
            print(f"REFUSING: no artifact at {out}; preparation branches carry none",
                  file=sys.stderr)
            return 2
        failures = check_artifact(json.loads(out.read_text()))
        if failures:
            print(f"REFUSING: artifact fails schema fields: {', '.join(failures)}",
                  file=sys.stderr)
            return 1
        print(f"prior-methods artifact schema passes: {out}")
        return 0

    freeze = heldout_freeze_tag()
    if freeze is None:
        print(f"REFUSING: exact annotated tag ref {HELDOUT_TAG_REF} targeting an ancestor "
              "of HEAD does not exist. The held-out comparator measurement cannot be run "
              "before the owner-authorized freeze.",
              file=sys.stderr)
        return 2
    overlap = committed_seed_values() & set(HELDOUT_SEEDS)
    if overlap:
        print(f"REFUSING: {len(overlap)} held-out seeds already occur in committed results; "
              "no identifier or seed value is printed", file=sys.stderr)
        return 2

    try:
        payload = run_measurement(load_registered_estimators(device="cpu"))
        payload["freeze"] = freeze
    except (FileNotFoundError, ImportError, RuntimeError, ValueError) as error:
        print(f"FAILED: comparator preconditions or execution failed after the freeze gate: "
              f"{error}", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(out, json.dumps(payload, indent=1) + "\n")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
