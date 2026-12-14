"""Held-out comparator measurement harness.

The measurement is freeze-gated, not impossible: before the exact annotated tag object at
`refs/tags/heldout-seeds-v1` directly targets the runner's exact HEAD commit the script refuses
with exit 2. After that precondition and the seed-disjointness precondition pass, missing
external assets, missing renderer support, model-load failures or arithmetic failures are
ordinary loud failures; there is no intentional post-freeze refusal. The offline tests inject
renderers and estimators, so no held-out seed is rendered here and no external asset is fetched
by the test suite.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import resource
import shutil
import signal
import statistics
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping, Protocol, cast

import numpy as np
import numpy.typing as npt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from artifact_io import StrictJsonError, atomic_write_text_once, strict_json_loads_bytes, strict_json_loads_file  # noqa: E402
from canonical_numeric_probes import exact_probe_json_equal, expected_probe_manifest  # noqa: E402
from canonical_numeric_runtime import (  # noqa: E402
    CANONICAL_CONTAINER,
    CANONICAL_CONTRACT,
    CANONICAL_CPU_BASELINE,
    CANONICAL_ENV,
    CANONICAL_OPENCV_THREADS,
    CANONICAL_TORCH_THREADS,
)
from comparator_assets import (  # noqa: E402
    COTRACKER_CHECKPOINT,
    COTRACKER_UPSTREAM_SEMANTICS,
    FILE_ASSETS,
    LICENCE_OUTCOME,
    LICENCE_SCOPE,
    RAFT_CHECKPOINT_BYTES,
    RAFT_CHECKPOINT_NAME,
    RAFT_CHECKPOINT_SHA256,
    SOURCE_ASSETS,
    UPSTREAM_LICENSE_EVIDENCE,
    sha256_file,
    validate_comparator_assets,
    git_environment,
    WORKTREE_OBJECT_BINDING_MODE,
)
from flow_arms import (  # noqa: E402
    COTRACKER_MIN_VISIBLE_POINTS,
    GMFLOW_ATTN_SPLITS,
    GMFLOW_CORR_RADIUS,
    GMFLOW_NUM_SCALES,
    GMFLOW_PADDING_FACTOR,
    GMFLOW_PROP_RADIUS,
    GMFLOW_UPSAMPLE_FACTOR,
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
SEED_SCAN_FILE_SELECTION_RULE = (
    "every tracked results/ blob is enumerated and hash-recorded; strict "
    "JSON parse attempted on every blob; parse failure is malformed when "
    "the lowercase path ends '.json' or the bytes open with '{' or '[', "
    "otherwise the blob is recorded as not_json without seed scanning")
HELDOUT_SEEDS = tuple(range(1000, 1020))
OUT = ROOT / "results" / "flow_gain_prior_methods.json"
WIDTH = 960
PAIR_INTERVAL_S = 1.0 / 30.0
FLOOR_RATIO = HAND_DISTANCE_M / BACKGROUND_DISTANCE_M
RENDERERS = ("v1", "v2")
HIGH_DISPLACEMENT_TRANSLATIONS_M = (0.04, 0.06)
COTRACKER_RETENTION_GAIN = 0.90
COTRACKER_RETENTION_MIN_SEEDS = 18
REPLICATION_MARGIN_PX = 1.0
FARNEBACK_REFERENCE = ROOT / "results" / "flow_gain_seeds.json"
FARNEBACK_REFERENCE_SHA256 = "220b623dc925c77d5740e5c4e44df0ecffc695d19f0ea8d4dc10b37ec90d6ae1"
BACKGROUND_LOCK_TOLERANCE = 0.005
ORACLE_TOLERANCE = 0.001
RUN_WALL_CLOCK_BUDGET_S = 12 * 60 * 60
RUN_RSS_BUDGET_BYTES = 20 * 1024**3
RUN_NEW_DISK_BUDGET_BYTES = int(1.5 * 1024**3)
TRACK_DELTAS_PX = (1.0, 2.0, 4.0, 8.0, 16.0)
EXPECTED_OUTCOME_ARMS = ("farneback", "raft-small", "gmflow", "cotracker3", *KLT_ARMS,
                         "zero_motion", "background_lock", "oracle")
CANONICAL_PACKAGE_VERSIONS = {
    "python": "3.11.18",
    "numpy": "2.4.6",
    "cv2": "5.1.0",
    "scipy": "1.17.1",
    "torch": "2.15.0+cpu",
    "torchvision": "0.29.2+cpu",
}
PRIOR_METHOD_ALIASES = {
    "P1": {"arm": "raft-small", "family": "learned dense optical-flow baseline"},
    "P2": {"arm": "gmflow", "family": "global-matching transformer"},
    "P3": {"arm": "cotracker3", "family": "offline sequence-native point tracker"},
}
REGISTERED_CONFIGURATION = {
    "prior_method_aliases": PRIOR_METHOD_ALIASES,
    "dense_output_contract": (
        "central validation before scoring: exact plain numpy ndarray (type is np.ndarray), "
        "exact shape (H,W,2), exact float32 dtype, finite values; every subclass, masked array, "
        "memmap, matrix, foreign __array__ object or non-array is rejected before arithmetic; "
        "scoring uses the validated object representation in float64 vector-norm arithmetic "
        "and nonfinite or exceptional validation/scoring reductions become typed comparator "
        "failures; the exact oracle alone may carry NaN invalid-ray absence markers outside "
        "the scored support under D129"),
    "input_isolation": (
        "each arm receives defensive input copies; canonical case arrays are sha256-checked "
        "before and after every invocation and mutation invalidates the complete run"),
    "farneback": {
        "implementation": "cv2.calcOpticalFlowFarneback",
        "pyr_scale": 0.5, "levels": 3, "winsize": 15, "iterations": 3,
        "poly_n": 5, "poly_sigma": 1.2, "flags": 0,
        "failure_contract": "mismatched/empty input, non-finite output or an identically zero field returns None",
    },
    "raft-small": {
        "implementation": "torchvision.models.optical_flow.raft_small",
        "weights": "Raft_Small_Weights.DEFAULT",
        "weights_sha256": RAFT_CHECKPOINT_SHA256,
        "device": "cpu", "eval_mode": True, "torch_manual_seed": 0,
        "torch_num_threads": CANONICAL_TORCH_THREADS,
        "torch_num_interop_threads": CANONICAL_TORCH_THREADS,
        "torch_deterministic_algorithms": True,
    },
    "klt": {
        "implementation": "cv2.goodFeaturesToTrack plus cv2.calcOpticalFlowPyrLK; median surviving displacement expanded as a constant field",
        "max_corners": 200, "quality_level": 0.01, "min_distance_px": 4,
        "box_margin_px": 4, "minimum_surviving_points": 5,
        "forward_backward_tolerance_px": 1.0,
        "arms": {
            "klt_w21_l4": {"win_size_px": 21, "pyramid_levels": 4, "forward_backward": False},
            "klt_w21_l4_fb": {"win_size_px": 21, "pyramid_levels": 4, "forward_backward": True},
            "klt_w41_l5": {"win_size_px": 41, "pyramid_levels": 5, "forward_backward": False},
            "klt_w41_l5_fb": {"win_size_px": 41, "pyramid_levels": 5, "forward_backward": True},
        },
    },
    "gmflow": {
        "geometry": "bilinear resize to nearest stride multiple, inverse resize and component rescaling; not replicate padding",
        "padding_factor": GMFLOW_PADDING_FACTOR,
        "num_scales": GMFLOW_NUM_SCALES,
        "upsample_factor": GMFLOW_UPSAMPLE_FACTOR,
        "feature_channels": 128,
        "num_head": 1,
        "ffn_dim_expansion": 4,
        "num_transformer_layers": 6,
        "reg_refine": False,
        "num_reg_refine": 1,
        "attn_type": "swin",
        "attn_splits_list": GMFLOW_ATTN_SPLITS,
        "corr_radius_list": GMFLOW_CORR_RADIUS,
        "prop_radius_list": GMFLOW_PROP_RADIUS,
        "input_layout": "[1,3,H,W] RGB; grey harness input replicated to three channels",
        "input_intensity": "float32 conversion of unnormalized uint8 range; no additional normalization",
    },
    "cotracker3": {
        "query_grid": "20x20 lattice inside the initial hand box",
        "sequence_frames": 2,
        "offline_window_len": 60,
        "minimum_visible_finite_points": COTRACKER_MIN_VISIBLE_POINTS,
        "visibility_contract": "exact plain numpy array with exact bool dtype and shape (2,400); subclasses, probabilities, integer masks, object arrays and nonzero casts are invalid",
        "auxiliary_metric_contract": "exact plain numpy arrays at the central boundary after explicit adapter conversion; raw coordinate-finite counts plus finite endpoint reductions over numerically reducible tracks only; count zero is absence, never NaN/Infinity",
        "internal_geometry": "upstream predictor resizing/interpolation semantics",
        "upstream_semantics": COTRACKER_UPSTREAM_SEMANTICS,
        "input_layout": "[1,2,3,H,W] RGB; grey harness input replicated to three channels",
        "input_intensity": "float32 conversion of unnormalized uint8 range; no additional normalization",
    },
    "renderers": {
        "v1": "published two-plane backward-warped renderer",
        "v2": "occlusion-aware ray-cast two-layer moving-camera renderer with one continuous physical-rectangle truth/occlusion/scoring model; not static-camera moving-hand",
    },
    "controls": {
        "zero_motion": "exact zero vector at every pixel",
        "background_lock": "case-matched exact background-plane vector expanded as a constant field",
        "oracle": "case-matched exact unaltered truth consumed once; finiteness validated only over scored support",
        "negative_control_tolerance": {
            "oracle_gain_minus_one_abs_max": ORACLE_TOLERANCE,
            "zero_motion_gain_exact": 0.0,
            "background_lock_ratio": FLOOR_RATIO,
            "background_lock_abs_tolerance": BACKGROUND_LOCK_TOLERANCE,
        },
    },
}
WHAT_THIS_IS = (
    "The registered held-out comparator measurement over synthetic seeds 1000-1019. "
    "It exists only after the exact annotated freeze tag targets the runner HEAD.")
DEV_FIXTURE_WHAT_THIS_IS = (
    "A non-evidence development smoke fixture outside the registered held-out seed/renderer/translation "
    "configuration. It must never be written as or cited from results/flow_gain_prior_methods.json.")
DECISION_RULES = {
    "cmp_h1": "pass only when all seeds pair and the GMFlow-minus-RAFT-small half-crossing-analysis interval is wholly above 0 px",
    "cmp_h2": "v2 CoTracker gain >=0.90 at both 0.04 and 0.06 m on at least 18 of 20 seeds; abstentions fail",
    "cmp_h3": "v1 Farneback observed-crossing mean-minus-published mean equivalence only when the interval is wholly inside +/-1 px; boundary/censored analysis values are not crossings and this is never proof of equality",
    "floor_separation": "matched gain minus background-lock gain at 0.04 and 0.06 m, positive interval required",
}
FAILURE_TAXONOMY = {
    "precondition_failures_abort_before_inference": [
        "missing_or_corrupt_asset", "licence_attestation_absent_or_invalid",
        "canonical_runtime_or_probe_failure", "model_construction_failure",
        "reference_artifact_hash_mismatch", "dirty_worktree", "seed_scan_overlap",
    ],
    "post_inference_infrastructure_failures": (
        "harness, renderer, scorer, oracle-construction, input-integrity, budget and dependency failures "
        "outside the comparator inference boundary invalidate the complete run; no artifact "
        "or partial rows"),
    "scientific_abstentions": (
        "comparator no-output, central invocation exception, external-runtime inference failure, "
        "malformed output shape, wrong output type/dtype, non-finite output, output-validation "
        "or scoring exception, nonfinite derived scoring metric, invalid CoTracker visibility/track "
        "form, missing/malformed or nonfinite CoTracker auxiliary reduction and CoTracker "
        "fewer-than-five visible finite points; counted per row/arm, never imputed, passed, "
        "or coerced to zero"),
}
REGISTRATION_BINDING_SCHEMA = "cyclegraph-heldout-registration-binding-v1"
REGISTRATION_BINDING_RULE = "exact annotated tag target commit must equal the runner HEAD commit"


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


def _sha256_hex(value: Any) -> bool:
    """True only for a lowercase hex SHA-256 digest."""
    return (isinstance(value, str) and len(value) == 64
            and all(character in "0123456789abcdef" for character in value))


def _git_object_command(*args: str) -> list[str]:
    """A Git command that cannot silently read replace-object payloads.

    Git replace refs are a local object-database substitution mechanism. Without this global
    option, `cat-file` can return replacement bytes while the caller records the original object
    name, breaking exact object-identity custody. All object/provenance reads in this module use
    the disabled-replacement view. This is not proof against direct object-database mutation,
    graft/shallow state, or post-check host mutation; those remain explicit residuals.
    """
    return ["git", "--no-replace-objects", "-c", "core.fsmonitor=false", *args]


def git_head_commit(root: Path = ROOT) -> str:
    """The runner worktree's exact HEAD commit, or a loud failure when unauditable."""
    result = subprocess.run(_git_object_command("rev-parse", "--verify", "HEAD"),
                            cwd=root, capture_output=True, check=False, text=True,
                            env=git_environment())
    head = result.stdout.strip()
    if result.returncode != 0 or not _object_name(head):
        raise RuntimeError("runner HEAD commit cannot be verified")
    return head


def _parse_git_tag_headers(raw: bytes) -> dict[str, str] | None:
    """Strict byte-level annotated-tag headers, or None for hostile/malformed bytes.

    Git tag headers are a small exact syntax. Duplicate headers are rejected rather than
    silently shadowed, continuation lines are outside this object's accepted shape, and both
    names and values must be strict UTF-8. This is custody parsing of one tag object, not a
    general Git object parser.
    """
    header_bytes, separator, _message = raw.partition(b"\n\n")
    if not separator or not header_bytes:
        return None
    headers: dict[str, str] = {}
    for line in header_bytes.split(b"\n"):
        if not line or line[:1] in (b" ", b"\t"):
            return None
        key_raw, space, value_raw = line.partition(b" ")
        if not space or not key_raw or b" " in key_raw:
            return None
        try:
            key = key_raw.decode("ascii", errors="strict")
            value = value_raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            return None
        if key in headers:
            return None
        headers[key] = value
    return headers


