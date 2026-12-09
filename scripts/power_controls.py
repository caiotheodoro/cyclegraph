"""What the fixed control rules can detect: `docs/DECISIONS.md` D094, P5.

Arithmetic and one tracked interval; no video, no model, no network. It amends nothing.

    python scripts/power_controls.py          # writes results/power_controls.json
    python scripts/power_controls.py --check  # fails if the tracked file differs
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from artifact_io import atomic_write_text  # noqa: E402

from cyclegraph.estimation import controls  # noqa: E402
from cyclegraph.signal import manualref as mr  # noqa: E402

OUT = ROOT / "results" / "power_controls.json"
CONTROL = ROOT / "results" / "epic_control_side.json"
P_GRID = (0.6, 0.7, 0.8, 0.9)
N_GRID = (6, 8, 10, 14, 20, 30, 40, 50, 60)
FACTORY_SE_GRID = (0.05, 0.1, 0.2, 0.3, 0.5)
GAP_GRID = (0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0)
Z95 = 1.959964


def sign_test_block(alpha: float) -> dict[str, Any]:
    return {
        "alpha_one_sided": alpha,
        "by_n": [{
            "n_videos": n,
            "positives_needed": mr.sign_test_critical(n, alpha),
            "power_at_p": {str(p): round(mr.sign_test_power(n, alpha, p), 4) for p in P_GRID},
        } for n in N_GRID],
        "smallest_n_for_power_0_8": {str(p): mr.smallest_n_for_power(alpha, p, 0.8)
                                     for p in P_GRID},
    }


def build() -> dict[str, Any]:
    control = json.loads(CONTROL.read_text())
    lo, hi = control["c1_level"]["median_hal_ci95"]
    control_se = (hi - lo) / (2.0 * Z95)
    observed_n = control["c3_discrimination"]["n_videos"]
    line = controls.NC_F_HAL_GAP
    return {
        "what_this_is": (
            "Post hoc (docs/DECISIONS.md D094 P5). What the control rules, as fixed, can "
            "detect. Arithmetic over the rules and one tracked interval. It amends no rule "
            "and tests no claim."),
        "c3_sign_test": {
            "rule": "exact one-sided sign test over videos, D092",
            "at_the_rule": sign_test_block(controls.C3_ALPHA_FIRST),
            "at_0_05_for_comparison_only": sign_test_block(0.05),
            "at_the_sample_d093_had": {
                "n_videos": observed_n,
                "positives_needed": mr.sign_test_critical(observed_n, controls.C3_ALPHA_FIRST),
                "power_at_p": {str(p): round(mr.sign_test_power(
                    observed_n, controls.C3_ALPHA_FIRST, p), 4) for p in P_GRID},
            },
            "note": ("The sign test's power is not monotone in n; smallest_n is the first n "
                     "from which it stays at or above 0.8 up to 400."),
        },
        "nc_f_threshold_rule": {
            "rule": f"factory median HAL minus control median HAL at least {line}",
            "control_side_se": round(control_se, 4),
            "control_side_se_source": ("results/epic_control_side.json c1_level."
                                       "median_hal_ci95, width over 2 x 1.96"),
            "approximation": ("both medians normal about their true values and independent; "
                              "the factory side's standard error is unknown, so it is a grid"),
            "pass_probability": [{
                "factory_side_se": se,
                "by_true_gap": {str(g): round(mr.threshold_rule_pass_probability(
                    g, line, control_se, se), 4) for g in GAP_GRID},
                "true_gap_for_0_8": round(mr.gap_needed(line, control_se, se, 0.8), 3),
                "true_gap_for_0_95": round(mr.gap_needed(line, control_se, se, 0.95), 3),
            } for se in FACTORY_SE_GRID],
            "note": ("A threshold on a point estimate: at a true gap equal to the line the "
                     "rule holds half the time at any sample size, and a true gap of zero "
                     "passes with the probability in the first column."),
        },
        "v3_balanced_accuracy": {
            "manual_negatives_for_half_width": {
                "0.05": mr.negatives_for_half_width(0.05),
                "0.1": mr.negatives_for_half_width(0.1)},
            "assumes": ("negative-class recall 0.5, the positive class exact, frames "
                        "independent; clustering by participant makes the real need larger"),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = json.dumps(build(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            raise SystemExit("results/power_controls.json is not what this script writes")
        print("results/power_controls.json is current")
        return
    atomic_write_text(OUT, text)
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
