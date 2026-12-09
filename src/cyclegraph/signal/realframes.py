"""Statistics for checking the flow instrument against real egocentric frames.

`docs/DECISIONS.md` D090 is the protocol this module implements. Everything here is pure:
no network, no video, no optical flow. `scripts/measure_epic_instrument.py` does the fetching
and decoding and calls in.

Scope, repeated here because it is the thing most easily lost: this is an instrument check on
a convenience sample of kitchen video. It computes pixel displacements and flow ratios. It
computes no HAL, no duty cycle and no speed in mm/s, it is not the registered frequency
control, and nothing it returns is a statement about factory work or exposure.

Nothing here returns a number for one video or one participant. Per-video values go in and
pooled values, plus an unlabelled minimum and maximum, come out.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Any, Final, Sequence

import numpy as np
import numpy.typing as npt

FRAME_WIDTH: Final[int] = 960
FRAME_HEIGHT: Final[int] = 540
MIN_HAND_SCORE: Final[float] = 0.5
"""The threshold the dataset's maintainers recommend. The hosted files were extracted at 0.1."""

CORPUS_FRAME_INTERVAL_S: Final[float] = 1.0 / 30.0

#: The synthetic grid points either side of the collapse at 960x540
#: (`results/flow_gain_seeds.json`), and the same as fractions of the synthetic box width.
THRESHOLDS_PX: Final[tuple[float, ...]] = (22.8, 34.2, 45.5)
THRESHOLDS_BOX_FRACTION: Final[tuple[float, ...]] = (0.236, 0.354)

BIN_EDGES_PX: Final[tuple[float, ...]] = (5.7, 22.8, 34.2, 45.5)
BIN_NAMES: Final[tuple[str, ...]] = ("under_5.7", "5.7_to_22.8", "22.8_to_34.2",
                                     "34.2_to_45.5", "45.5_and_over")
PLATEAU_BIN: Final[str] = "5.7_to_22.8"
TOP_BIN: Final[str] = "45.5_and_over"
MIN_BIN_PAIRS: Final[int] = 30
MIN_BIN_VIDEOS: Final[int] = 3

LAGS: Final[tuple[int, ...]] = (1, 2, 4, 8)
WINDOW: Final[int] = 8
N_SYSTEMATIC: Final[int] = 200
N_LARGEST: Final[int] = 100
MIN_GAP_FRAMES: Final[int] = 9
MAX_WIDTH_FACTOR: Final[float] = 1.5

BOOTSTRAP_B: Final[int] = 10_000
BOOTSTRAP_SEED: Final[int] = 777
DRAW_SEED: Final[int] = 20261202
N_VIDEOS: Final[int] = 8
EXCLUDED_VIDEOS: Final[frozenset[str]] = frozenset({"P01_109", "P27_103"})
"""Videos whose hosted detections the maintainers say are wrong."""

SIDES: Final[tuple[int, ...]] = (0, 1)  # the detector's LEFT and RIGHT


# --------------------------------------------------------------------------------------------
# The hosted detection files: a pickled list of protobuf messages. Decoded here from the wire
# format so that reading a public file needs no extra dependency and no generated code.
# --------------------------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class DetectedHand:
    """One hand box in normalised image coordinates, as the file stores it."""

    left: float
    top: float
    right: float
    bottom: float
    score: float
    side: int
    state: int = 0
    """The detector's contact state: 0 none, 1 self, 2 another person, 3 portable object,
    4 stationary object. Zero is the wire default and is absent from the message."""


@dataclass(frozen=True, slots=True)
class FrameDetections:
    frame_number: int  # 1-based, as in the file
    hands: tuple[DetectedHand, ...]


