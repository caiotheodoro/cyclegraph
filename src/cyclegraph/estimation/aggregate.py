"""`ExposureAggregate`: the published unit, and the only one. `docs/METHOD.md` E8.

`docs/ARCHITECTURE.md` calls the aggregation floor *"the seam that matters most in this
repository"*, and the reason it is a seam and not a habit is that the same pipeline that
flags injury risk also yields per-worker productivity surveillance. The floor is what
separates them.

The schema does most of the enforcing: `ExposureAggregate` has no field that can carry an
identifier, its validator rejects any string that looks like one anywhere in the record, and
`n_factories`, `n_workers` and the two dominance shares are required with no default. What
this module adds is the part a schema cannot do -- **computing the shares honestly and
refusing to build a record when they fail**, returning a suppression reason instead.

A stratum below the floor is **printed as suppressed, never omitted** (`docs/DECISIONS.md`
D019). An omitted row is indistinguishable from a row that was never computed; a suppressed
one tells a reader that a number exists and is being withheld, which is the honest shape of
this constraint.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from collections.abc import Mapping as MappingABC, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal

from cyclegraph.estimation.bootstrap import (
    BOOTSTRAP_B,
    BOOTSTRAP_SEED,
    bootstrap_ci_from_means,
    cluster_bootstrap_means,
    composite_cluster_ids,
    design_effect,
    factory_bootstrap_means,
    iid_bootstrap_means,
)
from cyclegraph.models import (
    K_FACTORIES_FLOOR,
    K_WORKERS_FLOOR,
    MAX_FACTORY_SHARE,
    ExposureAggregate,
    LabelSource,
    Mapping,
    Stratum,
)

DESIGN_EFFECT_MC_BAND: Final[float] = 0.05
"""The design effect is computed from the two intervals it is compared against, so it agrees
with them exactly; this band is the Monte Carlo slack a reader should allow at B = 10,000, not
a tolerance this module needs."""

QUANTILES: Final[tuple[int, ...]] = (10, 50, 90)


@dataclass(frozen=True, slots=True)
class ClipObservation:
    """One clip's HAL and the two identifiers that make it non-independent."""

    factory_id: str
    worker_id: str
    hal: float


@dataclass(frozen=True, slots=True)
class VarianceComponents:
    """H4: is exposure set by how a site is organised, or by the individual?"""

    between_factory: float
    between_worker_within_factory: float
    n_factories: int
    n_workers: int
    n_factories_with_two_workers: int = 0
    """How many factories contributed any within-factory information at all. Zero means the
    denominator of H4's ratio was never measured, only defaulted."""

    @property
    def ratio(self) -> float:
        if self.between_worker_within_factory <= 0:
            return float("inf")
        return self.between_factory / self.between_worker_within_factory

    @property
    def evaluable(self) -> bool:
        """Whether H4's comparison was made against anything.

        It compares two variances as a **ratio**, so what has to exist is the *denominator*.
        Two ways it can be absent, and only the second was caught at first:

        - No factory contributed two workers, so `within` is an empty list and its mean
          defaults to 0.0. Nothing was measured.
        - Every factory that did contribute two workers found no variation between them, so
          `within` is a measured 0.0.

        Either way `ratio` short-circuits to infinity and H4 would be **confirmed by a zero
        denominator**. The first guard tested `between_factory > 0` instead -- the numerator --
        which let the second case through and, worse, reported a measured between-factory
        variance of zero as NOT EVALUABLE when it is a clean falsification: ratio 0.0 is at or
        below 1 and H4 is falsified, which the record should say (D064).
        """
        return (self.n_factories_with_two_workers > 0
                and self.between_worker_within_factory > 0.0)

    @property
    def holds(self) -> bool:
        """H4 is falsified if the ratio is at or below 1, and unsupported if never evaluated."""
        return self.evaluable and self.ratio > 1.0


