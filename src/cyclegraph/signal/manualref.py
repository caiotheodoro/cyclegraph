"""An automatic hand reference and two label sources, read against manual masks.

`docs/DECISIONS.md` D094 is the protocol this module implements. Everything here is pure:
no network, no archive, no model. `scripts/measure_manual_reference.py` does the fetching and
calls in.

The manual reference is EPIC-KITCHENS VISOR: polygons people drew around hands and active
objects on sparse frames of public kitchen video, each hand carrying an annotator's contact
decision. Scope, repeated because it is the thing most easily lost: kitchens, not factories;
contact, not exertion; positions on single frames, not displacement. Nothing this module
returns is a hand speed, a HAL, a verdict on a registered claim or an exposure.

Nothing here returns a number for one video or one participant. Per-cluster counts go in and
pooled values come out.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Callable, Final, Mapping, Sequence

import numpy as np
import numpy.typing as npt

from cyclegraph.signal.realframes import FRAME_HEIGHT, FRAME_WIDTH

DRAW_SEED: Final[int] = 20261204
BOOTSTRAP_B: Final[int] = 10_000
BOOTSTRAP_SEED: Final[int] = 777

SUPPORT_SHARE: Final[float] = 0.1
"""A box is on a hand when at least this share of its area is manual hand mask."""

USABLE_LINE: Final[float] = 0.9
CEILING_LINE: Final[float] = 0.9
INFORMATIVE_LINE: Final[float] = 0.5
SHARE_ERROR_LINE: Final[float] = 0.25
H1A_LINE: Final[float] = 0.05
MIN_SCORED_FRAMES: Final[int] = 20
ALIGNMENT_SHIFTS: Final[tuple[int, ...]] = (-2, -1, 0, 1, 2)

#: Two sources share reading 1, so each interval is two-sided at 1 - 0.05 / 2.
FAMILY_LEVEL: Final[float] = 0.975
LEVEL: Final[float] = 0.95

NOT_IN_CONTACT: Final[str] = "hand-not-in-contact"
NONE_OF_THE_ABOVE: Final[str] = "none-of-the-above"
INCONCLUSIVE: Final[str] = "inconclusive"
HAND_NAMES: Final[frozenset[str]] = frozenset({"left hand", "right hand"})

Mask = npt.NDArray[np.bool_]
Box = tuple[float, float, float, float]  # left, top, right, bottom in decode pixels


# --------------------------------------------------------------------------------------------
# Reading one annotated frame.
# --------------------------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class ManualHand:
    """One hand as a person drew it. `contact` is `object`, `none`, `nota` or `inconclusive`."""

    polygons: tuple[tuple[tuple[float, float], ...], ...]
    contact: str
    contact_id: str | None


def is_hand(annotation: dict[str, Any]) -> bool:
    """A hand, or a glove the annotators recorded as worn on one (the deposit's README)."""
    name = str(annotation.get("name", "")).strip().lower()
    if name in HAND_NAMES:
        return True
    worn = annotation.get("on_which_hand")
    if "glove" in name and worn:
        text = " ".join(str(w) for w in worn) if isinstance(worn, (list, tuple)) else str(worn)
        return "left" in text.lower() or "right" in text.lower()
    return False


def contact_of(value: object) -> tuple[str, str | None]:
    """`in_contact_object` as (kind, object id). An absent field is `inconclusive`."""
    if value is None or value == "":
        return "inconclusive", None
    text = str(value)
    if text == NOT_IN_CONTACT:
        return "none", None
    if text == NONE_OF_THE_ABOVE:
        return "nota", None
    if text == INCONCLUSIVE:
        return "inconclusive", None
    return "object", text


def _polygons(segments: object) -> tuple[tuple[tuple[float, float], ...], ...]:
    out: list[tuple[tuple[float, float], ...]] = []
    if isinstance(segments, list):
        for polygon in segments:
            points = tuple((float(p[0]), float(p[1])) for p in polygon
                           if isinstance(p, (list, tuple)) and len(p) >= 2)
            if len(points) >= 3:
                out.append(points)
    return tuple(out)


def manual_hands(annotations: Sequence[dict[str, Any]]) -> list[ManualHand]:
    hands: list[ManualHand] = []
    for annotation in annotations:
        if not is_hand(annotation):
            continue
        polygons = _polygons(annotation.get("segments"))
        if not polygons:
            continue
        kind, object_id = contact_of(annotation.get("in_contact_object"))
        hands.append(ManualHand(polygons, kind, object_id))
    return hands


def contacted_polygons(annotations: Sequence[dict[str, Any]], hands: Sequence[ManualHand]
                       ) -> tuple[tuple[tuple[float, float], ...], ...]:
    """Polygons of every object some hand is recorded as touching."""
    wanted = {h.contact_id for h in hands if h.contact_id is not None}
    out: list[tuple[tuple[float, float], ...]] = []
    for annotation in annotations:
        if str(annotation.get("id")) in wanted and not is_hand(annotation):
            out.extend(_polygons(annotation.get("segments")))
    return tuple(out)


def manual_label(contacts: Sequence[str], *, nota_positive: bool = False,
                 no_hand_negative: bool = False) -> bool | None:
    """D094 V3: the frame's manual contact label, or None when the frame is unscored."""
    if not contacts:
        return False if no_hand_negative else None
    if "object" in contacts or (nota_positive and "nota" in contacts):
        return True
    if "none" in contacts:
        return False
    return None


def rasterise(polygons: Sequence[Sequence[tuple[float, float]]], *, source_width: int = 1920,
              source_height: int = 1080) -> Mask:
    """Filled polygons at the decode size. Even-odd holes are not modelled; the union is."""
    import cv2

    canvas = np.zeros((FRAME_HEIGHT, FRAME_WIDTH), dtype=np.uint8)
    sx, sy = FRAME_WIDTH / source_width, FRAME_HEIGHT / source_height
    for polygon in polygons:
        points = np.asarray([[x * sx, y * sy] for x, y in polygon], dtype=np.float64)
        cv2.fillPoly(canvas, [np.round(points).astype(np.int32)], 1)
    return canvas.astype(np.bool_)


def box_share(mask: Mask, box: Box) -> float | None:
    """Share of the box's pixels that are mask. None for a box with no pixel in frame."""
    left, top = max(int(math.floor(box[0])), 0), max(int(math.floor(box[1])), 0)
    right, bottom = min(int(math.ceil(box[2])), mask.shape[1]), min(int(math.ceil(box[3])),
                                                                  mask.shape[0])
    if right <= left or bottom <= top:
        return None
    window = mask[top:bottom, left:right]
    return float(window.mean())


def supported(share: float | None) -> bool:
    return share is not None and share >= SUPPORT_SHARE


def largest(boxes: Sequence[Box]) -> int | None:
    """Index of the box the speed path measures: the largest by area, first on a tie."""
    if not boxes:
        return None
    areas = [(b[2] - b[0]) * (b[3] - b[1]) for b in boxes]
    return int(np.argmax(np.asarray(areas)))


# --------------------------------------------------------------------------------------------
# Agreement.
# --------------------------------------------------------------------------------------------

def balanced_accuracy(tp: float, fn: float, tn: float, fp: float) -> float | None:
    """Mean of the two recalls. None when either class is empty: there is nothing to average."""
    if tp + fn <= 0 or tn + fp <= 0:
        return None
    return 0.5 * (tp / (tp + fn) + tn / (tn + fp))


def kappa(tp: float, fn: float, tn: float, fp: float) -> float | None:
    n = tp + fn + tn + fp
    if n <= 0:
        return None
    observed = (tp + tn) / n
    expected = ((tp + fn) * (tp + fp) + (tn + fp) * (tn + fn)) / (n * n)
    if expected >= 1.0:
        return None
    return (observed - expected) / (1.0 - expected)


def confusion(source: Sequence[bool], manual: Sequence[bool]) -> tuple[int, int, int, int]:
    """(tp, fn, tn, fp) with the manual label as truth."""
    if len(source) != len(manual):
        raise ValueError("one source label for each manual label")
    tp = sum(1 for s, m in zip(source, manual) if s and m)
    fn = sum(1 for s, m in zip(source, manual) if not s and m)
    tn = sum(1 for s, m in zip(source, manual) if not s and not m)
    fp = sum(1 for s, m in zip(source, manual) if s and not m)
    return tp, fn, tn, fp


def share_difference(source: Sequence[bool], manual: Sequence[bool]) -> float | None:
    """Source positive share minus manual positive share, for a video with enough frames."""
    if len(source) != len(manual):
        raise ValueError("one source label for each manual label")
    if len(manual) < MIN_SCORED_FRAMES:
        return None
    return (sum(source) - sum(manual)) / len(manual)


# --------------------------------------------------------------------------------------------
# Intervals: participants are the unit. Counts go in by cluster.
# --------------------------------------------------------------------------------------------

def _multiplicities(n_clusters: int, B: int, seed: int) -> npt.NDArray[np.float64]:
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, n_clusters, size=(B, n_clusters))
    out = np.zeros((B, n_clusters), dtype=np.float64)
    rows = np.repeat(np.arange(B), n_clusters)
    np.add.at(out, (rows, draws.ravel()), 1.0)
    return out