def _varint(buf: bytes, pos: int) -> tuple[int, int]:
    value = 0
    shift = 0
    while True:
        if pos >= len(buf):
            raise ValueError("truncated varint")
        byte = buf[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, pos
        shift += 7
        if shift > 63:
            raise ValueError("varint longer than 64 bits")


def _fields(buf: bytes) -> list[tuple[int, int, Any]]:
    """(field number, wire type, value) for each field of one message."""
    out: list[tuple[int, int, Any]] = []
    pos = 0
    while pos < len(buf):
        key, pos = _varint(buf, pos)
        number, wire = key >> 3, key & 7
        if wire == 0:
            value, pos = _varint(buf, pos)
            out.append((number, wire, value))
        elif wire == 1:
            if pos + 8 > len(buf):
                raise ValueError("truncated 64-bit field")
            out.append((number, wire, buf[pos:pos + 8]))
            pos += 8
        elif wire == 2:
            length, pos = _varint(buf, pos)
            if pos + length > len(buf):
                raise ValueError("truncated length-delimited field")
            out.append((number, wire, buf[pos:pos + length]))
            pos += length
        elif wire == 5:
            if pos + 4 > len(buf):
                raise ValueError("truncated 32-bit field")
            out.append((number, wire, struct.unpack("<f", buf[pos:pos + 4])[0]))
            pos += 4
        else:
            raise ValueError(f"wire type {wire} is not used by the detection schema")
    return out


def _hand(buf: bytes) -> DetectedHand:
    box = [0.0, 0.0, 0.0, 0.0]
    score = 0.0
    side = 0
    state = 0
    for number, wire, value in _fields(buf):
        if number == 1 and wire == 2:
            for n, w, v in _fields(value):
                if 1 <= n <= 4 and w == 5:
                    box[n - 1] = float(v)
        elif number == 2 and wire == 5:
            score = float(value)
        elif number == 3 and wire == 0:
            state = int(value)
        elif number == 5 and wire == 0:
            side = int(value)
    return DetectedHand(box[0], box[1], box[2], box[3], score, side, state)


def decode_detections(message: bytes) -> FrameDetections:
    """One frame's `Detections` message. Objects are skipped; only hands are used."""
    frame_number = 0
    hands: list[DetectedHand] = []
    for number, wire, value in _fields(message):
        if number == 2 and wire == 0:
            frame_number = int(value)
        elif number == 3 and wire == 2:
            hands.append(_hand(value))
    return FrameDetections(frame_number, tuple(hands))


@dataclass(frozen=True, slots=True)
class HandTracks:
    """Per frame and side, the reference box in decode pixels. Row 0 is the detector's LEFT.

    `present` is false where no hand of that side reached the score threshold. `all_boxes`
    keeps every detection of any score, as (left, top, right, bottom) in pixels, for the
    mirrored-box control, which must avoid anything the detector thought might be a hand.
    """

    cx: npt.NDArray[np.float64]
    cy: npt.NDArray[np.float64]
    width: npt.NDArray[np.float64]
    height: npt.NDArray[np.float64]
    present: npt.NDArray[np.bool_]
    all_boxes: tuple[tuple[tuple[float, float, float, float], ...], ...]

    @property
    def n_frames(self) -> int:
        return int(self.present.shape[1])


def hand_tracks(frames: Sequence[FrameDetections], *, min_score: float = MIN_HAND_SCORE,
                frame_width: int = FRAME_WIDTH, frame_height: int = FRAME_HEIGHT) -> HandTracks:
    """Per frame and side, the highest-scoring hand at or above `min_score`.

    Frames are placed by their own `frame_number`, not by list position, and a frame number
    that is missing, repeated or out of range raises: a silent off-by-one would pair every box
    with the wrong image.
    """
    n = len(frames)
    cx = np.full((2, n), np.nan)
    cy = np.full((2, n), np.nan)
    width = np.full((2, n), np.nan)
    height = np.full((2, n), np.nan)
    present = np.zeros((2, n), dtype=np.bool_)
    best = np.full((2, n), -1.0)
    boxes: list[tuple[tuple[float, float, float, float], ...]] = [() for _ in range(n)]
    seen = np.zeros(n, dtype=np.bool_)
    for frame in frames:
        i = frame.frame_number - 1
        if not 0 <= i < n or seen[i]:
            raise ValueError(f"frame number {frame.frame_number} is missing, repeated or out of range")
        seen[i] = True
        every: list[tuple[float, float, float, float]] = []
        for hand in frame.hands:
            left, right = hand.left * frame_width, hand.right * frame_width
            top, bottom = hand.top * frame_height, hand.bottom * frame_height
            every.append((left, top, right, bottom))
            if hand.side not in SIDES or hand.score < min_score or hand.score <= best[hand.side, i]:
                continue
            if right <= left or bottom <= top:
                continue
            best[hand.side, i] = hand.score
            cx[hand.side, i] = (left + right) / 2.0
            cy[hand.side, i] = (top + bottom) / 2.0
            width[hand.side, i] = right - left
            height[hand.side, i] = bottom - top
            present[hand.side, i] = True
        boxes[i] = tuple(every)
    return HandTracks(cx, cy, width, height, present, tuple(boxes))


# --------------------------------------------------------------------------------------------
# The draw.
# --------------------------------------------------------------------------------------------

def eligible_videos(rows: Sequence[dict[str, str]], *, min_s: float = 60.0, max_s: float = 200.0,
                    resolution: str = "1920x1080") -> dict[str, list[str]]:
    """Participant -> sorted eligible video ids, from rows of the public video-information table."""
    out: dict[str, list[str]] = {}
    for row in rows:
        video = row["video_id"]
        if video in EXCLUDED_VIDEOS or row["resolution"] != resolution:
            continue
        if not min_s <= float(row["duration"]) <= max_s:
            continue
        out.setdefault(video.split("_")[0], []).append(video)
    return {p: sorted(v) for p, v in sorted(out.items())}


def draw_order(eligible: dict[str, list[str]], *, seed: int = DRAW_SEED) -> list[str]:
    """One video per participant, in the order they are to be tried.

    Participants are sorted and permuted; then, walking the permutation, one video is drawn
    for each with the same generator. The first `N_VIDEOS` are the sample and the rest are the
    replacements, in order. Drawing for everyone up front makes the replacement for a failed
    fetch independent of which fetch failed.
    """
    rng = np.random.default_rng(seed)
    participants = sorted(eligible)
    order = [participants[int(i)] for i in rng.permutation(len(participants))]
    return [eligible[p][int(rng.integers(len(eligible[p])))] for p in order]


# --------------------------------------------------------------------------------------------
# M1: the displacement distribution.
# --------------------------------------------------------------------------------------------

def centre_displacement(tracks: HandTracks, lag: int) -> tuple[npt.NDArray[np.float64],
                                                                npt.NDArray[np.float64]]:
    """(displacement px, box width px at t) for every frame and side present at t and t+lag."""
    if lag < 1:
        raise ValueError("lag is at least one frame")
    both = tracks.present[:, :-lag] & tracks.present[:, lag:]
    dx = tracks.cx[:, lag:] - tracks.cx[:, :-lag]
    dy = tracks.cy[:, lag:] - tracks.cy[:, :-lag]
    return np.hypot(dx, dy)[both], tracks.width[:, :-lag][both]


def per_corpus_interval(displacement_px: npt.NDArray[np.float64], *, lag: int,
                        fps: float) -> npt.NDArray[np.float64]:
    """Rescale a displacement over `lag` frames at `fps` to one thirtieth of a second, linearly."""
    if fps <= 0:
        raise ValueError("fps is positive")
    return displacement_px * (CORPUS_FRAME_INTERVAL_S * fps / lag)


def jitter_sigma(d1: npt.NDArray[np.float64], d2: npt.NDArray[np.float64]) -> float | None:
    """Per-axis-pair detector jitter by moments: 2 sigma^2 = (4 E[d1^2] - E[d2^2]) / 3.

    With constant velocity over two frames and independent centre noise of variance sigma^2
    per frame, E[d1^2] = v^2 + 2 sigma^2 and E[d2^2] = 4 v^2 + 2 sigma^2. Returns sigma, the
    root of the summed two-axis variance; None where the estimate is negative, which happens
    when motion is not constant over two frames and says the model does not hold there.
    """
    if d1.size == 0 or d2.size == 0:
        return None
    two_sigma_sq = (4.0 * float(np.mean(d1 ** 2)) - float(np.mean(d2 ** 2))) / 3.0
    if two_sigma_sq < 0:
        return None
    return float(np.sqrt(two_sigma_sq / 2.0))


def cluster_share_interval(hits: Sequence[int], totals: Sequence[int], *, B: int = BOOTSTRAP_B,
                           seed: int = BOOTSTRAP_SEED) -> dict[str, float | int]:
    """Pooled share with a percentile interval that resamples videos, not pairs."""
    h = np.asarray(hits, dtype=np.float64)
    n = np.asarray(totals, dtype=np.float64)
    if h.shape != n.shape or h.size == 0 or n.sum() <= 0:
        raise ValueError("one hit count and one positive total per video")
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, h.size, size=(B, h.size))
    shares = h[idx].sum(axis=1) / np.maximum(n[idx].sum(axis=1), 1.0)
    low, high = np.percentile(shares, [2.5, 97.5])
    return {"share": round(float(h.sum() / n.sum()), 5), "ci95_low": round(float(low), 5),
            "ci95_high": round(float(high), 5), "n_pairs": int(n.sum()), "n_videos": int(h.size)}


