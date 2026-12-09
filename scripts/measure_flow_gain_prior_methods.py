"""Held-out comparator measurement harness. Preparation only until `heldout-seeds-v1` exists.

The measurement outcome is deliberately impossible to produce from this preparation branch:
the script refuses unless the owner-authorized `heldout-seeds-v1` tag exists and is an
ancestor of HEAD. The offline tests exercise the arithmetic and the refusal with mocks.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np
import numpy.typing as npt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from cyclegraph.estimation.bootstrap import BOOTSTRAP_B, BOOTSTRAP_SEED, CI_LEVEL  # noqa: E402

HELDOUT_TAG = "heldout-seeds-v1"
HELDOUT_SEEDS = tuple(range(1000, 1020))
OUT = ROOT / "results" / "flow_gain_prior_methods.json"


def heldout_freeze_is_ancestor(root: Path = ROOT) -> bool:
    """True only when the owner-authorized freeze tag exists and is ancestral to HEAD."""
    tag = subprocess.run(["git", "rev-parse", "--verify", "--quiet", HELDOUT_TAG],
                         cwd=root, capture_output=True, check=False)
    if tag.returncode != 0:
        return False
    ancestor = subprocess.run(["git", "merge-base", "--is-ancestor", HELDOUT_TAG, "HEAD"],
                              cwd=root, capture_output=True, check=False)
    return ancestor.returncode == 0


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

    if not heldout_freeze_is_ancestor():
        print(f"REFUSING: {HELDOUT_TAG} does not exist as an ancestor of HEAD. The held-out "
              "comparator measurement cannot be run before the owner-authorized freeze.",
              file=sys.stderr)
        return 2
    overlap = committed_seed_values() & set(HELDOUT_SEEDS)
    if overlap:
        print(f"REFUSING: {len(overlap)} held-out seeds already occur in committed results; "
              "no identifier or seed value is printed", file=sys.stderr)
        return 2
    print("REFUSING: the measurement runner is registered but intentionally not executable in "
          "this preparation commit; fetching/running comparators is the post-freeze step.",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
