#!/usr/bin/env python3
"""Score a public control corpus through the factory path's own functions (D092).

The registered frequency control (NC-f) is a factory minus EPIC-KITCHENS gap in speed-path
HAL. The factory side does not exist. This measures the other side, on the 28 public
EPIC-KITCHENS-100 videos of the D090 seeded draw, with the same library calls
`build_signal.py` and `score_hal.py` make: 4 Hz instants, the pair (t, t + 1/fps_clip),
Farneback at the tracked defaults, mask-complement-median ego-motion, 85 mm hand breadth,
`akkas-2015-speed-dc`, and the tracked probe head over frozen DINOv2-small as the labeller.
Hand boxes are the dataset's hosted detections.

    run        fetch (if absent), decode, measure and label each video; one record per
               video under results/epic_control/; resumable; a video fetched here is
               deleted after it is measured
    summarise  pool the per-video records into results/epic_control_side.json

It writes no verdict. `results/nc_frequency.json` is `scripts/judge_negative_control.py`'s,
and with no factory side that is `UNTESTED`.

Nothing here is redistributed: the tracked artifact is pooled over participants and names
no video. EPIC-KITCHENS-100 is released for non-commercial research.

`run` needs network, `ffmpeg`, torch and transformers; no token and no GPU.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import pickle
import resource
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import measure_epic_instrument as mei  # noqa: E402
from artifact_io import atomic_write_bytes, atomic_write_text  # noqa: E402
from cyclegraph.corpus.sampling import ANALYSIS_HZ, sample_times  # noqa: E402
from cyclegraph.estimation import controls  # noqa: E402
from cyclegraph.exposure.duty import H1A_LABEL_SOURCE_MAD, agreement, duty_cycle_estimate  # noqa: E402
from cyclegraph.exposure.score import score_speed_path  # noqa: E402
from cyclegraph.models import COVERAGE_FLOOR, FLOW_NULL_CEILING, ClipRef  # noqa: E402
from cyclegraph.signal import realframes as rf  # noqa: E402
from cyclegraph.signal.flow_farneback import FarnebackFlow  # noqa: E402
from cyclegraph.signal.ports import Flow, HandBox, box_mask, largest_box  # noqa: E402
from cyclegraph.signal.speed import (  # noqa: E402
    HAND_BREADTH_MM,
    SpeedSample,
    ego_motion,
    hand_speed_estimate,
    speed_sample,
)

OUT = ROOT / "results" / "epic_control_side.json"
WORK = ROOT / "results" / "epic_control"
DRAW = mei.WORK / "draw.json"
D091_FETCH = mei.WORK / "fetch.json"
PROBE = ROOT / "results" / "probe_manipulation.joblib"
CORPUS = "epic-kitchens-100"
ANNOTATION_FILES = ("EPIC_100_train.csv", "EPIC_100_validation.csv", "EPIC_100_verb_classes.csv")
ANNOTATIONS_URL = ("https://raw.githubusercontent.com/epic-kitchens/epic-kitchens-100-annotations/"
                   f"{mei.ANNOTATIONS_COMMIT}/")
CONTACT_STATES = frozenset({3, 4})  # portable object, stationary object
SENSITIVITY_BREADTHS_MM = (79.5, 90.4)
BATCH = 32
IDENTICAL = "the two frames of this pair are identical"
NO_PAIR = "no decoded pair at this instant"
NO_ROW = "no detection row for this frame"


def frame_index(t_s: float, rate: int) -> int:
    """The decoded frame an instant lands on: nearest, halves up, so 50 fps is deterministic."""
    return int(math.floor(t_s * rate + 0.5))


def boxes_of(frame: rf.FrameDetections) -> list[HandBox]:
    """Hands at or above the score threshold, in decode pixels."""
    out: list[HandBox] = []
    for hand in frame.hands:
        width = (hand.right - hand.left) * rf.FRAME_WIDTH
        height = (hand.bottom - hand.top) * rf.FRAME_HEIGHT
        if hand.score < rf.MIN_HAND_SCORE or width <= 0 or height <= 0:
            continue
        out.append(HandBox(x=hand.left * rf.FRAME_WIDTH, y=hand.top * rf.FRAME_HEIGHT,
                           width=width, height=height, score=min(max(hand.score, 0.0), 1.0)))
    return out


def in_contact(frame: rf.FrameDetections) -> bool:
    """D092 C4: any hand at or above the threshold touching a portable or stationary object."""
    return any(h.score >= rf.MIN_HAND_SCORE and h.state in CONTACT_STATES for h in frame.hands)


def clip_ref(video: str, duration_s: float, fps: float) -> ClipRef:
    participant, number = video.split("_")
    return ClipRef(
        clip_id=f"{CORPUS}/{participant}/{int(number):06d}", factory_id=CORPUS,
        worker_id=participant, clip_index=int(number), shard="public", byte_start=0, byte_end=1,
        duration_s=duration_s, fps=fps, width=1920, height=1080, codec="h264",
        corpus_rev=f"{mei.ORIGINAL}+{mei.EXTENSION}")


# --------------------------------------------------------------------------------------- run

def _decode(path: Path, rate: int, pix_fmt: str, channels: int
            ) -> tuple[subprocess.Popen[bytes], int, tuple[int, ...]]:
    shape: tuple[int, ...] = ((rf.FRAME_HEIGHT, rf.FRAME_WIDTH) if channels == 1
                              else (rf.FRAME_HEIGHT, rf.FRAME_WIDTH, channels))
    process = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-nostdin", "-threads", "2", "-i", str(path),
         "-map", "0:v:0", "-r", str(rate),
         "-vf", f"scale={rf.FRAME_WIDTH}:{rf.FRAME_HEIGHT},format={pix_fmt}",
         "-f", "rawvideo", "-pix_fmt", pix_fmt, "-"],
        stdout=subprocess.PIPE)
    return process, rf.FRAME_WIDTH * rf.FRAME_HEIGHT * channels, shape


def _frames(path: Path, rate: int, wanted_grey: set[int], wanted_colour: set[int]
            ) -> Iterator[tuple[int, npt.NDArray[np.uint8] | None, npt.NDArray[np.uint8] | None]]:
    """Every decoded frame index, with the grey and colour frame where one was asked for.

    Two decoders over the same file: grey exactly as `build_signal.py` asks ffmpeg for it,
    and colour for the labeller, which was fitted on colour (D040).
    """
    grey, grey_size, grey_shape = _decode(path, rate, "gray", 1)
    colour, colour_size, colour_shape = _decode(path, rate, "rgb24", 3)
    assert grey.stdout is not None and colour.stdout is not None
    index = 0
    while True:
        raw_grey = grey.stdout.read(grey_size)
        raw_colour = colour.stdout.read(colour_size)
        if len(raw_grey) < grey_size or len(raw_colour) < colour_size:
            break
        yield (index,
               np.frombuffer(raw_grey, dtype=np.uint8).reshape(grey_shape).copy()
               if index in wanted_grey else None,
               np.frombuffer(raw_colour, dtype=np.uint8).reshape(colour_shape).copy()
               if index in wanted_colour else None)
        index += 1
    for process in (grey, colour):
        if process.stdout is not None:
            process.stdout.close()
        process.wait()


def _measure_pair(estimator: FarnebackFlow, first: npt.NDArray[np.uint8] | None,
                  second: npt.NDArray[np.uint8] | None, boxes: Sequence[HandBox], *,
                  t_s: float, dt_s: float, no_box_reason: str | None
                  ) -> tuple[SpeedSample, float | None]:
    """One pair through `speed_sample`, in `build_signal.py`'s order, plus ego-motion px/s."""
    if not boxes:
        return speed_sample(None, [], t_s=t_s, dt_s=dt_s, no_box_reason=no_box_reason), None
    if first is None or second is None:
        return speed_sample(None, boxes, t_s=t_s, dt_s=dt_s, flow_reason=NO_PAIR), None
    if np.array_equal(first, second):
        return speed_sample(None, boxes, t_s=t_s, dt_s=dt_s, flow_reason=IDENTICAL), None
    field: Flow | None = estimator.flow(first, second)
    sample = speed_sample(field, boxes, t_s=t_s, dt_s=dt_s)
    ego: float | None = None
    box = largest_box(boxes)
    if field is not None and box is not None:
        try:
            ex, ey = ego_motion(field, box_mask(field.shape[:2], [box]))
            ego = math.hypot(ex, ey) / dt_s
        except ValueError:
            ego = None
    return sample, ego


