"""Write `results/stakes.json` from committed inputs, or exactly record why it is blocked.

The computation is post hoc arithmetic over committed synthetic-instrument artifacts and
primary-source literature records. It is not a corpus measurement. When an input is not
opened the script emits nulls and machine-readable blockage; when the opened-source records
are complete it emits the complete arithmetic artifact.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from artifact_io import atomic_write_text  # noqa: E402
from cyclegraph.exposure.propagation import hal_loss_rows  # noqa: E402
from cyclegraph.exposure.stakes import days_away, excess_cases_per_1000  # noqa: E402

OUT = ROOT / "results" / "stakes.json"
NEGATIVE_SENTENCE = (
    "Both hazard ratios' 95% intervals include 1 (Kapellusch et al. 2014), so the interval "
    "on this cost includes zero: the cohort cannot rule out that an under-read of this size "
    "causes no extra cases."
)
HR_IDS = ("hr_hal_unadjusted", "hr_hal_adjusted_pf")


def load_json(rel: str) -> Any:
    return json.loads((ROOT / rel).read_text())


def figure(sources: dict[str, Any], fid: str) -> dict[str, Any]:
    return next(row for row in sources["figures"] if row["id"] == fid)


def verified_input(row: dict[str, Any]) -> bool:
    verification = row.get("verification", {})
    return bool(verification.get("primary_source_opened")) and row.get("tag") == "[V]"


def build() -> dict[str, Any]:
    sources = load_json("results/stakes_sources.json")
    gains = load_json("results/flow_gain_seeds.json")
    native = load_json("results/flow_gain_by_resolution.json")
    floor = load_json("results/a14_translation_floor.json")

    scale = next(s for s in native["scales"] if s["frame_size"][0] == 960)
    speed_at = {row["hand_displacement_px"]: row["true_speed_mm_s"] for row in scale["rows"]}
    width = gains["farneback_by_width"]["960"]
    gain_at = {row["hand_displacement_px"]: row for row in width["by_displacement"]}
    duty = floor["assumptions"]["duty_cycle_pct_for_pricing"]
    propagation = hal_loss_rows(gain_at, speed_at, duty)

    incidence = figure(sources, "cts_incidence")
    days_source = figure(sources, "cts_median_days_away")
    for required in (incidence, *(figure(sources, fid) for fid in HR_IDS)):
        if not verified_input(required):
            raise ValueError(f"required verified input is not opened: {required['id']}")
    base = float(incidence["value"])

    days_verified = verified_input(days_source) and days_source.get("value") is not None
    median_days = float(days_source["value"]) if days_verified else None

    rows: list[dict[str, Any]] = []
    for item in propagation:
        by_hr: dict[str, Any] = {}
        for fid in HR_IDS:
            hr_row = figure(sources, fid)
            hr = float(hr_row["value"])
            lo, hi = (float(x) for x in hr_row["interval"])
            mean_cases = excess_cases_per_1000(item.loss_mean, hr, base)
            lo_loss = item.loss_at_gain_max
            hi_loss = item.loss_at_gain_min
            by_hr[fid] = {
                "hazard_ratio_per_unit_hal": hr,
                "hazard_ratio_interval": [lo, hi],
                "excess_cases_per_1000_wy": mean_cases,
                "hr_ci_bounds": [
                    excess_cases_per_1000(item.loss_mean, lo, base),
                    excess_cases_per_1000(item.loss_mean, hi, base),
                ],
                "seed_range_bounds": [
                    excess_cases_per_1000(lo_loss, hr, base),
                    excess_cases_per_1000(hi_loss, hr, base),
                ],
                "days_away_per_1000_wy": (
                    days_away(mean_cases, median_days) if median_days is not None else None
                ),
                "days_away_status": (
                    "computed_from_opened_primary_source" if median_days is not None
                    else days_source["verification"]["status"]
                ),
            }
        rows.append({
            "displacement_px": item.displacement_px,
            "true_speed_mm_s": item.true_speed_mm_s,
            "in_hal_fitted_range": item.in_fitted_range,
            "delta_hal_mean": item.loss_mean,
            "delta_hal_seed_range": [item.loss_at_gain_max, item.loss_at_gain_min],
            "extrapolated": item.loss_mean > 1.0,
            "by_hr": by_hr,
        })

    verification = days_source["verification"]
    blocked = [] if days_verified else ["cts_median_days_away"]
    what = (
        "What a HAL under-read of the measured synthetic size would cost, per 1,000 worker-years, "
        "in CTS cases and days away. Post hoc arithmetic over committed inputs; no new measurement."
        if days_verified else
        "What a HAL under-read of the measured synthetic size would cost, per 1,000 worker-years, "
        "in CTS cases; days away are blocked because the primary BLS input could not be opened. "
        "Post hoc arithmetic over committed inputs; no new measurement."
    )
    range_limits = [
        "The hazard ratio is per unit HAL in a cohort whose HAL was rated by observers, not read from video.",
        "Applying it as HR^delta assumes log-linear risk across delta units.",
        "Rows marked extrapolated have a mean under-read larger than one HAL unit.",
        "No action-limit or TLV category is used because peak force is unobservable and absent; those categories require it.",
    ]
    if days_verified:
        range_limits.append(
            "Days away use the median over cases that lost time, not a mean over every case.")
    else:
        range_limits.append(
            "The days-away field is null while the BLS primary source is blocked; "
            "no secondary-source value is substituted.")
    return {
        "what_this_is": what,
        "status": "complete_arithmetic" if days_verified else "blocked_external_input",
        "complete": bool(days_verified),
        "blocking_inputs": blocked,
        "users": [
            "occupational-health or EHS lead ranking jobs for review",
            "researcher or buyer reading the vendor's figure as duty cycle",
            "the vendor",
        ],
        "who_loses": "workers on fast jobs, because dense flow under-reads speed and therefore under-reads HAL; the over-read direction costs review effort but no committed figure prices a review",
        "inputs": {
            "sources": "results/stakes_sources.json",
            "gain": "results/flow_gain_seeds.json#farneback_by_width.960.by_displacement",
            "speed": "results/flow_gain_by_resolution.json#scales[frame_size[0]=960].rows",
            "duty_cycle_pct": "results/a14_translation_floor.json#assumptions.duty_cycle_pct_for_pricing",
        },
        "source_access": {
            "cts_median_days_away": verification,
        },
        "literature_inputs": {
            "cts_incidence_per_100_person_years": base,
            "cts_median_days_away_for_cases_with_days_away": median_days,
        },
        "hazard_ratio_roles": {
            "hr_hal_unadjusted": "primary for a video-HAL reader because no force reading exists",
            "hr_hal_adjusted_pf": "sensitivity only; it answers HAL at fixed force and is not evidence that force was observed",
        },
        "delta_origin": "rendered synthetic instrument check; no corpus frame and no measured job distribution",
        "rows": rows,
        "negative_sentence": NEGATIVE_SENTENCE,
        "range_limits": range_limits,
        "resolution_trigger": verification.get("resolution_trigger"),
    }


def render() -> str:
    return json.dumps(build(), indent=1) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    text = render()
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            print("stale or missing: results/stakes.json", file=sys.stderr)
            return 1
        print("stakes: results/stakes.json is current")
        return 0
    atomic_write_text(OUT, text)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
