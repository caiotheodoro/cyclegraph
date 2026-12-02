"""Golden cases for the cluster bootstrap: synthetic clustered data with a known design effect.

Kish's formula gives the design effect for equal clusters of size m and intraclass
correlation ρ as 1 + (m − 1)ρ. The estimator must recover it, and must recover ≈1 when ρ = 0.
"""

from __future__ import annotations

import numpy as np
import pytest

from cyclegraph.estimation import bootstrap as bs

N_CLUSTERS = 400
CLUSTER_SIZE = 10
B = 2000


def _clustered(icc: float, seed: int) -> tuple[list[float], list[str]]:
    """Random-intercept data: y = u_cluster + e, var(u) = icc, var(e) = 1 − icc."""
    rng = np.random.default_rng(seed)
    u = rng.normal(0.0, np.sqrt(icc), size=N_CLUSTERS)
    e = rng.normal(0.0, np.sqrt(1.0 - icc), size=(N_CLUSTERS, CLUSTER_SIZE))
    y = (u[:, None] + e).ravel()
    ids = [f"factory_{c // 20:03d}/worker_{c % 20:03d}" for c in range(N_CLUSTERS) for _ in range(CLUSTER_SIZE)]
    return y.tolist(), ids


@pytest.mark.parametrize("icc", [0.3, 0.6])
def test_recovers_a_known_design_effect(icc: float) -> None:
    values, ids = _clustered(icc, seed=11)
    cl = bs.cluster_bootstrap_ci(values, ids, B=B, seed=1)
    iid = bs.iid_bootstrap_ci(values, B=B, seed=1)
    de = bs.design_effect(cl, iid)
    expected = bs.expected_design_effect(CLUSTER_SIZE, icc)
    assert de.variance_ratio == pytest.approx(expected, rel=0.12)
    assert de.width_ratio == pytest.approx(np.sqrt(de.variance_ratio))


def test_independent_data_has_a_design_effect_near_one() -> None:
    values, ids = _clustered(0.0, seed=5)
    cl = bs.cluster_bootstrap_ci(values, ids, B=B, seed=2)
    iid = bs.iid_bootstrap_ci(values, B=B, seed=2)
    assert bs.design_effect(cl, iid).variance_ratio == pytest.approx(1.0, abs=0.12)


def test_clustered_interval_is_wider_and_contains_the_mean() -> None:
    values, ids = _clustered(0.5, seed=3)
    cl = bs.cluster_bootstrap_ci(values, ids, B=B, seed=3)
    iid = bs.iid_bootstrap_ci(values, B=B, seed=3)
    assert cl.width > iid.width
    m = float(np.mean(values))
    assert cl.lo <= m <= cl.hi


def test_bare_worker_id_is_refused_as_a_cluster() -> None:
    """D015: worker_001 exists in every factory."""
    values = [1.0, 2.0, 3.0, 4.0]
    with pytest.raises(ValueError, match="composite"):
        bs.cluster_bootstrap_ci(values, ["worker_001", "worker_001", "worker_002", "worker_002"], B=10)


def test_composite_ids_are_built_from_both_parts() -> None:
    ids = bs.composite_cluster_ids(["factory_001", "factory_002"], ["worker_001", "worker_001"])
    assert ids == ["factory_001/worker_001", "factory_002/worker_001"]
    assert len(set(ids)) == 2


def test_replicates_are_seeded_and_reproducible() -> None:
    values, ids = _clustered(0.2, seed=7)
    a = bs.cluster_bootstrap_means(values, ids, B=50, seed=9)
    b = bs.cluster_bootstrap_means(values, ids, B=50, seed=9)
    c = bs.cluster_bootstrap_means(values, ids, B=50, seed=10)
    assert np.array_equal(a, b)
    assert not np.array_equal(a, c)
    assert a.shape == (50,)


def test_design_effect_demands_the_right_pair() -> None:
    values, ids = _clustered(0.2, seed=8)
    cl = bs.cluster_bootstrap_ci(values, ids, B=20)
    iid = bs.iid_bootstrap_ci(values, B=20)
    with pytest.raises(ValueError):
        bs.design_effect(iid, cl)


