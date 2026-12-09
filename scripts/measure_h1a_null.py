#!/usr/bin/env python3
"""A null-labeller control for H1a's statistic, on simulated clips.

**Post hoc and synthetic** (`docs/DECISIONS.md` D088). It changes no registered rule, reads no
corpus or pilot record, and resolves no claim. Every number is a property of a simulation
whose truth is known by construction.

H1a holds when the mean absolute difference in per-clip duty cycle between two label sources
is at most 0.05, and its outcome alone selects the arm: 40,000 probe-labelled clips or 200
judge-labelled ones. The question here is what that statistic can and cannot tell apart. A
gate meant to qualify a labeller should fail a labeller that knows nothing about any clip.

Three simulated labellers are scored against one simulated judge, with the repository's own
threshold (`exposure.duty.H1A_LABEL_SOURCE_MAD`):

  constant_yes           says "manipulating" at every instant
  clip_blind_base_rate   a coin at the pooled duty cycle, the same coin for every clip; it
                         carries no information about which clip it is looking at
  informative            sees the true label at each instant and reports it with sensitivity
                         and specificity 0.90

The judge sees the truth with sensitivity and specificity 0.97. True per-clip duty cycles are
Beta-distributed with a stated mean and between-clip SD. The design is 30 clips of 750
instants, the shape `docs/BLOCKED.md` gives for H1a as specified.

What this cannot show: how any real labeller behaves. The clip-blind arm is handed the true
base rate, both error models are symmetric and independent across instants, and the judge's
error rate is a choice. It is evidence about the rule.

The simulation is vectorised. For the first draws of every cell the same per-clip counts are
also passed through `exposure.duty.agreement` as `DutyCycleEstimate` records, and the script
fails if the repository's verdict differs from the vectorised one.

Writes `results/h1a_null_control.json`. A few CPU-seconds, no network.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from artifact_io import atomic_write_text  # noqa: E402

from cyclegraph.exposure.duty import H1A_LABEL_SOURCE_MAD, agreement  # noqa: E402
from cyclegraph.models import DutyCycleEstimate  # noqa: E402

N_CLIPS = 30
N_INSTANTS = 750
DRAWS = 2000
SEEDS = (777, 778, 779, 780, 781)
JUDGE_ACCURACY = 0.97
INFORMATIVE_ACCURACY = 0.90
MEAN_DUTY = (0.5, 0.775, 0.9, 0.92)
CLIP_SD = (0.03, 0.06, 0.12)
LABELLERS = ("constant_yes", "clip_blind_base_rate", "informative")
REPO_CHECK_DRAWS = 25


def _noisy_counts(rng: np.random.Generator, positives: NDArray[np.int64],
                  accuracy: float) -> NDArray[np.int64]:
    """How many of each clip's instants a labeller with this accuracy calls positive."""
    negatives = N_INSTANTS - positives
    return np.asarray(rng.binomial(positives, accuracy)
                      + rng.binomial(negatives, 1.0 - accuracy), dtype=np.int64)


def simulate_cell(mean_duty: float, clip_sd: float, *, seed: int, draws: int,
                  ) -> dict[str, tuple[NDArray[np.int64], NDArray[np.int64]]]:
    """`{labeller: (labeller counts, judge counts)}`, each `(draws, N_CLIPS)`."""
    concentration = mean_duty * (1.0 - mean_duty) / clip_sd ** 2 - 1.0
    if concentration <= 0:
        raise ValueError("no Beta distribution has this mean and SD")
    rng = np.random.default_rng([seed, int(round(mean_duty * 1000)), int(round(clip_sd * 1000))])
    duty = rng.beta(mean_duty * concentration, (1.0 - mean_duty) * concentration,
                    size=(draws, N_CLIPS))
    positives = np.asarray(rng.binomial(N_INSTANTS, duty), dtype=np.int64)
    judge = _noisy_counts(rng, positives, JUDGE_ACCURACY)
    return {
        "constant_yes": (np.full_like(positives, N_INSTANTS), judge),
        "clip_blind_base_rate": (
            np.asarray(rng.binomial(N_INSTANTS, mean_duty, size=positives.shape),
                       dtype=np.int64), judge),
        "informative": (_noisy_counts(rng, positives, INFORMATIVE_ACCURACY), judge),
    }


