"""Tests for the real-frame instrument check (`docs/DECISIONS.md` D090).

Offline: no video, no network. The detection files are built here in the wire format the
public ones use, so the decoder is tested against bytes it did not write itself only in the
sense that the encoder below is twenty independent lines.
"""

from __future__ import annotations

import json
import struct
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from cyclegraph.signal import realframes as rf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import measure_epic_instrument as script  # noqa: E402


def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        byte = n & 0x7F
        n >>= 7
        out.append(byte | (0x80 if n else 0))
        if not n:
            return bytes(out)


def _len(field: int, body: bytes) -> bytes:
    return _varint(field << 3 | 2) + _varint(len(body)) + body


def _f32(field: int, value: float) -> bytes:
    return _varint(field << 3 | 5) + struct.pack("<f", value)


def _hand(left: float, top: float, right: float, bottom: float, score: float, side: int) -> bytes:
    box = _f32(1, left) + _f32(2, top) + _f32(3, right) + _f32(4, bottom)
    body = _len(1, box) + _f32(2, score) + _varint(3 << 3) + _varint(3)
    body += _len(4, _f32(1, 0.1) + _f32(2, 0.2))
    if side:
        body += _varint(5 << 3) + _varint(side)
    return body


def _frame(number: int, hands: list[bytes], objects: int = 0) -> bytes:
    out = _len(1, b"P00_00") + _varint(2 << 3) + _varint(number)
    for hand in hands:
        out += _len(3, hand)
    for _ in range(objects):
        out += _len(4, _len(1, _f32(1, 0.0)) + _f32(2, 0.9))
    return out


def _moving(n: int, step_px: float, *, side: int = 1, score: float = 0.9) -> list[bytes]:
    """A 96 px box moving right by `step_px` a frame at 960x540."""
    frames = []
    for i in range(n):
        left = (100.0 + i * step_px) / 960.0
        frames.append(_frame(i + 1, [_hand(left, 0.4, left + 0.1, 0.6, score, side)], objects=1))
    return frames


def _tracks(blobs: list[bytes]) -> rf.HandTracks:
    return rf.hand_tracks([rf.decode_detections(b) for b in blobs])


def test_the_decoder_reads_the_public_wire_format() -> None:
    frame = rf.decode_detections(_frame(300, [_hand(0.25, 0.5, 0.5, 0.75, 0.8, 1),
                                              _hand(0.1, 0.1, 0.2, 0.2, 0.3, 0)], objects=2))
    assert frame.frame_number == 300  # a two-byte varint
    assert [h.side for h in frame.hands] == [1, 0]  # LEFT is the proto default and is absent
    assert frame.hands[0].score == pytest.approx(0.8)
    assert (frame.hands[0].left, frame.hands[0].right) == pytest.approx((0.25, 0.5))
    # The contact state (D092): this helper writes "portable object" on every hand.
    assert [h.state for h in frame.hands] == [3, 3]


def test_a_truncated_message_raises_rather_than_returning_a_partial_frame() -> None:
    blob = _frame(1, [_hand(0.1, 0.1, 0.2, 0.2, 0.9, 0)])
    with pytest.raises(ValueError):
        rf.decode_detections(blob[:-3])


def test_tracks_keep_the_best_hand_per_side_and_drop_low_scores() -> None:
    blobs = [_frame(1, [_hand(0.0, 0.0, 0.1, 0.1, 0.6, 0), _hand(0.5, 0.5, 0.7, 0.7, 0.9, 0),
                        _hand(0.2, 0.2, 0.3, 0.3, 0.49, 1)])]
    tracks = _tracks(blobs)
    assert tracks.present[:, 0].tolist() == [True, False]
    assert tracks.cx[0, 0] == pytest.approx(0.6 * 960)
    assert tracks.width[0, 0] == pytest.approx(0.2 * 960, rel=1e-5)
    assert len(tracks.all_boxes[0]) == 3  # the control still sees the 0.49 detection