def test_defaults_are_the_pre_registered_ones() -> None:
    assert bs.BOOTSTRAP_B == 10_000


# --- the interval level, and the factory-level sensitivity interval (D083) -----------------


def test_the_interval_level_is_95_percent_and_a_narrower_one_fails() -> None:
    """Every record calls its interval `ci95`. Before this test, changing the percentiles to
    `[5, 95]` passed the whole suite. The bounds are checked against an independent percentile
    of the replicate means, and against the 90% bounds, which must be strictly inside."""
    values, ids = _clustered(0.4, seed=21)
    assert bs.CI_LEVEL == 0.95
    for ci_fn, means_fn in (
        (bs.cluster_bootstrap_ci, bs.cluster_bootstrap_means),
        (bs.factory_bootstrap_ci, bs.factory_bootstrap_means),
    ):
        ci = ci_fn(values, ids, B=B, seed=4)
        means = np.sort(means_fn(values, ids, B=B, seed=4))
        assert ci.lo == pytest.approx(float(np.quantile(means, 0.025)))
        assert ci.hi == pytest.approx(float(np.quantile(means, 0.975)))
        assert ci.lo < float(np.quantile(means, 0.05))
        assert ci.hi > float(np.quantile(means, 0.95))
    iid = bs.iid_bootstrap_ci(values, B=B, seed=4)
    rng = np.random.default_rng(4)
    arr = np.asarray(values)
    iid_means = arr[rng.integers(0, arr.shape[0], size=(B, arr.shape[0]))].mean(axis=1)
    assert iid.lo == pytest.approx(float(np.quantile(iid_means, 0.025)))
    assert iid.hi == pytest.approx(float(np.quantile(iid_means, 0.975)))


def test_factory_bootstrap_resamples_the_factory_part_of_the_composite_id() -> None:
    values, ids = _clustered(0.3, seed=13)
    ci = bs.factory_bootstrap_ci(values, ids, B=200, seed=1)
    assert ci.method == "factory-bootstrap"
    assert ci.clusters == N_CLUSTERS // 20
    m = float(np.mean(values))
    assert ci.lo <= m <= ci.hi


def test_factory_bootstrap_is_wider_when_the_variance_is_between_factories() -> None:
    """Twenty factories with a shared offset each: resampling workers holds the factories
    fixed and cannot see that variance; resampling factories can. With ten workers a factory
    the expected width ratio is about sqrt(10); the bound is 2 to leave room for the draw."""
    rng = np.random.default_rng(31)
    site = rng.normal(0.0, 1.0, size=20)
    values: list[float] = []
    ids: list[str] = []
    for f in range(20):
        for w in range(10):
            for _ in range(5):
                values.append(float(site[f] + rng.normal(0.0, 0.2)))
                ids.append(f"factory_{f:03d}/worker_{w:03d}")
    worker = bs.cluster_bootstrap_ci(values, ids, B=B, seed=1)
    factory = bs.factory_bootstrap_ci(values, ids, B=B, seed=1)
    assert factory.width > 2 * worker.width


def test_factory_bootstrap_refuses_bare_ids_and_a_single_factory() -> None:
    with pytest.raises(ValueError, match="composite"):
        bs.factory_bootstrap_ci([1.0, 2.0], ["worker_001", "worker_002"], B=10)
    with pytest.raises(ValueError, match="at least two factories"):
        bs.factory_bootstrap_ci([1.0, 2.0], ["factory_001/worker_001", "factory_001/worker_002"],
                                B=10)


def test_the_design_effect_never_takes_the_sensitivity_interval() -> None:
    """H5's threshold is on the registered interval. The post hoc one must not be passable in
    its place."""
    values, ids = _clustered(0.2, seed=8)
    factory = bs.factory_bootstrap_ci(values, ids, B=50, seed=1)
    iid = bs.iid_bootstrap_ci(values, B=50, seed=1)
    with pytest.raises(ValueError):
        bs.design_effect(factory, iid)