def heldout_freeze_tag(root: Path = ROOT) -> dict[str, str] | None:
    """The exact annotated freeze tag object, or None when any gate fails.

    The ref must be exactly `refs/tags/heldout-seeds-v1`; a branch or any other
    ref merely carrying that name is not evidence. The ref must name an annotated
    tag object, that object's direct target must be a commit, and the commit must
    be exactly the runner HEAD. A merely ancestral target is not the registered
    implementation under measurement. The returned object name is recorded in the
    outcome so the measured freeze object can be audited byte-for-byte after the run.
    """
    tag = subprocess.run(_git_object_command("rev-parse", "--verify", "--quiet",
                                   f"{HELDOUT_TAG_REF}^{{tag}}"),
                         cwd=root, capture_output=True, check=False, text=True,
                         env=git_environment())
    object_sha = tag.stdout.strip()
    if tag.returncode != 0 or not _object_name(object_sha):
        return None
    raw = subprocess.run(_git_object_command("cat-file", "-p", object_sha),
                         cwd=root, capture_output=True, check=False,
                         env=git_environment())
    if raw.returncode != 0:
        return None
    headers = _parse_git_tag_headers(raw.stdout)
    if headers is None:
        return None
    target = headers.get("object", "")
    if headers.get("type") != "commit" or not _object_name(target):
        return None
    # Cross-check Git's own peel of the exact tag object. Parsing the bytes ourselves is not
    # enough if the object database peels a malformed header differently.
    peeled = subprocess.run(_git_object_command("rev-parse", "--verify", "--quiet", f"{object_sha}^{{commit}}"),
                            cwd=root, capture_output=True, check=False, text=True,
                            env=git_environment())
    if peeled.returncode != 0 or peeled.stdout.strip() != target:
        return None
    ancestor = subprocess.run(_git_object_command("merge-base", "--is-ancestor", target, "HEAD"),
                              cwd=root, capture_output=True, check=False,
                              env=git_environment())
    if ancestor.returncode != 0:
        return None
    try:
        head = git_head_commit(root)
    except RuntimeError:
        return None
    if target != head:
        return None
    return {"ref": HELDOUT_TAG_REF, "object_sha": object_sha, "target_commit": target}


def heldout_freeze_is_exact_head(root: Path = ROOT) -> bool:
    """True only for the exact HEAD-targeted annotated-tag freeze object."""
    return heldout_freeze_tag(root) is not None



