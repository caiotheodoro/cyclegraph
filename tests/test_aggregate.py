"""Tests for `src/cyclegraph/estimation/aggregate.py`.

The aggregation floor is the seam `docs/ARCHITECTURE.md` calls the one that would cause real
harm, so most of this file is about refusing to build a record rather than about building one.
"""

from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pytest

from cyclegraph.estimation.aggregate import (
    COMPLEMENTARY_SUPPRESSION_REASON,
    ClipObservation,
    StratumOutcome,
    build_aggregate,
    build_size_tercile_outcomes,
    floor_check,
    replicate_means,
    size_terciles,
    variance_components,
    worker_weighted_values,
)
from cyclegraph.models import K_FACTORIES_FLOOR, K_WORKERS_FLOOR, MAX_FACTORY_SHARE, Stratum

GENERATED = datetime(2026, 9, 5, tzinfo=timezone.utc)
DEFINITION = "docs/DECISIONS.md#d019"


def _corpus(n_factories: int = 10, workers_per: int = 8, clips_per: int = 3,
            hal: float = 4.0) -> list[ClipObservation]:
    return [
        ClipObservation(factory_id=f"factory_{f:03d}", worker_id=f"worker_{w:03d}",
                        hal=hal + 0.1 * ((f + w) % 5))
        for f in range(1, n_factories + 1)
        for w in range(1, workers_per + 1)
        for _ in range(clips_per)
    ]


def _build(obs: list[ClipObservation], **kw: object):  # type: ignore[no-untyped-def]
    return build_aggregate(obs, stratum="corpus", stratum_definition=DEFINITION,
                           mapping="akkas-2015-speed-dc", label_source="probe",
                           corpus_rev="3e5f87c8", generated=GENERATED, **kw)  # type: ignore[arg-type]


def test_a_stratum_clearing_the_floor_produces_a_record() -> None:
    outcome = _build(_corpus())
    assert not outcome.suppressed and outcome.aggregate is not None
    agg = outcome.aggregate
    assert agg.n_factories == 10 and agg.n_workers == 80
    assert agg.cluster_unit == "factory_id/worker_id"
    assert agg.hal_ci95[0] <= agg.hal_mean <= agg.hal_ci95[1]


def test_too_few_factories_is_suppressed_with_a_reason_not_omitted() -> None:
    """An omitted row is indistinguishable from one nobody computed."""
    outcome = _build(_corpus(n_factories=4, workers_per=20))
    assert outcome.suppressed and outcome.aggregate is None
    assert outcome.suppressed_reason is not None
    assert "factories below the floor" in outcome.suppressed_reason
    assert "4 factories" not in outcome.suppressed_reason


def test_too_few_workers_is_suppressed() -> None:
    outcome = _build(_corpus(n_factories=10, workers_per=4))
    assert outcome.suppressed
    assert outcome.suppressed_reason is not None and "workers" in outcome.suppressed_reason


def test_a_dominant_factory_is_suppressed_even_when_the_counts_clear() -> None:
    """A13. A stratum one site dominates is re-identifiable even at ten factories and a
    hundred workers, which is why the shares are a separate condition."""
    obs = _corpus(n_factories=10, workers_per=8)
    obs += [ClipObservation("factory_001", f"worker_{w:03d}", 4.0) for w in range(100, 200)]
    check = floor_check(obs)
    assert check.n_factories >= K_FACTORIES_FLOOR and check.n_workers >= K_WORKERS_FLOOR
    assert check.max_factory_share_workers > MAX_FACTORY_SHARE
    outcome = _build(obs)
    assert outcome.suppressed
    assert outcome.suppressed_reason is not None
    assert "of workers" in outcome.suppressed_reason
    assert f"{check.max_factory_share_workers:.0%}" not in outcome.suppressed_reason