def _percentiles(values: npt.NDArray[np.float64], level: float) -> tuple[float, float] | None:
    values = values[np.isfinite(values)]
    if values.size == 0:
        return None
    tail = 100.0 * (1.0 - level) / 2.0
    lo, hi = np.percentile(values, [tail, 100.0 - tail])
    return float(lo), float(hi)


def cluster_interval(counts: Sequence[Sequence[float]],
                     statistic: Callable[[npt.NDArray[np.float64]], npt.NDArray[np.float64]], *,
                     level: float = LEVEL, B: int = BOOTSTRAP_B, seed: int = BOOTSTRAP_SEED
                     ) -> tuple[float, float] | None:
    """Percentile interval of `statistic` over resampled clusters.

    `counts` is one row of additive counts for each cluster. `statistic` maps an array of
    summed count rows, shape (B, K), to B values; a resample where it is undefined returns
    NaN and is left out. None under two clusters: one cluster has no spread to resample.
    """
    array = np.asarray(counts, dtype=np.float64)
    if array.ndim != 2 or array.shape[0] < 2:
        return None
    sums = _multiplicities(array.shape[0], B, seed) @ array
    with np.errstate(divide="ignore", invalid="ignore"):
        return _percentiles(statistic(sums), level)


def ratio(sums: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    """Column 0 over column 1."""
    return np.where(sums[:, 1] > 0, sums[:, 0] / np.where(sums[:, 1] > 0, sums[:, 1], 1.0), np.nan)


def balanced_accuracy_rows(sums: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    """Columns tp, fn, tn, fp."""
    pos, neg = sums[:, 0] + sums[:, 1], sums[:, 2] + sums[:, 3]
    ok = (pos > 0) & (neg > 0)
    return np.where(ok, 0.5 * (sums[:, 0] / np.where(pos > 0, pos, 1.0)
                               + sums[:, 2] / np.where(neg > 0, neg, 1.0)), np.nan)


def kappa_rows(sums: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    tp, fn, tn, fp = sums[:, 0], sums[:, 1], sums[:, 2], sums[:, 3]
    n = tp + fn + tn + fp
    safe = np.where(n > 0, n, 1.0)
    observed = (tp + tn) / safe
    expected = ((tp + fn) * (tp + fp) + (tn + fp) * (tn + fn)) / (safe * safe)
    ok = (n > 0) & (expected < 1.0)
    return np.where(ok, (observed - expected) / np.where(ok, 1.0 - expected, 1.0), np.nan)


def pooled_median(values_by_cluster: Sequence[Sequence[float]]) -> float | None:
    pooled = [v for cluster in values_by_cluster for v in cluster]
    return float(np.median(np.asarray(pooled))) if pooled else None


def pooled_median_interval(values_by_cluster: Sequence[Sequence[float]], *, level: float = LEVEL,
                           B: int = BOOTSTRAP_B, seed: int = BOOTSTRAP_SEED
                           ) -> tuple[float, float] | None:
    """Percentile interval of the median over all values, resampling whole clusters.

    A cluster drawn twice counts twice. The median is the lower weighted median, the value at
    which the cumulative weight first reaches half, so no resample needs sorting again.
    """
    clusters = [c for c in values_by_cluster if len(c) > 0]
    if len(clusters) < 2:
        return None
    values = np.concatenate([np.asarray(c, dtype=np.float64) for c in clusters])
    owner = np.concatenate([np.full(len(c), i) for i, c in enumerate(clusters)])
    order = np.argsort(values, kind="stable")
    values, owner = values[order], owner[order]
    weights = _multiplicities(len(clusters), B, seed)
    medians = np.empty(B, dtype=np.float64)
    for b in range(B):
        cumulative = np.cumsum(weights[b][owner])
        medians[b] = values[int(np.searchsorted(cumulative, cumulative[-1] / 2.0))]
    return _percentiles(medians, level)


# --------------------------------------------------------------------------------------------
# The words. Each is D094's rule and nothing else.
# --------------------------------------------------------------------------------------------

def three_way(interval: tuple[float, float] | None, line: float, *, clears: str, fails: str,
              clear_is_high: bool = True) -> str:
    """`clears` when the whole interval is on the clearing side of the line (the line itself
    clears), `fails` when the whole interval is on the other side, `straddles` otherwise."""
    if interval is None:
        return "UNTESTED"
    lo, hi = interval
    if clear_is_high:
        if lo >= line:
            return clears
        if hi < line:
            return fails
    else:
        if hi <= line:
            return clears
        if lo > line:
            return fails
    return "straddles"


def usable_reading(precision: tuple[float, float] | None, recall: tuple[float, float] | None
                   ) -> str:
    """V1: `usable` iff both intervals are at or above the line, `degraded` iff either is
    wholly below it."""
    if precision is None or recall is None:
        return "UNTESTED"
    if precision[0] >= USABLE_LINE and recall[0] >= USABLE_LINE:
        return "usable"
    if precision[1] < USABLE_LINE or recall[1] < USABLE_LINE:
        return "degraded"
    return "straddles"


def informative_reading(interval: tuple[float, float] | None) -> str:
    """V3 reading 1: wholly above one half, or not. A constant labeller is exactly one half."""
    if interval is None:
        return "UNTESTED"
    return "informative" if interval[0] > INFORMATIVE_LINE else "not informative"


def ceiling(share: float | None) -> float | None:
    """V2: the gain an exact flow field would give when only `share` of the box is hand."""
    return None if share is None else math.sqrt(min(max(share, 0.0), 1.0))


def alignment_reading(recall_by_shift: dict[int, float | None]) -> str:
    """`aligned` iff the unshifted recall is defined and no shifted recall exceeds it."""
    base = recall_by_shift.get(0)
    if base is None:
        return "UNTESTED"
    others = [v for k, v in recall_by_shift.items() if k != 0 and v is not None]
    return "aligned" if all(base >= v for v in others) else "suspect"


def draw_probe_arm(videos_by_participant: Mapping[str, Sequence[str]], *, seed: int = DRAW_SEED
                   ) -> list[str]:
    """One video per participant: participants sorted, one uniform draw from each sorted list."""
    rng = np.random.default_rng(seed)
    out: list[str] = []
    for participant in sorted(videos_by_participant):
        videos = sorted(videos_by_participant[participant])
        out.append(videos[int(rng.integers(len(videos)))])
    return out


# --------------------------------------------------------------------------------------------
# Power, before the measurement (D094 P5).
# --------------------------------------------------------------------------------------------

@lru_cache(maxsize=None)
def sign_test_critical(n: int, alpha: float) -> int | None:
    """Smallest count of positives out of n whose exact one-sided p is at most alpha."""
    tail, critical = 0, None
    for k in range(n, -1, -1):
        tail += math.comb(n, k)
        if tail > alpha * 2 ** n:
            break
        critical = k
    return critical


def sign_test_power(n: int, alpha: float, p_positive: float) -> float:
    """Probability the sign test passes when each video is positive with `p_positive`."""
    k = sign_test_critical(n, alpha)
    if k is None:
        return 0.0
    return float(sum(math.comb(n, i) * p_positive ** i * (1.0 - p_positive) ** (n - i)
                     for i in range(k, n + 1)))


def smallest_n_for_power(alpha: float, p_positive: float, power: float, *, n_max: int = 400
                         ) -> int | None:
    """Smallest n from which the power stays at or above `power` up to `n_max`.

    The sign test's power is not monotone in n, so the first n that reaches the target is
    not safe to quote; this is the first after which it never falls back.
    """
    last_below = 0
    for n in range(1, n_max + 1):
        if sign_test_power(n, alpha, p_positive) < power:
            last_below = n
    return None if last_below >= n_max else last_below + 1


def _phi(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def threshold_rule_pass_probability(true_gap: float, line: float, se_a: float, se_b: float
                                    ) -> float:
    """P(estimated gap >= line) when the estimate is normal about `true_gap`."""
    se = math.hypot(se_a, se_b)
    if se <= 0.0:
        return 1.0 if true_gap >= line else 0.0
    return _phi((true_gap - line) / se)


def gap_needed(line: float, se_a: float, se_b: float, probability: float) -> float:
    """True gap at which the threshold rule passes with `probability` (normal approximation)."""
    lo, hi = -10.0, 10.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if _phi(mid) < probability:
            lo = mid
        else:
            hi = mid
    return line + 0.5 * (lo + hi) * math.hypot(se_a, se_b)


def negatives_for_half_width(half_width: float, recall: float = 0.5, level: float = LEVEL
                             ) -> int:
    """Manual negatives needed for a binomial recall's interval half-width, with the
    positive class taken as exact and no clustering: a lower bound on what is needed. The
    balanced accuracy's half-width is half the recall's, so the recall's target is doubled."""
    lo, hi = 0.0, 10.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if _phi(mid) < 1.0 - (1.0 - level) / 2.0:
            lo = mid
        else:
            hi = mid
    z = 0.5 * (lo + hi)
    return int(math.ceil(z * z * recall * (1.0 - recall) / (2.0 * half_width) ** 2))


# --------------------------------------------------------------------------------------------
# Pooling. Per-video records in, pooled values out; nothing per video or per participant.
# --------------------------------------------------------------------------------------------

WITHHELD: Final[str] = "withheld: alignment suspect"


def _r(value: float | None) -> float | None:
    return None if value is None else round(float(value), 4)


def _ri(interval: tuple[float, float] | None) -> list[float] | None:
    return None if interval is None else [round(interval[0], 4), round(interval[1], 4)]


def _by_participant(records: Sequence[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        out.setdefault(str(record["participant"]), []).append(record)
    return {k: out[k] for k in sorted(out)}


def _label_block(clusters: dict[str, list[list[tuple[bool, bool]]]], aligned: bool
                 ) -> dict[str, Any]:
    """One source against one manual labelling. `clusters` maps a participant to its videos,
    each a list of (source, manual) over that video's scored frames."""
    confusions: list[tuple[int, int, int, int]] = []
    share_rows: list[tuple[float, float]] = []
    constant_rows: list[tuple[float, float]] = []
    for videos in clusters.values():
        tp = fn = tn = fp = 0
        abs_sum, const_sum, n_videos = 0.0, 0.0, 0
        for pairs in videos:
            source, manual = [p[0] for p in pairs], [p[1] for p in pairs]
            a, b, c, d = confusion(source, manual)
            tp, fn, tn, fp = tp + a, fn + b, tn + c, fp + d
            difference = share_difference(source, manual)
            if difference is not None:
                constant = share_difference([True] * len(manual), manual)
                assert constant is not None
                abs_sum, const_sum, n_videos = (abs_sum + abs(difference),
                                                const_sum + abs(constant), n_videos + 1)
        confusions.append((tp, fn, tn, fp))
        share_rows.append((abs_sum, float(n_videos)))
        constant_rows.append((const_sum, float(n_videos)))
    tp, fn, tn, fp = (sum(c[i] for c in confusions) for i in range(4))
    n = tp + fn + tn + fp
    n_videos = int(sum(r[1] for r in share_rows))
    bal_interval = cluster_interval(confusions, balanced_accuracy_rows, level=FAMILY_LEVEL)
    mad = sum(r[0] for r in share_rows) / n_videos if n_videos else None
    mad_interval = cluster_interval(share_rows, ratio)
    const_mad = sum(r[0] for r in constant_rows) / n_videos if n_videos else None
    const_interval = cluster_interval(constant_rows, ratio)
    return {
        "participants": len(clusters),
        "scored_frames": n,
        "manual_positive_frames": tp + fn,
        "manual_negative_frames": tn + fp,
        "manual_positive_share": _r((tp + fn) / n) if n else None,
        "source_positive_share": _r((tp + fp) / n) if n else None,
        "accuracy": _r((tp + tn) / n) if n else None,
        "accuracy_of_always_positive": _r((tp + fn) / n) if n else None,
        "recall_on_manual_positive": _r(tp / (tp + fn)) if tp + fn else None,
        "recall_on_manual_negative": _r(tn / (tn + fp)) if tn + fp else None,
        "balanced_accuracy": _r(balanced_accuracy(tp, fn, tn, fp)),
        "balanced_accuracy_interval_97_5": _ri(bal_interval),
        "balanced_accuracy_of_any_constant": 0.5,
        "kappa": _r(kappa(tp, fn, tn, fp)),
        "kappa_interval_95": _ri(cluster_interval(confusions, kappa_rows)),
        "reading_1_information": informative_reading(bal_interval) if aligned else WITHHELD,
        "videos_with_enough_frames": n_videos,
        "mean_abs_share_difference": _r(mad),
        "mean_abs_share_difference_interval_95": _ri(mad_interval),
        "reading_2_share_error_vs_0_25": (three_way(
            mad_interval, SHARE_ERROR_LINE, clears="within 0.25",
            fails="wrong by more than 0.25", clear_is_high=False) if aligned else WITHHELD),
        "always_positive_mean_abs_share_difference": _r(const_mad),
        "always_positive_interval_95": _ri(const_interval),
        "reading_3_always_positive_vs_h1a_0_05": (three_way(
            const_interval, H1A_LINE, clears="constant labeller passes H1a's line",
            fails="constant labeller fails H1a's line", clear_is_high=False)
            if aligned else WITHHELD),
    }


def _pairs(records: Sequence[dict[str, Any]], source: str, manual: str
           ) -> dict[str, list[list[tuple[bool, bool]]]]:
    out: dict[str, list[list[tuple[bool, bool]]]] = {}
    for participant, group in _by_participant(records).items():
        videos: list[list[tuple[bool, bool]]] = []
        for record in group:
            pairs = [(bool(row[source]), bool(row[manual])) for row in record["rows"]
                     if row.get(source) is not None and row.get(manual) is not None]
            if pairs:
                videos.append(pairs)
        if videos:
            out[participant] = videos
    return out


def pool(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """D094's V1 to V3 from per-video records. See `scripts/measure_manual_reference.py`
    for the record's fields; `tests/test_manualref.py` builds them by hand."""
    groups = _by_participant(records)

    def sums(*fields: str) -> list[list[float]]:
        return [[float(sum(_get(r, f) for r in group)) for f in fields]
                for group in groups.values()]

    def _get(record: dict[str, Any], field: str) -> float:
        value: Any = record
        for part in field.split("/"):
            value = value[part]
        return float(value)

    def total(field: str) -> float:
        return float(sum(_get(r, field) for r in records))

    recall_by_shift: dict[int, float | None] = {}
    for shift in ALIGNMENT_SHIFTS:
        hands = total(f"shift/{shift}/hands")
        recall_by_shift[shift] = total(f"shift/{shift}/found") / hands if hands else None
    alignment = alignment_reading(recall_by_shift)
    aligned = alignment == "aligned"

    precision = total("boxes_supported") / total("boxes") if total("boxes") else None
    precision_interval = cluster_interval(sums("boxes_supported", "boxes"), ratio)
    recall_interval = cluster_interval(sums("shift/0/found", "shift/0/hands"), ratio)
    with_hand = total("frames_with_hand")

    def shares(field: str) -> list[list[float]]:
        return [[float(v) for r in group for v in r[field]] for group in groups.values()]

    v2: dict[str, Any] = {}
    for field in ("share_hand", "share_hand_object", "share_mirror"):
        median, interval = pooled_median(shares(field)), pooled_median_interval(shares(field))
        v2[field] = {
            "boxes": sum(len(c) for c in shares(field)),
            "median_share": _r(median), "median_share_interval_95": _ri(interval),
            "gain_ceiling": _r(ceiling(median)),
            "gain_ceiling_interval_95": _ri(None if interval is None else
                                            (math.sqrt(interval[0]), math.sqrt(interval[1]))),
        }
    primary = v2["share_hand"]["gain_ceiling_interval_95"]
    v2["reading"] = (three_way(None if primary is None else (primary[0], primary[1]),
                               CEILING_LINE, clears="ceiling at or above 0.9",
                               fails="ceiling below 0.9") if aligned else WITHHELD)

    probe_records = [r for r in records if any(row.get("probe") is not None for row in r["rows"])]
    v3: dict[str, Any] = {
        "detector_contact_census": _label_block(_pairs(records, "detector", "manual"), aligned),
        "probe": _label_block(_pairs(probe_records, "probe", "manual"), aligned),
        "sensitivity_not_readings": {
            "detector_contact_on_probe_arm_videos": _strip(
                _label_block(_pairs(probe_records, "detector", "manual"), aligned)),
            "none_of_the_above_as_contact": {
                "detector_contact_census": _strip(
                    _label_block(_pairs(records, "detector", "manual_nota"), aligned)),
                "probe": _strip(
                    _label_block(_pairs(probe_records, "probe", "manual_nota"), aligned))},
            "no_manual_hand_as_negative": {
                "detector_contact_census": _strip(
                    _label_block(_pairs(records, "detector", "manual_nohand"), aligned)),
                "probe": _strip(
                    _label_block(_pairs(probe_records, "probe", "manual_nohand"), aligned))},
        },
    }
    return {
        "sample": {
            "videos": len(records), "participants": len(groups),
            "probe_arm_videos": len(probe_records),
            "annotated_frames": int(total("frames")),
            "frames_without_mapping": int(total("unmapped")),
            "frames_without_detection_row": int(total("no_detection_row")),
            "frames_used": int(total("frames_used")),
            "manual_hands": int(total("shift/0/hands")),
            "detector_boxes": int(total("boxes")),
        },
        "alignment": {"recall_by_frame_shift": {str(k): _r(v)
                                                for k, v in recall_by_shift.items()},
                      "hands_found_by_frame_shift": {
                          str(k): int(total(f"shift/{k}/found")) for k in ALIGNMENT_SHIFTS},
                      "reading": alignment,
                      "post_hoc_diagnostic_not_the_rule": _shift_diagnostic(records, groups)},
        "v1_detector_as_reference": {
            "precision": _r(precision), "precision_interval_95": _ri(precision_interval),
            "recall": _r(recall_by_shift[0]), "recall_interval_95": _ri(recall_interval),
            "frames_with_manual_hand": int(with_hand),
            "share_of_those_with_no_box": _r(total("frames_with_hand_no_box") / with_hand
                                             if with_hand else None),
            "share_with_no_box_interval_95": _ri(cluster_interval(
                sums("frames_with_hand_no_box", "frames_with_hand"), ratio)),
            "reading": usable_reading(precision_interval, recall_interval)
            if aligned else WITHHELD,
        },
        "v2_hand_share_of_measured_box": v2,
        "v3_label_sources": v3,
    }


def _shift_diagnostic(records: Sequence[dict[str, Any]],
                      groups: dict[str, list[dict[str, Any]]]) -> dict[str, Any] | None:
    """Mean best hand share of a box per manual hand, at each shift, on frames where all five
    rows exist; and the paired interval of the unshifted mean minus each shifted one. Added
    after D094 and gives no word: D094's rule is `alignment_reading` and stays the rule."""
    if not records or any("shift_common" not in r for r in records):
        return None
    hands = sum(r["shift_common"]["hands"] for r in records)
    if not hands:
        return None
    out: dict[str, Any] = {"hands_on_common_frames": int(hands), "mean_best_hand_share": {},
                           "unshifted_minus_shifted_interval_95": {}}
    for shift in ALIGNMENT_SHIFTS:
        out["mean_best_hand_share"][str(shift)] = _r(
            sum(r["shift_common"][str(shift)] for r in records) / hands)
        if shift != 0:
            rows = [[sum(r["shift_common"]["0"] - r["shift_common"][str(shift)] for r in g),
                     float(sum(r["shift_common"]["hands"] for r in g))]
                    for g in groups.values()]
            out["unshifted_minus_shifted_interval_95"][str(shift)] = _ri(
                cluster_interval(rows, ratio))
    return out


def _strip(block: dict[str, Any]) -> dict[str, Any]:
    """A sensitivity is printed and is not a reading: drop the words."""
    return {k: v for k, v in block.items() if not k.startswith("reading_")}
