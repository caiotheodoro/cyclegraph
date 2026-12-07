#!/usr/bin/env python3
"""Validate lawful pre-corpus probability allocation on a synthetic frame.

The default input is generated locally and is not the corpus. A real manifest may be supplied
only as metadata rows; this script still reads no video, labels or exposure values. Its public
output is aggregate-only; sampled rows and worker allocations are never written.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from cyclegraph.corpus.manifest import MetadataRow
from cyclegraph.corpus.probability import (
    InfeasibleProbabilityDesign,
    arm_b_design_status,
    sample_arm_a,
)


def package_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "not-installed"


def git_head() -> str:
    proc = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False,
    )
    return proc.stdout.strip() if proc.returncode == 0 else "unknown"


def synthetic_frame(seed: int = 20261207, factories: int = 8) -> list[MetadataRow]:
    """A small unbalanced frame. Names are synthetic and never enter the public artifact."""
    rng = random.Random(seed)
    rows: list[MetadataRow] = []
    for f in range(factories):
        for w in range(rng.choice((4, 7, 11))):
            for c in range(rng.choice((1, 2, 5, 12, 30))):
                rows.append(MetadataRow(
                    factory_id=f"sf{f}", worker_id=f"sw{w}", clip_index=c,
                    shard="synthetic.tar", byte_start=1, byte_end=2,
                    duration_s=rng.uniform(70.0, 240.0), fps=30.0,
                    width=1920, height=1080, codec="h265"))
    return rows


def read_manifest(path: Path) -> list[MetadataRow]:
    rows: list[MetadataRow] = []
    for line in path.read_text().splitlines():
        if line.strip():
            rows.append(MetadataRow(**json.loads(line)))
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=None,
                        help="metadata-only JSONL; omit for the synthetic validation frame")
    parser.add_argument("--clips", type=int, default=240)
    parser.add_argument("--seed", type=int, default=777)
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "allocation_audit_synthetic.json")
    args = parser.parse_args(argv)

    rows = read_manifest(args.manifest) if args.manifest else synthetic_frame()
    input_kind = "metadata_manifest_no_exposure_read" if args.manifest else "synthetic_frame"
    design_doc = ROOT / "docs" / "PRECORPUS-DESIGNFIX.md"
    record: dict[str, object]
    try:
        allocation, sampled = sample_arm_a(rows, total_clips=args.clips, seed=args.seed)
    except InfeasibleProbabilityDesign as exc:
        record = {
            "schema": "cyclegraph.allocation_audit/v2",
            "status": "INFEASIBLE",
            "reason": "positive inclusion for every eligible worker does not fit the requested size",
            "detail": str(exc),
            "input_kind": input_kind,
        }
    else:
        exact = all(0.0 < r.inclusion_probability <= 1.0 for r in sampled)
        weight_exact = all(abs(r.design_weight * r.inclusion_probability - 1.0) < 1e-12 for r in sampled)
        record = allocation.audit(arm="A", corpus_rev="synthetic" if not args.manifest else "metadata-only")
        record.update({
            "input_kind": input_kind,
            "sampled_rows": len(sampled),
            "exact_probability_product_identity": weight_exact,
            "all_probabilities_positive": exact,
            "arm_b": arm_b_design_status(),
            "design_document_sha256": _file_sha256(design_doc),
            "provenance": {
                "implementation": "scripts/validate_probability_design.py",
                "implementation_sha256": _file_sha256(Path(__file__)),
                "corpus_probability_sha256": _file_sha256(ROOT / "src" / "cyclegraph" / "corpus" / "probability.py"),
                "python": platform.python_version(),
                "platform": platform.platform(),
                "dependency_versions": {
                    "numpy": package_version("numpy"),
                    "pydantic": package_version("pydantic"),
                    "scipy": package_version("scipy"),
                },
                "repository_commit_at_generation": git_head(),
                "ordering_evidence_limitation": (
                    "the freeze artifact and validation outputs are committed together in "
                    "the corrective round; hashes and self-generated timestamps cannot prove "
                    "amendment-before-output ordering inside one commit"
                ),
                "corpus_exposure_values_read": 0,
                "paid_labels_or_apis_used": 0,
                "private_data_inspected": 0,
            },
        })
        if not (exact and weight_exact and record["probabilities_computable"]):
            record["status"] = "FAIL"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    print(f"wrote {args.out}: {record['status']}")
    return 0 if record["status"] == "PASS" else 1


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