def test_the_design_effect_is_the_squared_width_ratio_of_its_own_intervals() -> None:
    """The record's validator recomputes it, so a value that disagreed with the intervals it
    is printed beside could not be constructed."""
    agg = _build(_corpus()).aggregate
    assert agg is not None
    implied = ((agg.hal_ci95[1] - agg.hal_ci95[0])
               / (agg.iid_ci95_for_contrast[1] - agg.iid_ci95_for_contrast[0])) ** 2
    assert agg.design_effect == pytest.approx(implied, rel=1e-9)
    assert agg.design_effect_width_ratio == pytest.approx(agg.design_effect**0.5)


def test_clustering_widens_the_interval_relative_to_iid() -> None:
    """The whole reason H5 exists: clips from one worker are not independent observations."""
    obs = [ClipObservation(f"factory_{f:03d}", f"worker_{w:03d}", hal=4.0 + f * 0.5)
           for f in range(1, 11) for w in range(1, 9) for _ in range(5)]
    agg = _build(obs).aggregate
    assert agg is not None
    assert agg.design_effect > 1.0


def test_the_pre_registered_b_cannot_be_changed_through_the_back_door() -> None:
    with pytest.raises(ValueError, match="pre-registered"):
        _build(_corpus(), b=100)


def test_variance_components_separate_sites_from_people() -> None:
    """H4's statistic. A corpus where factories differ and workers within them do not must
    give a ratio above 1; the reverse must give one below."""
    # Workers within a factory differ *slightly* rather than not at all. Identically-valued
    # workers give a within-factory variance of exactly 0, and a ratio over zero is not "above
    # 1" -- it is undefined, and treating it as a pass is what D064 removed. The contrast the
    # test is about is a large ratio against a small one, which needs both terms to exist.
    sites = [ClipObservation(f"factory_{f:03d}", f"worker_{w:03d}", hal=float(f) + 0.01 * w)
             for f in range(1, 11) for w in range(1, 9)]
    people = [ClipObservation(f"factory_{f:03d}", f"worker_{w:03d}", hal=float(w) + 0.01 * f)
              for f in range(1, 11) for w in range(1, 9)]
    assert variance_components(sites).holds
    assert not variance_components(people).holds


def test_variance_components_use_worker_means_not_clip_counts() -> None:
    """A worker recorded more often must not weight the within-factory component; how much
    someone was filmed is a property of the corpus, not of the workforce."""
    balanced = [ClipObservation(f"factory_{f:03d}", f"worker_{w:03d}", hal=float(w))
                for f in range(1, 11) for w in range(1, 9)]
    skewed = list(balanced) + [ClipObservation("factory_001", "worker_001", 1.0)] * 50
    assert variance_components(balanced).between_worker_within_factory == pytest.approx(
        variance_components(skewed).between_worker_within_factory, rel=1e-9)


def test_a_single_factory_cannot_yield_a_between_factory_component() -> None:
    with pytest.raises(ValueError, match="at least two factories"):
        variance_components([ClipObservation("factory_001", "worker_001", 4.0)])


def test_size_terciles_split_factories_by_frame_worker_count() -> None:
    counts = {f"factory_{f:03d}": f for f in range(1, 10)}
    terciles = size_terciles(counts)
    assert terciles["factory_001"] == "size_tercile_1"
    assert terciles["factory_009"] == "size_tercile_3"
    assert set(terciles.values()) == {"size_tercile_1", "size_tercile_2", "size_tercile_3"}


def test_size_terciles_do_not_use_workers_observed_in_the_draw() -> None:
    """C1: equal sampled representation must not erase the frame's size partition."""
    counts = {
        "factory_001": 100, "factory_002": 100, "factory_003": 100,
        "factory_004": 50, "factory_005": 50, "factory_006": 50,
        "factory_007": 5, "factory_008": 5, "factory_009": 5,
    }
    terciles = size_terciles(counts)
    assert [terciles[f"factory_{f:03d}"] for f in range(1, 4)] == ["size_tercile_3"] * 3
    assert [terciles[f"factory_{f:03d}"] for f in range(4, 7)] == ["size_tercile_2"] * 3
    assert [terciles[f"factory_{f:03d}"] for f in range(7, 10)] == ["size_tercile_1"] * 3


