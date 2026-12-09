"""Tests for `scripts/run_detector.py`.

The model is the untestable part; everything around it is not, and it is where a GPU run's
work gets silently lost -- a resume that re-detects nothing, boxes written in the wrong
coordinate space, an instant with no row where the detector actually ran. Those are tested
here with a fake detector, offline.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_detector  # noqa: E402
from run_detector import (  # noqa: E402
    ClipFrames,
    build_detector,
    drop_partial_clips,
    rows_per_clip,
    detections_for_clip,
    scale_box,
)

from cyclegraph.corpus.sampling import sample_times  # noqa: E402
from cyclegraph.models import ClipRef  # noqa: E402
from cyclegraph.signal.ports import HandBox, MaskSource  # noqa: E402
from cyclegraph.signal.stores import JsonlDetectionStore  # noqa: E402
from tests import fixtures  # noqa: E402


class _Fake:
    """A detector that finds one box in the middle of whatever it is given."""

    mask_source: MaskSource = "100doh"

    def __init__(self, raise_on: int | None = None) -> None:
        self.calls = 0
        self._raise_on = raise_on

    def boxes(self, frame: np.ndarray) -> list[HandBox]:
        self.calls += 1
        if self._raise_on is not None and self.calls == self._raise_on:
            raise RuntimeError("cuda oom")
        h, w = frame.shape[:2]
        return [HandBox(x=w / 4, y=h / 4, width=w / 2, height=h / 2, score=0.9)]


def _clip() -> ClipRef:
    return ClipRef.model_validate({**fixtures.CLIP_REF, "width": 1920, "height": 1080})


def _frames(n: int, size: tuple[int, int] = (540, 960)) -> ClipFrames:
    return ClipFrames(clip=_clip(), times=[i * 0.25 for i in range(n)],
                      frames=[np.zeros(size, dtype=np.uint8) for _ in range(n)])


def _write_one_clip_manifest(path: Path, *, duration_s: float = 1.0) -> None:
    """A synthetic one-clip manifest whose 1.0 s default plans exactly three instants."""
    keys = ("factory_id", "worker_id", "clip_index", "shard", "byte_start", "byte_end",
            "duration_s", "fps", "width", "height", "codec")
    row = {key: fixtures.CLIP_REF[key] for key in keys}
    row["duration_s"] = duration_s
    path.write_text(json.dumps(row) + "\n")


def _inject_decoded_frames(monkeypatch: pytest.MonkeyPatch, n_frames: int, *,
                           fail_after: int | None = None) -> None:
    """Replace network, ffmpeg and the model with a deterministic synthetic stream."""
    class _ShardReader:
        def __init__(self, *args: object) -> None:
            pass

        def _resolve(self) -> str:
            return "synthetic://clip"

    def decode(argv: list[str], width: int, height: int, *,
               timeout_s: float = 900.0, channels: int = 1) -> Iterator[np.ndarray]:
        for index in range(n_frames):
            if fail_after is not None and index == fail_after:
                raise RuntimeError("injected stream truncation")
            yield np.zeros((height, width, channels), dtype=np.uint8)

    monkeypatch.setattr(run_detector, "ShardReader", _ShardReader)
    monkeypatch.setattr(run_detector, "decode_gray_frames", decode)
    monkeypatch.setattr(run_detector, "build_detector", lambda name: _Fake())


def _inject_stream_frames(monkeypatch: pytest.MonkeyPatch, n_frames: int) -> None:
    """Replace the clip stream itself, so the run-level cardinality check is what fires."""
    def stream(clip: ClipRef, token: str | None) -> Iterator[tuple[float, np.ndarray]]:
        for index in range(n_frames):
            yield index * 0.25, np.zeros((540, 960, 3), dtype=np.uint8)

    monkeypatch.setattr(run_detector, "stream_clip", stream)
    monkeypatch.setattr(run_detector, "build_detector", lambda name: _Fake())


def test_boxes_are_written_in_native_clip_pixels() -> None:
    """`hand_box_width_px` is the hand-breadth scale. A consumer must not have to know this
    script's decode size to interpret it, so the scaling happens before the write."""
    rows = detections_for_clip(_frames(1), _Fake())
    box = rows[0]["boxes"][0]  # type: ignore[index]
    assert box["width"] == pytest.approx(1920 / 2)  # half of native, not half of 960
    assert box["height"] == pytest.approx(1080 / 2)


