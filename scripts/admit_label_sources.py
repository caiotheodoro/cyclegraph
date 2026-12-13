#!/usr/bin/env python3
"""Evaluate a synthetic label-source admissibility evidence bundle.

This is pre-measurement custody machinery only. It does not compute H1a agreement, emit
HOLDS/FAILED, select Arm A or Arm B, infer labels, inspect corpus data, or decide the owner's
independent-source question. Its maximum positive status is SEPARATION_POLICY_SATISFIED, and
that status means policy conformance over declared hash-bound lineage, never independence proof.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from artifact_io import atomic_write_text_once  # noqa: E402
from cyclegraph.lsa import canonical_json_bytes, evaluate_bundle_dir  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("bundle", type=Path, help="directory containing bundle.json")
    parser.add_argument("--out", type=Path, required=True, help="write-once verdict JSON path")
    parser.add_argument(
        "--created-utc", required=True,
        help="explicit RFC3339 UTC evaluation timestamp, required for deterministic custody")
    args = parser.parse_args(argv)

    verdict = evaluate_bundle_dir(args.bundle, created_utc=args.created_utc)
    out = args.out if args.out.is_absolute() else ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        atomic_write_text_once(out, canonical_json_bytes(verdict).decode("utf-8"))
    except FileExistsError:
        print(f"REFUSING: verdict output already exists: {out}", file=sys.stderr)
        return 2
    print(f"lsa admissibility: {verdict['status']} (synthetic machinery only; not independence proof)")
    return 0 if verdict["status"] == "SEPARATION_POLICY_SATISFIED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