def frequency_reading(share: float) -> str:
    """The reading fixed in D090 for the share of pairs at or above 22.8 px."""
    if share >= 0.05:
        return "common"
    if share >= 0.01:
        return "occasional"
    return "rare"


# --------------------------------------------------------------------------------------------
# M2: which pairs to run flow on, and how the ratios are read.
# --------------------------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Start:
    frame: int  # 0-based index of t
    side: int
    stratum: str  # "systematic" or "largest"


def window_starts(tracks: HandTracks) -> list[tuple[int, int, float]]:
    """(t, side, lag-2 displacement) wherever the side is present at t..t+WINDOW and its box
    width does not change by more than `MAX_WIDTH_FACTOR` across the window. Ordered by time."""
    out: list[tuple[int, int, float]] = []
    n = tracks.n_frames
    for side in SIDES:
        present = tracks.present[side].astype(np.int64)
        run = np.concatenate([[0], np.cumsum(present)])
        for t in range(0, n - WINDOW):
            if run[t + WINDOW + 1] - run[t] != WINDOW + 1:
                continue
            widths = tracks.width[side, t:t + WINDOW + 1]
            if float(widths.max()) > MAX_WIDTH_FACTOR * float(widths.min()):
                continue
            d2 = float(np.hypot(tracks.cx[side, t + 2] - tracks.cx[side, t],
                                tracks.cy[side, t + 2] - tracks.cy[side, t]))
            out.append((t, side, d2))
    out.sort(key=lambda r: (r[0], r[1]))
    return out


