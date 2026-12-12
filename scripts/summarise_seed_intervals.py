"""Seed-bootstrap intervals for the figures `results/flow_gain_seeds.json` reports as mean and sd.

**Post hoc** (`docs/DECISIONS.md` D086). Renders nothing: it reads the per-seed rows already
committed and resamples seeds. The seeds artifact is not modified; the intervals go to their
own file so no published key changes.

The unit of randomness is the texture seed, which is the only thing a seed changes in this
synthetic (`scripts/measure_flow_gain_seeds.py`). So each interval is a statement about the
mean over textures like these, on this renderer, and about nothing else. A seed where the
quantity does not exist (no half-crossing, no floor) is left out and counted.

Writes `results/flow_gain_seed_intervals.json` inside the isolated reproduction capability
boundary; direct use must choose a non-protected `--out` path because that default is immutable
reference evidence in the real tree. Seconds on CPU.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from artifact_io import atomic_write_text  # noqa: E402
from protected_outputs import ProtectedOutputError, require_output_admission  # noqa: E402

from cyclegraph.estimation.bootstrap import BOOTSTRAP_B, BOOTSTRAP_SEED, CI_LEVEL  # noqa: E402

SOURCE = "results/flow_gain_seeds.json"
QUANTITIES = ("half_crossing_px", "knee_px", "floor_gain")


def seed_interval(values: list[float], *, B: int = BOOTSTRAP_B,
                  seed: int = BOOTSTRAP_SEED) -> dict[str, Any]:
    """Percentile interval at `CI_LEVEL` for the mean over seeds."""
    arr = np.asarray(values, dtype=np.float64)
    if arr.shape[0] < 2:
        return {"n": int(arr.shape[0]), "mean": None, "ci": None}
    rng = np.random.default_rng(seed)
    means = arr[rng.integers(0, arr.shape[0], size=(B, arr.shape[0]))].mean(axis=1)
    lo, hi = np.percentile(means, [100 * (1 - CI_LEVEL) / 2, 100 * (1 + CI_LEVEL) / 2])
    return {"n": int(arr.shape[0]), "mean": round(float(arr.mean()), 3),
            "ci": [round(float(lo), 3), round(float(hi), 3)],
            "min": round(float(arr.min()), 3), "max": round(float(arr.max()), 3)}


def _arm(arm: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"n_seeds": arm["n_seeds"]}
    for q in QUANTITIES:
        values = [s[q] for s in arm["per_seed"] if s[q] is not None]
        out[q] = {**seed_interval(values), "n_seeds_without": arm["n_seeds"] - len(values)}
    return out


def build(source: dict[str, Any]) -> dict[str, Any]:
    arms: dict[str, Any] = {
        f"farneback_{w}": _arm(a) for w, a in source["farneback_by_width"].items()}
    arms["farneback_fine_960"] = _arm(source["farneback_fine_960"])
    if "raft" in source:
        for w, a in source["raft"]["by_width"].items():
            arms[f"raft_small_{w}"] = _arm(a)
    return {
        "what_this_is": (
            "Percentile bootstrap intervals over texture seeds for the mean half-crossing, "
            "knee and floor gain of each arm in results/flow_gain_seeds.json. Computed from "
            "the committed per-seed rows; nothing was re-rendered."),
        "what_this_is_not": (
            "Uncertainty about real video, about other textures, or about the grid: a "
            "half-crossing is interpolated between grid points, so on the nine-point grid its "
            "resolution is the grid's and the interval is narrower than that error."),
        "post_hoc": True,
        "decision": "docs/DECISIONS.md D086",
        "source": SOURCE,
        "unit_of_resampling": "texture seed",
        "level": CI_LEVEL,
        "bootstrap_b": BOOTSTRAP_B,
        "seed": BOOTSTRAP_SEED,
        "arms": arms,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", default="results/flow_gain_seed_intervals.json")
    p.add_argument("--check", action="store_true",
                   help="write nothing; fail if --out is not what the source regenerates")
    args = p.parse_args(argv)
    out = ROOT / args.out
    if not args.check:
        try:
            out = require_output_admission(ROOT, Path(args.out))
        except ProtectedOutputError as exc:
            print(f"REFUSING: {exc}", file=sys.stderr)
            return 2
    text = json.dumps(build(json.loads((ROOT / SOURCE).read_text())), indent=1) + "\n"
    if args.check:
        if not out.exists() or out.read_text() != text:
            print(f"seed-intervals: {args.out} is stale against {SOURCE}", file=sys.stderr)
            return 1
        print(f"seed-intervals: {args.out} is what {SOURCE} regenerates.")
        return 0
    atomic_write_text(out, text)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