def measure_video(entry: dict[str, Any], mp4: Path, pkl: Path, features: Any, probe: Any
                  ) -> dict[str, Any]:
    import cv2

    cv2.setNumThreads(1)
    video, fps, duration = str(entry["video_id"]), float(entry["fps"]), float(entry["duration_s"])
    rate = mei.extraction_rate(fps)
    usage0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu0, wall0 = time.process_time(), time.time()
    with pkl.open("rb") as fh:
        blobs = pickle.load(fh)  # a list of bytes; the file is a public research artefact
    by_number = {d.frame_number: d for d in (rf.decode_detections(b) for b in blobs)}

    times = sample_times(duration)
    index = [frame_index(t, rate) for t in times]
    wanted_grey = {i + k for i in index for k in (0, 1, 2)}
    grey: dict[int, npt.NDArray[np.uint8]] = {}
    colour: dict[int, npt.NDArray[np.uint8]] = {}
    estimator = FarnebackFlow()
    instants: list[dict[str, Any] | None] = [None] * len(times)
    labels: list[bool | None] = [None] * len(times)
    pending: list[int] = []
    at = {i: k for k, i in enumerate(index)}
    decoded = 0

    def flush() -> None:
        if not pending:
            return
        predicted = probe.predict(features.extract([colour.pop(index[k]) for k in pending]))
        for k, value in zip(pending, predicted, strict=True):
            labels[k] = bool(value)
        pending.clear()

    def finish(k: int) -> None:
        i, t_s = index[k], times[k]
        row = by_number.get(i + 1)  # the hosted frame numbers are 1-based
        boxes = boxes_of(row) if row is not None else []
        one, ego = _measure_pair(estimator, grey.get(i), grey.get(i + 1), boxes, t_s=t_s,
                                 dt_s=1.0 / rate, no_box_reason=NO_ROW if row is None else None)
        two, _ = _measure_pair(estimator, grey.get(i), grey.get(i + 2), boxes, t_s=t_s,
                               dt_s=2.0 / rate, no_box_reason=NO_ROW if row is None else None)
        instants[k] = {
            "t_s": t_s, "frame": i + 1, "px_per_s": one.px_per_s,
            "box_width_px": one.box_width_px, "null_reason": one.null_reason,
            "px_per_s_lag2": two.px_per_s, "null_reason_lag2": two.null_reason,
            "ego_px_per_s": ego,
            "contact": None if row is None else in_contact(row),
        }
        # A frame is dropped once no later instant can need it.
        keep_from = index[k + 1] if k + 1 < len(index) else i + 3
        for j in [j for j in grey if j < keep_from]:
            del grey[j]

    for n, grey_frame, colour_frame in _frames(mp4, rate, wanted_grey, set(index)):
        decoded = n + 1
        if grey_frame is not None:
            grey[n] = grey_frame
        if colour_frame is not None:
            colour[n] = colour_frame
            pending.append(at[n])
            if len(pending) >= BATCH:
                flush()
        k = at.get(n - 2)
        if k is not None:
            finish(k)
    flush()
    for k in range(len(times)):
        if instants[k] is None:
            finish(k)
    for k, record in enumerate(instants):
        assert record is not None
        record["probe"] = labels[k]

    usage1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    return {
        "video_id": video, "fps": fps, "duration_s": duration, "extraction_rate": rate,
        "frames_decoded": decoded, "frames_in_detections": len(by_number),
        "instants": instants,
        "cpu_s_python": round(time.process_time() - cpu0, 1),
        "cpu_s_ffmpeg": round((usage1.ru_utime + usage1.ru_stime)
                              - (usage0.ru_utime + usage0.ru_stime), 1),
        "wall_s": round(time.time() - wall0, 1),
    }