def test_replicate_means_make_an_interval_reproducible_without_a_grouping_key() -> None:
    """`docs/DATASET_CARD.md` ships these instead of worker ids, so a reader can reproduce a
    clustered interval without being handed the thing that would let them de-aggregate."""
    obs = _corpus()
    means = replicate_means(obs)
    assert len(means) == 10_000
    agg = _build(obs).aggregate
    assert agg is not None
    lo = sorted(means)[int(0.025 * len(means))]
    assert lo == pytest.approx(agg.hal_ci95[0], abs=0.02)


def test_an_aggregate_carries_no_identifier_anywhere() -> None:
    """The schema rejects one in any string or key; this asserts the assembler does not try."""
    agg = _build(_corpus()).aggregate
    assert agg is not None
    dumped = agg.model_dump_json()
    assert "factory_0" not in dumped and "worker_0" not in dumped


def test_h4_is_not_confirmed_by_a_corpus_with_no_within_factory_information() -> None:
    """H4 asks whether exposure is set by the site or the individual. Answering it needs both
    variances, and a corpus where no factory contributed two workers has measured only one.

    `within` is then empty, its mean defaults to 0.0, `ratio` short-circuits to infinity and
    `holds` was True -- the hypothesis confirmed by data that cannot bear on it, which is the
    defect `docs/DECISIONS.md` D034 corrected for H2b, one hypothesis over (D053)."""
    singletons = [ClipObservation(f"factory_{i}", f"worker_{i}", 4.0 + i) for i in range(3)]
    components = variance_components(singletons)
    assert components.n_factories_with_two_workers == 0
    assert components.between_worker_within_factory == 0.0
    assert components.ratio == float("inf")
    assert not components.evaluable
    assert not components.holds


def test_a_corpus_with_no_variance_at_all_does_not_confirm_h4_either() -> None:
    """Identical HAL everywhere: nothing varies between sites or within them. An infinite ratio
    out of 0/0 is not evidence of anything."""
    flat = [ClipObservation(f"factory_{i}", f"worker_{j}", 4.0)
            for i in range(3) for j in range(2)]
    components = variance_components(flat)
    assert components.n_factories_with_two_workers == 3   # the data exists
    assert components.between_factory == 0.0              # but nothing varies
    assert not components.evaluable
    assert not components.holds


def test_a_measured_zero_denominator_does_not_confirm_h4() -> None:
    """The first guard tested the *numerator*. H4 is a ratio, so what must exist is the
    denominator, and it can be absent two ways: no factory contributed two workers, or every
    factory that did found no variation between them. The second is a measured 0.0, and it
    gave ratio infinity and H4 HOLDS -- D053's own defect, one term over (D064)."""
    within_zero = [ClipObservation("factory_1", "worker_1", 3.0),
                   ClipObservation("factory_1", "worker_2", 3.0),
                   ClipObservation("factory_2", "worker_3", 5.0),
                   ClipObservation("factory_2", "worker_4", 5.0)]
    components = variance_components(within_zero)
    assert components.n_factories_with_two_workers == 2      # the data exists
    assert components.between_worker_within_factory == 0.0   # and measured no variation
    assert components.ratio == float("inf")
    assert not components.evaluable
    assert not components.holds


def test_a_measured_zero_between_factory_variance_falsifies_h4_rather_than_excusing_it() -> None:
    """Workers vary and sites do not: that is H4 failing, not H4 being unevaluable. The first
    guard reported it as NOT EVALUABLE, which reads as "we could not tell" for a corpus that
    told us plainly (D064)."""
    between_zero = [ClipObservation("factory_1", "worker_1", 2.0),
                    ClipObservation("factory_1", "worker_2", 4.0),
                    ClipObservation("factory_2", "worker_3", 1.0),
                    ClipObservation("factory_2", "worker_4", 5.0)]
    components = variance_components(between_zero)
    assert components.between_factory == 0.0
    assert components.between_worker_within_factory > 0.0
    assert components.evaluable        # the comparison was made
    assert not components.holds        # and H4 lost it


