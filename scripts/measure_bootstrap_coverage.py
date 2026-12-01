"""Coverage of the registered interval and two alternatives, on simulated nested data.

**Post hoc.** Written after the instrument paper and before any corpus draw
(`docs/DECISIONS.md` D083). It changes no registered choice and measures nothing about the
corpus: every number here is a property of a simulation whose truth is known by construction.

The question it settles is which resampling unit gives an interval that covers the truth at
its nominal rate when workers are nested in factories. The pre-registered interval resamples
`factory_id/worker_id`. H4 hypothesises that exposure varies more between sites than between
people, and under that hypothesis a worker-level resample holds the sites fixed.

Three arms, each a percentile interval at `CI_LEVEL` for the mean:

  worker_cluster   `cluster_bootstrap_means`, the registered estimator, unchanged
  two_stage        resample factories, then workers within each drawn factory
  factory_only     `factory_bootstrap_means`: resample whole factories

Data: `value = TRUTH + factory_effect + worker_effect + noise`, balanced, with the corpus's
factory count. The balanced design is a simplification: the real corpus is unbalanced, and
that is not simulated here.

Coverage is the share of replicates whose interval contains `TRUTH`. Its Monte Carlo standard
error is written beside it.

A second block, `few_factories` (`docs/DECISIONS.md` D087), repeats the H4 scenario with 10
factories and with 5, the D019 floor at which `build_aggregate` still computes the factory-level
interval. A percentile interval over five resampled units is short of nominal, and the block
says by how much.

Writes `results/bootstrap_coverage.json`. No corpus, no token, no GPU; a few minutes on CPU.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from cyclegraph.estimation.bootstrap import (  # noqa: E402
    BOOTSTRAP_SEED,
    CI_LEVEL,
    cluster_bootstrap_means,
    factory_bootstrap_means,
)

TRUTH = 5.0
N_FACTORIES = 85          # the corpus's factory count (`AGENTS.md`)
WORKERS_PER_FACTORY = 25  # 85 x 25 = 2,125, close to the corpus's worker count
OBS_PER_WORKER = 4
NOISE_SD = 1.0
ARMS = ("worker_cluster", "two_stage", "factory_only")

# (name, sd of the factory effect, sd of the worker effect, what it stands for)
SCENARIOS: tuple[tuple[str, float, float, str], ...] = (
    ("no_factory_effect", 0.0, 1.0,
     "all clustering is between people; the registered interval's home ground"),
    ("equal_components", 0.5, 0.5,
     "sites and people contribute equally"),
    ("h4_true", 1.0, 0.5,
     "between-site variance dominates, which is what H4 hypothesises"),
)

# Strata are smaller than the corpus. D019's floor is five factories, and a size tercile of 85
# has about 28. Same H4 scenario, same workers and observations per factory.
FEW_FACTORIES: tuple[int, ...] = (10, 5)
FEW_FACTORIES_SCENARIO = "h4_true"


def simulate(rng: np.random.Generator, factory_sd: float, worker_sd: float, *,
             n_factories: int = N_FACTORIES, workers: int = WORKERS_PER_FACTORY,
             obs: int = OBS_PER_WORKER) -> tuple[NDArray[np.float64], list[str]]:
    """One nested data set: values, and the composite ids the estimators take."""
    factory = rng.normal(0.0, factory_sd, size=(n_factories, 1, 1))
    worker = rng.normal(0.0, worker_sd, size=(n_factories, workers, 1))
    noise = rng.normal(0.0, NOISE_SD, size=(n_factories, workers, obs))
    values = (TRUTH + factory + worker + noise).ravel()
    ids = [f"f{f:03d}/w{w:03d}" for f in range(n_factories) for w in range(workers)
           for _ in range(obs)]
    return values, ids


def two_stage_means(values: NDArray[np.float64], *, n_factories: int, workers: int, obs: int,
                    B: int, rng: np.random.Generator) -> NDArray[np.float64]:
    """Resample factories, then workers within each drawn factory. Balanced design only, so
    every replicate has the same size and the mean of worker means is the replicate mean."""
    worker_means = values.reshape(n_factories, workers, obs).mean(axis=2)
    f = rng.integers(0, n_factories, size=(B, n_factories))
    w = rng.integers(0, workers, size=(B, n_factories, workers))
    out: NDArray[np.float64] = worker_means[f[:, :, None], w].mean(axis=(1, 2))
    return out


def run_scenario(factory_sd: float, worker_sd: float, *, replicates: int, B: int,
                 seed: int = BOOTSTRAP_SEED, n_factories: int = N_FACTORIES,
                 workers: int = WORKERS_PER_FACTORY,
                 obs: int = OBS_PER_WORKER) -> dict[str, dict[str, float]]:
    rng = np.random.default_rng(seed)
    lo_q, hi_q = 100 * (1 - CI_LEVEL) / 2, 100 * (1 + CI_LEVEL) / 2
    hits = dict.fromkeys(ARMS, 0)
    widths: dict[str, list[float]] = {a: [] for a in ARMS}
    for r in range(replicates):
        values, ids = simulate(rng, factory_sd, worker_sd, n_factories=n_factories,
                               workers=workers, obs=obs)
        means = {
            "worker_cluster": cluster_bootstrap_means(values.tolist(), ids, B=B, seed=r),
            "two_stage": two_stage_means(values, n_factories=n_factories, workers=workers,
                                         obs=obs, B=B, rng=rng),
            "factory_only": factory_bootstrap_means(values.tolist(), ids, B=B, seed=r),
        }
        for arm, m in means.items():
            lo, hi = np.percentile(m, [lo_q, hi_q])
            hits[arm] += int(lo <= TRUTH <= hi)
            widths[arm].append(float(hi - lo))
    out: dict[str, dict[str, float]] = {}
    for arm in ARMS:
        cov = hits[arm] / replicates
        out[arm] = {
            "coverage": round(cov, 4),
            "coverage_mc_se": round(math.sqrt(max(cov * (1 - cov), 0.0) / replicates), 4),
            "mean_width": round(float(np.mean(widths[arm])), 4),
        }
    return out


def build(replicates: int, B: int) -> dict[str, Any]:
    scenarios = []
    for name, factory_sd, worker_sd, meaning in SCENARIOS:
        arms = run_scenario(factory_sd, worker_sd, replicates=replicates, B=B)
        scenarios.append({"scenario": name, "factory_sd": factory_sd, "worker_sd": worker_sd,
                          "meaning": meaning, "arms": arms})
        print(name, json.dumps(arms), flush=True)
    _, few_factory_sd, few_worker_sd, _ = next(
        sc for sc in SCENARIOS if sc[0] == FEW_FACTORIES_SCENARIO)
    few = []
    for n in FEW_FACTORIES:
        arms = run_scenario(few_factory_sd, few_worker_sd, replicates=replicates, B=B,
                            n_factories=n)
        few.append({"n_factories": n, "scenario": FEW_FACTORIES_SCENARIO,
                    "factory_sd": few_factory_sd, "worker_sd": few_worker_sd, "arms": arms})
        print(f"{FEW_FACTORIES_SCENARIO} at {n} factories", json.dumps(arms), flush=True)
    return {
        "what_this_is": (
            "Coverage of three percentile bootstrap intervals for a mean on simulated nested "
            "data (observations in workers in factories) whose truth is known. Post hoc: run "
            "after the instrument paper and before any corpus draw (docs/DECISIONS.md D083)."),
        "what_this_is_not": (
            "A measurement of the corpus, or evidence about H4. The variance components are "
            "inputs chosen to bracket the hypothesis, not estimates. The design is balanced; "
            "the corpus is not."),
        "post_hoc": True,
        "decision": "docs/DECISIONS.md D083",
        "nominal_level": CI_LEVEL,
        "truth": TRUTH,
        "design": {"n_factories": N_FACTORIES, "workers_per_factory": WORKERS_PER_FACTORY,
                   "obs_per_worker": OBS_PER_WORKER, "noise_sd": NOISE_SD},
        "replicates": replicates,
        "bootstrap_b": B,
        "seed": BOOTSTRAP_SEED,
        "arms": {
            "worker_cluster": "cluster_bootstrap_means over factory_id/worker_id: the "
                              "registered estimator",
            "two_stage": "factories resampled, then workers within each drawn factory",
            "factory_only": "factory_bootstrap_means: whole factories resampled",
        },
        "scenarios": scenarios,
        "few_factories": {
            "what_this_is": (
                "The h4_true scenario again with fewer factories, everything else as in "
                "`design`. Post hoc, added by docs/DECISIONS.md D087 because D083 said the "
                "factory-level interval would be worse in a small stratum and gave no figure. "
                "5 is the D019 floor, the smallest stratum build_aggregate reports."),
            "rows": few,
        },
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--replicates", type=int, default=1000)
    p.add_argument("--b", type=int, default=1000,
                   help="bootstrap replicates per interval (the registered B is 10,000; "
                        "coverage of a percentile interval is insensitive to it at this size)")
    p.add_argument("--out", default="results/bootstrap_coverage.json")
    args = p.parse_args(argv)
    payload = build(args.replicates, args.b)
    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=1) + "\n")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
