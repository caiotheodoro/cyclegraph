"""The tracked pooled file from the VISOR manual-reference check (D094, results in D096).

The per-video records are not tracked (CC BY-NC, and rule 3), so most of this holds the
pooled file to the protocol's own rules: each word must be the one its interval gives. Where
the records are on the machine, the pooled file is rebuilt from them.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any


from cyclegraph.signal import manualref as mr

ROOT = Path(__file__).resolve().parent.parent
TRACKED = json.loads((ROOT / "results" / "visor_manual_reference.json").read_text())
RECORDS = ROOT / "results" / "visor_reference" / "records"
ALIGNED = TRACKED["alignment"]["reading"] == "aligned"


def _walk(node: Any) -> list[tuple[str, Any]]:
    if isinstance(node, dict):
        return [pair for k, v in node.items() for pair in [(k, v), *_walk(v)]]
    if isinstance(node, list):
        return [pair for v in node for pair in _walk(v)]
    return []


def test_nothing_is_at_the_unit_of_a_video_or_a_participant() -> None:
    text = json.dumps(TRACKED)
    assert not re.search(r"P\d\d_\d+", text), "a video identifier is in the pooled file"
    assert not re.search(r'"P\d\d"', text), "a participant identifier is in the pooled file"
    assert "rows" not in dict(_walk(TRACKED))


def test_it_changes_no_claim_and_says_what_it_is_not() -> None:
    assert TRACKED["claims_changed"].startswith("none")
    for phrase in ("Post hoc", "Kitchens and not factories", "not a HAL"):
        assert phrase in TRACKED["what_this_is"]


def test_the_protocol_block_is_the_module_constants() -> None:
    protocol = TRACKED["protocol"]
    assert protocol["draw_seed"] == mr.DRAW_SEED
    assert protocol["bootstrap_B"] == mr.BOOTSTRAP_B == 10_000
    assert protocol["bootstrap_seed"] == mr.BOOTSTRAP_SEED
    assert protocol["lines"] == {"usable": 0.9, "ceiling": 0.9, "informative": 0.5,
                                 "share_error": 0.25, "h1a": 0.05}


def test_the_alignment_word_is_the_one_the_counts_give() -> None:
    """From counts, not the rounded recalls: the rule is a strict comparison and the
    rounding hides a difference of a few hands."""
    hands = TRACKED["sample"]["manual_hands"]
    found = {int(k): v for k, v in TRACKED["alignment"]["hands_found_by_frame_shift"].items()}
    assert set(found) == set(mr.ALIGNMENT_SHIFTS)
    recalls: dict[int, float | None] = {k: v / hands for k, v in found.items()}
    assert TRACKED["alignment"]["reading"] == mr.alignment_reading(recalls)
    for shift, recall in TRACKED["alignment"]["recall_by_frame_shift"].items():
        assert abs(recall - found[int(shift)] / hands) < 1e-4


def test_no_word_is_given_when_the_alignment_is_suspect() -> None:
    words = [v for k, v in _walk({k: TRACKED[k] for k in (
        "v1_detector_as_reference", "v2_hand_share_of_measured_box", "v3_label_sources")})
        if k.startswith("reading")]
    assert words
    if not ALIGNED:
        assert set(words) == {mr.WITHHELD}
    else:
        assert mr.WITHHELD not in words


def test_each_word_is_the_one_its_interval_gives() -> None:
    v1 = TRACKED["v1_detector_as_reference"]
    if not ALIGNED:
        assert v1["reading"] == mr.WITHHELD
        return
    assert v1["reading"] == mr.usable_reading(
        tuple(v1["precision_interval_95"]), tuple(v1["recall_interval_95"]))


def test_the_sensitivities_carry_no_word() -> None:
    sensitivity = TRACKED["v3_label_sources"]["sensitivity_not_readings"]
    assert not [k for k, _ in _walk(sensitivity) if k.startswith("reading")]


def test_effort_is_observed_and_bought_nothing() -> None:
    effort = TRACKED["effort"]
    assert effort["observed"] is True and effort["cpu_s_census"] > 0
    assert effort["gpu_s"] == effort["usd"] == effort["paid_model_calls"] == 0
    assert effort["human_labels_bought"] == 0


def test_the_sample_is_what_the_inputs_say_was_fetched() -> None:
    inputs, sample = TRACKED["inputs"], TRACKED["sample"]
    assert sample["videos"] == inputs["videos_listed"] - inputs["census_videos_missing"]
    assert sample["probe_arm_videos"] == (
        inputs["probe_arm_drawn"] - inputs["probe_videos_missing"])
    assert len(inputs["records_sha256"]) == 64 and inputs["annotation_bytes"] > 0


def test_the_records_reproduce_the_tracked_file_when_they_are_present() -> None:
    if not RECORDS.is_dir():
        assert TRACKED["inputs"]["records"] == 189
        assert re.fullmatch(r"[0-9a-f]{64}", TRACKED["inputs"]["records_sha256"])
        return
    out = subprocess.run([sys.executable, "scripts/measure_manual_reference.py", "pool",
                          "--check"], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr + out.stdout
