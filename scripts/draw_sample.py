#!/usr/bin/env python3
"""The seeded stratified main draw. `docs/PRE-REGISTRATION.md`, "Sample sizes and stopping".

Reads a clip manifest (`scripts/build_clip_manifest.py --all`), draws the registered N for one
arm across factories and then workers within factory, checks the D019 floor on the draw from
the manifest alone, and writes the drawn manifest plus a record of how it was drawn. No shard
is opened and no frame is decoded, so this costs nothing and runs before anything is paid for.

**Both allocations are required and neither has a default.** The registration names the strata
and not how many clips each gets, and the choice moves H4 and H5 (`docs/DECISIONS.md` D088).
The rule used is written on the record.

**Only the two registered sizes are a main draw.** `--arm A` is 40,000 clips and `--arm B` is
200. Any other size needs `--unregistered-n`, is recorded as `registered: false`, and is
refused by `scripts/score_hal.py --aggregate`.

**A draw that would be suppressed is not written.** If the drawn clips do not clear the floor
(five factories, fifty workers, no site above 40%), the script says which bound failed, writes
nothing and exits 1. Counts are printed only for a draw that clears: a refusal names the
reason and no count, including when the manifest holds fewer eligible clips than were asked
for (`docs/DECISIONS.md` D089).

Outputs carry factory and worker identifiers, so inside the repository they may only go under
`results/`, which is gitignored.

Usage:
    python3 scripts/draw_sample.py --manifest results/clips_all.jsonl --arm B \\
        --factory-allocation equal --worker-allocation equal
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from cyclegraph.corpus.draw import (  # noqa: E402
    ALLOCATIONS,
    DRAW_SEED,
    REGISTERED_N,
    stratified_draw,
)
from cyclegraph.corpus.manifest import MetadataRow  # noqa: E402

from artifact_io import atomic_write_text  # noqa: E402

ARM_N = {arm: n for n, arm in REGISTERED_N.items()}


def _inside_tracked_tree(path: Path) -> bool:
    """True for a path in the repository that is not under `results/`."""
    try:
        rel = path.resolve().relative_to(ROOT)
    except ValueError:
        return False
    return rel.parts[:1] != ("results",)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", required=True)
    size = parser.add_mutually_exclusive_group(required=True)
    size.add_argument("--arm", choices=sorted(ARM_N))
    size.add_argument("--unregistered-n", type=int,
                      help="a size that is not a registered draw; recorded as such")
    parser.add_argument("--factory-allocation", required=True, choices=ALLOCATIONS)
    parser.add_argument("--worker-allocation", required=True, choices=ALLOCATIONS)
    parser.add_argument("--seed", type=int, default=DRAW_SEED)
    parser.add_argument("--out-dir", default="results/draw")
    args = parser.parse_args(argv)

    n = ARM_N[args.arm] if args.arm else int(args.unregistered_n)
    if args.unregistered_n is not None and n in REGISTERED_N:
        print(f"REFUSING: {n} is a registered size; say --arm {REGISTERED_N[n]}.",
              file=sys.stderr)
        return 2
    out_dir = ROOT / args.out_dir
    if _inside_tracked_tree(out_dir):
        print("REFUSING: a drawn manifest names factories and workers. Inside the repository "
              "it goes under results/, which is gitignored, and nowhere else.", file=sys.stderr)
        return 2
    manifest_path = ROOT / args.manifest
    if not manifest_path.exists():
        print(f"REFUSING: no manifest at {manifest_path}. The draw is over the whole-corpus "
              "manifest, which is an index read and needs the dataset terms accepted "
              "(docs/BLOCKED.md).", file=sys.stderr)
        return 2

    raw = manifest_path.read_bytes()
    rows = [MetadataRow(**json.loads(line)) for line in raw.decode().splitlines() if line.strip()]
    try:
        draw = stratified_draw(rows, n=n, seed=args.seed,
                               factory_allocation=args.factory_allocation,
                               worker_allocation=args.worker_allocation)
    except ValueError as error:
        print(f"REFUSING: {error}", file=sys.stderr)
        return 2
    summary = draw.summary

    if not summary.clears_floor:
        print("FAIL  the draw does not clear the D019 floor; nothing was written:")
        for reason in summary.floor_failures:
            print(f"  - {reason}")
        return 1

    label = f"arm_{summary.arm.lower()}" if summary.arm else f"unregistered_{n}"
    body = "".join(json.dumps(asdict(row), sort_keys=True) + "\n" for row in draw.rows)
    out_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_text(out_dir / f"clips_{label}.jsonl", body)
    record = {
        "what_this_is": "how the main draw was made; corpus-level counts only",
        "registered": summary.registered,
        **asdict(summary),
        "decoded_frames": 2 * summary.planned_samples,
        "drawn_hours": summary.drawn_duration_s / 3600.0,
        "manifest_sha256": hashlib.sha256(raw).hexdigest(),
        "draw_sha256": hashlib.sha256(body.encode()).hexdigest(),
        "floor": "docs/DECISIONS.md#d019",
    }
    atomic_write_text(out_dir / f"draw_{label}.json",
                      json.dumps(record, indent=2, sort_keys=True) + "\n")

    print(f"PASS  drew {summary.n_drawn} clips under seed {summary.seed}, "
          f"factories {summary.factory_allocation}, workers {summary.worker_allocation}")
    print(f"PASS  the draw clears the D019 floor: {summary.n_factories} factories, "
          f"{summary.n_workers} workers, no site above 40%")
    print(f"  {record['drawn_hours']:.1f} hours of video, {summary.planned_samples} samples at "
          f"4 Hz, {record['decoded_frames']} frames decoded")
    if not summary.registered:
        print("  NOT A REGISTERED DRAW: this size is neither arm's, and nothing aggregated "
              "from it is the corpus.")
    print(f"  wrote {args.out_dir}/clips_{label}.jsonl and draw_{label}.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
