#!/usr/bin/env python3
"""Build the committed synthetic label-source admissibility fixture bundle.

The fixture is deterministic machinery evidence only. Every frame, label, custodian, hash and
timestamp is synthetic; nothing here is a corpus label, a human label, an H1a outcome, or a
scientific result.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from artifact_io import atomic_write_bytes  # noqa: E402
from cyclegraph.lsa import (  # noqa: E402
    ASSURANCE_LIMIT,
    DEFAULT_FORBIDDEN_EDGE_TYPES,
    JsonObject,
    JsonValue,
    canonical_json_bytes,
    sha256_bytes,
)

OUT = ROOT / "tests" / "fixtures" / "lsa" / "valid_separation"
T0 = "2026-01-01T00:00:00Z"
T1 = "2026-01-01T00:01:00Z"
T2 = "2026-01-01T00:02:00Z"
T3 = "2026-01-01T00:03:00Z"
T4 = "2026-01-01T00:04:00Z"


def write_obj(path: Path, obj: JsonObject) -> str:
    data = canonical_json_bytes(obj)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(path, data)
    return sha256_bytes(data)


def write_rows(path: Path, rows: list[JsonObject]) -> str:
    data = b"".join(canonical_json_bytes(row) for row in rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(path, data)
    return sha256_bytes(data)


def key_hash(clip_id: str, sample_index: int) -> str:
    return sha256_bytes(f"{clip_id}\x1f{sample_index}".encode("utf-8"))


def build(out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    samples: list[JsonObject] = [
        {"clip_id": "synthetic-clip-a", "sample_index": 0, "t_s": "0.0000"},
        {"clip_id": "synthetic-clip-a", "sample_index": 1, "t_s": "0.2500"},
        {"clip_id": "synthetic-clip-b", "sample_index": 0, "t_s": "0.0000"},
        {"clip_id": "synthetic-clip-b", "sample_index": 1, "t_s": "0.2500"},
    ]
    sample_plan: JsonObject = {
        "object_type": "FrozenSamplePlan",
        "schema_rev": "lsa/v0-synthetic",
        "sample_plan_id": "sample-plan-synthetic-v0",
        "created_utc": T0,
        "status_scope": "synthetic_machinery_only",
        "samples": cast(JsonValue, samples),
    }
    sample_plan_sha = write_obj(out / "sample_plan.json", sample_plan)
    sample_order_sha = sha256_bytes(canonical_json_bytes(cast(JsonValue, samples)))

    policy: JsonObject = {
        "object_type": "AdmissibilityPolicy",
        "schema_rev": "lsa/v0-synthetic",
        "policy_id": "policy-synthetic-separation-v0",
        "created_utc": T0,
        "status_scope": "synthetic_machinery_only",
        "roles_required": ["reference", "candidate"],
        "forbidden_edge_types": cast(JsonValue, list(DEFAULT_FORBIDDEN_EDGE_TYPES)),
        "required_object_types": [
            "SourceRoleDeclaration", "FrozenInputManifest", "DependencyLedger",
            "CustodyAttestation", "ProductionRunManifest", "LabelBatchManifest",
        ],
        "parser_profile": "lsa-canonical-json/v0",
        "coverage_rule": "exact_sample_plan_order_and_coverage",
        "proof_class": "policy_conformance_not_independence",
    }
    write_obj(out / "policy.json", policy)

    frames_sha = sha256_bytes(b"synthetic frame fixture bytes v0\n")
    preprocess_sha = sha256_bytes(b"synthetic preprocessing config v0\n")
    input_artifacts: list[JsonObject] = [
        {
            "artifact_id": "artifact-shared-synthetic-frames",
            "sha256": frames_sha,
            "kind": "synthetic_frames",
            "mutable": False,
        },
        {
            "artifact_id": "artifact-shared-sample-plan",
            "sha256": sample_plan_sha,
            "kind": "sample_plan",
            "mutable": False,
        },
        {
            "artifact_id": "artifact-shared-preprocessing",
            "sha256": preprocess_sha,
            "kind": "preprocessing_config",
            "mutable": False,
        },
    ]

    role_specs: dict[str, tuple[str, str, str]] = {
        "reference": ("reference", "lane-reference-synthetic", "custodian-reference-synthetic"),
        "candidate": ("candidate", "lane-candidate-synthetic", "custodian-candidate-synthetic"),
    }
    bundle_roles: dict[str, JsonObject] = {}
    for role, (_, lane, custodian) in role_specs.items():
        rows: list[JsonObject] = []
        for index, sample in enumerate(samples):
            rows.append({
                "row_index": index,
                "clip_id": sample["clip_id"],
                "sample_index": sample["sample_index"],
                "t_s": sample["t_s"],
                # Deterministic synthetic pattern; unlike roles still label the same frozen inputs.
                "manipulation": (index + (0 if role == "reference" else 1)) % 3 != 2,
            })
        rows_path = out / role / "rows.jsonl"
        rows_sha = write_rows(rows_path, rows)

        frozen: JsonObject = {
            "object_type": "FrozenInputManifest",
            "schema_rev": "lsa/v0-synthetic",
            "manifest_id": f"frozen-inputs-{role}-synthetic-v0",
            "created_utc": T0,
            "sealed_utc": T1,
            "sample_plan_id": "sample-plan-synthetic-v0",
            "sample_plan_sha256": sample_plan_sha,
            "sample_order_sha256": sample_order_sha,
            "input_artifacts": cast(JsonValue, input_artifacts),
            "preprocessing_sha256": preprocess_sha,
            "shared_input_artifact_ids": [
                "artifact-shared-synthetic-frames",
                "artifact-shared-sample-plan",
                "artifact-shared-preprocessing",
            ],
            "status_scope": "synthetic_machinery_only",
        }
        frozen_sha = write_obj(out / role / "frozen_input_manifest.json", frozen)

        first_hash = key_hash("synthetic-clip-a", 0)
        last_hash = key_hash("synthetic-clip-b", 1)
        batch: JsonObject = {
            "object_type": "LabelBatchManifest",
            "schema_rev": "lsa/v0-synthetic",
            "batch_id": f"label-batch-{role}-synthetic-v0",
            "role_id": role,
            "rows_sha256": rows_sha,
            "canonicalization_profile": "lsa-canonical-jsonl/v0",
            "row_count": len(rows),
            "sample_plan_sha256": sample_plan_sha,
            "first_row_key_sha256": first_hash,
            "last_row_key_sha256": last_hash,
            "coverage_status": "complete",
            "duplicate_row_scan_status": "passed",
            "serialization_scan_status": "passed",
            "schema_scan_status": "passed",
            "sealed_utc": T3,
            "status_scope": "synthetic_machinery_only",
        }
        batch_sha = write_obj(out / role / "label_batch_manifest.json", batch)

        ledger_artifacts: list[JsonObject] = [
            {
                "artifact_id": "artifact-shared-synthetic-frames",
                "sha256": frames_sha,
                "producer_role": "shared",
                "output_derived": False,
                "kind": "synthetic_frames",
            },
            {
                "artifact_id": "artifact-shared-sample-plan",
                "sha256": sample_plan_sha,
                "producer_role": "shared",
                "output_derived": False,
                "kind": "sample_plan",
            },
            {
                "artifact_id": "artifact-shared-preprocessing",
                "sha256": preprocess_sha,
                "producer_role": "shared",
                "output_derived": False,
                "kind": "preprocessing_config",
            },
            {
                "artifact_id": f"artifact-{role}-label-rows",
                "sha256": rows_sha,
                "producer_role": role,
                "output_derived": True,
                "kind": "label_rows",
            },
        ]
        edges: list[JsonObject] = []
        for parent, edge_type in (
            ("artifact-shared-synthetic-frames", "raw_input"),
            ("artifact-shared-sample-plan", "sample_plan"),
            ("artifact-shared-preprocessing", "raw_input"),
        ):
            parent_hash = {
                "artifact-shared-synthetic-frames": frames_sha,
                "artifact-shared-sample-plan": sample_plan_sha,
                "artifact-shared-preprocessing": preprocess_sha,
            }[parent]
            edges.append({
                "parent_artifact_id": parent,
                "parent_sha256": parent_hash,
                "child_artifact_id": f"artifact-{role}-label-rows",
                "child_sha256": rows_sha,
                "edge_type": edge_type,
                "introduced_at_stage": "synthetic_production",
                "custody_lane_id": lane,
            })
        ledger: JsonObject = {
            "object_type": "DependencyLedger",
            "schema_rev": "lsa/v0-synthetic",
            "ledger_id": f"dependency-ledger-{role}-synthetic-v0",
            "role_id": role,
            "created_utc": T1,
            "artifacts": cast(JsonValue, ledger_artifacts),
            "edges": cast(JsonValue, edges),
            "status_scope": "synthetic_machinery_only",
        }
        write_obj(out / role / "dependency_ledger.json", ledger)

        production: JsonObject = {
            "object_type": "ProductionRunManifest",
            "schema_rev": "lsa/v0-synthetic",
            "run_id": f"production-run-{role}-synthetic-v0",
            "role_id": role,
            "lane_id": lane,
            "input_manifest_id": f"frozen-inputs-{role}-synthetic-v0",
            "input_manifest_sha256": frozen_sha,
            "start_utc": T1,
            "end_utc": T2,
            "output_batch_manifest_id": f"label-batch-{role}-synthetic-v0",
            "output_batch_manifest_sha256": batch_sha,
            "output_rows_sha256": rows_sha,
            "code_identity": "synthetic-fixture-generator-v0",
            "cross_lane_reads": [],
            "agreement_metrics_read": False,
            "other_role_output_read": False,
            "selection_or_threshold_updated_after_output_seen": False,
            "status_scope": "synthetic_machinery_only",
        }
        write_obj(out / role / "production_run_manifest.json", production)

        custody: JsonObject = {
            "object_type": "CustodyAttestation",
            "schema_rev": "lsa/v0-synthetic",
            "attestation_id": f"custody-{role}-synthetic-v0",
            "lane_id": lane,
            "custodian_id": custodian,
            "lane_created_before_utc": T0,
            "lane_sealed_after_utc": T4,
            "read_set_hashes": [frames_sha, sample_plan_sha, preprocess_sha],
            "write_set_hashes": [rows_sha],
            "forbidden_read_declaration": {
                "agreement_metrics": False,
                "other_role_output": False,
                "shared_mutable_cache": False,
            },
            "shared_mutable_cache_used": False,
            "witness_count": 0,
            "attestation_class": "self_attested",
            "assurance_limit": ASSURANCE_LIMIT,
            "status_scope": "synthetic_machinery_only",
        }
        write_obj(out / role / "custody_attestation.json", custody)

        declaration: JsonObject = {
            "object_type": "SourceRoleDeclaration",
            "schema_rev": "lsa/v0-synthetic",
            "role_id": role,
            "source_instance_id": f"source-instance-{role}-synthetic-v0",
            "label_source_semantics": "synthetic manipulation label rows for machinery validation only",
            "model_identity": "manual-none",
            "prompt_identity": "none",
            "training_identity": "none",
            "production_lane_id": lane,
            "dependency_ledger_id": f"dependency-ledger-{role}-synthetic-v0",
            "custody_attestation_ids": [f"custody-{role}-synthetic-v0"],
            "output_manifest_id": f"label-batch-{role}-synthetic-v0",
            "status_scope": "synthetic_machinery_only",
        }
        write_obj(out / role / "role_declaration.json", declaration)
        bundle_roles[role] = {
            "role_declaration": f"{role}/role_declaration.json",
            "frozen_input_manifest": f"{role}/frozen_input_manifest.json",
            "dependency_ledger": f"{role}/dependency_ledger.json",
            "custody_attestations": cast(JsonValue, [f"{role}/custody_attestation.json"]),
            "production_run_manifest": f"{role}/production_run_manifest.json",
            "label_batch_manifest": f"{role}/label_batch_manifest.json",
            "label_rows": f"{role}/rows.jsonl",
        }

    bundle: JsonObject = {
        "object_type": "LsaEvidenceBundle",
        "schema_rev": "lsa/v0-synthetic",
        "bundle_id": "bundle-synthetic-valid-separation-v0",
        "created_utc": T4,
        "status_scope": "synthetic_machinery_only",
        "policy": "policy.json",
        "sample_plan": "sample_plan.json",
        "reference": bundle_roles["reference"],
        "candidate": bundle_roles["candidate"],
    }
    write_obj(out / "bundle.json", bundle)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    build(args.out)
    print(f"wrote deterministic synthetic lsa fixture bundle: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
