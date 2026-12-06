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

import math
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
    *, median_hal: float, nc_dc_status: str, nc_f_status: str, h2c_status: str, arm: Arm,
    n_clips: int, n_workers: int, n_factories: int, corpus_rev: str,
) -> dict[str, object]:
    """H3: the measured-draw median HAL on the primary path falls inside [2.4, 6.2].

    Registered conditions come first, and any one leaves H3 `UNTESTED`:

    - The switch to spectral-primary. It has two registered triggers, "detector coverage
      below 60% of scored frames on the pilot, or the frequency control failing on the speed
      path", and "a switch makes the frequency control `FAILED` and H3 `UNTESTED` for v1".
      The pilot trigger is read as H2c `FAILED`: "H2c failing is the pre-registered trigger
      for the spectral path to become primary". D088 checked the second trigger only (D089).
    - "This control runs before H3 is reported." Until the duty-cycle control has a verdict,
      H3 has none.
    - A duty-cycle control that ran and failed. The registration says H3's plausibility
      "would be meaningless" then, and does not say what H3's status is. `UNTESTED` is the
      reading that reports nothing from a meaningless check; D088 reported H3 beside the
      failed control, and D089 replaces that default until the owner rules.
    - A median that is not a number. Nothing was measured, and an unmeasured value is not a
      falsification (the rule H4 already follows, D053).

    A frequency control that is itself `UNTESTED` (EPIC access unmet) does not block H3; the
    registration says that control is then reported untested "in those words" and says no more.
    An H2c that is `UNTESTED` does not block it either: the trigger is a failure.
    """
    status: ClaimStatus
    if nc_f_status == "FAILED":
        status, reason = "UNTESTED", (
            "the frequency control failed on the speed path, which switches the primary path "
            "to spectral and makes H3 UNTESTED for v1")
    elif h2c_status == "FAILED":
        status, reason = "UNTESTED", (
            "H2c failed on the pilot, which switches the primary path to spectral and makes "
            "H3 UNTESTED for v1")
    elif nc_dc_status not in _RUN:
        status, reason = "UNTESTED", (
            "the duty-cycle negative control has no verdict, and it runs before H3 is reported")
    elif nc_dc_status == "FAILED":
        status, reason = "UNTESTED", (
            "the duty-cycle negative control failed, so a plausibility check would be "
            "meaningless; H3 is not reported")
    elif math.isnan(median_hal):
        status, reason = "UNTESTED", "no median was measured"
    else:
        inside = H3_WINDOW[0] <= median_hal <= H3_WINDOW[1]
        status, reason = ("HOLDS" if inside else "FAILED"), (
            "measured-draw median HAL on the speed path against the pooled-cohort window; a "
            "plausibility check and not an agreement statistic")
    return {
        "claim": "H3", "status": status, "arm": arm, "window": list(H3_WINDOW),
        "nc_dc_status": nc_dc_status, "nc_f_status": nc_f_status, "h2c_status": h2c_status,
        **_shape(n_clips, n_workers, n_factories),
        "corpus_rev": corpus_rev, "note": reason,
    }


def h4_record(
    components: VarianceComponents, *, arm: Arm, n_clips: int, corpus_rev: str,
) -> dict[str, object]:
    """H4: within the measured draw, between-factory variance exceeds between-worker variance.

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
            "within-draw ratio of the between-factory to the between-worker-within-factory "
            "variance of worker-mean HAL, against 1")
    return {
        "claim": "H4", "status": status, "arm": arm,
        **_shape(n_clips, components.n_workers, components.n_factories),
        "corpus_rev": corpus_rev, "note": reason,
    }


def h5_record(
    *, design_effect: float, arm: Arm, n_clips: int, n_workers: int, n_factories: int,
    corpus_rev: str,
) -> dict[str, object]:
    """H5: the design effect, as a ratio of variances, is at least 1.2. Untested under Arm B.
    A design effect that is not a number was not measured and is `UNTESTED` (D089)."""
    status: ClaimStatus
    if arm == "B":
        status, reason = "UNTESTED_ARM_B", "untested under Arm B"
    elif math.isnan(design_effect):
        status, reason = "UNTESTED", "no design effect was measured"
    else:
        status, reason = ("HOLDS" if design_effect >= H5_DESIGN_EFFECT_FLOOR else "FAILED"), (
            "within-draw design effect clustered over factory_id/worker_id, as a ratio of "
            "variances, against 1.2")
    return {
        "claim": "H5", "status": status, "arm": arm,
        **_shape(n_clips, n_workers, n_factories),
        "corpus_rev": corpus_rev, "note": reason,
    }
