"""Explicitly limited post hoc H4M/H5M estimators.

These are not registered H4/H5. Registered H4/H5 remain within-measured-draw quantities under
v1.7.0. H4M/H5M are model-based quantities conditional on a stated Gaussian nested-effects
approximation and on the fixed probability allocation. They exist so the allocation redesign
can be validated structurally before exposure, not to upgrade the registered claims by file
name.

Missing HAL is measurement nonresponse. This module never silently complete-cases it into a
release-wide estimate: the caller must choose the explicitly narrow `responder_only` target
or provide inverse-response weights under a frozen missingness model.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import statistics
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Final, Literal

H5M_FLOOR: Final[float] = 1.2
MODEL_VERSION: Final[str] = "cyclegraph.h4m_h5m_model/v1"

MissingnessPolicy = Literal["responder_only", "inverse_response"]
BoundaryRule = Literal["zero"]


class AbsentVarianceDenominator(ValueError):
    """A variance-component denominator is absent rather than merely estimated as zero."""


@dataclass(frozen=True, slots=True)
class MissingnessModelRef:
    """Frozen provenance for inverse-response weights.

    The hash is over the canonical JSON missingness specification, not over private data.
    `weight_kind` is deliberately explicit: response weights are inverse conditional
    response probabilities, never frequency weights or unlabelled case weights.
    """

    model_id: str
    version: str
    specification_sha256: str
    weight_kind: Literal["inverse_probability"]
    fit_provenance: str

    def __post_init__(self) -> None:
        if not self.model_id or not self.version:
            raise ValueError("a frozen missingness model needs an id and version")
        if len(self.specification_sha256) != 64 or any(
            c not in "0123456789abcdef" for c in self.specification_sha256
        ):
            raise ValueError("missingness model specification hash is lowercase sha256")
        if self.weight_kind != "inverse_probability":
            raise ValueError("response weights must be inverse probabilities")
        if not self.fit_provenance:
            raise ValueError("a frozen missingness model needs fit/specification provenance")


def frozen_missingness_model(
    model_id: str,
    version: str,
    specification: Mapping[str, object],
    *,
    fit_provenance: str,
) -> MissingnessModelRef:
    """Build the machine-readable frozen reference required for inverse-response weighting."""
    canonical = json.dumps(specification, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return MissingnessModelRef(
        model_id=model_id,
        version=version,
        specification_sha256=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        weight_kind="inverse_probability",
        fit_provenance=fit_provenance,
    )


@dataclass(frozen=True, slots=True)
class WeightedHalObservation:
    """One sampled clip's measurement state and exact allocation provenance.

    Identifiers are internal clustering keys. They are never serialized to a public artifact.
    """

    factory_id: str
    worker_id: str
    hal: float | None
    missing_reason: str | None
    design_weight: float
    response_weight: float = 1.0
    missingness_model: MissingnessModelRef | None = None

    def __post_init__(self) -> None:
        if self.design_weight <= 0.0 or not math.isfinite(self.design_weight):
            raise ValueError("a design weight is positive and finite")
        if self.response_weight <= 0.0 or not math.isfinite(self.response_weight):
            raise ValueError("a response weight is positive and finite")
        if self.hal is None and self.missing_reason is None:
            raise ValueError("missing HAL requires a missingness reason")
        if self.hal is not None and not (0.0 <= self.hal <= 10.0):
            raise ValueError("HAL is on the 0--10 scale")


@dataclass(frozen=True, slots=True)
class VarianceMomentEstimate:
    """A transparent moment approximation to the nested random-effects components.

    The estimator is deliberately explicit rather than labelled pseudo-REML. Boundary values
    are truncated at zero and marked; negative components are never interpreted as negative
    variance.
    """

    sigma_factory: float
    sigma_worker: float
    sigma_residual: float
    raw_sigma_factory: float
    raw_sigma_worker: float
    boundary: tuple[str, ...]
    n_factories: int
    n_workers: int
    n_clips: int
    estimand: str

    @property
    def ratio_h4m(self) -> float:
        if self.sigma_worker <= 0.0:
            return math.inf if self.sigma_factory > 0.0 else math.nan
        return self.sigma_factory / self.sigma_worker

    @property
    def evaluable_h4m(self) -> bool:
        return self.sigma_worker > 0.0 and self.n_workers > self.n_factories


@dataclass(frozen=True, slots=True)
class H4MH5MEstimate:
    moments: VarianceMomentEstimate
    deff_h5m: float
    effective_clip_count: float
    normalized_weight_hash_input: tuple[float, ...]
    missing_clips: int
    missingness_reason_counts: tuple[tuple[str, int], ...]
    observed_clips: int
    missingness_policy: MissingnessPolicy
    missingness_model: MissingnessModelRef | None
    model_version: str

    @property
    def evaluable_h5m(self) -> bool:
        return math.isfinite(self.deff_h5m) and self.deff_h5m > 0.0


@dataclass(frozen=True, slots=True)
class BootstrapReplicateAccounting:
    """Frozen accounting for every requested bootstrap replicate.

    Counts are quantity-specific diagnostics rather than a partition: a zero H4M denominator
    ordinarily also produces a NaN or infinite ratio, and an inevaluable fit affects both
    quantities. The interval rule is stricter than counting requires — any nonfinite or
    inevaluable replicate for a quantity makes that quantity's bootstrap interval
    unavailable. Nonfinite values are therefore never silently filtered into a narrower
    empirical distribution.
    """

    requested: int
    inevaluable_replicates: int
    h4m_nan_replicates: int
    h4m_infinite_replicates: int
    h4m_zero_or_absent_denominator_replicates: int
    h5m_nan_replicates: int
    h5m_infinite_replicates: int
    h5m_nonpositive_replicates: int

    @property
    def h4m_invalid_replicates(self) -> int:
        return (
            self.inevaluable_replicates
            + self.h4m_nan_replicates + self.h4m_infinite_replicates
        )

    @property
    def h5m_invalid_replicates(self) -> int:
        return (
            self.inevaluable_replicates
            + self.h5m_nan_replicates + self.h5m_infinite_replicates
            + self.h5m_nonpositive_replicates
        )


@dataclass(frozen=True, slots=True)
class UncertainH4MH5M:
    estimate: H4MH5MEstimate
    h4m_interval: tuple[float, float] | None
    h5m_interval: tuple[float, float] | None
    bootstrap_replicates: int
    failed_replicates: int
    uncertainty_kind: Literal["cluster_bootstrap_model_conditional", "parametric_bootstrap_model_conditional"]
    h4m_status: str
    h5m_status: str
    replicate_accounting: BootstrapReplicateAccounting


def _worker_key(obs: WeightedHalObservation) -> tuple[str, str]:
    return (obs.factory_id, obs.worker_id)


def enforced_missingness_model(
    observations: Sequence[WeightedHalObservation], *, policy: MissingnessPolicy,
) -> MissingnessModelRef | None:
    """Enforce the frozen provenance demanded before inverse-response weights are used."""
    if policy == "responder_only":
        return None
    refs = {o.missingness_model for o in observations}
    if len(refs) != 1 or None in refs:
        raise ValueError(
            "inverse_response requires one frozen missingness-model id/version/hash on every row"
        )
    ref = next(iter(refs))
    assert ref is not None  # narrowed by the membership check above
    if any(o.response_weight < 1.0 for o in observations):
        raise ValueError("inverse-probability response weights cannot be below one")
    return ref


def responder_rows(
    observations: Sequence[WeightedHalObservation], *, policy: MissingnessPolicy,
) -> tuple[list[WeightedHalObservation], int]:
    """Apply the frozen nonresponse target; refuse to pretend responders are the release."""
    if policy not in ("responder_only", "inverse_response"):
        raise ValueError("missingness policy must be responder_only or inverse_response")
    enforced_missingness_model(observations, policy=policy)
    missing = sum(1 for o in observations if o.hal is None)
    valid = [o for o in observations if o.hal is not None]
    if not valid:
        raise ValueError("no valid HAL responders; variance components are infeasible")
    return valid, missing


def estimate_moments(
    observations: Sequence[WeightedHalObservation], *, policy: MissingnessPolicy = "responder_only",
) -> VarianceMomentEstimate:
    """Moment approximation for `y_ic = mu + u_f + v_i + e_ic`.

    Inverse inclusion/response weights are used in worker means and in the weight hash. The
    variance components themselves are model-conditional variance parameters, not finite-
    population design variances. This separation is deliberate: weights do not manufacture
    second-order inclusion probabilities.
    """
    valid, _missing = responder_rows(observations, policy=policy)
    by_factory: dict[str, dict[str, list[WeightedHalObservation]]] = defaultdict(
        lambda: defaultdict(list))
    for obs in valid:
        by_factory[obs.factory_id][obs.worker_id].append(obs)
    if len(by_factory) < 2:
        raise ValueError("H4M needs at least two factories")

    worker_summaries: dict[tuple[str, str], tuple[float, float]] = {}
    residual_sse = 0.0
    residual_df = 0.0
    for factory, workers in by_factory.items():
        for worker, rows in workers.items():
            ys = [float(o.hal) for o in rows if o.hal is not None]
            weights = [o.design_weight * o.response_weight for o in rows if o.hal is not None]
            n = len(ys)
            weight_total = sum(weights)
            mean = sum(w * y for w, y in zip(weights, ys, strict=True)) / weight_total
            # Within-worker design weights are constant under simple random clip sampling and
            # therefore cancel. Response weights do not when missingness is outcome-dependent;
            # they enter the worker mean, the residual weighted sum of squares and the
            # effective within-worker sample size. This is a moment approximation under the
            # frozen response model, not a claim that weighting removes outcome-dependent bias.
            sum_w2 = sum(w * w for w in weights)
            effective_n = weight_total * weight_total / sum_w2 if sum_w2 > 0.0 else 0.0
            worker_summaries[(factory, worker)] = (mean, effective_n)
            if n >= 2 and effective_n > 1.0:
                numerator = sum(
                    w * (y - mean) ** 2 for w, y in zip(weights, ys, strict=True)
                )
                denominator = weight_total - sum_w2 / weight_total
                if denominator <= 0.0:
                    continue
                weighted_variance = numerator / denominator
                residual_sse += weighted_variance * (effective_n - 1.0)
                residual_df += effective_n - 1.0
    if residual_df == 0.0:
        raise AbsentVarianceDenominator("no worker contributes two valid clips; within-worker variance is absent")
    sigma_e = max(0.0, residual_sse / residual_df)

    noise_by_worker = {k: sigma_e / n_eff for k, (_mean, n_eff) in worker_summaries.items()}
    factory_means: dict[str, float] = {}
    factory_noise: dict[str, float] = {}
    sse_worker = 0.0
    worker_df = 0
    mean_noise: list[float] = []
    for factory, workers in by_factory.items():
        keys = [(factory, w) for w in workers]
        means = [worker_summaries[k][0] for k in keys]
        if not means:
            continue
        fm = statistics.fmean(means)
        factory_means[factory] = fm
        m = len(means)
        # Noise variance of an equally worker-weighted factory mean. `provisional_sw` is zero
        # at this pass; the worker component is subtracted again below rather than hidden.
        factory_noise[factory] = sum(
            noise_by_worker[k] for k in keys
        ) / float(m * m)
        if m >= 2:
            sse_worker += sum((x - fm) ** 2 for x in means)
            worker_df += m - 1
            mean_noise.extend(noise_by_worker[k] for k in keys)
    if worker_df == 0:
        raise AbsentVarianceDenominator("no factory contributes two workers; H4M denominator is absent")
    raw_worker = sse_worker / worker_df
    mean_noise_value = statistics.fmean(mean_noise) if mean_noise else 0.0
    sigma_w_raw = raw_worker - mean_noise_value
    sigma_w = max(0.0, sigma_w_raw)

    # Recompute factory mean noise including the fitted worker component. This is a moment
    # approximation, not iterative REML; its status is written on every artifact.
    for factory, workers in by_factory.items():
        keys = [(factory, w) for w in workers]
        m = len(keys)
        factory_noise[factory] = sum(
            sigma_w + noise_by_worker[k] for k in keys
        ) / float(m * m)
    fmeans = list(factory_means.values())
    raw_factory = statistics.variance(fmeans) if len(fmeans) >= 2 else math.nan
    sigma_f_raw = raw_factory - statistics.fmean(factory_noise.values())
    sigma_f = max(0.0, sigma_f_raw)

    boundary: list[str] = []
    if sigma_w_raw < 0.0:
        boundary.append("worker_component_truncated_at_zero")
    if sigma_f_raw < 0.0:
        boundary.append("factory_component_truncated_at_zero")
    estimand = (
        "valid_hal_responder_model_conditional" if policy == "responder_only"
        else "inverse_response_weighted_model_conditional"
    )
    return VarianceMomentEstimate(
        sigma_factory=sigma_f,
        sigma_worker=sigma_w,
        sigma_residual=sigma_e,
        raw_sigma_factory=sigma_f_raw,
        raw_sigma_worker=sigma_w_raw,
        boundary=tuple(boundary),
        n_factories=len(by_factory),
        n_workers=len(worker_summaries),
        n_clips=len(valid),
        estimand=estimand,
    )


def normalized_analysis_weights(rows: Sequence[WeightedHalObservation]) -> tuple[float, ...]:
    weights = [o.design_weight * o.response_weight for o in rows]
    total = sum(weights)
    if total <= 0.0:
        raise ValueError("analysis weights have no positive total")
    return tuple(w / total for w in weights)


def hierarchical_deff(
    rows: Sequence[WeightedHalObservation], moments: VarianceMomentEstimate,
) -> float:
    """The constrained covariance contrast `w^T Sigma_A w / w^T Sigma_I w`.

    Both covariance matrices use the same constrained variance components
    `max(raw_moment, 0)`. `Sigma_A` is the nested covariance matrix implied by those
    components and `Sigma_I = sigma_T^2 I` preserves the same total variance. This is the
    exact positive-dependence design-effect contrast documented for H5M. It is intentionally
    one-sided: because the fitted covariance model is constrained to be a covariance model,
    the statistic is not asked to represent negative variance or negative dependence.
    """
    valid = [o for o in rows if o.hal is not None]
    if len(valid) != moments.n_clips:
        raise ValueError("deff rows must be the same responder rows as the variance fit")
    weights = normalized_analysis_weights(valid)
    total_var = moments.sigma_factory + moments.sigma_worker + moments.sigma_residual
    sum_w2 = sum(w * w for w in weights)
    if total_var <= 0.0 or sum_w2 <= 0.0:
        return math.nan
    by_worker: dict[tuple[str, str], float] = defaultdict(float)
    by_factory: dict[str, float] = defaultdict(float)
    for obs, weight in zip(valid, weights, strict=True):
        by_worker[_worker_key(obs)] += weight
        by_factory[obs.factory_id] += weight
    # Numerator and denominator use the same constrained covariance components. Raw negative
    # moment estimates remain visible beside the fit as boundary diagnostics, but they are not
    # covariance parameters and never enter only one side of the contrast.
    numerator = (
        moments.sigma_residual * sum_w2
        + moments.sigma_worker * sum(v * v for v in by_worker.values())
        + moments.sigma_factory * sum(v * v for v in by_factory.values())
    )
    denominator = total_var * sum_w2
    return numerator / denominator


def estimate_h4m_h5m(
    observations: Sequence[WeightedHalObservation], *, policy: MissingnessPolicy = "responder_only",
) -> H4MH5MEstimate:
    missingness_model = enforced_missingness_model(observations, policy=policy)
    valid, missing = responder_rows(observations, policy=policy)
    reason_counts: dict[str, int] = {}
    for obs in observations:
        if obs.hal is None:
            reason = obs.missing_reason or "unknown"
            reason_counts[reason] = reason_counts.get(reason, 0) + 1
    moments = estimate_moments(valid, policy=policy)
    deff = hierarchical_deff(valid, moments)
    weights = normalized_analysis_weights(valid)
    eff = 1.0 / sum(w * w for w in weights)
    return H4MH5MEstimate(
        moments=moments,
        deff_h5m=deff,
        effective_clip_count=eff,
        normalized_weight_hash_input=weights,
        missing_clips=missing,
        missingness_reason_counts=tuple(sorted(reason_counts.items())),
        observed_clips=len(valid),
        missingness_policy=policy,
        missingness_model=missingness_model,
        model_version=MODEL_VERSION,
    )


def _clone_with_indices(rows: Sequence[WeightedHalObservation], indices: Sequence[int]) -> list[WeightedHalObservation]:
    return [rows[i] for i in indices]


def _parametric_rows(
    template: Sequence[WeightedHalObservation], moments: VarianceMomentEstimate, rng: random.Random,
) -> list[WeightedHalObservation]:
    """Simulate one hierarchical Gaussian replicate on the fixed allocation template."""
    factories = sorted({o.factory_id for o in template})
    by_factory: dict[str, list[WeightedHalObservation]] = defaultdict(list)
    for obs in template:
        by_factory[obs.factory_id].append(obs)
    out: list[WeightedHalObservation] = []
    sf = math.sqrt(max(0.0, moments.sigma_factory))
    sw = math.sqrt(max(0.0, moments.sigma_worker))
    se = math.sqrt(max(0.0, moments.sigma_residual))
    for factory in factories:
        factory_effect = rng.gauss(0.0, sf)
        workers = sorted({o.worker_id for o in by_factory[factory]})
        for worker in workers:
            worker_effect = rng.gauss(0.0, sw)
            rows = [o for o in by_factory[factory] if o.worker_id == worker]
            for obs in rows:
                out.append(WeightedHalObservation(
                    factory_id=obs.factory_id,
                    worker_id=obs.worker_id,
                    hal=min(10.0, max(0.0, 4.0 + factory_effect + worker_effect + rng.gauss(0.0, se))),
                    missing_reason=None,
                    design_weight=obs.design_weight,
                    response_weight=obs.response_weight,
                    missingness_model=obs.missingness_model,
                ))
    return out


@dataclass(slots=True)
class _BootstrapCounter:
    requested: int
    inevaluable_replicates: int = 0
    h4m_nan_replicates: int = 0
    h4m_infinite_replicates: int = 0
    h4m_zero_or_absent_denominator_replicates: int = 0
    h5m_nan_replicates: int = 0
    h5m_infinite_replicates: int = 0
    h5m_nonpositive_replicates: int = 0

    def count_estimate(self, est: H4MH5MEstimate) -> None:
        ratio = est.moments.ratio_h4m
        if est.moments.sigma_worker <= 0.0:
            self.h4m_zero_or_absent_denominator_replicates += 1
        if math.isnan(ratio):
            self.h4m_nan_replicates += 1
        elif math.isinf(ratio):
            self.h4m_infinite_replicates += 1
        if math.isnan(est.deff_h5m):
            self.h5m_nan_replicates += 1
        elif math.isinf(est.deff_h5m):
            self.h5m_infinite_replicates += 1
        elif est.deff_h5m <= 0.0:
            self.h5m_nonpositive_replicates += 1

    def freeze(self) -> BootstrapReplicateAccounting:
        return BootstrapReplicateAccounting(
            requested=self.requested,
            inevaluable_replicates=self.inevaluable_replicates,
            h4m_nan_replicates=self.h4m_nan_replicates,
            h4m_infinite_replicates=self.h4m_infinite_replicates,
            h4m_zero_or_absent_denominator_replicates=(
                self.h4m_zero_or_absent_denominator_replicates
            ),
            h5m_nan_replicates=self.h5m_nan_replicates,
            h5m_infinite_replicates=self.h5m_infinite_replicates,
            h5m_nonpositive_replicates=self.h5m_nonpositive_replicates,
        )


def parametric_bootstrap_h4m_h5m(
    observations: Sequence[WeightedHalObservation], *, policy: MissingnessPolicy = "responder_only",
    b: int = 200, seed: int = 777,
) -> UncertainH4MH5M:
    """Gaussian model-conditional parametric bootstrap on the fixed allocation.

    This is the uncertainty path matching the amended estimand: the hierarchical model and
    allocation template are explicit. Under inverse-response weighting it is additionally
    conditional on the observed responder template and the frozen response propensities; the
    missingness-selection process is not propagated as an extra source of uncertainty. It is
    not a finite-population design-based interval and does not use second-order inclusion
    probabilities. Every requested replicate is accounted for. If any replicate is
    inevaluable, NaN, infinite, or nonpositive for a quantity, that quantity's interval is
    unavailable rather than computed from the silently filtered survivors.
    """
    if b <= 0:
        raise ValueError("the bootstrap replicate count is positive")
    point = estimate_h4m_h5m(observations, policy=policy)
    valid, _missing = responder_rows(observations, policy=policy)
    rng = random.Random(seed)
    ratios: list[float] = []
    deffs: list[float] = []
    counter = _BootstrapCounter(requested=b)
    for _ in range(b):
        replicate = _parametric_rows(valid, point.moments, rng)
        try:
            est = estimate_h4m_h5m(replicate, policy=policy)
        except AbsentVarianceDenominator:
            counter.inevaluable_replicates += 1
            counter.h4m_zero_or_absent_denominator_replicates += 1
            continue
        except ValueError:
            counter.inevaluable_replicates += 1
            continue
        counter.count_estimate(est)
        if math.isfinite(est.moments.ratio_h4m):
            ratios.append(est.moments.ratio_h4m)
        if math.isfinite(est.deff_h5m) and est.deff_h5m > 0.0:
            deffs.append(est.deff_h5m)
    accounting = counter.freeze()
    h4_interval = _finite_interval(
        ratios, requested=b, invalid_replicates=accounting.h4m_invalid_replicates,
    )
    h5_interval = _finite_interval(
        deffs, requested=b, invalid_replicates=accounting.h5m_invalid_replicates,
    )
    return UncertainH4MH5M(
        estimate=point,
        h4m_interval=h4_interval,
        h5m_interval=h5_interval,
        bootstrap_replicates=b,
        failed_replicates=accounting.inevaluable_replicates,
        uncertainty_kind="parametric_bootstrap_model_conditional",
        h4m_status=_h4_status(point, h4_interval),
        h5m_status=_h5_status(point, h5_interval),
        replicate_accounting=accounting,
    )


def bootstrap_h4m_h5m(
    observations: Sequence[WeightedHalObservation], *, policy: MissingnessPolicy = "responder_only",
    b: int = 200, seed: int = 777,
) -> UncertainH4MH5M:
    """Factory-cluster bootstrap intervals for the model-conditional quantities.

    Resampling factories is appropriate only for the explicitly model-based/superpopulation
    reading. Each draw of a factory is relabelled as a distinct bootstrap cluster while its
    within-factory worker structure is preserved, so two draws of one source factory never
    collapse into one larger cluster under the original identifier or collide with an
    identifier already present in the input. It is not
    finite-population variance of the fixed pinned-release factories, and the artifact carries
    that limitation in `uncertainty_kind`.
    """
    if b <= 0:
        raise ValueError("the bootstrap replicate count is positive")
    point = estimate_h4m_h5m(observations, policy=policy)
    valid, _missing = responder_rows(observations, policy=policy)
    by_factory: dict[str, list[WeightedHalObservation]] = defaultdict(list)
    for obs in valid:
        by_factory[obs.factory_id].append(obs)
    factories = sorted(by_factory)
    rng = random.Random(seed)
    ratios: list[float] = []
    deffs: list[float] = []
    counter = _BootstrapCounter(requested=b)
    for _ in range(b):
        chosen = [rng.choice(factories) for _ in factories]
        replicate: list[WeightedHalObservation] = []
        for copy_index, factory in enumerate(chosen):
            bootstrap_factory = f"bootstrap-cluster-{copy_index}"
            for obs in by_factory[factory]:
                replicate.append(replace(obs, factory_id=bootstrap_factory))
        try:
            est = estimate_h4m_h5m(replicate, policy=policy)
        except AbsentVarianceDenominator:
            counter.inevaluable_replicates += 1
            counter.h4m_zero_or_absent_denominator_replicates += 1
            continue
        except ValueError:
            counter.inevaluable_replicates += 1
            continue
        counter.count_estimate(est)
        if math.isfinite(est.moments.ratio_h4m):
            ratios.append(est.moments.ratio_h4m)
        if math.isfinite(est.deff_h5m) and est.deff_h5m > 0.0:
            deffs.append(est.deff_h5m)
    accounting = counter.freeze()
    h4_interval = _finite_interval(
        ratios, requested=b, invalid_replicates=accounting.h4m_invalid_replicates,
    )
    h5_interval = _finite_interval(
        deffs, requested=b, invalid_replicates=accounting.h5m_invalid_replicates,
    )
    return UncertainH4MH5M(
        estimate=point,
        h4m_interval=h4_interval,
        h5m_interval=h5_interval,
        bootstrap_replicates=b,
        failed_replicates=accounting.inevaluable_replicates,
        uncertainty_kind="cluster_bootstrap_model_conditional",
        h4m_status=_h4_status(point, h4_interval),
        h5m_status=_h5_status(point, h5_interval),
        replicate_accounting=accounting,
    )


def _finite_interval(
    values: Sequence[float], *, requested: int, invalid_replicates: int,
) -> tuple[float, float] | None:
    """Percentile interval only when every requested replicate was finite and evaluable."""
    if invalid_replicates or len(values) != requested or len(values) < 20:
        return None
    finite = sorted(values)
    if len(finite) != len(values) or any(not math.isfinite(v) for v in finite):
        raise AssertionError("nonfinite bootstrap values reached the interval quantile")
    lo = finite[math.floor(0.025 * (len(finite) - 1))]
    hi = finite[math.ceil(0.975 * (len(finite) - 1))]
    return (lo, hi)


def _h4_status(point: H4MH5MEstimate, interval: tuple[float, float] | None) -> str:
    if not point.moments.evaluable_h4m or math.isnan(point.moments.ratio_h4m):
        return "INFEASIBLE_ZERO_OR_ABSENT_DENOMINATOR"
    if interval is None:
        return "INDETERMINATE_UNCERTAINTY_UNAVAILABLE"
    if interval[0] > 1.0:
        return "HOLDS_WITH_UNCERTAINTY"
    if interval[1] <= 1.0:
        return "FAILED_WITH_UNCERTAINTY"
    return "INDETERMINATE"


def _h5_status(point: H4MH5MEstimate, interval: tuple[float, float] | None) -> str:
    if not point.evaluable_h5m:
        return "INFEASIBLE_NO_VALID_DESIGN_EFFECT"
    if interval is None:
        return "INDETERMINATE_UNCERTAINTY_UNAVAILABLE"
    if interval[0] >= H5M_FLOOR:
        return "HOLDS_WITH_UNCERTAINTY"
    if interval[1] < H5M_FLOOR:
        return "FAILED_WITH_UNCERTAINTY"
    return "INDETERMINATE"


def hal_missingness_bounds(
    valid_values: Sequence[float], n_missing: int, statistic: Literal["mean"],
) -> tuple[float, float]:
    """Best/worst-case HAL bounds for a responder-only descriptive mean on the 0--10 scale."""
    if statistic != "mean":
        raise ValueError("only the mean bound is implemented")
    if not valid_values:
        return (0.0, 10.0) if n_missing else (math.nan, math.nan)
    total = sum(valid_values)
    n = len(valid_values) + n_missing
    return (total / n, (total + 10.0 * n_missing) / n)
