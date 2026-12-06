"""The three verdict files that had readers and no writer, and the two refusals on the
aggregate path (`docs/DECISIONS.md` D092).

**Everything here is synthetic.** Labels, speeds and sides are invented; no assertion is
about what any corpus would show.
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import asdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import compare_label_sources  # noqa: E402
import draw_sample  # noqa: E402
import judge_negative_control  # noqa: E402
import score_hal  # noqa: E402
from tests.test_registered_path import (  # noqa: E402
    REV,
    _card_statuses,
    _corpus,
    _nothing_written_as_the_corpus,
    _synthesise,
)

from cyclegraph.corpus.manifest import MetadataRow, clip_id  # noqa: E402
from cyclegraph.corpus.sampling import sample_times  # noqa: E402
from cyclegraph.estimation import controls  # noqa: E402
from cyclegraph.estimation.controls import Side  # noqa: E402
from cyclegraph.models import IDENTIFIER  # noqa: E402


def _side(median_hal: float | None = 4.0, duty: float | None = 0.8, *, registered: bool = True,
          label_source: str = "judge", mapping: str = "akkas-2015-speed-dc",
          corpus: str = "x") -> Side:
    return Side(corpus=corpus, registered=registered, mapping=mapping,
                label_source=label_source, n_clips=200, median_hal=median_hal,
                median_duty_cycle=duty)


# --- the registered rules ---------------------------------------------------------------


@pytest.mark.parametrize("factory, control, status", [
    (4.0, 3.5, "HOLDS"),     # the gap is the threshold: "at least 0.5"
    (4.0, 3.51, "FAILED"),
    (4.0, 5.0, "FAILED"),    # a control above the factory is a failure, not an absence
    (6.0, 2.0, "HOLDS"),
])
def test_nc_f_is_the_registered_gap_inclusive(factory: float, control: float,
                                              status: str) -> None:
    record = controls.nc_frequency_record(_side(factory), _side(control))
    assert record["status"] == status and record["threshold_hal_gap"] == 0.5


@pytest.mark.parametrize("duty_gap, hal_gap, status", [
    (0.25, 1.0, "HOLDS"), (0.24, 3.0, "FAILED"), (0.5, 0.9, "FAILED"), (0.5, 2.0, "HOLDS")])
def test_nc_dc_needs_both_gaps(duty_gap: float, hal_gap: float, status: str) -> None:
    record = controls.nc_duty_cycle_record(_side(3.0 + hal_gap, 0.25 + duty_gap),
                                           _side(3.0, 0.25))
    assert record["status"] == status


@pytest.mark.parametrize("factory, control, fragment", [
    (None, _side(), "factory side does not exist"),
    (_side(), None, "side does not exist"),
    (_side(registered=False), _side(), "not a registered draw"),
    (_side(), _side(registered=False), "not ruled the registered control sample"),
    (_side(), _side(mapping="radwin-2015-freq-dc"), "not the primary path"),
    (_side(), _side(label_source="probe"), "different sources"),
    (_side(), _side(median_hal=None), "no median HAL"),
    (_side(float("nan")), _side(), "no median HAL"),
])
def test_a_side_that_may_not_be_judged_is_untested_with_the_reason(
        factory: Side | None, control: Side | None, fragment: str) -> None:
    for record in (controls.nc_frequency_record(factory, control),
                   controls.nc_duty_cycle_record(factory, control)):
        assert record["status"] == "UNTESTED" and fragment in str(record["note"])
        assert "hal_gap" not in record and "duty_cycle_gap" not in record


def test_nc_dc_without_a_duty_cycle_is_untested_and_nc_f_is_not() -> None:
    factory, control = _side(5.0, None), _side(3.0, None)
    assert controls.nc_duty_cycle_record(factory, control)["status"] == "UNTESTED"
    assert controls.nc_frequency_record(factory, control)["status"] == "HOLDS"


# --- D092's readings on a control alone -------------------------------------------------


def test_the_joint_reading_is_arithmetic_on_the_two_registered_numbers() -> None:
    assert controls.joint_reading(5.7)["reading"] == "jointly satisfiable"   # 6.2 is inside
    assert controls.joint_reading(5.71)["reading"] == "not jointly satisfiable"
    low = controls.joint_reading(1.0)
    assert low["remaining_window"] == [2.4, 6.2] and low["remaining_width"] == 3.8
    high = controls.joint_reading(4.0)
    assert high["remaining_window"] == [4.5, 6.2]
    assert controls.joint_reading(7.0)["remaining_window"] is None


def test_the_sign_test_is_exact_and_drops_ties() -> None:
    assert controls.sign_test_p([1.0] * 6) == 1 / 64
    assert controls.sign_test_p([1.0] * 5 + [-1.0]) == 7 / 64
    assert controls.sign_test_p([1.0] * 6 + [0.0] * 4) == 1 / 64
    assert controls.sign_test_p([-1.0] * 6) == 1.0
    assert controls.sign_test_p([0.0, 0.0]) is None


def test_holm_is_monotone_and_capped() -> None:
    assert controls.holm([0.01, 0.04]) == [0.02, 0.04]
    assert controls.holm([0.04, 0.01]) == [0.04, 0.02]
    assert controls.holm([0.03, 0.02]) == [0.04, 0.04]
    assert controls.holm([0.9, 0.8]) == [1.0, 1.0]


def test_c3_needs_six_videos_a_half_point_and_the_first_holm_step() -> None:
    assert controls.discrimination_reading([2.0] * 5, [9.0] * 5)["reading"] == "UNTESTED"
    assert controls.discrimination_reading([2.0] * 6, [9.0] * 6)["reading"] == "discriminates"
    # Six of six positive but under the registered gap.
    small = controls.discrimination_reading([0.49] * 6, [9.0] * 6)
    assert small["reading"] == "does not discriminate"
    # A large median with one video against: p = 7/64, above 0.025.
    mixed = controls.discrimination_reading([2.0] * 5 + [-0.1], [9.0] * 6)
    assert mixed["reading"] == "does not discriminate" and mixed["sign_test_p_hal"] == 7 / 64
    # The threshold is inclusive, as the registered gap is.
    assert controls.discrimination_reading([0.5] * 6, [9.0] * 6)["reading"] == "discriminates"


def test_set_hal_is_the_clip_arithmetic_and_refuses_what_has_no_image() -> None:
    got = controls.set_hal([300.0, 400.0], [100.0, 100.0], [True, False], hand_breadth_mm=85.0)
    assert got is not None
    speed, duty, hal = got
    assert speed == pytest.approx(((300.0 ** 2 + 400.0 ** 2) / 2) ** 0.5 * 0.85)
    assert duty == 0.5 and 0.0 < hal < 10.0
    assert controls.set_hal([300.0], [100.0], [False], hand_breadth_mm=85.0) is None
    assert controls.set_hal([], [100.0], [True], hand_breadth_mm=85.0) is None


def test_the_median_interval_is_seeded_and_contains_the_median() -> None:
    values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]
    first, again = controls.median_interval(values), controls.median_interval(values)
    assert first == again and first is not None and first[0] <= 4.0 <= first[1]
    assert controls.median_interval([1.0]) is None


# --- the judge script --------------------------------------------------------------------


def _write_side(path: Path, side: Side, *, nested: bool = False) -> None:
    payload: dict[str, object] = asdict(side)
    path.write_text(json.dumps({"side": payload} if nested else payload))


def test_with_no_factory_side_both_controls_are_untested_and_the_card_agrees(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write_side(tmp_path / "epic_control_side.json", _side(3.0, registered=False), nested=True)
    assert judge_negative_control.main(["--results-dir", str(tmp_path)]) == 0
    for name in ("nc_frequency.json", "nc_duty_cycle.json"):
        record = json.loads((tmp_path / name).read_text())
        assert record["status"] == "UNTESTED" and "factory side does not exist" in record["note"]
    statuses = _card_statuses(tmp_path)
    assert statuses["NC-f"] == statuses["NC-dc"] == "UNTESTED"
    assert not any(ch.isdigit() for ch in capsys.readouterr().out)


def test_a_measured_but_unruled_control_cannot_produce_a_verdict(tmp_path: Path) -> None:
    _write_side(tmp_path / "factory_side.json", _side(6.0, 0.9))
    _write_side(tmp_path / "epic_control_side.json", _side(1.0, registered=False), nested=True)
    assert judge_negative_control.main(["--results-dir", str(tmp_path)]) == 0
    record = json.loads((tmp_path / "nc_frequency.json").read_text())
    assert record["status"] == "UNTESTED" and "owner's ruling" in record["note"]


def test_two_registered_sides_reach_the_card(tmp_path: Path) -> None:
    _write_side(tmp_path / "factory_side.json", _side(5.0, 0.9))
    _write_side(tmp_path / "epic_control_side.json", _side(3.0, 0.5), nested=True)
    _write_side(tmp_path / "ego4d_control_side.json", _side(4.5, 0.3))
    assert judge_negative_control.main(["--results-dir", str(tmp_path)]) == 0
    statuses = _card_statuses(tmp_path)
    assert statuses["NC-f"] == "HOLDS"       # 5.0 - 3.0 clears 0.5
    assert statuses["NC-dc"] == "FAILED"     # the duty gap clears 0.25, the HAL gap is 0.5


def test_a_malformed_side_is_an_error_and_not_an_absence(tmp_path: Path) -> None:
    (tmp_path / "factory_side.json").write_text(json.dumps({"corpus": "x", "registered": "yes"}))
    assert judge_negative_control.main(["--results-dir", str(tmp_path)]) == 2
    assert not (tmp_path / "nc_frequency.json").exists()


# --- H1a ----------------------------------------------------------------------------------


def _pilot(tmp: Path, *, flip_every: int, second_source: str = "judge",
           drop_last_row: bool = False) -> tuple[Path, Path, Path]:
    """One small manifest and two label files; the second flips every n-th label."""
    rows = _corpus(factories=1, workers=3, clips=2)
    manifest = tmp / "clips.jsonl"
    manifest.write_text("".join(json.dumps(asdict(r)) + "\n" for r in rows))
    first, second = tmp / "labels.jsonl", tmp / "labels_second.jsonl"
    with first.open("w") as one, second.open("w") as two:
        for row in rows:
            cid = clip_id(row.factory_id, row.worker_id, row.clip_index)
            times = sample_times(row.duration_s)
            for k, t in enumerate(times):
                on = (k % 4) != 0
                base = {"clip_id": cid, "t_s": t, "label_rev": "synthetic@1",
                        "prompt_variant": "none", "hands_visible": 2}
                one.write(json.dumps({**base, "label_source": "probe", "manipulation": on}) + "\n")
                if drop_last_row and row is rows[-1] and k == len(times) - 1:
                    continue
                flipped = on if (flip_every == 0 or k % flip_every) else False
                two.write(json.dumps({**base, "label_source": second_source,
                                      "manipulation": flipped}) + "\n")
    return manifest, first, second


def _h1a(tmp: Path, manifest: Path, first: Path, second: Path) -> tuple[int, dict[str, object]]:
    out = tmp / "pilot" / "h1a.json"
    code = compare_label_sources.main([
        "--manifest", str(manifest), "--labels", str(first), "--reference-labels", str(second),
        "--corpus-rev", REV, "--out", str(out)])
    record: dict[str, object] = json.loads(out.read_text()) if out.exists() else {}
    return code, record


def test_h1a_holds_when_two_sources_agree_and_the_card_can_read_it(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, record = _h1a(tmp_path, *_pilot(tmp_path, flip_every=0))
    assert code == 0 and record["status"] == "HOLDS" and record["n_pairs"] == 6
    assert record["mean_absolute_difference"] == 0.0 and record["threshold_mad"] == 0.05
    assert record["label_sources"] == ["probe", "judge"]
    assert len(str(record["manifest_sha256"])) == 64
    # Pass or fail on stdout; the difference stays in the file (D018).
    printed = capsys.readouterr().out
    assert "PASS" in printed and not IDENTIFIER.search(printed)
    # Where `score_hal.py --aggregate` and the card read the gate that selects the arm.
    assert score_hal._pilot_status("H1a", tmp_path) == "HOLDS"


def test_h1a_fails_when_the_second_source_disagrees_past_the_bound(tmp_path: Path) -> None:
    # Every third instant goes off in the second file; a quarter of all instants change.
    code, record = _h1a(tmp_path, *_pilot(tmp_path, flip_every=3))
    assert code == 1 and record["status"] == "FAILED"
    assert float(str(record["mean_absolute_difference"])) > 0.05


def test_h1a_between_one_source_and_itself_is_untested(tmp_path: Path) -> None:
    code, record = _h1a(tmp_path, *_pilot(tmp_path, flip_every=0, second_source="probe"))
    assert code == 1 and record["status"] == "UNTESTED"
    assert "agrees with itself" in str(record["reason"])
    assert "mean_absolute_difference" not in record


def test_h1a_is_not_computed_from_part_of_the_pilot(tmp_path: Path) -> None:
    code, record = _h1a(tmp_path, *_pilot(tmp_path, flip_every=0, drop_last_row=True))
    assert code == 1 and record["status"] == "UNTESTED"
    assert "do not cover every sampled instant" in str(record["reason"])


def test_h1a_refuses_without_both_files(tmp_path: Path) -> None:
    manifest, first, _ = _pilot(tmp_path, flip_every=0)
    assert _h1a(tmp_path, manifest, first, tmp_path / "absent.jsonl") == (2, {})


# --- the two refusals on the aggregate path ----------------------------------------------


def _aggregate(tmp: Path, *, seed: int | None = None, keep_labels_for: int | None = None,
               edit_manifest: bool = False, drop_record: bool = False) -> tuple[int, Path]:
    manifest = tmp / "manifest.jsonl"
    manifest.write_text("".join(json.dumps(asdict(r)) + "\n" for r in _corpus()))
    draw_dir, results = tmp / "draw", tmp / "results"
    seed_args = [] if seed is None else ["--seed", str(seed)]
    assert draw_sample.main(["--manifest", str(manifest), "--arm", "B", "--factory-allocation",
                             "equal", "--worker-allocation", "equal", *seed_args,
                             "--out-dir", str(draw_dir)]) == 0
    drawn = draw_dir / "clips_arm_b.jsonl"
    labels, speeds = _synthesise(drawn, tmp)
    if keep_labels_for is not None:
        kept = {clip_id(r.factory_id, r.worker_id, r.clip_index)
                for r in (MetadataRow(**json.loads(line))
                          for line in drawn.read_text().splitlines()[:keep_labels_for])}
        labels.write_text("".join(
            line + "\n" for line in labels.read_text().splitlines()
            if json.loads(line)["clip_id"] in kept))
    if edit_manifest:
        lines = drawn.read_text().splitlines()
        drawn.write_text("\n".join([lines[1], lines[0], *lines[2:]]) + "\n")
    if drop_record:
        (draw_dir / "draw_arm_b.json").unlink()
    (results / "pilot").mkdir(parents=True)
    (results / "pilot" / "h1a.json").write_text(json.dumps({"status": "FAILED"}))
    (results / "nc_duty_cycle.json").write_text(json.dumps({"status": "HOLDS"}))
    code = score_hal.main([
        "--manifest", str(drawn), "--labels", str(labels), "--speeds", str(speeds),
        "--out-dir", str(tmp / "stage"), "--results-dir", str(results),
        "--corpus-rev", REV, "--frame-manifest", str(manifest), "--aggregate"])
    return code, results


def test_a_draw_the_labeller_did_not_finish_is_not_written_as_the_corpus(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Scoring finding N1: labels for 120 of 200 drawn clips aggregated as the corpus, exit 0."""
    code, results = _aggregate(tmp_path, keep_labels_for=120)
    captured = capsys.readouterr()
    assert code == 2 and "labeller has not written a row" in captured.err
    assert _nothing_written_as_the_corpus(results)
    assert not (results / "factory_side.json").exists()
    assert not any(ch.isdigit() for ch in captured.err.split("REFUSING to aggregate:")[1])