def _fetch(video: str, videos: Path) -> dict[str, Any]:
    """The video and its detections, from D091's directory when they are there."""
    known = {f["video_id"]: f for f in json.loads(D091_FETCH.read_text())["fetched"]} \
        if D091_FETCH.exists() else {}
    held_mp4, held_pkl = mei.WORK / "videos" / f"{video}.MP4", mei.WORK / "videos" / f"{video}.pkl"
    t0 = time.time()
    if held_mp4.exists() and held_pkl.exists():
        mp4, pkl, fetched, url = held_mp4, held_pkl, False, known.get(video, {}).get("video_url")
    else:
        mp4, pkl, fetched = videos / f"{video}.MP4", videos / f"{video}.pkl", True
        found = next(((u, n) for u in mei.video_urls(video)
                      if (n := mei._length(u)) is not None), None)
        det_size = mei._length(mei.detection_url(video))
        if found is None or det_size is None:
            raise OSError("video or detections not served")
        url, size = found
        if not mp4.exists():
            mei.download(url, mp4, size)
        if not pkl.exists():
            mei.download(mei.detection_url(video), pkl, det_size)
    record = {
        "video_url": url, "video_bytes": mp4.stat().st_size, "video_sha256": mei._sha256(mp4),
        "detections_bytes": pkl.stat().st_size, "detections_sha256": mei._sha256(pkl),
        "fetched_here": fetched, "fetch_wall_s": round(time.time() - t0, 1),
        "mp4": str(mp4), "pkl": str(pkl)}
    before = known.get(video)
    if before is not None and (before["video_sha256"] != record["video_sha256"]
                               or before["detections_sha256"] != record["detections_sha256"]):
        raise OSError("sha256 differs from the D091 fetch record")
    record["matches_d091_fetch"] = None if before is None else True
    return record


