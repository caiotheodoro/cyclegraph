"""H3, H4 and H5 as verdict files the card can read. `docs/PRE-REGISTRATION.md`, as written.

`scripts/score_hal.py --aggregate` printed H4 and the design effect and persisted neither, and
H3's check was computed nowhere, so all three would have stayed `UNTESTED` on the card after a
paid draw (`docs/DECISIONS.md` D088; D062 fixed the same defect for H2). This module holds the
three registered rules and adds no estimator.

Each record carries the two allocation figures its verdict depends on, workers per factory and
clips per worker, because H4's ratio and H5's design effect both move with them and a verdict
without them cannot be compared across allocations. Both are corpus-level ratios of counts
`ExposureAggregate` already publishes.

No record here carries a HAL value. The median, the interval and the design effect live in
`results/exposure_aggregate.json`, the one publishable record; a second copy in a verdict file
would be a second place for them to drift.
"""

from __future__ import annotations

from typing import Final, Literal

from cyclegraph.estimation.aggregate import VarianceComponents
from cyclegraph.models import ClaimStatus

H3_WINDOW: Final[tuple[float, float]] = (2.4, 6.2)
"""Pooled prospective-cohort mean of 4.3 plus or minus one SD of 1.9 (`docs/SURVEY.md` S4)."""

H5_DESIGN_EFFECT_FLOOR: Final[float] = 1.2

Arm = Literal["A", "B"]
_RUN: Final[frozenset[str]] = frozenset({"HOLDS", "FAILED"})


def _shape(n_clips: int, n_workers: int, n_factories: int) -> dict[str, float]:
    return {
        "workers_per_factory": round(n_workers / n_factories, 3),
        "clips_per_worker": round(n_clips / n_workers, 3),
    }


def h3_record(
    *, median_hal: float, nc_dc_status: str, nc_f_status: str, arm: Arm,
    n_clips: int, n_workers: int, n_factories: int, corpus_rev: str,
) -> dict[str, object]:
    """H3: the corpus median HAL on the primary path falls inside [2.4, 6.2].

    Two registered conditions come first, and either one leaves H3 `UNTESTED`:

    - "This control runs before H3 is reported." Until the duty-cycle control has a verdict,
      H3 has none.
    - The frequency control failing on the speed path switches the primary path to spectral,
      and "a switch makes the frequency control `FAILED` and H3 `UNTESTED` for v1".

    A frequency control that is itself `UNTESTED` (EPIC access unmet) does not block H3; the
    registration says that control is then reported untested "in those words" and says no more.
    """
    status: ClaimStatus
    if nc_f_status == "FAILED":
        status, reason = "UNTESTED", (
            "the frequency control failed on the speed path, which switches the primary path "
            "to spectral and makes H3 UNTESTED for v1")
    elif nc_dc_status not in _RUN:
        status, reason = "UNTESTED", (
            "the duty-cycle negative control has no verdict, and it runs before H3 is reported")
    else:
        inside = H3_WINDOW[0] <= median_hal <= H3_WINDOW[1]
        status, reason = ("HOLDS" if inside else "FAILED"), (
            "corpus median HAL on the speed path against the pooled-cohort window; a "
            "plausibility check and not an agreement statistic")
    return {
        "claim": "H3", "status": status, "arm": arm, "window": list(H3_WINDOW),
        "nc_dc_status": nc_dc_status, "nc_f_status": nc_f_status,
        **_shape(n_clips, n_workers, n_factories),
        "corpus_rev": corpus_rev, "note": reason,
    }


def h4_record(
    components: VarianceComponents, *, arm: Arm, n_clips: int, corpus_rev: str,
) -> dict[str, object]:
    """H4: between-factory variance exceeds between-worker-within-factory variance.

    "Untested under Arm B, in those words." Under Arm A the verdict is the registered ratio
    test, and a ratio whose denominator was never measured is `UNTESTED` rather than a pass
    (D053, D064).
    """
    status: ClaimStatus
    if arm == "B":
        status, reason = "UNTESTED_ARM_B", "untested under Arm B"
    elif not components.evaluable:
        status, reason = "UNTESTED", (
            "not evaluable: no factory contributed two workers, or the workers within every "
            "factory that did were identical")
    else:
        status, reason = ("HOLDS" if components.holds else "FAILED"), (
            "ratio of the between-factory to the between-worker-within-factory variance of "
            "worker-mean HAL, against 1")
    return {
        "claim": "H4", "status": status, "arm": arm,
        **_shape(n_clips, components.n_workers, components.n_factories),
        "corpus_rev": corpus_rev, "note": reason,
    }


def h5_record(
    *, design_effect: float, arm: Arm, n_clips: int, n_workers: int, n_factories: int,
    corpus_rev: str,
) -> dict[str, object]:
    """H5: the design effect, as a ratio of variances, is at least 1.2. Untested under Arm B."""
    status: ClaimStatus
    if arm == "B":
        status, reason = "UNTESTED_ARM_B", "untested under Arm B"
    else:
        status, reason = ("HOLDS" if design_effect >= H5_DESIGN_EFFECT_FLOOR else "FAILED"), (
            "design effect clustered over factory_id/worker_id, as a ratio of variances, "
            "against 1.2")
    return {
        "claim": "H5", "status": status, "arm": arm,
        **_shape(n_clips, n_workers, n_factories),
        "corpus_rev": corpus_rev, "note": reason,
    }
