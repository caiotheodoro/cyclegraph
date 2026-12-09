#!/usr/bin/env python3
"""Manipulation labels for every sampled instant in a manifest. `docs/METHOD.md` E3.

Decodes each clip once at the analysis rate, extracts frozen DINOv2 features, and applies the
head `scripts/train_probe.py` fitted. Writes `labels.jsonl` in the shape
`cyclegraph.signal.stores.JsonlLabelStore` reads, so duty cycle, both frequency estimators and
the whole spectral path run offline on CPU afterwards.

**Two heads over one backbone.** `CONTRACTS.md` requires `hands_visible` alongside
`manipulation` and makes them null together or not at all, so a manipulation label cannot be
written without a hand count. The manipulation head is fitted here; the hand-count head is
`../vernier`'s, reused as-is because that is the hypothesis it was built for and its fidelity
is already published as a negative result. Both read the same frozen features, so the second
head costs one extra matrix multiply per frame.

**Where the two heads contradict each other, the frame is unreadable.** The contract rejects
`manipulation: true` with `hands_visible: 0`, and that combination is a real disagreement
between two heads rather than a schema inconvenience. Such frames are written `null` with a
reason and counted, never repaired toward whichever answer would keep them -- the rule
`docs/DECISIONS.md` D022 sets for a detector and a labeller disagreeing, applied to two heads
of one labeller.

**The `label_rev` names the head and the backbone**, because a linear head is meaningless
without the exact features it was fitted to and neither travels with the other.

**Resumable per clip, and intentionally not a rename-atomic artifact.** Rows are appended and
fsynced after each clip so a preempted spot instance does not re-buy finished work. The resume
boundary is exact row count against the clip's sample plan: complete clips are kept, a
well-formed partly written clip is dropped wholesale on the next invocation and labelled again.
Rows inside a clip may be partial after an interruption; they are outside the boundary until the
clip reaches its planned count. A nonblank row torn inside its JSON cannot be attributed to a
clip, so it is outside automatic resume entirely: the invocation refuses rather than guessing
which finished rows to delete.

Usage:
    python3 scripts/run_labeller.py --probe results/probe_manipulation.joblib
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Iterator, Sequence

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from cyclegraph.corpus.decode import Gray, decode_gray_frames, ffmpeg_clip_argv  # noqa: E402
from cyclegraph.corpus.manifest import MetadataRow, clip_refs  # noqa: E402
from cyclegraph.corpus.sampling import ANALYSIS_HZ, sample_times  # noqa: E402
from cyclegraph.corpus.shards import REPO_ID, ShardReader  # noqa: E402
from cyclegraph.models import DECODE_FAILURE_CEILING, ClipRef  # noqa: E402
from labellers.probe import (  # noqa: E402
    BACKBONE,
    CROP_SIZE,
    IMAGE_MEAN,
    IMAGE_STD,
    RESIZE_SHORTEST_EDGE,
    HandCountProbe,
    ManipulationProbe,
)

from artifact_io import (  # noqa: E402
    MalformedJsonlError,
    atomic_write_text,
    flush_and_fsync,
    parse_jsonl_row,
)

DECODE_WIDTH, DECODE_HEIGHT = 960, 540
DECODE_PIX_FMT = "rgb24"
"""Chosen to match what the heads were fitted to, not to save bytes. Preprocessing resizes the
shortest edge to 256, so a frame decoded at 270 arrives having barely been downscaled while the
training frames came from 1080 and were downscaled fourfold. Decoding at 540 halves that gap,
and costs almost nothing: the source is 1080p h265 either way and only the scale filter's
output changes."""
CONFLICT_REASON = (
    "the manipulation head says exerting and the hand-count head says no hand visible; "
    "two heads of one labeller disagreeing is a value with a reason, not a frame to repair"
)


def _token() -> str | None:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("HF_TOKEN=") and len(line) > len("HF_TOKEN="):
                return line.split("=", 1)[1].strip()
    return os.environ.get("HF_TOKEN")


def label_rows(clip: ClipRef, times: Sequence[float], manipulation: Sequence[bool],
               hands_visible: Sequence[int], *, label_rev: str, prompt_variant: str,
               fps_sampled: float = ANALYSIS_HZ
               ) -> tuple[list[dict[str, object]], int]:
    """One row per instant, plus the count of frames the two heads contradicted."""
    rows: list[dict[str, object]] = []
    conflicts = 0
    for t_s, manipulating, hands in zip(times, manipulation, hands_visible, strict=True):
        row: dict[str, object] = {
            # `corpus_rev` on every row, for the reason `ClipRef` carries it: records from two
            # revisions are never pooled. It was absent, so `scripts/verify_labels.py`'s
            # revision check had nothing to read and passed on every run -- including the run
            # cited as evidence for D046 (`docs/DECISIONS.md` D058).
            "clip_id": clip.clip_id, "corpus_rev": clip.corpus_rev,
            "t_s": t_s, "fps_sampled": fps_sampled, "label_source": "probe",
            "label_rev": label_rev, "prompt_variant": prompt_variant,
        }
        if manipulating and hands == 0:
            conflicts += 1
            row["manipulation"] = None
            row["hands_visible"] = None
            row["unreadable_reason"] = CONFLICT_REASON
        else:
            row["manipulation"] = bool(manipulating)
            row["hands_visible"] = int(hands)
        rows.append(row)
    return rows, conflicts


class DinoFeatures:
    """Frozen `facebook/dinov2-small`, mean-pooled over patch tokens.

    The preprocessing is written out rather than delegated to `AutoImageProcessor`, for two
    reasons. It is one fewer dependency -- the processor pulls torchvision, which the pipeline
    otherwise never needs. And more importantly the exact steps are part of what a saved head
    was fitted to: a processor config that changed under us would move the feature
    distribution silently, and the head would keep returning confident answers to a different
    question. These are the steps vernier used (`docs/LINEAGE.md`).
    """

    def __init__(self, device: str = "cuda") -> None:
        self._device = device
        self._model: Any = None

    def _load(self) -> Any:
        if self._model is None:
            import torch
            from transformers import AutoModel

            self._model = AutoModel.from_pretrained(BACKBONE).to(self._device).eval()
            torch.set_grad_enabled(False)
        return self._model

    @staticmethod
    def preprocess(frame: np.ndarray) -> np.ndarray:
        """One RGB frame to a normalised (3, 224, 224) array.

        The frame must be colour. The head was fitted on colour JPEGs, and a greyscale frame
        replicated across three channels is a different distribution, not a cheaper encoding
        of the same one (D040).
        """
        from PIL import Image

        if frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError(
                f"the labeller needs colour frames, got shape {frame.shape}; the head was "
                f"fitted on colour and grey is a different feature distribution (D040)"
            )
        image = Image.fromarray(frame, mode="RGB")
        width, height = image.size
        scale = RESIZE_SHORTEST_EDGE / min(width, height)
        image = image.resize((round(width * scale), round(height * scale)), resample=3)
        width, height = image.size
        left, top = (width - CROP_SIZE) // 2, (height - CROP_SIZE) // 2
        image = image.crop((left, top, left + CROP_SIZE, top + CROP_SIZE))
        array: np.ndarray = np.asarray(image, dtype=np.float32) / 255.0
        mean = np.asarray(IMAGE_MEAN, dtype=np.float32)
        std = np.asarray(IMAGE_STD, dtype=np.float32)
        normalised: np.ndarray = ((array - mean) / std).astype(np.float32)
        return normalised.transpose(2, 0, 1)

    def extract(self, frames: Sequence[np.ndarray]) -> list[list[float]]:
        import torch

        model = self._load()
        batch = np.stack([self.preprocess(f) for f in frames])
        tensor = torch.from_numpy(batch).to(self._device)
        with torch.no_grad():
            out = model(pixel_values=tensor)
        # Mean over **every** token, CLS included. This matches
        # ../vernier/scripts/distill_rung1.py's `last_hidden_state.mean(dim=1)`, which is what
        # the head was actually fitted to. Vernier's own docstring says "patch tokens" and its
        # code does not; reproducing the docstring instead of the code shifted every inference
        # feature by a fixed direction, which a linear head turns into a shifted decision
        # boundary (`docs/DECISIONS.md` D040).
        pooled = out.last_hidden_state.mean(dim=1)
        return [[float(v) for v in row] for row in pooled.cpu().numpy()]


def iter_clips(manifest: Path, corpus_rev: str) -> Iterator[ClipRef]:
    rows = [MetadataRow(**json.loads(line))
            for line in manifest.read_text().splitlines() if line.strip()]
    yield from clip_refs(rows, corpus_rev=corpus_rev)


class MixedRateError(ValueError):
    """Rows in one label file were written at more than one analysis rate."""


def _instants_by_clip(path: Path) -> dict[str, list[float]]:
    """Every clip's instants, in file order, without printing or returning identifiers
    anywhere else. The ids are keys here only because rate inference is per clip."""
    clips: dict[str, list[float]] = {}
    if not path.exists():
        return clips
    for line_number, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip():
            continue
        row = parse_jsonl_row(path, line_number, line)
        clips.setdefault(str(row["clip_id"]), []).append(float(row["t_s"]))
    return clips


def _rate_from_instants(instants: list[float]) -> float | None:
    """Infer one clip's rate from the modal spacing of distinct instants.

    Two instants is a thin basis and failed three ways: a gap at the second instant inferred
    double the rate, rows out of `t_s` order inferred nonsense, and a truncated clip had no
    evidence at all. The mode survives the first two because a gap or a swap is a minority of
    the spacings and the real step is the majority (D065).
    """
    ordered = sorted(set(instants))
    if len(ordered) < 2:
        return None
    gaps = [b - a for a, b in zip(ordered, ordered[1:], strict=False) if b > a]
    if not gaps:
        return None
    # Group by a rounded key but return the **raw** representative. Rounding the gap itself
    # made `1/round(1/fps, 6)` disagree with `fps` wherever `1/fps` does not terminate in six
    # decimals -- 6 Hz inferred as 5.999988, 3 Hz as 3.000003 -- so the guard refused a resume
    # of a file the run itself had written (docs/DECISIONS.md D066).
    grouped: dict[float, list[float]] = {}
    for gap in gaps:
        grouped.setdefault(round(gap, 6), []).append(gap)
    step = max(grouped.values(), key=len)[0]
    return None if step <= 0 else 1.0 / step


def undecidable_clips(path: Path) -> set[str]:
    """Clips whose rows cannot decide an analysis rate: fewer than two distinct instants."""
    return {clip for clip, instants in _instants_by_clip(path).items()
            if len(set(instants)) < 2}


def rate_of(path: Path) -> float | None:
    """The analysis rate the rows in a label file were written at, or None if no clip decides.

    The first clip used to be the whole answer. A resume shard can start with a one-row
    truncated clip while a later clip carries enough instants, and a file concatenated across
    rates can have a coherent first clip followed by incoherent ones. Both mistakes then set
    the resume boundary. Rate is therefore inferred across every clip; disagreement is refused
    explicitly, while an undecidable clip does not erase the evidence a later clip carries.
    """
    rates: dict[str, float] = {}
    for clip, instants in _instants_by_clip(path).items():
        rate = _rate_from_instants(instants)
        if rate is not None:
            rates[clip] = rate
    distinct = set(rates.values())
    if len(distinct) > 1:
        raise MixedRateError(
            f"{path} holds rows written at {len(distinct)} different analysis rates; "
            "they are never pooled and no clip identifier is printed")
    return next(iter(distinct), None)


def rows_per_clip(path: Path) -> dict[str, int]:
    """How many rows each clip already has. Not a done-set: a worker killed mid-clip leaves a
    partial clip behind, and a done-set would call it finished and resume past a hole. One of
    the four pilot workers was OOM-killed exactly this way."""
    if not path.exists():
        return {}
    counts: dict[str, int] = {}
    for line_number, line in enumerate(path.read_text().splitlines(), 1):
        if line.strip():
            cid = parse_jsonl_row(path, line_number, line)["clip_id"]
            counts[cid] = counts.get(cid, 0) + 1
    return counts


def drop_partial_clips(path: Path, partial: set[str]) -> int:
    """Remove every row belonging to a clip that is short of its sample plan, so the re-run
    appends a whole clip rather than duplicating the part that survived."""
    if not partial or not path.exists():
        return 0
    kept = [line for line_number, line in enumerate(path.read_text().splitlines(), 1)
            if line.strip() and parse_jsonl_row(path, line_number, line)["clip_id"] not in partial]
    # This is a whole-file rewrite, not the append path: a failure here must not replace a
    # resumable output with the prefix that happened to reach disk before the failure.
    atomic_write_text(path, "".join(line + "\n" for line in kept))
    return len(kept)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default="results/pilot/clips_factory_001.jsonl")
    parser.add_argument("--probe", default="results/probe_manipulation.joblib")
    parser.add_argument("--out", default="results/pilot/labels.jsonl")
    parser.add_argument("--corpus-rev", default="3e5f87c88c54ce8343865d8e2a8c171f18385a05")
    parser.add_argument("--hand-probe",
                        default="../vernier/data/rung1_probe.joblib")
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--batch", type=int, default=64)
    parser.add_argument("--fps", type=float, default=ANALYSIS_HZ,
                        help="analysis rate. H1b compares duty cycle at 4 Hz against 8 Hz, so "
                             "the rate has to be a parameter rather than the constant it was; "
                             "it is recorded on every row so two rates are never pooled.")
    parser.add_argument("--ffmpeg-threads", type=int, default=2,
                        help="decoder threads per clip; uncapped, one decode takes most of "
                             "the box and starves the workers beside it")
    args = parser.parse_args(argv)

    probe_path = ROOT / args.probe
    if not probe_path.exists():
        print(f"REFUSING: no probe at {probe_path}. Run scripts/train_probe.py first.",
              file=sys.stderr)
        return 2
    hand_path = (ROOT / args.hand_probe).resolve()
    if not hand_path.exists():
        print(f"REFUSING: no hand-count head at {hand_path}. docs/LINEAGE.md records it as "
              f"inherited from ../vernier; CONTRACTS.md requires hands_visible alongside "
              f"every manipulation label.", file=sys.stderr)
        return 2
    probe = ManipulationProbe.load(probe_path)
    hands = HandCountProbe.load(hand_path)
    features = DinoFeatures(args.device)
    label_rev = f"{BACKBONE}+linear@{probe_path.name}"

    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    every = list(iter_clips(ROOT / args.manifest, args.corpus_rev))
    owned = {c.clip_id for c in every}
    try:
        existing_rate = rate_of(out)
        have = rows_per_clip(out)
        if have and existing_rate is None:
            # Non-empty and undecidable -- normally a first clip truncated to one row. That is
            # exactly the state `drop_partial_clips` exists for: remove only the clips with
            # fewer than two distinct instants, atomically, then read the rate again. Clips
            # foreign to this manifest are rows in the file too, but dropping is by evidence
            # rather than ownership here because the rate guard protects the file itself.
            undecidable = undecidable_clips(out)
            droppable = undecidable & owned
            if droppable:
                kept = drop_partial_clips(out, droppable)
                print(f"dropped {len(droppable)} rate-undecidable clips, {kept} rows kept",
                      flush=True)
                existing_rate = rate_of(out)
                have = rows_per_clip(out)
    except (MalformedJsonlError, MixedRateError) as error:
        print(f"REFUSING: {error}", file=sys.stderr)
        return 2
    if have and existing_rate is None:
        print(f"REFUSING: {out} holds rows but its analysis rate cannot be determined from "
              f"them. Resuming could treat every clip as partial and delete the file. Move it "
              f"aside or write to a different --out.", file=sys.stderr)
        return 2
    if existing_rate is not None and existing_rate != args.fps:
        print(f"REFUSING: {out} holds labels at {existing_rate} Hz and --fps is {args.fps}. "
              f"Resuming would treat every clip as partial and delete the file. Write the new "
              f"rate to its own --out.", file=sys.stderr)
        return 2
    expected = {c.clip_id: len(sample_times(c.duration_s, fps_sampled=args.fps))
                for c in every}
    complete = {cid for cid, n in have.items() if n == expected.get(cid)}
    # Only clips this manifest names. A clip another shard wrote into a shared `--out` is not
    # this run's to judge, and deleting it is how a shared output file loses finished work
    # (D065). `every` already covers the whole manifest, so this is about foreign clips.
    partial = {cid for cid in have if cid in expected and cid not in complete}
    if partial:
        kept = drop_partial_clips(out, partial)
        print(f"dropped {len(partial)} partly-written clips, {kept} rows kept", flush=True)
    clips = [c for c in every if c.clip_id not in complete]
    print(f"{len(clips)} clips to label ({len(complete)} already complete)", flush=True)

    token = _token()
    started = time.time()
    total = 0
    conflicts_total = 0
    planned_total = 0
    # A clip whose decode stops early is written short and looks complete: the rows are real
    # labels at real instants, the clip id is right, and only the count is wrong. ffmpeg exits
    # 0 when an HTTPS read ends mid-stream, so nothing upstream raises. Recorded here as a
    # value with a reason (`docs/RUBRIC.md`), gated against E2's ceiling, and never silent.
    shortfalls: list[dict[str, object]] = []
    with out.open("a") as handle:
        for i, clip in enumerate(clips, 1):
            url = ShardReader(REPO_ID, clip.shard, token)._resolve()
            # ffmpeg's `fps` filter emits a frame or two past the sample plan's last instant,
            # because the plan requires the *second* frame of each pair to fall strictly
            # inside the clip and the filter has no such rule. Capping the decode at the plan
            # length drops the surplus at the source, so no frame is labelled at a timestamp
            # that does not exist and ffmpeg still reaches a clean exit.
            times = sample_times(clip.duration_s, fps_sampled=args.fps)
            argv_ff = ffmpeg_clip_argv(url, clip, fps_sampled=args.fps,
                                       width=DECODE_WIDTH, height=DECODE_HEIGHT,
                                       pix_fmt=DECODE_PIX_FMT, max_frames=len(times),
                                       threads=args.ffmpeg_threads)
            # Streamed in batches rather than materialised. A 1200 s clip is 4,799 colour
            # frames at 960x540, which is 7.5 GB held at once -- three times what the grey
            # path held, and past what four workers fit in the box's 30 GB. The list() this
            # replaces is what drove the machine into swap and got a worker OOM-killed.
            predictions: list[bool] = []
            counts: list[int] = []
            batch: list[Gray] = []

            def flush_batch() -> None:
                if not batch:
                    return
                chunk = features.extract(batch)
                predictions.extend(probe.predict(chunk))
                counts.extend(hands.predict(chunk))
                batch.clear()

            for frame in decode_gray_frames(argv_ff, DECODE_WIDTH, DECODE_HEIGHT,
                                            channels=3):
                batch.append(frame)
                if len(batch) == args.batch:
                    flush_batch()
            flush_batch()
            planned = len(times)
            planned_total += planned
            if len(predictions) < planned:
                shortfalls.append({
                    "clip_id": clip.clip_id, "corpus_rev": clip.corpus_rev,
                    "planned": planned, "decoded": len(predictions),
                    "missing": planned - len(predictions), "duration_s": clip.duration_s,
                })
            scored_times = times[: len(predictions)]
            rows, conflicts = label_rows(clip, scored_times, predictions, counts,
                                         label_rev=label_rev, prompt_variant="none",
                                         fps_sampled=args.fps)
            # An instant the stream does not reach is an **absence with a reason**, not a row
            # that simply is not there. The sample plan is computed from the sidecar's
            # `duration_s`, and the stream can be shorter -- measured: a nominally 1200.0 s clip
            # whose last frame is at 1199.733 s, against an 8 Hz plan whose last instant is
            # 1199.75 s. At 4 Hz the plan's quarter-second margin absorbs that; at 8 Hz it does
            # not, and 31 pilot clips came up one row short.
            #
            # Dropping the row makes the clip look incomplete, which is indistinguishable from
            # a decode that failed. Recording it says which happened (`docs/DECISIONS.md` D068).
            for t_s in times[len(predictions):]:
                rows.append({
                    "clip_id": clip.clip_id, "corpus_rev": clip.corpus_rev,
                    "t_s": t_s, "fps_sampled": args.fps, "label_source": "probe",
                    "label_rev": label_rev, "prompt_variant": "none",
                    "manipulation": None, "hands_visible": None,
                    "unreadable_reason": ("the stream ends before this instant; the sidecar's "
                                          "duration overstates it"),
                })
            for row in rows:
                handle.write(json.dumps(row) + "\n")
            flush_and_fsync(handle)
            total += len(predictions)
            conflicts_total += conflicts
            print(f"  {i}/{len(clips)} clips, {total} frames, "
                  f"{total / (time.time() - started):.1f} frames/s", flush=True)

    if shortfalls:
        short_path = out.parent / "decode_shortfall.jsonl"
        with short_path.open("a") as handle:
            for row in shortfalls:
                handle.write(json.dumps(row) + "\n")
        print(f"\n{len(shortfalls)} clips decoded short; recorded in {short_path}")

    missing = planned_total - total
    rate = missing / planned_total if planned_total else 0.0
    print(f"\npilot gates (values stay in {out.parent}, D018):")
    if planned_total == 0:
        # A resumed run with nothing left to do has no denominator, and a rate of 0/0 printed
        # PASS -- the same vacuous pass D052 found in the H2c null gate.
        print("  NOT EVALUABLE  this invocation decoded no clip; E2's gate has no denominator")
    else:
        print(f"  {'PASS' if rate <= DECODE_FAILURE_CEILING else 'FAIL'}  "
              f"decode shortfall within E2's {DECODE_FAILURE_CEILING:.0%} ceiling, "
              f"**for the clips this invocation decoded**")
    # The pilot-wide gate is not this one. Sharding the manifest across processes gives each a
    # partial denominator, and a gate over part of the pilot is not the pre-registered gate --
    # the same correction `scripts/score_hal.py` carries for H2c. `scripts/verify_labels.py`
    # reads the whole file against the whole manifest and is what E2 is judged on.
    print("  see scripts/verify_labels.py for the pilot-wide count; this gate is per-run")
    # Neither of these could fail on an empty run: `total or not clips` passes when there is
    # nothing to do, and `total == 0 or ...` spells the pass-on-no-data out. Two lines above,
    # the same shape was already converted to NOT EVALUABLE (D064).
    if not clips:
        print("  NOT EVALUABLE  this invocation had no clip to label")
    else:
        print(f"  {'PASS' if total else 'FAIL'}  labels written for every clip")
        print(f"  {'PASS' if total and conflicts_total / total < 0.10 else 'FAIL'}  "
              f"the two heads contradict each other on under 10% of frames")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