def cmd_run(work: Path, shard: int, of: int) -> int:
    import torch

    from labellers.probe import ManipulationProbe
    from run_labeller import DinoFeatures

    torch.set_num_threads(2)
    order = json.loads(DRAW.read_text())["order"]
    videos = work / "videos"
    videos.mkdir(parents=True, exist_ok=True)
    features, probe = DinoFeatures(device="cpu"), ManipulationProbe.load(PROBE)
    failed = 0
    for position, entry in enumerate(order):
        if position % of != shard:
            continue
        video = entry["video_id"]
        done, missing = work / f"control_{video}.json", work / f"missing_{video}.json"
        if done.exists() or missing.exists():
            continue
        try:
            fetch = _fetch(video, videos)
        except OSError as error:
            atomic_write_text(missing, json.dumps({"video_id": video, "why": str(error)}) + "\n")
            failed += 1
            continue
        mp4, pkl = Path(fetch.pop("mp4")), Path(fetch.pop("pkl"))
        record = measure_video(entry, mp4, pkl, features, probe)
        record["draw_position"] = position
        record["fetch"] = fetch
        atomic_write_text(done, json.dumps(record) + "\n")
        if fetch["fetched_here"]:
            mp4.unlink()  # the detections are small and kept; the video is refetchable
        print(f"measured draw position {position}: {record['cpu_s_python']} + "
              f"{record['cpu_s_ffmpeg']} CPU-s", flush=True)
    return 1 if failed else 0


# --------------------------------------------------------------------------------- summarise

def _annotations(work: Path) -> tuple[dict[str, list[tuple[int, int, bool]]], dict[str, str],
                                      list[str]]:
    """Per video, (start frame, stop frame, is repetitive) for every narrated segment."""
    hashes: dict[str, str] = {}
    texts: dict[str, str] = {}
    for name in ANNOTATION_FILES:
        path = work / name
        if not path.exists():
            with urllib.request.urlopen(ANNOTATIONS_URL + name, timeout=120) as response:
                atomic_write_bytes(path, response.read())
        raw = path.read_bytes()
        hashes[name] = hashlib.sha256(raw).hexdigest()
        texts[name] = raw.decode()
    classes = {int(r["id"]): r["key"] for r in csv.DictReader(io.StringIO(texts[ANNOTATION_FILES[2]]))}
    matched = sorted(set(classes.values()) & controls.REPETITIVE_VERBS)
    segments: dict[str, list[tuple[int, int, bool]]] = {}
    for name in ANNOTATION_FILES[:2]:
        for row in csv.DictReader(io.StringIO(texts[name])):
            key = classes[int(row["verb_class"])]
            segments.setdefault(row["video_id"], []).append(
                (int(row["start_frame"]), int(row["stop_frame"]),
                 key in controls.REPETITIVE_VERBS))
    return segments, hashes, matched


