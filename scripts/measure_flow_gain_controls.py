"""Single-plane and texture-family controls for the flow-gain sweep (`docs/DECISIONS.md` D090, M4).

The published sweep (`results/flow_gain_seeds.json`) has two planes and one texture family, and
the paper reads the collapse as the estimator smoothing across the depth discontinuity. Two
controls test that reading, both on the repository's own renderer and Farneback at 960x540:

  planes    the background at the published 2.5 m, and at the hand's own 0.45 m. With one
            plane there is no depth discontinuity and the whole scene moves together. A
            collapse that survives is not caused by the discontinuity.
  textures  the published three octaves, a finer set, a coarser set, and 1/f noise.

Confirmatory, not a discovery: an outside reviewer saw the single-plane collapse on seven
seeds before this was written. Synthetic only. It says nothing about real video.

Writes `results/flow_gain_controls.json`. No corpus, no token, no GPU, no torch.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from artifact_io import atomic_write_text  # noqa: E402

import numpy as np  # noqa: E402
import numpy.typing as npt  # noqa: E402

from cyclegraph.signal.flow_farneback import FarnebackFlow  # noqa: E402
from cyclegraph.signal.gain import TRANSLATIONS_M, scaled_camera, sweep  # noqa: E402
from cyclegraph.signal.synthetic import (  # noqa: E402
    BACKGROUND_DISTANCE_M,
    HAND_DISTANCE_M,
    TEXTURE_DIVISORS,
    pink_texture,
    texture,
)
from measure_flow_gain_seeds import _half_crossing_px  # noqa: E402

WIDTH = 960
PAIR_INTERVAL_S = 1.0 / 30.0
OUT = ROOT / "results" / "flow_gain_controls.json"

Texture = Callable[[int, int, int], npt.NDArray[np.uint8]]

#: Name -> generator. `octaves_16_8_4` is the published texture and is rendered through the
#: default path, so its two-plane arm must equal `results/flow_gain_seeds.json` seed for seed.
TEXTURES: dict[str, Texture | None] = {
    "octaves_16_8_4": None,
    "octaves_8_4_2": lambda h, w, s: texture(h, w, seed=s, divisors=(8, 4, 2)),
    "octaves_32_16_8": lambda h, w, s: texture(h, w, seed=s, divisors=(32, 16, 8)),
    "pink_1_over_f": lambda h, w, s: pink_texture(h, w, seed=s),
}
PLANES: dict[str, float] = {
    "two_plane": BACKGROUND_DISTANCE_M,
    "single_plane": HAND_DISTANCE_M,
}


def _spread(values: list[float]) -> dict[str, float]:
    return {
        "mean": round(statistics.fmean(values), 4),
        "sd": round(statistics.stdev(values), 4) if len(values) > 1 else 0.0,
        "min": round(min(values), 4),
        "max": round(max(values), 4),
    }


def arm(texture_name: str, plane: str, seeds: list[int],
        translations_m: tuple[float, ...] = TRANSLATIONS_M, width: int = WIDTH) -> dict[str, Any]:
    """One texture family on one scene, over `seeds`."""
    make = TEXTURES[texture_name]
    cam = scaled_camera(width)
    estimator = FarnebackFlow()
    per_seed: list[dict[str, Any]] = []
    displacements: list[float] = []
    for seed in seeds:
        image = None if make is None else make(cam.height, cam.width, seed)
        scale = sweep(width, estimator, PAIR_INTERVAL_S, translations_m=translations_m,
                      seed=seed, background_distance_m=PLANES[plane], texture_image=image)
        displacements = [r["hand_displacement_px"] for r in scale["rows"]]
        gains = [r["gain"] for r in scale["rows"]]
        per_seed.append({"seed": seed, "gains": gains,
                         "half_crossing_px": _half_crossing_px(displacements, gains)})
    columns = []
    for i, d in enumerate(displacements):
        gains_i = [s["gains"][i] for s in per_seed if s["gains"][i] is not None]
        columns.append({"hand_displacement_px": d, "translation_m": translations_m[i],
                        "n_below_half": sum(1 for g in gains_i if g < 0.5),
                        **_spread(gains_i)})
    halves = [s["half_crossing_px"] for s in per_seed if s["half_crossing_px"] is not None]
    return {
        "texture": texture_name,
        "plane": plane,
        "background_distance_m": PLANES[plane],
        "n_seeds": len(seeds),
        "by_displacement": columns,
        "half_crossing_px": {"n_with_crossing": len(halves),
                             **(_spread(halves) if halves else {})},
        "per_seed": per_seed,
    }


def build(seeds: list[int]) -> dict[str, Any]:
    import cv2

    arms = [arm(t, p, seeds) for t in TEXTURES for p in PLANES]
    return {
        "what_this_is": (
            "The flow-gain sweep at 960x540 with Farneback, repeated with one plane in place "
            "of two and with four texture families. Gain is median recovered flow magnitude "
            "in the hand box over the median true magnitude."),
        "what_this_is_not": (
            "A measurement on real video, a test of any estimator but Farneback, or a "
            "discovery: the single-plane collapse was first seen by an outside reviewer on "
            "seven seeds. The spread is over texture seeds only."),
        "post_hoc": True,
        "decision": "docs/DECISIONS.md D090",
        "frame_size": [WIDTH, int(WIDTH * 9 / 16)],
        "pair_interval_s": PAIR_INTERVAL_S,
        "hand_distance_m": HAND_DISTANCE_M,
        "published_texture_divisors": list(TEXTURE_DIVISORS),
        "farneback_parameters": {"pyr_scale": 0.5, "levels": 3, "winsize": 15,
                                 "iterations": 3, "poly_n": 5, "poly_sigma": 1.2},
        "seeds": seeds,
        "opencv_version": cv2.__version__,
        "numpy_version": np.__version__,
        "arms": arms,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seeds", type=int, default=20, help="texture seeds 0..N-1 (default 20)")
    p.add_argument("--out", type=Path, default=OUT)
    args = p.parse_args(argv)
    t0 = time.process_time()
    payload = build(list(range(args.seeds)))
    atomic_write_text(args.out, json.dumps(payload, indent=1) + "\n")
    for a in payload["arms"]:
        col = {c["hand_displacement_px"]: c for c in a["by_displacement"]}
        at = min(col, key=lambda d: abs(d - 45.5))
        print(f"{a['texture']:16s} {a['plane']:12s} gain at {at:.1f} px: "
              f"mean {col[at]['mean']:.3f} [{col[at]['min']:.3f}, {col[at]['max']:.3f}], "
              f"{col[at]['n_below_half']}/{a['n_seeds']} seeds below 0.5")
    print(f"wrote {args.out} in {time.process_time() - t0:.0f} CPU-s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