def test_a_repeated_or_missing_frame_number_is_an_error() -> None:
    blobs = _moving(3, 1.0)
    with pytest.raises(ValueError):
        _tracks([blobs[0], blobs[0], blobs[2]])
    with pytest.raises(ValueError):
        _tracks([_frame(5, [])])


def test_displacement_is_rescaled_to_the_corpus_interval() -> None:
    tracks = _tracks(_moving(10, 6.0))
    d2, width = rf.centre_displacement(tracks, 2)
    assert d2 == pytest.approx(np.full(8, 12.0), abs=1e-3)
    assert width == pytest.approx(np.full(8, 96.0), abs=1e-3)
    # 12 px over two frames at 60 fps is 12 px per 1/30 s; at 50 fps it is 10.
    assert rf.per_corpus_interval(d2, lag=2, fps=60.0) == pytest.approx(d2)
    assert rf.per_corpus_interval(d2, lag=2, fps=50.0) == pytest.approx(d2 * 50 / 60)


def test_jitter_by_moments_recovers_a_planted_sigma() -> None:
    rng = np.random.default_rng(0)
    n, sigma, v = 200_000, 1.5, 4.0
    noise = rng.normal(0.0, sigma, size=n)  # one axis is enough: the other is still
    x = np.arange(n) * v + noise
    d1, d2 = np.abs(x[1:] - x[:-1]), np.abs(x[2:] - x[:-2])
    assert rf.jitter_sigma(d1, d2) == pytest.approx(sigma, rel=0.03)
    # Accelerating motion breaks the model; the estimate is then absent, not clipped to zero.
    assert rf.jitter_sigma(np.array([1.0]), np.array([10.0])) is None


def test_the_share_interval_resamples_videos_and_not_pairs() -> None:
    # Two videos that disagree completely. Resampling pairs would give a tight interval round
    # one half; resampling videos must reach both extremes.
    out = rf.cluster_share_interval([1000, 0], [1000, 1000], B=2000)
    assert out["share"] == 0.5
    assert out["ci95_low"] == 0.0 and out["ci95_high"] == 1.0
    assert out["n_videos"] == 2
    again = rf.cluster_share_interval([1000, 0], [1000, 1000], B=2000)
    assert again == out  # the seed is fixed


@pytest.mark.parametrize("share, word", [(0.05, "common"), (0.0499, "occasional"),
                                         (0.01, "occasional"), (0.0099, "rare")])
def test_the_frequency_reading_is_the_one_fixed_in_d090(share: float, word: str) -> None:
    assert rf.frequency_reading(share) == word


def test_the_draw_is_deterministic_and_respects_the_exclusions() -> None:
    rows = [{"video_id": f"P{p:02d}_{v:02d}", "duration": "100", "fps": "50",
             "resolution": "1920x1080"} for p in range(1, 13) for v in range(1, 4)]
    rows += [{"video_id": "P27_103", "duration": "100", "fps": "50", "resolution": "1920x1080"},
             {"video_id": "P40_01", "duration": "59.9", "fps": "50", "resolution": "1920x1080"},
             {"video_id": "P41_01", "duration": "100", "fps": "50", "resolution": "1280x720"}]
    eligible = rf.eligible_videos(rows)
    assert set(eligible) == {f"P{p:02d}" for p in range(1, 13)}
    order = rf.draw_order(eligible)
    assert order == rf.draw_order(eligible)
    assert len({v.split("_")[0] for v in order}) == len(order) == 12  # one video a participant
    assert order != rf.draw_order(eligible, seed=1)
    # Reordering the table does not change the draw.
    assert rf.draw_order(rf.eligible_videos(rows[::-1])) == order


