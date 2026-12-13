"""Adversarial fixtures for synthetic label-source admissibility machinery.

Every fixture is synthetic machinery evidence. These tests never compute H1a agreement and
never treat separation-policy conformance as independence proof.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest

from cyclegraph.signal.stores import JsonlLabelStore
from cyclegraph.lsa import (
    NO_INDEPENDENCE_LIMITATION,
    PROOF_CLASS,
    JsonObject,
    JsonValue,
    canonical_json_bytes,
    evaluate_bundle_dir,
    parse_json_bytes,
    parse_label_rows_bytes,
    sha256_bytes,
    validate_verdict_object,
    verdict_overclaim_defects,
)

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "lsa" / "valid_separation"
CREATED = "2026-01-01T00:05:00Z"


def copy_fixture(tmp_path: Path) -> Path:
    target = tmp_path / "bundle"
    shutil.copytree(FIXTURE, target)
    return target


def opaque_identifier_digest(value: str) -> str:
    return sha256_bytes(canonical_json_bytes(cast(JsonValue, value)))


def evaluate(path: Path) -> JsonObject:
    return evaluate_bundle_dir(path, created_utc=CREATED)


def status(path: Path) -> str:
    return cast(str, evaluate(path)["status"])


def load_obj(path: Path) -> JsonObject:
    value = parse_json_bytes(path.read_bytes())
    assert isinstance(value, dict)
    return value


def write_obj(path: Path, obj: JsonObject) -> None:
    path.write_bytes(canonical_json_bytes(obj))


def mutate_obj(path: Path, mutate: Callable[[JsonObject], None]) -> None:
    obj = load_obj(path)
    mutate(obj)
    write_obj(path, obj)


def write_rows(path: Path, rows: list[JsonObject]) -> None:
    path.write_bytes(b"".join(canonical_json_bytes(row) for row in rows))


def test_valid_separation_is_positive_but_never_independence_proof(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    verdict = evaluate(bundle)
    assert verdict["status"] == "SEPARATION_POLICY_SATISFIED"
    assert verdict["proof_class"] == PROOF_CLASS
    assert verdict["scientific_effect"] == "none"
    assert verdict["arm_selection_effect"] == "none"
    assert verdict["owner_decision_required"] is True
    assert verdict["limitation"] == NO_INDEPENDENCE_LIMITATION
    reference = cast(JsonObject, verdict["reference"])
    candidate = cast(JsonObject, verdict["candidate"])
    assert reference["attestation_classes"] == ["self_attested"]
    assert candidate["attestation_classes"] == ["self_attested"]
    for role, summary in (("reference", reference), ("candidate", candidate)):
        assert summary["role_declaration_sha256"] == sha256_bytes(
            (bundle / role / "role_declaration.json").read_bytes())
        assert summary["frozen_input_manifest_sha256"] == sha256_bytes(
            (bundle / role / "frozen_input_manifest.json").read_bytes())
        assert summary["production_run_manifest_sha256"] == sha256_bytes(
            (bundle / role / "production_run_manifest.json").read_bytes())
    assert reference["label_batch_manifest_sha256"] != candidate["label_batch_manifest_sha256"]
    assert verdict["object_validation_counts"] == {
        "evidence_objects": 15,
        "reference_rows": 4,
        "candidate_rows": 4,
        "dependency_edges": 6,
        "custody_attestations": 2,
    }
    assert validate_verdict_object(verdict) == []
    assert verdict_overclaim_defects(verdict) == []
    again = evaluate(bundle)
    assert again == verdict


def test_fixture_regeneration_is_deterministic(tmp_path: Path) -> None:
    regenerated = tmp_path / "regenerated"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_lsa_synthetic_fixtures.py"),
         "--out", str(regenerated)],
        cwd=ROOT, check=True, capture_output=True, text=True)
    committed = sorted(path for path in FIXTURE.rglob("*") if path.is_file())
    rebuilt = sorted(path for path in regenerated.rglob("*") if path.is_file())
    assert [str(path.relative_to(FIXTURE)) for path in committed] == [
        str(path.relative_to(regenerated)) for path in rebuilt]
    assert [sha256_bytes(path.read_bytes()) for path in committed] == [
        sha256_bytes(path.read_bytes()) for path in rebuilt]


def _artifact(
    artifact_id: str, sha256: str, producer_role: str, output_derived: bool, kind: str,
) -> JsonObject:
    return {
        "artifact_id": artifact_id,
        "sha256": sha256,
        "producer_role": producer_role,
        "output_derived": output_derived,
        "kind": kind,
    }


def _edge(
    parent: JsonObject, child: JsonObject, edge_type: str, lane: str,
) -> JsonObject:
    return {
        "parent_artifact_id": cast(str, parent["artifact_id"]),
        "parent_sha256": cast(str, parent["sha256"]),
        "child_artifact_id": cast(str, child["artifact_id"]),
        "child_sha256": cast(str, child["sha256"]),
        "edge_type": edge_type,
        "introduced_at_stage": "synthetic_adversarial_mutation",
        "custody_lane_id": lane,
    }


def _declare_frozen_input(bundle: Path, role: str, artifact: JsonObject) -> None:
    """Declare a source artifact as frozen/custody-read so lineage tests isolate contamination."""

    def add_input(frozen: JsonObject) -> None:
        inputs = cast(list[JsonValue], frozen["input_artifacts"])
        inputs.append(cast(JsonValue, {
            "artifact_id": artifact["artifact_id"],
            "sha256": artifact["sha256"],
            "kind": artifact["kind"],
            "mutable": False,
        }))

    _rewrite_frozen(bundle, role, add_input)
    custody_path = bundle / role / "custody_attestation.json"
    custody = load_obj(custody_path)
    reads = cast(list[JsonValue], custody["read_set_hashes"])
    if artifact["sha256"] not in reads:
        reads.append(artifact["sha256"])
    write_obj(custody_path, custody)


def _inject_lineage(bundle: Path, role: str, mode: str) -> None:
    path = bundle / role / "dependency_ledger.json"
    ledger = load_obj(path)
    artifacts = cast(list[JsonValue], ledger["artifacts"])
    edges = cast(list[JsonValue], ledger["edges"])
    other = "candidate" if role == "reference" else "reference"
    lane = f"lane-{role}-synthetic"
    terminal_sha = sha256_bytes((bundle / role / "rows.jsonl").read_bytes())
    terminal = _artifact(f"artifact-{role}-label-rows", terminal_sha, role, True, "label_rows")
    teacher = _artifact(
        f"artifact-{other}-teacher-output", sha256_bytes(f"{other}-teacher".encode()),
        other, True, "label_rows")

    additions: list[JsonObject] = [teacher]
    if mode == "direct":
        additions_edges = [_edge(teacher, terminal, "teacher_response", lane)]
    elif mode == "distillation":
        additions_edges = [_edge(teacher, terminal, "distillation_target", lane)]
    elif mode == "selection":
        additions_edges = [_edge(teacher, terminal, "frame_selection", lane)]
    elif mode == "threshold":
        additions_edges = [_edge(teacher, terminal, "threshold_selection", lane)]
    else:
        intermediate = _artifact(
            f"artifact-{role}-renamed-training-data", sha256_bytes(b"renamed-training"),
            role, False, "intermediate_dataset")
        additions.append(intermediate)
        if mode == "transitive":
            additions_edges = [
                _edge(teacher, intermediate, "training_example", lane),
                _edge(intermediate, terminal, "training_example", lane),
            ]
        elif mode == "weights_only":
            weights = _artifact(
                f"artifact-{role}-student-weights", sha256_bytes(b"student-weights"),
                role, False, "model_weights")
            additions.append(weights)
            additions_edges = [
                _edge(teacher, intermediate, "training_example", lane),
                _edge(intermediate, weights, "training_example", lane),
                _edge(weights, terminal, "training_example", lane),
            ]
        else:
            raise AssertionError(f"unknown lineage mode {mode}")
    artifacts.extend(cast(JsonValue, item) for item in additions)
    edges.extend(cast(JsonValue, item) for item in additions_edges)
    write_obj(path, ledger)
    _declare_frozen_input(bundle, role, teacher)


@pytest.mark.parametrize(
    "mode", ["direct", "distillation", "selection", "transitive", "weights_only", "threshold"])
def test_teacher_student_lineage_is_terminal_even_when_transitive_or_weights_only(
        tmp_path: Path, mode: str) -> None:
    bundle = copy_fixture(tmp_path)
    _inject_lineage(bundle, "candidate", mode)
    verdict = evaluate(bundle)
    assert verdict["status"] == "INADMISSIBLE_CONTAMINATED_LINEAGE"
    assert verdict["reason_codes"] == ["cross_role_output_lineage"]
    assert any("dependency" in cast(str, reason) or "edge" in cast(str, reason)
               for reason in cast(list[JsonValue], verdict["reason_details"]))


def test_reverse_contamination_is_symmetrically_rejected(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    _inject_lineage(bundle, "reference", "transitive")
    assert status(bundle) == "INADMISSIBLE_CONTAMINATED_LINEAGE"


def test_hash_identical_other_role_rows_cannot_be_relabelled_as_own_intermediate(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    ledger_path = bundle / "candidate" / "dependency_ledger.json"
    ledger = load_obj(ledger_path)
    artifacts = cast(list[JsonValue], ledger["artifacts"])
    edges = cast(list[JsonValue], ledger["edges"])
    copied_sha = sha256_bytes((bundle / "reference" / "rows.jsonl").read_bytes())
    terminal = next(
        cast(JsonObject, artifact) for artifact in artifacts
        if cast(JsonObject, artifact)["artifact_id"] == "artifact-candidate-label-rows")
    copied = _artifact(
        "artifact-candidate-relabelled-copy", copied_sha, "candidate", False, "intermediate_dataset")
    artifacts.append(cast(JsonValue, copied))
    edges.append(cast(JsonValue, _edge(copied, terminal, "postprocessing_rule", "lane-candidate-synthetic")))
    write_obj(ledger_path, ledger)
    _declare_frozen_input(bundle, "candidate", copied)
    verdict = evaluate(bundle)
    assert verdict["status"] == "INADMISSIBLE_CONTAMINATED_LINEAGE"
    assert verdict["reason_codes"] == ["cross_role_output_lineage"]


def test_same_lane_custody_is_fail_closed(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)

    def same_lane(obj: JsonObject) -> None:
        if obj["object_type"] == "SourceRoleDeclaration":
            obj["production_lane_id"] = "lane-candidate-synthetic"
        elif obj["object_type"] == "ProductionRunManifest":
            obj["lane_id"] = "lane-candidate-synthetic"
        else:
            obj["lane_id"] = "lane-candidate-synthetic"

    mutate_obj(bundle / "reference" / "role_declaration.json", same_lane)
    mutate_obj(bundle / "reference" / "production_run_manifest.json", same_lane)
    mutate_obj(bundle / "reference" / "custody_attestation.json", same_lane)

    def same_edge_lane(obj: JsonObject) -> None:
        for edge in cast(list[JsonValue], obj["edges"]):
            cast(JsonObject, edge)["custody_lane_id"] = "lane-candidate-synthetic"

    mutate_obj(bundle / "reference" / "dependency_ledger.json", same_edge_lane)
    assert status(bundle) == "INADMISSIBLE_CUSTODY"


def test_cross_lane_read_of_other_role_rows_is_fail_closed(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    reference_rows_sha = sha256_bytes((bundle / "reference" / "rows.jsonl").read_bytes())

    def cross_read(obj: JsonObject) -> None:
        reads = cast(list[JsonValue], obj["read_set_hashes"])
        reads.append(reference_rows_sha)

    mutate_obj(bundle / "candidate" / "custody_attestation.json", cross_read)
    assert status(bundle) == "INADMISSIBLE_CUSTODY"


def test_shared_mutable_cache_is_fail_closed(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)

    def shared_cache(obj: JsonObject) -> None:
        obj["shared_mutable_cache_used"] = True

    mutate_obj(bundle / "candidate" / "custody_attestation.json", shared_cache)
    assert status(bundle) == "INADMISSIBLE_CUSTODY"


def test_agreement_feedback_before_sealing_is_fail_closed(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)

    def feedback(obj: JsonObject) -> None:
        obj["agreement_metrics_read"] = True

    mutate_obj(bundle / "candidate" / "production_run_manifest.json", feedback)
    assert status(bundle) == "INADMISSIBLE_CUSTODY"


def test_post_sealing_row_mutation_is_a_hash_custody_failure(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    rows_path = bundle / "candidate" / "rows.jsonl"
    rows = parse_label_rows_bytes(rows_path.read_bytes())
    rows[0]["manipulation"] = not rows[0]["manipulation"]
    write_rows(rows_path, rows)
    assert status(bundle) == "INADMISSIBLE_HASH_MISMATCH"


def _duplicate_key_bytes(path: Path, needle: bytes, replacement: bytes) -> None:
    data = path.read_bytes()
    assert needle in data
    path.write_bytes(data.replace(needle, replacement, 1))


def test_duplicate_object_member_with_identical_value_is_rejected(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    needle = b'"schema_rev":"lsa/v0-synthetic",'
    _duplicate_key_bytes(
        bundle / "reference" / "role_declaration.json", needle, needle + needle[:-1] + b",")
    assert status(bundle) == "INADMISSIBLE_DUPLICATE_KEY"


def test_duplicate_object_member_with_conflicting_value_is_rejected(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    needle = b'"schema_rev":"lsa/v0-synthetic",'
    replacement = needle + b'"schema_rev":"conflicting",'
    _duplicate_key_bytes(bundle / "reference" / "role_declaration.json", needle, replacement)
    assert status(bundle) == "INADMISSIBLE_DUPLICATE_KEY"


def test_nested_duplicate_object_member_is_rejected_recursively(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    needle = b'"producer_role":"shared"'
    replacement = b'"producer_role":"shared","producer_role":"shared"'
    _duplicate_key_bytes(bundle / "candidate" / "dependency_ledger.json", needle, replacement)
    assert status(bundle) == "INADMISSIBLE_DUPLICATE_KEY"


def test_unknown_and_missing_fields_are_schema_failures(tmp_path: Path) -> None:
    unknown = copy_fixture(tmp_path / "unknown")
    declaration = unknown / "reference" / "role_declaration.json"
    data = declaration.read_bytes()
    declaration.write_bytes(data[:-2] + b',"unexpected":1}\n')
    assert status(unknown) == "INADMISSIBLE_SCHEMA"

    missing = copy_fixture(tmp_path / "missing")

    def drop_output(obj: JsonObject) -> None:
        obj.pop("output_manifest_id")

    mutate_obj(missing / "reference" / "role_declaration.json", drop_output)
    assert status(missing) == "INADMISSIBLE_SCHEMA"


@pytest.mark.parametrize("bad_value", [True, "0", 0.0])
def test_row_type_coercion_is_rejected(tmp_path: Path, bad_value: object) -> None:
    bundle = copy_fixture(tmp_path)
    rows_path = bundle / "candidate" / "rows.jsonl"
    rows = parse_label_rows_bytes(rows_path.read_bytes())
    rows[0]["row_index"] = cast(JsonValue, bad_value)
    write_rows(rows_path, rows)
    assert status(bundle) == "INADMISSIBLE_SCHEMA"


def test_deep_hostile_nesting_fails_closed_without_a_parser_crash(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    path = bundle / "candidate" / "role_declaration.json"
    data = path.read_text()
    nested = "[" * 1500 + "0" + "]" * 1500
    path.write_text(data.replace('{"object_type"', '{"hostile_nested":' + nested + ',"object_type"', 1))
    assert status(bundle) == "INADMISSIBLE_SCHEMA"


def test_hostile_oversized_integer_fails_closed_without_a_serializer_crash(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    path = bundle / "candidate" / "custody_attestation.json"
    data = path.read_bytes()
    oversized_digits = b"9" * 5000
    path.write_bytes(data.replace(b'"witness_count":0', b'"witness_count":' + oversized_digits, 1))
    assert status(bundle) == "INADMISSIBLE_SCHEMA"


def test_nonfinite_bom_and_crlf_inputs_fail_closed(tmp_path: Path) -> None:
    def nonfinite(data: bytes) -> bytes:
        return data.replace(b'"manipulation":true', b'"manipulation":NaN', 1)

    def bom(data: bytes) -> bytes:
        return b"\xef\xbb\xbf" + data

    def crlf(data: bytes) -> bytes:
        return data.replace(b"\n", b"\r\n")

    def non_utf8(data: bytes) -> bytes:
        return data[:-2] + b"\xff\n"

    for name, transform in (
        ("nonfinite", nonfinite), ("bom", bom), ("crlf", crlf), ("non-utf8", non_utf8)
    ):
        bundle = copy_fixture(tmp_path / name)
        rows_path = bundle / "candidate" / "rows.jsonl"
        rows_path.write_bytes(transform(rows_path.read_bytes()))
        assert status(bundle) == "INADMISSIBLE_SCHEMA"


def test_numeric_overflow_rows_fail_closed_with_typed_verdict(tmp_path: Path) -> None:
    for name, needle, replacement in (
        ("extra", b'"manipulation":true', b'"manipulation":true,"probe_overflow":1e999'),
        ("row-index", b'"row_index":0', b'"row_index":1e999'),
    ):
        bundle = copy_fixture(tmp_path / name)
        rows_path = bundle / "candidate" / "rows.jsonl"
        rows_path.write_bytes(rows_path.read_bytes().replace(needle, replacement, 1))
        verdict = evaluate(bundle)
        assert verdict["status"] == "INADMISSIBLE_SCHEMA"
        assert validate_verdict_object(verdict) == []


def test_missing_policy_reference_names_fixed_slot(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    (bundle / "policy.json").unlink()
    verdict = evaluate(bundle)
    assert verdict["status"] == "INCOMPLETE_EVIDENCE"
    assert "missing evidence slot: policy" in cast(list[str], verdict["reason_details"])


def mutate_first_list_object_field(
    obj: JsonObject, list_key: str, field: str, value: JsonValue,
) -> None:
    items = cast(list[JsonValue], obj[list_key])
    item = cast(JsonObject, items[0])
    item[field] = value


def test_unhashable_enum_wrong_types_are_typed_schema_failures(tmp_path: Path) -> None:
    scenarios = (
        ("frozen-kind", "frozen_input_manifest.json", lambda obj: mutate_first_list_object_field(obj, "input_artifacts", "kind", [])),
        ("ledger-producer", "dependency_ledger.json", lambda obj: mutate_first_list_object_field(obj, "artifacts", "producer_role", [])),
        ("ledger-kind", "dependency_ledger.json", lambda obj: mutate_first_list_object_field(obj, "artifacts", "kind", {})),
        ("edge-type", "dependency_ledger.json", lambda obj: mutate_first_list_object_field(obj, "edges", "edge_type", [])),
        ("attestation-class", "custody_attestation.json", lambda obj: obj.__setitem__("attestation_class", {})),
    )
    for name, filename, mutate in scenarios:
        bundle = copy_fixture(tmp_path / name)
        mutate_obj(bundle / "candidate" / filename, mutate)
        verdict = evaluate(bundle)
        assert verdict["status"] == "INADMISSIBLE_SCHEMA", name
        assert validate_verdict_object(verdict) == [], name


def test_verdict_validator_rejects_unhashable_enum_wrong_types(tmp_path: Path) -> None:
    verdict = evaluate(copy_fixture(tmp_path))
    mutations: tuple[tuple[str, JsonValue], ...] = (
        ("status", []),
        ("reason_codes", [[]]),
    )
    for key, value in mutations:
        mutated = dict(verdict)
        mutated[key] = value
        assert validate_verdict_object(mutated)
    mutated = dict(verdict)
    reference = dict(cast(JsonObject, mutated["reference"]))
    reference["attestation_classes"] = cast(JsonValue, [{}])
    mutated["reference"] = reference
    assert validate_verdict_object(mutated)


def test_missing_evidence_file_is_incomplete_not_silent(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    (bundle / "candidate" / "custody_attestation.json").unlink()
    assert status(bundle) == "INCOMPLETE_EVIDENCE"


def test_symlinked_evidence_file_is_refused(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    target = bundle / "candidate" / "custody_attestation.json"
    outside = tmp_path / "outside.json"
    shutil.copyfile(target, outside)
    target.unlink()
    target.symlink_to(outside)
    assert status(bundle) == "INADMISSIBLE_SCHEMA"


def test_role_evidence_object_order_is_exact(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    path = bundle / "bundle.json"
    obj = load_obj(path)
    reference = cast(JsonObject, obj["reference"])
    items = list(reference.items())
    items[0], items[1] = items[1], items[0]
    obj["reference"] = dict(items)
    write_obj(path, obj)
    assert status(bundle) == "INADMISSIBLE_ORDER"


def test_object_member_order_is_exact(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    path = bundle / "reference" / "role_declaration.json"
    obj = load_obj(path)
    items = list(obj.items())
    first = next(index for index, item in enumerate(items) if item[0] == "role_id")
    second = next(index for index, item in enumerate(items) if item[0] == "source_instance_id")
    items[first], items[second] = items[second], items[first]
    path.write_bytes(canonical_json_bytes(dict(items)))
    assert status(bundle) == "INADMISSIBLE_ORDER"


def test_permuted_rows_and_reused_row_index_are_order_failures(tmp_path: Path) -> None:
    permuted = copy_fixture(tmp_path / "permuted")
    rows_path = permuted / "candidate" / "rows.jsonl"
    lines = rows_path.read_bytes().splitlines(keepends=True)
    lines[0], lines[1] = lines[1], lines[0]
    rows_path.write_bytes(b"".join(lines))
    assert status(permuted) == "INADMISSIBLE_ORDER"

    reused = copy_fixture(tmp_path / "reused")
    reused_path = reused / "candidate" / "rows.jsonl"
    rows = parse_label_rows_bytes(reused_path.read_bytes())
    rows[1]["row_index"] = 0
    write_rows(reused_path, rows)
    assert status(reused) == "INADMISSIBLE_ORDER"


def test_missing_and_extra_rows_are_coverage_failures(tmp_path: Path) -> None:
    missing = copy_fixture(tmp_path / "missing-row")
    missing_path = missing / "candidate" / "rows.jsonl"
    missing_path.write_bytes(b"".join(missing_path.read_bytes().splitlines(keepends=True)[:-1]))
    assert status(missing) == "INADMISSIBLE_COVERAGE"

    extra = copy_fixture(tmp_path / "extra-row")
    extra_path = extra / "candidate" / "rows.jsonl"
    rows = parse_label_rows_bytes(extra_path.read_bytes())
    rows.append({
        "row_index": 4,
        "clip_id": "synthetic-clip-foreign",
        "sample_index": 0,
        "t_s": "0.0000",
        "manipulation": False,
    })
    write_rows(extra_path, rows)
    assert status(extra) == "INADMISSIBLE_COVERAGE"


def test_dependency_cycle_is_fail_closed(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    path = bundle / "candidate" / "dependency_ledger.json"
    ledger = load_obj(path)
    artifacts = cast(list[JsonValue], ledger["artifacts"])
    by_id = {
        cast(str, cast(JsonObject, artifact)["artifact_id"]): cast(JsonObject, artifact)
        for artifact in artifacts
    }
    raw = by_id["artifact-shared-synthetic-frames"]
    terminal = by_id["artifact-candidate-label-rows"]
    edges = cast(list[JsonValue], ledger["edges"])
    edges.append(_edge(terminal, raw, "raw_input", "lane-candidate-synthetic"))
    write_obj(path, ledger)
    assert status(bundle) == "INADMISSIBLE_DEPENDENCY"


def _insert_linear_dependency_chain(bundle: Path, role: str, depth: int) -> None:
    """Replace one input edge with an exact schema-conformant synthetic artifact chain."""
    path = bundle / role / "dependency_ledger.json"
    ledger = load_obj(path)
    artifacts = cast(list[JsonValue], ledger["artifacts"])
    edges = cast(list[JsonValue], ledger["edges"])
    lane = f"lane-{role}-synthetic"
    raw_id = "artifact-shared-synthetic-frames"
    terminal_id = f"artifact-{role}-label-rows"
    raw_index = next(
        index for index, edge_value in enumerate(edges)
        if cast(JsonObject, edge_value)["parent_artifact_id"] == raw_id
        and cast(JsonObject, edge_value)["child_artifact_id"] == terminal_id
    )
    edges.pop(raw_index)
    by_id = {
        cast(str, cast(JsonObject, artifact)["artifact_id"]): cast(JsonObject, artifact)
        for artifact in artifacts
    }
    parent = by_id[raw_id]
    terminal = by_id[terminal_id]
    for index in range(depth):
        artifact = _artifact(
            f"artifact-{role}-linear-depth-{index:04d}",
            sha256_bytes(f"{role}-linear-depth-{index}".encode("utf-8")),
            role,
            False,
            "intermediate_dataset",
        )
        artifacts.append(cast(JsonValue, artifact))
        edges.append(cast(JsonValue, _edge(parent, artifact, "raw_input", lane)))
        parent = artifact
    edges.append(cast(JsonValue, _edge(parent, terminal, "raw_input", lane)))
    write_obj(path, ledger)


def _insert_ledger_only_raw_inputs(bundle: Path, role: str, suffixes: tuple[str, ...]) -> None:
    path = bundle / role / "dependency_ledger.json"
    ledger = load_obj(path)
    artifacts = cast(list[JsonValue], ledger["artifacts"])
    edges = cast(list[JsonValue], ledger["edges"])
    by_id = {
        cast(str, cast(JsonObject, artifact)["artifact_id"]): cast(JsonObject, artifact)
        for artifact in artifacts
    }
    terminal = by_id[f"artifact-{role}-label-rows"]
    lane = f"lane-{role}-synthetic"
    for suffix in suffixes:
        artifact = _artifact(
            f"artifact-{role}-ledger-only-{suffix}",
            sha256_bytes(f"{role}-{suffix}".encode()),
            role,
            False,
            "synthetic_frames",
        )
        artifacts.append(cast(JsonValue, artifact))
        edges.append(cast(JsonValue, _edge(artifact, terminal, "raw_input", lane)))
    write_obj(path, ledger)


def _cli_verdict_bytes_with_hash_seed(bundle: Path, out: Path, hash_seed: str) -> bytes:
    env = dict(os.environ, PYTHONHASHSEED=hash_seed)
    result = subprocess.run(
        [
            sys.executable, str(ROOT / "scripts" / "admit_label_sources.py"), str(bundle),
            "--out", str(out), "--created-utc", CREATED,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        env=env,
        timeout=30,
    )
    assert result.returncode in {0, 1}, result.stderr
    assert out.exists(), result.stderr
    return out.read_bytes()


def test_multi_defect_failure_verdict_is_deterministic_across_hash_seeds(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    _insert_ledger_only_raw_inputs(bundle, "candidate", ("alpha", "beta", "gamma", "delta"))
    outputs = [
        _cli_verdict_bytes_with_hash_seed(bundle, tmp_path / f"verdict-{seed}.json", seed)
        for seed in ("1", "2", "3")
    ]
    assert len(set(outputs)) == 1
    verdict = load_obj(tmp_path / "verdict-1.json")
    assert verdict["status"] == "INADMISSIBLE_DEPENDENCY"
    assert validate_verdict_object(verdict) == []


def test_shared_hash_mismatch_failure_verdict_is_deterministic_across_hash_seeds(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    for role in ("reference", "candidate"):
        path = bundle / role / "dependency_ledger.json"
        ledger = load_obj(path)
        artifacts = cast(list[JsonValue], ledger["artifacts"])
        for suffix in ("alpha", "beta", "gamma", "delta"):
            artifacts.append(cast(JsonValue, _artifact(
                f"artifact-shared-mismatch-{suffix}",
                sha256_bytes(f"{role}-{suffix}".encode()),
                "shared",
                False,
                "synthetic_frames",
            )))
        write_obj(path, ledger)
    outputs = [
        _cli_verdict_bytes_with_hash_seed(bundle, tmp_path / f"shared-verdict-{seed}.json", seed)
        for seed in ("1", "2", "3")
    ]
    assert len(set(outputs)) == 1
    verdict = load_obj(tmp_path / "shared-verdict-1.json")
    assert verdict["status"] == "INADMISSIBLE_DEPENDENCY"
    assert validate_verdict_object(verdict) == []


def test_deep_dependency_chain_cli_completes_without_recursion_crash(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    _insert_linear_dependency_chain(bundle, "candidate", 1500)
    out = tmp_path / "deep-verdict.json"
    result = subprocess.run(
        [
            sys.executable, str(ROOT / "scripts" / "admit_label_sources.py"), str(bundle),
            "--out", str(out), "--created-utc", CREATED,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert "RecursionError" not in result.stderr
    assert result.returncode == 0, result.stderr
    verdict = load_obj(out)
    assert verdict["status"] == "SEPARATION_POLICY_SATISFIED"
    counts = cast(JsonObject, verdict["object_validation_counts"])
    assert counts["dependency_edges"] == 1506


def test_deep_dependency_cycle_fails_closed_without_recursion_crash(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    _insert_linear_dependency_chain(bundle, "candidate", 1500)
    path = bundle / "candidate" / "dependency_ledger.json"
    ledger = load_obj(path)
    artifacts = cast(list[JsonValue], ledger["artifacts"])
    by_id = {
        cast(str, cast(JsonObject, artifact)["artifact_id"]): cast(JsonObject, artifact)
        for artifact in artifacts
    }
    terminal = by_id["artifact-candidate-label-rows"]
    first = by_id["artifact-candidate-linear-depth-0000"]
    edges = cast(list[JsonValue], ledger["edges"])
    edges.append(cast(JsonValue, _edge(terminal, first, "raw_input", "lane-candidate-synthetic")))
    write_obj(path, ledger)
    verdict = evaluate(bundle)
    assert verdict["status"] == "INADMISSIBLE_DEPENDENCY"
    assert any(
        "cycle" in cast(str, reason)
        for reason in cast(list[JsonValue], verdict["reason_details"])
    )


def test_deeply_nested_verdict_overclaim_scan_is_iterative() -> None:
    nested: JsonValue = "INDEPENDENCE_PROVEN"
    for _ in range(1500):
        nested = [nested]
    defects = verdict_overclaim_defects(nested)
    assert any("INDEPENDENCE_PROVEN" in defect for defect in defects)


def _rewrite_frozen(
    bundle: Path, role: str, mutate: Callable[[JsonObject], None],
) -> None:
    frozen_path = bundle / role / "frozen_input_manifest.json"
    frozen = load_obj(frozen_path)
    mutate(frozen)
    write_obj(frozen_path, frozen)
    frozen_sha = sha256_bytes(frozen_path.read_bytes())

    def rebind(production: JsonObject) -> None:
        production["input_manifest_sha256"] = frozen_sha

    mutate_obj(bundle / role / "production_run_manifest.json", rebind)


def test_shared_input_hash_must_match_across_roles(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    artifact_id = "artifact-shared-synthetic-frames"
    original_sha = sha256_bytes(b"synthetic frame fixture bytes v0\n")
    replacement_sha = sha256_bytes(b"adversarially-different-shared-input-bytes")

    def replace_frozen_hash(frozen: JsonObject) -> None:
        artifacts = cast(list[JsonValue], frozen["input_artifacts"])
        artifact = next(
            cast(JsonObject, item) for item in artifacts
            if cast(JsonObject, item)["artifact_id"] == artifact_id
        )
        artifact["sha256"] = replacement_sha

    _rewrite_frozen(bundle, "reference", replace_frozen_hash)

    ledger_path = bundle / "reference" / "dependency_ledger.json"
    ledger = load_obj(ledger_path)
    artifacts = cast(list[JsonValue], ledger["artifacts"])
    for item in artifacts:
        artifact = cast(JsonObject, item)
        if artifact["artifact_id"] == artifact_id:
            artifact["sha256"] = replacement_sha
    edges = cast(list[JsonValue], ledger["edges"])
    for item in edges:
        edge = cast(JsonObject, item)
        if edge["parent_artifact_id"] == artifact_id:
            edge["parent_sha256"] = replacement_sha
        if edge["child_artifact_id"] == artifact_id:
            edge["child_sha256"] = replacement_sha
    write_obj(ledger_path, ledger)

    def replace_read_hash(custody: JsonObject) -> None:
        reads = cast(list[JsonValue], custody["read_set_hashes"])
        custody["read_set_hashes"] = [
            replacement_sha if item == original_sha else item for item in reads
        ]

    mutate_obj(bundle / "reference" / "custody_attestation.json", replace_read_hash)
    verdict = evaluate(bundle)
    assert verdict["status"] == "INADMISSIBLE_DEPENDENCY"
    assert any(
        "shared input artifact identity/hash" in cast(str, reason)
        or "different hashes across roles" in cast(str, reason)
        for reason in cast(list[JsonValue], verdict["reason_details"])
    )


def test_shared_dependency_must_be_disclosed_as_shared_input(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    artifact_id = "artifact-shared-synthetic-frames"

    def remove_shared_id(frozen: JsonObject) -> None:
        shared = cast(list[JsonValue], frozen["shared_input_artifact_ids"])
        shared.remove(artifact_id)

    _rewrite_frozen(bundle, "reference", remove_shared_id)
    _rewrite_frozen(bundle, "candidate", remove_shared_id)
    verdict = evaluate(bundle)
    assert verdict["status"] == "INADMISSIBLE_DEPENDENCY"
    assert any(
        "does not exactly match frozen shared input set" in cast(str, reason)
        for reason in cast(list[JsonValue], verdict["reason_details"])
    )


def _inject_ledger_only_raw_input(
    bundle: Path, role: str, artifact_id: str, artifact_sha: str,
) -> None:
    ledger_path = bundle / role / "dependency_ledger.json"
    ledger = load_obj(ledger_path)
    artifacts = cast(list[JsonValue], ledger["artifacts"])
    edges = cast(list[JsonValue], ledger["edges"])
    terminal = next(
        cast(JsonObject, item) for item in artifacts
        if cast(JsonObject, item)["kind"] == "label_rows"
        and cast(JsonObject, item)["producer_role"] == role
    )
    artifact = _artifact(artifact_id, artifact_sha, role, False, "synthetic_frames")
    artifacts.append(cast(JsonValue, artifact))
    edges.append(cast(JsonValue, _edge(
        artifact, terminal, "raw_input", f"lane-{role}-synthetic")))
    write_obj(ledger_path, ledger)


def test_unfrozen_raw_input_source_cannot_enter_production(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    _inject_ledger_only_raw_input(
        bundle, "candidate", "artifact-ledger-only-candidate-frames",
        sha256_bytes(b"unfrozen candidate frames"))
    verdict = evaluate(bundle)
    assert verdict["status"] == "INADMISSIBLE_DEPENDENCY"
    expected = opaque_identifier_digest("artifact-ledger-only-candidate-frames")
    assert any(
        f"production source artifact digest {expected} is absent from frozen inputs"
        in cast(str, reason)
        for reason in cast(list[JsonValue], verdict["reason_details"])
    )
    assert "artifact-ledger-only-candidate-frames" not in json.dumps(verdict)


def test_intra_token_obfuscated_artifact_identifier_is_digest_bound(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    artifact_id = "artifact-H1a ho-lds"
    _inject_ledger_only_raw_input(
        bundle, "candidate", artifact_id, sha256_bytes(b"obfuscated hostile frames"))
    verdict = evaluate(bundle)
    assert verdict["status"] == "INADMISSIBLE_DEPENDENCY"
    assert validate_verdict_object(verdict) == []
    flattened = json.dumps(verdict)
    assert artifact_id not in flattened
    assert "H1a ho-lds" not in flattened
    expected = opaque_identifier_digest(artifact_id)
    assert f"production source artifact digest {expected} is absent from frozen inputs" in flattened


def test_ledger_only_shared_input_substitution_fails_closed(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    artifact_id = "artifact-ledger-only-shared-frames"
    _inject_ledger_only_raw_input(
        bundle, "reference", artifact_id, sha256_bytes(b"reference substituted frames"))
    _inject_ledger_only_raw_input(
        bundle, "candidate", artifact_id, sha256_bytes(b"candidate substituted frames"))
    verdict = evaluate(bundle)
    assert verdict["status"] == "INADMISSIBLE_DEPENDENCY"
    expected = opaque_identifier_digest(artifact_id)
    assert any(
        f"production source artifact digest {expected} is absent from frozen inputs"
        in cast(str, reason)
        for reason in cast(list[JsonValue], verdict["reason_details"])
    )
    assert artifact_id not in json.dumps(verdict)


def test_mislabelled_shared_input_cannot_escape_disclosure(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    artifact_id = "artifact-shared-synthetic-frames"

    def remove_shared_id(frozen: JsonObject) -> None:
        shared = cast(list[JsonValue], frozen["shared_input_artifact_ids"])
        shared.remove(artifact_id)

    _rewrite_frozen(bundle, "reference", remove_shared_id)
    _rewrite_frozen(bundle, "candidate", remove_shared_id)
    for role in ("reference", "candidate"):
        ledger_path = bundle / role / "dependency_ledger.json"
        ledger = load_obj(ledger_path)
        artifacts = cast(list[JsonValue], ledger["artifacts"])
        artifact = next(
            cast(JsonObject, item) for item in artifacts
            if cast(JsonObject, item)["artifact_id"] == artifact_id
        )
        artifact["producer_role"] = "none"
        write_obj(ledger_path, ledger)
    verdict = evaluate(bundle)
    assert verdict["status"] == "INADMISSIBLE_DEPENDENCY"
    assert any(
        "not disclosed as shared" in cast(str, reason)
        for reason in cast(list[JsonValue], verdict["reason_details"])
    )


@pytest.mark.parametrize("laundering", ["role-produced", "external"])
def test_symmetric_producer_laundering_cannot_hide_shared_input_substitution(
    tmp_path: Path, laundering: str,
) -> None:
    bundle = copy_fixture(tmp_path)
    artifact_id = "artifact-shared-synthetic-frames"
    original_sha = sha256_bytes(b"synthetic frame fixture bytes v0\n")
    replacement_sha = sha256_bytes(b"laundered synthetic frame bytes\n")

    def empty_shared_ids(frozen: JsonObject) -> None:
        frozen["shared_input_artifact_ids"] = []

    _rewrite_frozen(bundle, "reference", empty_shared_ids)
    _rewrite_frozen(bundle, "candidate", empty_shared_ids)
    for role in ("reference", "candidate"):
        ledger_path = bundle / role / "dependency_ledger.json"
        ledger = load_obj(ledger_path)
        artifacts = cast(list[JsonValue], ledger["artifacts"])
        for item in artifacts:
            artifact = cast(JsonObject, item)
            if cast(str, artifact["artifact_id"]).startswith("artifact-shared-"):
                artifact["producer_role"] = "external" if laundering == "external" else role
            if role == "reference" and artifact["artifact_id"] == artifact_id:
                artifact["sha256"] = replacement_sha
        edges = cast(list[JsonValue], ledger["edges"])
        if role == "reference":
            for item in edges:
                edge = cast(JsonObject, item)
                if edge.get("parent_artifact_id") == artifact_id:
                    edge["parent_sha256"] = replacement_sha
        write_obj(ledger_path, ledger)
        if role == "reference":
            def substitute_frozen_hash(frozen: JsonObject) -> None:
                inputs = cast(list[JsonValue], frozen["input_artifacts"])
                artifact = next(
                    cast(JsonObject, item) for item in inputs
                    if cast(JsonObject, item)["artifact_id"] == artifact_id
                )
                artifact["sha256"] = replacement_sha

            _rewrite_frozen(bundle, role, substitute_frozen_hash)
            custody_path = bundle / role / "custody_attestation.json"
            custody = load_obj(custody_path)
            custody["read_set_hashes"] = [
                replacement_sha if item == original_sha else item
                for item in cast(list[JsonValue], custody["read_set_hashes"])
            ]
            write_obj(custody_path, custody)

    verdict = evaluate(bundle)
    assert verdict["status"] == "INADMISSIBLE_DEPENDENCY"
    assert any(
        "artifact digest" in cast(str, reason) or "byte-identical frozen inputs" in cast(str, reason)
        for reason in cast(list[JsonValue], verdict["reason_details"])
    )
    assert artifact_id not in json.dumps(verdict)


def test_malformed_shared_dependency_types_fail_closed_without_crash(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)

    def malformed_shared_ids(frozen: JsonObject) -> None:
        shared = cast(list[JsonValue], frozen["shared_input_artifact_ids"])
        shared.append(cast(JsonValue, []))

    mutate_obj(bundle / "candidate" / "frozen_input_manifest.json", malformed_shared_ids)

    def malformed_artifact_id(ledger: JsonObject) -> None:
        artifacts = cast(list[JsonValue], ledger["artifacts"])
        cast(JsonObject, artifacts[0])["artifact_id"] = cast(JsonValue, [])

    mutate_obj(bundle / "candidate" / "dependency_ledger.json", malformed_artifact_id)
    assert status(bundle) == "INADMISSIBLE_SCHEMA"


def test_production_cannot_start_before_frozen_inputs_are_sealed(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)

    def early_start(production: JsonObject) -> None:
        production["start_utc"] = "2026-01-01T00:00:30Z"

    mutate_obj(bundle / "candidate" / "production_run_manifest.json", early_start)
    verdict = evaluate(bundle)
    assert verdict["status"] == "INADMISSIBLE_CUSTODY"
    assert any(
        "before frozen inputs are sealed" in cast(str, reason)
        for reason in cast(list[JsonValue], verdict["reason_details"])
    )


def test_label_batch_cannot_be_sealed_before_production_ends(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    batch_path = bundle / "candidate" / "label_batch_manifest.json"
    batch = load_obj(batch_path)
    batch["sealed_utc"] = "2026-01-01T00:01:30Z"
    write_obj(batch_path, batch)
    batch_sha = sha256_bytes(batch_path.read_bytes())

    def rebind(production: JsonObject) -> None:
        production["output_batch_manifest_sha256"] = batch_sha

    mutate_obj(bundle / "candidate" / "production_run_manifest.json", rebind)
    verdict = evaluate(bundle)
    assert verdict["status"] == "INADMISSIBLE_CUSTODY"
    assert any(
        "before production ends" in cast(str, reason)
        for reason in cast(list[JsonValue], verdict["reason_details"])
    )


def test_policy_cannot_claim_independence_and_is_evaluated_before_evidence(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)

    def overclaim_policy(obj: JsonObject) -> None:
        obj["proof_class"] = "independence_proof"

    mutate_obj(bundle / "policy.json", overclaim_policy)
    verdict = evaluate(bundle)
    assert verdict["status"] == "POLICY_INVALID"
    assert verdict["reason_codes"] == ["policy_invalid"]
    assert any("proof_class" in cast(str, reason)
               for reason in cast(list[JsonValue], verdict["reason_details"]))


def test_policy_cannot_be_weakened_by_omitting_forbidden_edges(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)

    def weaken(obj: JsonObject) -> None:
        forbidden = cast(list[JsonValue], obj["forbidden_edge_types"])
        forbidden.remove("teacher_response")

    mutate_obj(bundle / "policy.json", weaken)
    assert status(bundle) == "POLICY_INVALID"


def test_verdict_schema_rejects_independence_h1a_arm_and_owner_overclaims(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    verdict = evaluate(bundle)
    assert verdict["status"] == "SEPARATION_POLICY_SATISFIED"
    for token in ("INDEPENDENT", "INDEPENDENCE_PROVEN", "H1A_HOLDS", "ARM_A_SELECTED", "OWNER_APPROVED"):
        hostile = json.loads(json.dumps(verdict))
        hostile["status"] = token
        defects = validate_verdict_object(cast(JsonObject, hostile))
        assert defects, token
        assert any(token in defect for defect in defects) or any("status outside" in defect for defect in defects)


def test_positive_verdict_digests_freeform_identifiers_and_claim_text(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)

    def claim_text(obj: JsonObject) -> None:
        obj["source_instance_id"] = "H1a holds"

    mutate_obj(bundle / "candidate" / "role_declaration.json", claim_text)
    verdict = evaluate(bundle)
    assert verdict["status"] == "SEPARATION_POLICY_SATISFIED"
    assert validate_verdict_object(verdict) == []
    flattened = json.dumps(verdict)
    assert "H1a holds" not in flattened
    assert "source-instance-candidate-synthetic-v0" not in flattened
    assert "source-instance-reference-synthetic-v0" not in flattened
    assert "policy-synthetic-separation-v0" not in flattened
    candidate = cast(JsonObject, verdict["candidate"])
    reference = cast(JsonObject, verdict["reference"])
    assert cast(str, candidate["source_instance_id_sha256"]) != cast(
        str, reference["source_instance_id_sha256"])
    assert re.fullmatch(r"[0-9a-f]{64}", cast(str, verdict["policy_id_sha256"]))


def test_failure_reason_suppression_uses_the_same_normalized_overclaim_boundary() -> None:
    verdict = __import__("cyclegraph.lsa", fromlist=["_failure_verdict"])._failure_verdict(
        "INADMISSIBLE_SCHEMA", ["hostile text H1a-holds must not reach a verdict"],
        "2026-01-01T00:05:00Z")
    flattened = json.dumps(verdict)
    assert "H1a-holds" not in flattened
    assert "detail suppressed" in flattened


def test_overclaim_scanner_normalizes_whitespace_and_punctuation() -> None:
    defects = verdict_overclaim_defects("H1a holds")
    assert any("H1A_HOLDS" in defect for defect in defects)


def test_verdict_is_not_a_label_file_or_h1a_result(tmp_path: Path) -> None:
    verdict = evaluate(copy_fixture(tmp_path))
    flattened = json.dumps(verdict)
    for forbidden in (
        "mean_absolute_difference", "max_absolute_difference", "HOLDS", "FAILED",
        "arm_a", "arm_b", "clip_id", "manipulation",
    ):
        assert forbidden not in flattened
    assert "status_scope" not in verdict
    verdict_path = tmp_path / "not-labels.jsonl"
    verdict_path.write_bytes(canonical_json_bytes(verdict))
    with pytest.raises(ValueError, match="label_source"):
        JsonlLabelStore.from_path(verdict_path)


def test_duplicate_object_identity_is_rejected_before_hash_trust(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)

    def duplicate_identity(obj: JsonObject) -> None:
        obj["batch_id"] = "label-batch-reference-synthetic-v0"

    mutate_obj(bundle / "candidate" / "label_batch_manifest.json", duplicate_identity)
    assert status(bundle) == "INADMISSIBLE_SCHEMA"


def test_bundle_identity_is_part_of_collision_closure(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    bundle_id = cast(str, load_obj(bundle / "bundle.json")["bundle_id"])

    def duplicate_bundle_identity(obj: JsonObject) -> None:
        obj["policy_id"] = bundle_id

    mutate_obj(bundle / "policy.json", duplicate_bundle_identity)
    assert status(bundle) == "INADMISSIBLE_SCHEMA"


def test_model_identity_must_be_explicit_absence_or_hash_bound(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path / "format")

    def arbitrary(obj: JsonObject) -> None:
        obj["model_identity"] = "some-model-name"

    mutate_obj(bundle / "candidate" / "role_declaration.json", arbitrary)
    assert status(bundle) == "INADMISSIBLE_SCHEMA"

    unbound = copy_fixture(tmp_path / "unbound")

    def foreign_digest(obj: JsonObject) -> None:
        obj["model_identity"] = "sha256:" + "f" * 64

    mutate_obj(unbound / "candidate" / "role_declaration.json", foreign_digest)
    assert status(unbound) == "INADMISSIBLE_HASH_MISMATCH"


def test_identifier_shaped_evidence_strings_are_rejected_even_before_schema_use(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)

    def identifier(obj: JsonObject) -> None:
        artifacts = cast(list[JsonValue], obj["input_artifacts"])
        cast(JsonObject, artifacts[0])["artifact_id"] = "factory_001-input"

    mutate_obj(bundle / "candidate" / "frozen_input_manifest.json", identifier)
    assert status(bundle) == "INADMISSIBLE_SCHEMA"


def test_mutable_frozen_input_is_rejected(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)

    def make_mutable(obj: JsonObject) -> None:
        artifacts = cast(list[JsonValue], obj["input_artifacts"])
        cast(JsonObject, artifacts[0])["mutable"] = True

    mutate_obj(bundle / "candidate" / "frozen_input_manifest.json", make_mutable)
    assert status(bundle) == "INADMISSIBLE_SCHEMA"


def test_custody_read_set_must_cover_declared_frozen_inputs(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)

    def omit_input(obj: JsonObject) -> None:
        reads = cast(list[JsonValue], obj["read_set_hashes"])
        reads.pop(0)

    mutate_obj(bundle / "candidate" / "custody_attestation.json", omit_input)
    assert status(bundle) == "INADMISSIBLE_CUSTODY"


def test_same_custodian_is_fail_closed(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)

    def same_custodian(obj: JsonObject) -> None:
        obj["custodian_id"] = "custodian-reference-synthetic"

    mutate_obj(bundle / "candidate" / "custody_attestation.json", same_custodian)
    assert status(bundle) == "INADMISSIBLE_CUSTODY"


def test_production_lane_cannot_differ_from_declared_lane(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)

    def wrong_lane(obj: JsonObject) -> None:
        obj["lane_id"] = "lane-elsewhere-synthetic"

    mutate_obj(bundle / "candidate" / "production_run_manifest.json", wrong_lane)
    assert status(bundle) == "INADMISSIBLE_CUSTODY"


def test_dependency_edge_lane_must_match_declared_production_lane(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)

    def wrong_lane(obj: JsonObject) -> None:
        edges = cast(list[JsonValue], obj["edges"])
        cast(JsonObject, edges[0])["custody_lane_id"] = "lane-elsewhere-synthetic"

    mutate_obj(bundle / "candidate" / "dependency_ledger.json", wrong_lane)
    assert status(bundle) == "INADMISSIBLE_DEPENDENCY"


def test_evaluation_timestamp_is_exact_and_fail_closed(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    with pytest.raises(ValueError, match="created_utc"):
        evaluate_bundle_dir(bundle, created_utc="2026-01-01 00:05:00")
    with pytest.raises(ValueError, match="created_utc"):
        evaluate_bundle_dir(bundle, created_utc="2026-02-30T00:05:00Z")


def test_cli_writes_once_and_never_overwrites(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    out = tmp_path / "verdict.json"
    command = [
        sys.executable, str(ROOT / "scripts" / "admit_label_sources.py"), str(bundle),
        "--out", str(out), "--created-utc", CREATED,
    ]
    first = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    assert first.returncode == 0, first.stderr
    assert out.exists()
    second = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    assert second.returncode == 2
    assert "already exists" in second.stderr

def test_hostile_extra_object_key_is_digest_bound(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    hostile = "H1a ho-lds"

    def extra_key(obj: JsonObject) -> None:
        obj[hostile] = True

    mutate_obj(bundle / "candidate" / "role_declaration.json", extra_key)
    verdict = evaluate(bundle)
    assert verdict["status"] == "INADMISSIBLE_SCHEMA"
    assert validate_verdict_object(verdict) == []
    flattened = json.dumps(verdict)
    assert hostile not in flattened
    expected = opaque_identifier_digest(hostile)
    assert f"extra_digests=['{expected}']" in flattened


def test_hostile_duplicate_json_member_is_digest_bound(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    hostile = "H1a ho-lds"
    path = bundle / "candidate" / "role_declaration.json"
    path.write_text(
        "{" + json.dumps(hostile) + ":true," + json.dumps(hostile) + ":false,"
        + path.read_text().lstrip("{"),
        encoding="utf-8")
    verdict = evaluate(bundle)
    assert verdict["status"] == "INADMISSIBLE_DUPLICATE_KEY"
    assert validate_verdict_object(verdict) == []
    flattened = json.dumps(verdict)
    assert hostile not in flattened
    expected = opaque_identifier_digest(hostile)
    assert f"duplicate object member digest {expected}" in flattened


def test_hostile_missing_evidence_path_cannot_enter_failure_detail(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    hostile = "H1a ho-lds.json"

    def hostile_path(bundle_obj: JsonObject) -> None:
        candidate = cast(JsonObject, bundle_obj["candidate"])
        candidate["role_declaration"] = hostile

    mutate_obj(bundle / "bundle.json", hostile_path)
    verdict = evaluate(bundle)
    assert verdict["status"] == "INCOMPLETE_EVIDENCE"
    assert validate_verdict_object(verdict) == []
    flattened = json.dumps(verdict)
    assert hostile not in flattened
    assert "missing evidence slot: candidate:role_declaration" in flattened


def test_hostile_duplicate_object_identity_is_digest_bound(tmp_path: Path) -> None:
    bundle = copy_fixture(tmp_path)
    hostile = "H1a ho-lds"

    def hostile_policy(obj: JsonObject) -> None:
        obj["policy_id"] = hostile

    def hostile_batch(obj: JsonObject) -> None:
        obj["batch_id"] = hostile

    mutate_obj(bundle / "policy.json", hostile_policy)
    mutate_obj(bundle / "candidate" / "label_batch_manifest.json", hostile_batch)
    verdict = evaluate(bundle)
    assert verdict["status"] == "INADMISSIBLE_SCHEMA"
    assert validate_verdict_object(verdict) == []
    flattened = json.dumps(verdict)
    assert hostile not in flattened
    expected = opaque_identifier_digest(hostile)
    assert f"duplicate object identity digest {expected}" in flattened
