"""An instrument check on public EPIC-KITCHENS-100 video (`docs/DECISIONS.md` D090, M1 to M3).

Post hoc and unregistered. It asks three things of real egocentric frames, none of them about
exposure:

  M1  how far a detected hand's box centre moves in one thirtieth of a second, in pixels at
      960x540, and how often that reaches the displacements where the synthetic gain collapses
  M2  whether Farneback under-reports the larger real displacements, against two references
  M3  whether the gain sweep's collapse point moves when a real frame replaces the texture

It is not the registered frequency control. No HAL, no duty cycle and no speed in mm/s is
computed. Kitchens are a convenience sample; nothing here is a statement about factory work.

Steps, each resumable and each leaving a file under `--work` (untracked):

  draw       read the public video table, write the draw before anything is fetched
  fetch      videos and hosted detections for the draw, with sha256
  measure    one pass per video: M1 arrays, M2 pair records, three M3 frames
  textures   M3, the gain sweep on the saved frames
  summarise  pool everything into `results/epic_instrument.json`

Only the pooled file is tracked. No frame, crop or per-pair record leaves `--work`.
Network for `draw` and `fetch`; `ffmpeg` on PATH for `measure`. No token, no GPU.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import pickle
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from artifact_io import atomic_output_bytes, atomic_write_text  # noqa: E402

import numpy as np  # noqa: E402
import numpy.typing as npt  # noqa: E402

from cyclegraph.signal import realframes as rf  # noqa: E402
from cyclegraph.signal.flow_farneback import FarnebackFlow  # noqa: E402
from cyclegraph.signal.gain import sweep  # noqa: E402
from cyclegraph.signal.synthetic import BACKGROUND_DISTANCE_M, HAND_DISTANCE_M  # noqa: E402
from measure_flow_gain_seeds import _half_crossing_px  # noqa: E402

OUT = ROOT / "results" / "epic_instrument.json"
WORK = ROOT / "results" / "epic_instrument"
SYNTHETIC = ROOT / "results" / "flow_gain_seeds.json"

ANNOTATIONS_COMMIT = "ea8b40457a400c3fffa1c7f406ef3dc169cc2522"
VIDEO_INFO_URL = ("https://raw.githubusercontent.com/epic-kitchens/epic-kitchens-100-annotations/"
                  f"{ANNOTATIONS_COMMIT}/EPIC_100_video_info.csv")
HOST = "https://data.bris.ac.uk/datasets"
EXTENSION = "2g1n6qdydwa9u22shpxqzp0t8m"   # EPIC-KITCHENS-100 extension videos
ORIGINAL = "3h91syskeag572hl6tvuovwv4d"    # the 2018 release, which holds the older videos
DETECTIONS = "3l8eci2oqgst92n14w2yqi5ytu"
PARTS = 8
PAIR_INTERVAL_S = 1.0 / 30.0


def video_urls(video: str) -> list[str]:
    """Where a video can be. The 2020 extension and the 2018 release are separate deposits,
    and the 2018 one is split into train and test directories."""
    participant = video.split("_")[0]
    return [f"{HOST}/{EXTENSION}/{participant}/videos/{video}.MP4",
            f"{HOST}/{ORIGINAL}/videos/train/{participant}/{video}.MP4",
            f"{HOST}/{ORIGINAL}/videos/test/{participant}/{video}.MP4"]


def detection_url(video: str) -> str:
    return f"{HOST}/{DETECTIONS}/hand-objects/{video.split('_')[0]}/{video}.pkl"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _length(url: str) -> int | None:
    request = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return int(response.headers["Content-Length"])
    except (urllib.error.URLError, KeyError, ValueError, TimeoutError):
        return None


def _range(url: str, start: int, end: int, attempts: int = 5) -> bytes:
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(url, headers={"Range": f"bytes={start}-{end}"})
            with urllib.request.urlopen(request, timeout=300) as response:
                data: bytes = response.read()
            if len(data) == end - start + 1:
                return data
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            pass
        time.sleep(2 * (attempt + 1))
    raise OSError(f"range {start}-{end} of {url} failed {attempts} times")


def download(url: str, dest: Path, size: int) -> None:
    """Ranged, in parallel: one connection to this host measured under 1 MB/s."""
    chunk = 8 << 20
    spans = [(s, min(s + chunk, size) - 1) for s in range(0, size, chunk)]
    tmp = dest.with_suffix(dest.suffix + ".part")
    with ThreadPoolExecutor(PARTS) as pool, tmp.open("wb") as fh:
        for data in pool.map(lambda span: _range(url, span[0], span[1]), spans):
            fh.write(data)
    if tmp.stat().st_size != size:
        raise OSError(f"{dest.name}: {tmp.stat().st_size} bytes, expected {size}")
    tmp.rename(dest)


# ------------------------------------------------------------------------------------- draw

def cmd_draw(work: Path) -> int:
    path = work / "draw.json"
    if path.exists():
        print(f"{path} exists; the draw is made once", file=sys.stderr)
        return 0
    with urllib.request.urlopen(VIDEO_INFO_URL, timeout=60) as response:
        raw: bytes = response.read()
    rows = list(csv.DictReader(io.StringIO(raw.decode())))
    eligible = rf.eligible_videos(rows)
    order = rf.draw_order(eligible)
    info = {r["video_id"]: r for r in rows}
    atomic_write_text(path, json.dumps({
        "source": VIDEO_INFO_URL,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "seed": rf.DRAW_SEED,
        "n_eligible_participants": len(eligible),
        "n_eligible_videos": sum(len(v) for v in eligible.values()),
        "n_wanted": rf.N_VIDEOS,
        "order": [{"video_id": v, "fps": float(info[v]["fps"]),
                   "duration_s": float(info[v]["duration"])} for v in order],
    }, indent=1) + "\n")
    print(f"wrote {path}: {len(order)} participants in order, first {rf.N_VIDEOS} are the sample")
    return 0


# ------------------------------------------------------------------------------------ fetch

def cmd_fetch(work: Path) -> int:
    draw = json.loads((work / "draw.json").read_text())
    path = work / "fetch.json"
    state: dict[str, Any] = json.loads(path.read_text()) if path.exists() else {
        "fetched": [], "failed": []}
    done = {f["video_id"] for f in state["fetched"]} | {f["video_id"] for f in state["failed"]}
    videos = work / "videos"
    videos.mkdir(parents=True, exist_ok=True)
    for entry in draw["order"]:
        if len(state["fetched"]) >= draw["n_wanted"]:
            break
        video = entry["video_id"]
        if video in done:
            continue
        t0 = time.time()
        found = next(((u, n) for u in video_urls(video) if (n := _length(u)) is not None), None)
        det_size = _length(detection_url(video))
        if found is None or det_size is None:
            state["failed"].append({"video_id": video, "why": "video or detections not served"})
            atomic_write_text(path, json.dumps(state, indent=1) + "\n")
            continue
        url, size = found
        mp4, pkl = videos / f"{video}.MP4", videos / f"{video}.pkl"
        try:
            if not mp4.exists():
                download(url, mp4, size)
            if not pkl.exists():
                download(detection_url(video), pkl, det_size)
        except OSError as error:
            state["failed"].append({"video_id": video, "why": str(error)})
            atomic_write_text(path, json.dumps(state, indent=1) + "\n")
            continue
        state["fetched"].append({
            "video_id": video, "fps": entry["fps"], "video_url": url, "video_bytes": size,
            "video_sha256": _sha256(mp4), "detections_url": detection_url(video),
            "detections_bytes": det_size, "detections_sha256": _sha256(pkl),
            "wall_s": round(time.time() - t0, 1)})
        atomic_write_text(path, json.dumps(state, indent=1) + "\n")
        print(f"fetched {len(state['fetched'])}/{draw['n_wanted']}: {size / 1e6:.0f} MB "
              f"in {time.time() - t0:.0f} s", flush=True)
    return 0 if len(state["fetched"]) >= draw["n_wanted"] else 1


# ---------------------------------------------------------------------------------- measure

def _box(tracks: rf.HandTracks, side: int, t: int) -> tuple[float, float, float, float]:
    cx, cy = float(tracks.cx[side, t]), float(tracks.cy[side, t])
    w, h = float(tracks.width[side, t]), float(tracks.height[side, t])
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def _crop(field: npt.NDArray[np.float32], box: tuple[float, float, float, float],
          ) -> npt.NDArray[np.float32] | None:
    left, top, right, bottom = box
    x0, x1 = max(int(np.floor(left)), 0), min(int(np.ceil(right)), field.shape[1])
    y0, y1 = max(int(np.floor(top)), 0), min(int(np.ceil(bottom)), field.shape[0])
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    return field[y0:y1, x0:x1]


def pair_records(frames: list[npt.NDArray[np.uint8]], tracks: rf.HandTracks, start: rf.Start,
                 estimator: FarnebackFlow) -> list[dict[str, Any]]:
    """The four lags for one start. `frames[i]` is frame t+i."""
    t, side = start.frame, start.side
    steps: list[npt.NDArray[np.float64] | None] = []
    first_step: npt.NDArray[np.float32] | None = None
    for i in range(rf.WINDOW):
        field = estimator.flow(frames[i], frames[i + 1])
        if i == 0:
            first_step = field
        crop = None if field is None else _crop(field, _box(tracks, side, t + i))
        steps.append(None if crop is None else
                     np.median(crop.reshape(-1, 2), axis=0).astype(np.float64))
    box = _box(tracks, side, t)
    mirror = rf.mirrored_box(box)
    out: list[dict[str, Any]] = []
    for lag in rf.LAGS:
        direct = first_step if lag == 1 else estimator.flow(frames[0], frames[lag])
        crop = None if direct is None else _crop(direct, box)
        if direct is None or crop is None or any(s is None for s in steps[:lag]):
            continue
        chain = np.sum([s for s in steps[:lag] if s is not None], axis=0)
        vector = np.median(crop.reshape(-1, 2), axis=0)
        record: dict[str, Any] = {
            "stratum": start.stratum, "lag": lag,
            "detector_px": float(np.hypot(tracks.cx[side, t + lag] - tracks.cx[side, t],
                                          tracks.cy[side, t + lag] - tracks.cy[side, t])),
            "chain_px": float(np.hypot(chain[0], chain[1])),
            "flow_magnitude_px": float(np.median(np.hypot(crop[..., 0], crop[..., 1]))),
            "flow_vector_px": float(np.hypot(vector[0], vector[1])),
            "box_width_px": float(tracks.width[side, t]),
            "mirror_magnitude_px": None,
        }
        others = tracks.all_boxes[t] + tracks.all_boxes[t + lag]
        mirror_crop = _crop(direct, mirror)
        if mirror_crop is not None and not rf.overlaps_any(mirror, others):
            record["mirror_magnitude_px"] = float(
                np.median(np.hypot(mirror_crop[..., 0], mirror_crop[..., 1])))
        out.append(record)
    return out


ALIGN_OFFSETS = range(-20, 21)
ALIGN_SEGMENT_FRAMES = 400
ALIGN_AT = (0.03, 0.45, 0.88)


def extraction_rate(fps: float) -> int:
    """The constant rate the dataset's own frames were extracted at: 60 for the 59.94 fps
    videos, 50 for the 50 fps ones. The hosted detections are indexed by those frames, not by
    the container's, and at 59.94 the two drift apart by one frame in a thousand."""
    return int(round(fps))


