"""The negative controls: their registered rules, and the statistics D092 fixed for a
control corpus measured on its own.

Two things live here and they are kept apart. The first is the registered rule for each
control (`docs/PRE-REGISTRATION.md`, "Negative controls"): a factory-minus-control gap
against a threshold, which needs both sides. The second is what `docs/DECISIONS.md` D092
reads from a control corpus when the factory side does not exist: a level, a joint
arithmetic reading against H3's window, and a paired comparison inside the control corpus.
The second can never produce a verdict on the first, and nothing in this module lets it:
`nc_frequency_record` and `nc_duty_cycle_record` return `UNTESTED` unless both sides are
admissible.

No function here takes or returns an identifier. A side is a corpus-level summary.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal

import numpy as np

from cyclegraph.estimation.verdicts import H3_WINDOW
from cyclegraph.exposure.hal import hal_akkas_2015

NC_F_HAL_GAP: Final[float] = 0.5
"""Registered: "factory − EPIC HAL gap ≥ 0.5 on the speed path"."""
NC_DC_DUTY_GAP: Final[float] = 0.25
NC_DC_HAL_GAP: Final[float] = 1.0
"""Registered: "factory − Ego4D duty-cycle gap ≥ 0.25 and HAL gap ≥ 1.0 on the primary path"."""
PRIMARY_MAPPING: Final[str] = "akkas-2015-speed-dc"

C3_MIN_VIDEOS: Final[int] = 6
C3_MIN_INSTANTS: Final[int] = 40
C3_ALPHA_FIRST: Final[float] = 0.025
"""D092: the first Holm step over the two tests of the family at a familywise 0.05."""
REPETITIVE_VERBS: Final[frozenset[str]] = frozenset({
    "wash", "cut", "mix", "dry", "shake", "scrape", "scrub", "peel", "knead", "rub", "brush",
    "grate", "sharpen", "crush", "pat", "sprinkle"})
"""D092's repetitive set, fixed from verb class names before any frame was decoded."""

Status = Literal["HOLDS", "FAILED", "UNTESTED"]


@dataclass(frozen=True, slots=True)
class Side:
    """One side of a control: a corpus-level summary and what entitles it to be judged."""

    corpus: str
    registered: bool
    """True only for a registered draw (factory) or a control sample the owner has ruled is
    the registered control side. A side that is not registered cannot enter a verdict."""
    mapping: str
    label_source: str
    n_clips: int
    median_hal: float | None
    median_duty_cycle: float | None

    @classmethod
    def from_payload(cls, payload: dict[str, object]) -> Side:
        def number(key: str) -> float | None:
            value = payload.get(key)
            if value is None:
                return None
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{key} must be a number or null")
            return float(value)

        n_clips = payload.get("n_clips")
        if isinstance(n_clips, bool) or not isinstance(n_clips, int):
            raise ValueError("n_clips must be an integer")
        registered = payload.get("registered")
        if not isinstance(registered, bool):
            raise ValueError("registered must be true or false, stated")
        return cls(
            corpus=str(payload["corpus"]), registered=registered,
            mapping=str(payload["mapping"]), label_source=str(payload["label_source"]),
            n_clips=n_clips, median_hal=number("median_hal"),
            median_duty_cycle=number("median_duty_cycle"))


def _inadmissible(factory: Side | None, control: Side | None, *, control_name: str,
                  need_duty: bool) -> str | None:
    """Why this pair cannot be judged, or None. Order: absence, registration, comparability."""
    if factory is None:
        return "the factory side does not exist: no registered draw has been aggregated"
    if control is None:
        return f"the {control_name} side does not exist: access unmet or not measured"
    if not factory.registered:
        return "the factory side is not a registered draw"
    if not control.registered:
        return (f"the {control_name} side was measured but is not ruled the registered "
                "control sample; a verdict needs the owner's ruling (D092)")
    for side, name in ((factory, "factory"), (control, control_name)):
        if side.mapping != PRIMARY_MAPPING:
            return f"the {name} side is on {side.mapping}, not the primary path"
        if side.n_clips <= 0 or side.median_hal is None or math.isnan(side.median_hal):
            return f"the {name} side has no median HAL"
        if need_duty and (side.median_duty_cycle is None
                          or math.isnan(side.median_duty_cycle)):
            return f"the {name} side has no median duty cycle"
    if factory.label_source != control.label_source:
        return (f"the two sides were labelled by different sources ({factory.label_source} "
                f"and {control.label_source}); a gap between them would be a gap between "
                "labellers")
    return None