def variance_components(observations: Sequence[ClipObservation]) -> VarianceComponents:
    """Between-factory variance against between-worker-within-factory variance.

    Computed over *worker* means rather than clips, so a worker with many clips does not
    weight the within-factory component by how much they were recorded -- which is a property
    of the corpus's sampling, not of the workforce.
    """
    by_factory: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for obs in observations:
        by_factory[obs.factory_id][obs.worker_id].append(obs.hal)
    if len(by_factory) < 2:
        raise ValueError("a between-factory component needs at least two factories")

    worker_means: dict[str, list[float]] = {
        factory: [statistics.fmean(v) for v in workers.values()]
        for factory, workers in by_factory.items()
    }
    factory_means = [statistics.fmean(means) for means in worker_means.values()]
    within = [statistics.variance(means) for means in worker_means.values() if len(means) > 1]
    return VarianceComponents(
        between_factory=statistics.variance(factory_means),
        between_worker_within_factory=statistics.fmean(within) if within else 0.0,
        n_factories=len(by_factory),
        n_workers=sum(len(w) for w in by_factory.values()),
        n_factories_with_two_workers=len(within),
    )


@dataclass(frozen=True, slots=True)
class FloorCheck:
    """What D019 asks of a stratum before it may be published."""

    n_clips: int
    n_factories: int
    n_workers: int
    max_factory_share_workers: float
    max_factory_share_clips: float

    @property
    def failures(self) -> tuple[str, ...]:
        out: list[str] = []
        if self.n_factories < K_FACTORIES_FLOOR:
            out.append(f"factories below the floor of {K_FACTORIES_FLOOR}")
        if self.n_workers < K_WORKERS_FLOOR:
            out.append(f"workers below the floor of {K_WORKERS_FLOOR}")
        if self.max_factory_share_workers > MAX_FACTORY_SHARE:
            out.append(f"one factory holds {self.max_factory_share_workers:.0%} of workers")
        if self.max_factory_share_clips > MAX_FACTORY_SHARE:
            out.append(f"one factory holds {self.max_factory_share_clips:.0%} of clips")
        return tuple(out)

    @property
    def clears(self) -> bool:
        return not self.failures


def floor_check(observations: Sequence[ClipObservation]) -> FloorCheck:
    """The dominance shares are computed here rather than asserted, because a stratum that
    one site dominates is re-identifiable even when the counts clear (D019, A13)."""
    if not observations:
        raise ValueError("a floor check over no clips is not a result")
    clips_by_factory: dict[str, int] = defaultdict(int)
    workers_by_factory: dict[str, set[str]] = defaultdict(set)
    for obs in observations:
        clips_by_factory[obs.factory_id] += 1
        workers_by_factory[obs.factory_id].add(obs.worker_id)
    n_workers = sum(len(w) for w in workers_by_factory.values())
    return FloorCheck(
        n_clips=len(observations),
        n_factories=len(clips_by_factory),
        n_workers=n_workers,
        max_factory_share_workers=max(len(w) for w in workers_by_factory.values()) / n_workers,
        max_factory_share_clips=max(clips_by_factory.values()) / len(observations),
    )


@dataclass(frozen=True, slots=True)
class ReplicateMeans:
    """The replicate vectors behind every interval an outcome publishes.

    No grouping key appears here. `iid` is present only when the iid contrast is meaningful;
    for a worker-collapsed row it is structurally absent, because cluster and iid resampling
    would be the same resampling of the same one-row-per-worker vector.
    """

    cluster: tuple[float, ...]
    factory: tuple[float, ...]
    iid: tuple[float, ...] | None


