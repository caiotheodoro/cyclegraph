"""Excess carpal tunnel cases implied by a HAL under-read. No force term, no I/O."""

from __future__ import annotations

import math


def excess_cases_per_1000(delta_hal: float, hr_per_unit: float, base_per_100py: float) -> float:
    """Excess cases per 1,000 worker-years at a log-linear per-unit hazard ratio.

    A hazard ratio below one yields a negative excess. That is the cohort interval speaking;
    the caller reports it rather than clipping it to zero.
    """
    if delta_hal < 0 or hr_per_unit <= 0 or base_per_100py < 0:
        raise ValueError(
            "an under-read is non-negative, a hazard ratio positive, a rate non-negative")
    return 10.0 * base_per_100py * (math.pow(hr_per_unit, delta_hal) - 1.0)


def days_away(cases: float, median_days: float) -> float:
    """Days for cases that lose time, at the median; not days for every case."""
    if cases < 0 or median_days < 0:
        raise ValueError("cases and median days are non-negative")
    return cases * median_days
