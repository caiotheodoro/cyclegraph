"""`cyclegraph.signal.manualref`: D094's rules, each with a case that can fail it."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pytest

from cyclegraph.signal import manualref as mr
from cyclegraph.signal.realframes import FRAME_HEIGHT, FRAME_WIDTH

SQUARE = (((0.0, 0.0), (960.0, 0.0), (960.0, 540.0), (0.0, 540.0)),)  # in 1920x1080 space


def hand(name: str = "left hand", contact: object = "abc") -> dict[str, Any]:
    return {"id": "h", "name": name, "segments": [[list(p) for p in SQUARE[0]]],
            "in_contact_object": contact}


# ------------------------------------------------------------------ reading an annotation

def test_a_hand_is_named_or_is_a_glove_worn_on_one() -> None:
    assert mr.is_hand({"name": "left hand"})
    assert mr.is_hand({"name": "Right Hand"})
    assert mr.is_hand({"name": "glove", "on_which_hand": ["left hand"]})
    assert not mr.is_hand({"name": "glove"})
    assert not mr.is_hand({"name": "hand towel"})
    assert not mr.is_hand({"name": "oven glove", "on_which_hand": None})


@pytest.mark.parametrize(("value", "kind"), [
    ("0583a4142248b65ef7fd20b06eefd58d", "object"), ("hand-not-in-contact", "none"),
    ("none-of-the-above", "nota"), ("inconclusive", "inconclusive"), (None, "inconclusive"),
])
def test_contact_kinds(value: object, kind: str) -> None:
    assert mr.contact_of(value)[0] == kind


def test_the_manual_label_drops_what_the_paper_drops() -> None:
    assert mr.manual_label(["object", "none"]) is True
    assert mr.manual_label(["none", "inconclusive"]) is False
    assert mr.manual_label(["nota"]) is None
    assert mr.manual_label(["inconclusive"]) is None
    assert mr.manual_label([]) is None
    assert mr.manual_label(["nota"], nota_positive=True) is True
    assert mr.manual_label([], no_hand_negative=True) is False


def test_a_hand_without_a_polygon_is_not_a_hand() -> None:
    assert mr.manual_hands([{"name": "left hand", "segments": [], "in_contact_object": "x"}]) == []
    assert len(mr.manual_hands([hand(), {"name": "door", "segments": SQUARE}])) == 1


def test_contacted_polygons_are_the_touched_object_and_no_other() -> None:
    annotations = [hand(contact="cup"), {"id": "cup", "name": "cup", "segments": [[[0, 0], [9, 0], [9, 9]]]},
                   {"id": "pan", "name": "pan", "segments": [[[0, 0], [5, 0], [5, 5]]]}]
    polygons = mr.contacted_polygons(annotations, mr.manual_hands(annotations))
    assert len(polygons) == 1 and polygons[0][1] == (9.0, 0.0)


# ---------------------------------------------------------------------------- geometry

def test_rasterise_scales_to_the_decode_size() -> None:
    mask = mr.rasterise(SQUARE)
    assert mask.shape == (FRAME_HEIGHT, FRAME_WIDTH)
    assert mask[100, 100] and not mask[400, 100] and not mask[100, 700]
    assert abs(mask.mean() - 0.25) < 0.01


def test_box_share() -> None:
    mask = mr.rasterise(SQUARE)
    assert mr.box_share(mask, (0, 0, 100, 100)) == 1.0
    assert mr.box_share(mask, (600, 300, 700, 400)) == 0.0
    share = mr.box_share(mask, (380, 0, 580, 100))
    assert share is not None and abs(share - 0.5) < 0.02
    assert mr.box_share(mask, (2000, 0, 2100, 100)) is None


def test_support_is_at_the_line_and_not_below() -> None:
    assert mr.supported(mr.SUPPORT_SHARE)
    assert not mr.supported(mr.SUPPORT_SHARE - 1e-9)
    assert not mr.supported(None)


def test_largest_box_is_by_area() -> None:
    assert mr.largest([]) is None
    assert mr.largest([(0, 0, 10, 10), (0, 0, 30, 30), (0, 0, 20, 20)]) == 1


# ---------------------------------------------------------------------------- agreement

def test_a_constant_labeller_has_balanced_accuracy_one_half_whatever_the_prevalence() -> None:
    manual = [True] * 92 + [False] * 8
    for constant in (True, False):
        assert mr.balanced_accuracy(*mr.confusion([constant] * 100, manual)) == 0.5
        assert mr.kappa(*mr.confusion([constant] * 100, manual)) == 0.0
    # and its raw accuracy is the prevalence: the reason the reading is not on accuracy
    tp, fn, tn, fp = mr.confusion([True] * 100, manual)
    assert (tp + tn) / 100 == 0.92


def test_balanced_accuracy_needs_both_classes() -> None:
    assert mr.balanced_accuracy(5, 0, 0, 0) is None
    assert mr.balanced_accuracy(3, 1, 1, 3) == 0.5
    assert mr.balanced_accuracy(4, 0, 4, 0) == 1.0


def test_kappa_matches_a_hand_computed_table() -> None:
    # 20/5/10/15 with manual as truth: observed 0.6, expected 0.5 -> 0.2
    assert mr.kappa(20, 5, 10, 15) == pytest.approx(0.2)


def test_share_difference_needs_enough_frames() -> None:
    assert mr.share_difference([True] * 19, [False] * 19) is None
    assert mr.share_difference([True] * 20, [True] * 10 + [False] * 10) == 0.5
    with pytest.raises(ValueError):
        mr.share_difference([True], [True, False])


# ---------------------------------------------------------------------------- intervals

def test_cluster_interval_needs_two_clusters_and_brackets_the_ratio() -> None:
    assert mr.cluster_interval([[1.0, 2.0]], mr.ratio) is None
    counts = [[8.0, 10.0], [5.0, 10.0], [9.0, 10.0], [7.0, 10.0], [6.0, 10.0]]
    interval = mr.cluster_interval(counts, mr.ratio, B=2000)
    assert interval is not None and interval[0] < 0.7 < interval[1]
    assert interval[0] >= 0.5 and interval[1] <= 0.9
    assert mr.cluster_interval(counts, mr.ratio, B=2000) == interval  # seeded


def test_identical_clusters_give_a_zero_width_interval() -> None:
    interval = mr.cluster_interval([[3.0, 4.0]] * 6, mr.ratio, B=500)
    assert interval == (0.75, 0.75)


def test_a_wider_level_is_a_wider_interval() -> None:
    rng = np.random.default_rng(0)
    counts = [[float(rng.integers(0, 20)), 20.0] for _ in range(12)]
    narrow = mr.cluster_interval(counts, mr.ratio, level=0.95, B=4000)
    wide = mr.cluster_interval(counts, mr.ratio, level=mr.FAMILY_LEVEL, B=4000)
    assert narrow is not None and wide is not None
    assert wide[0] <= narrow[0] and wide[1] >= narrow[1] and wide != narrow


def test_the_row_statistics_match_the_scalar_ones() -> None:
    rows = np.asarray([[20.0, 5.0, 10.0, 15.0], [4.0, 0.0, 0.0, 0.0]])
    assert mr.balanced_accuracy_rows(rows)[0] == mr.balanced_accuracy(20, 5, 10, 15)
    assert math.isnan(mr.balanced_accuracy_rows(rows)[1])
    assert mr.kappa_rows(rows)[0] == pytest.approx(0.2)
    assert math.isnan(mr.kappa_rows(rows)[1])


def test_pooled_median_interval_resamples_clusters_not_values() -> None:
    # Two tight clusters far apart: resampling values would almost never give an end;
    # resampling clusters gives each end a quarter of the time.
    clusters = [[0.1] * 50, [0.9] * 50]
    interval = mr.pooled_median_interval(clusters, B=2000)
    assert interval == (0.1, 0.9)
    assert mr.pooled_median_interval([[0.5] * 3]) is None
    assert mr.pooled_median(clusters) == 0.5


# -------------------------------------------------------------------------------- words

def test_three_way_has_three_outcomes_in_each_direction() -> None:
    assert mr.three_way((0.9, 0.95), 0.9, clears="yes", fails="no") == "yes"
    assert mr.three_way((0.8, 0.89), 0.9, clears="yes", fails="no") == "no"
    assert mr.three_way((0.85, 0.95), 0.9, clears="yes", fails="no") == "straddles"
    assert mr.three_way((0.1, 0.25), 0.25, clear_is_high=False, clears="yes", fails="no") == "yes"
    assert mr.three_way((0.26, 0.4), 0.25, clear_is_high=False, clears="yes", fails="no") == "no"
    assert mr.three_way((0.2, 0.3), 0.25, clear_is_high=False, clears="yes", fails="no") == "straddles"
    assert mr.three_way(None, 0.25, clears="yes", fails="no") == "UNTESTED"


def test_usable_needs_both_and_degraded_needs_one() -> None:
    assert mr.usable_reading((0.95, 0.97), (0.9, 0.93)) == "usable"
    assert mr.usable_reading((0.95, 0.97), (0.7, 0.89)) == "degraded"
    assert mr.usable_reading((0.95, 0.97), (0.85, 0.93)) == "straddles"
    assert mr.usable_reading(None, (0.95, 0.97)) == "UNTESTED"


def test_informative_is_strictly_above_one_half() -> None:
    assert mr.informative_reading((0.51, 0.6)) == "informative"
    assert mr.informative_reading((0.5, 0.6)) == "not informative"
    assert mr.informative_reading(None) == "UNTESTED"


def test_the_gain_ceiling_is_the_root_of_the_share() -> None:
    assert mr.ceiling(0.25) == 0.5 and mr.ceiling(1.0) == 1.0 and mr.ceiling(None) is None
    # and it is what an exact field gives: hand pixels moving at 1, the rest at rest
    residual = np.zeros(1000)
    residual[:250] = 1.0
    assert math.sqrt(float((residual ** 2).mean())) == pytest.approx(mr.ceiling(0.25))


def test_alignment_reading_fails_when_a_shift_does_better() -> None:
    assert mr.alignment_reading({-1: 0.8, 0: 0.9, 1: 0.85}) == "aligned"
    assert mr.alignment_reading({-1: 0.8, 0: 0.9, 1: 0.91}) == "suspect"
    assert mr.alignment_reading({0: None, 1: 0.9}) == "UNTESTED"


def test_the_draw_is_one_per_participant_and_seeded() -> None:
    videos = {"P02": ["P02_03", "P02_01"], "P01": ["P01_01"], "P03": ["P03_1", "P03_2", "P03_3"]}
    draw = mr.draw_probe_arm(videos)
    assert [v.split("_")[0] for v in draw] == ["P01", "P02", "P03"]
    assert draw == mr.draw_probe_arm(dict(reversed(list(videos.items()))))
    assert any(mr.draw_probe_arm(videos, seed=s) != draw for s in range(20))


# -------------------------------------------------------------------------------- power

def test_sign_test_critical_values_against_d092s_rule() -> None:
    assert mr.sign_test_critical(6, 0.025) == 6      # 1/64 passes, 7/64 does not
    assert mr.sign_test_critical(5, 0.025) is None   # 1/32 is above the line
    assert mr.sign_test_critical(14, 0.025) == 12


def test_sign_test_power_under_the_null_is_at_most_alpha() -> None:
    for n in range(6, 40):
        assert mr.sign_test_power(n, 0.025, 0.5) <= 0.025
    assert mr.sign_test_power(6, 0.025, 1.0) == 1.0
    assert mr.sign_test_power(14, 0.025, 0.8) == pytest.approx(0.448, abs=0.001)


def test_smallest_n_is_the_first_after_which_power_never_falls_back() -> None:
    n = mr.smallest_n_for_power(0.025, 0.8, 0.8)
    assert n is not None
    assert mr.sign_test_power(n - 1, 0.025, 0.8) < 0.8
    assert all(mr.sign_test_power(m, 0.025, 0.8) >= 0.8 for m in range(n, 120))
    assert mr.smallest_n_for_power(0.025, 0.5, 0.8) is None


def test_a_threshold_on_a_point_estimate_passes_half_the_time_at_the_line() -> None:
    assert mr.threshold_rule_pass_probability(0.5, 0.5, 0.1, 0.2) == pytest.approx(0.5)
    assert mr.threshold_rule_pass_probability(0.5, 0.5, 0.0, 0.0) == 1.0
    assert mr.threshold_rule_pass_probability(0.49, 0.5, 0.0, 0.0) == 0.0
    needed = mr.gap_needed(0.5, 0.1, 0.2, 0.8)
    assert mr.threshold_rule_pass_probability(needed, 0.5, 0.1, 0.2) == pytest.approx(0.8, abs=1e-6)


def test_negatives_for_half_width() -> None:
    # recall half-width 0.1 at p = 0.5: 1.96^2 * 0.25 / 0.01 = 96.04 -> 97
    assert mr.negatives_for_half_width(0.05) == 97
    assert mr.negatives_for_half_width(0.1) < mr.negatives_for_half_width(0.05)


# --------------------------------------------------------------------------------- pool

def record(participant: str, video: int, *, found: int = 18, hands: int = 20,
           rows: list[dict[str, Any]] | None = None, shares: list[float] | None = None
           ) -> dict[str, Any]:
    if rows is None:
        rows = [{"name": f"f{i}", "manual": i % 10 != 0, "manual_nota": i % 10 != 0,
                 "manual_nohand": i % 10 != 0, "detector": i % 10 != 0 or i % 20 == 0,
                 "probe": True} for i in range(40)]
    return {
        "participant": participant, "video": f"{participant}_{video}",
        "frames": 42, "unmapped": 1, "no_detection_row": 1, "frames_used": 40,
        "boxes": 20, "boxes_supported": 19, "frames_with_hand": 20, "frames_with_hand_no_box": 1,
        "shift": {str(s): {"hands": hands, "found": found if s == 0 else found - 3}
                  for s in mr.ALIGNMENT_SHIFTS},
        "share_hand": shares if shares is not None else [0.3, 0.4, 0.5],
        "share_hand_object": [0.5, 0.6, 0.7], "share_mirror": [0.0, 0.1], "rows": rows,
    }


def test_pool_reads_a_hand_built_sample() -> None:
    records = [record(f"P{p:02d}", v) for p in range(1, 7) for v in range(2)]
    pooled = mr.pool(records)
    assert pooled["sample"] == {
        "videos": 12, "participants": 6, "probe_arm_videos": 12, "annotated_frames": 504,
        "frames_without_mapping": 12, "frames_without_detection_row": 12, "frames_used": 480,
        "manual_hands": 240, "detector_boxes": 240}
    assert pooled["alignment"]["reading"] == "aligned"
    v1 = pooled["v1_detector_as_reference"]
    assert v1["precision"] == 0.95 and v1["recall"] == 0.9 and v1["reading"] == "usable"
    assert v1["share_of_those_with_no_box"] == 0.05
    v2 = pooled["v2_hand_share_of_measured_box"]
    assert v2["share_hand"]["median_share"] == 0.4
    assert v2["share_hand"]["gain_ceiling"] == round(math.sqrt(0.4), 4)
    assert v2["reading"] == "ceiling below 0.9"
    probe = pooled["v3_label_sources"]["probe"]
    # the probe here is the constant labeller: it must read as carrying nothing
    assert probe["balanced_accuracy"] == 0.5
    assert probe["reading_1_information"] == "not informative"
    assert probe["accuracy"] == 0.9 == probe["accuracy_of_always_positive"]
    assert probe["mean_abs_share_difference"] == 0.1
    assert probe["reading_2_share_error_vs_0_25"] == "within 0.25"
    assert probe["reading_3_always_positive_vs_h1a_0_05"] == "constant labeller fails H1a's line"
    detector = pooled["v3_label_sources"]["detector_contact_census"]
    assert detector["balanced_accuracy"] == 0.75
    assert detector["reading_1_information"] == "informative"
    sensitivity = pooled["v3_label_sources"]["sensitivity_not_readings"]
    assert not any(k.startswith("reading_")
                   for k in sensitivity["detector_contact_on_probe_arm_videos"])


def test_pool_withholds_every_word_when_a_shift_aligns_better() -> None:
    records = [record(f"P{p:02d}", 0) for p in range(1, 5)]
    for r in records:
        r["shift"]["1"]["found"] = r["shift"]["0"]["found"] + 1
    pooled = mr.pool(records)
    assert pooled["alignment"]["reading"] == "suspect"
    assert pooled["v1_detector_as_reference"]["reading"] == mr.WITHHELD
    assert pooled["v2_hand_share_of_measured_box"]["reading"] == mr.WITHHELD
    for source in ("probe", "detector_contact_census"):
        block = pooled["v3_label_sources"][source]
        assert {block[k] for k in block if k.startswith("reading_")} == {mr.WITHHELD}


def test_pool_fires_d093s_clause_on_a_labeller_that_is_wrong_by_more() -> None:
    rows = [{"name": f"f{i}", "manual": i % 2 == 0, "manual_nota": True, "manual_nohand": True,
             "detector": True, "probe": False} for i in range(40)]
    rows = [dict(r, probe=False, manual=i < 36) for i, r in enumerate(rows)]
    pooled = mr.pool([record(f"P{p:02d}", 0, rows=rows) for p in range(1, 5)])
    probe = pooled["v3_label_sources"]["probe"]
    assert probe["mean_abs_share_difference"] == 0.9
    assert probe["reading_2_share_error_vs_0_25"] == "wrong by more than 0.25"


def test_videos_without_probe_rows_are_not_in_the_probe_arm() -> None:
    plain = record("P01", 0)
    plain["rows"] = [dict(r, probe=None) for r in plain["rows"]]
    pooled = mr.pool([plain, record("P02", 0), record("P03", 0)])
    assert pooled["sample"]["probe_arm_videos"] == 2
    assert pooled["v3_label_sources"]["probe"]["participants"] == 2
    assert pooled["v3_label_sources"]["detector_contact_census"]["participants"] == 3


def test_pool_emits_no_per_video_or_per_participant_key() -> None:
    import json
    import re

    text = json.dumps(mr.pool([record(f"P{p:02d}", v) for p in range(1, 4) for v in range(2)]))
    assert re.search(r"P\d\d", text) is None


def test_the_shift_diagnostic_is_absent_without_its_field_and_gives_no_word() -> None:
    records = [record(f"P{p:02d}", v) for p in range(1, 7) for v in range(2)]
    assert mr.pool(records)["alignment"]["post_hoc_diagnostic_not_the_rule"] is None
    for r in records:
        r["shift_common"] = {"hands": 10, "-2": 4.0, "-1": 5.0, "0": 6.0, "1": 5.0, "2": 4.0}
    diagnostic = mr.pool(records)["alignment"]["post_hoc_diagnostic_not_the_rule"]
    assert diagnostic["hands_on_common_frames"] == 120
    assert diagnostic["mean_best_hand_share"] == {
        "-2": 0.4, "-1": 0.5, "0": 0.6, "1": 0.5, "2": 0.4}
    assert diagnostic["unshifted_minus_shifted_interval_95"]["1"] == [0.1, 0.1]
    assert not any("reading" in key for key in diagnostic)