@dataclass(frozen=True, slots=True)
class StratumOutcome:
    """Either a publishable aggregate, or the reason there is not one.

    `suppressed_reason` is printed rather than the row being dropped: an omitted row is
    indistinguishable from one nobody computed.
    """

    stratum: Stratum
    aggregate: ExposureAggregate | None
    suppressed_reason: str | None
    # Post hoc within-draw heterogeneity contrast, resampling whole factories (D083, D098).
    # It sits on the outcome and not on `ExposureAggregate`; it is not a finite-release or
    # superpopulation confidence interval. None exactly when the row is not published.
    factory_resampling95_sensitivity: tuple[float, float] | None = None
    replicate_means: ReplicateMeans | None = None
    unevaluable_reason: str | None = None

    @property
    def suppressed(self) -> bool:
        """Withheld for a privacy/suppression reason, as distinct from unevaluable."""
        return self.aggregate is None and self.unevaluable_reason is None

    @property
    def unevaluable(self) -> bool:
        return self.unevaluable_reason is not None


def worker_weighted_values(
    observations: Sequence[ClipObservation],
) -> tuple[list[float], list[str]]:
    """One row per worker -- the worker mean -- and the worker's composite cluster id.

    D019 requires stratum estimates to be worker-weighted. Collapsing clips before the
    bootstrap is what makes that true: a worker with ten times as much footage is one
    cluster, not ten times as much of the mean. The count of clips remains on the record;
    it is a property of the input, not a weight.
    """
    grouped: dict[str, list[float]] = {}
    clusters = composite_cluster_ids([o.factory_id for o in observations],
                                     [o.worker_id for o in observations])
    for cluster, obs in zip(clusters, observations, strict=True):
        grouped.setdefault(cluster, []).append(obs.hal)
    ids = list(grouped)
    return [statistics.fmean(grouped[c]) for c in ids], ids


