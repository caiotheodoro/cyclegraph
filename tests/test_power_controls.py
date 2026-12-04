"""`results/power_controls.json` is what `scripts/power_controls.py` writes (D094 P5)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from scipy import stats

from cyclegraph.signal import manualref as mr

ROOT = Path(__file__).resolve().parent.parent
TRACKED = json.loads((ROOT / "results" / "power_controls.json").read_text())


def test_the_tracked_file_is_what_the_script_writes() -> None:
    out = subprocess.run([sys.executable, "scripts/power_controls.py", "--check"],
                         cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr


def test_the_critical_counts_agree_with_an_independent_binomial() -> None:
    for row in TRACKED["c3_sign_test"]["at_the_rule"]["by_n"]:
        n, k = row["n_videos"], row["positives_needed"]
        assert stats.binom.sf(k - 1, n, 0.5) <= 0.025 < stats.binom.sf(k - 2, n, 0.5)
        for p, power in row["power_at_p"].items():
            assert abs(stats.binom.sf(k - 1, n, float(p)) - power) < 1e-3


def test_the_smallest_n_holds_from_there_on() -> None:
    for p, n in TRACKED["c3_sign_test"]["at_the_rule"]["smallest_n_for_power_0_8"].items():
        assert mr.sign_test_power(n - 1, 0.025, float(p)) < 0.8
        assert all(mr.sign_test_power(m, 0.025, float(p)) >= 0.8 for m in range(n, n + 40))


def test_the_sample_the_control_had_is_the_one_in_the_control_artifact() -> None:
    control = json.loads((ROOT / "results" / "epic_control_side.json").read_text())
    had = TRACKED["c3_sign_test"]["at_the_sample_d093_had"]
    assert had["n_videos"] == control["c3_discrimination"]["n_videos"]


def test_a_threshold_on_a_point_estimate_passes_half_the_time_at_the_line() -> None:
    for row in TRACKED["nc_f_threshold_rule"]["pass_probability"]:
        assert row["by_true_gap"]["0.5"] == 0.5
        assert row["true_gap_for_0_8"] < row["true_gap_for_0_95"]
        values = list(row["by_true_gap"].values())
        assert values == sorted(values)


def test_it_claims_to_amend_nothing() -> None:
    assert "amends no rule" in TRACKED["what_this_is"]
