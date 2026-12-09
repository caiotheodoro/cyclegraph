"""The detector reference, the hand box and two label sources against manual masks.

`docs/DECISIONS.md` D094 is the protocol; `cyclegraph.signal.manualref` is the arithmetic.
This script fetches, decodes, writes one record per video under an untracked directory and
pools them into `results/visor_manual_reference.json`.

    python scripts/measure_manual_reference.py list   --work results/visor_reference
    python scripts/measure_manual_reference.py census --work results/visor_reference
    python scripts/measure_manual_reference.py probe  --work results/visor_reference
    python scripts/measure_manual_reference.py pool   --work results/visor_reference

Every step is resumable: a video with a record is skipped. `census` needs numpy and OpenCV
and no model. `probe` needs torch, transformers and scikit-learn 1.8.0 (the head's pickle),
and fetches frame archives one at a time, deleting each after its frames are read.

EPIC-KITCHENS VISOR is CC BY-NC 4.0 and its participants were filmed at home. Records hold
per-frame rows and stay under `--work`, which is gitignored. Only the pooled file is tracked.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pickle
import re
import resource
import sys
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from artifact_io import atomic_write_text  # noqa: E402

import measure_epic_instrument as mei  # noqa: E402
from cyclegraph.signal import manualref as mr  # noqa: E402
from cyclegraph.signal import realframes as rf  # noqa: E402

VISOR = "2v6cgv1x04ol22qp9rm9x2j6a7"
VISOR_DOI = "10.5523/bris.2v6cgv1x04ol22qp9rm9x2j6a7"
BASE = f"{mei.HOST}/{VISOR}"
SPARSE = f"{BASE}/GroundTruth-SparseAnnotations"
SPLITS = ("train", "val")
CONTACT_STATES = frozenset({3, 4})  # as `scripts/score_control.py` reads the detector
OUT = ROOT / "results" / "visor_manual_reference.json"
PROBE = ROOT / "results" / "probe_manipulation.joblib"
ANNOTATION_SIZE = (1920, 1080)
ROW = re.compile(r'<a href="([^"]+)"[^>]*>\s*([^<]+?)\s*</a>.*?</td>\s*<td[^>]*>\s*([^<]*?)'
                 r'\s*</td>\s*<td[^>]*>\s*([^<]*?)\s*</td>', re.S)


def _write(path: Path, payload: Any) -> None:
    atomic_write_text(path, json.dumps(payload, indent=1, sort_keys=True) + "\n")


def _listing(url: str) -> dict[str, int]:
    with urllib.request.urlopen(url, timeout=120) as response:
        html = response.read().decode()
    out: dict[str, int] = {}
    for _, name, _, size in ROW.findall(html):
        if name != "Up to parent directory":
            out[name] = int(size) if size.isdigit() else 0
    return out


def cmd_list(work: Path) -> None:
    """The census, the probe-arm draw and the frame mapping, written once."""
    work.mkdir(parents=True, exist_ok=True)
    videos: dict[str, dict[str, Any]] = {}
    for split in SPLITS:
        for name, size in _listing(f"{SPARSE}/annotations/{split}/").items():
            if name.endswith(".json"):
                videos[name[:-5]] = {"split": split, "annotation_bytes": size}
        for participant in _listing(f"{SPARSE}/rgb_frames/{split}/"):
            for name, size in _listing(f"{SPARSE}/rgb_frames/{split}/{participant}/").items():
                if name.endswith(".zip") and name[:-4] in videos:
                    videos[name[:-4]]["frames_bytes"] = size
    by_participant: dict[str, list[str]] = {}
    for video in videos:
        by_participant.setdefault(video.split("_")[0], []).append(video)
    mapping = work / "frame_mapping.json"
    if not mapping.exists():
        length = mei._length(f"{BASE}/frame_mapping.json")
        if length is None:
            raise SystemExit("the frame mapping is not served; nothing can be aligned")
        mei.download(f"{BASE}/frame_mapping.json", mapping, length)
    _write(work / "census.json", {
        "videos": {k: videos[k] for k in sorted(videos)},
        "probe_arm": mr.draw_probe_arm(by_participant),
        "draw_seed": mr.DRAW_SEED,
        "frame_mapping_sha256": mei._sha256(mapping),
        "frame_mapping_bytes": mapping.stat().st_size,
    })
    print(f"{len(videos)} videos, {len(by_participant)} participants")


def _fetch(url: str, dest: Path) -> tuple[str, int] | None:
    size = mei._length(url)
    if size is None:
        return None
    mei.download(url, dest, size)
    return mei._sha256(dest), size


def _boxes(frame: rf.FrameDetections) -> list[mr.Box]:
    out: list[mr.Box] = []
    for hand in frame.hands:
        box = (hand.left * rf.FRAME_WIDTH, hand.top * rf.FRAME_HEIGHT,
               hand.right * rf.FRAME_WIDTH, hand.bottom * rf.FRAME_HEIGHT)
        if hand.score >= rf.MIN_HAND_SCORE and box[2] > box[0] and box[3] > box[1]:
            out.append(box)
    return out


def _in_contact(frame: rf.FrameDetections) -> bool:
    return any(h.score >= rf.MIN_HAND_SCORE and h.state in CONTACT_STATES for h in frame.hands)


def frame_number(mapped_name: str) -> int:
    match = re.search(r"frame_(\d+)\.jpg$", mapped_name)
    if match is None:
        raise ValueError(f"not a frame name: {mapped_name}")
    return int(match.group(1))


def census_record(video: str, split: str, annotation: dict[str, Any],
                  detections: dict[int, rf.FrameDetections], mapping: dict[str, str]
                  ) -> dict[str, Any]:
    """One video's counts and per-frame rows. Pure given its inputs."""
    record: dict[str, Any] = {
        "video": video, "participant": video.split("_")[0], "split": split,
        "frames": 0, "unmapped": 0, "no_detection_row": 0, "frames_used": 0,
        "boxes": 0, "boxes_supported": 0, "frames_with_hand": 0, "frames_with_hand_no_box": 0,
        "shift": {str(s): {"hands": 0, "found": 0} for s in mr.ALIGNMENT_SHIFTS},
        # Added after a partial look (D096 deviation): on frames where all five shifted rows
        # exist, the summed best hand share of a box for each manual hand, per shift.
        "shift_common": {"hands": 0, **{str(s): 0.0 for s in mr.ALIGNMENT_SHIFTS}},
        "share_hand": [], "share_hand_object": [], "share_mirror": [], "rows": [],
        "max_x": 0.0, "max_y": 0.0,
    }
    for frame in annotation["video_annotations"]:
        record["frames"] += 1
        name = frame["image"]["name"]
        mapped = mapping.get(name)
        if mapped is None:
            record["unmapped"] += 1
            continue
        number = frame_number(mapped)
        row = detections.get(number)
        if row is None:
            record["no_detection_row"] += 1
            continue
        record["frames_used"] += 1
        annotations = frame["annotations"]
        for item in annotations:
            for polygon in item.get("segments") or []:
                for point in polygon:
                    record["max_x"] = max(record["max_x"], float(point[0]))
                    record["max_y"] = max(record["max_y"], float(point[1]))
        hands = mr.manual_hands(annotations)
        masks = [mr.rasterise(h.polygons, source_width=ANNOTATION_SIZE[0],
                              source_height=ANNOTATION_SIZE[1]) for h in hands]
        union = np.zeros((rf.FRAME_HEIGHT, rf.FRAME_WIDTH), dtype=np.bool_)
        for mask in masks:
            union |= mask
        for shift in mr.ALIGNMENT_SHIFTS:
            shifted = detections.get(number + shift)
            if shifted is None:
                continue
            shifted_boxes = _boxes(shifted)
            cell = record["shift"][str(shift)]
            for mask in masks:
                cell["hands"] += 1
                cell["found"] += int(any(mr.supported(mr.box_share(mask, b))
                                         for b in shifted_boxes))
        shifted_rows = {s: detections.get(number + s) for s in mr.ALIGNMENT_SHIFTS}
        if all(r is not None for r in shifted_rows.values()):
            record["shift_common"]["hands"] += len(masks)
            for shift, shifted_row in shifted_rows.items():
                assert shifted_row is not None
                candidates = _boxes(shifted_row)
                for mask in masks:
                    record["shift_common"][str(shift)] += max(
                        (mr.box_share(mask, b) or 0.0 for b in candidates), default=0.0)
        boxes = _boxes(row)
        box_shares = [mr.box_share(union, b) for b in boxes]
        record["boxes"] += len(boxes)
        record["boxes_supported"] += sum(1 for s in box_shares if mr.supported(s))
        if hands:
            record["frames_with_hand"] += 1
            record["frames_with_hand_no_box"] += int(not boxes)
        index = mr.largest(boxes)
        if index is not None and mr.supported(box_shares[index]):
            share = box_shares[index]
            assert share is not None
            record["share_hand"].append(round(share, 4))
            with_objects = union | mr.rasterise(
                mr.contacted_polygons(annotations, hands), source_width=ANNOTATION_SIZE[0],
                source_height=ANNOTATION_SIZE[1])
            both = mr.box_share(with_objects, boxes[index])
            assert both is not None
            record["share_hand_object"].append(round(both, 4))
            mirror = mr.box_share(union, rf.mirrored_box(boxes[index]))
            if mirror is not None:
                record["share_mirror"].append(round(mirror, 4))
        contacts = [h.contact for h in hands]
        record["rows"].append({
            "name": name,
            "manual": mr.manual_label(contacts),
            "manual_nota": mr.manual_label(contacts, nota_positive=True),
            "manual_nohand": mr.manual_label(contacts, no_hand_negative=True),
            "detector": _in_contact(row),
            "probe": None,
        })
    return record