def choose_starts(candidates: Sequence[tuple[int, int, float]], *, n_systematic: int = N_SYSTEMATIC,
                  n_largest: int = N_LARGEST, min_gap: int = MIN_GAP_FRAMES) -> list[Start]:
    """The two strata of D090. A start chosen by both is kept once, as systematic."""
    chosen: dict[tuple[int, int], Start] = {}
    if candidates and n_systematic > 0:
        k = min(n_systematic, len(candidates))
        for i in np.linspace(0, len(candidates) - 1, k).round().astype(int):
            t, side, _ = candidates[int(i)]
            chosen.setdefault((t, side), Start(t, side, "systematic"))
    taken: list[int] = []
    for t, side, _ in sorted(candidates, key=lambda r: (-r[2], r[0], r[1])):
        if len(taken) >= n_largest:
            break
        if any(abs(t - other) < min_gap for other in taken):
            continue
        taken.append(t)
        chosen.setdefault((t, side), Start(t, side, "largest"))
    return sorted(chosen.values(), key=lambda s: (s.frame, s.side))


def mirrored_box(box: tuple[float, float, float, float], frame_width: int = FRAME_WIDTH,
                 ) -> tuple[float, float, float, float]:
    left, top, right, bottom = box
    return (frame_width - right, top, frame_width - left, bottom)


def overlaps_any(box: tuple[float, float, float, float],
                 others: Sequence[tuple[float, float, float, float]]) -> bool:
    left, top, right, bottom = box
    return any(other_left < right and left < other_right and other_top < bottom and top < other_bottom
           for other_left, other_top, other_right, other_bottom in others)


def bin_index(reference_px: float) -> int:
    return int(np.searchsorted(np.asarray(BIN_EDGES_PX), reference_px, side="right"))