def test_h4_still_evaluates_when_the_data_can_answer_it() -> None:
    """The guard must not swallow the real case."""
    real = [ClipObservation("factory_1", "worker_1", 3.0),
            ClipObservation("factory_1", "worker_2", 3.1),
            ClipObservation("factory_2", "worker_3", 7.0),
            ClipObservation("factory_2", "worker_4", 7.1)]
    components = variance_components(real)
    assert components.evaluable and components.holds and components.ratio > 1.0


# --- D083's factory-level sensitivity interval reaches the outcome (D087) --------------------

def test_an_unsuppressed_stratum_carries_the_factory_level_interval() -> None:
    """`build_aggregate` computes the factory-level interval with the registered seed and
    replicate count and puts it beside the record. Setting it to `None` there used to pass the
    whole suite: the estimator was tested and its wiring was not."""
    from cyclegraph.estimation.bootstrap import (
        BOOTSTRAP_B,
        BOOTSTRAP_SEED,
        composite_cluster_ids,
        factory_bootstrap_ci,
    )

    obs = _corpus()
    outcome = _build(obs)
    assert outcome.aggregate is not None
    assert outcome.factory_resampling95_sensitivity is not None
    lo, hi = outcome.factory_resampling95_sensitivity

    # It is the factory resample of these observations, not a copy of the registered interval.
    expected = factory_bootstrap_ci(
        [o.hal for o in obs],
        composite_cluster_ids([o.factory_id for o in obs], [o.worker_id for o in obs]),
        B=BOOTSTRAP_B, seed=BOOTSTRAP_SEED)
    assert (lo, hi) == (expected.lo, expected.hi)
    assert (lo, hi) != tuple(outcome.aggregate.hal_ci95)
    assert lo <= outcome.aggregate.hal_mean <= hi


def test_the_factory_level_interval_is_wider_when_sites_differ() -> None:
    """The reason the field exists: with all the variance between factories, resampling
    workers inside fixed factories understates it and resampling factories does not."""
    obs = [ClipObservation(factory_id=f"factory_{f:03d}", worker_id=f"worker_{w:03d}",
                           hal=3.0 + 0.4 * (f % 7))
           for f in range(1, 11) for w in range(1, 9) for _ in range(3)]
    outcome = _build(obs)
    assert outcome.aggregate is not None and outcome.factory_resampling95_sensitivity is not None
    lo, hi = outcome.factory_resampling95_sensitivity
    registered = outcome.aggregate.hal_ci95[1] - outcome.aggregate.hal_ci95[0]
    assert hi - lo > 2 * registered


def test_the_factory_level_interval_is_not_on_the_published_record() -> None:
    """It is post hoc (D083), so it sits on the outcome and never on `ExposureAggregate`,
    whose schema `CONTRACTS.md` fixes."""
    outcome = _build(_corpus())
    assert outcome.aggregate is not None
    assert "factory_ci95" not in outcome.aggregate.model_dump_json()


def test_a_suppressed_stratum_carries_no_factory_level_interval_either() -> None:
    """A stratum below the D019 floor reports nothing, and the sensitivity interval is not a
    way round that."""
    outcome = _build(_corpus(n_factories=4, workers_per=20))
    assert outcome.suppressed and outcome.factory_resampling95_sensitivity is None


# --- D097: worker weighting is arithmetic, and tercile suppression is complementary ---------

def test_worker_weighting_collapses_clip_counts_before_the_mean() -> None:
    """The confirmed defect: `weighting='worker'` used to be a label on the same clip mean.
    A worker recorded fifty extra times must still contribute once."""
    base = [
        ClipObservation(factory_id=f"factory_{f:03d}", worker_id=f"worker_{w:03d}",
                        hal=8.0 if (f, w) == (1, 1) else 4.0)
        for f in range(1, 11) for w in range(1, 9) for _ in range(3)
    ]
    skewed = list(base) + [
        ClipObservation("factory_001", "worker_001", 8.0) for _ in range(50)
    ]
    values, clusters = worker_weighted_values(skewed)
    assert len(values) == len(clusters) == 80

    base_worker = _build(base, weighting="worker").aggregate
    skewed_worker = _build(skewed, weighting="worker").aggregate
    skewed_clip = _build(skewed, weighting="clip").aggregate
    assert base_worker is not None and skewed_worker is not None and skewed_clip is not None
    assert skewed_worker.hal_mean == pytest.approx(base_worker.hal_mean, abs=1e-12)
    assert skewed_clip.hal_mean > skewed_worker.hal_mean + 0.5