def cmd_census(work: Path, shard: int, of: int) -> None:
    census = json.loads((work / "census.json").read_text())
    mapping = json.loads((work / "frame_mapping.json").read_text())
    records = work / "records"
    records.mkdir(exist_ok=True)
    scratch = work / "scratch"
    scratch.mkdir(exist_ok=True)
    for i, (video, entry) in enumerate(census["videos"].items()):
        if i % of != shard:
            continue
        done, missing = records / f"census_{video}.json", records / f"missing_{video}.json"
        if done.exists() or missing.exists():
            continue
        started = time.process_time()
        ann_path, det_path = scratch / f"{video}.json", scratch / f"{video}.pkl"
        ann = _fetch(f"{SPARSE}/annotations/{entry['split']}/{video}.json", ann_path)
        det = _fetch(mei.detection_url(video), det_path)
        if ann is None or det is None:
            _write(missing, {"video": video, "annotation": ann is not None,
                             "detection": det is not None})
            for path in (ann_path, det_path):
                path.unlink(missing_ok=True)
            continue
        with det_path.open("rb") as fh:
            messages = pickle.load(fh)  # noqa: S301 -- the dataset's own format
        detections = {d.frame_number: d for d in (rf.decode_detections(m) for m in messages)}
        record = census_record(video, entry["split"], json.loads(ann_path.read_text()),
                               detections, mapping.get(video, {}))
        record["inputs"] = {"annotation_sha256": ann[0], "annotation_bytes": ann[1],
                            "detection_sha256": det[0], "detection_bytes": det[1]}
        record["cpu_s"] = round(time.process_time() - started, 2)
        _write(done, record)
        ann_path.unlink()
        det_path.unlink()
        print(f"{video}: {record['frames_used']} frames", flush=True)


