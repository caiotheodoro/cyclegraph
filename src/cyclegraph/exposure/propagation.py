"""HAL lost when a speed is under-recovered by a measured gain. No I/O."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from cyclegraph.exposure.hal import AKKAS_2015_RANGE, hal_akkas_2015

SPEED_ROWS_PX: Final[tuple[float, ...]] = (11.399, 22.794, 34.181)


@dataclass(frozen=True, slots=True)
class HalLossRow:
    displacement_px: float
    true_speed_mm_s: float
    in_fitted_range: bool
    hal_true: float
    hal_recovered_mean: float
    hal_recovered_at_gain_min: float
    hal_recovered_at_gain_max: float
    loss_mean: float
    loss_at_gain_max: float      # smallest loss: the seed with the highest gain
    loss_at_gain_min: float      # largest loss


def hal_loss_rows(gain_by_px: dict[float, dict[str, float]],
                  speed_at_px: dict[float, float], duty_pct: float) -> list[HalLossRow]:
    """The paper's three propagation rows, unrounded, in the paper's order."""
    rows = []
    for px in SPEED_ROWS_PX:
        speed = speed_at_px[px]
        gain = gain_by_px[px]
        hal_true = hal_akkas_2015(speed, duty_pct)
        recovered_mean = hal_akkas_2015(speed * gain["mean"], duty_pct)
        recovered_min = hal_akkas_2015(speed * gain["min"], duty_pct)
        recovered_max = hal_akkas_2015(speed * gain["max"], duty_pct)
        rows.append(HalLossRow(
            displacement_px=px,
            true_speed_mm_s=speed,
            in_fitted_range=AKKAS_2015_RANGE.x_lo <= speed <= AKKAS_2015_RANGE.x_hi,
            hal_true=hal_true,
            hal_recovered_mean=recovered_mean,
            hal_recovered_at_gain_min=recovered_min,
            hal_recovered_at_gain_max=recovered_max,
            loss_mean=hal_true - recovered_mean,
            loss_at_gain_max=hal_true - recovered_max,
            loss_at_gain_min=hal_true - recovered_min,
        ))
    return rows