def test_worker_weighted_replicate_means_match_the_worker_weighted_aggregate() -> None:
    """The release's replicate means must reproduce the same estimand the record carries."""
    obs = _corpus(n_factories=10, workers_per=8, clips_per=3)
    agg = _build(obs, weighting="worker").aggregate
    assert agg is not None
    means = replicate_means(obs, weighting="worker")
    lo = sorted(means)[int(0.025 * len(means))]
    hi = sorted(means)[int(0.975 * len(means))]
    assert lo == pytest.approx(agg.hal_ci95[0], abs=0.02)
    assert hi == pytest.approx(agg.hal_ci95[1], abs=0.02)


def _tercile_corpus(small_workers: int = 5) -> list[ClipObservation]:
    """Fifteen factories in three clean size blocks: 5, 10 and 12 workers each."""
    sizes = ([small_workers] * 5) + ([10] * 5) + ([12] * 5)
    return [
        ClipObservation(factory_id=f"factory_{f:03d}", worker_id=f"worker_{w:03d}",
                        hal=4.0 + 0.01 * f + 0.001 * w)
        for f, n_workers in enumerate(sizes, start=1)
        for w in range(1, n_workers + 1)
    ]


def _frame_counts(obs: list[ClipObservation]) -> dict[str, int]:
    workers: dict[str, set[str]] = {}
    for o in obs:
        workers.setdefault(o.factory_id, set()).add(o.worker_id)
    return {f: len(w) for f, w in workers.items()}


def _tercile_outcomes(
    obs: list[ClipObservation], counts: dict[str, int] | None = None
) -> dict[Stratum, StratumOutcome]:
    return build_size_tercile_outcomes(
        obs, factory_worker_counts=counts or _frame_counts(obs),
        stratum_definition=DEFINITION, mapping="akkas-2015-speed-dc",
        label_source="probe", corpus_rev="3e5f87c8", generated=GENERATED)


def test_an_empty_frame_tercile_is_unevaluable_not_a_producer_crash() -> None:
    counts = {f"f{i}": i * 10 for i in range(1, 7)}
    obs = [ClipObservation(factory_id=f"f{f}", worker_id=f"w{w}", hal=4.0 + 0.1 * w)
           for f in (1, 2) for w in range(3)]
    outcomes = build_size_tercile_outcomes(
        obs, factory_worker_counts=counts, stratum_definition=DEFINITION,
        mapping="akkas-2015-speed-dc", label_source="probe", corpus_rev="3e5f87c8",
        generated=GENERATED)
    assert outcomes["size_tercile_3"].unevaluable
    assert "no measured observations" in (outcomes["size_tercile_3"].unevaluable_reason or "")


def test_size_tercile_outcomes_are_worker_weighted() -> None:
    outcomes = _tercile_outcomes(_tercile_corpus(small_workers=10))
    assert all(o.aggregate is not None and o.aggregate.weighting == "worker"
               for o in outcomes.values())


def test_a_single_suppressed_tercile_forces_complementary_suppression() -> None:
    """With corpus + two published terciles, the third mean is exact algebra, not secrecy.
    Here the smallest tercile has only 25 workers and fails D019; one of the two clearing
    terciles must be withheld with it."""
    outcomes = _tercile_outcomes(_tercile_corpus(small_workers=5))
    assert outcomes["size_tercile_1"].suppressed
    assert outcomes["size_tercile_1"].suppressed_reason is not None
    assert "workers below the floor" in outcomes["size_tercile_1"].suppressed_reason
    assert "25 workers" not in outcomes["size_tercile_1"].suppressed_reason
    assert outcomes["size_tercile_2"].suppressed
    assert outcomes["size_tercile_2"].suppressed_reason == COMPLEMENTARY_SUPPRESSION_REASON
    assert outcomes["size_tercile_2"].factory_resampling95_sensitivity is None
    assert not outcomes["size_tercile_3"].suppressed