def _estimates(counts: NDArray[np.int64], source: str) -> list[DutyCycleEstimate]:
    return [DutyCycleEstimate(
        clip_id=f"synthetic/{i:03d}", corpus_rev="synthetic", duty_cycle=int(k) / N_INSTANTS,
        n_frames_scored=N_INSTANTS, n_frames_exerting=int(k), n_frames_excluded=0,
        label_source=source, status="ok",  # type: ignore[arg-type]
    ) for i, k in enumerate(counts)]


def holds(labeller: NDArray[np.int64], judge: NDArray[np.int64]) -> NDArray[np.bool_]:
    """H1a's verdict per draw, vectorised: mean over clips of |difference| against the bound."""
    mad = np.abs(labeller - judge).mean(axis=1) / N_INSTANTS
    return np.asarray(mad <= H1A_LABEL_SOURCE_MAD, dtype=np.bool_)


def run(draws: int = DRAWS, seeds: tuple[int, ...] = SEEDS,
        repo_check_draws: int = REPO_CHECK_DRAWS) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    checked = 0
    for mean_duty in MEAN_DUTY:
        for clip_sd in CLIP_SD:
            if mean_duty * (1.0 - mean_duty) / clip_sd ** 2 - 1.0 <= 0:
                continue
            shares: dict[str, list[float]] = {name: [] for name in LABELLERS}
            for seed in seeds:
                cell = simulate_cell(mean_duty, clip_sd, seed=seed, draws=draws)
                for name in LABELLERS:
                    labeller, judge = cell[name]
                    verdicts = holds(labeller, judge)
                    shares[name].append(float(verdicts.mean()))
                    if seed != seeds[0]:
                        continue
                    for d in range(min(repo_check_draws, draws)):
                        repo = agreement(_estimates(labeller[d], "probe"),
                                         _estimates(judge[d], "judge"),
                                         threshold=H1A_LABEL_SOURCE_MAD).holds
                        if repo != bool(verdicts[d]):
                            raise AssertionError(
                                "the vectorised verdict and exposure.duty.agreement disagree; "
                                "this script is not measuring the repository's statistic")
                        checked += 1
            for name in LABELLERS:
                rows.append({
                    "mean_duty": mean_duty, "clip_sd": clip_sd, "labeller": name,
                    "share_h1a_holds": round(float(np.mean(shares[name])), 4),
                    "share_min_over_seeds": round(min(shares[name]), 4),
                    "share_max_over_seeds": round(max(shares[name]), 4),
                })
    return {
        "what_this_is": ("Post hoc, synthetic. How often H1a's statistic holds for three "
                         "simulated labellers against a simulated judge. docs/DECISIONS.md "
                         "D088."),
        "what_this_is_not": ("Corpus or pilot evidence, a measurement of any real labeller, "
                             "or a change to H1a. It resolves no registered claim."),
        "threshold": H1A_LABEL_SOURCE_MAD,
        "n_clips": N_CLIPS, "n_instants": N_INSTANTS, "draws_per_seed": draws,
        "seeds": list(seeds),
        "judge_accuracy": JUDGE_ACCURACY, "informative_accuracy": INFORMATIVE_ACCURACY,
        "draws_checked_against_repository_function": checked,
        "rows": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default="results/h1a_null_control.json")
    args = parser.parse_args(argv)
    result = run()
    atomic_write_text(ROOT / args.out, json.dumps(result, indent=2) + "\n")
    print(f"{'mean':>6} {'sd':>5}  " + "  ".join(f"{n:>22}" for n in LABELLERS))
    by_cell: dict[tuple[float, float], dict[str, float]] = {}
    for row in result["rows"]:
        by_cell.setdefault((row["mean_duty"], row["clip_sd"]), {})[row["labeller"]] = \
            row["share_h1a_holds"]
    for (mean_duty, clip_sd), cell in by_cell.items():
        print(f"{mean_duty:>6} {clip_sd:>5}  " + "  ".join(f"{cell[n]:>22.4f}" for n in LABELLERS))
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