def _clip(record: dict[str, Any], *, lag2: bool = False, breadth: float = HAND_BREADTH_MM,
          source: str = "probe") -> tuple[Any, Any, Any]:
    """(HandSpeedEstimate, DutyCycleEstimate, HALScore) for one video, by the library."""
    clip = clip_ref(record["video_id"], record["duration_s"], record["fps"])
    key, reason = ("px_per_s_lag2", "null_reason_lag2") if lag2 else ("px_per_s", "null_reason")
    samples = [SpeedSample(t_s=i["t_s"], px_per_s=i[key], box_width_px=i["box_width_px"],
                           null_reason=i[reason]) for i in record["instants"]]
    speed = hand_speed_estimate(clip, samples, mask_source="100doh",
                                flow_method=FarnebackFlow().flow_method, hand_breadth_mm=breadth)
    # The store vocabulary has no name for a detector's contact state. It is carried as
    # "human" nowhere: the second source's duty record is built with the probe's source name
    # only to satisfy the schema, and is never written.
    duty = duty_cycle_estimate(clip, [i[source] for i in record["instants"]],
                               label_source="probe")
    return speed, duty, score_speed_path(duty, speed)


def _median(values: Sequence[float]) -> float | None:
    return round(float(np.median(np.asarray(values))), 3) if values else None


