"""Cluster bootstrap intervals and the design effect, in both readings.

Ported from `../vernier/src/vernier/estimation/bootstrap.py` (`docs/LINEAGE.md`), with two
changes the pre-registration requires: the cluster id is the composite `factory_id/worker_id`
and a bare id is refused (`docs/DECISIONS.md` D015), and the design effect is returned as the
variance ratio *and* the width ratio because the two readings have been confused before
(`docs/PRE-REGISTRATION.md` H5).

The replicate means are exposed so the release can ship them
(`docs/DATASET_CARD.md` `bootstrap_replicates`) and every interval is reproducible without a
grouping key.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal, NamedTuple

import numpy as np
from numpy.typing import NDArray

BOOTSTRAP_B = 10_000
BOOTSTRAP_SEED = 777
# The level of every percentile interval in this module. One constant, so a test can hold it:
# before it existed the bounds were the literal `[2.5, 97.5]` in three places and a change to
# `[5, 95]` passed the whole suite while every record still called the result `ci95`.
CI_LEVEL = 0.95
_PERCENTILES: tuple[float, float] = (100.0 * (1.0 - CI_LEVEL) / 2.0,
                                     100.0 * (1.0 + CI_LEVEL) / 2.0)
_COMPOSITE_SEP = "/"


class BootstrapCI(NamedTuple):
    lo: float
    hi: float
    method: Literal["cluster-bootstrap", "iid", "factory-bootstrap"]
    clusters: int | None
    B: int
    seed: int

    @property
    def width(self) -> float:
        return self.hi - self.lo


class DesignEffect(NamedTuple):
    """`variance_ratio` is the design effect; `width_ratio` is its square root."""

    variance_ratio: float
    width_ratio: float


def composite_cluster_ids(factory_ids: Sequence[str], worker_ids: Sequence[str]) -> list[str]:
    """`factory_id/worker_id` for every record. The only cluster id the estimator accepts.

    The separator is part of the key, so it is structural, not cosmetic: a factory or worker
    id containing it would make two different pairs serialize to the same cluster. The public
    corpus ids do not contain `/`; an input that does is refused rather than collapsed.
    """
    if len(factory_ids) != len(worker_ids):
        raise ValueError("factory_ids and worker_ids must align")
    bad = next((x for pair in zip(factory_ids, worker_ids, strict=True)
                for x in pair if not x or _COMPOSITE_SEP in x), None)
    if bad is not None:
        raise ValueError(
            "factory_id and worker_id must be non-empty and must not contain the composite "
            "separator '/'; otherwise distinct workers can collide in one cluster id"
        )
    return [f"{f}{_COMPOSITE_SEP}{w}" for f, w in zip(factory_ids, worker_ids, strict=True)]


def _check_composite(cluster_ids: Sequence[str]) -> None:
    bad = [c for c in cluster_ids if c.count(_COMPOSITE_SEP) != 1]
    if bad:
        raise ValueError(
            "cluster ids must be one unambiguous composite factory_id/worker_id; worker_id "
            "alone is numbered within factory and would pool people across sites (D015): "
            f"{bad[0]!r}"
        )


def cluster_bootstrap_means(
    values: Sequence[float],
    cluster_ids: Sequence[str],
    *,
    B: int = BOOTSTRAP_B,
    seed: int = BOOTSTRAP_SEED,
) -> NDArray[np.float64]:
    """The B replicate means from resampling whole clusters with replacement."""
    if len(values) != len(cluster_ids):
        raise ValueError("values and cluster_ids must align")
    if B <= 0:
        raise ValueError("B must be positive")
    _check_composite(cluster_ids)
    arr = np.asarray(values, dtype=np.float64)
    ids = np.asarray(cluster_ids)
    unique, inverse = np.unique(ids, return_inverse=True)
    n_clusters = unique.shape[0]
    if n_clusters < 2:
        raise ValueError("a cluster bootstrap needs at least two clusters")
    sums = np.bincount(inverse, weights=arr, minlength=n_clusters)
    counts = np.bincount(inverse, minlength=n_clusters).astype(np.float64)
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, n_clusters, size=(B, n_clusters))
    # Resampled mean = sum of picked cluster sums / sum of picked cluster sizes.
    means: NDArray[np.float64] = sums[picks].sum(axis=1) / counts[picks].sum(axis=1)
    return means


def bootstrap_ci_from_means(
    means: Sequence[float] | NDArray[np.float64],
    *,
    method: Literal["cluster-bootstrap", "iid", "factory-bootstrap"],
    clusters: int | None,
    B: int = BOOTSTRAP_B,
    seed: int = BOOTSTRAP_SEED,
) -> BootstrapCI:
    """The percentile interval of an already-produced replicate-mean vector.

    Aggregation uses this so the means shipped for reproducibility are exactly the vector the
    published interval came from, not merely another vector made under the same seed.
    """
    arr = np.asarray(means, dtype=np.float64)
    if arr.shape[0] != B:
        raise ValueError("the replicate-mean vector must have exactly B entries")
    lo, hi = np.percentile(arr, _PERCENTILES)
    return BootstrapCI(lo=float(lo), hi=float(hi), method=method, clusters=clusters,
                       B=B, seed=seed)


def cluster_bootstrap_ci(
    values: Sequence[float],
    cluster_ids: Sequence[str],
    *,
    B: int = BOOTSTRAP_B,
    seed: int = BOOTSTRAP_SEED,
) -> BootstrapCI:
    """Percentile 95% interval for the mean, clustering over `factory_id/worker_id`."""
    means = cluster_bootstrap_means(values, cluster_ids, B=B, seed=seed)
    return bootstrap_ci_from_means(
        means, method="cluster-bootstrap",
        clusters=int(np.unique(np.asarray(cluster_ids)).shape[0]), B=B, seed=seed)


def _factory_of(cluster_ids: Sequence[str]) -> list[str]:
    _check_composite(cluster_ids)
    return [c.split(_COMPOSITE_SEP, 1)[0] for c in cluster_ids]


def factory_bootstrap_means(
    values: Sequence[float],
    cluster_ids: Sequence[str],
    *,
    B: int = BOOTSTRAP_B,
    seed: int = BOOTSTRAP_SEED,
) -> NDArray[np.float64]:
    """The B replicate means from resampling whole **factories** with replacement.

    Takes the same composite ids as the registered estimator and resamples on the part before
    the separator, so a caller cannot pass a different grouping to the two.
    """
    if len(values) != len(cluster_ids):
        raise ValueError("values and cluster_ids must align")
    if B <= 0:
        raise ValueError("B must be positive")
    arr = np.asarray(values, dtype=np.float64)
    unique, inverse = np.unique(np.asarray(_factory_of(cluster_ids)), return_inverse=True)
    n_factories = unique.shape[0]
    if n_factories < 2:
        raise ValueError("a factory bootstrap needs at least two factories")
    sums = np.bincount(inverse, weights=arr, minlength=n_factories)
    counts = np.bincount(inverse, minlength=n_factories).astype(np.float64)
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, n_factories, size=(B, n_factories))
    means: NDArray[np.float64] = sums[picks].sum(axis=1) / counts[picks].sum(axis=1)
    return means


def factory_bootstrap_ci(
    values: Sequence[float],
    cluster_ids: Sequence[str],
    *,
    B: int = BOOTSTRAP_B,
    seed: int = BOOTSTRAP_SEED,
) -> BootstrapCI:
    """Percentile 95% resampling width for the mean, resampling whole factories.

    **A sensitivity contrast, post hoc, and not the registered interval** (D083). Under D098
    it is not an inferential interval for factories outside the pinned release or for
    unmeasured clips and workers inside it. It is a within-draw heterogeneity contrast whose
    factory contribution weights match the row it accompanies: clips for a clip-weighted row,
    worker means for a worker-weighted row. The superpopulation coverage simulation in
    `results/bootstrap_coverage.json` therefore does not validate it as a confidence interval;
    it remains useful only as a labelled sensitivity contrast.
    """
    means = factory_bootstrap_means(values, cluster_ids, B=B, seed=seed)
    return bootstrap_ci_from_means(
        means, method="factory-bootstrap",
        clusters=int(np.unique(np.asarray(_factory_of(cluster_ids))).shape[0]), B=B, seed=seed)


def iid_bootstrap_means(
    values: Sequence[float], *, B: int = BOOTSTRAP_B, seed: int = BOOTSTRAP_SEED
) -> NDArray[np.float64]:
    """The B replicate means from iid resampling."""
    arr = np.asarray(values, dtype=np.float64)
    n = arr.shape[0]
    if n < 2 or B <= 0:
        raise ValueError("need at least two values and a positive B")
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, n, size=(B, n))
    means: NDArray[np.float64] = arr[picks].mean(axis=1)
    return means


def iid_bootstrap_ci(
    values: Sequence[float], *, B: int = BOOTSTRAP_B, seed: int = BOOTSTRAP_SEED
) -> BootstrapCI:
    """The iid interval. Never reported alone: it sits beside the clustered one, labelled,
    to exhibit the design effect (`docs/PRE-REGISTRATION.md` "Clustering")."""
    means = iid_bootstrap_means(values, B=B, seed=seed)
    return bootstrap_ci_from_means(means, method="iid", clusters=None, B=B, seed=seed)


def design_effect(cluster_ci: BootstrapCI, iid_ci: BootstrapCI) -> DesignEffect:
    """Both readings of the same number. H5's threshold is on `variance_ratio`."""
    if cluster_ci.method != "cluster-bootstrap" or iid_ci.method != "iid":
        raise ValueError("design_effect takes one clustered and one iid interval, in that order")
    if iid_ci.width <= 0:
        raise ValueError("iid interval has no width")
    width_ratio = cluster_ci.width / iid_ci.width
    return DesignEffect(variance_ratio=width_ratio * width_ratio, width_ratio=width_ratio)


def expected_design_effect(cluster_size: float, icc: float) -> float:
    """Kish: 1 + (m − 1) ρ for equal clusters. Used by the golden test, exposed for reports."""
    if cluster_size < 1 or not 0 <= icc <= 1:
        raise ValueError("cluster_size >= 1 and 0 <= icc <= 1")
    return 1.0 + (cluster_size - 1.0) * icc