def _walk_integer_values(value: Any) -> Iterable[int]:
    """Every strict integer anywhere inside an already selected seed-like field."""
    if type(value) is int:
        yield value
    elif isinstance(value, dict):
        for child in value.values():
            yield from _walk_integer_values(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_integer_values(child)

def _walk_seedlike_values(value: Any) -> Iterable[int]:
    """Every integer in a scalar/list field whose name is seed-like.

    This is deliberately broader than only `seeds`: any key containing the ASCII substring
    `seed`, case-insensitively, is seed-like. That includes `seed`, `published_seed`,
    `data_seeds`, `bootstrap_seed`, `seed_values` and `seed_indices`; it excludes only names
    with no such substring. It remains a scan of tracked
    artifacts, not proof about deleted files, notebooks, logs or operator memory.
    """
    if isinstance(value, dict):
        for key, child in value.items():
            lowered = str(key).lower()
            seedlike = "seed" in lowered
            if seedlike:
                yield from _walk_integer_values(child)
            else:
                yield from _walk_seedlike_values(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_seedlike_values(child)


def tracked_seed_scan(root: Path = ROOT, treeish: str = "HEAD") -> dict[str, Any]:
    """Recursively scan tracked result JSON blobs at `treeish` without trusting the worktree.

    The scan is a contamination tripwire at the freeze target. It records file object names,
    byte hashes, seed-value counts and a manifest hash, but deliberately not the seed values
    themselves. A missing/unparseable JSON is counted as malformed rather than silently clean.
    """
    listed = subprocess.run(_git_object_command("ls-tree", "-r", "-z", treeish, "--", "results"),
                            cwd=root, capture_output=True, check=False,
                            env=git_environment())
    if listed.returncode != 0:
        raise RuntimeError("tracked-result seed scan cannot enumerate the freeze tree")
    files: list[dict[str, Any]] = []
    seeds: set[int] = set()
    malformed: list[str] = []
    seen_paths: set[str] = set()
    for entry in listed.stdout.split(b"\0"):
        if not entry:
            continue
        meta, sep, raw_path = entry.partition(b"\t")
        if not sep:
            continue
        parts = meta.decode("ascii", errors="replace").split()
        if len(parts) < 3 or parts[1] != "blob":
            continue
        path = raw_path.decode("utf-8", errors="surrogateescape")
        if path in seen_paths:
            raise RuntimeError("tracked-result seed scan tree contains a duplicate path")
        seen_paths.add(path)
        object_id = parts[2]
        if not _object_name(object_id):
            malformed.append(path)
            continue
        # Read by exact object identity, never by a path expression that could be reparsed or
        # substituted. The tree entry name and the blob object are bound together byte-for-byte.
        blob = subprocess.run(_git_object_command("cat-file", "blob", object_id),
                              cwd=root, capture_output=True, check=False,
                              env=git_environment())
        if blob.returncode != 0:
            malformed.append(path)
            continue
        content_sha = hashlib.sha256(blob.stdout).hexdigest()
        seed_count = 0
        # Every tracked blob is enumerated and hash-recorded; no file is invisible to the
        # scan. Strict JSON parsing is attempted on every blob rather than only on a
        # filename-selected subset, so case variants (`upper.JSON`) and JSON bytes under any
        # other filename are still scanned. A parse failure fails closed whenever the bytes
        # are JSON-shaped by name (case-insensitive `.json` suffix) or by content (opening
        # brace/bracket); empty or binary blobs that make no JSON claim are recorded as
        # non-JSON without failing the tripwire.
        try:
            payload = strict_json_loads_bytes(blob.stdout)
        except StrictJsonError:
            looks_json = blob.stdout.lstrip()[:1] in (b"{", b"[")
            if path.lower().endswith(".json") or looks_json:
                status = "malformed"
                malformed.append(path)
            else:
                status = "not_json"
        else:
            found = set(_walk_seedlike_values(payload))
            seeds.update(found)
            seed_count = len(found)
            status = "parsed"
        files.append({"path": path, "git_object": object_id, "sha256": content_sha,
                      "seed_value_count": seed_count, "json_status": status})
    files.sort(key=lambda item: str(item["path"]))
    manifest_material = {"treeish": treeish, "files": files, "malformed": sorted(malformed)}
    manifest_sha = hashlib.sha256(json.dumps(
        manifest_material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"treeish": treeish, "schema": "cyclegraph-heldout-seed-scan-v1",
            "seed_key_rule": "case-insensitive ASCII key contains 'seed'; recursive JSON objects/lists",
            "file_selection_rule": SEED_SCAN_FILE_SELECTION_RULE,
            "files": files, "malformed_json": sorted(malformed),
            "distinct_seed_value_count": len(seeds), "manifest_sha256": manifest_sha,
            "_seed_values": seeds}


def committed_seed_values(root: Path = ROOT, treeish: str = "HEAD") -> set[int]:
    """Seed-like integers in recursively tracked result JSONs, for the disjointness gate."""
    scan = tracked_seed_scan(root, treeish)
    if scan.get("malformed_json"):
        raise RuntimeError("tracked-result seed scan is malformed at the audited tree")
    values = scan.pop("_seed_values")
    if not isinstance(values, set):
        raise RuntimeError("tracked-result seed scan produced no seed set")
    return values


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


def independent_bootstrap_difference(
        left: npt.NDArray[np.float64], right: npt.NDArray[np.float64], *,
        B: int = BOOTSTRAP_B, seed: int = BOOTSTRAP_SEED,
        ci_level: float = CI_LEVEL) -> dict[str, Any]:
    """Percentile interval for a difference of means of two independent seed samples."""
    a = np.asarray(left, dtype=np.float64)
    b = np.asarray(right, dtype=np.float64)
    if a.ndim != 1 or b.ndim != 1 or a.size < 2 or b.size < 2:
        raise ValueError("independent bootstrap needs two one-dimensional arrays of at least two")
    if not (np.isfinite(a).all() and np.isfinite(b).all()):
        raise ValueError("independent bootstrap inputs are finite")
    rng = np.random.default_rng(seed)
    left_indices = rng.integers(0, a.size, size=(B, a.size))
    right_indices = rng.integers(0, b.size, size=(B, b.size))
    differences = a[left_indices].mean(axis=1) - b[right_indices].mean(axis=1)
    lo, hi = np.percentile(differences, [100 * (1 - ci_level) / 2,
                                         100 * (1 + ci_level) / 2])
    return {"n_left": int(a.size), "n_right": int(b.size),
            "mean_difference": round(float(a.mean() - b.mean()), 4),
            "ci": [round(float(lo), 4), round(float(hi), 4)],
            "B": B, "seed": seed, "ci_level": ci_level}


def _sha256_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_farneback_reference(root: Path = ROOT) -> list[float]:
    """The hash-pinned published 960-width Farneback half-crossing seed distribution."""
    path = root / "results" / "flow_gain_seeds.json"
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError(f"Farneback replication reference is absent or mutable: {path}")
    actual = _sha256_path(path)
    if actual != FARNEBACK_REFERENCE_SHA256:
        raise RuntimeError(
            f"Farneback replication reference sha256 is {actual}, not the registered "
            f"{FARNEBACK_REFERENCE_SHA256}")
    payload = strict_json_loads_file(path)
    per_seed = payload["farneback_by_width"]["960"]["per_seed"]
    values = [float(row["half_crossing_px"]) for row in per_seed
              if row.get("half_crossing_px") is not None]
    if len(values) != 20:
        raise RuntimeError("Farneback replication reference does not have 20 finite crossings")
    return values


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



def continuous_two_plane_geometry(
        scene: Scene) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.bool_],
                               npt.NDArray[np.bool_], npt.NDArray[np.float64]]:
    """The one continuous geometry model shared by v2 rendering, truth and scoring.

    Pixels are hand pixels exactly when their centre-ray intersection with the hand plane lies
    inside the physical square. No integer-truncated depth rectangle or separately expanded box
    mask is used in v2. The returned depth map is background elsewhere; invalid fisheye rays
    remain outside the hand support and produce NaN truth through the projection model.
    """
    camera = scene.camera
    ys, xs = np.mgrid[0:camera.height, 0:camera.width].astype(np.float64)
    pixels = np.stack([xs, ys], axis=-1)
    directions = unproject(camera, pixels)
    valid = valid_mask(camera) & np.isfinite(directions).all(axis=-1) \
        & (directions[:, :, 2] > 1e-12)
    half_hand_m = (HAND_BREADTH_MM / 1000.0) / 2.0
    dir_z = directions[:, :, 2]
    hand_scale = scene.hand_distance_m / dir_z
    hand_x = directions[:, :, 0] * hand_scale
    hand_y = directions[:, :, 1] * hand_scale
    hand_mask = (valid & (np.abs(hand_x) <= half_hand_m)
                 & (np.abs(hand_y) <= half_hand_m))
    depth = np.full((camera.height, camera.width), scene.background_distance_m,
                    dtype=np.float64)
    depth[hand_mask] = scene.hand_distance_m
    return directions, valid, hand_mask, depth


def _analytic_flow_with_depth(scene: Scene, depth: npt.NDArray[np.float64],
                              translation_m: tuple[float, float, float]) -> Flow:
    """Exact camera-translation flow for an explicitly supplied per-pixel depth model."""
    camera = scene.camera
    ys, xs = np.mgrid[0:camera.height, 0:camera.width]
    pixels = np.stack([xs.astype(np.float64), ys.astype(np.float64)], axis=-1)
    directions = unproject(camera, pixels)
    points = directions * (depth / directions[..., 2])[..., None]
    moved = points - np.asarray(translation_m)
    reprojected = project(camera, moved)
    delta = reprojected - pixels
    delta[~valid_mask(camera)] = np.nan
    flow: Flow = delta.astype(np.float32)
    return flow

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
    directions, valid, initial_hand_mask, _ = continuous_two_plane_geometry(scene)
    half_hand_m = (HAND_BREADTH_MM / 1000.0) / 2.0

    def render_at(camera_x_m: float) -> npt.NDArray[np.uint8]:
        dir_z = directions[:, :, 2]
        hand_scale = scene.hand_distance_m / dir_z
        hand_x = camera_x_m + directions[:, :, 0] * hand_scale
        hand_y = directions[:, :, 1] * hand_scale
        if camera_x_m == 0.0:
            # The initial-frame support is exactly the scoring/truth support, not a re-derived
            # nearby floating-point predicate.
            on_hand = initial_hand_mask
        else:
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
    if renderer == "v1":
        truth = analytic_flow(scene, translation_m=translation)
        first, second = render_pair(scene, translation_m=translation, seed=seed)
        mask = box_mask((camera.height, camera.width), [box])
    elif renderer == "v2":
        _, _, continuous_mask, continuous_depth = continuous_two_plane_geometry(scene)
        truth = _analytic_flow_with_depth(scene, continuous_depth, translation)
        first, second = render_v2_occlusion_pair(scene, translation_m=translation_m, seed=seed)
        mask = continuous_mask
    else:
        raise ValueError(f"unknown renderer {renderer}")
    background_truth = analytic_flow(background_scene, translation_m=translation)
    return RenderedCase(renderer=renderer, seed=seed, translation_m=translation_m,
                        first=first, second=second, truth=truth,
                        background_truth=background_truth, mask=mask)



def expected_canonical_numeric_contract() -> dict[str, Any]:
    """The exact canonical-runtime provenance object the post-freeze artifact must carry."""
    return {
        "contract": CANONICAL_CONTRACT,
        **{name.lower(): CANONICAL_ENV[name] for name in CANONICAL_ENV},
        "opencv_num_threads": CANONICAL_OPENCV_THREADS,
        "cpu_baseline": CANONICAL_CPU_BASELINE,
        "container": CANONICAL_CONTAINER,
    }


def registered_geometry() -> dict[str, Any]:
    """Explicit geometry provenance regenerated from code constants, never copied prose."""
    camera = scaled_camera(WIDTH)
    box = hand_box_for(camera)
    scene = Scene(camera=camera, hand_box=box,
                  hand_distance_m=HAND_DISTANCE_M, background_distance_m=BACKGROUND_DISTANCE_M)
    _, _, continuous_mask, _ = continuous_two_plane_geometry(scene)
    v1_mask = box_mask((camera.height, camera.width), [box])
    return {
        "schema": "cyclegraph-heldout-comparator-geometry-v1",
        "lens": {
            "model": "Kannala-Brandt", "fx": camera.fx, "fy": camera.fy,
            "cx": camera.cx, "cy": camera.cy, "k": list(camera.k),
            "width": camera.width, "height": camera.height,
        },
        "hand_distance_m": HAND_DISTANCE_M,
        "background_distance_m": BACKGROUND_DISTANCE_M,
        "hand_breadth_mm": HAND_BREADTH_MM,
        "initial_hand_box": {
            "x": box.x, "y": box.y, "width": box.width, "height": box.height,
            "score": box.score,
        },
        "v1": {
            "renderer": "published two-plane backward-warped renderer",
            "truth_depth_model": "integer-truncated Scene.depth_map rectangle",
            "scoring_mask_model": "floor/ceil initial hand-box mask",
            "scoring_mask_pixel_count": int(v1_mask.sum()),
        },
        "v2": {
            "renderer": "occlusion-aware ray-cast two-layer moving-camera renderer",
            "truth_depth_model": "continuous physical rectangle at ray-centre hand-plane intersections",
            "scoring_mask_model": "same continuous physical-rectangle support as v2 truth and initial occlusion",
            "scoring_mask_pixel_count": int(continuous_mask.sum()),
            "truth_scoring_edge_category_mismatch_pixels": 0,
        },
        "invalid_lens_rays": "truth outside the projectable image circle is NaN and never scored",
        "oracle_truth_rule": "exact unaltered truth is finite validated only over the renderer scoring mask",
    }

def package_versions() -> dict[str, str]:
    """Import-time package provenance after canonical runtime controls are already imposed."""
    versions: dict[str, str] = {"python": sys.version.split()[0]}
    for module_name in ("numpy", "cv2", "torch", "torchvision", "scipy"):
        try:
            module = __import__(module_name)
            version = getattr(module, "__version__", None)
            if version is not None:
                versions[module_name] = str(version)
        except ImportError:
            versions[module_name] = "not-importable"
    return versions


def cpu_provenance() -> dict[str, Any]:
    """Non-invasive CPU provenance; not a claim of cross-host byte equality."""
    model = "unavailable"
    flags: list[str] = []
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name") and model == "unavailable":
                model = line.split(":", 1)[1].strip()
            elif line.startswith("flags") and not flags:
                flags = sorted(line.split(":", 1)[1].split())
    except OSError:
        pass
    return {"model_name": model, "flag_count": len(flags),
            "x86_64_v2_baseline_checked": True}


def prepare_canonical_runtime() -> dict[str, Any]:
    """Fail-closed canonical environment/container/thread/probe preflight before assets load."""
    from measure_flow_gain_seeds import _require_canonical_numeric_runtime, _torch_preflight
    from canonical_numeric_runtime import provenance as canonical_provenance

    non_torch = _require_canonical_numeric_runtime()
    _torch_preflight()
    return {"contract": canonical_provenance(os.environ),
            "numeric_probe_pre_measurement": non_torch,
            "cpu": cpu_provenance()}


def finish_canonical_runtime() -> dict[str, Any]:
    """Repeat fail-closed non-torch and torch probe verification before artifact write."""
    from measure_flow_gain_seeds import _require_canonical_numeric_runtime
    from canonical_numeric_probes import verify_torch_probes
    import torch

    non_torch = _require_canonical_numeric_runtime()
    torch_probe = verify_torch_probes(torch, ROOT)
    return {"numeric_probe_pre_artifact_write": non_torch,
            "numeric_probe_torch_pre_artifact_write": torch_probe,
            "torch_num_threads": torch.get_num_threads(),
            "torch_num_interop_threads": torch.get_num_interop_threads(),
            "torch_deterministic_algorithms": torch.are_deterministic_algorithms_enabled()}


def load_registered_estimators_with_provenance(
        device: str = "cpu") -> tuple[dict[str, EstimatorLike], dict[str, Any]]:
    """Construct every registered model/arm before inference and return its provenance."""
    unimatch_root = ROOT / "third_party" / "unimatch"
    cotracker_root = ROOT / "third_party" / "cotracker"
    gmflow_checkpoint = ROOT / "third_party" / "checkpoints" / "gmflow-scale1-things-e9887eda.pth"
    cotracker_checkpoint = ROOT / COTRACKER_CHECKPOINT
    if not unimatch_root.is_dir():
        raise FileNotFoundError(f"UniMatch is not fetched at {unimatch_root}")
    if not cotracker_root.is_dir():
        raise FileNotFoundError(f"CoTracker is not fetched at {cotracker_root}")
    if not gmflow_checkpoint.is_file():
        raise FileNotFoundError(f"GMFlow checkpoint is not fetched at {gmflow_checkpoint}")
    if not cotracker_checkpoint.is_file():
        raise FileNotFoundError(f"CoTracker checkpoint is not fetched at {cotracker_checkpoint}")

    from measure_flow_gain_seeds import _load_raft_cpu

    # Verify the pinned local cache bytes before construction: torchvision would otherwise
    # silently download them, while this measurement's asset acquisition is a preflight act.
    import torch

    raft_hub = Path(torch.hub.get_dir())
    raft_cache = raft_hub / "checkpoints" / RAFT_CHECKPOINT_NAME
    actual_raft_hash, actual_raft_bytes = sha256_file(raft_cache, symlink_boundary=raft_hub)
    if actual_raft_hash != RAFT_CHECKPOINT_SHA256:
        raise RuntimeError(
            f"RAFT-small checkpoint sha256 is {actual_raft_hash}, not {RAFT_CHECKPOINT_SHA256}")
    preconstruction_checkpoint = {
        "path": str(raft_cache),
        "sha256": actual_raft_hash,
        "bytes": actual_raft_bytes,
        "verified_before_model_construction": True,
    }
    raft, raft_provenance = _load_raft_cpu()
    raft_provenance["preconstruction_checkpoint"] = preconstruction_checkpoint
    if raft_provenance.get("weights_sha256") != RAFT_CHECKPOINT_SHA256:
        raise RuntimeError(
            "RAFT-small cached checkpoint sha256 does not match the registered bytes")
    gmflow = GmflowFlow(gmflow_checkpoint, unimatch_root, device=device)
    gmflow.load()
    cotracker = CoTrackerPair.local(cotracker_root, cotracker_checkpoint,
                                    device=device)
    estimators: dict[str, EstimatorLike] = {
        "farneback": FarnebackFlow(),
        "raft-small": raft,
        "gmflow": gmflow,
        "cotracker3": cotracker,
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
    provenance = {"raft_small": raft_provenance,
                  "package_versions": package_versions(),
                  "models_constructed_before_inference": True}
    return estimators, provenance


def load_registered_estimators(device: str = "cpu") -> dict[str, EstimatorLike]:
    """Compatibility wrapper returning only the estimator mapping."""
    estimators, _ = load_registered_estimators_with_provenance(device)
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


def _delta_accuracy(errors: npt.NDArray[np.float64]) -> dict[str, float]:
    return {str(int(delta)): round(float(np.mean(errors <= delta)), 4)
            for delta in TRACK_DELTAS_PX}


def _delta_counts(errors: npt.NDArray[np.float64]) -> dict[str, int]:
    return {str(int(delta)): int(np.sum(errors <= delta)) for delta in TRACK_DELTAS_PX}


def _vector_norm2(values: npt.NDArray[Any]) -> npt.NDArray[np.float64]:
    """Two-component Euclidean norms in float64 without float32 overflow."""
    array = values.astype(np.float64, copy=False)
    return cast(npt.NDArray[np.float64], np.hypot(array[..., 0], array[..., 1]))


def _median_nonnegative_finite(values: npt.NDArray[np.float64]) -> float:
    """Median of nonnegative values without overflow in the pairwise midpoint.

    A nonfinite input is deliberately returned as NaN so the caller can classify the derived
    metric before row admission; it is never serialized as a successful measurement.
    """
    ordered = np.sort(values.astype(np.float64, copy=False).reshape(-1))
    if ordered.size == 0 or not np.isfinite(ordered).all():
        return float("nan")
    middle = ordered.size // 2
    if ordered.size % 2:
        return float(ordered[middle])
    left = float(ordered[middle - 1])
    right = float(ordered[middle])
    return float(left + (right - left) / 2.0)


def _mean_nonnegative_finite(values: npt.NDArray[np.float64]) -> float:
    """Mean of nonnegative finite values without overflow in intermediate summation."""
    array = values.astype(np.float64, copy=False).reshape(-1)
    if array.size == 0 or not np.isfinite(array).all():
        return float("nan")
    scale = float(array.max())
    if scale == 0.0:
        return 0.0
    return float(scale * np.mean(array / scale))


def _track_metrics(estimator: EstimatorLike, truth: Flow) -> dict[str, Any] | None:
    """Finite CoTracker visibility and δ-threshold error metrics for one case.

    Raw finite-track counts describe finite endpoint coordinates. The endpoint-error sections
    count the narrower numerically reducible support: subtraction, truth differencing and the
    vector norm must all be finite. Tracks outside that support are absent from those reductions
    rather than serialized as infinite or NaN auxiliary evidence.
    """
    if not isinstance(estimator, CoTrackerPair):
        return None
    queries = estimator.last_queries
    tracks = estimator.last_tracks
    visible = estimator.last_visibility
    if queries is None or tracks is None or visible is None:
        return None
    if type(queries) is not np.ndarray:
        raise ValueError("track-metric queries are not an exact plain numpy array")
    if not np.issubdtype(queries.dtype, np.floating):
        raise ValueError("track-metric queries are not a floating numpy array")
    if type(tracks) is not np.ndarray:
        raise ValueError("track-metric tracks are not an exact plain numpy array")
    if not np.issubdtype(tracks.dtype, np.floating):
        raise ValueError("track-metric tracks are not a floating numpy array")
    if type(visible) is not np.ndarray:
        raise ValueError("track-metric visibility is not an exact plain numpy array")
    track_array = tracks.astype(np.float64, copy=True)
    visibility = visible.copy()
    query_count_expected = estimator.grid_size * estimator.grid_size
    if (track_array.shape != (2, query_count_expected, 2)
            or visibility.shape != (2, query_count_expected)
            or queries.shape != (query_count_expected, 3)):
        return None
    if visibility.dtype != np.dtype(np.bool_):
        raise ValueError(f"track-metric visibility dtype is {visibility.dtype}, not bool")
    finite = (np.isfinite(track_array[0]).all(axis=1)
              & np.isfinite(track_array[1]).all(axis=1))
    both_visible = visibility[0] & visibility[1]
    visible_finite = both_visible & finite
    height, width = truth.shape[:2]
    x_raw = track_array[0, :, 0]
    y_raw = track_array[0, :, 1]
    initial_coordinate_finite = np.isfinite(x_raw) & np.isfinite(y_raw)
    expected = np.full((track_array.shape[1], 2), np.nan, dtype=np.float64)
    if initial_coordinate_finite.any():
        xs = np.clip(np.rint(x_raw[initial_coordinate_finite]), 0, width - 1).astype(np.intp)
        ys = np.clip(np.rint(y_raw[initial_coordinate_finite]), 0, height - 1).astype(np.intp)
        expected[initial_coordinate_finite] = truth[ys, xs].astype(np.float64, copy=False)
    truth_finite = np.isfinite(expected).all(axis=1)
    with np.errstate(over="ignore", invalid="ignore"):
        displacement = track_array[1] - track_array[0]
        displacement_finite = np.isfinite(displacement).all(axis=1)
        difference = displacement - expected
        difference_finite = np.isfinite(difference).all(axis=1)
        error = _vector_norm2(difference)
    reducible = finite & displacement_finite & difference_finite & np.isfinite(error)
    query_count = int(track_array.shape[1])

    def selected(mask: npt.NDArray[np.bool_]) -> dict[str, Any]:
        usable = mask & truth_finite & reducible
        count = int(usable.sum())
        if count == 0:
            return {"count": 0}
        errors = error[usable]
        return {"count": count,
                "median_endpoint_error_px": round(_median_nonnegative_finite(errors), 4),
                "mean_endpoint_error_px": round(_mean_nonnegative_finite(errors), 4),
                "delta_accuracy": _delta_accuracy(errors),
                "delta_within_counts": _delta_counts(errors)}

    return {
        "query_count": query_count,
        "visible_count": int(both_visible.sum()),
        "visible_fraction": round(float(both_visible.mean()), 4) if query_count else 0.0,
        "finite_track_count": int(finite.sum()),
        "visible_finite_count": int(visible_finite.sum()),
        "visible_finite_fraction": round(float(visible_finite.mean()), 4) if query_count else 0.0,
        "visible_finite": selected(visible_finite),
        "all_finite": selected(finite),
    }


class InputIntegrityError(RuntimeError):
    """A harness input was mutated or malformed outside the comparator failure boundary."""


def _array_integrity_digest(array: npt.NDArray[Any]) -> str:
    """Hash array identity semantics: dtype, shape, byte order-independent logical bytes."""
    contiguous = np.ascontiguousarray(array)
    material = (str(contiguous.dtype).encode() + b"\0"
                + json.dumps(list(contiguous.shape), separators=(",", ":")).encode() + b"\0"
                + contiguous.tobytes(order="C"))
    return hashlib.sha256(material).hexdigest()


def _validate_rendered_case(case: RenderedCase) -> None:
    """Validate harness-owned case arrays before any estimator or scorer arithmetic.

    A violation is harness/renderer/scorer failure, never a comparator abstention. Truth outside
    the scoring mask may deliberately carry invalid-fisheye-ray NaNs; the scored support itself
    must be exact finite float32 flow.
    """
    for name, image in (("first", case.first), ("second", case.second)):
        if type(image) is not np.ndarray or image.dtype != np.uint8 or image.ndim != 2:
            raise InputIntegrityError(f"{name} input is not an exact plain two-dimensional uint8 image")
    if case.first.shape != case.second.shape or case.first.size == 0:
        raise InputIntegrityError("shared input pair is mismatched or empty")
    expected_flow = (*case.first.shape, 2)
    if (type(case.truth) is not np.ndarray or case.truth.dtype != np.float32
            or case.truth.shape != expected_flow):
        raise InputIntegrityError("truth is not the registered float32 dense-flow shape")
    if (type(case.background_truth) is not np.ndarray
            or case.background_truth.dtype != np.float32
            or case.background_truth.shape != expected_flow):
        raise InputIntegrityError("background truth is not the registered float32 dense-flow shape")
    if (type(case.mask) is not np.ndarray or case.mask.dtype != np.bool_
            or case.mask.shape != case.first.shape or not case.mask.any()):
        raise InputIntegrityError("the scoring mask is not a nonempty Boolean image mask")
    if not np.isfinite(case.truth[case.mask]).all():
        raise InputIntegrityError("truth is nonfinite inside the scoring mask")
    if not np.isfinite(case.background_truth[case.mask]).all():
        raise InputIntegrityError("background truth is nonfinite inside the scoring mask")


@dataclass(frozen=True, slots=True)
class DenseOutputAdmission:
    """The central dense-output algebra's either/or admission value.

    `array` is present only when exact plain-array identity, shape, dtype and the applicable
    finiteness rule all hold. It is the harness-owned materialization of the exact plain
    return buffer. Scoring consumes this admitted object, never the unvalidated return value
    and never an abstraction-stripped conversion of it.
    """

    array: npt.NDArray[np.float32] | None
    failure_reason: str | None


def _admit_dense_output(field: Any, shape: tuple[int, ...], *,
                        oracle_scored_mask: npt.NDArray[np.bool_] | None = None
                        ) -> DenseOutputAdmission:
    """Admit exactly the registered dense output object or return a typed rejection.

    Exact-type identity is the first algebra operation. Every ndarray subclass — masked
    arrays, memmaps, matrices, user classes and hostile classes alike — is rejected before
    shape, dtype, ufunc or indexing semantics can execute. After exact type, shape and dtype
    admission, the harness materializes the plain buffer once; finiteness is validated on that
    harness-owned materialization and scoring consumes the same materialization. Ordinary
    comparators require finite values over the whole materialized buffer. Only the exact oracle
    caller may pass `oracle_scored_mask`, preserving the registered invalid-ray NaN absence
    markers outside scored support while requiring finite values at every scored position and
    no Infinity.
    """
    expected = (*shape, 2)
    if type(field) is not np.ndarray:
        return DenseOutputAdmission(None, f"invalid_flow_output_type:{type(field).__name__}")
    plain = cast(npt.NDArray[Any], field)
    if plain.shape != expected:
        return DenseOutputAdmission(
            None, f"invalid_flow_output_shape:{plain.shape}!={expected}")
    if plain.dtype != np.dtype(np.float32):
        return DenseOutputAdmission(None, f"invalid_flow_output_dtype:{plain.dtype}")
    dense = cast(npt.NDArray[np.float32], plain.copy())
    if np.isfinite(dense).all():
        return DenseOutputAdmission(dense, None)
    if (oracle_scored_mask is not None and not np.isinf(dense).any()
            and np.isfinite(dense[oracle_scored_mask]).all()):
        return DenseOutputAdmission(dense, None)
    return DenseOutputAdmission(None, "invalid_flow_output_nonfinite")


def _invalid_flow_output_reason(field: Any, shape: tuple[int, ...]) -> str | None:
    """The comparator-only admission failure reason, exposed for focused contract tests."""
    return _admit_dense_output(field, shape).failure_reason


def evaluate_estimator(estimator: EstimatorLike, case: RenderedCase) -> dict[str, Any]:
    """Evaluate one arm on isolated input copies under the central failure boundary.

    Invocation exceptions and malformed/non-finite/wrong-type outputs are counted comparator
    failures (`None` rows with reasons). Harness-owned inputs are hashed before and after the
    invocation; mutation of those canonical arrays invalidates the run rather than becoming
    pairwise-missing data.
    """
    _validate_rendered_case(case)
    before_first = _array_integrity_digest(case.first)
    before_second = _array_integrity_digest(case.second)
    first = case.first.copy()
    second = case.second.copy()
    central_reason: str | None = None
    started = time.monotonic()
    try:
        raw_field = _call(estimator, first, second)
    except Exception as error:
        raw_field = None
        central_reason = f"comparator_exception:{type(error).__name__}"
    estimator_elapsed_s = time.monotonic() - started
    if (_array_integrity_digest(case.first) != before_first
            or _array_integrity_digest(case.second) != before_second):
        raise InputIntegrityError("an estimator mutated the canonical shared input case")

    field: Flow | None = None
    if raw_field is not None:
        try:
            admission = _admit_dense_output(
                raw_field, case.first.shape,
                oracle_scored_mask=case.mask if type(estimator) is OracleFields else None)
        except Exception as error:
            admission = DenseOutputAdmission(
                None, f"output_validation_exception:{type(error).__name__}")
        if admission.failure_reason is not None:
            central_reason = admission.failure_reason
        else:
            # The admitted exact object is the scoring input. `raw_field` is not consulted
            # again, so no subclass abstraction can be validated under one algebra and then
            # stripped under another.
            field = cast(Flow, admission.array)

    true_values = case.truth[case.mask].astype(np.float64, copy=False)
    true_norms = _vector_norm2(true_values)
    true_px = _median_nonnegative_finite(true_norms)
    if not np.isfinite(true_px):
        raise InputIntegrityError("truth scoring norm is nonfinite inside the scoring mask")

    recovered_px: float | None = None
    gain: float | None = None
    endpoint_error_px: float | None = None
    if field is not None:
        try:
            estimated = field[case.mask].astype(np.float64, copy=False)
            recovered_norms = _vector_norm2(estimated)
            recovered_value = _median_nonnegative_finite(recovered_norms)
            with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                difference = estimated - true_values
                gain_value = float(np.float64(recovered_value) / np.float64(true_px))
            endpoint_norms = _vector_norm2(difference)
            endpoint_value = _mean_nonnegative_finite(endpoint_norms)
        except Exception as error:
            field = None
            central_reason = f"scoring_exception:{type(error).__name__}"
        else:
            try:
                derived = {"recovered_px": recovered_value, "gain": gain_value,
                           "endpoint_error_px": endpoint_value}
                nonfinite = [name for name, value in derived.items() if not np.isfinite(value)]
            except Exception as error:
                field = None
                central_reason = f"scoring_exception:{type(error).__name__}"
            else:
                if nonfinite:
                    field = None
                    central_reason = f"nonfinite_scoring_metric:{nonfinite[0]}"
                else:
                    recovered_px = recovered_value
                    gain = gain_value
                    endpoint_error_px = endpoint_value

    fallback_reason: str | None = None
    if field is None and central_reason is None:
        try:
            candidate_reason = getattr(estimator, "last_abstention_reason", None)
        except Exception as error:
            central_reason = f"comparator_exception:{type(error).__name__}"
        else:
            fallback_reason = candidate_reason if isinstance(candidate_reason, str) else None

    try:
        track_metrics = _track_metrics(estimator, case.truth)
    except Exception as error:
        track_metrics = None
        if isinstance(estimator, CoTrackerPair) and central_reason is None:
            central_reason = f"track_metrics_exception:{type(error).__name__}"
        if isinstance(estimator, CoTrackerPair):
            field = None
    try:
        track_metrics_finite = track_metrics is None or _json_finite(track_metrics)
    except Exception as error:
        track_metrics_finite = False
        if isinstance(estimator, CoTrackerPair) and central_reason is None:
            central_reason = f"track_metrics_exception:{type(error).__name__}"
    if track_metrics is not None and not track_metrics_finite:
        track_metrics = None
        if isinstance(estimator, CoTrackerPair) and central_reason is None:
            central_reason = "nonfinite_track_metric"
        if isinstance(estimator, CoTrackerPair):
            field = None
    track_metadata_required = fallback_reason in {
        "fewer_than_five_visible_finite_points", "nonfinite_reduced_field"}
    if (isinstance(estimator, CoTrackerPair) and track_metrics is None
            and central_reason is None and (field is not None or track_metadata_required)):
        field = None
        central_reason = "missing_or_malformed_track_metrics"
    reason_basis = central_reason or fallback_reason
    if isinstance(estimator, CoTrackerPair) and isinstance(reason_basis, str) and (
            reason_basis.startswith("runtime_failure:")
            or reason_basis.startswith("comparator_exception:")
            or reason_basis.startswith("output_validation_exception:")
            or reason_basis.startswith("scoring_exception:")
            or reason_basis.startswith("track_metrics_exception:")
            or reason_basis.startswith("nonfinite_scoring_metric:")
            or reason_basis == "nonfinite_track_metric"
            or reason_basis == "missing_or_malformed_track_metrics"
            or reason_basis.startswith("malformed_")
            or reason_basis.startswith("invalid_flow_output_")
            or reason_basis.startswith("invalid_visibility_")
            or reason_basis.startswith("invalid_tracks_")
            or reason_basis == "mismatched_or_empty_input_shape"):
        # No-output failures do not retain auxiliary metrics under the registered row schema.
        # Track-bearing adapter abstentions such as nonfinite_reduced_field still do.
        track_metrics = None

    row: dict[str, Any] = {
        "translation_m_per_pair": case.translation_m,
        "hand_displacement_px": round(true_px, 3),
        "flow_returned_none": field is None,
        "estimator_elapsed_s": round(estimator_elapsed_s, 6),
    }
    if field is None:
        row.update(recovered_px=None, gain=None, endpoint_error_px=None)
    else:
        row.update(recovered_px=round(cast(float, recovered_px), 3),
                   gain=round(cast(float, gain), 4),
                   endpoint_error_px=round(cast(float, endpoint_error_px), 4))
    if track_metrics is not None:
        row["track_metrics"] = track_metrics
        visible_metrics = track_metrics.get("visible_finite", {})
        if "median_endpoint_error_px" in visible_metrics:
            row["track_endpoint_error_px"] = visible_metrics["median_endpoint_error_px"]
    if field is None:
        row["abstention_reason"] = (reason_basis if isinstance(reason_basis, str) and reason_basis
                                    else "estimator_returned_none")
    return row


def _case_estimators(estimators: Mapping[str, EstimatorLike],
                     case: RenderedCase) -> dict[str, EstimatorLike]:
    """Registered estimator arms plus the two truth-dependent floors for exactly this case."""
    arms = dict(estimators)
    arms["zero_motion"] = ZeroMotion()
    background = _median_vector(case.background_truth, case.mask)
    arms["background_lock"] = BackgroundLock((float(background[0]), float(background[1])))
    arms["oracle"] = OracleFields([case.truth], [case.mask])
    return arms


def _spread(values: list[float]) -> dict[str, float]:
    return {"mean": round(statistics.fmean(values), 4),
            "sd": round(statistics.stdev(values), 4) if len(values) > 1 else 0.0,
            "min": round(min(values), 4), "max": round(max(values), 4)}


def _half_crossing_analysis(displacements: list[float], gains: list[float | None],
                            crossing: float | None,
                            n_abstained: int) -> tuple[float | None, str]:
    """The predeclared sweep-boundary analysis value and censoring class.

    An observed downward crossing is exact within linear interpolation. If the first measured
    gain is already below 0.5, the first tested displacement is the measurement-resolution
    boundary value (`left_boundary`). If every measured gain remains at least 0.5, the maximum
    tested displacement is a right-censored lower-bound analysis value (`right_censored`).
    Any abstention makes the seed missing for decision rules rather than imputing either side.
    These boundary values are analysis conventions, not observed crossings.
    """
    if crossing is not None:
        return crossing, "observed"
    if n_abstained or not gains or any(gain is None for gain in gains):
        return None, "missing_after_abstention"
    first_value = gains[0]
    last_value = gains[-1]
    if first_value is None or last_value is None:
        raise ValueError("unreachable: gain finiteness was established before boundary analysis")
    first = float(first_value)
    last = float(last_value)
    if first < 0.5:
        return round(displacements[0], 3), "left_boundary"
    if last >= 0.5:
        return round(displacements[-1], 3), "right_censored"
    return None, "no_interpolated_crossing"


def _seed_summary(seed: int, rows: list[dict[str, Any]]) -> dict[str, Any]:
    curve = curve_from_rows(rows, FLOOR_RATIO)
    gains = [row["gain"] for row in rows]
    displacements = [float(row["hand_displacement_px"]) for row in rows]
    crossing = _half_crossing_px(displacements, gains)
    abstained = sum(bool(row["flow_returned_none"]) for row in rows)
    analysis, censoring = _half_crossing_analysis(displacements, gains, crossing, abstained)
    return {"seed": seed, "rows": rows, "gains": gains,
            "knee_px": curve.knee_px, "collapse_px": curve.collapse_px,
            "half_crossing_px": crossing,
            "half_crossing_analysis_px": analysis,
            "half_crossing_censoring": censoring,
            "floor_gain": None if curve.floor_gain is None else round(curve.floor_gain, 4),
            "n_abstained": abstained}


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
    for key in ("knee_px", "collapse_px", "half_crossing_px", "half_crossing_analysis_px",
                "floor_gain"):
        values = [float(seed[key]) for seed in per_seed if seed[key] is not None]
        summary[key] = {"n": len(values), **(_spread(values) if values else {})}
    reason_counts: dict[str, int] = {}
    track_totals: dict[str, Any] = {
        "query_count": 0, "visible_count": 0, "finite_track_count": 0,
        "visible_finite_count": 0,
        "visible_finite_reducible_count": 0, "all_finite_reducible_count": 0,
        "visible_finite_delta_within_counts": {str(int(delta)): 0 for delta in TRACK_DELTAS_PX},
        "all_finite_delta_within_counts": {str(int(delta)): 0 for delta in TRACK_DELTAS_PX},
    }
    have_tracks = False
    for seed in per_seed:
        for row in seed["rows"]:
            reason = row.get("abstention_reason")
            if isinstance(reason, str):
                reason_counts[reason] = reason_counts.get(reason, 0) + 1
            metrics = row.get("track_metrics")
            if not isinstance(metrics, dict):
                continue
            have_tracks = True
            for key in ("query_count", "visible_count", "finite_track_count",
                        "visible_finite_count"):
                track_totals[key] += int(metrics[key])
            for section, target, count_key in (
                    ("visible_finite", "visible_finite_delta_within_counts",
                     "visible_finite_reducible_count"),
                    ("all_finite", "all_finite_delta_within_counts",
                     "all_finite_reducible_count")):
                selected = metrics.get(section, {})
                if isinstance(selected, dict):
                    track_totals[count_key] += int(selected.get("count", 0))
                    counts = selected.get("delta_within_counts", {})
                else:
                    counts = {}
                for delta, count in counts.items():
                    track_totals[target][delta] += int(count)
    elapsed = [float(row["estimator_elapsed_s"]) for seed in per_seed for row in seed["rows"]
               if isinstance(row.get("estimator_elapsed_s"), int | float)]
    if elapsed:
        summary["estimator_runtime_s"] = {
            "total": round(sum(elapsed), 6), "mean": round(statistics.fmean(elapsed), 6),
            "max": round(max(elapsed), 6), "n_cases": len(elapsed)}
    if reason_counts:
        summary["abstention_reasons"] = dict(sorted(reason_counts.items()))
    if have_tracks:
        visible_count = int(track_totals["visible_finite_reducible_count"])
        all_count = int(track_totals["all_finite_reducible_count"])
        track_totals["visible_finite_delta_accuracy_pooled"] = {
            key: round(value / visible_count, 4) if visible_count else None
            for key, value in track_totals["visible_finite_delta_within_counts"].items()}
        track_totals["all_finite_delta_accuracy_pooled"] = {
            key: round(value / all_count, 4) if all_count else None
            for key, value in track_totals["all_finite_delta_within_counts"].items()}
        summary["track_aggregate"] = track_totals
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


def _best_sparse_half_crossing_analysis(arm_payloads: Mapping[str, Mapping[str, Any]]) -> list[float | None]:
    if not KLT_ARMS:
        return []
    count = len(arm_payloads[KLT_ARMS[0]]["per_seed"])
    best: list[float | None] = []
    for index in range(count):
        values = [float(arm_payloads[name]["per_seed"][index]["half_crossing_analysis_px"])
                  for name in KLT_ARMS
                  if arm_payloads[name]["per_seed"][index]["half_crossing_analysis_px"] is not None]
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


def _gain_values_at_translation(payload: Mapping[str, Any], translation_m: float) -> list[float | None]:
    values: list[float | None] = []
    for seed in payload["per_seed"]:
        matched = [row for row in seed["rows"]
                   if float(row["translation_m_per_pair"]) == float(translation_m)]
        if len(matched) != 1:
            raise ValueError(f"expected exactly one row at {translation_m} m per seed")
        values.append(matched[0]["gain"])
    return values


def _positive_contrast_decision(contrast: Mapping[str, Any], *, require_n: int) -> dict[str, Any]:
    """Pass/fail/indeterminate status for a positive paired mean contrast."""
    if int(contrast.get("n", 0)) != require_n:
        status = "indeterminate_incomplete_pairing"
    else:
        ci = contrast.get("ci")
        if not isinstance(ci, list) or len(ci) != 2:
            status = "indeterminate_no_interval"
        elif float(ci[0]) > 0.0:
            status = "pass"
        elif float(ci[1]) <= 0.0:
            status = "fail"
        else:
            status = "indeterminate_interval_crosses_zero"
    return {"status": status, "pass": status == "pass", "contrast": dict(contrast)}


def _cotracker_retention(payload: Mapping[str, Any]) -> dict[str, Any]:
    """The registered both-level CoTracker retention decision over seeds."""
    per_seed = payload["per_seed"]
    seed_passes: list[bool] = []
    level_counts: dict[str, dict[str, int]] = {}
    for translation in HIGH_DISPLACEMENT_TRANSLATIONS_M:
        key = str(translation)
        level_counts[key] = {"valid": 0, "passed": 0, "abstained_or_below": 0}
    for seed in per_seed:
        flags: list[bool] = []
        for translation in HIGH_DISPLACEMENT_TRANSLATIONS_M:
            matched = [row for row in seed["rows"]
                       if float(row["translation_m_per_pair"]) == float(translation)]
            if len(matched) != 1:
                raise ValueError("registered retention rows are not exactly paired")
            row = matched[0]
            key = str(translation)
            passed = (not bool(row["flow_returned_none"]) and row["gain"] is not None
                      and float(row["gain"]) >= COTRACKER_RETENTION_GAIN)
            flags.append(passed)
            if row["gain"] is not None:
                level_counts[key]["valid"] += 1
            if passed:
                level_counts[key]["passed"] += 1
            else:
                level_counts[key]["abstained_or_below"] += 1
        seed_passes.append(all(flags))
    passed_count = sum(seed_passes)
    return {"threshold_gain": COTRACKER_RETENTION_GAIN,
            "translations_m": list(HIGH_DISPLACEMENT_TRANSLATIONS_M),
            "both_levels_required_per_seed": True,
            "abstentions_count_as_failures": True,
            "n_seeds": len(per_seed), "n_seeds_passing": passed_count,
            "required_passing_seeds": COTRACKER_RETENTION_MIN_SEEDS,
            "level_counts": level_counts,
            "status": "pass" if passed_count >= COTRACKER_RETENTION_MIN_SEEDS else "fail",
            "pass": passed_count >= COTRACKER_RETENTION_MIN_SEEDS}


def _floor_matched_comparison(payloads: Mapping[str, Mapping[str, Any]], arm: str,
                              translation: float) -> dict[str, Any]:
    left_values = _gain_values_at_translation(payloads[arm], translation)
    right_values = _gain_values_at_translation(payloads["background_lock"], translation)
    left, right, excluded = _finite_pair(left_values, right_values)
    contrast: dict[str, Any] = {"n_excluded_pairwise": excluded}
    if left.size >= 2:
        contrast.update(paired_bootstrap_difference(left, right))
    return contrast


def _replication_decision(heldout_values: list[float | None],
                          reference_values: list[float]) -> dict[str, Any]:
    finite = [float(value) for value in heldout_values if value is not None]
    out: dict[str, Any] = {
        "reference": {"path": "results/flow_gain_seeds.json",
                      "sha256": FARNEBACK_REFERENCE_SHA256,
                      "distribution": "farneback_by_width.960.per_seed.half_crossing_px",
                      "n": len(reference_values)},
        "equivalence_margin_px": REPLICATION_MARGIN_PX,
        "n_excluded": len(heldout_values) - len(finite),
    }
    if len(finite) >= 2:
        out["contrast"] = independent_bootstrap_difference(
            np.asarray(finite, dtype=np.float64), np.asarray(reference_values, dtype=np.float64))
        ci = out["contrast"]["ci"]
        if len(finite) != len(heldout_values):
            status = "indeterminate_incomplete_heldout_distribution"
        elif -REPLICATION_MARGIN_PX <= ci[0] and ci[1] <= REPLICATION_MARGIN_PX:
            status = "pass_equivalent_within_margin"
        elif ci[1] < -REPLICATION_MARGIN_PX or ci[0] > REPLICATION_MARGIN_PX:
            status = "fail_non_equivalent"
        else:
            status = "indeterminate_interval_crosses_margin"
    else:
        status = "indeterminate_incomplete_heldout_distribution"
    out["status"] = status
    out["pass"] = status == "pass_equivalent_within_margin"
    out["proof_of_equality"] = False
    return out


def negative_control_failures(arms: Mapping[str, Mapping[str, Any]],
                              renderers: tuple[str, ...]) -> list[str]:
    """Scorer/harness invalidations; any failure forbids interpreting arm comparisons."""
    failures: list[str] = []
    for renderer in renderers:
        for control, lower, upper, label in (
                ("oracle", 1.0 - ORACLE_TOLERANCE, 1.0 + ORACLE_TOLERANCE, "oracle"),
                ("zero_motion", -1e-12, 1e-12, "zero motion"),
                ("background_lock", FLOOR_RATIO - BACKGROUND_LOCK_TOLERANCE,
                 FLOOR_RATIO + BACKGROUND_LOCK_TOLERANCE, "background lock")):
            try:
                payload = arms[control][renderer]
            except KeyError:
                failures.append(f"{label} control missing in {renderer}")
                continue
            bad = False
            for seed in payload["per_seed"]:
                for row in seed["rows"]:
                    gain = row["gain"]
                    if gain is None or not lower <= float(gain) <= upper:
                        bad = True
                        break
                if bad:
                    break
            if bad:
                failures.append(f"{label} control failed in {renderer}")
    return failures


class RunBudgetExceeded(RuntimeError):
    """The serial run hit a predeclared invalidation budget before completion."""


def ru_maxrss_bytes(raw_value: int, platform: str = sys.platform) -> int:
    """Convert getrusage ru_maxrss to bytes across the CI operating systems."""
    if platform == "darwin":
        return raw_value
    if platform.startswith("linux"):
        return raw_value * 1024
    raise RuntimeError(f"unsupported ru_maxrss units on platform {platform}")


class RunBudget:
    """Wall-clock/RSS/new-disk stopping rule. It estimates nothing about precision."""

    def __init__(self, root: Path = ROOT) -> None:
        self.root = root
        self.start_monotonic = time.monotonic()
        self.start_wall_clock = time.time()
        self.start_free_disk = shutil.disk_usage(root).free
        self.max_rss_bytes = 0

    def check(self) -> None:
        elapsed = time.monotonic() - self.start_monotonic
        if elapsed > RUN_WALL_CLOCK_BUDGET_S:
            raise RunBudgetExceeded("wall-clock budget exceeded before completion")
        rss = ru_maxrss_bytes(int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
        self.max_rss_bytes = max(self.max_rss_bytes, rss)
        if rss > RUN_RSS_BUDGET_BYTES:
            raise RunBudgetExceeded("RSS budget exceeded before completion")
        free = shutil.disk_usage(self.root).free
        if self.start_free_disk - free > RUN_NEW_DISK_BUDGET_BYTES:
            raise RunBudgetExceeded("new-disk budget exceeded before completion")

    def readback(self) -> dict[str, Any]:
        self.check()
        return {"wall_clock_s": round(time.time() - self.start_wall_clock, 3),
                "monotonic_s": round(time.monotonic() - self.start_monotonic, 3),
                "max_rss_bytes": self.max_rss_bytes,
                "free_disk_bytes_start": self.start_free_disk,
                "free_disk_bytes_end": shutil.disk_usage(self.root).free,
                "budgets": {"wall_clock_s": RUN_WALL_CLOCK_BUDGET_S,
                            "rss_bytes": RUN_RSS_BUDGET_BYTES,
                            "new_disk_bytes": RUN_NEW_DISK_BUDGET_BYTES},
                "serial_process": True,
                "partial_resume": False}


def run_measurement(estimators: Mapping[str, EstimatorLike], *,
                    render_case: RendererFn = render_registered_case,
                    seeds: tuple[int, ...] = HELDOUT_SEEDS,
                    translations: tuple[float, ...] = TRANSLATIONS_M,
                    renderers: tuple[str, ...] = RENDERERS,
                    budget: RunBudget | None = None,
                    farneback_reference: list[float] | None = None) -> dict[str, Any]:
    """Run the registered paired measurement with the estimators and renderer injected.

    Rendering happens once per renderer/seed/translation and every arm sees the same pair.
    That shared rendering is what makes the seed pairing real rather than a comparison of two
    independently sampled textures.
    """
    if farneback_reference is None:
        farneback_reference = load_farneback_reference(ROOT)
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
                if budget is not None:
                    budget.check()
            for name, rows in rows_by_arm.items():
                arm_seed_rows[name].append(_seed_summary(seed, rows))
        by_renderer_arm[renderer] = {name: _summarise_arm(seed_rows)
                                     for name, seed_rows in arm_seed_rows.items()}

    arms: dict[str, Any] = {}
    for name in arm_names:
        arms[name] = {renderer: by_renderer_arm[renderer][name] for renderer in renderers}

    comparisons: dict[str, Any] = {}
    decisions: dict[str, Any] = {}
    for renderer in renderers:
        payloads = by_renderer_arm[renderer]
        sparse_best = _best_sparse_half_crossing_analysis(payloads)
        h1 = _comparison(payloads, "gmflow", "half_crossing_analysis_px", "raft-small")
        floor = {
            arm: {str(translation): _floor_matched_comparison(payloads, arm, translation)
                  for translation in HIGH_DISPLACEMENT_TRANSLATIONS_M}
            for arm in ("gmflow", "cotracker3")
        }
        comparisons[renderer] = {
            "gmflow_minus_raft_small_half_crossing_analysis_px": h1,
            "gmflow_minus_farneback_half_crossing_analysis_px": _comparison(
                payloads, "gmflow", "half_crossing_analysis_px", "farneback"),
            "cotracker3_minus_best_sparse_half_crossing_analysis_px": _comparison(
                payloads, "cotracker3", "half_crossing_analysis_px", right_values=sparse_best),
            "matched_gain_minus_background_lock": floor,
        }
        renderer_decisions: dict[str, Any] = {
            "cmp_h1_gmflow_over_raft_small": _positive_contrast_decision(h1, require_n=len(seeds)),
            "floor_separation": {
                arm: {
                    level: _positive_contrast_decision(contrast, require_n=len(seeds))
                    for level, contrast in levels.items()
                }
                for arm, levels in floor.items()
            },
        }
        if renderer == "v2":
            renderer_decisions["cmp_h2_cotracker3_retention"] = _cotracker_retention(
                payloads["cotracker3"])
        if renderer == "v1":
            renderer_decisions["cmp_h3_farneback_replication"] = _replication_decision(
                _metric(payloads["farneback"], "half_crossing_px"), farneback_reference)
        decisions[renderer] = renderer_decisions

    control_failures = negative_control_failures(
        {name: arms[name] for name in ("zero_motion", "background_lock", "oracle")}, renderers)
    if control_failures:
        raise RuntimeError(
            "scorer negative controls invalidated the harness before artifact write: "
            + "; ".join(control_failures))

    registered_shape = (tuple(seeds) == HELDOUT_SEEDS and tuple(renderers) == RENDERERS
                        and tuple(translations) == TRANSLATIONS_M)
    return {
        "what_this_is": WHAT_THIS_IS if registered_shape else DEV_FIXTURE_WHAT_THIS_IS,
        "heldout_tag": HELDOUT_TAG,
        "seeds": list(seeds),
        "renderers": list(renderers),
        "frame_size": [WIDTH, scaled_camera(WIDTH).height],
        "translations_m": list(translations),
        "pair_interval_s": PAIR_INTERVAL_S,
        "device": "cpu",
        "floor_ratio_expected": FLOOR_RATIO,
        "geometry": registered_geometry(),
        "bootstrap": {"B": BOOTSTRAP_B, "seed": BOOTSTRAP_SEED, "ci_level": CI_LEVEL},
        "registered_configuration": REGISTERED_CONFIGURATION,
        "decision_rules": dict(DECISION_RULES),
        "negative_controls": {"oracle_tolerance": ORACLE_TOLERANCE,
                               "zero_motion_exact_gain": 0.0,
                               "background_lock_ratio": FLOOR_RATIO,
                               "background_lock_tolerance": BACKGROUND_LOCK_TOLERANCE,
                               "passed_before_write": True},
        "arms": arms,
        "paired_comparisons": comparisons,
        "decisions": decisions,
        "failure_taxonomy": {
            key: (list(value) if isinstance(value, list) else value)
            for key, value in FAILURE_TAXONOMY.items()
        },
        "publication_completeness": {
            "all_arms_renderers_rows_abstentions_failures_together": True,
            "selective_omission_permitted": False,
        },
    }


def worktree_status_lines(root: Path = ROOT) -> list[str]:
    """Tracked or untracked non-ignored worktree drift; ignored third_party assets are inputs."""
    result = subprocess.run(_git_object_command("status", "--porcelain=v1", "--untracked-files=all"),
                            cwd=root, capture_output=True, text=True, check=False,
                            env=git_environment())
    if result.returncode != 0:
        raise RuntimeError("git worktree status cannot be verified before measurement")
    return [line for line in result.stdout.splitlines() if line]


def apply_process_budgets() -> None:
    """Apply process-level memory and wall-clock invalidation controls on the Linux runner.

    The canonical container supplies the hard memory boundary and `timeout` supplies the hard
    wall-clock boundary. This in-process timer is a second wall-clock invalidation control;
    like every Python signal it can only interrupt native extension code when control returns
    to the interpreter, so the per-case `RunBudget` check remains a cooperative backstop rather
    than a fake precision estimate.
    """
    def alarm(signum: int, frame: Any) -> None:
        raise RunBudgetExceeded("wall-clock budget signal fired before completion")

    signal.signal(signal.SIGALRM, alarm)
    signal.setitimer(signal.ITIMER_REAL, RUN_WALL_CLOCK_BUDGET_S)


def cancel_process_budget_timer() -> None:
    signal.setitimer(signal.ITIMER_REAL, 0)


def release_evidence(environ: Mapping[str, str] = os.environ) -> dict[str, str]:
    """Owner-supplied release evidence envelope, fail-closed when absent.

    These fields are provenance inputs recorded for audit. They are not cryptographic proof;
    the exact Git tag object remains the stronger local ordering evidence.
    """
    values = {
        "id": environ.get("CYCLEGRAPH_HELDOUT_RELEASE_ID", ""),
        "url": environ.get("CYCLEGRAPH_HELDOUT_RELEASE_URL", ""),
        "created_at": environ.get("CYCLEGRAPH_HELDOUT_RELEASE_CREATED_AT", ""),
    }
    if not all(values.values()):
        raise RuntimeError(
            "release evidence env CYCLEGRAPH_HELDOUT_RELEASE_ID/URL/CREATED_AT is incomplete")
    release = {**values, "source": "owner-supplied environment envelope; not independent verification"}
    if not _valid_release_evidence_schema(release):
        raise RuntimeError("release evidence env does not satisfy the registered schema")
    return release


def _exact_scalar(value: Any, expected: Any) -> bool:
    """Scalar equality with exact JSON/Python type identity; `True` is not `1`."""
    return type(value) is type(expected) and value == expected


def _exact_json_equal(value: Any, expected: Any) -> bool:
    """Total recursive equality requiring exact scalar types at every nested JSON leaf."""
    return exact_probe_json_equal(value, expected)


def artifact_seed_scan(scan: Mapping[str, Any]) -> dict[str, Any]:
    """The seed-scan manifest without the in-memory seed-value set."""
    return {key: value for key, value in scan.items() if key != "_seed_values"}



def _finite_number(value: Any) -> bool:
    """Whether a JSON numeric leaf is finite and safely representable in float64 scoring."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False
    try:
        return bool(np.isfinite(value))
    except (TypeError, ValueError, OverflowError):
        return False


def _json_exact_types(value: Any) -> bool:
    """Whether an in-memory object graph consists only of exact builtin JSON types.

    Iterative DFS keeps parser-depth hostile input total. `active` is the current object
    graph path: a repeated active container is cyclic and therefore not JSON-representable.
    `done` permits shared acyclic objects, which ordinary generated evidence may contain.
    """
    pending: list[tuple[Any, bool]] = [(value, True)]
    active_containers: set[int] = set()
    done_containers: set[int] = set()
    while pending:
        current, entering = pending.pop()
        if type(current) not in (list, dict):
            if type(current) in (str, int, float, bool) or current is None:
                continue
            return False
        marker = id(current)
        if not entering:
            active_containers.remove(marker)
            done_containers.add(marker)
            continue
        if marker in active_containers:
            return False
        if marker in done_containers:
            continue
        if type(current) is dict and not all(type(key) is str for key in current):
            return False
        active_containers.add(marker)
        pending.append((current, False))
        pending.extend(
            (child, True) for child in (
                current.values() if type(current) is dict else current))
    return True


def _json_finite(value: Any) -> bool:
    """True when every exact JSON numeric leaf is finite; bools are not numeric here."""
    if not _json_exact_types(value):
        return False
    pending: list[Any] = [value]
    done_containers: set[int] = set()
    while pending:
        current = pending.pop()
        if type(current) in (list, dict):
            marker = id(current)
            if marker in done_containers:
                continue
            done_containers.add(marker)
            pending.extend(current.values() if type(current) is dict else current)
        elif type(current) is int:
            if not _finite_number(current):
                return False
        elif type(current) is float and not np.isfinite(current):
            return False
    return True


def _valid_execution_numeric_readbacks(execution: Mapping[str, Any]) -> list[str]:
    """Typed finite nonnegative execution numeric and budget-adherence audit failures."""
    failures: list[str] = []
    budgets = execution.get("budgets")
    if not isinstance(budgets, Mapping):
        return ["execution numeric readbacks"]

    def real(key: str) -> float | None:
        value = execution.get(key)
        if type(value) is not float or not _finite_number(value):
            failures.append(f"execution {key} is not a finite nonnegative floating-point number")
            return None
        if value < 0:
            failures.append(f"execution {key} is not a finite nonnegative floating-point number")
            return None
        return value

    def integer(key: str) -> int | None:
        value = execution.get(key)
        if type(value) is not int or value < 0:
            failures.append(f"execution {key} is not a nonnegative integer byte count")
            return None
        return value

    wall = real("wall_clock_s")
    monotonic = real("monotonic_s")
    rss = integer("max_rss_bytes")
    disk_start = integer("free_disk_bytes_start")
    disk_end = integer("free_disk_bytes_end")
    if wall is not None and wall > RUN_WALL_CLOCK_BUDGET_S:
        failures.append("execution wall-clock readback exceeds the registered budget")
    if monotonic is not None and monotonic > RUN_WALL_CLOCK_BUDGET_S:
        failures.append("execution monotonic readback exceeds the registered wall-clock budget")
    if rss is not None and rss > RUN_RSS_BUDGET_BYTES:
        failures.append("execution RSS readback exceeds the registered budget")
    if disk_start is not None and disk_end is not None:
        if disk_end > disk_start:
            failures.append("execution free-disk readbacks imply negative new disk consumption")
        elif disk_start - disk_end > RUN_NEW_DISK_BUDGET_BYTES:
            failures.append("execution new-disk consumption exceeds the registered budget")
    return failures


def _git_object_type(object_sha: str, root: Path) -> str | None:
    result = subprocess.run(_git_object_command("cat-file", "-t", object_sha), cwd=root,
                            capture_output=True, text=True, check=False,
                            env=git_environment())
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def _verified_freeze_repo_provenance(
        freeze: Mapping[str, Any], registration: Mapping[str, Any],
        root: Path = ROOT) -> list[str]:
    """Repo-verifiable freeze provenance failures; shape alone is never proof.

    This verifies the object database facts available offline: the exact ref names the recorded
    annotated tag object, that object exists, its direct target is the recorded commit, the target
    commit exists, and the artifact's registration equality chain is exact. Release metadata and
    runtime readbacks are not made cryptographic by this check.
    """
    failures: list[str] = []
    object_sha = freeze.get("object_sha")
    target = freeze.get("target_commit")
    if not isinstance(object_sha, str) or not isinstance(target, str):
        return ["freeze provenance is not repo-verifiable"]
    ref = subprocess.run(_git_object_command("rev-parse", "--verify", "--quiet",
                                   f"{HELDOUT_TAG_REF}^{{tag}}"), cwd=root,
                         capture_output=True, text=True, check=False,
                         env=git_environment())
    if ref.returncode != 0 or ref.stdout.strip() != object_sha:
        failures.append("freeze tag ref existence/object binding is not repo-verifiable")
    if _git_object_type(object_sha, root) != "tag":
        failures.append("freeze object is absent or is not an annotated tag object")
    else:
        raw = subprocess.run(_git_object_command("cat-file", "-p", object_sha), cwd=root,
                             capture_output=True, check=False,
                             env=git_environment())
        headers = _parse_git_tag_headers(raw.stdout) if raw.returncode == 0 else None
        if (raw.returncode != 0 or headers is None
                or headers.get("type") != "commit" or headers.get("object") != target):
            failures.append("freeze tag object does not directly target the recorded commit")
    if _git_object_type(target, root) != "commit":
        failures.append("freeze target commit is absent from the repository")
    if (registration.get("commit") != target
            or registration.get("runner_head_commit") != target
            or registration.get("target_equals_runner_head") is not True):
        failures.append("repo-verifiable freeze/runner HEAD equality chain mismatch")
    return list(dict.fromkeys(failures))


def _valid_outcome_row(row: Any, translation: float, arm: str) -> bool:
    """One row's registered shape, abstention contract and translation position."""
    if not isinstance(row, dict):
        return False
    required = {"translation_m_per_pair", "hand_displacement_px", "flow_returned_none",
                "estimator_elapsed_s", "recovered_px", "gain", "endpoint_error_px"}
    optional = {"abstention_reason", "track_metrics", "track_endpoint_error_px"}
    if not required.issubset(row) or not set(row).issubset(required | optional):
        return False
    if arm != "cotracker3" and ({"track_metrics", "track_endpoint_error_px"} & set(row)):
        return False
    if not _exact_scalar(row["translation_m_per_pair"], translation):
        return False
    if type(row["hand_displacement_px"]) is not float or float(row["hand_displacement_px"]) <= 0:
        return False
    if not isinstance(row["flow_returned_none"], bool):
        return False
    if type(row["estimator_elapsed_s"]) is not float or float(row["estimator_elapsed_s"]) < 0:
        return False
    if row["flow_returned_none"]:
        if any(row[key] is not None for key in ("recovered_px", "gain", "endpoint_error_px")):
            return False
        if not isinstance(row.get("abstention_reason"), str) or not row["abstention_reason"]:
            return False
    else:
        if "abstention_reason" in row:
            return False
        if not all(type(row[key]) is float for key in ("recovered_px", "gain", "endpoint_error_px")):
            return False
        if float(row["recovered_px"]) < 0 or float(row["gain"]) < 0 or float(row["endpoint_error_px"]) < 0:
            return False
    if arm == "cotracker3":
        metrics = row.get("track_metrics")
        if metrics is None:
            # A runtime/malformed-output failure has no honest visibility object. Inventing
            # zero counts would conflate missing infrastructure output with observed invisibility.
            # Track-bearing CoTracker abstentions must still carry the measured visibility
            # object rather than silently dropping it.
            track_abstentions_requiring_metrics = {
                "fewer_than_five_visible_finite_points", "nonfinite_reduced_field"}
            if (not row["flow_returned_none"]
                    or row.get("abstention_reason") in track_abstentions_requiring_metrics):
                return False
        else:
            reason = row.get("abstention_reason")
            no_output_reason = (isinstance(reason, str)
                                and (reason.startswith("runtime_failure:")
                                     or reason.startswith("comparator_exception:")
                                     or reason.startswith("output_validation_exception:")
                                     or reason.startswith("scoring_exception:")
                                     or reason.startswith("track_metrics_exception:")
                                     or reason.startswith("nonfinite_scoring_metric:")
                                     or reason == "nonfinite_track_metric"
                                     or reason == "missing_or_malformed_track_metrics"
                                     or reason.startswith("malformed_")
                                     or reason.startswith("invalid_flow_output_")
                                     or reason.startswith("invalid_visibility_")
                                     or reason.startswith("invalid_tracks_")
                                     or reason == "mismatched_or_empty_input_shape"))
            if row["flow_returned_none"] and no_output_reason:
                return False
            if not isinstance(metrics, dict):
                return False
            expected_metric_keys = {
                "query_count", "visible_count", "visible_fraction", "finite_track_count",
                "visible_finite_count", "visible_finite_fraction", "visible_finite", "all_finite"}
            if set(metrics) != expected_metric_keys:
                return False
            count_keys = ("query_count", "visible_count", "finite_track_count", "visible_finite_count")
            if not all(type(metrics.get(key)) is int and metrics[key] >= 0 for key in count_keys):
                return False
            if metrics["query_count"] != 400:
                return False
            if not (metrics["visible_count"] <= 400 and metrics["finite_track_count"] <= 400
                    and metrics["visible_finite_count"] <= min(
                        metrics["visible_count"], metrics["finite_track_count"])):
                return False
            expected_fractions = {
                "visible_fraction": round(metrics["visible_count"] / 400, 4),
                "visible_finite_fraction": round(metrics["visible_finite_count"] / 400, 4),
            }
            for key, expected_fraction in expected_fractions.items():
                if not _exact_scalar(metrics.get(key), expected_fraction):
                    return False
            for section in ("visible_finite", "all_finite"):
                selected = metrics.get(section)
                if not isinstance(selected, dict) or type(selected.get("count")) is not int:
                    return False
                if selected["count"] < 0 or selected["count"] > 400:
                    return False
                if selected["count"] == 0:
                    if set(selected) != {"count"}:
                        return False
                    continue
                if set(selected) != {"count", "median_endpoint_error_px", "mean_endpoint_error_px",
                                     "delta_accuracy", "delta_within_counts"}:
                    return False
                if not all(type(selected.get(key)) is float and float(selected[key]) >= 0
                           for key in ("median_endpoint_error_px", "mean_endpoint_error_px")):
                    return False
                accuracy = selected.get("delta_accuracy")
                counts = selected.get("delta_within_counts")
                if not isinstance(accuracy, dict) or not isinstance(counts, dict):
                    return False
                expected_delta_keys = {str(int(delta)) for delta in TRACK_DELTAS_PX}
                if set(accuracy) != expected_delta_keys or set(counts) != expected_delta_keys:
                    return False
                previous = 0
                for delta in TRACK_DELTAS_PX:
                    key = str(int(delta))
                    count = counts[key]
                    if type(count) is not int or count < previous or count > selected["count"]:
                        return False
                    if not _exact_scalar(accuracy[key], round(count / selected["count"], 4)):
                        return False
                    previous = count
            raw_visible_finite_count = metrics["visible_finite_count"]
            if (metrics["visible_finite"].get("count", 0) > raw_visible_finite_count
                    or metrics["all_finite"].get("count", 0) > metrics["finite_track_count"]
                    or metrics["visible_finite"].get("count", 0)
                    > metrics["all_finite"].get("count", 0)):
                return False
            if (not row["flow_returned_none"]
                    and raw_visible_finite_count < COTRACKER_MIN_VISIBLE_POINTS):
                return False
            if (row.get("abstention_reason") == "fewer_than_five_visible_finite_points"
                    and raw_visible_finite_count >= COTRACKER_MIN_VISIBLE_POINTS):
                return False
            endpoint_count = metrics["visible_finite"].get("count", 0)
            endpoint = row.get("track_endpoint_error_px")
            if endpoint_count:
                if type(endpoint) is not float:
                    return False
                if float(endpoint) < 0:
                    return False
                median_endpoint = metrics["visible_finite"].get("median_endpoint_error_px")
                if not _exact_scalar(endpoint, median_endpoint):
                    return False
            elif "track_endpoint_error_px" in row:
                return False
    return True


def _valid_seed_payload(seed_payload: Any, seed: int, arm: str) -> bool:
    """A per-seed object's exact seed, row order, gain shape and censoring fields."""
    if not isinstance(seed_payload, dict) or not _exact_scalar(seed_payload.get("seed"), seed):
        return False
    rows = seed_payload.get("rows")
    if not isinstance(rows, list) or len(rows) != len(TRANSLATIONS_M):
        return False
    if not all(_valid_outcome_row(row, translation, arm)
               for row, translation in zip(rows, TRANSLATIONS_M, strict=True)):
        return False
    gains = [row["gain"] for row in rows]
    if seed_payload.get("gains") != gains:
        return False
    for key in ("knee_px", "collapse_px", "half_crossing_px", "half_crossing_analysis_px",
                "floor_gain"):
        if key not in seed_payload:
            return False
        value = seed_payload[key]
        if value is not None and not _finite_number(value):
            return False
    if seed_payload.get("half_crossing_censoring") not in (
            "observed", "left_boundary", "right_censored", "missing_after_abstention",
            "no_interpolated_crossing"):
        return False
    # Derived per-seed fields are not independent prose: they must regenerate exactly from
    # the row list under the registered censoring and curve functions.
    return _exact_json_equal(seed_payload, _seed_summary(seed, rows))


def _arms_rows_valid(arms: Mapping[str, Any]) -> bool:
    """Complete arm/renderer/seed/translation identity and row-shape validation."""
    if set(arms) != set(EXPECTED_OUTCOME_ARMS):
        return False
    for arm in EXPECTED_OUTCOME_ARMS:
        by_renderer = arms.get(arm)
        if not isinstance(by_renderer, dict) or set(by_renderer) != set(RENDERERS):
            return False
        for renderer in RENDERERS:
            payload = by_renderer.get(renderer)
            if not isinstance(payload, dict):
                return False
            per_seed = payload.get("per_seed")
            if not isinstance(per_seed, list) or len(per_seed) != len(HELDOUT_SEEDS):
                return False
            if not all(_valid_seed_payload(seed_payload, seed, arm)
                       for seed_payload, seed in zip(per_seed, HELDOUT_SEEDS, strict=True)):
                return False
            try:
                recomputed = _summarise_arm(per_seed)
            except ArithmeticError:
                return False
            if not _exact_json_equal(payload, recomputed):
                return False
    return True


def expected_comparisons_and_decisions(
        arms: Mapping[str, Any], farneback_reference: list[float]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Recompute the artifact's registered comparison and decision objects from its rows."""
    comparisons: dict[str, Any] = {}
    decisions: dict[str, Any] = {}
    seed_count = len(HELDOUT_SEEDS)
    for renderer in RENDERERS:
        payloads = {arm: arms[arm][renderer] for arm in EXPECTED_OUTCOME_ARMS}
        sparse_best = _best_sparse_half_crossing_analysis(payloads)
        h1 = _comparison(payloads, "gmflow", "half_crossing_analysis_px", "raft-small")
        floor = {
            arm: {str(translation): _floor_matched_comparison(payloads, arm, translation)
                  for translation in HIGH_DISPLACEMENT_TRANSLATIONS_M}
            for arm in ("gmflow", "cotracker3")
        }
        comparisons[renderer] = {
            "gmflow_minus_raft_small_half_crossing_analysis_px": h1,
            "gmflow_minus_farneback_half_crossing_analysis_px": _comparison(
                payloads, "gmflow", "half_crossing_analysis_px", "farneback"),
            "cotracker3_minus_best_sparse_half_crossing_analysis_px": _comparison(
                payloads, "cotracker3", "half_crossing_analysis_px", right_values=sparse_best),
            "matched_gain_minus_background_lock": floor,
        }
        renderer_decisions: dict[str, Any] = {
            "cmp_h1_gmflow_over_raft_small": _positive_contrast_decision(h1, require_n=seed_count),
            "floor_separation": {
                arm: {
                    level: _positive_contrast_decision(contrast, require_n=seed_count)
                    for level, contrast in levels.items()
                }
                for arm, levels in floor.items()
            },
        }
        if renderer == "v2":
            renderer_decisions["cmp_h2_cotracker3_retention"] = _cotracker_retention(
                payloads["cotracker3"])
        if renderer == "v1":
            renderer_decisions["cmp_h3_farneback_replication"] = _replication_decision(
                _metric(payloads["farneback"], "half_crossing_px"), farneback_reference)
        decisions[renderer] = renderer_decisions
    return comparisons, decisions


def _valid_seed_scan_manifest(scan: Mapping[str, Any]) -> bool:
    """Exact recursive-scan ontology, entry shape and manifest hash binding."""
    if (scan.get("schema") != "cyclegraph-heldout-seed-scan-v1"
            or scan.get("seed_key_rule") != (
                "case-insensitive ASCII key contains 'seed'; recursive JSON objects/lists")
            or scan.get("file_selection_rule") != SEED_SCAN_FILE_SELECTION_RULE
            or set(scan) != {"treeish", "schema", "seed_key_rule", "file_selection_rule",
                             "files", "malformed_json",
                             "distinct_seed_value_count", "manifest_sha256"}
            or type(scan.get("distinct_seed_value_count")) is not int
            or scan.get("distinct_seed_value_count", -1) < 0
            or "_seed_values" in scan or not _object_name(str(scan.get("treeish", "")))):
        return False
    files = scan.get("files")
    malformed = scan.get("malformed_json")
    if not isinstance(files, list) or not isinstance(malformed, list):
        return False
    for entry in files:
        if not isinstance(entry, dict):
            return False
        if set(entry) != {"path", "git_object", "sha256", "seed_value_count", "json_status"}:
            return False
        if not isinstance(entry["path"], str) or not entry["path"].startswith("results/"):
            return False
        if entry["json_status"] not in ("parsed", "malformed", "not_json"):
            return False
        if not _object_name(str(entry["git_object"])) or not _sha256_hex(str(entry["sha256"])):
            return False
        if type(entry["seed_value_count"]) is not int or entry["seed_value_count"] < 0:
            return False
    if files != sorted(files, key=lambda item: str(item["path"])):
        return False
    if not all(isinstance(path, str) for path in malformed) or malformed != sorted(malformed):
        return False
    material = {"treeish": scan.get("treeish"), "files": files, "malformed": malformed}
    expected = hashlib.sha256(json.dumps(
        material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return scan.get("manifest_sha256") == expected


def _seed_scan_repo_verification_failures(scan: Mapping[str, Any], root: Path = ROOT) -> list[str]:
    """Recompute the complete tracked scan and compare exact object-bound entries.

    Verifying only the entries supplied by an artifact permits omission or duplication. The
    audit therefore independently enumerates the recorded commit, reads each blob by its exact
    object identity, and requires canonical equality of paths, object IDs, byte hashes,
    malformed entries, counts and manifest hash. A malformed scan is failure evidence, never a
    clean tripwire.
    """
    treeish = scan.get("treeish")
    if not isinstance(treeish, str):
        return ["seed scan treeish is absent or is not a commit"]
    if _git_object_type(treeish, root) != "commit":
        return ["seed scan treeish is absent or is not a commit"]
    try:
        recomputed = artifact_seed_scan(tracked_seed_scan(root, treeish))
    except (RuntimeError, OSError, TypeError, ValueError) as error:
        return [f"seed scan cannot be recomputed from the object database: {type(error).__name__}"]
    if not _exact_json_equal(recomputed, dict(scan)):
        return ["seed scan is not the complete canonical enumeration of the recorded freeze tree"]
    if recomputed.get("malformed_json"):
        return ["seed scan contains malformed tracked JSON and fails closed"]
    return []


def _valid_release_evidence_schema(release: Any) -> bool:
    """Strict owner-release envelope shape; provenance only, never independent verification."""
    if (not isinstance(release, dict)
            or set(release) != {"id", "url", "created_at", "source"}
            or not isinstance(release["id"], str) or not release["id"].isdigit()
            or not isinstance(release["url"], str)
            or not release["url"].startswith("https://github.com/")
            or "/releases/" not in release["url"]
            or release["source"] != "owner-supplied environment envelope; not independent verification"):
        return False
    created = release["created_at"]
    if not isinstance(created, str) or not created:
        return False
    try:
        parsed = datetime.fromisoformat(created.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None


def _asset_manifest_repo_verification_failures(assets: Mapping[str, Any], root: Path = ROOT) -> list[str]:
    """Verify self-reported asset manifest readbacks against the local pinned inputs.

    Shape validation alone is not provenance. The licence-attestation decision remains an
    owner/legal envelope, but its hash, byte count and identifiers must be the exact bytes the
    runner attested, not arbitrary well-formed claims. Missing local inputs fail closed.
    """
    try:
        actual = validate_comparator_assets(root)
    except (OSError, RuntimeError, json.JSONDecodeError, TypeError, AttributeError, KeyError) as error:
        return [f"asset manifest is not locally repo/file-verifiable: {type(error).__name__}"]
    if not _exact_json_equal(assets, actual):
        return ["asset manifest does not match the locally verified pinned inputs"]
    return []


def _valid_asset_manifest_schema(assets: Any) -> bool:
    """Exact asset manifest shape and registered constants; shape alone is not provenance."""
    if (not isinstance(assets, dict)
            or set(assets) != {"schema", "fail_closed", "files", "sources",
                               "licence_attestation", "raft_checkpoint"}
            or assets.get("schema") != "cyclegraph-comparator-assets-v2"
            or assets.get("fail_closed") is not True):
        return False
    files = assets.get("files")
    sources = assets.get("sources")
    if not isinstance(files, dict) or not isinstance(sources, dict):
        return False
    if set(files) != {spec.key for spec in FILE_ASSETS}:
        return False
    for spec in FILE_ASSETS:
        entry = files.get(spec.key)
        if (not isinstance(entry, dict)
                or set(entry) != {"path", "pinned_revision", "sha256", "bytes", "licence_status"}
                or entry["path"] != str(spec.relative_path)
                or entry["pinned_revision"] != spec.upstream_revision
                or entry["sha256"] != spec.sha256
                or type(entry["bytes"]) is not int or entry["bytes"] <= 0
                or entry["licence_status"] != spec.licence_status):
            return False
    if set(sources) != set(SOURCE_ASSETS):
        return False
    for key, source_spec in SOURCE_ASSETS.items():
        entry = sources.get(key)
        evidence_key = str(source_spec["licence_evidence_key"])
        if (not isinstance(entry, dict)
                or set(entry) != {"path", "pinned_revision", "observed_revision", "licence_status",
                                  "worktree_object_binding", "licence_evidence"}
                or entry["path"] != str(source_spec["path"])
                or entry["pinned_revision"] != source_spec["commit"]
                or entry["observed_revision"] != source_spec["commit"]
                or entry["licence_status"] != source_spec["licence_status"]
                or not _exact_json_equal(entry["licence_evidence"],
                                         UPSTREAM_LICENSE_EVIDENCE[evidence_key])):
            return False
        binding = entry.get("worktree_object_binding")
        if (not isinstance(binding, dict)
                or set(binding) != {"mode", "tracked_files", "tracked_bytes"}
                or binding["mode"] != WORKTREE_OBJECT_BINDING_MODE
                or type(binding["tracked_files"]) is not int or binding["tracked_files"] <= 0
                or type(binding["tracked_bytes"]) is not int or binding["tracked_bytes"] <= 0):
            return False
    attestation = assets.get("licence_attestation")
    if (not isinstance(attestation, dict)
            or set(attestation) != {"path", "sha256", "bytes", "schema", "decision_id",
                                    "decision_date", "outcome", "scope", "evidence_hashes",
                                    "upstream_evidence", "legal_status"}
            or attestation["path"] != "third_party/licence-attestation.json"
            or not _sha256_hex(str(attestation["sha256"]))
            or type(attestation["bytes"]) is not int or attestation["bytes"] <= 0
            or attestation["schema"] != "cyclegraph-comparator-licence-attestation-v2"
            or not isinstance(attestation["decision_id"], str) or not attestation["decision_id"]
            or not isinstance(attestation["decision_date"], str) or not attestation["decision_date"]
            or attestation["outcome"] != LICENCE_OUTCOME
            or not _exact_json_equal(attestation["scope"], LICENCE_SCOPE)
            or not _exact_json_equal(attestation["upstream_evidence"], UPSTREAM_LICENSE_EVIDENCE)
            or attestation["legal_status"] != (
                "owner attestation envelope only; legal status is not resolved by the harness")):
        return False
    evidence_hashes = attestation.get("evidence_hashes")
    if (not isinstance(evidence_hashes, dict)
            or set(evidence_hashes) != {"decision_evidence_sha256", "attribution_evidence_sha256"}
            or not all(_sha256_hex(value) for value in evidence_hashes.values())):
        return False
    raft = assets.get("raft_checkpoint")
    return (isinstance(raft, dict)
            and set(raft) == {"name", "registered_sha256", "verification"}
            and raft["name"] == RAFT_CHECKPOINT_NAME
            and raft["registered_sha256"] == RAFT_CHECKPOINT_SHA256
            and raft["verification"] == (
                "before torchvision construction, against the local cache bytes, with post-construction readback"))


def _raft_preconstruction_verification_failures(preconstruction: Mapping[str, Any]) -> list[str]:
    """Verify the artifact's pre-construction RAFT checkpoint object when shape already passed.

    The audit is intentionally fail-closed when the exact local cache bytes are unavailable:
    a static registered-hash stanza is not evidence that the bytes used before model
    construction still exist for inspection. This helper does not import torch; it verifies
    the artifact-recorded cache path as a regular local file.
    """
    try:
        checkpoint_path = Path(str(preconstruction["path"]))
        boundary = (checkpoint_path.parent.parent
                    if checkpoint_path.parent.name == "checkpoints" else checkpoint_path.parent)
        actual, size = sha256_file(checkpoint_path, symlink_boundary=boundary)
    except (OSError, RuntimeError) as error:
        return [f"raft preconstruction checkpoint is not locally verifiable: {type(error).__name__}"]
    if actual != preconstruction.get("sha256") or size != preconstruction.get("bytes"):
        return ["raft preconstruction checkpoint bytes do not match the artifact evidence"]
    return []


def _valid_registration_binding(registration: Any) -> bool:
    """The artifact's exact commit-binding object."""
    if (not isinstance(registration, dict)
            or set(registration) != {"schema", "commit", "runner_head_commit",
                                     "target_equals_runner_head", "rule"}
            or registration.get("schema") != REGISTRATION_BINDING_SCHEMA
            or registration.get("rule") != REGISTRATION_BINDING_RULE
            or registration.get("target_equals_runner_head") is not True):
        return False
    commit = registration.get("commit")
    head = registration.get("runner_head_commit")
    return (_object_name(commit) and _object_name(head) and commit == head)


def check_artifact(payload: Any) -> list[str]:
    """Strict schema plus locally verifiable-provenance audit for the outcome artifact.

    This checker binds row identity/order and abstention shape, recomputes registered
    comparisons and decisions from those rows, verifies finite typed execution readbacks and
    budgets, and verifies freeze Git objects plus pinned local asset bytes where the repository
    and inputs make that possible. Release metadata, licence-decision identifiers and runtime
    readbacks remain self-reported envelope evidence: shape validation never upgrades them to
    cryptographic or external proof. It is still an audit of one artifact, never measurement
    evidence by itself.
    """
    failures: list[str] = []
    if not isinstance(payload, dict):
        return ["artifact payload is not a JSON object"]
    if not _json_exact_types(payload):
        return ["artifact payload contains nonfinite or non-JSON numeric values"]
    if not _json_finite(payload):
        failures.append("artifact payload contains nonfinite or non-JSON numeric values")
    expected_top_level = {
        "what_this_is", "heldout_tag", "seeds", "renderers", "frame_size",
        "translations_m", "pair_interval_s", "device", "floor_ratio_expected",
        "geometry", "bootstrap", "registered_configuration", "decision_rules",
        "negative_controls", "arms", "paired_comparisons", "decisions",
        "failure_taxonomy", "publication_completeness", "freeze", "registration",
        "release", "seed_scan", "asset_manifest", "numerical_runtime", "execution",
        "instrument_only_nonclaims",
    }
    if set(payload) != expected_top_level:
        failures.append("top-level schema keys")
    if payload.get("what_this_is") != WHAT_THIS_IS:
        failures.append("what_this_is")
    if payload.get("heldout_tag") != HELDOUT_TAG:
        failures.append("heldout_tag")
    if not _exact_json_equal(payload.get("seeds"), list(HELDOUT_SEEDS)):
        failures.append("seeds")
    if not _exact_json_equal(payload.get("renderers"), list(RENDERERS)):
        failures.append("renderers")
    if not _exact_json_equal(payload.get("frame_size"), [WIDTH, scaled_camera(WIDTH).height]):
        failures.append("frame size")
    if not _exact_json_equal(payload.get("translations_m"), list(TRANSLATIONS_M)):
        failures.append("translations")
    if not _exact_scalar(payload.get("pair_interval_s"), PAIR_INTERVAL_S):
        failures.append("pair interval")
    if payload.get("device") != "cpu":
        failures.append("device")
    if not _exact_scalar(payload.get("floor_ratio_expected"), FLOOR_RATIO):
        failures.append("floor ratio")
    if not _exact_json_equal(payload.get("geometry"), registered_geometry()):
        failures.append("geometry provenance")
    if not _exact_json_equal(payload.get("bootstrap"), {"B": BOOTSTRAP_B, "seed": BOOTSTRAP_SEED,
                                                        "ci_level": CI_LEVEL}):
        failures.append("bootstrap registration")
    for key in ("arms", "paired_comparisons", "decisions", "decision_rules",
                "registered_configuration", "asset_manifest", "numerical_runtime",
                "execution", "release", "seed_scan", "negative_controls",
                "failure_taxonomy", "publication_completeness", "registration"):
        if not isinstance(payload.get(key), dict) or not payload[key]:
            failures.append(key)

    freeze = payload.get("freeze")
    if (not isinstance(freeze, dict) or set(freeze) != {"ref", "object_sha", "target_commit"}
            or freeze.get("ref") != HELDOUT_TAG_REF
            or not _object_name(freeze.get("object_sha"))
            or not _object_name(freeze.get("target_commit"))):
        failures.append("freeze")
    registration = payload.get("registration")
    if not _valid_registration_binding(registration):
        failures.append("registration commit binding")
    elif (not isinstance(freeze, dict)
          or cast(dict[str, Any], registration).get("commit") != freeze.get("target_commit")):
        failures.append("freeze-registration target mismatch")
    elif isinstance(freeze, dict):
        failures.extend(_verified_freeze_repo_provenance(
            cast(dict[str, Any], freeze), cast(dict[str, Any], registration), ROOT))
    if not _valid_release_evidence_schema(payload.get("release")):
        failures.append("release evidence")

    if not _valid_asset_manifest_schema(payload.get("asset_manifest")):
        failures.append("asset manifest schema/provenance")
    elif isinstance(payload.get("asset_manifest"), dict):
        failures.extend(_asset_manifest_repo_verification_failures(
            cast(dict[str, Any], payload["asset_manifest"]), ROOT))

    scan = payload.get("seed_scan")
    if not isinstance(scan, dict) or not _valid_seed_scan_manifest(scan):
        failures.append("seed scan schema/manifest")
    else:
        if not isinstance(freeze, dict) or scan.get("treeish") != freeze.get("target_commit"):
            failures.append("seed scan-freeze commit binding")
        failures.extend(_seed_scan_repo_verification_failures(scan, ROOT))

    execution = payload.get("execution")
    expected_execution_keys = {
        "wall_clock_s", "monotonic_s", "max_rss_bytes", "free_disk_bytes_start",
        "free_disk_bytes_end", "budgets", "serial_process", "partial_resume", "status",
        "inference_started", "atomic_write_after_completion", "partial_outcome_inspection",
        "infrastructure_failure_invalidates_run", "post_inference_failed_attempt_barrier",
    }
    if (not isinstance(execution, dict) or set(execution) != expected_execution_keys
            or execution.get("status") != "complete"
            or execution.get("partial_resume") is not False
            or execution.get("serial_process") is not True
            or execution.get("inference_started") is not True
            or execution.get("atomic_write_after_completion") is not True
            or execution.get("partial_outcome_inspection") is not False
            or execution.get("infrastructure_failure_invalidates_run") is not True):
        failures.append("execution completion")
    elif execution.get("post_inference_failed_attempt_barrier") != (
            "owner-governance enforcement; local machinery cannot prove a failed process never began inference"):
        failures.append("failed-attempt governance boundary")
    if isinstance(execution, dict):
        budgets = execution.get("budgets")
        if (not isinstance(budgets, dict)
                or set(budgets) != {"wall_clock_s", "rss_bytes", "new_disk_bytes"}
                or not _exact_scalar(budgets.get("wall_clock_s"), RUN_WALL_CLOCK_BUDGET_S)
                or not _exact_scalar(budgets.get("rss_bytes"), RUN_RSS_BUDGET_BYTES)
                or not _exact_scalar(budgets.get("new_disk_bytes"), RUN_NEW_DISK_BUDGET_BYTES)):
            failures.append("run budgets")
        else:
            failures.extend(_valid_execution_numeric_readbacks(execution))

    controls = payload.get("negative_controls")
    if (not isinstance(controls, dict)
            or set(controls) != {"oracle_tolerance", "zero_motion_exact_gain",
                                 "background_lock_ratio", "background_lock_tolerance",
                                 "passed_before_write"}
            or not _exact_scalar(controls.get("oracle_tolerance"), ORACLE_TOLERANCE)
            or not _exact_scalar(controls.get("zero_motion_exact_gain"), 0.0)
            or not _exact_scalar(controls.get("background_lock_ratio"), FLOOR_RATIO)
            or not _exact_scalar(controls.get("background_lock_tolerance"), BACKGROUND_LOCK_TOLERANCE)
            or controls.get("passed_before_write") is not True):
        failures.append("negative controls")
    completeness = payload.get("publication_completeness")
    if (not isinstance(completeness, dict)
            or set(completeness) != {"all_arms_renderers_rows_abstentions_failures_together",
                                     "selective_omission_permitted"}
            or completeness.get("all_arms_renderers_rows_abstentions_failures_together") is not True
            or completeness.get("selective_omission_permitted") is not False):
        failures.append("publication completeness")

    arms = payload.get("arms")
    if not isinstance(arms, dict) or not _arms_rows_valid(arms):
        failures.append("row-level seeds/translations/order/gains/abstention shape")
    else:
        control_failures = negative_control_failures(
            {name: arms[name] for name in ("zero_motion", "background_lock", "oracle")}, RENDERERS)
        if control_failures:
            failures.append("row-level negative-control gains")
        try:
            reference = load_farneback_reference(ROOT)
            expected_comparisons, expected_decisions = expected_comparisons_and_decisions(
                arms, reference)
            if not _exact_json_equal(payload.get("paired_comparisons"), expected_comparisons):
                failures.append("renderer comparisons do not recompute from rows")
            if not _exact_json_equal(payload.get("decisions"), expected_decisions):
                failures.append("renderer decisions do not recompute from rows")
        except (KeyError, TypeError, ValueError, RuntimeError, OSError, json.JSONDecodeError,
                ArithmeticError) as error:
            failures.append(f"renderer comparison audit error: {type(error).__name__}")

    config = payload.get("registered_configuration")
    if not isinstance(config, dict) or not _exact_json_equal(config, REGISTERED_CONFIGURATION):
        failures.append("registered configuration")
    if not _exact_json_equal(payload.get("decision_rules"), DECISION_RULES):
        failures.append("decision rules")
    if not _exact_json_equal(payload.get("failure_taxonomy"), FAILURE_TAXONOMY):
        failures.append("failure taxonomy")

    runtime = payload.get("numerical_runtime")
    if not isinstance(runtime, dict):
        failures.append("numerical runtime")
    else:
        expected_runtime_keys = {
            "contract", "numeric_probe_pre_measurement", "cpu",
            "numeric_probe_pre_artifact_write", "numeric_probe_torch_pre_artifact_write",
            "torch_num_threads", "torch_num_interop_threads", "torch_deterministic_algorithms",
            "model_provenance", "cross_host_byte_equality_claimed",
        }
        if set(runtime) != expected_runtime_keys:
            failures.append("numerical runtime keys")
        if not _exact_json_equal(runtime.get("contract"), expected_canonical_numeric_contract()):
            failures.append("canonical runtime contract")
        if not _exact_scalar(runtime.get("torch_num_threads"), CANONICAL_TORCH_THREADS):
            failures.append("torch intraop thread count")
        if not _exact_scalar(runtime.get("torch_num_interop_threads"), CANONICAL_TORCH_THREADS):
            failures.append("torch interop thread count")
        if runtime.get("torch_deterministic_algorithms") is not True:
            failures.append("torch deterministic algorithms")
        cpu = runtime.get("cpu")
        if (not isinstance(cpu, dict) or set(cpu) != {
                "model_name", "flag_count", "x86_64_v2_baseline_checked"}
                or not isinstance(cpu.get("model_name"), str) or not cpu.get("model_name")
                or type(cpu.get("flag_count")) is not int
                or cpu.get("flag_count", 0) <= 0
                or cpu.get("x86_64_v2_baseline_checked") is not True):
            failures.append("cpu provenance")
        try:
            if not _exact_json_equal(runtime.get("numeric_probe_pre_measurement"), expected_probe_manifest(ROOT)):
                failures.append("pre-measurement probe schema/hashes")
            if not _exact_json_equal(runtime.get("numeric_probe_pre_artifact_write"), expected_probe_manifest(ROOT)):
                failures.append("pre-write probe schema/hashes")
            if not _exact_json_equal(runtime.get("numeric_probe_torch_pre_artifact_write"),
                                     expected_probe_manifest(ROOT, torch_only=True)):
                failures.append("torch probe schema/hashes")
        except (OSError, RuntimeError, ValueError, TypeError) as error:
            failures.append(f"probe contract audit error: {type(error).__name__}")
        if runtime.get("cross_host_byte_equality_claimed") is not False:
            failures.append("cross-host nonclaim")
        model_provenance = runtime.get("model_provenance")
        if (not isinstance(model_provenance, dict)
                or set(model_provenance) != {
                    "raft_small", "package_versions", "models_constructed_before_inference"}):
            failures.append("model provenance")
        else:
            raft = model_provenance.get("raft_small", {})
            expected_raft_keys = {
                "torch_version", "weights_sha256", "torch_num_threads",
                "torch_num_interop_threads", "torch_deterministic_algorithms",
                "numeric_probe_torch", "preconstruction_checkpoint"}
            if not isinstance(raft, dict) or set(raft) != expected_raft_keys:
                failures.append("raft provenance keys")
            elif raft.get("weights_sha256") != RAFT_CHECKPOINT_SHA256:
                failures.append("raft checkpoint hash")
            elif raft.get("torch_version") != CANONICAL_PACKAGE_VERSIONS["torch"]:
                failures.append("raft torch version")
            elif (not _exact_scalar(raft.get("torch_num_threads"), CANONICAL_TORCH_THREADS)
                    or not _exact_scalar(raft.get("torch_num_interop_threads"), CANONICAL_TORCH_THREADS)
                    or raft.get("torch_deterministic_algorithms") is not True):
                failures.append("raft runtime readback")
            else:
                preconstruction = raft.get("preconstruction_checkpoint")
                if (not isinstance(preconstruction, dict)
                        or set(preconstruction) != {"path", "sha256", "bytes",
                                                    "verified_before_model_construction"}
                        or not isinstance(preconstruction["path"], str)
                        or Path(str(preconstruction["path"])).name != RAFT_CHECKPOINT_NAME
                        or preconstruction["sha256"] != RAFT_CHECKPOINT_SHA256
                        or not _exact_scalar(preconstruction["bytes"], RAFT_CHECKPOINT_BYTES)
                        or preconstruction["verified_before_model_construction"] is not True):
                    failures.append("raft preconstruction checkpoint evidence")
                else:
                    failures.extend(_raft_preconstruction_verification_failures(preconstruction))
                try:
                    if not _exact_json_equal(raft.get("numeric_probe_torch"),
                                             expected_probe_manifest(ROOT, torch_only=True)):
                        failures.append("raft pre-inference torch probe")
                except (OSError, RuntimeError, ValueError, TypeError):
                    failures.append("raft pre-inference torch probe")
            if model_provenance.get("models_constructed_before_inference") is not True:
                failures.append("pre-inference construction")
            versions = model_provenance.get("package_versions")
            if versions != CANONICAL_PACKAGE_VERSIONS:
                failures.append("package versions")

    nonclaims = payload.get("instrument_only_nonclaims")
    if (not isinstance(nonclaims, dict)
            or set(nonclaims) != {"exposure_evidence", "factory_corpus_used",
                                  "worker_or_factory_measured", "static_camera_moving_hand_claimed",
                                  "arbitrary_host_byte_portability_claimed"}
            or nonclaims.get("exposure_evidence") is not False
            or nonclaims.get("factory_corpus_used") is not False
            or nonclaims.get("worker_or_factory_measured") is not False
            or nonclaims.get("static_camera_moving_hand_claimed") is not False
            or nonclaims.get("arbitrary_host_byte_portability_claimed") is not False):
        failures.append("instrument-only nonclaims")
    return list(dict.fromkeys(failures))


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
        try:
            artifact_payload = strict_json_loads_file(out)
        except StrictJsonError as error:
            print(f"REFUSING: artifact is not strict duplicate-free JSON: {error}", file=sys.stderr)
            return 1
        failures = check_artifact(artifact_payload)
        if failures:
            print(f"REFUSING: artifact fails schema fields: {', '.join(failures)}",
                  file=sys.stderr)
            return 1
        print(f"prior-methods artifact schema and locally verifiable provenance pass: {out}")
        return 0

    freeze = heldout_freeze_tag()
    if freeze is None:
        print(f"REFUSING: exact annotated tag ref {HELDOUT_TAG_REF} targeting the runner "
              "HEAD commit does not exist. The held-out comparator measurement cannot be run "
              "before the owner-authorized freeze.",
              file=sys.stderr)
        return 2
    if out.exists():
        print(f"REFUSING: outcome path {out} already exists; the registered measurement has "
              "no partial-resume or overwrite semantics", file=sys.stderr)
        return 2

    budget = RunBudget(ROOT)
    try:
        scan = tracked_seed_scan(treeish=freeze["target_commit"])
        if scan.get("malformed_json"):
            print("REFUSING: tracked-result JSON at the freeze target is malformed, duplicate-keyed, "
                  "or unreadable; the contamination tripwire fails closed", file=sys.stderr)
            return 2
        scan_values = scan.get("_seed_values", set())
        overlap = scan_values & set(HELDOUT_SEEDS) if isinstance(scan_values, set) else set()
        if overlap:
            print(f"REFUSING: {len(overlap)} held-out seeds already occur in tracked results "
                  "at the freeze target; no identifier or seed value is printed", file=sys.stderr)
            return 2
        dirty = worktree_status_lines(ROOT)
        if dirty:
            raise RuntimeError(
                f"worktree has {len(dirty)} non-ignored dirty/untracked paths before measurement")
        release = release_evidence()
        runtime_pre = prepare_canonical_runtime()
        asset_manifest = validate_comparator_assets(ROOT)
        apply_process_budgets()
        try:
            estimators, model_provenance = load_registered_estimators_with_provenance(device="cpu")
            payload = run_measurement(estimators, budget=budget)
            runtime_post = finish_canonical_runtime()
        finally:
            cancel_process_budget_timer()
        execution = budget.readback()
        execution.update({
            "status": "complete",
            "inference_started": True,
            "atomic_write_after_completion": True,
            "partial_outcome_inspection": False,
            "infrastructure_failure_invalidates_run": True,
            "post_inference_failed_attempt_barrier": (
                "owner-governance enforcement; local machinery cannot prove a failed process "
                "never began inference"),
        })
        payload["freeze"] = freeze
        payload["registration"] = {
            "schema": REGISTRATION_BINDING_SCHEMA,
            "commit": freeze["target_commit"],
            "runner_head_commit": git_head_commit(ROOT),
            "target_equals_runner_head": True,
            "rule": REGISTRATION_BINDING_RULE,
        }
        payload["release"] = release
        payload["seed_scan"] = artifact_seed_scan(scan)
        payload["asset_manifest"] = asset_manifest
        payload["numerical_runtime"] = {
            **runtime_pre,
            **runtime_post,
            "model_provenance": model_provenance,
            "cross_host_byte_equality_claimed": False,
        }
        payload["execution"] = execution
        payload["instrument_only_nonclaims"] = {
            "exposure_evidence": False,
            "factory_corpus_used": False,
            "worker_or_factory_measured": False,
            "static_camera_moving_hand_claimed": False,
            "arbitrary_host_byte_portability_claimed": False,
        }
    except (FileNotFoundError, ImportError, RuntimeError, ValueError, OSError, MemoryError) as error:
        print(f"FAILED: comparator preconditions or execution failed after the freeze gate: "
              f"{error}", file=sys.stderr)
        return 1
    admission_failures = check_artifact(payload)
    if admission_failures:
        print(f"FAILED: complete artifact failed schema/provenance audit before write-once "
              f"admission: {', '.join(admission_failures)}", file=sys.stderr)
        return 1
    try:
        serialized = json.dumps(payload, indent=1, allow_nan=False) + "\n"
    except (TypeError, ValueError) as error:
        print(f"FAILED: artifact is not finite canonical JSON before write-once admission: {error}",
              file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        atomic_write_text_once(out, serialized)
    except FileExistsError as error:
        print(f"REFUSING: {error}; no overwrite or replacement admission occurred",
              file=sys.stderr)
        return 2
    except OSError as error:
        print(f"FAILED: write-once admission failed without publishing a partial outcome: {error}",
              file=sys.stderr)
        return 1
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