def test_no_complementary_suppression_is_needed_when_every_tercile_clears() -> None:
    outcomes = _tercile_outcomes(_tercile_corpus(small_workers=10))
    assert [s for s, o in outcomes.items() if o.suppressed] == []


# --- D098: frame strata, explicit statistical absence, and reproducibility ------------------

def test_worker_weighted_rows_have_no_degenerate_design_effect() -> None:
    """After worker collapsing, cluster and iid resampling are exactly the same procedure.
    The record must say not applicable through nulls, not publish a meaningless 1.0."""
    agg = _build(_corpus(), weighting="worker").aggregate
    assert agg is not None
    assert agg.design_effect is None
    assert agg.design_effect_width_ratio is None
    assert agg.design_effect_mc_band is None
    assert agg.iid_ci95_for_contrast is None
    dumped = agg.model_dump_json()
    assert '"design_effect":null' in dumped and '"iid_ci95_for_contrast":null' in dumped


def test_every_published_outcome_carries_the_exact_replicate_vectors() -> None:
    outcome = _build(_corpus())
    assert outcome.replicate_means is not None
    reps = outcome.replicate_means
    assert len(reps.cluster) == len(reps.factory) == 10_000
    assert reps.iid is not None and len(reps.iid) == 10_000
    # The interval is computed from this vector, not merely another run under the same seed.
    lo, hi = np.percentile(np.asarray(reps.cluster), [2.5, 97.5])
    agg = outcome.aggregate
    assert agg is not None
    assert [float(lo), float(hi)] == agg.hal_ci95
    assert outcome.factory_resampling95_sensitivity is not None
    flo, fhi = np.percentile(np.asarray(reps.factory), [2.5, 97.5])
    assert [float(flo), float(fhi)] == list(outcome.factory_resampling95_sensitivity)


def test_worker_rows_carry_cluster_and_factory_but_no_iid_replicates() -> None:
    outcome = _build(_corpus(), weighting="worker")
    assert outcome.replicate_means is not None
    assert len(outcome.replicate_means.cluster) == 10_000
    assert len(outcome.replicate_means.factory) == 10_000
    assert outcome.replicate_means.iid is None


def test_constant_worker_input_does_not_crash_the_tercile_producer() -> None:
    obs = _tercile_corpus(small_workers=10)
    flat = [ClipObservation(o.factory_id, o.worker_id, 4.0) for o in obs]
    outcomes = _tercile_outcomes(flat)
    assert all(o.aggregate is not None for o in outcomes.values())


def test_a_missing_frame_factory_fails_closed() -> None:
    obs = _tercile_corpus(small_workers=10)
    counts = _frame_counts(obs)
    del counts["factory_001"]
    with pytest.raises(ValueError, match="absent from the frame-size assignment"):
        _tercile_outcomes(obs, counts)


def test_composite_ids_refuse_separator_collisions() -> None:
    """('f/a','w1') and ('f','a/w1') would otherwise collapse into one cluster."""
    obs = _corpus()
    obs[0] = ClipObservation("factory_/a", "worker_001", 4.0)
    with pytest.raises(ValueError, match="must not contain the composite separator"):
        _build(obs)


def test_constant_clip_input_is_unevaluable_not_a_crash_or_a_false_contrast() -> None:
    obs = [ClipObservation(o.factory_id, o.worker_id, 4.0) for o in _corpus()]
    outcome = _build(obs, weighting="clip")
    assert outcome.aggregate is None
    assert outcome.unevaluable and not outcome.suppressed
    assert outcome.unevaluable_reason is not None and "no width" in outcome.unevaluable_reason
