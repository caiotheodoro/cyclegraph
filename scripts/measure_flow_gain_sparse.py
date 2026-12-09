"""Sparse and template trackers in the flow-gain harness: does the paper's advice survive it?

**Post hoc** (`docs/DECISIONS.md` D086). The deposited paper's third practical rule advised
sparse keypoint tracking over box-median dense flow at large inter-frame hand displacement.
No sparse arm had been measured when that was written. This measures one family of them --
pyramidal Lucas-Kanade on corners inside the hand box, reduced to a median vector -- and a
whole-box normalised cross-correlation template, in the same sweep the dense arms ran.

Arms, all at 960x540 on the published nine translations, the clip's own frame interval:

  farneback            the published dense arm, re-run as the reference. Its gains must match
                       `results/flow_gain_seeds.json` for the same seeds to the last stored
                       digit or this script exits 1; any difference is written to the artifact.
  klt_w21_l4           OpenCV pyramidal LK, 21 px window, 4 pyramid levels above the base
  klt_w21_l4_fb        the same, keeping a point only if tracking it back returns within 1 px
  klt_w41_l5           41 px window, 5 levels
  klt_w41_l5_fb        the same with the forward-backward check
  template_ncc         the box interior as one template, normalised cross-correlation

A tracker with fewer than `MIN_POINTS` surviving points returns None, which the harness
records as an abstention and not as a gain. An abstention is a loud failure; a gain near the
depth ratio is the silent one this repository is about.

**What this renderer can and cannot say about an object tracker.** The "hand" is a fixed
image-space window whose content moves; it is not an object that travels and occludes. A
feature that starts inside the box and moves past its edge has no correspondence in the
second frame. So at a displacement d only the features in the trailing (box width - d) of the
box can be tracked correctly, and beyond the box width none can. The template arm is reported
for that reason and its gains are not a statement about template trackers in general.

The verdict is computed by a rule fixed before the 20-seed run
(`VERDICT_RULE`), not chosen after reading the table.

Writes `results/flow_gain_sparse.json`. No corpus, no token, no GPU; about fifteen minutes.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import numpy.typing as npt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from artifact_io import atomic_write_text  # noqa: E402

from cyclegraph.signal.flow_farneback import FarnebackFlow  # noqa: E402
from cyclegraph.signal.gain import TRANSLATIONS_M, scaled_camera, sweep  # noqa: E402
from cyclegraph.signal.synthetic import (  # noqa: E402
    BACKGROUND_DISTANCE_M,
    HAND_DISTANCE_M,
    hand_box_for,
)

WIDTH = 960
PAIR_INTERVAL_S = 1.0 / 30.0
FLOOR_RATIO = HAND_DISTANCE_M / BACKGROUND_DISTANCE_M
MIN_POINTS = 5
MAX_CORNERS = 200
FB_TOLERANCE_PX = 1.0
BOX_MARGIN_PX = 4
TEMPLATE_MARGIN_PX = 8
TEMPLATE_SEARCH_PX = 200

# The rule, fixed in the refinement plan before the 20-seed run. Indices are into the nine
# published translations: 4 is the 45.5 px point, 0..5 run through the 68.0 px point.
VERDICT_AT_INDEX = 4
VERDICT_THROUGH_INDEX = 5
VERDICT_RULE = (
    "Over the KLT arms only. If every KLT arm has mean gain below 0.5 at the 45.5 px point: "
    "'collapses'. If any KLT arm has gain at or above 0.9 at every point through 68.0 px on "
    "at least 90% of seeds (an abstention counts as not above): 'candidate'. Otherwise "
    "'mixed'. Means are over seeds that returned a gain."
)

Image = npt.NDArray[np.uint8]
Field = npt.NDArray[np.float32]
Tracker = Callable[[Image, Image], "Field | None"]


def _box() -> tuple[int, int, int, int]:
    b = hand_box_for(scaled_camera(WIDTH))
    return (int(np.floor(b.x)), int(np.floor(b.y)),
            int(np.ceil(b.x + b.width)), int(np.ceil(b.y + b.height)))


def _constant_field(vec: npt.NDArray[Any], shape: tuple[int, ...]) -> Field:
    """The harness takes a dense field and reads its median inside the box. A sparse tracker
    reports one vector, so the field is that vector everywhere."""
    field: Field = np.zeros((shape[0], shape[1], 2), dtype=np.float32)
    field[..., 0] = float(vec[0])
    field[..., 1] = float(vec[1])
    return field


def make_klt(win: int, levels: int, forward_backward: bool) -> Tracker:
    x0, y0, x1, y1 = _box()

    def klt(first: Image, second: Image) -> Field | None:
        mask = np.zeros_like(first)
        mask[y0 + BOX_MARGIN_PX:y1 - BOX_MARGIN_PX, x0 + BOX_MARGIN_PX:x1 - BOX_MARGIN_PX] = 255
        p = cv2.goodFeaturesToTrack(first, MAX_CORNERS, 0.01, 4, mask=mask)
        if p is None:
            return None
        q, status, _ = cv2.calcOpticalFlowPyrLK(first, second, p, None,
                                                winSize=(win, win), maxLevel=levels)
        ok = status.ravel() == 1
        if forward_backward:
            back, status_b, _ = cv2.calcOpticalFlowPyrLK(second, first, q, None,
                                                         winSize=(win, win), maxLevel=levels)
            drift = np.linalg.norm((back - p).reshape(-1, 2), axis=1)
            ok &= (status_b.ravel() == 1) & (drift <= FB_TOLERANCE_PX)
        if int(ok.sum()) < MIN_POINTS:
            return None
        return _constant_field(np.median((q - p).reshape(-1, 2)[ok], axis=0), first.shape)

    return klt


def template_ncc(first: Image, second: Image) -> Field | None:
    x0, y0, x1, y1 = _box()
    m, s = TEMPLATE_MARGIN_PX, TEMPLATE_SEARCH_PX
    patch = first[y0 + m:y1 - m, x0 + m:x1 - m]
    sx0, sx1 = max(0, x0 + m - s), min(first.shape[1], x1 - m + s)
    sy0, sy1 = max(0, y0 + m - s), min(first.shape[0], y1 - m + s)
    score = cv2.matchTemplate(second[sy0:sy1, sx0:sx1], patch, cv2.TM_CCOEFF_NORMED)
    _, _, _, loc = cv2.minMaxLoc(score)
    return _constant_field(np.array([sx0 + loc[0] - (x0 + m), sy0 + loc[1] - (y0 + m)]),
                           first.shape)


def arms() -> dict[str, Any]:
    return {
        "farneback": FarnebackFlow(),
        "klt_w21_l4": make_klt(21, 4, False),
        "klt_w21_l4_fb": make_klt(21, 4, True),
        "klt_w41_l5": make_klt(41, 5, False),
        "klt_w41_l5_fb": make_klt(41, 5, True),
        "template_ncc": template_ncc,
    }


KLT_ARMS = ("klt_w21_l4", "klt_w21_l4_fb", "klt_w41_l5", "klt_w41_l5_fb")


def seed_row(estimator: Any, seed: int) -> dict[str, Any]:
    """One seed of one arm: the nine gains (None where the tracker abstained)."""
    scale = sweep(WIDTH, estimator, PAIR_INTERVAL_S, translations_m=TRANSLATIONS_M, seed=seed)
    return {"seed": seed, "gains": [r["gain"] for r in scale["rows"]],
            "displacements_px": [r["hand_displacement_px"] for r in scale["rows"]]}


def summarise(per_seed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    columns = []
    for i, d in enumerate(per_seed[0]["displacements_px"]):
        gains = [s["gains"][i] for s in per_seed if s["gains"][i] is not None]
        col: dict[str, Any] = {"hand_displacement_px": d,
                               "n_abstained": len(per_seed) - len(gains),
                               "n_gain_at_or_above_0.9": sum(g >= 0.9 for g in gains)}
        if gains:
            col.update(mean=round(statistics.fmean(gains), 4),
                       sd=round(statistics.stdev(gains), 4) if len(gains) > 1 else 0.0,
                       min=round(min(gains), 4), max=round(max(gains), 4))
        columns.append(col)
    return columns


def verdict(arm_payloads: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """`VERDICT_RULE`, applied. Returns the label and the figures it was read from."""
    evidence: dict[str, Any] = {}
    all_collapse = True
    any_candidate = False
    for name in KLT_ARMS:
        payload = arm_payloads[name]
        mean_at = payload["by_displacement"][VERDICT_AT_INDEX].get("mean")
        n = len(payload["per_seed"])
        holds = sum(
            all(g is not None and g >= 0.9 for g in s["gains"][:VERDICT_THROUGH_INDEX + 1])
            for s in payload["per_seed"])
        evidence[name] = {"mean_gain_at_45px": mean_at,
                          "seeds_at_or_above_0.9_through_68px": holds, "n_seeds": n}
        if mean_at is None or mean_at >= 0.5:
            all_collapse = False
        if holds >= 0.9 * n:
            any_candidate = True
    label = "collapses" if all_collapse else ("candidate" if any_candidate else "mixed")
    return {"rule": VERDICT_RULE, "label": label, "evidence": evidence}


# Gains are stored to four decimals. Between machines the Farneback arm has been seen to
# differ by one unit in the last place on one value in 180 (docs/DECISIONS.md D086), so the
# reference is held to that and the difference is written into the artifact, not hidden.
REFERENCE_TOLERANCE = 0.00015


def _check_reference(farneback_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The Farneback arm here against the published seeds artifact. A difference beyond the
    last stored digit means this script is not running the sweep the paper ran, and nothing
    else it writes is comparable."""
    published = json.loads((ROOT / "results" / "flow_gain_seeds.json").read_text())
    by_seed = {s["seed"]: s["gains"]
               for s in published["farneback_by_width"][str(WIDTH)]["per_seed"]}
    compared = 0
    differing: list[dict[str, Any]] = []
    worst = 0.0
    for row in farneback_rows:
        theirs = by_seed.get(row["seed"])
        if theirs is None:
            continue
        for i, (ours, ref) in enumerate(zip(row["gains"], theirs, strict=True)):
            compared += 1
            if ours == ref:
                continue
            gap = float("inf") if ours is None or ref is None else abs(ours - ref)
            worst = max(worst, gap)
            differing.append({"seed": row["seed"], "index": i, "here": ours, "published": ref})
    within = worst <= REFERENCE_TOLERANCE
    return {"source": "results/flow_gain_seeds.json", "values_compared": compared,
            "values_differing": len(differing),
            "max_abs_difference": round(worst, 6) if within else None,
            "tolerance": REFERENCE_TOLERANCE, "differing": differing,
            "within_tolerance": within}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seeds", type=int, default=20, help="texture seeds, 0..n-1")
    p.add_argument("--out", default="results/flow_gain_sparse.json")
    args = p.parse_args(argv)

    seeds = list(range(args.seeds))
    payloads: dict[str, dict[str, Any]] = {}
    for name, estimator in arms().items():
        per_seed = [seed_row(estimator, s) for s in seeds]
        payloads[name] = {"by_displacement": summarise(per_seed),
                          "per_seed": [{"seed": s["seed"], "gains": s["gains"]}
                                       for s in per_seed]}
        print(name, [c.get("mean") for c in payloads[name]["by_displacement"]], flush=True)

    reference = _check_reference(payloads["farneback"]["per_seed"])
    if not reference["within_tolerance"]:
        print("REFUSING: the Farneback reference arm does not reproduce "
              "results/flow_gain_seeds.json:", file=sys.stderr)
        for m in reference["differing"]:
            print(f"  {m}", file=sys.stderr)
        return 1

    x0, y0, x1, y1 = _box()
    doc: dict[str, Any] = {
        "what_this_is": (
            "Sparse (pyramidal Lucas-Kanade, median vector over corners in the hand box) and "
            "whole-box template trackers in the flow-gain sweep, beside the published "
            "Farneback arm. Rendered synthetics under the corpus lens; no corpus access."),
        "post_hoc": True,
        "decision": "docs/DECISIONS.md D086",
        "what_this_is_not": (
            "A test of sparse tracking on real video, or of learned point trackers. The "
            "renderer's hand is a fixed image-space window, not a travelling occluder: a "
            "feature displaced past the box edge has no correspondence, so at displacement d "
            "only the trailing (box width - d) of the box is trackable and the template arm "
            "cannot be scored fairly. Four KLT settings are not a tuning study."),
        "frame_size": [WIDTH, scaled_camera(WIDTH).height],
        "hand_box_px": [x0, y0, x1, y1],
        "pair_interval_s": PAIR_INTERVAL_S,
        "floor_ratio_expected": FLOOR_RATIO,
        "seeds": seeds,
        "opencv_version": cv2.__version__,
        "numpy_version": np.__version__,
        "tracker_parameters": {
            "max_corners": MAX_CORNERS, "quality_level": 0.01, "min_distance_px": 4,
            "box_margin_px": BOX_MARGIN_PX, "min_points": MIN_POINTS,
            "forward_backward_tolerance_px": FB_TOLERANCE_PX,
            "template_margin_px": TEMPLATE_MARGIN_PX, "template_search_px": TEMPLATE_SEARCH_PX,
        },
        "farneback_reference": reference,
        "arms": payloads,
        "verdict": verdict(payloads),
    }
    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(out, json.dumps(doc, indent=1) + "\n")
    print(f"wrote {args.out}: verdict {doc['verdict']['label']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