def nc_frequency_record(factory: Side | None, control: Side | None) -> dict[str, object]:
    """NC-f by the registered rule, or `UNTESTED` with the reason."""
    why = _inadmissible(factory, control, control_name="EPIC-KITCHENS", need_duty=False)
    record: dict[str, object] = {
        "claim": "NC-f", "threshold_hal_gap": NC_F_HAL_GAP, "mapping": PRIMARY_MAPPING}
    if why is not None:
        return {**record, "status": "UNTESTED", "note": why}
    assert factory is not None and control is not None
    assert factory.median_hal is not None and control.median_hal is not None
    gap = factory.median_hal - control.median_hal
    status: Status = "HOLDS" if gap >= NC_F_HAL_GAP else "FAILED"
    return {**record, "status": status, "hal_gap": round(gap, 3),
            "n_clips_factory": factory.n_clips, "n_clips_control": control.n_clips,
            "label_source": factory.label_source,
            "note": "factory minus EPIC-KITCHENS median HAL on the speed path"}


def nc_duty_cycle_record(factory: Side | None, control: Side | None) -> dict[str, object]:
    """NC-dc by the registered rule: both gaps, or `UNTESTED` with the reason."""
    why = _inadmissible(factory, control, control_name="Ego4D", need_duty=True)
    record: dict[str, object] = {
        "claim": "NC-dc", "threshold_duty_cycle_gap": NC_DC_DUTY_GAP,
        "threshold_hal_gap": NC_DC_HAL_GAP, "mapping": PRIMARY_MAPPING}
    if why is not None:
        return {**record, "status": "UNTESTED", "note": why}
    assert factory is not None and control is not None
    assert factory.median_hal is not None and control.median_hal is not None
    assert factory.median_duty_cycle is not None and control.median_duty_cycle is not None
    duty_gap = factory.median_duty_cycle - control.median_duty_cycle
    hal_gap = factory.median_hal - control.median_hal
    status: Status = ("HOLDS" if duty_gap >= NC_DC_DUTY_GAP and hal_gap >= NC_DC_HAL_GAP
                      else "FAILED")
    return {**record, "status": status, "duty_cycle_gap": round(duty_gap, 3),
            "hal_gap": round(hal_gap, 3), "n_clips_factory": factory.n_clips,
            "n_clips_control": control.n_clips, "label_source": factory.label_source,
            "note": "factory minus Ego4D median duty cycle and median HAL on the primary path"}


# --------------------------------------------------------------------------------------------
# D092's readings on a control corpus alone.
# --------------------------------------------------------------------------------------------

def joint_reading(control_median_hal: float) -> dict[str, object]:
    """Can NC-f and H3 both pass with this control side? Arithmetic, not a verdict.

    NC-f holds only if the factory median is at least the control median plus the gap; H3
    holds only if the factory median is inside its window.
    """
    floor = control_median_hal + NC_F_HAL_GAP
    lower = max(floor, H3_WINDOW[0])
    satisfiable = floor <= H3_WINDOW[1]
    return {
        "factory_median_needed_for_nc_f": round(floor, 3),
        "h3_window": list(H3_WINDOW),
        "reading": "jointly satisfiable" if satisfiable else "not jointly satisfiable",
        "remaining_window": [round(lower, 3), H3_WINDOW[1]] if satisfiable else None,
        "remaining_width": round(H3_WINDOW[1] - lower, 3) if satisfiable else 0.0,
    }


def median_interval(values: Sequence[float], *, B: int = 10_000, seed: int = 777
                    ) -> tuple[float, float] | None:
    """Percentile interval for the median, resampling the units given (one per cluster)."""
    if len(values) < 2:
        return None
    array = np.asarray(values, dtype=np.float64)
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, array.size, size=(B, array.size))
    medians = np.median(array[draws], axis=1)
    lo, hi = np.percentile(medians, [2.5, 97.5])
    return float(lo), float(hi)


