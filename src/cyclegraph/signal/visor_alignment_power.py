"""Synthetic resolution simulator for a corrected VISOR alignment check.

Everything here is synthetic machinery evidence. No VISOR annotation, detection row, frame,
or pooled terminal value is an input. The model is deliberately simple: a hand box is an
axis-aligned square, motion between frames translates it, independent detector jitter is
Gaussian, and the non-temporal mask/box mismatch is one multiplicative overlap factor. It
exists to measure the resolution of the corrected gate proposed after D096, not to estimate
any real effect.

The corrected gate under study is the one D096 described as a successor requirement: for
each nonzero candidate shift in ``(-2, -1, 1, 2)``, the participant-level interval of the
unshifted mean best hand share minus the shifted mean must exclude zero on the positive side.
Nothing here decides whether using that gate is machinery repair or a new measurement.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Final, Mapping, Sequence, cast

import numpy as np
import numpy.typing as npt

Array = npt.NDArray[np.float64]

CONTRAST_SHIFTS: Final[tuple[int, ...]] = (-2, -1, 1, 2)
TRUE_ALIGNMENT_ERRORS: Final[tuple[int, ...]] = (0, 1, 2)
MAX_MISMATCH_FRAMES: Final[int] = 4
SUPPORT_SHARE: Final[float] = 0.1
Z95: Final[float] = 1.959964

# A fixed synthetic contract. These are spanning values, not measurements and not fits to
# the terminal VISOR artifact. In particular 0.6 is a chosen imperfect-overlap scale, the
# speed grid spans motion too small to resolve through motion that is easy to resolve, and
# CONTRAST_NOISE_SD is an irreducible paired-overlap noise floor rather than a fitted value.
MEDIAN_SPEEDS_PX: Final[tuple[float, ...]] = (
    0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 4.0, 8.0)
JITTER_SDS_PX: Final[tuple[float, ...]] = (0.0, 2.0)
WITHIN_PARTICIPANT_SPREADS: Final[tuple[float, ...]] = (0.25, 0.75)
BETWEEN_PARTICIPANT_SPREAD: Final[float] = 0.25
BASE_OVERLAP_MEAN: Final[float] = 0.6
BASE_OVERLAP_SD: Final[float] = 0.08
BOX_WIDTH_MEAN_PX: Final[float] = 100.0
BOX_WIDTH_SD_PX: Final[float] = 20.0
BOX_WIDTH_MIN_PX: Final[float] = 60.0
BOX_WIDTH_MAX_PX: Final[float] = 160.0
CONTRAST_NOISE_SD: Final[float] = 0.005
POPULATION_CLUSTERS: Final[int] = 512
MAX_HANDS_PER_PARTICIPANT: Final[int] = 256
HANDS_GRID: Final[tuple[int, ...]] = (64, 256)
PARTICIPANTS_GRID: Final[tuple[int, ...]] = (10, 31, 60)
RNG_SEED: Final[int] = 20261212
BOOTSTRAP_REPLICATES: Final[int] = 256
BOOTSTRAP_B: Final[int] = 1000

# The post hoc/manual-reference lines, plus the one registered line H1a. They are printed
# as comparison lines only; the simulator does not read or alter any claim status.
DECISION_LINES: Final[dict[str, float]] = {
    "h1a_registered_share_error": 0.05,
    "d093_post_hoc_share_error_clause": 0.25,
    "v1_post_hoc_usable_recall": 0.9,
    "v2_post_hoc_gain_ceiling": 0.9,
    "v3_post_hoc_informative_balanced_accuracy": 0.5,
}


@dataclass(frozen=True, slots=True)
class Scenario:
    """One synthetic error-distribution regime."""

    median_speed_px_per_frame: float
    detector_jitter_sd_px: float
    within_participant_spread: float


@dataclass(frozen=True, slots=True)
class SyntheticPopulation:
    """Cluster-ratio populations and marginal geometry for one scenario."""

    scenario: Scenario
    clusters: int
    max_hands: int
    mean_share_by_mismatch: dict[int, float]
    support_recall_by_mismatch: dict[int, float]
    # contrast_rows[true_error][shift][hands_per_participant] is a matrix column represented
    # as one array of participant-ratio values in the population.
    contrast_rows: dict[int, dict[int, dict[int, Array]]]


def _finite_array(name: str, value: Array) -> None:
    if value.dtype != np.float64 or not np.all(np.isfinite(value)):
        raise ValueError(f"{name} must be a finite float64 array")


def shifted_square_overlap(dx: Array | float, dy: Array | float, width: Array | float) -> Array:
    """Overlap share of two equal axis-aligned squares under translation.

    This is exact geometry for the deliberately square synthetic support. It is not a mask
    model. Inputs are broadcast by NumPy and must be finite; widths must be positive.
    """
    x, y, w = np.broadcast_arrays(
        np.asarray(dx, dtype=np.float64), np.asarray(dy, dtype=np.float64),
        np.asarray(width, dtype=np.float64))
    if not (np.all(np.isfinite(x)) and np.all(np.isfinite(y)) and np.all(np.isfinite(w))):
        raise ValueError("overlap inputs must be finite")
    if np.any(w <= 0.0):
        raise ValueError("square width must be positive")
    overlap = np.maximum(0.0, 1.0 - np.abs(x) / w) * np.maximum(0.0, 1.0 - np.abs(y) / w)
    return cast(Array, np.asarray(overlap, dtype=np.float64))


def gate_outcome(intervals: Mapping[int, tuple[float, float]]) -> str:
    """Classify the corrected gate from (lower, upper) intervals at each contrast shift.

    `passes_aligned` means every interval is positive. `detected_misalignment` means at
    least one interval is negative. Otherwise the gate is unresolved; unresolved is a
    fail-closed non-pass, not evidence of either alignment or misalignment.
    """
    if set(intervals) != set(CONTRAST_SHIFTS):
        raise ValueError("one interval for each corrected-gate contrast shift is required")
    values: list[tuple[float, float]] = []
    for shift in CONTRAST_SHIFTS:
        lo, hi = intervals[shift]
        if not (math.isfinite(lo) and math.isfinite(hi)) or lo > hi:
            raise ValueError("each interval must be finite and ordered")
        values.append((lo, hi))
    if all(lo > 0.0 for lo, _ in values):
        return "passes_aligned"
    if any(hi < 0.0 for _, hi in values):
        return "detected_misalignment"
    return "unresolved"


def normal_cdf(x: float) -> float:
    """Standard normal CDF without a scipy dependency at this boundary."""
    return 0.5 * math.erfc(-x / math.sqrt(2.0))


def power_bounds(cluster_rows: Array, participants: int, *, z: float = Z95) -> dict[str, Any]:
    """Asymptotic marginal power bounds for the all-four-positive corrected gate.

    The rows are independent participant-level paired contrasts in CONTRAST_SHIFTS order.
    Marginal pass probabilities are exact under a normal approximation. The minimum marginal
    is an upper bound for the joint all-four pass probability; the Bonferroni expression is
    a conservative lower bound. No precision is invented between those bounds.
    """
    rows = np.asarray(cluster_rows, dtype=np.float64)
    if rows.ndim != 2 or rows.shape[1] != len(CONTRAST_SHIFTS) or rows.shape[0] < 2:
        raise ValueError("cluster rows must be a two-dimensional array with four contrast columns")
    _finite_array("cluster rows", rows)
    if participants < 2:
        raise ValueError("at least two participants are required")
    if not math.isfinite(z) or z <= 0.0:
        raise ValueError("z must be positive and finite")
    mean = rows.mean(axis=0)
    covariance = np.cov(rows, rowvar=False, bias=False) / float(participants)
    variances = np.diag(covariance)
    if np.any(variances < 0.0):
        raise ValueError("covariance diagonal cannot be negative")
    ses = np.sqrt(variances)
    marginal: dict[str, float] = {}
    for shift, mu, se in zip(CONTRAST_SHIFTS, mean, ses):
        if se == 0.0:
            power = 1.0 if mu > 0.0 else 0.0
        else:
            power = normal_cdf(float(mu / se) - z)
        marginal[str(shift)] = power
    upper = min(marginal.values())
    lower = max(0.0, 1.0 - sum(1.0 - p for p in marginal.values()))
    return {
        "participants": participants,
        "mean_contrast": {str(s): float(m) for s, m in zip(CONTRAST_SHIFTS, mean)},
        "standard_error": {str(s): float(v) for s, v in zip(CONTRAST_SHIFTS, ses)},
        "marginal_pass_power": marginal,
        "joint_pass_power_bonferroni_lower_bound": lower,
        "joint_pass_power_upper_bound": upper,
    }


def simulate_population(scenario: Scenario, *, clusters: int = POPULATION_CLUSTERS,
                        max_hands: int = MAX_HANDS_PER_PARTICIPANT,
                        hands_grid: Sequence[int] = HANDS_GRID,
                        seed: int = RNG_SEED) -> SyntheticPopulation:
    """Generate the fixed synthetic hierarchical population for one scenario.

    Participant movement scale is lognormal; within-participant frame-to-frame displacement
    is lognormal around that scale. Direction is uniform. For an exact same-frame pair the
    positional error variance is one jitter draw; for a mismatched pair it is two independent
    jitter draws plus hand translation. Negative true alignment errors are symmetric and are
    therefore represented by the positive-error rows.
    """
    if clusters < 2 or max_hands < 2:
        raise ValueError("clusters and max_hands must both be at least two")
    hands_values = tuple(int(h) for h in hands_grid)
    if not hands_values or any(h < 2 or h > max_hands for h in hands_values):
        raise ValueError("hands_grid values must be within [2, max_hands]")
    if sorted(set(hands_values)) != list(hands_values):
        raise ValueError("hands_grid must be unique and ascending")
    if scenario.median_speed_px_per_frame <= 0.0 or scenario.detector_jitter_sd_px < 0.0:
        raise ValueError("scenario speed must be positive and jitter nonnegative")
    if scenario.within_participant_spread <= 0.0:
        raise ValueError("within-participant spread must be positive")

    scenario_seed = int(
        scenario.median_speed_px_per_frame * 1_000_000
        + scenario.detector_jitter_sd_px * 10_000
        + scenario.within_participant_spread * 100)
    rng = np.random.default_rng([seed, scenario_seed])
    shape = (clusters, max_hands)
    participant_scale = np.exp(rng.normal(0.0, BETWEEN_PARTICIPANT_SPREAD, (clusters, 1)))
    speed = (scenario.median_speed_px_per_frame * participant_scale
             * np.exp(rng.normal(0.0, scenario.within_participant_spread, shape)))
    width = np.clip(rng.normal(BOX_WIDTH_MEAN_PX, BOX_WIDTH_SD_PX, shape),
                    BOX_WIDTH_MIN_PX, BOX_WIDTH_MAX_PX)
    angle = rng.uniform(0.0, 2.0 * math.pi, shape)
    base = np.clip(rng.normal(BASE_OVERLAP_MEAN, BASE_OVERLAP_SD, shape), 0.25, 0.9)

    shares: list[Array] = []
    mean_share: dict[int, float] = {}
    support_recall: dict[int, float] = {}
    cos_angle = np.cos(angle)
    sin_angle = np.sin(angle)
    for mismatch in range(MAX_MISMATCH_FRAMES + 1):
        jitter_scale = scenario.detector_jitter_sd_px * (1.0 if mismatch == 0 else math.sqrt(2.0))
        dx = speed * mismatch * cos_angle + jitter_scale * rng.normal(0.0, 1.0, shape)
        dy = speed * mismatch * sin_angle + jitter_scale * rng.normal(0.0, 1.0, shape)
        share = base * shifted_square_overlap(dx, dy, width)
        shares.append(share)
        mean_share[mismatch] = float(share.mean())
        support_recall[mismatch] = float((share >= SUPPORT_SHARE).mean())

    contrasts: dict[int, dict[int, dict[int, Array]]] = {}
    for true_error in TRUE_ALIGNMENT_ERRORS:
        by_shift: dict[int, dict[int, Array]] = {}
        for shift in CONTRAST_SHIFTS:
            mismatch = abs(shift - true_error)
            if mismatch > MAX_MISMATCH_FRAMES:
                raise AssertionError("fixed grids exceed the simulated mismatch support")
            difference = (shares[true_error] - shares[mismatch]
                          + CONTRAST_NOISE_SD * rng.normal(0.0, 1.0, shape))
            cumulative = np.cumsum(difference, axis=1)
            by_hands: dict[int, Array] = {}
            for hands in hands_values:
                by_hands[hands] = (cumulative[:, hands - 1] / float(hands)).copy()
            by_shift[shift] = by_hands
        contrasts[true_error] = by_shift

    return SyntheticPopulation(
        scenario=scenario,
        clusters=clusters,
        max_hands=max_hands,
        mean_share_by_mismatch=mean_share,
        support_recall_by_mismatch=support_recall,
        contrast_rows=contrasts,
    )


def population_matrix(population: SyntheticPopulation, true_error: int, hands: int) -> Array:
    """Population rows in CONTRAST_SHIFTS order for one true error and cluster size."""
    if true_error not in population.contrast_rows:
        raise ValueError("true alignment error is outside the simulated grid")
    columns: list[Array] = []
    for shift in CONTRAST_SHIFTS:
        by_hands = population.contrast_rows[true_error][shift]
        if hands not in by_hands:
            raise ValueError("hands-per-participant value is outside the simulated grid")
        columns.append(by_hands[hands])
    return np.column_stack(columns)


def bootstrap_gate_power(cluster_rows: Array, *, participants: int,
                         replicates: int = BOOTSTRAP_REPLICATES,
                         bootstrap_b: int = BOOTSTRAP_B,
                         seed: int = RNG_SEED) -> dict[str, Any]:
    """Small deterministic Monte Carlo of participant resampling plus percentile bootstrap.

    This is a numerical check on the asymptotic bounds, not the artifact's primary estimator.
    The input rows are participant ratio vectors from a fixed synthetic superpopulation;
    participants are drawn with replacement from it, and the within-dataset percentile
    bootstrap mirrors the corrected gate's participant resampling ratio in mean-only form.
    """
    rows = np.asarray(cluster_rows, dtype=np.float64)
    if rows.ndim != 2 or rows.shape[1] != len(CONTRAST_SHIFTS) or rows.shape[0] < participants:
        raise ValueError("cluster rows must have four columns and at least participants rows")
    _finite_array("cluster rows", rows)
    if participants < 2 or replicates < 2 or bootstrap_b < 20:
        raise ValueError("participants/replicates must be >=2 and bootstrap_b >=20")
    rng = np.random.default_rng(seed)
    counts = {"passes_aligned": 0, "detected_misalignment": 0, "unresolved": 0}
    probabilities = np.ones(participants, dtype=np.float64) / float(participants)
    for _ in range(replicates):
        sample = rows[rng.integers(0, rows.shape[0], size=participants)]
        weights = rng.multinomial(participants, probabilities, size=bootstrap_b).astype(np.float64)
        boot = (weights @ sample) / float(participants)
        lo = np.percentile(boot, 2.5, axis=0)
        hi = np.percentile(boot, 97.5, axis=0)
        outcome = gate_outcome({s: (float(lower), float(upper))
                                for s, lower, upper in zip(CONTRAST_SHIFTS, lo, hi)})
        counts[outcome] += 1
    out: dict[str, Any] = {
        "participants": participants,
        "monte_carlo_replicates": replicates,
        "bootstrap_B": bootstrap_b,
    }
    for outcome, count in counts.items():
        probability = count / float(replicates)
        out[f"{outcome}_probability"] = probability
        out[f"{outcome}_monte_carlo_se"] = math.sqrt(
            probability * (1.0 - probability) / float(replicates))
    return out


def contact_markov_ceiling(prevalence: float, mean_positive_run_frames: float,
                           mismatch_frames: int) -> dict[str, float]:
    """Balanced-accuracy ceiling of exact labels separated by a stationary two-state chain.

    This isolates temporal mismatch in contact status. It is not a model of manipulation,
    exertion, or either real labeller. The positive transition rate is the reciprocal of the
    chosen mean positive run length; the negative rate follows from the prevalence.
    """
    if not 0.0 < prevalence < 1.0:
        raise ValueError("prevalence must be inside (0, 1)")
    if mean_positive_run_frames <= 0.0 or mismatch_frames < 0:
        raise ValueError("positive run length must be positive and mismatch nonnegative")
    p10 = 1.0 / mean_positive_run_frames
    p01 = prevalence * p10 / (1.0 - prevalence)
    if p01 + p10 >= 1.0:
        raise ValueError("the prevalence/run-length pair is not a valid positive-run chain")
    rho = 1.0 - p01 - p10
    rho_lag = rho ** mismatch_frames
    recall_positive = prevalence + (1.0 - prevalence) * rho_lag
    recall_negative = (1.0 - prevalence) + prevalence * rho_lag
    return {
        "recall_positive": recall_positive,
        "recall_negative": recall_negative,
        "balanced_accuracy_ceiling": 0.5 * (recall_positive + recall_negative),
    }


def scenario_grid() -> list[Scenario]:
    """The frozen synthetic scenario grid."""
    return [Scenario(speed, jitter, spread)
            for speed in MEDIAN_SPEEDS_PX
            for jitter in JITTER_SDS_PX
            for spread in WITHIN_PARTICIPANT_SPREADS]


def exact_synthetic_fixtures() -> list[dict[str, Any]]:
    """Small exact positive, negative and unresolved fixtures embedded in the artifact."""
    strong = {s: (0.02, 0.05) for s in CONTRAST_SHIFTS}
    negative = {s: (0.02, 0.05) for s in CONTRAST_SHIFTS}
    negative[1] = (-0.05, -0.01)
    unresolved = {s: (-0.01, 0.03) for s in CONTRAST_SHIFTS}
    return [
        {
            "name": "positive_control_strong_aligned_contrast",
            "synthetic": True,
            "intervals": {str(k): list(v) for k, v in strong.items()},
            "expected_outcome": "passes_aligned",
        },
        {
            "name": "negative_control_one_frame_misalignment",
            "synthetic": True,
            "intervals": {str(k): list(v) for k, v in negative.items()},
            "expected_outcome": "detected_misalignment",
        },
        {
            "name": "zero_contrast_fails_closed_unresolved",
            "synthetic": True,
            "intervals": {str(k): list(v) for k, v in unresolved.items()},
            "expected_outcome": "unresolved",
        },
        {
            "name": "square_overlap_translation_fixture",
            "synthetic": True,
            "input": {"dx": 10.0, "dy": 20.0, "width": 100.0},
            "expected_overlap": 0.72,
        },
    ]