def build_aggregate(
    observations: Sequence[ClipObservation],
    *,
    stratum: Stratum,
    stratum_definition: str,
    mapping: Mapping,
    label_source: LabelSource,
    corpus_rev: str,
    generated: datetime,
    weighting: Literal["worker", "clip"] = "clip",
    aggregate_id: str | None = None,
    seed: int = BOOTSTRAP_SEED,
    b: int = BOOTSTRAP_B,
) -> StratumOutcome:
    """Assemble one publishable row, or suppress it and say why.

    `weighting="worker"` is the worker mean of worker means: every worker contributes
    once, however many clips the corpus happens to carry for them. Before D097 the word
    was only written onto the record while the arithmetic remained clip-weighted.
    """
    if b != BOOTSTRAP_B:
        raise ValueError(
            f"B is pre-registered at {BOOTSTRAP_B} and the record's schema fixes it there; "
            f"a different B is a different pre-registration"
        )
    if not observations:
        return StratumOutcome(
            stratum=stratum, aggregate=None, suppressed_reason=None,
            unevaluable_reason="no measured observations in this frame-defined stratum",
        )
    check = floor_check(observations)
    if not check.clears:
        return StratumOutcome(stratum=stratum, aggregate=None,
                              suppressed_reason="; ".join(check.failures))

    if weighting == "worker":
        values, clusters = worker_weighted_values(observations)
    else:
        values = [o.hal for o in observations]
        clusters = composite_cluster_ids([o.factory_id for o in observations],
                                         [o.worker_id for o in observations])
    cluster_means = cluster_bootstrap_means(values, clusters, B=b, seed=seed)
    clustered = bootstrap_ci_from_means(
        cluster_means, method="cluster-bootstrap",
        clusters=len(set(clusters)), B=b, seed=seed)
    factory_means = factory_bootstrap_means(values, clusters, B=b, seed=seed)
    by_factory = bootstrap_ci_from_means(
        factory_means, method="factory-bootstrap",
        clusters=len({o.factory_id for o in observations}), B=b, seed=seed)
    mean = statistics.fmean(values)

    iid_means_tuple: tuple[float, ...] | None = None
    effect_ratio: float | None = None
    effect_width: float | None = None
    effect_band: float | None = None
    iid_interval: list[float] | None = None
    if weighting == "clip":
        iid_means = iid_bootstrap_means(values, B=b, seed=seed)
        iid = bootstrap_ci_from_means(iid_means, method="iid", clusters=None, B=b, seed=seed)
        try:
            effect = design_effect(clustered, iid)
        except ValueError:
            return StratumOutcome(
                stratum=stratum, aggregate=None, suppressed_reason=None,
                unevaluable_reason=(
                    "the clip-level iid contrast has no width; the design effect is not "
                    "defined and no clip-weighted aggregate is publishable"
                ),
            )
        iid_means_tuple = tuple(float(m) for m in iid_means)
        effect_ratio = effect.variance_ratio
        effect_width = effect.width_ratio
        effect_band = DESIGN_EFFECT_MC_BAND
        iid_interval = [iid.lo, iid.hi]
    # For worker weighting there is exactly one value per composite worker cluster. Cluster
    # resampling and iid resampling then resample the same vector in the same way, so the
    # contrast is mathematically degenerate rather than evidence of design effect 1. The
    # schema represents it as explicit nulls: not applicable, never a measured 1.0 (D098).

    return StratumOutcome(
        stratum=stratum,
        suppressed_reason=None,
        factory_resampling95_sensitivity=(by_factory.lo, by_factory.hi),
        replicate_means=ReplicateMeans(
            cluster=tuple(float(m) for m in cluster_means),
            factory=tuple(float(m) for m in factory_means),
            iid=iid_means_tuple,
        ),
        aggregate=ExposureAggregate(
            aggregate_id=aggregate_id or f"{stratum.replace('_', '-')}-v1",
            stratum=stratum,
            stratum_definition=stratum_definition,
            n_clips=check.n_clips,
            n_workers=check.n_workers,
            n_factories=check.n_factories,
            max_factory_share_workers=check.max_factory_share_workers,
            max_factory_share_clips=check.max_factory_share_clips,
            mapping=mapping,
            label_source=label_source,
            hal_mean=mean,
            hal_ci95=[clustered.lo, clustered.hi],
            interval_type="within_draw_resampling",
            hal_quantiles={f"p{q}": _percentile(values, q) for q in QUANTILES},
            cluster_unit="factory_id/worker_id",
            weighting=weighting,
            estimand="measured_draw",
            design_effect=effect_ratio,
            design_effect_width_ratio=effect_width,
            design_effect_mc_band=effect_band,
            bootstrap_b=10_000,
            seed=seed,
            iid_ci95_for_contrast=iid_interval,
            aggregation_reason=(
                f"stratum clears the D019 floor: {check.n_factories} factories, "
                f"{check.n_workers} workers, no site above {MAX_FACTORY_SHARE:.0%}"
            ),
            corpus_rev=corpus_rev,
            generated=generated,
        ),
    )