def test_scale_box_is_the_identity_when_the_sizes_match() -> None:
    box = HandBox(x=10, y=20, width=30, height=40, score=0.5)
    same = scale_box(box, from_width=960, from_height=540, to_width=960, to_height=540)
    assert (same.x, same.y, same.width, same.height) == (10, 20, 30, 40)


def test_every_decoded_instant_gets_a_row_even_with_no_box() -> None:
    """An instant with no row means 'the detector did not run here' to the store that reads
    this. An instant where it ran and found nothing is a different fact."""

    class _Empty(_Fake):
        def boxes(self, frame: np.ndarray) -> list[HandBox]:
            return []

    rows = detections_for_clip(_frames(5), _Empty())
    assert len(rows) == 5
    assert all(r["boxes"] == [] for r in rows)


def test_a_frame_the_model_cannot_process_is_a_value_not_a_crash() -> None:
    """A CUDA OOM on frame 3 of 200,000 must not lose the other 199,999."""
    rows = detections_for_clip(_frames(5), _Fake(raise_on=3))
    assert len(rows) == 5
    assert rows[2]["failed_reason"]
    assert rows[2]["boxes"] == []
    assert not rows[3].get("failed_reason")


def test_detection_rows_refuse_a_frame_lane_shorter_than_their_instants() -> None:
    """The row writer's own contract is exact cardinality, not the shorter of two lists."""
    batch = _frames(2)
    short = ClipFrames(clip=batch.clip, times=[0.0, 0.25, 0.5], frames=batch.frames)
    with pytest.raises(ValueError, match="shorter"):
        detections_for_clip(short, _Fake())