def cmd_probe(work: Path, shard: int, of: int) -> None:
    """The tracked head over frozen DINOv2-small on every annotated frame of the drawn videos."""
    import cv2
    import torch

    from labellers.probe import ManipulationProbe
    from run_labeller import DinoFeatures

    torch.set_num_threads(4)
    census = json.loads((work / "census.json").read_text())
    records = work / "records"
    scratch = work / "scratch"
    scratch.mkdir(exist_ok=True)
    probe, features = ManipulationProbe.load(PROBE), DinoFeatures(device="cpu")
    for i, video in enumerate(census["probe_arm"]):
        if i % of != shard:
            continue
        done, missing = records / f"probe_{video}.json", records / f"probe_missing_{video}.json"
        if done.exists() or missing.exists():
            continue
        started = time.process_time()
        entry = census["videos"][video]
        participant = video.split("_")[0]
        archive = scratch / f"{video}.zip"
        got = _fetch(f"{SPARSE}/rgb_frames/{entry['split']}/{participant}/{video}.zip", archive)
        if got is None:
            _write(missing, {"video": video})
            continue
        predictions: dict[str, bool] = {}
        sizes: set[tuple[int, int]] = set()
        with zipfile.ZipFile(archive) as bundle:
            names = sorted(n for n in bundle.namelist() if n.endswith(".jpg"))
            for start in range(0, len(names), 32):
                batch, keys = [], []
                for name in names[start:start + 32]:
                    image = cv2.imdecode(np.frombuffer(bundle.read(name), dtype=np.uint8),
                                         cv2.IMREAD_COLOR)
                    if image is None:
                        continue
                    sizes.add((image.shape[1], image.shape[0]))
                    image = cv2.resize(image, (rf.FRAME_WIDTH, rf.FRAME_HEIGHT),
                                       interpolation=cv2.INTER_AREA)
                    batch.append(np.ascontiguousarray(image[..., ::-1]))
                    keys.append(Path(name).name)
                if batch:
                    for key, value in zip(keys, probe.predict(features.extract(batch))):
                        predictions[key] = bool(value)
        _write(done, {"video": video, "predictions": predictions,
                      "frames_sha256": got[0], "frames_bytes": got[1],
                      "image_sizes": sorted(list(s) for s in sizes),
                      "cpu_s": round(time.process_time() - started, 2)})
        archive.unlink()
        print(f"{video}: {len(predictions)} frames", flush=True)