def _percentile(values: Sequence[float], q: int) -> float:
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (q / 100.0) * (len(ordered) - 1)
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def size_terciles(factory_worker_counts: MappingABC[str, int]) -> dict[str, Stratum]:
    """Factory-size terciles from the pinned-release sampling frame, never from the draw.

    The input is the whole frame's worker count per factory. Passing counts derived only
    from measured observations is the defect D098 removes: a worker with no sampled eligible
    clip is still part of the factory's size even though it contributes no exposure value.
    The mapping itself is internal because it names factories; only the tercile rows leave
    the machine.
    """
    if len(factory_worker_counts) < 3:
        raise ValueError("factory-size terciles need at least three frame factories")
    if any(n <= 0 for n in factory_worker_counts.values()):
        raise ValueError("every frame factory needs a positive worker count")
    ordered = sorted(factory_worker_counts, key=lambda f: (factory_worker_counts[f], f))
    third = max(len(ordered) // 3, 1)
    out: dict[str, Stratum] = {}
    for i, factory in enumerate(ordered):
        if i < third:
            out[factory] = "size_tercile_1"
        elif i < 2 * third:
            out[factory] = "size_tercile_2"
        else:
            out[factory] = "size_tercile_3"
    return out


TERCILE_ORDER: Final[tuple[Stratum, ...]] = (
    "size_tercile_1", "size_tercile_2", "size_tercile_3")

COMPLEMENTARY_SUPPRESSION_REASON: Final[str] = (
    "complementary suppression: another size tercile is suppressed; publishing this row "
    "beside the corpus total and the remaining tercile could allow the suppressed row's "
    "mean to be recovered by differencing"
)


def apply_complementary_suppression(
    outcomes: dict[Stratum, StratumOutcome],
) -> dict[Stratum, StratumOutcome]:
    """Withhold a second tercile when exactly one is suppressed.

    The corpus total is a published row. With all three tercile weights recoverable from
    the published counts, total minus two published tercile means can determine the third
    tercile mean exactly when the corpus row and the strata use the same weights. Because
    the v1.6 corpus row is clip-weighted and the strata are worker-weighted, exact recovery
    is not guaranteed in every configuration; suppression is conservative because the
    weighting and clip-count distribution do not make the algebra impossible in general.
    Suppressing only the below-floor row can therefore publish it in algebra rather than
    in print. When two or more rows are already suppressed no single
    published row completes the system, so no extra row need be hidden.
    """
    suppressed = [s for s in TERCILE_ORDER if outcomes[s].suppressed]
    published = [s for s in TERCILE_ORDER if outcomes[s].aggregate is not None]
    if len(suppressed) != 1 or len(published) < 2:
        return outcomes
    out = dict(outcomes)
    for stratum in TERCILE_ORDER:
        if stratum in published:
            out[stratum] = StratumOutcome(
                stratum=stratum,
                aggregate=None,
                suppressed_reason=COMPLEMENTARY_SUPPRESSION_REASON,
            )
            return out
    return out


def build_size_tercile_outcomes(
    observations: Sequence[ClipObservation],
    *,
    factory_worker_counts: MappingABC[str, int],
    stratum_definition: str,
    mapping: Mapping,
    label_source: LabelSource,
    corpus_rev: str,
    generated: datetime,
    seed: int = BOOTSTRAP_SEED,
    b: int = BOOTSTRAP_B,
) -> dict[Stratum, StratumOutcome]:
    """Build the three D019 size-tercile rows, worker-weighted, with complementary suppression.

    This is the only tercile producer. It never emits factory ids: they are used here to
    partition the input and are absent from every `ExposureAggregate` it returns.
    """
    assignment = size_terciles(factory_worker_counts)
    observed_factories = {obs.factory_id for obs in observations}
    if not observed_factories <= set(assignment):
        raise ValueError(
            "the measured draw contains a factory absent from the frame-size assignment; "
            "the tercile producer fails closed rather than deriving sizes from the draw"
        )
    outcomes: dict[Stratum, StratumOutcome] = {}
    for stratum in TERCILE_ORDER:
        subset = [obs for obs in observations if assignment[obs.factory_id] == stratum]
        outcomes[stratum] = build_aggregate(
            subset,
            stratum=stratum,
            stratum_definition=stratum_definition,
            mapping=mapping,
            label_source=label_source,
            corpus_rev=corpus_rev,
            generated=generated,
            weighting="worker",
            seed=seed,
            b=b,
        )
    return apply_complementary_suppression(outcomes)


def replicate_means(observations: Sequence[ClipObservation], *, seed: int = BOOTSTRAP_SEED,
                    b: int = BOOTSTRAP_B,
                    weighting: Literal["worker", "clip"] = "clip") -> list[float]:
    """The B replicate means, so every published interval is reproducible from the release
    without shipping a grouping key (`docs/DATASET_CARD.md`)."""
    if weighting == "worker":
        values, clusters = worker_weighted_values(observations)
    else:
        values = [o.hal for o in observations]
        clusters = composite_cluster_ids([o.factory_id for o in observations],
                                         [o.worker_id for o in observations])
    return [float(m) for m in cluster_bootstrap_means(values, clusters, B=b, seed=seed)]