def binned_ratio(ratio: Sequence[float], bin_by_px: Sequence[float], video: Sequence[int], *,
                 B: int = 2000, seed: int = BOOTSTRAP_SEED) -> dict[str, dict[str, Any]]:
    """Median ratio in each displacement bin, binned by a reference the ratio does not divide by.

    A bin with fewer than `MIN_BIN_PAIRS` pairs or fewer than `MIN_BIN_VIDEOS` videos is
    `UNTESTED` and carries no median. The interval resamples videos and under-covers with so
    few of them; it was not in D090 and is labelled as an addition where it is printed.
    """
    r = np.asarray(ratio, dtype=np.float64)
    ref = np.asarray(bin_by_px, dtype=np.float64)
    vid = np.asarray(video, dtype=np.int64)
    if not (r.shape == ref.shape == vid.shape):
        raise ValueError("one ratio, one reference and one video index per pair")
    keep = np.isfinite(r) & np.isfinite(ref)
    r, ref, vid = r[keep], ref[keep], vid[keep]
    index = np.searchsorted(np.asarray(BIN_EDGES_PX), ref, side="right")
    rng = np.random.default_rng(seed)
    out: dict[str, dict[str, Any]] = {}
    for b, name in enumerate(BIN_NAMES):
        inside = index == b
        videos = np.unique(vid[inside])
        n = int(inside.sum())
        if n < MIN_BIN_PAIRS or videos.size < MIN_BIN_VIDEOS:
            out[name] = {"status": "UNTESTED", "n_pairs": n, "n_videos": int(videos.size)}
            continue
        groups = [r[inside & (vid == v)] for v in videos]
        medians = np.empty(B)
        for k in range(B):
            pick = rng.integers(0, len(groups), size=len(groups))
            medians[k] = np.median(np.concatenate([groups[int(i)] for i in pick]))
        low, high = np.percentile(medians, [2.5, 97.5])
        out[name] = {"status": "MEASURED", "n_pairs": n, "n_videos": int(videos.size),
                     "median_ratio": round(float(np.median(r[inside])), 4),
                     "ci95_low": round(float(low), 4), "ci95_high": round(float(high), 4)}
    return out


def collapse_reading(bins: dict[str, dict[str, Any]]) -> str:
    """D090's reading: the top bin's median against the plateau's."""
    top, plateau = bins.get(TOP_BIN, {}), bins.get(PLATEAU_BIN, {})
    if top.get("status") != "MEASURED" or plateau.get("status") != "MEASURED":
        return "UNTESTED"
    base = float(plateau["median_ratio"])
    if base <= 0:
        return "UNTESTED"
    relative = float(top["median_ratio"]) / base
    if relative < 0.5:
        return "reproduced"
    if relative > 0.8:
        return "not reproduced"
    return "inconclusive"


def spearman(x: Sequence[float], y: Sequence[float]) -> float | None:
    """Rank correlation with average ranks for ties; None under three pairs or with no spread."""
    a = np.asarray(x, dtype=np.float64)
    b = np.asarray(y, dtype=np.float64)
    if a.shape != b.shape:
        raise ValueError("x and y have one value per pair")
    keep = np.isfinite(a) & np.isfinite(b)
    a, b = a[keep], b[keep]
    if a.size < 3:
        return None

    def ranks(v: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
        order = np.argsort(v, kind="mergesort")
        out = np.empty(v.size)
        out[order] = np.arange(v.size, dtype=np.float64)
        _, inverse, counts = np.unique(v, return_inverse=True, return_counts=True)
        sums = np.bincount(inverse, weights=out)
        averaged: npt.NDArray[np.float64] = (sums / counts)[inverse]
        return averaged

    ra, rb = ranks(a), ranks(b)
    if float(ra.std()) == 0.0 or float(rb.std()) == 0.0:
        return None
    return round(float(np.corrcoef(ra, rb)[0, 1]), 4)


def control_reading(hand_rho: float | None, mirror_rho: float | None) -> str:
    """D090: if the mirrored box tracks the reference as well as the hand box does (within
    0.1), the hand-box statistic is following the camera and M2 is uninformative."""
    if hand_rho is None or mirror_rho is None:
        return "UNTESTED"
    return "uninformative" if hand_rho - mirror_rho < 0.1 else "informative"