class Alignment:
    """Does box j sit on image j? For each candidate offset k, the correlation between the
    lag-1 median flow inside box t+k on image t and the detector's own lag-1 centre step at
    t+k. If the indexing is right the peak is at k = 0. Run on three stretches of the video,
    at a quarter of the decode size, so a drift along the video shows as a moving peak."""

    def __init__(self, tracks: rf.HandTracks) -> None:
        self.tracks = tracks
        n = tracks.n_frames
        self.segments = [(int(n * f), min(int(n * f) + ALIGN_SEGMENT_FRAMES, n - 1))
                         for f in ALIGN_AT]
        self.flow: list[dict[int, list[float]]] = [{k: [] for k in ALIGN_OFFSETS}
                                                   for _ in self.segments]
        self.step: list[dict[int, list[float]]] = [{k: [] for k in ALIGN_OFFSETS}
                                                   for _ in self.segments]
        self.previous: npt.NDArray[np.uint8] | None = None
        self.estimator = FarnebackFlow()

    def add(self, index: int, frame: npt.NDArray[np.uint8]) -> None:
        import cv2

        which = next((i for i, (a, b) in enumerate(self.segments) if a <= index < b), None)
        if which is None:
            self.previous = None
            return
        small: npt.NDArray[np.uint8] = np.asarray(
            cv2.resize(frame, (rf.FRAME_WIDTH // 2, rf.FRAME_HEIGHT // 2),
                       interpolation=cv2.INTER_AREA), dtype=np.uint8)
        previous, self.previous = self.previous, small
        if previous is None:
            return
        field = self.estimator.flow(previous, small)  # image index-1 to index
        if field is None:
            return
        t, tracks = index - 1, self.tracks
        for k in ALIGN_OFFSETS:
            j = t + k
            if j < 0 or j + 1 >= tracks.n_frames:
                continue
            for side in rf.SIDES:
                if not (tracks.present[side, j] and tracks.present[side, j + 1]):
                    continue
                left, top, right, bottom = _box(tracks, side, j)
                crop = _crop(field, (left / 2, top / 2, right / 2, bottom / 2))
                if crop is None:
                    continue
                vector = np.median(crop.reshape(-1, 2), axis=0) * 2.0
                self.flow[which][k] += [float(vector[0]), float(vector[1])]
                self.step[which][k] += [float(tracks.cx[side, j + 1] - tracks.cx[side, j]),
                                        float(tracks.cy[side, j + 1] - tracks.cy[side, j])]

    def best_offsets(self) -> list[int | None]:
        """Per stretch, the offset with the highest correlation; None with too little motion."""
        out: list[int | None] = []
        for flow, step in zip(self.flow, self.step):
            scores: dict[int, float] = {}
            for k in ALIGN_OFFSETS:
                if len(flow[k]) >= 100 and np.std(flow[k]) > 0 and np.std(step[k]) > 0:
                    scores[k] = float(np.corrcoef(flow[k], step[k])[0, 1])
            out.append(max(scores, key=lambda k: scores[k]) if scores else None)
        return out


def measure_video(work: Path, video: str, fps: float) -> None:
    import cv2

    cv2.setNumThreads(1)
    rate = extraction_rate(fps)
    done = work / f"measure_{video}.json"
    if done.exists():
        return
    cpu0, wall0 = time.process_time(), time.time()
    with (work / "videos" / f"{video}.pkl").open("rb") as fh:
        blobs = pickle.load(fh)  # a list of bytes; the file is a public research artefact
    tracks = rf.hand_tracks([rf.decode_detections(b) for b in blobs])
    n = tracks.n_frames

    d2, w2 = rf.centre_displacement(tracks, 2)
    d1, _ = rf.centre_displacement(tracks, 1)
    np.savez_compressed(work / f"m1_{video}.npz",
                        per_interval_px=rf.per_corpus_interval(d2, lag=2, fps=float(rate)),
                        box_width_px=w2, d1_px=d1, d2_px=d2,
                        all_widths_px=tracks.width[tracks.present])

    starts = rf.choose_starts(rf.window_starts(tracks))
    by_end: dict[int, list[rf.Start]] = {}
    for s in starts:
        by_end.setdefault(s.frame + rf.WINDOW, []).append(s)
    texture_at = {n // 4: 0, n // 2: 1, (3 * n) // 4: 2}

    size = rf.FRAME_WIDTH * rf.FRAME_HEIGHT
    process = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-nostdin", "-i", str(work / "videos" / f"{video}.MP4"),
         "-map", "0:v:0", "-r", str(rate),  # the dataset's own extraction, see extraction_rate
         "-vf", f"scale={rf.FRAME_WIDTH}:{rf.FRAME_HEIGHT},format=gray",
         "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        stdout=subprocess.PIPE)
    assert process.stdout is not None
    estimator = FarnebackFlow()
    alignment = Alignment(tracks)
    window: deque[npt.NDArray[np.uint8]] = deque(maxlen=rf.WINDOW + 1)
    pairs: list[dict[str, Any]] = []
    decoded = 0
    while True:
        raw = process.stdout.read(size)
        if len(raw) < size:
            break
        frame = np.frombuffer(raw, dtype=np.uint8).reshape(rf.FRAME_HEIGHT, rf.FRAME_WIDTH)
        window.append(frame)
        alignment.add(decoded, frame)
        if decoded in texture_at:
            texture_path = work / f"texture_{video}_{texture_at[decoded]}.npy"
            with atomic_output_bytes(texture_path) as out:
                np.save(out, frame)
        if decoded in by_end and len(window) == rf.WINDOW + 1:
            for start in by_end[decoded]:
                pairs.extend(pair_records(list(window), tracks, start, estimator))
        decoded += 1
    process.wait()
    if process.returncode != 0:
        raise RuntimeError(f"ffmpeg exited {process.returncode} on {video}")
    atomic_write_text(done, json.dumps({
        "video_id": video, "frames_decoded": decoded, "frames_in_detections": n,
        "extraction_rate": rate, "alignment_best_offsets": alignment.best_offsets(),
        "n_starts": len(starts),
        "n_starts_by_stratum": {k: sum(1 for s in starts if s.stratum == k)
                                for k in ("systematic", "largest")},
        "pairs": pairs,
        "cpu_s": round(time.process_time() - cpu0, 1), "wall_s": round(time.time() - wall0, 1),
    }) + "\n")
    print(f"measured one video: {len(pairs)} pairs, {time.process_time() - cpu0:.0f} CPU-s",
          flush=True)


def cmd_measure(work: Path, only: str | None) -> int:
    fetched = json.loads((work / "fetch.json").read_text())["fetched"]
    for entry in fetched:
        if only is None or entry["video_id"] == only:
            measure_video(work, entry["video_id"], float(entry["fps"]))
    return 0


# --------------------------------------------------------------------------------- textures

def cmd_textures(work: Path) -> int:
    path = work / "textures.json"
    if path.exists():
        return 0
    cpu0 = time.process_time()
    fetched = json.loads((work / "fetch.json").read_text())["fetched"]
    estimator = FarnebackFlow()
    rows: list[dict[str, Any]] = []
    for v, entry in enumerate(fetched):
        for k in range(3):
            image = np.load(work / f"texture_{entry['video_id']}_{k}.npy")
            for plane, back in (("two_plane", BACKGROUND_DISTANCE_M),
                                ("single_plane", HAND_DISTANCE_M)):
                scale = sweep(rf.FRAME_WIDTH, estimator, PAIR_INTERVAL_S,
                              background_distance_m=back, texture_image=image)
                displacements = [r["hand_displacement_px"] for r in scale["rows"]]
                gains = [r["gain"] for r in scale["rows"]]
                rows.append({"video": v, "plane": plane, "displacements_px": displacements,
                             "gains": gains,
                             "half_crossing_px": _half_crossing_px(displacements, gains)})
    atomic_write_text(path, json.dumps({"rows": rows,
                                "cpu_s": round(time.process_time() - cpu0, 1)}) + "\n")
    return 0


# -------------------------------------------------------------------------------- summarise

def _spread(values: list[float]) -> dict[str, float | int]:
    """Across videos, unlabelled: a minimum and a maximum and nothing that names which."""
    return {"n": len(values), "median": round(statistics.median(values), 4),
            "min": round(min(values), 4), "max": round(max(values), 4)}


def summarise_m1(arrays: list[dict[str, npt.NDArray[np.float64]]]) -> dict[str, Any]:
    pooled = np.concatenate([a["per_interval_px"] for a in arrays])
    fraction = np.concatenate([a["per_interval_px"] / a["box_width_px"] for a in arrays])
    totals = [int(a["per_interval_px"].size) for a in arrays]
    shares = {}
    for threshold in rf.THRESHOLDS_PX:
        hits = [int((a["per_interval_px"] >= threshold).sum()) for a in arrays]
        shares[f"at_or_above_{threshold}_px"] = rf.cluster_share_interval(hits, totals)
    fractions = {}
    for threshold in rf.THRESHOLDS_BOX_FRACTION:
        hits = [int((a["per_interval_px"] / a["box_width_px"] >= threshold).sum()) for a in arrays]
        fractions[f"at_or_above_{threshold}_of_box_width"] = rf.cluster_share_interval(hits, totals)
    sigmas = [s for a in arrays if (s := rf.jitter_sigma(a["d1_px"], a["d2_px"])) is not None]
    jitter: dict[str, Any] = {"n_videos_with_estimate": len(sigmas),
                              "n_videos_model_fails": len(arrays) - len(sigmas)}
    if sigmas:
        jitter["sigma_px_across_videos"] = _spread(sigmas)
        # One displacement differences two centres, so its noise is about sqrt(2) sigma per
        # axis pair. Raising the threshold by three of those is the sensitivity; nothing is
        # subtracted from the headline share.
        margin = 3.0 * float(np.sqrt(2.0)) * statistics.median(sigmas)
        hits = [int((a["per_interval_px"] >= rf.THRESHOLDS_PX[0] + margin).sum()) for a in arrays]
        jitter["margin_px"] = round(margin, 3)
        jitter["share_at_or_above_22.8_px_plus_margin"] = rf.cluster_share_interval(hits, totals)
    q = [50, 75, 90, 95, 99, 99.9]
    head = shares[f"at_or_above_{rf.THRESHOLDS_PX[0]}_px"]
    return {
        "unit": "px per 1/30 s at 960x540, box centre, lag 2 frames rescaled linearly",
        "n_pairs": int(pooled.size), "n_videos": len(arrays),
        "quantiles_px": {str(p): round(float(v), 3) for p, v in zip(q, np.percentile(pooled, q))},
        "quantiles_box_fraction": {str(p): round(float(v), 4)
                                   for p, v in zip(q, np.percentile(fraction, q))},
        "median_box_width_px": round(float(np.median(
            np.concatenate([a["all_widths_px"] for a in arrays]))), 2),
        "share": shares, "share_box_fraction": fractions,
        "share_at_or_above_22.8_px_across_videos": _spread(
            [float((a["per_interval_px"] >= rf.THRESHOLDS_PX[0]).mean()) for a in arrays]),
        "detector_jitter": jitter,
        "reading": rf.frequency_reading(float(head["share"])),
        "reading_rule": "share at or above 22.8 px: common >= 5%, occasional 1% to 5%, rare < 1%",
        "interval": ("Percentile bootstrap resampling videos, B = 10,000, seed 777. With eight "
                     "clusters this interval under-covers; results/bootstrap_coverage.json gives "
                     "0.83 at five clusters for a different statistic."),
    }


def summarise_m2(per_video: list[list[dict[str, Any]]]) -> dict[str, Any]:
    flat = [(v, p) for v, pairs in enumerate(per_video) for p in pairs]
    video = [v for v, _ in flat]
    detector = np.array([p["detector_px"] for _, p in flat])
    chain = np.array([p["chain_px"] for _, p in flat])
    magnitude = np.array([p["flow_magnitude_px"] for _, p in flat])
    vector = np.array([p["flow_vector_px"] for _, p in flat])
    with np.errstate(divide="ignore", invalid="ignore"):
        over_detector = np.where(detector > 0, magnitude / detector, np.nan)
        over_chain = np.where(chain > 0, vector / chain, np.nan)
    by_chain = rf.binned_ratio(over_detector.tolist(), chain.tolist(), video)
    by_detector = rf.binned_ratio(over_chain.tolist(), detector.tolist(), video)
    has_mirror = [i for i, (_, p) in enumerate(flat) if p["mirror_magnitude_px"] is not None]
    mirror = [float(flat[i][1]["mirror_magnitude_px"]) for i in has_mirror]
    hand_rho = rf.spearman(magnitude[has_mirror].tolist(), detector[has_mirror].tolist())
    mirror_rho = rf.spearman(mirror, detector[has_mirror].tolist())
    lags = np.array([p["lag"] for _, p in flat])
    by_lag: dict[str, Any] = {}
    for lag in rf.LAGS:
        keep = np.flatnonzero(lags == lag)
        sub_video = [video[i] for i in keep]
        d_bins = rf.binned_ratio(over_detector[keep].tolist(), chain[keep].tolist(), sub_video)
        c_bins = rf.binned_ratio(over_chain[keep].tolist(), detector[keep].tolist(), sub_video)
        by_lag[str(lag)] = {
            "flow_magnitude_over_detector_reference": {
                "bins": d_bins, "reading": rf.collapse_reading(d_bins)},
            "direct_vector_over_chain_reference": {
                "bins": c_bins,
                "reading": ("not a test: at lag 1 the chain is the direct estimate"
                            if lag == 1 else rf.collapse_reading(c_bins))},
        }
    return {
        "by_lag": by_lag,
        "by_lag_note": ("Not in D090; added at analysis. The pooled bins mix lags, and the "
                        "chain ratio is 1 by construction at lag 1, so the pooled chain ratio "
                        "is a test only through lags 2, 4 and 8."),
        "n_pairs": len(flat), "n_videos": len(per_video),
        "n_pairs_by_lag": {str(lag): int((lags == lag).sum()) for lag in rf.LAGS},
        "n_pairs_by_stratum": {k: sum(1 for _, p in flat if p["stratum"] == k)
                               for k in ("systematic", "largest")},
        "flow_magnitude_over_detector_reference": {
            "binned_by": "chain reference, px", "bins": by_chain,
            "reading": rf.collapse_reading(by_chain)},
        "direct_vector_over_chain_reference": {
            "binned_by": "detector reference, px", "bins": by_detector,
            "reading": rf.collapse_reading(by_detector)},
        "reading_rule": ("reproduced if the median ratio at 45.5 px and over is below half the "
                         "plateau (5.7 to 22.8 px) median; not reproduced if above 0.8 of it; "
                         "inconclusive between; UNTESTED if either bin has under 30 pairs or "
                         "under 3 videos"),
        "bin_interval": ("Percentile bootstrap of the bin median resampling videos, B = 2,000, "
                         "seed 777. Not in D090; added at analysis and it under-covers."),
        "mirrored_box_control": {
            "n_pairs": len(has_mirror),
            "spearman_hand_box": hand_rho, "spearman_mirrored_box": mirror_rho,
            "reading": rf.control_reading(hand_rho, mirror_rho),
            "rule": "uninformative if hand minus mirrored correlation is under 0.1"},
        "confound": ("Motion blur grows with displacement in real video and no arm separates it "
                     "from search range. Lags above one also reach large displacements by "
                     "skipping frames, which a 30 fps camera would not do without more blur."),
    }


def summarise_m3(rows: list[dict[str, Any]], synthetic: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"n_textures": len(rows) // 2,
                           "n_videos": len({r["video"] for r in rows})}
    reference = synthetic["farneback_by_width"]["960"]["half_crossing_px"]
    for plane in ("two_plane", "single_plane"):
        mine = [r for r in rows if r["plane"] == plane]
        halves = [float(r["half_crossing_px"]) for r in mine if r["half_crossing_px"] is not None]
        columns = []
        for i, d in enumerate(mine[0]["displacements_px"]):
            gains = [float(r["gains"][i]) for r in mine if r["gains"][i] is not None]
            columns.append({"hand_displacement_px": d, "n": len(gains),
                            "median_gain": round(statistics.median(gains), 4) if gains else None,
                            "n_below_half": sum(1 for g in gains if g < 0.5)})
        out[plane] = {"n_with_half_crossing": len(halves),
                      "half_crossing_px": _spread(halves) if halves else None,
                      "by_displacement": columns}
    two = out["two_plane"]["half_crossing_px"]
    out["synthetic_half_crossing_range_px"] = [reference["min"], reference["max"]]
    out["reading"] = ("UNTESTED" if two is None else
                      "representative" if reference["min"] <= two["median"] <= reference["max"]
                      else "not representative")
    out["reading_rule"] = ("representative if the median two-plane half-crossing over real "
                           "textures lies inside the 20-seed synthetic range on the same grid")
    small = out["two_plane"]["by_displacement"][0]
    out["reading_caveat"] = (
        f"The rule was written for curves that start near 1. On real frames "
        f"{small['n_below_half']} of {small['n']} two-plane curves are already below one half "
        f"at the smallest displacement and have no half-crossing, so the median is over the "
        f"{out['two_plane']['n_with_half_crossing']} that do and the rule's reading says less "
        f"than its word. Not in D090; added at analysis.")
    return out


def cmd_summarise(work: Path, out: Path) -> int:
    import cv2

    draw = json.loads((work / "draw.json").read_text())
    fetch = json.loads((work / "fetch.json").read_text())
    measures = [json.loads((work / f"measure_{f['video_id']}.json").read_text())
                for f in fetch["fetched"]]
    arrays = [dict(np.load(work / f"m1_{f['video_id']}.npz")) for f in fetch["fetched"]]
    textures = json.loads((work / "textures.json").read_text())
    mismatch = [m["frames_decoded"] - m["frames_in_detections"] for m in measures]
    every = [k for m in measures for k in m["alignment_best_offsets"]]
    offsets = [int(k) for k in every if k is not None]
    n_flat = len(every) - len(offsets)
    payload = {
        "what_this_is": (
            "A post hoc check of the optical-flow instrument on eight public EPIC-KITCHENS-100 "
            "videos: how far detected hands move per 1/30 s in pixels, whether Farneback "
            "under-reports the larger real displacements, and whether real frames used as "
            "texture move the synthetic collapse point."),
        "what_this_is_not": (
            "The registered frequency control (NC-f), which stays UNTESTED. No HAL, duty cycle "
            "or speed in mm/s is computed. Kitchens are a convenience sample of eight people; "
            "nothing here is a statement about factory work, about builddotai/Egocentric-10K, "
            "or about occupational exposure. The hand reference is an automatic detector, "
            "not a manual track."),
        "post_hoc": True,
        "decision": "docs/DECISIONS.md D090 (protocol), D091 (results and deviations)",
        "opencv_version": cv2.__version__,
        "numpy_version": np.__version__,
        "privacy": ("Pooled over videos. No number is given for one video or one participant; "
                    "spread across videos is an unlabelled minimum and maximum. No frame, crop "
                    "or per-pair record is tracked."),
        "provenance": {
            "dataset": "EPIC-KITCHENS-100 (Damen et al.), University of Bristol",
            "licence": ("Non-Commercial Government Licence on data.bris.ac.uk; annotations "
                        "repository CC BY-NC 4.0. Non-commercial research use; nothing "
                        "redistributed."),
            "video_dois": ["10.5523/bris.2g1n6qdydwa9u22shpxqzp0t8m",
                           "10.5523/bris.3h91syskeag572hl6tvuovwv4d"],
            "detections_doi": "10.5523/bris.3l8eci2oqgst92n14w2yqi5ytu",
            "video_table": {"url": draw["source"], "sha256": draw["source_sha256"]},
            "draw": {"seed": draw["seed"],
                     "n_eligible_participants": draw["n_eligible_participants"],
                     "n_eligible_videos": draw["n_eligible_videos"],
                     "n_replaced": len(fetch["failed"])},
            "videos": [{k: f[k] for k in ("video_id", "video_url", "video_bytes", "video_sha256",
                                          "detections_url", "detections_bytes",
                                          "detections_sha256")} for f in fetch["fetched"]],
            "hand_reference": ("hosted hand-object detections (Shan et al. 2020 detector); per "
                               "frame and side the highest-scoring hand with score >= 0.5"),
            "frame_alignment": {
                "decode": ("ffmpeg at a constant 60 or 50 frames a second, the rate the "
                           "dataset's frames were extracted at; the detections are indexed by "
                           "those frames"),
                "check": ("per video, on three stretches, the box offset in -20..20 frames at "
                          "which lag-1 flow in the box best correlates with the detector's "
                          "lag-1 step; 0 means box j sits on image j"),
                "stretches_checked": len(offsets),
                "stretches_with_best_offset_0": sum(1 for k in offsets if k == 0),
                "stretches_with_best_offset_within_1": sum(1 for k in offsets if abs(k) <= 1),
                "stretches_with_best_offset_within_2": sum(1 for k in offsets if abs(k) <= 2),
                "stretches_with_too_little_motion": n_flat,
                "largest_decoded_minus_detection_count_frames": max(mismatch),
                "smallest_decoded_minus_detection_count_frames": min(mismatch)},
        },
        "m1_displacement": summarise_m1(arrays),
        "m2_flow_on_real_pairs": summarise_m2([m["pairs"] for m in measures]),
        "m3_real_frames_as_texture": summarise_m3(textures["rows"],
                                                  json.loads(SYNTHETIC.read_text())),
        "effort": {
            "observed": True,
            "bytes_downloaded": sum(f["video_bytes"] + f["detections_bytes"]
                                    for f in fetch["fetched"]),
            "fetch_wall_s": round(sum(f["wall_s"] for f in fetch["fetched"]), 1),
            "measure_cpu_s": round(sum(m["cpu_s"] for m in measures), 1),
            "textures_cpu_s": textures["cpu_s"],
            "gpu_s": 0, "model_calls": 0, "labels": 0, "usd": 0,
            "note": ("CPU-seconds are this process's own; the ffmpeg decode child is not in "
                     "them.")},
    }
    atomic_write_text(out, json.dumps(payload, indent=1) + "\n")
    print(f"wrote {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("step", choices=["draw", "fetch", "measure", "textures", "summarise"])
    p.add_argument("--work", type=Path, default=WORK)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--video", default=None, help="measure: only this video id")
    args = p.parse_args(argv)
    args.work.mkdir(parents=True, exist_ok=True)
    if args.step == "draw":
        return cmd_draw(args.work)
    if args.step == "fetch":
        return cmd_fetch(args.work)
    if args.step == "measure":
        return cmd_measure(args.work, args.video)
    if args.step == "textures":
        return cmd_textures(args.work)
    return cmd_summarise(args.work, args.out)


if __name__ == "__main__":
    raise SystemExit(main())