def test_window_starts_need_nine_frames_of_one_side_and_a_stable_box() -> None:
    blobs = _moving(30, 2.0)
    blobs[15] = _frame(16, [])  # the hand is lost for one frame
    starts = rf.window_starts(_tracks(blobs))
    frames = [t for t, _, _ in starts]
    assert frames == list(range(0, 7)) + list(range(16, 22))
    assert all(side == 1 for _, side, _ in starts)
    assert starts[0][2] == pytest.approx(4.0, abs=1e-3)
    # A box that doubles in width inside the window is excluded.
    grown = _moving(9, 2.0)
    grown[4] = _frame(5, [_hand(0.1, 0.4, 0.3, 0.6, 0.9, 1)])
    assert rf.window_starts(_tracks(grown)) == []


def test_the_two_strata_are_chosen_as_d090_says() -> None:
    candidates = [(t, 0, float(t % 50)) for t in range(1000)]
    chosen = rf.choose_starts(candidates, n_systematic=20, n_largest=5)
    systematic = [s.frame for s in chosen if s.stratum == "systematic"]
    largest = [s.frame for s in chosen if s.stratum == "largest"]
    assert len(systematic) == 20 and systematic[0] == 0 and systematic[-1] == 999
    assert len(largest) == 5 and all(t % 50 == 49 for t in largest)
    assert min(b - a for a, b in zip(largest, largest[1:])) >= rf.MIN_GAP_FRAMES
    # The gap rule: two near-equal peaks eight frames apart yield one start.
    close = [(0, 0, 9.0), (8, 0, 8.9), (9, 0, 8.8)]
    assert [s.frame for s in rf.choose_starts(close, n_systematic=0, n_largest=2)] == [0, 9]


def test_bins_follow_the_synthetic_grid() -> None:
    assert [rf.bin_index(x) for x in (0.0, 5.69, 5.7, 22.79, 22.8, 34.2, 45.49, 45.5, 300.0)] == [
        0, 0, 1, 1, 2, 3, 3, 4, 4]


def _bins(top_ratio: float, n_top: int = 40, top_videos: int = 4) -> dict[str, dict[str, Any]]:
    ratio = [1.0] * 60 + [top_ratio] * n_top
    reference = [10.0] * 60 + [50.0] * n_top
    video = [i % 4 for i in range(60)] + [i % top_videos for i in range(n_top)]
    return rf.binned_ratio(ratio, reference, video, B=200)


def test_the_collapse_reading_has_three_outcomes_and_an_untested_one() -> None:
    assert rf.collapse_reading(_bins(0.49)) == "reproduced"
    assert rf.collapse_reading(_bins(0.65)) == "inconclusive"
    assert rf.collapse_reading(_bins(0.81)) == "not reproduced"
    # The two edges, from both sides: a threshold moved to 0.6 or 0.7 survived until D093.
    assert rf.collapse_reading(_bins(0.51)) == "inconclusive"
    assert rf.collapse_reading(_bins(0.59)) == "inconclusive"
    assert rf.collapse_reading(_bins(0.79)) == "inconclusive"
    assert rf.collapse_reading(_bins(0.2, n_top=29)) == "UNTESTED"
    assert rf.collapse_reading(_bins(0.2, top_videos=2)) == "UNTESTED"
    thin = _bins(0.2, n_top=29)[rf.TOP_BIN]
    assert thin["status"] == "UNTESTED" and "median_ratio" not in thin


def test_binning_a_ratio_by_its_own_noisy_denominator_manufactures_a_fall() -> None:
    """Why D090 bins each ratio by the other reference. The estimator here is perfect."""
    rng = np.random.default_rng(3)
    n = 20_000
    true = rng.uniform(6.0, 40.0, size=n)
    flow = true.copy()
    noisy = np.abs(true + rng.normal(0.0, 12.0, size=n))    # the ratio's own denominator
    other = np.abs(true + rng.normal(0.0, 1.0, size=n))     # an independent reference
    video = (np.arange(n) % 8).tolist()
    own = rf.binned_ratio((flow / noisy).tolist(), noisy.tolist(), video, B=50)
    cross = rf.binned_ratio((flow / noisy).tolist(), other.tolist(), video, B=50)
    assert rf.collapse_reading(own) != "not reproduced"      # a fall that is not there
    assert own[rf.TOP_BIN]["median_ratio"] < 0.8 * own[rf.PLATEAU_BIN]["median_ratio"]
    assert cross[rf.BIN_NAMES[3]]["median_ratio"] > 0.9
    assert cross[rf.BIN_NAMES[3]]["median_ratio"] > 0.9 * cross[rf.PLATEAU_BIN]["median_ratio"]