def mean_interval(values: Sequence[float], *, B: int = 10_000, seed: int = 777
                  ) -> tuple[float, float] | None:
    """Percentile interval for the mean, resampling the units given (one per cluster)."""
    if len(values) < 2:
        return None
    array = np.asarray(values, dtype=np.float64)
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, array.size, size=(B, array.size))
    lo, hi = np.percentile(array[draws].mean(axis=1), [2.5, 97.5])
    return float(lo), float(hi)


def sign_test_p(differences: Sequence[float]) -> float | None:
    """Exact one-sided sign test that the differences are positive. Ties are dropped.

    `None` when nothing is left after dropping ties: a test on no data has no p-value.
    """
    signs = [d for d in differences if d != 0.0]
    n = len(signs)
    if n == 0:
        return None
    k = sum(1 for d in signs if d > 0.0)
    return sum(math.comb(n, i) for i in range(k, n + 1)) / 2.0 ** n


def holm(p_values: Sequence[float]) -> list[float]:
    """Holm-adjusted p-values, in the order given."""
    m = len(p_values)
    order = sorted(range(m), key=lambda i: p_values[i])
    adjusted = [0.0] * m
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p_values[i]))
        adjusted[i] = running
    return adjusted


def set_hal(px_per_s: Sequence[float], box_widths_px: Sequence[float],
            labels: Sequence[bool], *, hand_breadth_mm: float) -> tuple[float, float, float] | None:
    """(RMS speed mm/s, duty cycle, HAL) for one set of instants in one video, or None.

    The same arithmetic as the clip path: RMS of residual px/s, scaled by hand breadth over
    the median box width, and `akkas-2015-speed-dc` on duty cycle in percent. HAL is clipped
    to the scale and not rounded, because a paired difference of rounded values would carry
    the rounding. None when there is no speed, no label, or a zero duty cycle (ln D).
    """
    if not px_per_s or not box_widths_px or not labels:
        return None
    rms = float(np.sqrt(np.mean(np.square(np.asarray(px_per_s, dtype=np.float64)))))
    speed = rms * hand_breadth_mm / float(np.median(np.asarray(box_widths_px)))
    duty = sum(1 for v in labels if v) / len(labels)
    if duty == 0.0 or speed <= 0.0:
        return None
    return speed, duty, min(max(hal_akkas_2015(speed, 100.0 * duty), 0.0), 10.0)


def discrimination_reading(hal_differences: Sequence[float],
                           speed_differences: Sequence[float]) -> dict[str, object]:
    """C3: repetitive minus other, paired by video. The rule is D092's, verbatim."""
    n = len(hal_differences)
    if n < C3_MIN_VIDEOS:
        return {"n_videos": n, "reading": "UNTESTED",
                "note": f"fewer than {C3_MIN_VIDEOS} videos have {C3_MIN_INSTANTS} measured "
                        "instants in each set"}
    p_hal = sign_test_p(hal_differences)
    p_speed = sign_test_p(speed_differences)
    raw = [1.0 if p is None else p for p in (p_hal, p_speed)]
    adjusted = holm(raw)
    median = float(np.median(np.asarray(hal_differences)))
    passes = median >= NC_F_HAL_GAP and raw[0] <= C3_ALPHA_FIRST
    return {
        "n_videos": n,
        "median_paired_hal_difference": round(median, 3),
        "median_paired_hal_difference_ci95": _rounded(median_interval(hal_differences)),
        "n_positive_hal": sum(1 for d in hal_differences if d > 0.0),
        "sign_test_p_hal": raw[0], "sign_test_p_speed": raw[1],
        "holm_adjusted_p_hal": adjusted[0], "holm_adjusted_p_speed": adjusted[1],
        "median_paired_speed_difference_mm_s": round(
            float(np.median(np.asarray(speed_differences))), 1),
        "n_positive_speed": sum(1 for d in speed_differences if d > 0.0),
        "threshold_hal_gap": NC_F_HAL_GAP, "alpha": C3_ALPHA_FIRST,
        "reading": "discriminates" if passes else "does not discriminate",
    }


def _rounded(interval: tuple[float, float] | None) -> list[float] | None:
    return None if interval is None else [round(interval[0], 3), round(interval[1], 3)]