def test_stream_clip_refuses_a_decode_shorter_than_the_sample_plan(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """The decode pairing itself is strict, so a short ffmpeg stream cannot become a silent
    prefix of the plan."""
    _inject_decoded_frames(monkeypatch, 2)
    clip = ClipRef.model_validate({**fixtures.CLIP_REF, "duration_s": 1.0})
    with pytest.raises(ValueError, match="shorter"):
        list(run_detector.stream_clip(clip, None))


def test_a_stream_two_frames_short_of_a_three_frame_plan_fails_closed(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    """The injected regression: two real rows were written, then the run exited 0 and printed
    PASS although the plan had three instants."""
    manifest = tmp_path / "clips.jsonl"
    out = tmp_path / "detections.jsonl"
    _write_one_clip_manifest(manifest)
    _inject_stream_frames(monkeypatch, 2)
    assert len(sample_times(1.0)) == 3

    rc = run_detector.main(["--manifest", str(manifest), "--out", str(out)])

    captured = capsys.readouterr()
    assert rc == 2
    assert "PASS" not in captured.out
    assert "PASS" not in captured.err
    assert "2 of 3" in captured.err
    rows = [json.loads(line) for line in out.read_text().splitlines() if line.strip()]
    assert len(rows) == 2  # retained as a partial clip for the next resume pass to drop


@pytest.mark.parametrize("n_frames", [0, 1, 4])
def test_any_decoded_count_other_than_the_plan_fails_closed(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
        n_frames: int) -> None:
    """Empty, shorter, and longer streams are all cardinality failures, not complete lanes."""
    manifest = tmp_path / "clips.jsonl"
    out = tmp_path / "detections.jsonl"
    _write_one_clip_manifest(manifest)
    _inject_decoded_frames(monkeypatch, n_frames)

    rc = run_detector.main(["--manifest", str(manifest), "--out", str(out)])

    captured = capsys.readouterr()
    assert rc == 2
    assert "PASS" not in captured.out
    assert "PASS" not in captured.err
    rows = [json.loads(line) for line in out.read_text().splitlines() if line.strip()]
    assert len(rows) == min(n_frames, 3)


def test_a_stream_that_raises_mid_clip_fails_closed(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    """A failed lane is nonzero even after a real row has reached the artifact."""
    manifest = tmp_path / "clips.jsonl"
    out = tmp_path / "detections.jsonl"
    _write_one_clip_manifest(manifest)
    _inject_decoded_frames(monkeypatch, 3, fail_after=1)

    rc = run_detector.main(["--manifest", str(manifest), "--out", str(out)])

    captured = capsys.readouterr()
    assert rc == 2
    assert "injected stream truncation" in captured.err
    assert "PASS" not in captured.out
    rows = [json.loads(line) for line in out.read_text().splitlines() if line.strip()]
    assert len(rows) == 1


def test_a_short_stream_is_dropped_and_detected_wholesale_on_resume(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    """The failed invocation's two rows must not survive into the retry: appending them would
    make one clip both short and duplicated."""
    manifest = tmp_path / "clips.jsonl"
    out = tmp_path / "detections.jsonl"
    _write_one_clip_manifest(manifest)
    attempts: list[int] = []

    def stream(clip: ClipRef, token: str | None) -> Iterator[tuple[float, np.ndarray]]:
        count = 2 if not attempts else 3
        attempts.append(count)
        for index in range(count):
            yield index * 0.25, np.zeros((540, 960, 3), dtype=np.uint8)

    monkeypatch.setattr(run_detector, "stream_clip", stream)
    monkeypatch.setattr(run_detector, "build_detector", lambda name: _Fake())
    args = ["--manifest", str(manifest), "--out", str(out)]

    assert run_detector.main(args) == 2
    first = capsys.readouterr()
    assert "PASS" not in first.out
    assert run_detector.main(args) == 0
    second = capsys.readouterr()
    assert "PASS  detections written" in second.out
    assert attempts == [2, 3]
    rows = [json.loads(line) for line in out.read_text().splitlines() if line.strip()]
    assert len(rows) == 3
    assert rows_per_clip(out) == {_clip().clip_id: 3}


def test_an_exactly_planned_stream_writes_every_row_and_passes(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    """Positive control: fail-closed cardinality must not refuse a complete synthetic lane."""
    manifest = tmp_path / "clips.jsonl"
    out = tmp_path / "detections.jsonl"
    _write_one_clip_manifest(manifest)
    _inject_decoded_frames(monkeypatch, 3)

    rc = run_detector.main(["--manifest", str(manifest), "--out", str(out)])

    captured = capsys.readouterr()
    assert rc == 0
    assert "PASS  detections written" in captured.out
    rows = [json.loads(line) for line in out.read_text().splitlines() if line.strip()]
    assert len(rows) == 3
    assert rows_per_clip(out) == {_clip().clip_id: 3}


def test_the_rows_round_trip_through_the_store_that_consumes_them(tmp_path: Path) -> None:
    """The contract between this script and `signal/stores.py`, asserted rather than assumed."""
    rows = detections_for_clip(_frames(3), _Fake())
    path = tmp_path / "detections.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    store = JsonlDetectionStore.from_path(path)
    assert store.mask_source == "100doh"
    found = store.detect(_clip().clip_id, 0.25)
    assert len(found.boxes) == 1
    assert found.boxes[0].width == pytest.approx(960.0)


def test_resume_counts_rows_rather_than_trusting_that_any_exist(tmp_path: Path) -> None:
    """A spot instance is interrupted, not asked, so work already bought is not re-bought --
    but a clip it was interrupted *inside* has rows and is not finished.

    This asserted that two rows made a clip complete, which is the defect
    `docs/DECISIONS.md` D043 names and D052 found still here: a done-set resumes past the part
    of a clip that was never written, and the hole reaches H2c's coverage as no-box samples.
    """
    path = tmp_path / "detections.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in detections_for_clip(_frames(2), _Fake())))
    counts = rows_per_clip(path)
    assert counts == {_clip().clip_id: 2}
    assert rows_per_clip(tmp_path / "absent.jsonl") == {}

    # Two rows is not a finished clip: the plan for this clip is far longer, so a caller
    # comparing against the sample plan sees it as partial.
    assert len(sample_times(_clip().duration_s)) > 2


def test_a_partly_written_clip_is_dropped_so_the_rerun_appends_a_whole_one(
        tmp_path: Path) -> None:
    """Without this the re-run appends a second copy of the clip's rows and the file carries a
    clip that is both short and duplicated."""
    path = tmp_path / "detections.jsonl"
    rows = detections_for_clip(_frames(3), _Fake())
    other = [{**r, "clip_id": "factory_002/worker_009/000004"} for r in rows[:2]]
    path.write_text("\n".join(json.dumps(r) for r in rows + other) + "\n")

    kept = drop_partial_clips(path, {_clip().clip_id})
    assert kept == 2
    remaining = rows_per_clip(path)
    assert _clip().clip_id not in remaining
    assert remaining == {"factory_002/worker_009/000004": 2}
    assert drop_partial_clips(path, set()) == 0  # nothing to do is not a rewrite


def test_an_unknown_detector_is_refused_by_name() -> None:
    """`CONTRACTS.md`'s `mask_source` is a closed enum and this is where a third one would
    otherwise sneak in."""
    with pytest.raises(ValueError, match="not a detector this contract knows"):
        build_detector("mediapipe")