def test_spearman_and_the_control_reading() -> None:
    assert rf.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == 1.0
    assert rf.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == -1.0
    assert rf.spearman([1, 1, 2, 2], [1, 1, 2, 2]) == 1.0  # ties take average ranks
    assert rf.spearman([1, 2], [1, 2]) is None
    assert rf.spearman([1, 1, 1], [1, 2, 3]) is None
    assert rf.control_reading(0.6, 0.55) == "uninformative"
    assert rf.control_reading(0.6, 0.45) == "informative"
    assert rf.control_reading(None, 0.4) == "UNTESTED"


def test_the_mirrored_box_and_its_overlap_rule() -> None:
    assert rf.mirrored_box((100.0, 50.0, 200.0, 150.0)) == (760.0, 50.0, 860.0, 150.0)
    assert rf.overlaps_any((0, 0, 10, 10), [(9, 9, 20, 20)])
    assert not rf.overlaps_any((0, 0, 10, 10), [(10, 0, 20, 10)])


def test_pair_records_recover_a_planted_translation() -> None:
    """End to end on rendered frames: a textured scene translating 3 px a frame, with the
    reference box moving with it. Both references and both flow statistics should agree."""
    from cyclegraph.signal.flow_farneback import FarnebackFlow
    from cyclegraph.signal.synthetic import texture

    base = texture(rf.FRAME_HEIGHT, rf.FRAME_WIDTH + 64, seed=4)
    frames = [np.ascontiguousarray(base[:, 40 - 3 * i: 40 - 3 * i + rf.FRAME_WIDTH])
              for i in range(rf.WINDOW + 1)]
    tracks = _tracks(_moving(rf.WINDOW + 1, 3.0))
    records = script.pair_records(frames, tracks, rf.Start(0, 1, "systematic"), FarnebackFlow())
    assert [r["lag"] for r in records] == list(rf.LAGS)
    for record in records:
        expected = 3.0 * record["lag"]
        assert record["detector_px"] == pytest.approx(expected, abs=1e-3)
        assert record["chain_px"] == pytest.approx(expected, rel=0.05)
        assert record["flow_magnitude_px"] == pytest.approx(expected, rel=0.05)
        assert record["flow_vector_px"] == pytest.approx(expected, rel=0.05)
        assert record["mirror_magnitude_px"] is not None  # nothing else was detected


def test_the_video_urls_cover_both_deposits() -> None:
    urls = script.video_urls("P01_13")
    assert len(urls) == 3 and all(u.endswith("/P01_13.MP4") for u in urls)
    assert script.detection_url("P01_13").endswith("/hand-objects/P01/P01_13.pkl")


# ------------------------------------------------------------------ the published artefact

def _artefact() -> dict[str, Any]:
    doc: dict[str, Any] = json.loads((ROOT / "results" / "epic_instrument.json").read_text())
    return doc


def _keys(node: Any) -> list[str]:
    if isinstance(node, dict):
        return list(node) + [k for v in node.values() for k in _keys(v)]
    if isinstance(node, list):
        return [k for v in node for k in _keys(v)]
    return []


def test_the_artefact_is_labelled_post_hoc_and_disowns_the_registered_control() -> None:
    doc = _artefact()
    assert doc["post_hoc"] is True
    assert "D090" in doc["decision"]
    assert "NC-f" in doc["what_this_is_not"] and "UNTESTED" in doc["what_this_is_not"]
    assert "exposure" in doc["what_this_is_not"]


