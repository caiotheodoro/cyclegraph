"""Every clip in the manifest has exactly the rows its sample plan calls for.

`docs/DECISIONS.md` D043: a worker killed mid-clip leaves rows behind, and a resume that
treats their existence as proof of completion skips past the hole. The labeller's own resume
now checks this, but a resume check is a statement about what the labeller believed while it
ran. This is a statement about the artifact that came out, made by a different piece of code,
and it is what the pilot's completeness claim rests on.

Counts only. `docs/DECISIONS.md` D018 keeps pilot values in `results/`; nothing here prints a
duty cycle, a per-worker figure or a per-factory one. Exits non-zero if any clip is short,
long, absent or unknown to the manifest.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from cyclegraph.corpus.manifest import MetadataRow, clip_refs  # noqa: E402
from cyclegraph.corpus.sampling import sample_times  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
from run_labeller import MixedRateError, rate_of as _rate_of  # noqa: E402


def detection_rows(rows: list[dict[str, object]]) -> list[bool]:
    """Shape inference: a detection row carries a `boxes` list by contract, a label row does
    not. The filename is user-controlled metadata, not evidence about the bytes."""
    return [isinstance(row.get("boxes"), list) for row in rows]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default="results/pilot/clips_factory_001.jsonl")
    parser.add_argument("--labels", default="results/pilot/labels.jsonl")
    parser.add_argument("--corpus-rev",
                        default="3e5f87c88c54ce8343865d8e2a8c171f18385a05")
    parser.add_argument("--fps", type=float, default=None,
                        help="analysis rate the file was written at. Default: inferred from "
                             "the instants. Expectations were computed at 4 Hz regardless, so "
                             "this could not verify an 8 Hz file at all (D070).")
    parser.add_argument("--expect-corpus-rev", action="store_true", default=None,
                        help="require every row to carry corpus_rev. Default: required for a "
                             "labels file, not for detections, which by docs/DECISIONS.md "
                             "D058 carry none and never will. A blanket requirement failed a "
                             "complete and correct artifact (D065).")
    parser.add_argument("--no-expect-corpus-rev", dest="expect_corpus_rev",
                        action="store_false")
    args = parser.parse_args(argv)

    labels = ROOT / args.labels
    if not labels.exists():
        print(f"REFUSING: no labels at {labels}", file=sys.stderr)
        return 2

    rows = [MetadataRow(**json.loads(line))
            for line in (ROOT / args.manifest).read_text().splitlines() if line.strip()]
    refs = clip_refs(rows, corpus_rev=args.corpus_rev)
    # Inferred rather than assumed. `run_labeller.rate_of` derives it from instant spacing,
    # which every row carries; hard-coding 4 Hz meant an 8 Hz file's every clip read as short.
    try:
        rate = args.fps if args.fps is not None else _rate_of(labels)
    except MixedRateError as error:
        print(f"REFUSING: {error}", file=sys.stderr)
        return 2
    if rate is None:
        print(f"REFUSING: cannot determine the analysis rate of {labels}; pass --fps.",
              file=sys.stderr)
        return 2
    print(f"analysis rate: {rate} Hz")
    expected = {c.clip_id: len(sample_times(c.duration_s, fps_sampled=rate)) for c in refs}

    counted: Counter[str] = Counter()
    revisions: set[str] = set()
    without_rev = 0
    artifact_rows: list[dict[str, object]] = []
    for line in labels.read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            artifact_rows.append(row)
            counted[row["clip_id"]] += 1
            if "corpus_rev" in row:
                revisions.add(row["corpus_rev"])
            else:
                without_rev += 1

    short = [c for c, n in expected.items() if counted.get(c, 0) < n]
    over = [c for c, n in expected.items() if counted.get(c, 0) > n]
    missing = [c for c in expected if c not in counted]
    unknown = [c for c in counted if c not in expected]

    print(f"clips in manifest: {len(expected)}")
    print(f"clips with labels: {len(counted)}")
    print(f"rows: {sum(counted.values())} of {sum(expected.values())} planned")
    if without_rev:
        # Detection rows carry no `corpus_rev`. Reporting "1 revision" for a field that is not
        # there would be a check passing on an absent input, which is the shape this file
        # exists to catch elsewhere (`docs/DECISIONS.md` D052).
        print(f"corpus revisions present: NOT RECORDED on {without_rev} rows; "
              f"{len(revisions)} distinct where it is")
    else:
        print(f"corpus revisions present: {len(revisions)}")

    # Detections are the artifact D058 records as carrying no revision; a labels file that
    # lost its provenance still has to fail. Row shape is the evidence, never the filename.
    shapes = detection_rows(artifact_rows)
    if any(shapes) and not all(shapes):
        print("REFUSING: rows mix detection shape (`boxes` list) and label shape; "
              "the artifacts are never pooled", file=sys.stderr)
        return 2
    is_detection = bool(shapes) and all(shapes)
    expect_rev = (args.expect_corpus_rev if args.expect_corpus_rev is not None
                  else not is_detection)
    if without_rev and not expect_rev:
        print("  (no corpus_rev expected on this artifact; D058)")
    ok = True
    for name, group in (("absent", missing), ("short", short), ("over-long", over),
                        ("not in the manifest", unknown)):
        # A clip id is a factory/worker identifier, so the ids themselves are not printed --
        # only how many there are (docs/HANDOFF.md's reporting floor).
        if group:
            ok = False
            print(f"  FAIL  {len(group)} clips {name}")
    if len(revisions) > 1:
        ok = False
        print("  FAIL  rows from more than one corpus revision; they are never pooled")
    elif without_rev and expect_rev:
        # D058 made the printed line honest and left the verdict where it was: a file whose
        # rows carry no `corpus_rev` gave an empty set, `len(...) > 1` was false, and the run
        # passed having checked nothing. An unverifiable provenance is not a verified one.
        ok = False
        print("  FAIL  provenance unverifiable: rows carry no corpus_rev to check (D064)")
    if ok:
        print("  PASS  every clip has exactly the rows its sample plan calls for")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