def load_records(work: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Census records with the probe's predictions joined by frame name, and the ledger."""
    records: list[dict[str, Any]] = []
    hashes: list[str] = []
    ledger: dict[str, Any] = {"annotation_bytes": 0, "detection_bytes": 0, "frames_bytes": 0,
                              "cpu_s_census": 0.0, "cpu_s_probe": 0.0, "probe_frames": 0,
                              "probe_frames_not_in_census_rows": 0, "image_sizes": set(),
                              "max_x": 0.0, "max_y": 0.0}
    folder = work / "records"
    for path in sorted(folder.glob("census_*.json")):
        record = json.loads(path.read_text())
        hashes.append(hashlib.sha256(path.read_bytes()).hexdigest())
        ledger["annotation_bytes"] += record["inputs"]["annotation_bytes"]
        ledger["detection_bytes"] += record["inputs"]["detection_bytes"]
        ledger["cpu_s_census"] += record["cpu_s"]
        ledger["max_x"] = max(ledger["max_x"], record["max_x"])
        ledger["max_y"] = max(ledger["max_y"], record["max_y"])
        probe_path = folder / f"probe_{record['video']}.json"
        if probe_path.exists():
            probe = json.loads(probe_path.read_text())
            hashes.append(hashlib.sha256(probe_path.read_bytes()).hexdigest())
            ledger["frames_bytes"] += probe["frames_bytes"]
            ledger["cpu_s_probe"] += probe["cpu_s"]
            ledger["probe_frames"] += len(probe["predictions"])
            ledger["image_sizes"] |= {tuple(s) for s in probe["image_sizes"]}
            names = {row["name"] for row in record["rows"]}
            ledger["probe_frames_not_in_census_rows"] += len(set(probe["predictions"]) - names)
            for row in record["rows"]:
                row["probe"] = probe["predictions"].get(row["name"])
        records.append(record)
    ledger["image_sizes"] = sorted(list(s) for s in ledger["image_sizes"])
    ledger["missing_census"] = len(list(folder.glob("missing_*.json")))
    ledger["missing_probe"] = len(list(folder.glob("probe_missing_*.json")))
    ledger["records"] = len(hashes)
    ledger["records_sha256"] = hashlib.sha256("\n".join(sorted(hashes)).encode()).hexdigest()
    return records, ledger


def _usable_rows(record: dict[str, Any]) -> list[dict[str, Any]]:
    """Frame rows carrying the census fields. A row without them is not usable input."""
    rows = record.get("rows")
    if not isinstance(rows, list):
        return []
    required = {"name", "manual", "manual_nota", "manual_nohand", "detector"}
    return [row for row in rows
            if isinstance(row, dict) and bool(row.get("name")) and required <= set(row)]


def pool_input_problems(work: Path, census: dict[str, Any]) -> list[str]:
    """Zero-input conditions under which pooling would manufacture a successful artifact.

    This is deliberately not a statistical-power or class-balance gate. Partial input remains
    visible in the pooled artifact's missing-input counts, and small or one-class samples keep
    their honest null and `UNTESTED` semantics. What may not be pooled as a success is no
    measurement input at all: no census record, no annotated frame, or no probe-arm sample.
    """
    folder = work / "records"
    census_paths = sorted(folder.glob("census_*.json"))
    problems: list[str] = []
    if not census_paths:
        problems.append("records/ contains no census records")

    drawn = census.get("probe_arm", [])
    probe_arm = {str(video) for video in drawn} if isinstance(drawn, list) else set()
    if not probe_arm:
        problems.append("census.json contains an empty probe arm")

    rows_total = 0
    arm_rows_total = 0
    arm_probe_samples = 0
    malformed: list[Path] = []
    for path in census_paths:
        try:
            record = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            malformed.append(path)
            continue
        if not isinstance(record, dict):
            malformed.append(path)
            continue
        rows = _usable_rows(record)
        rows_total += len(rows)
        video = str(record.get("video", path.stem.removeprefix("census_")))
        if video not in probe_arm:
            continue
        arm_rows_total += len(rows)
        probe_path = folder / f"probe_{video}.json"
        predictions: dict[str, Any] = {}
        if probe_path.exists():
            try:
                probe_record = json.loads(probe_path.read_text())
            except (OSError, json.JSONDecodeError):
                malformed.append(probe_path)
                probe_record = None
            if isinstance(probe_record, dict):
                raw_predictions = probe_record.get("predictions")
                if isinstance(raw_predictions, dict):
                    predictions = raw_predictions
        names = {str(row["name"]) for row in rows}
        arm_probe_samples += len(names & set(predictions))

    if malformed:
        problems.append("unparseable record files: "
                        + ", ".join(path.name for path in sorted(malformed)))
    if census_paths and rows_total == 0:
        problems.append("the census records contain zero annotated samples")
    if probe_arm and arm_rows_total == 0:
        problems.append("the probe-arm census records contain zero annotated samples")
    if probe_arm and arm_rows_total > 0 and arm_probe_samples == 0:
        problems.append("the probe-arm records contain zero scored probe samples")
    return problems


def build(work: Path) -> dict[str, Any]:
    records, ledger = load_records(work)
    census = json.loads((work / "census.json").read_text())
    pooled = mr.pool(records)
    return {
        "what_this_is": (
            "Post hoc and unregistered (docs/DECISIONS.md D094, results in D096). A public "
            "hand detector, the box the speed path measures and two label sources, read "
            "against masks and contact labels that people drew on sparse frames of public "
            "kitchen video (EPIC-KITCHENS VISOR). Kitchens and not factories; contact and "
            "not exertion; single frames and not displacement. It is not a hand speed, not "
            "a HAL, not an exposure and not a verdict on a registered claim."),
        "claims_changed": "none; NC-f, NC-dc and H1a stay UNTESTED",
        "licence": ("EPIC-KITCHENS VISOR, CC BY-NC 4.0, DOI " + VISOR_DOI + ". Nothing is "
                    "redistributed: no frame, mask, label row or per-video value is here."),
        "protocol": {
            "draw_seed": mr.DRAW_SEED, "bootstrap_B": mr.BOOTSTRAP_B,
            "bootstrap_seed": mr.BOOTSTRAP_SEED, "unit_resampled": "participant",
            "support_share": mr.SUPPORT_SHARE, "min_hand_score": rf.MIN_HAND_SCORE,
            "min_scored_frames_per_video": mr.MIN_SCORED_FRAMES,
            "lines": {"usable": mr.USABLE_LINE, "ceiling": mr.CEILING_LINE,
                      "informative": mr.INFORMATIVE_LINE, "share_error": mr.SHARE_ERROR_LINE,
                      "h1a": mr.H1A_LINE},
        },
        "inputs": {
            "videos_listed": len(census["videos"]),
            "probe_arm_drawn": len(census["probe_arm"]),
            "census_videos_missing": ledger["missing_census"],
            "probe_videos_missing": ledger["missing_probe"],
            "frame_mapping_sha256": census["frame_mapping_sha256"],
            "records": ledger["records"], "records_sha256": ledger["records_sha256"],
            "annotation_bytes": ledger["annotation_bytes"],
            "detection_bytes": ledger["detection_bytes"],
            "frame_archive_bytes": ledger["frames_bytes"],
            "frame_mapping_bytes": census["frame_mapping_bytes"],
            "probe_frames_scored_by_model": ledger["probe_frames"],
            "probe_frames_not_in_census_rows": ledger["probe_frames_not_in_census_rows"],
            "image_sizes_in_archives": ledger["image_sizes"],
            "largest_polygon_coordinate": [round(ledger["max_x"], 1), round(ledger["max_y"], 1)],
            "annotation_size_assumed": list(ANNOTATION_SIZE),
        },
        **pooled,
        "effort": {
            "observed": True,
            "cpu_s_census": round(ledger["cpu_s_census"], 1),
            "cpu_s_probe": round(ledger["cpu_s_probe"], 1),
            "gpu_s": 0, "paid_model_calls": 0, "human_labels_bought": 0, "usd": 0,
            "model": "facebook/dinov2-small, frozen, CPU; head results/probe_manipulation.joblib",
        },
    }


def cmd_pool(work: Path, check: bool) -> int:
    required = [work / "census.json"]
    missing = [path for path in required if not path.exists()]
    if not (work / "records").is_dir():
        missing.append(work / "records")
    if check and not OUT.exists():
        missing.append(OUT)
    if missing:
        print("REFUSING: pool consumes records earlier manual-reference steps write.",
              file=sys.stderr)
        for path in missing:
            print(f"  missing: {path}", file=sys.stderr)
        print("  run list, census and probe first; nothing was written.", file=sys.stderr)
        return 2

    census = json.loads((work / "census.json").read_text())
    problems = pool_input_problems(work, census)
    if problems:
        print("REFUSING: pool inputs contain no sufficient measurement population.",
              file=sys.stderr)
        for problem in problems:
            print(f"  insufficient: {problem}", file=sys.stderr)
        print("  rerun census and probe far enough to produce usable records; "
              "nothing was written.", file=sys.stderr)
        return 2

    payload = build(work)
    payload["effort"]["cpu_s_pool"] = round(
        resource.getrusage(resource.RUSAGE_SELF).ru_utime, 1)
    if check:
        tracked = json.loads(OUT.read_text())
        for side in (payload, tracked):
            side["effort"].pop("cpu_s_pool", None)
        if payload != tracked:
            raise SystemExit("the records do not reproduce the tracked pooled file")
        print("the records reproduce the tracked pooled file")
        return 0
    atomic_write_text(OUT, json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: payload[k] for k in ("sample", "alignment")}, indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("list", "census", "probe", "pool"))
    parser.add_argument("--work", type=Path, default=ROOT / "results" / "visor_reference")
    parser.add_argument("--shard", type=int, default=0)
    parser.add_argument("--of", type=int, default=1)
    parser.add_argument("--check", action="store_true",
                        help="with pool: compare to the tracked file and write nothing")
    args = parser.parse_args(argv)
    if args.command == "list":
        cmd_list(args.work)
        return 0
    if args.command == "census":
        cmd_census(args.work, args.shard, args.of)
        return 0
    if args.command == "probe":
        cmd_probe(args.work, args.shard, args.of)
        return 0
    return cmd_pool(args.work, args.check)


if __name__ == "__main__":
    raise SystemExit(main())