def test_the_artefact_computes_no_exposure_quantity() -> None:
    text = json.dumps(_artefact()).lower()
    keys = [k.lower() for k in _keys(_artefact())]
    for word in ("hal", "duty", "mm_per_s", "speed", "tlv"):
        assert not any(word in k.split("_") for k in keys), word
    assert "mm/s" not in text.replace("no hal, duty cycle or speed in mm/s", "")


def test_the_artefact_carries_no_per_video_number() -> None:
    """Videos are named once, in provenance, with hashes. Every measurement block is pooled."""
    doc = _artefact()
    names = [v["video_id"] for v in doc["provenance"]["videos"]]
    assert len(names) == len(set(names)) == rf.N_VIDEOS
    assert len({n.split("_")[0] for n in names}) == rf.N_VIDEOS  # one video a participant
    for block in ("m1_displacement", "m2_flow_on_real_pairs", "m3_real_frames_as_texture"):
        text = json.dumps(doc[block])
        assert not any(n in text or n.split("_")[0] in text for n in names), block
        assert "per_video" not in text and "by_video" not in text
    for video in doc["provenance"]["videos"]:
        assert len(video["video_sha256"]) == 64 and len(video["detections_sha256"]) == 64


def test_the_artefact_readings_follow_from_its_own_numbers() -> None:
    doc = _artefact()
    m1 = doc["m1_displacement"]
    assert m1["reading"] == rf.frequency_reading(m1["share"]["at_or_above_22.8_px"]["share"])
    assert "under-covers" in m1["interval"]
    m2 = doc["m2_flow_on_real_pairs"]
    for arm in ("flow_magnitude_over_detector_reference", "direct_vector_over_chain_reference"):
        assert m2[arm]["reading"] == rf.collapse_reading(m2[arm]["bins"])
        for cell in m2[arm]["bins"].values():
            tested = cell["n_pairs"] >= rf.MIN_BIN_PAIRS and cell["n_videos"] >= rf.MIN_BIN_VIDEOS
            assert (cell["status"] == "MEASURED") == tested
    control = m2["mirrored_box_control"]
    assert control["reading"] == rf.control_reading(control["spearman_hand_box"],
                                                    control["spearman_mirrored_box"])
    effort = doc["effort"]
    assert effort["gpu_s"] == 0 and effort["usd"] == 0 and effort["labels"] == 0


def test_the_extraction_rate_is_the_datasets_and_not_the_containers() -> None:
    assert script.extraction_rate(59.9400599400599) == 60
    assert script.extraction_rate(50.0) == 50


def _oscillating(n: int, delay: int) -> tuple[list[Any], rf.HandTracks]:
    """A scene swinging left and right, and a detection file whose frame j shows the box
    where the scene was at frame j - delay."""
    from cyclegraph.signal.synthetic import texture

    def x(i: int) -> float:
        return float(30.0 * np.sin(2.0 * np.pi * i / 23.0) + 20.0 * np.sin(2.0 * np.pi * i / 61.0))

    base = texture(rf.FRAME_HEIGHT, rf.FRAME_WIDTH + 120, seed=2)
    starts = [60 - int(round(x(i))) for i in range(n)]
    frames = [np.ascontiguousarray(base[:, s: s + rf.FRAME_WIDTH]) for s in starts]
    blobs = []
    for j in range(n):
        left = (400.0 + round(x(j - delay))) / 960.0
        blobs.append(_frame(j + 1, [_hand(left, 0.4, left + 0.1, 0.6, 0.9, 1)]))
    return frames, _tracks(blobs)


@pytest.mark.parametrize("delay", [0, 3])
def test_the_alignment_check_finds_a_planted_frame_offset(delay: int) -> None:
    """The check that caught the 59.94 against 60 drift: it must report 0 when box j sits on
    image j, and the delay when the detection file runs that many frames late."""
    frames, tracks = _oscillating(140, delay)
    alignment = script.Alignment(tracks)
    for i, frame in enumerate(frames):
        alignment.add(i, frame)
    best = alignment.best_offsets()
    assert best[0] == delay
    assert best[2] is None  # sixteen frames is too little to say anything
