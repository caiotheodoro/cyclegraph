#!/usr/bin/env python3
"""H1a: does duty cycle from two label sources agree on the same clips?

`docs/PRE-REGISTRATION.md` H1: *"Duty cycle computed from two different label sources on the
same clips agrees to within 0.05 mean absolute difference"*, falsified on the pilot factory.
Its outcome alone selects the arm of the main draw. Until this script existed the card and
`score_hal.py --aggregate` both read `results/pilot/h1a.json` and nothing wrote it
(`docs/DECISIONS.md` D092).

Two label files, one per source, over the clips of one manifest at the 4 Hz instants. A clip
counts only if **both** sources scored it `ok`; `exposure/duty.py`'s `agreement` refuses an
empty pairing rather than returning a passing zero.

It refuses, writing `UNTESTED` with the reason and never a verdict, when:

- the two files name the same label source (a source agrees with itself);
- either file lacks a row for a sampled instant of a clip in the manifest (the gate is
  registered on the pilot and is not computed from part of it, D064, D067).

What this cannot do is make the statistic mean more than it does. A labeller that knows
nothing about any clip can pass it when clips differ little
(`results/h1a_null_control.json`, D088), and it assumes the second source is the better one
(`docs/BLOCKED.md`).

Reports pass or fail. Values stay in `results/pilot/` (D018).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from cyclegraph.corpus.manifest import MetadataRow, clip_refs  # noqa: E402
from cyclegraph.corpus.sampling import sample_times  # noqa: E402
from cyclegraph.exposure.duty import (  # noqa: E402
    H1A_LABEL_SOURCE_MAD,
    agreement,
    duty_cycle_estimate,
)
from cyclegraph.models import ClipRef, DutyCycleEstimate  # noqa: E402
from cyclegraph.signal.stores import JsonlLabelStore  # noqa: E402

from artifact_io import atomic_write_text  # noqa: E402

PILOT_REV = "3e5f87c88c54ce8343865d8e2a8c171f18385a05"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _covered(path: Path, refs: list[ClipRef]) -> bool:
    """Does the file hold a row for every sampled instant of every clip? A row that says
    "unreadable" is a row; an absent one means the labeller has not finished."""
    seen: dict[str, set[float]] = {}
    for line in path.read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            seen.setdefault(row["clip_id"], set()).add(round(float(row["t_s"]), 4))
    return all({round(t, 4) for t in sample_times(c.duration_s)} <= seen.get(c.clip_id, set())
               for c in refs)


def _estimates(store: JsonlLabelStore, refs: list[ClipRef]) -> list[DutyCycleEstimate]:
    return [duty_cycle_estimate(
        clip, [store.label(clip.clip_id, t).manipulation for t in sample_times(clip.duration_s)],
        label_source=store.provenance.label_source) for clip in refs]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", default="results/pilot/clips_factory_001.jsonl")
    parser.add_argument("--labels", default="results/pilot/labels.jsonl",
                        help="the labeller under test (the probe, on the pilot)")
    parser.add_argument("--reference-labels", default="results/pilot/labels_judge.jsonl",
                        help="the second source (the judge, on the pilot)")
    parser.add_argument("--corpus-rev", default=PILOT_REV)
    parser.add_argument("--out", default="results/pilot/h1a.json")
    args = parser.parse_args(argv)

    manifest, out = ROOT / args.manifest, ROOT / args.out
    paths = (ROOT / args.labels, ROOT / args.reference_labels)
    missing = [str(p) for p in (manifest, *paths) if not p.exists()]
    if missing:
        print("REFUSING: H1a compares two label files over one manifest.", file=sys.stderr)
        for path in missing:
            print(f"  missing: {path}", file=sys.stderr)
        return 2

    rows = [MetadataRow(**json.loads(line))
            for line in manifest.read_text().splitlines() if line.strip()]
    refs = clip_refs(rows, corpus_rev=args.corpus_rev)
    stores = [JsonlLabelStore.from_path(p) for p in paths]
    sources = [s.provenance.label_source for s in stores]
    provenance = {
        "threshold_mad": H1A_LABEL_SOURCE_MAD, "label_sources": sources,
        "label_revs": [s.provenance.label_rev for s in stores],
        "manifest_sha256": _sha256(manifest),
        "labels_sha256": [_sha256(p) for p in paths], "corpus_rev": args.corpus_rev,
    }
    out.parent.mkdir(parents=True, exist_ok=True)

    def untested(reason: str) -> int:
        atomic_write_text(out, json.dumps({"claim": "H1a", "status": "UNTESTED",
                                           "reason": reason, **provenance}, indent=2) + "\n")
        print(f"  NOT EVALUABLE  H1a: {reason}")
        return 1

    if sources[0] == sources[1]:
        return untested(f"both files are {sources[0]} labels; H1a is agreement between two "
                        "different label sources, and a source agrees with itself")
    for path, source in zip(paths, sources, strict=True):
        if not _covered(path, refs):
            return untested(f"the {source} labels do not cover every sampled instant of every "
                            "clip in the manifest; H1a is pre-registered on the pilot and is "
                            "not computed from part of it")

    left, right = (_estimates(store, refs) for store in stores)
    try:
        result = agreement(left, right, threshold=H1A_LABEL_SOURCE_MAD)
    except ValueError as error:
        return untested(str(error))

    atomic_write_text(out, json.dumps({
        "claim": "H1a", "status": "HOLDS" if result.holds else "FAILED",
        "n_pairs": result.n_pairs, "clips_in_manifest": len(refs),
        "mean_absolute_difference": result.mean_absolute_difference,
        "max_absolute_difference": result.max_absolute_difference,
        "holds": result.holds, **provenance,
        "note": ("Per-clip duty cycle from two label sources at the same 4 Hz instants; a clip "
                 "counts only if both sources scored it ok. Passing this does not show the "
                 "labeller is informative (results/h1a_null_control.json)."),
    }, indent=2) + "\n")
    print(f"pilot gates (values stay in {Path(args.out).parent}, D018):")
    print(f"  {'PASS' if result.holds else 'FAIL'}  H1a: duty cycle from two label sources "
          f"agrees within the pre-registered {H1A_LABEL_SOURCE_MAD} mean absolute difference")
    return 0 if result.holds else 1


if __name__ == "__main__":
    raise SystemExit(main())