def _level(records: Sequence[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
    hal = [s.hal for _, _, s in (_clip(r, **kwargs) for r in records) if s.hal is not None]
    interval = controls.median_interval(hal)
    return {"n_clips_scored": len(hal), "median_hal": _median(hal),
            "median_hal_ci95": None if interval is None else [round(v, 3) for v in interval]}


def _c3(records: Sequence[dict[str, Any]], segments: dict[str, list[tuple[int, int, bool]]]
        ) -> dict[str, Any]:
    hal_d: list[float] = []
    speed_d: list[float] = []
    duty_d: list[float] = []
    ego_d: list[float] = []
    annotated = 0
    for record in records:
        spans = segments.get(record["video_id"])
        if not spans:
            continue
        annotated += 1
        sets: dict[bool, list[dict[str, Any]]] = {True: [], False: []}
        for instant in record["instants"]:
            kinds = {rep for start, stop, rep in spans if start <= instant["frame"] <= stop}
            if len(kinds) == 1:
                sets[kinds.pop()].append(instant)
        stats: dict[bool, tuple[float, float, float]] = {}
        egos: dict[bool, float] = {}
        for kind, instants in sets.items():
            measured = [i for i in instants if i["px_per_s"] is not None]
            if len(measured) < controls.C3_MIN_INSTANTS:
                break
            got = controls.set_hal(
                [i["px_per_s"] for i in measured],
                [i["box_width_px"] for i in instants if i["box_width_px"] is not None],
                [i["probe"] for i in instants if i["probe"] is not None],
                hand_breadth_mm=HAND_BREADTH_MM)
            if got is None:
                break
            stats[kind] = got
            ego = [i["ego_px_per_s"] for i in measured if i["ego_px_per_s"] is not None]
            egos[kind] = float(np.median(np.asarray(ego))) if ego else float("nan")
        if len(stats) < 2:
            continue
        speed_d.append(stats[True][0] - stats[False][0])
        duty_d.append(stats[True][1] - stats[False][1])
        hal_d.append(stats[True][2] - stats[False][2])
        ego_d.append(egos[True] - egos[False])
    out = controls.discrimination_reading(hal_d, speed_d)
    out["n_videos_with_annotations"] = annotated
    if hal_d:
        out["median_paired_duty_cycle_difference"] = _median(duty_d)
        finite = [e for e in ego_d if not math.isnan(e)]
        out["median_paired_ego_motion_difference_px_s"] = (
            round(float(np.median(np.asarray(finite))), 1) if finite else None)
        out["n_positive_ego_motion"] = sum(1 for e in finite if e > 0.0)
    return out


def cmd_summarise(work: Path) -> int:
    draw = json.loads(DRAW.read_text())
    order = [e["video_id"] for e in draw["order"]]
    records = [json.loads(p.read_text()) for v in order
               if (p := work / f"control_{v}.json").exists()]
    missing = [v for v in order if (work / f"missing_{v}.json").exists()]
    if len(records) + len(missing) < len(order):
        print(f"REFUSING: {len(order) - len(records) - len(missing)} of {len(order)} videos "
              "have neither a record nor a stated absence; `run` has not finished.",
              file=sys.stderr)
        return 2
    segments, hashes, matched = _annotations(work)

    built = [_clip(r) for r in records]
    statuses: dict[str, int] = {}
    hal_statuses: dict[str, int] = {}
    for speed, _, score in built:
        statuses[speed.status] = statuses.get(speed.status, 0) + 1
        hal_statuses[score.status] = hal_statuses.get(score.status, 0) + 1
    scored = [s for _, _, s in built if s.hal is not None]
    c1 = _level(records)
    duty_ok = [d.duty_cycle for _, d, _ in built if d.status == "ok" and d.duty_cycle is not None]
    speeds_ok = [s.rms_speed_mm_s for s, _, _ in built if s.rms_speed_mm_s is not None]

    n_instants = sum(s.n_samples for s, _, _ in built)
    boxed = sum(s.n_with_box for s, _, _ in built)
    nulls = sum(s.n_flow_null for s, _, _ in built)
    coverage = boxed / n_instants if n_instants else 0.0
    null_share = nulls / boxed if boxed else None
    operable = bool(coverage >= COVERAGE_FLOOR and null_share is not None
                    and null_share <= FLOW_NULL_CEILING)

    probe_duty = [d for _, d, _ in built]
    contact_duty = [_clip(r, source="contact")[1] for r in records]
    try:
        agree = agreement(probe_duty, contact_duty, threshold=H1A_LABEL_SOURCE_MAD)
        by_id = {d.clip_id: d.duty_cycle for d in contact_duty if d.status == "ok"}
        diffs = [abs(d.duty_cycle - by_id[d.clip_id]) for d in probe_duty
                 if d.status == "ok" and d.duty_cycle is not None
                 and by_id.get(d.clip_id) is not None]
        interval = controls.mean_interval(diffs)
        c4: dict[str, Any] = {
            "n_pairs": agree.n_pairs,
            "mean_absolute_difference": round(agree.mean_absolute_difference, 3),
            "mean_absolute_difference_ci95":
                None if interval is None else [round(v, 3) for v in interval],
            "threshold": H1A_LABEL_SOURCE_MAD,
            "reading": "agree" if agree.holds else "disagree",
            "median_duty_cycle_contact_state": _median(
                [v for v in by_id.values() if v is not None]),
        }
    except ValueError as error:
        c4 = {"n_pairs": 0, "reading": "UNTESTED", "note": str(error)}
    c4["what_this_is_not"] = (
        "H1a. The second source is a hand-object detector's contact state, not the registered "
        "judge, and contact is not manipulation. This is H1a's statistic on two free sources.")

    median_hal = c1["median_hal"]
    summary = {
        "what_this_is": (
            "Post hoc and unregistered (docs/DECISIONS.md D092, D093). The control side of the "
            "registered frequency control, measured alone on public kitchen video. It is not a "
            "verdict on NC-f, which needs the factory side, and it is not an occupational "
            "exposure: a HAL here is a reading of the instrument on a control corpus."),
        "claims_changed": [],
        "licence": "EPIC-KITCHENS-100 is released for non-commercial research; nothing from it "
                   "is redistributed here and every figure is pooled over participants.",
        "sample": {
            "corpus": CORPUS, "draw_seed": draw["seed"],
            "draw_source_sha256": draw["source_sha256"],
            "draw_order_sha256": hashlib.sha256("\n".join(order).encode()).hexdigest(),
            "n_drawn": len(order), "n_measured": len(records), "n_missing": len(missing),
            "n_matching_d091_fetch_hash": sum(
                1 for r in records if r["fetch"]["matches_d091_fetch"]),
            "content_sha256": hashlib.sha256("\n".join(
                f"{r['fetch']['video_sha256']} {r['fetch']['detections_sha256']}"
                for r in records).encode()).hexdigest(),
            "annotations_commit": mei.ANNOTATIONS_COMMIT, "annotations_sha256": hashes,
        },
        "pipeline": {
            "analysis_hz": ANALYSIS_HZ, "pair": "(t, t + 1/extraction rate)",
            "decode": "960x540, ffmpeg at the dataset's constant extraction rate",
            "flow_method": FarnebackFlow().flow_method, "mask_source": "100doh",
            "boxes": "the dataset's hosted hand-object detections, score at least 0.5",
            "ego_motion": "mask_complement_median", "hand_breadth_mm": HAND_BREADTH_MM,
            "mapping": controls.PRIMARY_MAPPING, "label_source": "probe",
            "labeller": "results/probe_manipulation.joblib over frozen facebook/dinov2-small",
            "probe_sha256": mei._sha256(PROBE),
            "deviation": "no hand-count head, so no label is nulled by a head conflict",
        },
        "side": {
            "corpus": CORPUS, "registered": False,
            "why_not_registered": "the registration names no EPIC sample; the owner rules",
            "mapping": controls.PRIMARY_MAPPING, "label_source": "probe",
            "n_clips": len(scored), "median_hal": median_hal,
            "median_duty_cycle": _median(duty_ok),
        },
        "c1_level": {
            **c1,
            "clips_by_speed_status": dict(sorted(statuses.items())),
            "clips_by_hal_status": dict(sorted(hal_statuses.items())),
            "n_out_of_fitted_range": sum(1 for s in scored if s.out_of_range),
            "median_rms_speed_mm_s": None if not speeds_ok else round(
                float(np.median(np.asarray(speeds_ok))), 1),
            "median_duty_cycle": _median(duty_ok),
            "joint_with_h3": None if median_hal is None else controls.joint_reading(median_hal),
            "sensitivity_not_a_reading": {
                "pair_two_frames": _level(records, lag2=True),
                **{f"hand_breadth_{b}_mm": _level(records, breadth=b)
                   for b in SENSITIVITY_BREADTHS_MM},
            },
        },
        "c2_h2c_bounds": {
            "n_instants": n_instants, "coverage": round(coverage, 3),
            "coverage_floor": COVERAGE_FLOOR,
            "flow_nulls_over_boxed": None if null_share is None else round(null_share, 4),
            "flow_null_ceiling": FLOW_NULL_CEILING,
            "reading": "operable" if operable else "not operable",
        },
        "c3_discrimination": {
            **_c3(records, segments),
            "repetitive_verb_classes_matched": matched,
            "repetitive_verb_names_with_no_class": sorted(
                controls.REPETITIVE_VERBS - set(matched)),
        },
        "c4_label_sources": c4,
        "effort": {
            "cpu_s_python": round(sum(r["cpu_s_python"] for r in records), 1),
            "cpu_s_ffmpeg": round(sum(r["cpu_s_ffmpeg"] for r in records), 1),
            "bytes_fetched_here": sum(
                r["fetch"]["video_bytes"] + r["fetch"]["detections_bytes"]
                for r in records if r["fetch"]["fetched_here"]),
            "bytes_reused_from_d091": sum(
                r["fetch"]["video_bytes"] + r["fetch"]["detections_bytes"]
                for r in records if not r["fetch"]["fetched_here"]),
            "gpu_s": 0, "usd": 0, "labels_bought": 0,
            "note": "observed; CPU-seconds are per-process user plus system, and the labeller's "
                    "forward passes are inside the python figure",
        },
    }
    atomic_write_text(OUT, json.dumps(summary, indent=1) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("run", "summarise"))
    parser.add_argument("--work", default=str(WORK))
    parser.add_argument("--shard", default="0/1", help="k/n: every n-th video from k")
    args = parser.parse_args(argv)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    if args.command == "run":
        shard, of = (int(v) for v in args.shard.split("/"))
        return cmd_run(work, shard, of)
    return cmd_summarise(work)


if __name__ == "__main__":
    raise SystemExit(main())
