"""`results/flow_gain_seed_intervals.json`: seed-bootstrap intervals, held to their source."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import measure_flow_gain_seeds as seeds_script  # noqa: E402
import summarise_seed_intervals as si  # noqa: E402


def test_the_committed_intervals_are_what_the_seeds_artifact_regenerates() -> None:
    assert si.main(["--check"]) == 0


def test_every_interval_contains_its_mean_and_sits_inside_the_seed_range() -> None:
    doc = json.loads((ROOT / "results" / "flow_gain_seed_intervals.json").read_text())
    source = json.loads((ROOT / si.SOURCE).read_text())
    assert doc["post_hoc"] is True and doc["level"] == 0.95
    assert doc["unit_of_resampling"] == "texture seed"
    for name, arm in doc["arms"].items():
        for q in si.QUANTITIES:
            entry = arm[q]
            assert entry["n"] + entry["n_seeds_without"] == arm["n_seeds"], (name, q)
            if entry["ci"] is None:
                continue
            lo, hi = entry["ci"]
            assert entry["min"] <= lo <= entry["mean"] <= hi <= entry["max"], (name, q)
    # The mean beside each interval is the mean the seeds artifact already publishes.
    fine = source["farneback_fine_960"]["half_crossing_px"]["mean"]
    assert abs(doc["arms"]["farneback_fine_960"]["half_crossing_px"]["mean"] - fine) < 1e-3


def test_skipping_the_raft_arm_keeps_the_one_already_on_disk(tmp_path: Path) -> None:
    """`--raft-seeds 0` is the README's torch-free command. It used to rewrite the file without
    its `raft` key, after which `scripts/export_paper_tables.py --check` died on a KeyError."""
    out = tmp_path / "seeds.json"
    out.write_text(json.dumps({"raft": {"seeds": [0, 1, 11], "by_width": {}}}))
    payload: dict[str, object] = {"farneback_by_width": {}}
    assert seeds_script._carry_over_raft(payload, out) == 3
    assert payload["raft"] == {"seeds": [0, 1, 11], "by_width": {}}

    measured: dict[str, object] = {"raft": {"seeds": [0]}}
    assert seeds_script._carry_over_raft(measured, out) == 0
    assert measured["raft"] == {"seeds": [0]}, "a freshly measured arm is never overwritten"

    assert seeds_script._carry_over_raft({}, tmp_path / "absent.json") == 0
    no_raft = tmp_path / "no_raft.json"
    no_raft.write_text("{}")
    fresh: dict[str, object] = {}
    assert seeds_script._carry_over_raft(fresh, no_raft) == 0 and "raft" not in fresh
