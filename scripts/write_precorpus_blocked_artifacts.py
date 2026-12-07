#!/usr/bin/env python3
"""Write the only lawful human-label validation artifacts under current resources.

Independent H1a labels and qualified blinded ergonomist raters are unavailable. This script
therefore writes explicit INFEASIBLE artifacts. It has no path that fabricates labels or reads
private evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


def provenance(script: Path) -> dict[str, object]:
    return {
        "implementation": str(script.relative_to(ROOT)),
        "implementation_sha256": sha256_file(script),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "dependency_versions": {
            "numpy": package_version("numpy"),
            "pydantic": package_version("pydantic"),
            "scipy": package_version("scipy"),
        },
        "repository_commit_at_generation": git_head(),
        "corpus_exposure_values_read": 0,
        "paid_labels_or_apis_used": 0,
        "private_data_inspected": 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "results")
    args = parser.parse_args()
    now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    design = ROOT / "docs" / "PRECORPUS-DESIGNFIX.md"
    design_hash = sha256_file(design)
    base: dict[str, object] = {
        "generated": now,
        "design_document_sha256": design_hash,
        "canonical_json": "json:utf8:sort-keys:compact-separators",
        "provenance": provenance(Path(__file__).resolve()),
    }
    freeze: dict[str, object] = {
        "schema": "cyclegraph.validation_freeze/v2",
        "design_version": "precorpus-designfix-1.1",
        "status": "OWNER_AMENDMENT_TEXT_WRITTEN_NOT_ADOPTED",
        "frozen_at_utc": now,
        "design_sha256": design_hash,
        "corpus_rev": None,
        "seeds": {"allocation": 777, "bootstrap": 777, "simulation": 777},
        "registered_preregistration_changed": False,
        "posthoc_estimators_only": ["H4M", "H5M"],
        "ordering_evidence_limitation": (
            "the amendment text, this freeze artifact and validation output are committed "
            "together in the corrective round; self-generated timestamps and hashes are "
            "consistency evidence only and cannot prove amendment-before-output ordering "
            "inside one commit"
        ),
        **base,
    }
    h1a: dict[str, object] = {
        "schema": "cyclegraph.h1a_independent_validation/v2",
        "claim": "H1A_REFERENCE_ACCURACY_POSTHOC",
        "status": "INFEASIBLE",
        "registered_h1a_interchangeability_claimed": False,
        "reason": (
            "independent blinded human reference labels, a frozen temporal-alignment interface, "
            "and a sufficient independent validation sample are unavailable; fabricating or "
            "substituting labels is forbidden"
        ),
        "statistics": None,
        "n_clips": None,
        "comparator": None,
        "pilot_gate": True,
        "private_evidence_commitment": None,
        "private_evidence_commitment_reason": (
            "bare low-entropy private-evidence hashes are forbidden; no private evidence exists"
        ),
        **base,
    }
    construct: dict[str, object] = {
        "schema": "cyclegraph.construct_validation/v2",
        "status": "CONSTRUCT_VALIDATION_INFEASIBLE",
        "reason": (
            "two independent qualified ergonomist raters, lawful multi-factory validation access, "
            "and a frozen secure human-review workflow are unavailable"
        ),
        "n_clips": None,
        "n_workers": None,
        "n_factories_at_least": 5,
        "statistics": None,
        "public_kitchen_labels_accepted_as_substitute": False,
        "human_review_controls_required_before_labels": [
            "temporal alignment rule", "inter-rater reliability gate", "adjudication rule",
            "confidentiality undertaking", "access logging", "retention and deletion rule",
            "incident handling", "no redistribution",
        ],
        **base,
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    outputs: dict[str, dict[str, object]] = {
        "precorpus_validation_freeze.json": freeze,
        "h1a_independent_validation.json": h1a,
        "construct_validation.json": construct,
    }
    for name, record in outputs.items():
        (args.out_dir / name).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
        print(f"wrote {args.out_dir / name}: {record['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