def test_one_clip_without_labels_is_enough_to_refuse(tmp_path: Path) -> None:
    code, results = _aggregate(tmp_path, keep_labels_for=199)
    assert code == 2 and _nothing_written_as_the_corpus(results)


def test_a_draw_under_another_seed_is_not_the_registered_draw(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Scoring finding K2: `--seed 123` was accepted and nothing downstream could tell."""
    code, results = _aggregate(tmp_path, seed=123)
    assert code == 2 and "not the registered seed" in capsys.readouterr().err
    assert _nothing_written_as_the_corpus(results)


def test_a_manifest_edited_after_the_draw_is_refused(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, results = _aggregate(tmp_path, edit_manifest=True)
    assert code == 2 and "sha256 is not the one its draw record carries" in capsys.readouterr().err
    assert _nothing_written_as_the_corpus(results)


def test_a_manifest_with_no_draw_record_is_refused(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, results = _aggregate(tmp_path, drop_record=True)
    assert code == 2 and "no draw record" in capsys.readouterr().err
    assert _nothing_written_as_the_corpus(results)


def test_every_verdict_and_the_factory_side_carry_the_draw(tmp_path: Path) -> None:
    code, results = _aggregate(tmp_path)
    assert code == 0
    record_of_draw = json.loads((tmp_path / "draw" / "draw_arm_b.json").read_text())
    for name in ("h3_plausibility.json", "h4_variance.json", "h5_design_effect.json",
                 "factory_side.json"):
        record = json.loads((results / name).read_text())
        assert record["draw_seed"] == 777
        assert record["draw_sha256"] == record_of_draw["draw_sha256"]
        assert record["manifest_sha256"] == record_of_draw["manifest_sha256"]
        assert record["frame_manifest_sha256"] == record_of_draw["manifest_sha256"]
        assert not IDENTIFIER.search(json.dumps(record)), name
    # The factory side is what the judge reads, and it is admissible.
    side = Side.from_payload(json.loads((results / "factory_side.json").read_text()))
    assert side.registered and side.n_clips == 200 and side.label_source == "judge"
    assert side.median_hal is not None and side.median_duty_cycle is not None
    assert 0.0 < side.median_duty_cycle <= 1.0


def test_the_path_from_a_draw_through_the_judge_to_the_card(tmp_path: Path) -> None:
    """Aggregate, judge both controls against invented control sides, and read the card."""
    code, results = _aggregate(tmp_path)
    assert code == 0
    factory = Side.from_payload(json.loads((results / "factory_side.json").read_text()))
    assert factory.median_hal is not None and factory.median_duty_cycle is not None
    _write_side(results / "epic_control_side.json",
                _side(factory.median_hal - 0.6, 0.5), nested=True)
    _write_side(results / "ego4d_control_side.json",
                _side(factory.median_hal - 0.9, factory.median_duty_cycle - 0.3))
    assert judge_negative_control.main(["--results-dir", str(results)]) == 0
    statuses = _card_statuses(results)
    assert statuses["NC-f"] == "HOLDS" and statuses["NC-dc"] == "FAILED"


# --- the control-side harness: its pure parts ---------------------------------------------

import score_control  # noqa: E402

from cyclegraph.signal import realframes as rf  # noqa: E402


def _hand(score: float, state: int, left: float = 0.25) -> rf.DetectedHand:
    return rf.DetectedHand(left, 0.5, left + 0.125, 0.75, score, 1, state)


def test_an_instant_lands_on_the_nearest_decoded_frame_halves_up() -> None:
    assert score_control.frame_index(0.25, 60) == 15
    assert score_control.frame_index(0.25, 50) == 13      # 12.5 goes up
    assert score_control.frame_index(0.5, 50) == 25
    assert score_control.frame_index(0.0, 60) == 0


def test_boxes_are_in_decode_pixels_and_low_scores_are_dropped() -> None:
    frame = rf.FrameDetections(1, (_hand(0.9, 3), _hand(0.49, 3, left=0.5)))
    (box,) = score_control.boxes_of(frame)
    assert (box.x, box.y, box.width, box.height) == (240.0, 270.0, 120.0, 135.0)


@pytest.mark.parametrize("score, state, contact", [
    (0.9, 3, True), (0.9, 4, True), (0.9, 0, False), (0.9, 1, False), (0.9, 2, False),
    (0.49, 3, False), (0.5, 4, True)])
def test_contact_is_a_confident_hand_on_an_object(score: float, state: int,
                                                  contact: bool) -> None:
    assert score_control.in_contact(rf.FrameDetections(1, (_hand(score, state),))) is contact


def _record(n: int = 240, *, px: float | None = 600.0, on_every: int = 2) -> dict[str, object]:
    return {"video_id": "P99_07", "duration_s": n / 4.0, "fps": 59.94, "instants": [
        {"t_s": k / 4.0, "frame": 15 * k + 1, "px_per_s": px, "box_width_px": 100.0,
         "null_reason": None if px is not None else "no hand box",
         "px_per_s_lag2": None if px is None else px / 2, "null_reason_lag2":
         None if px is not None else "no hand box", "ego_px_per_s": 10.0,
         "contact": True, "probe": k % on_every == 0} for k in range(n)]}


def test_a_control_clip_is_scored_by_the_library_and_not_by_the_harness() -> None:
    speed, duty, score = score_control._clip(_record())
    assert speed.status == "ok" and speed.rms_speed_mm_s == pytest.approx(600.0 * 0.85)
    assert speed.mask_source == "100doh" and speed.flow_method == "farneback-cv2"
    assert duty.duty_cycle == 0.5 and duty.label_source == "probe"
    assert score.mapping == "akkas-2015-speed-dc" and score.status == "ok"
    expected = controls.set_hal([600.0], [100.0], [True, False], hand_breadth_mm=85.0)
    assert expected is not None and score.hal == pytest.approx(expected[2], abs=0.051)
    # The sensitivities change the one input they name.
    assert score_control._clip(_record(), lag2=True)[0].rms_speed_mm_s == pytest.approx(255.0)
    assert score_control._clip(_record(), breadth=79.5)[0].rms_speed_mm_s == pytest.approx(477.0)
    assert score_control._clip(_record(), source="contact")[1].duty_cycle == 1.0


def test_a_control_clip_with_no_boxes_has_no_hal() -> None:
    speed, _, score = score_control._clip(_record(px=None))
    assert speed.status != "ok" and score.hal is None


def test_the_clip_reference_names_the_control_corpus_and_no_factory() -> None:
    ref = score_control.clip_ref("P99_07", 60.0, 59.94)
    assert ref.factory_id == "epic-kitchens-100" and ref.clip_id.startswith("epic-kitchens-100/")


def test_summarise_refuses_until_every_drawn_video_is_accounted_for(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    # The draw record is untracked; an invented one of two videos stands in for it.
    draw = tmp_path / "draw.json"
    draw.write_text(json.dumps({"seed": 1, "source_sha256": "0" * 64, "order": [
        {"video_id": "P98_01"}, {"video_id": "P99_07"}]}))
    monkeypatch.setattr(score_control, "DRAW", draw)
    (tmp_path / "control_P99_07.json").write_text(json.dumps(_record()))
    assert score_control.cmd_summarise(tmp_path) == 2
    assert "REFUSING" in capsys.readouterr().err


# --- the tracked artifacts ------------------------------------------------------------------


def _tracked(name: str) -> dict[str, object]:
    loaded: dict[str, object] = json.loads((ROOT / "results" / name).read_text())
    return loaded


def test_the_control_side_artifact_is_post_hoc_changes_no_claim_and_names_nobody() -> None:
    artifact = _tracked("epic_control_side.json")
    assert "Post hoc and unregistered" in str(artifact["what_this_is"])
    assert artifact["claims_changed"] == []
    side = artifact["side"]
    assert isinstance(side, dict) and side["registered"] is False
    text = json.dumps(artifact)
    # No participant or video of the control corpus, and no factory or worker of the other.
    assert not re.search(r"\bP\d{2}(_\d+)?\b", text) and not IDENTIFIER.search(text)
    # The judge may not turn it into a verdict.
    record = controls.nc_frequency_record(_side(6.0), Side.from_payload(side))
    assert record["status"] == "UNTESTED"


def test_the_artifact_readings_follow_from_its_own_numbers() -> None:
    artifact = _tracked("epic_control_side.json")
    c1, c2, c3, c4 = (artifact[k] for k in ("c1_level", "c2_h2c_bounds", "c3_discrimination",
                                            "c4_label_sources"))
    assert isinstance(c1, dict) and isinstance(c2, dict)
    assert isinstance(c3, dict) and isinstance(c4, dict)
    assert c1["joint_with_h3"] == controls.joint_reading(c1["median_hal"])
    low, high = c1["median_hal_ci95"]
    assert low <= c1["median_hal"] <= high
    assert sum(c1["clips_by_hal_status"].values()) == artifact["sample"]["n_measured"]  # type: ignore[index]
    assert (c2["reading"] == "operable") == (
        c2["coverage"] >= c2["coverage_floor"]
        and c2["flow_nulls_over_boxed"] <= c2["flow_null_ceiling"])
    assert (c3["reading"] == "discriminates") == (
        c3["n_videos"] >= controls.C3_MIN_VIDEOS
        and c3["median_paired_hal_difference"] >= c3["threshold_hal_gap"]
        and c3["sign_test_p_hal"] <= c3["alpha"])
    assert c3["holm_adjusted_p_hal"] >= c3["sign_test_p_hal"]
    assert (c4["reading"] == "agree") == (c4["mean_absolute_difference"] <= c4["threshold"])


def test_the_tracked_control_verdicts_are_untested_and_say_why() -> None:
    for name in ("nc_frequency.json", "nc_duty_cycle.json"):
        record = _tracked(name)
        assert record["status"] == "UNTESTED" and "factory side does not exist" in str(record["note"])
    assert _card_statuses(ROOT / "results")["NC-f"] == "UNTESTED"


def test_the_access_probe_records_a_refusal_for_the_factory_corpus_and_sends_no_token() -> None:
    artifact = _tracked("access_probe.json")
    assert artifact["token_sent"] is False
    targets = artifact["targets"]
    assert isinstance(targets, dict)
    assert targets["factory_corpus_shard"]["reading"] == "refused"
    assert targets["factory_corpus_card"]["reading"] == "served"
    assert targets["epic_video"]["reading"] == targets["epic_detections"]["reading"] == "served"


def test_the_access_probe_reads_a_status_and_never_guesses() -> None:
    import probe_access

    assert [probe_access.reading(s) for s in (200, 206, 401, 403, 404, 500, None)] == [
        "served", "served", "refused", "refused", "other", "other", "unreachable"]
    record = probe_access.probe(lambda method, url: (None, {}, "URLError: offline"))
    targets = record["targets"]
    assert isinstance(targets, dict) and record["token_sent"] is False
    assert all(t["reading"] == "unreachable" and t["error"] for t in targets.values())
