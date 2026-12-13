"""Synthetic-only label-source admissibility machinery.

This module is evidence-custody machinery, not a labeller, comparator, or H1a measurement.
Its maximum positive verdict is ``SEPARATION_POLICY_SATISFIED`` with proof class
``policy_conformance_not_independence``. It never computes source agreement, never selects an
arm, and never treats machine-checkable separation as proof of statistical, epistemic, causal,
or semantic independence.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TypeAlias, Union, cast

JsonValue: TypeAlias = Union[
    None, bool, int, float, str, list["JsonValue"], dict[str, "JsonValue"]
]
JsonObject = dict[str, JsonValue]

SCHEMA_REV = "lsa/v0-synthetic"
PARSER_PROFILE = "lsa-canonical-json/v0"
ROWS_PROFILE = "lsa-canonical-jsonl/v0"
STATUS_SCOPE = "synthetic_machinery_only"
PROOF_CLASS = "policy_conformance_not_independence"
NO_INDEPENDENCE_LIMITATION = (
    "Policy conformance over declared and hash-bound lineage only; not statistical, "
    "semantic, causal, physical, or epistemic independence. Undeclared dependency paths, "
    "shared pretraining, copied prompts, memory, and correlated errors remain possible."
)
ASSURANCE_LIMIT = (
    "Custody attestation is machine-checkable custody evidence only; it is not proof of "
    "physical, epistemic, or statistical separation."
)

STATUS_POSITIVE = "SEPARATION_POLICY_SATISFIED"
STATUSES = frozenset({
    STATUS_POSITIVE,
    "INADMISSIBLE_SCHEMA",
    "INADMISSIBLE_DUPLICATE_KEY",
    "INADMISSIBLE_ORDER",
    "INADMISSIBLE_COVERAGE",
    "INADMISSIBLE_CUSTODY",
    "INADMISSIBLE_DEPENDENCY",
    "INADMISSIBLE_CONTAMINATED_LINEAGE",
    "INADMISSIBLE_HASH_MISMATCH",
    "INCOMPLETE_EVIDENCE",
    "POLICY_INVALID",
})
REASON_CODE_BY_STATUS = {
    "INADMISSIBLE_SCHEMA": "schema_invalid",
    "INADMISSIBLE_DUPLICATE_KEY": "duplicate_object_member",
    "INADMISSIBLE_ORDER": "canonical_order_invalid",
    "INADMISSIBLE_COVERAGE": "sample_plan_coverage_invalid",
    "INADMISSIBLE_CUSTODY": "custody_separation_invalid",
    "INADMISSIBLE_DEPENDENCY": "dependency_closure_invalid",
    "INADMISSIBLE_CONTAMINATED_LINEAGE": "cross_role_output_lineage",
    "INADMISSIBLE_HASH_MISMATCH": "hash_continuity_invalid",
    "INCOMPLETE_EVIDENCE": "evidence_incomplete",
    "POLICY_INVALID": "policy_invalid",
}
REASON_CODES = frozenset(REASON_CODE_BY_STATUS.values())

OVERCLAIM_TOKENS = frozenset({
    "INDEPENDENT",
    "INDEPENDENCE_PROVEN",
    "H1A_HOLDS",
    "H1A_FAILED",
    "ARM_A_SELECTED",
    "ARM_B_SELECTED",
    "OWNER_APPROVED",
    "INDEPENDENCE_PROOF",
})

ROLES = ("reference", "candidate")
EDGE_TYPES = frozenset({
    "raw_input",
    "sample_plan",
    "frozen_external_backbone",
    "training_example",
    "training_label",
    "teacher_response",
    "teacher_response_derivative",
    "distillation_target",
    "prompt_example",
    "few_shot_example",
    "calibration_label",
    "threshold_selection",
    "hyperparameter_selection",
    "architecture_selection",
    "frame_selection",
    "abstention_rule",
    "postprocessing_rule",
    "shared_cache",
    "shared_workspace",
    "agreement_feedback",
    "production_output",
    "human_annotation",
    "owner_decision",
})
DEFAULT_FORBIDDEN_EDGE_TYPES = [
    "teacher_response",
    "teacher_response_derivative",
    "distillation_target",
    "prompt_example",
    "few_shot_example",
    "calibration_label",
    "threshold_selection",
    "hyperparameter_selection",
    "architecture_selection",
    "frame_selection",
    "abstention_rule",
    "shared_cache",
    "shared_workspace",
    "agreement_feedback",
    "human_annotation",
    "owner_decision",
]
ARTIFACT_KINDS = frozenset({
    "synthetic_frames",
    "preprocessing_config",
    "sample_plan",
    "label_rows",
    "training_artifact",
    "model_weights",
    "intermediate_dataset",
    "cache",
})
PRODUCER_ROLES = frozenset({"reference", "candidate", "shared", "external", "none"})
ATTESTATION_CLASSES = frozenset({"self_attested", "witnessed", "externally_countersigned"})

HASH_RE = re.compile(r"^[0-9a-f]{64}$")
TIMESTAMP_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$"
)
DECIMAL_RE = re.compile(r"^\d+\.\d{4}$")
IDENTIFIER_RE = re.compile(r"(factory|worker)[_-]?\d{2,}", re.I)

BUNDLE_KEYS = (
    "object_type", "schema_rev", "bundle_id", "created_utc", "status_scope",
    "policy", "sample_plan", "reference", "candidate",
)
ROLE_BUNDLE_KEYS = (
    "role_declaration", "frozen_input_manifest", "dependency_ledger",
    "custody_attestations", "production_run_manifest", "label_batch_manifest", "label_rows",
)
POLICY_KEYS = (
    "object_type", "schema_rev", "policy_id", "created_utc", "status_scope",
    "roles_required", "forbidden_edge_types", "required_object_types", "parser_profile",
    "coverage_rule", "proof_class",
)
ROLE_KEYS = (
    "object_type", "schema_rev", "role_id", "source_instance_id", "label_source_semantics",
    "model_identity", "prompt_identity", "training_identity", "production_lane_id",
    "dependency_ledger_id", "custody_attestation_ids", "output_manifest_id", "status_scope",
)
FROZEN_KEYS = (
    "object_type", "schema_rev", "manifest_id", "created_utc", "sealed_utc",
    "sample_plan_id", "sample_plan_sha256", "sample_order_sha256", "input_artifacts",
    "preprocessing_sha256", "shared_input_artifact_ids", "status_scope",
)
INPUT_ARTIFACT_KEYS = ("artifact_id", "sha256", "kind", "mutable")
LEDGER_KEYS = (
    "object_type", "schema_rev", "ledger_id", "role_id", "created_utc", "artifacts",
    "edges", "status_scope",
)
LEDGER_ARTIFACT_KEYS = ("artifact_id", "sha256", "producer_role", "output_derived", "kind")
LEDGER_EDGE_KEYS = (
    "parent_artifact_id", "parent_sha256", "child_artifact_id", "child_sha256",
    "edge_type", "introduced_at_stage", "custody_lane_id",
)
CUSTODY_KEYS = (
    "object_type", "schema_rev", "attestation_id", "lane_id", "custodian_id",
    "lane_created_before_utc", "lane_sealed_after_utc", "read_set_hashes", "write_set_hashes",
    "forbidden_read_declaration", "shared_mutable_cache_used", "witness_count",
    "attestation_class", "assurance_limit", "status_scope",
)
FORBIDDEN_READ_KEYS = ("agreement_metrics", "other_role_output", "shared_mutable_cache")
PRODUCTION_KEYS = (
    "object_type", "schema_rev", "run_id", "role_id", "lane_id", "input_manifest_id",
    "input_manifest_sha256", "start_utc", "end_utc", "output_batch_manifest_id",
    "output_batch_manifest_sha256", "output_rows_sha256", "code_identity", "cross_lane_reads",
    "agreement_metrics_read", "other_role_output_read",
    "selection_or_threshold_updated_after_output_seen", "status_scope",
)
BATCH_KEYS = (
    "object_type", "schema_rev", "batch_id", "role_id", "rows_sha256",
    "canonicalization_profile", "row_count", "sample_plan_sha256", "first_row_key_sha256",
    "last_row_key_sha256", "coverage_status", "duplicate_row_scan_status",
    "serialization_scan_status", "schema_scan_status", "sealed_utc", "status_scope",
)
SAMPLE_PLAN_KEYS = (
    "object_type", "schema_rev", "sample_plan_id", "created_utc", "status_scope", "samples",
)
SAMPLE_KEYS = ("clip_id", "sample_index", "t_s")
ROW_KEYS = ("row_index", "clip_id", "sample_index", "t_s", "manipulation")

VERDICT_KEYS = (
    "object_type", "schema_rev", "verdict_id", "status", "reason_codes", "reason_details",
    "policy_id_sha256", "policy_sha256", "reference", "candidate", "object_validation_counts", "proof_class",
    "scientific_effect", "arm_selection_effect", "owner_decision_required", "limitation",
    "created_utc",
)
VERDICT_ROLE_KEYS = (
    "role_id", "source_instance_id_sha256", "role_declaration_sha256",
    "frozen_input_manifest_sha256", "production_run_manifest_sha256",
    "label_rows_sha256", "label_batch_manifest_sha256", "dependency_ledger_sha256",
    "custody_attestation_sha256s", "attestation_classes",
)
VERDICT_COUNT_KEYS = (
    "evidence_objects", "reference_rows", "candidate_rows", "dependency_edges",
    "custody_attestations",
)


class StrictJsonError(ValueError):
    """A byte-level JSON evidence error detected before semantic validation."""

    def __init__(self, message: str, *, duplicate_key: bool = False) -> None:
        super().__init__(message)
        self.duplicate_key = duplicate_key


class BundleError(ValueError):
    """A fail-closed bundle error carrying the verdict status and machine-readable reasons."""

    def __init__(self, status: str, reasons: list[str]) -> None:
        super().__init__(status + ": " + "; ".join(reasons))
        self.status = status
        self.reasons = reasons


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_constant(token: str) -> None:
    raise StrictJsonError(f"non-finite JSON token {token!r} is outside the canonical profile")


def _object_without_duplicates(pairs: list[tuple[str, JsonValue]]) -> JsonObject:
    out: JsonObject = {}
    for key, value in pairs:
        if key in out:
            raise StrictJsonError(
                "duplicate object member digest "
                + _opaque_identifier_digest(key),
                duplicate_key=True,
            )
        out[key] = value
    return out


def _json_float(token: str) -> float:
    """Reject overflowed numeric literals instead of admitting non-finite floats."""
    value = float(token)
    if not math.isfinite(value):
        raise StrictJsonError("numeric literal exceeds the finite canonical numeric range")
    return value


def parse_json_bytes(data: bytes) -> JsonValue:
    """Parse one JSON value while rejecting duplicate object members recursively.

    Python's default parser keeps the last duplicate member. That is unusable as evidence
    custody: even identical duplicate values make the byte interpretation ambiguous, so both
    same-value and conflicting-value duplicates are rejected before semantic use.
    """
    if data.startswith(b"\xef\xbb\xbf"):
        raise StrictJsonError("UTF-8 byte-order mark is outside the canonical profile")
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise StrictJsonError(f"input is not strict UTF-8: {error}") from error
    if "\r" in text:
        raise StrictJsonError("CR or CRLF line endings are outside the canonical profile")
    try:
        value = json.loads(
            text,
            object_pairs_hook=_object_without_duplicates,
            parse_constant=_json_constant,
            parse_float=_json_float,
        )
    except StrictJsonError:
        raise
    except json.JSONDecodeError as error:
        raise StrictJsonError(f"invalid JSON: {error}") from error
    except (RecursionError, ValueError) as error:
        raise StrictJsonError("input exceeds parser recursion or numeric limits") from error
    return cast(JsonValue, value)


def canonical_json_bytes(value: JsonValue) -> bytes:
    """Canonical compact UTF-8 JSON bytes with object insertion order preserved."""
    text = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return (text + "\n").encode("utf-8")


def _opaque_identifier_digest(value: str) -> str:
    """Hash a free-form evidence identifier so it cannot become verdict prose."""
    return sha256_bytes(canonical_json_bytes(cast(JsonValue, value)))


def _is_hash(value: JsonValue) -> bool:
    return isinstance(value, str) and HASH_RE.fullmatch(value) is not None


def _is_timestamp(value: JsonValue) -> bool:
    if not isinstance(value, str) or TIMESTAMP_RE.fullmatch(value) is None:
        return False
    try:
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return True


def _nonempty_string(value: JsonValue) -> bool:
    return isinstance(value, str) and value != "" and value.strip() == value


def _plain_int(value: JsonValue) -> bool:
    return type(value) is int and value >= 0


def _plain_bool(value: JsonValue) -> bool:
    return type(value) is bool


def _string_list(value: JsonValue, *, nonempty: bool = True) -> bool:
    if not isinstance(value, list):
        return False
    return all(isinstance(item, str) and (item != "" or not nonempty) for item in value)


def _closed_string_member(value: JsonValue, allowed: frozenset[str]) -> bool:
    """Closed string-enum membership without hashing hostile unhashable wrong types."""
    return isinstance(value, str) and value in allowed


def _hash_list(value: JsonValue) -> bool:
    return isinstance(value, list) and all(_is_hash(item) for item in value)


def _as_object(value: JsonValue) -> JsonObject | None:
    return value if isinstance(value, dict) else None


def _check_keys(
    obj: JsonObject,
    expected: tuple[str, ...],
    label: str,
    schema_errors: list[str],
    order_errors: list[str],
) -> None:
    actual = list(obj)
    if set(actual) != set(expected):
        missing = sorted(set(expected) - set(actual))
        extra = sorted(set(actual) - set(expected))
        extra_digests = sorted(_opaque_identifier_digest(item) for item in extra)
        schema_errors.append(
            f"{label}: exact field set violated; missing={missing} extra_digests={extra_digests}")
    elif actual != list(expected):
        order_errors.append(f"{label}: object member order is not the schema-declared order")


def _expect_common(
    obj: JsonObject,
    object_type: str,
    keys: tuple[str, ...],
    label: str,
    schema_errors: list[str],
    order_errors: list[str],
) -> None:
    _check_keys(obj, keys, label, schema_errors, order_errors)
    if obj.get("object_type") != object_type:
        schema_errors.append(f"{label}: object_type is not {object_type!r}")
    if obj.get("schema_rev") != SCHEMA_REV:
        schema_errors.append(f"{label}: schema_rev is not {SCHEMA_REV!r}")
    if obj.get("status_scope") != STATUS_SCOPE:
        schema_errors.append(f"{label}: status_scope is not {STATUS_SCOPE!r}")


def _validate_policy(obj: JsonObject, schema_errors: list[str], order_errors: list[str]) -> None:
    _expect_common(obj, "AdmissibilityPolicy", POLICY_KEYS, "policy", schema_errors, order_errors)
    if not _nonempty_string(obj.get("policy_id")):
        schema_errors.append("policy: policy_id is not a non-empty exact string")
    if not _is_timestamp(obj.get("created_utc")):
        schema_errors.append("policy: created_utc is not an RFC3339 UTC timestamp")
    if obj.get("roles_required") != list(ROLES):
        schema_errors.append("policy: roles_required must be exactly [reference, candidate]")
    forbidden = obj.get("forbidden_edge_types")
    if not _string_list(forbidden) or not set(cast(list[JsonValue], forbidden)) <= EDGE_TYPES:
        schema_errors.append("policy: forbidden_edge_types contains a value outside the closed enum")
    elif forbidden != DEFAULT_FORBIDDEN_EDGE_TYPES:
        schema_errors.append("policy: forbidden_edge_types weakens or reorders the governed forbidden-edge policy")
    required = obj.get("required_object_types")
    expected_required = [
        "SourceRoleDeclaration", "FrozenInputManifest", "DependencyLedger",
        "CustodyAttestation", "ProductionRunManifest", "LabelBatchManifest",
    ]
    if required != expected_required:
        schema_errors.append("policy: required_object_types is not the exact closed evidence list")
    if obj.get("parser_profile") != PARSER_PROFILE:
        schema_errors.append("policy: parser_profile mismatch")
    if obj.get("coverage_rule") != "exact_sample_plan_order_and_coverage":
        schema_errors.append("policy: coverage_rule is not exact_sample_plan_order_and_coverage")
    if obj.get("proof_class") != PROOF_CLASS:
        schema_errors.append("policy: proof_class must not claim independence")


def _identity_digest(value: JsonValue) -> str | None:
    """Return the sha256 digest bound by an identity field, or None for an explicit absence."""
    if not isinstance(value, str):
        return None
    if value in {"none", "manual-none"}:
        return None
    prefix = "sha256:"
    if value.startswith(prefix) and _is_hash(value[len(prefix):]):
        return value[len(prefix):]
    return None


def _identity_format_valid(value: JsonValue, *, manual_allowed: bool) -> bool:
    if not isinstance(value, str):
        return False
    absences = {"none", "manual-none"} if manual_allowed else {"none"}
    if value in absences:
        return True
    return _identity_digest(value) is not None


def _validate_role(obj: JsonObject, schema_errors: list[str], order_errors: list[str]) -> None:
    _expect_common(
        obj, "SourceRoleDeclaration", ROLE_KEYS, "role declaration", schema_errors, order_errors)
    if obj.get("role_id") not in ROLES:
        schema_errors.append("role declaration: role_id is outside the closed pair")
    for key in (
        "source_instance_id", "label_source_semantics", "production_lane_id",
        "dependency_ledger_id", "output_manifest_id",
    ):
        if not _nonempty_string(obj.get(key)):
            schema_errors.append(f"role declaration: {key} is not a non-empty exact string")
    if not _identity_format_valid(obj.get("model_identity"), manual_allowed=True):
        schema_errors.append("role declaration: model_identity is neither explicit absence nor sha256-bound")
    for key in ("prompt_identity", "training_identity"):
        if not _identity_format_valid(obj.get(key), manual_allowed=False):
            schema_errors.append(f"role declaration: {key} is neither explicit absence nor sha256-bound")
    if not _string_list(obj.get("custody_attestation_ids")):
        schema_errors.append("role declaration: custody_attestation_ids is not a string list")


def _validate_input_artifacts(
    value: JsonValue, label: str, schema_errors: list[str], order_errors: list[str]
) -> None:
    if not isinstance(value, list):
        schema_errors.append(f"{label}: input_artifacts is not an array")
        return
    seen: set[str] = set()
    for index, item in enumerate(value):
        item_label = f"{label}: input_artifacts[{index}]"
        obj = _as_object(item)
        if obj is None:
            schema_errors.append(f"{item_label} is not an object")
            continue
        _check_keys(obj, INPUT_ARTIFACT_KEYS, item_label, schema_errors, order_errors)
        artifact_id = obj.get("artifact_id")
        if not _nonempty_string(artifact_id):
            schema_errors.append(f"{item_label}: artifact_id invalid")
        elif cast(str, artifact_id) in seen:
            schema_errors.append(f"{item_label}: duplicate artifact_id")
        else:
            seen.add(cast(str, artifact_id))
        if not _is_hash(obj.get("sha256")):
            schema_errors.append(f"{item_label}: sha256 invalid")
        if not _closed_string_member(obj.get("kind"), ARTIFACT_KINDS):
            schema_errors.append(f"{item_label}: kind outside closed enum")
        if not _plain_bool(obj.get("mutable")):
            schema_errors.append(f"{item_label}: mutable is not a strict Boolean")
        elif obj.get("mutable") is not False:
            schema_errors.append(f"{item_label}: frozen input artifact is mutable")


def _validate_frozen(obj: JsonObject, schema_errors: list[str], order_errors: list[str]) -> None:
    _expect_common(
        obj, "FrozenInputManifest", FROZEN_KEYS, "frozen input manifest",
        schema_errors, order_errors)
    for key in ("manifest_id", "sample_plan_id"):
        if not _nonempty_string(obj.get(key)):
            schema_errors.append(f"frozen input manifest: {key} invalid")
    for key in ("created_utc", "sealed_utc"):
        if not _is_timestamp(obj.get(key)):
            schema_errors.append(f"frozen input manifest: {key} invalid")
    for key in ("sample_plan_sha256", "sample_order_sha256", "preprocessing_sha256"):
        if not _is_hash(obj.get(key)):
            schema_errors.append(f"frozen input manifest: {key} invalid")
    _validate_input_artifacts(
        obj.get("input_artifacts"), "frozen input manifest", schema_errors, order_errors)
    if not _string_list(obj.get("shared_input_artifact_ids")):
        schema_errors.append("frozen input manifest: shared_input_artifact_ids invalid")


def _validate_ledger(obj: JsonObject, schema_errors: list[str], order_errors: list[str]) -> None:
    _expect_common(obj, "DependencyLedger", LEDGER_KEYS, "dependency ledger", schema_errors, order_errors)
    if not _nonempty_string(obj.get("ledger_id")):
        schema_errors.append("dependency ledger: ledger_id invalid")
    if obj.get("role_id") not in ROLES:
        schema_errors.append("dependency ledger: role_id outside the closed pair")
    if not _is_timestamp(obj.get("created_utc")):
        schema_errors.append("dependency ledger: created_utc invalid")
    artifacts = obj.get("artifacts")
    if not isinstance(artifacts, list):
        schema_errors.append("dependency ledger: artifacts is not an array")
    else:
        seen_artifacts: set[str] = set()
        for index, item in enumerate(artifacts):
            label = f"dependency ledger: artifacts[{index}]"
            artifact = _as_object(item)
            if artifact is None:
                schema_errors.append(f"{label} is not an object")
                continue
            _check_keys(artifact, LEDGER_ARTIFACT_KEYS, label, schema_errors, order_errors)
            artifact_id = artifact.get("artifact_id")
            if not _nonempty_string(artifact_id):
                schema_errors.append(f"{label}: artifact_id invalid")
            elif cast(str, artifact_id) in seen_artifacts:
                schema_errors.append(f"{label}: duplicate artifact_id")
            else:
                seen_artifacts.add(cast(str, artifact_id))
            if not _is_hash(artifact.get("sha256")):
                schema_errors.append(f"{label}: sha256 invalid")
            if not _closed_string_member(artifact.get("producer_role"), PRODUCER_ROLES):
                schema_errors.append(f"{label}: producer_role outside closed enum")
            if not _plain_bool(artifact.get("output_derived")):
                schema_errors.append(f"{label}: output_derived is not a strict Boolean")
            if not _closed_string_member(artifact.get("kind"), ARTIFACT_KINDS):
                schema_errors.append(f"{label}: kind outside closed enum")
    edges = obj.get("edges")
    if not isinstance(edges, list):
        schema_errors.append("dependency ledger: edges is not an array")
    else:
        seen_edges: set[tuple[str, str, str]] = set()
        for index, item in enumerate(edges):
            label = f"dependency ledger: edges[{index}]"
            edge = _as_object(item)
            if edge is None:
                schema_errors.append(f"{label} is not an object")
                continue
            _check_keys(edge, LEDGER_EDGE_KEYS, label, schema_errors, order_errors)
            for key in ("parent_artifact_id", "child_artifact_id", "introduced_at_stage", "custody_lane_id"):
                if not _nonempty_string(edge.get(key)):
                    schema_errors.append(f"{label}: {key} invalid")
            for key in ("parent_sha256", "child_sha256"):
                if not _is_hash(edge.get(key)):
                    schema_errors.append(f"{label}: {key} invalid")
            if not _closed_string_member(edge.get("edge_type"), EDGE_TYPES):
                schema_errors.append(f"{label}: edge_type outside closed enum")
            identity = (
                str(edge.get("parent_artifact_id")), str(edge.get("child_artifact_id")),
                str(edge.get("edge_type")),
            )
            if identity in seen_edges:
                schema_errors.append(f"{label}: repeated dependency edge")
            seen_edges.add(identity)


def _validate_custody(obj: JsonObject, schema_errors: list[str], order_errors: list[str]) -> None:
    _expect_common(obj, "CustodyAttestation", CUSTODY_KEYS, "custody attestation", schema_errors, order_errors)
    for key in ("attestation_id", "lane_id", "custodian_id"):
        if not _nonempty_string(obj.get(key)):
            schema_errors.append(f"custody attestation: {key} invalid")
    for key in ("lane_created_before_utc", "lane_sealed_after_utc"):
        if not _is_timestamp(obj.get(key)):
            schema_errors.append(f"custody attestation: {key} invalid")
    for key in ("read_set_hashes", "write_set_hashes"):
        if not _hash_list(obj.get(key)):
            schema_errors.append(f"custody attestation: {key} is not an exact hash array")
    declarations = _as_object(obj.get("forbidden_read_declaration"))
    if declarations is None:
        schema_errors.append("custody attestation: forbidden_read_declaration is not an object")
    else:
        _check_keys(
            declarations, FORBIDDEN_READ_KEYS, "custody forbidden reads", schema_errors, order_errors)
        for key in FORBIDDEN_READ_KEYS:
            if not _plain_bool(declarations.get(key)):
                schema_errors.append(f"custody forbidden reads: {key} is not a strict Boolean")
    if not _plain_bool(obj.get("shared_mutable_cache_used")):
        schema_errors.append("custody attestation: shared_mutable_cache_used is not a strict Boolean")
    if not _plain_int(obj.get("witness_count")):
        schema_errors.append("custody attestation: witness_count is not a non-negative integer")
    if not _closed_string_member(obj.get("attestation_class"), ATTESTATION_CLASSES):
        schema_errors.append("custody attestation: attestation_class outside closed enum")
    if obj.get("assurance_limit") != ASSURANCE_LIMIT:
        schema_errors.append("custody attestation: assurance_limit is absent or weakened")


def _validate_production(obj: JsonObject, schema_errors: list[str], order_errors: list[str]) -> None:
    _expect_common(
        obj, "ProductionRunManifest", PRODUCTION_KEYS, "production run manifest",
        schema_errors, order_errors)
    for key in ("run_id", "lane_id", "input_manifest_id", "output_batch_manifest_id", "code_identity"):
        if not _nonempty_string(obj.get(key)):
            schema_errors.append(f"production run manifest: {key} invalid")
    if obj.get("role_id") not in ROLES:
        schema_errors.append("production run manifest: role_id outside the closed pair")
    for key in ("start_utc", "end_utc"):
        if not _is_timestamp(obj.get(key)):
            schema_errors.append(f"production run manifest: {key} invalid")
    for key in ("input_manifest_sha256", "output_batch_manifest_sha256", "output_rows_sha256"):
        if not _is_hash(obj.get(key)):
            schema_errors.append(f"production run manifest: {key} invalid")
    if not isinstance(obj.get("cross_lane_reads"), list) or not all(
            isinstance(item, str) for item in cast(list[JsonValue], obj.get("cross_lane_reads"))):
        schema_errors.append("production run manifest: cross_lane_reads is not a string array")
    for key in (
        "agreement_metrics_read", "other_role_output_read",
        "selection_or_threshold_updated_after_output_seen",
    ):
        if not _plain_bool(obj.get(key)):
            schema_errors.append(f"production run manifest: {key} is not a strict Boolean")


def _validate_batch(obj: JsonObject, schema_errors: list[str], order_errors: list[str]) -> None:
    _expect_common(obj, "LabelBatchManifest", BATCH_KEYS, "label batch manifest", schema_errors, order_errors)
    for key in ("batch_id",):
        if not _nonempty_string(obj.get(key)):
            schema_errors.append(f"label batch manifest: {key} invalid")
    if obj.get("role_id") not in ROLES:
        schema_errors.append("label batch manifest: role_id outside the closed pair")
    for key in ("rows_sha256", "sample_plan_sha256", "first_row_key_sha256", "last_row_key_sha256"):
        if not _is_hash(obj.get(key)):
            schema_errors.append(f"label batch manifest: {key} invalid")
    if obj.get("canonicalization_profile") != ROWS_PROFILE:
        schema_errors.append("label batch manifest: canonicalization_profile mismatch")
    if not _plain_int(obj.get("row_count")):
        schema_errors.append("label batch manifest: row_count is not a non-negative integer")
    if obj.get("coverage_status") != "complete":
        schema_errors.append("label batch manifest: coverage_status is not complete")
    for key in ("duplicate_row_scan_status", "serialization_scan_status", "schema_scan_status"):
        if obj.get(key) != "passed":
            schema_errors.append(f"label batch manifest: {key} is not passed")
    if not _is_timestamp(obj.get("sealed_utc")):
        schema_errors.append("label batch manifest: sealed_utc invalid")


def _validate_sample_plan(obj: JsonObject, schema_errors: list[str], order_errors: list[str]) -> None:
    _expect_common(obj, "FrozenSamplePlan", SAMPLE_PLAN_KEYS, "sample plan", schema_errors, order_errors)
    if not _nonempty_string(obj.get("sample_plan_id")):
        schema_errors.append("sample plan: sample_plan_id invalid")
    if not _is_timestamp(obj.get("created_utc")):
        schema_errors.append("sample plan: created_utc invalid")
    samples = obj.get("samples")
    if not isinstance(samples, list) or not samples:
        schema_errors.append("sample plan: samples is not a non-empty array")
        return
    seen: set[tuple[str, int]] = set()
    for index, item in enumerate(samples):
        label = f"sample plan: samples[{index}]"
        sample = _as_object(item)
        if sample is None:
            schema_errors.append(f"{label} is not an object")
            continue
        _check_keys(sample, SAMPLE_KEYS, label, schema_errors, order_errors)
        clip_id = sample.get("clip_id")
        sample_index = sample.get("sample_index")
        if not _nonempty_string(clip_id) or not cast(str, clip_id).startswith("synthetic-"):
            schema_errors.append(f"{label}: clip_id is not an opaque synthetic identifier")
        if not _plain_int(sample_index):
            schema_errors.append(f"{label}: sample_index is not a strict non-negative integer")
        if not isinstance(sample.get("t_s"), str) or DECIMAL_RE.fullmatch(cast(str, sample.get("t_s"))) is None:
            schema_errors.append(f"{label}: t_s is not a fixed four-decimal string")
        if isinstance(clip_id, str) and type(sample_index) is int:
            key = (clip_id, sample_index)
            if key in seen:
                schema_errors.append(f"{label}: duplicate (clip_id, sample_index)")
            seen.add(key)


def _canonical_key_hash(clip_id: str, sample_index: int) -> str:
    return sha256_bytes(f"{clip_id}\x1f{sample_index}".encode("utf-8"))


def parse_label_rows_bytes(data: bytes) -> list[JsonObject]:
    """Parse canonical JSONL label rows with recursive duplicate-key rejection."""
    if data.startswith(b"\xef\xbb\xbf"):
        raise StrictJsonError("UTF-8 byte-order mark is outside the canonical profile")
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise StrictJsonError(f"rows are not strict UTF-8: {error}") from error
    if "\r" in text:
        raise StrictJsonError("CR or CRLF row endings are outside the canonical profile")
    if not text.endswith("\n"):
        raise StrictJsonError("canonical rows must end in LF")
    rows: list[JsonObject] = []
    for line_number, line in enumerate(text.splitlines(), 1):
        if line == "":
            raise StrictJsonError(f"empty row at line {line_number}")
        value = parse_json_bytes(line.encode("utf-8"))
        obj = _as_object(value)
        if obj is None:
            raise StrictJsonError(f"row at line {line_number} is not an object")
        rows.append(obj)
    return rows


def _validate_rows(
    rows: list[JsonObject], samples: list[JsonObject], label: str,
) -> tuple[list[str], list[str], list[str]]:
    schema_errors: list[str] = []
    order_errors: list[str] = []
    coverage_errors: list[str] = []
    if len(rows) != len(samples):
        coverage_errors.append(f"{label}: row count {len(rows)} does not equal sample count {len(samples)}")
    seen_keys: set[tuple[str, int]] = set()
    seen_indices: set[int] = set()
    sequence_matches = len(rows) == len(samples)
    for index, row in enumerate(rows):
        row_label = f"{label}: row {index}"
        _check_keys(row, ROW_KEYS, row_label, schema_errors, order_errors)
        if type(row.get("row_index")) is not int:
            schema_errors.append(f"{row_label}: row_index is not a strict integer")
        elif row["row_index"] in seen_indices:
            order_errors.append(f"{row_label}: duplicate row_index")
        elif row["row_index"] != index:
            order_errors.append(f"{row_label}: row_index is not the production sequence index")
        if type(row.get("row_index")) is int:
            seen_indices.add(cast(int, row["row_index"]))
        clip_id = row.get("clip_id")
        sample_index = row.get("sample_index")
        if not _nonempty_string(clip_id) or not cast(str, clip_id).startswith("synthetic-"):
            schema_errors.append(f"{row_label}: clip_id is not an opaque synthetic identifier")
        if type(sample_index) is not int or sample_index < 0:
            schema_errors.append(f"{row_label}: sample_index is not a strict non-negative integer")
        if not isinstance(row.get("t_s"), str) or DECIMAL_RE.fullmatch(cast(str, row.get("t_s"))) is None:
            schema_errors.append(f"{row_label}: t_s is not a fixed four-decimal string")
        if not _plain_bool(row.get("manipulation")):
            schema_errors.append(f"{row_label}: manipulation is not a strict Boolean")
        if isinstance(clip_id, str) and type(sample_index) is int:
            key = (clip_id, sample_index)
            if key in seen_keys:
                coverage_errors.append(f"{row_label}: duplicate (clip_id, sample_index)")
            seen_keys.add(key)
        if index < len(samples):
            sample = samples[index]
            expected = (sample.get("clip_id"), sample.get("sample_index"), sample.get("t_s"))
            actual = (row.get("clip_id"), row.get("sample_index"), row.get("t_s"))
            if actual != expected:
                sequence_matches = False
    if len(rows) == len(samples) and not sequence_matches:
        order_errors.append(f"{label}: row order does not exactly match the frozen sample plan")
    planned = {
        (cast(str, sample["clip_id"]), cast(int, sample["sample_index"]))
        for sample in samples
        if isinstance(sample.get("clip_id"), str) and type(sample.get("sample_index")) is int
    }
    missing = planned - seen_keys
    foreign = seen_keys - planned
    if missing:
        coverage_errors.append(f"{label}: sample-plan coverage is incomplete")
    if foreign:
        coverage_errors.append(f"{label}: rows contain samples outside the frozen sample plan")
    return schema_errors, order_errors, coverage_errors


def _contains_identifier(value: JsonValue) -> bool:
    """Iterative identifier screen so hostile nesting cannot crash evaluation."""
    stack: list[JsonValue] = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            if IDENTIFIER_RE.search(item) is not None:
                return True
        elif isinstance(item, list):
            stack.extend(item)
        elif isinstance(item, dict):
            stack.extend(item.keys())
            stack.extend(item.values())
    return False


@dataclass(frozen=True)
class EvidenceFile:
    path: Path
    label: str
    data: bytes
    value: JsonObject
    sha256: str


@dataclass(frozen=True)
class RoleEvidence:
    declaration: EvidenceFile
    frozen: EvidenceFile
    ledger: EvidenceFile
    custody: tuple[EvidenceFile, ...]
    production: EvidenceFile
    batch: EvidenceFile
    rows_path: Path
    rows_data: bytes
    rows: list[JsonObject]
    rows_sha256: str


def _load_object_file(path: Path, expected_type: str, label: str) -> EvidenceFile:
    data = path.read_bytes()
    value = parse_json_bytes(data)
    obj = _as_object(value)
    if obj is None:
        raise BundleError("INADMISSIBLE_SCHEMA", [f"{label}: top-level value is not an object"])
    if obj.get("object_type") != expected_type:
        raise BundleError(
            "INADMISSIBLE_SCHEMA",
            [f"{label}: object_type is not {expected_type!r}"],
        )
    return EvidenceFile(
        path=path, label=label, data=data, value=obj, sha256=sha256_bytes(data))


def _evidence_path(bundle_dir: Path, relative: str, label: str) -> Path:
    if relative == "" or relative.startswith("/") or ".." in relative.split("/"):
        raise BundleError("INADMISSIBLE_SCHEMA", [f"{label}: invalid relative evidence path"])
    candidate = bundle_dir / relative
    try:
        resolved = candidate.resolve(strict=False)
    except OSError as error:
        raise BundleError("INADMISSIBLE_SCHEMA", [f"{label}: evidence path cannot be resolved"]) from error
    if resolved != candidate:
        raise BundleError("INADMISSIBLE_SCHEMA", [f"{label}: symbolic or aliased evidence paths are refused"])
    return candidate


def _load_role(bundle_dir: Path, spec: JsonObject, role: str) -> RoleEvidence:
    _check = list(spec)
    if _check != list(ROLE_BUNDLE_KEYS):
        raise BundleError(
            "INADMISSIBLE_ORDER" if set(_check) == set(ROLE_BUNDLE_KEYS) else "INADMISSIBLE_SCHEMA",
            [f"bundle:{role}: evidence object order or exact field set is invalid"],
        )
    paths: dict[str, Path] = {}
    for key in ROLE_BUNDLE_KEYS:
        if key == "custody_attestations":
            continue
        value = spec.get(key)
        if not isinstance(value, str):
            raise BundleError("INADMISSIBLE_SCHEMA", [f"bundle:{role}:{key}: invalid relative path"])
        paths[key] = _evidence_path(bundle_dir, value, f"bundle:{role}:{key}")
    custody_values = spec.get("custody_attestations")
    if not isinstance(custody_values, list) or not custody_values or not all(
            isinstance(item, str) for item in custody_values):
        raise BundleError("INADMISSIBLE_SCHEMA", [f"bundle:{role}: custody_attestations invalid"])
    custody_paths = [
        _evidence_path(bundle_dir, cast(str, item), f"bundle:{role}:custody_attestations")
        for item in custody_values
    ]
    missing = [f"{role}:{key}" for key, path in paths.items() if not path.exists()]
    missing.extend(
        f"{role}:custody_attestations[{index}]"
        for index, path in enumerate(custody_paths)
        if not path.exists()
    )
    if missing:
        raise BundleError("INCOMPLETE_EVIDENCE", [f"missing evidence slot: {item}" for item in missing])
    rows_path = paths["label_rows"]
    rows_data = rows_path.read_bytes()
    rows = parse_label_rows_bytes(rows_data)
    return RoleEvidence(
        declaration=_load_object_file(
            paths["role_declaration"], "SourceRoleDeclaration", f"{role}:role_declaration"),
        frozen=_load_object_file(
            paths["frozen_input_manifest"], "FrozenInputManifest", f"{role}:frozen_input_manifest"),
        ledger=_load_object_file(
            paths["dependency_ledger"], "DependencyLedger", f"{role}:dependency_ledger"),
        custody=tuple(
            _load_object_file(
                path, "CustodyAttestation", f"{role}:custody_attestations[{index}]")
            for index, path in enumerate(custody_paths)
        ),
        production=_load_object_file(
            paths["production_run_manifest"], "ProductionRunManifest", f"{role}:production_run_manifest"),
        batch=_load_object_file(
            paths["label_batch_manifest"], "LabelBatchManifest", f"{role}:label_batch_manifest"),
        rows_path=rows_path,
        rows_data=rows_data,
        rows=rows,
        rows_sha256=sha256_bytes(rows_data),
    )


def _validate_canonical_bytes(file: EvidenceFile) -> str | None:
    try:
        canonical = canonical_json_bytes(file.value)
    except (RecursionError, ValueError, OverflowError):
        return f"{file.label}: value cannot be canonically serialized within strict numeric or nesting limits"
    if file.data != canonical:
        return f"{file.label}: bytes are not canonical compact JSON plus one LF"
    return None


def _graph_defects(
    ledger: JsonObject,
    role: str,
    other_role: str,
    rows_sha256: str,
    other_rows_sha256: str,
    forbidden_edge_types: set[str],
    production_lane_id: str,
    frozen_inputs: dict[str, JsonObject],
) -> tuple[list[str], list[str]]:
    """Return (dependency defects, contamination defects) for one declared closure."""
    dependency: list[str] = []
    contamination: list[str] = []
    artifacts_value = ledger.get("artifacts")
    edges_value = ledger.get("edges")
    if not isinstance(artifacts_value, list) or not isinstance(edges_value, list):
        return [f"{role}: dependency closure is not structurally validated"], []
    artifacts: dict[str, JsonObject] = {}
    for item in artifacts_value:
        artifact = _as_object(item)
        if artifact is not None and isinstance(artifact.get("artifact_id"), str):
            artifacts[cast(str, artifact["artifact_id"])] = artifact
    for artifact_id, artifact in artifacts.items():
        if artifact.get("sha256") == other_rows_sha256:
            contamination.append(
                f"{role}: dependency closure declares bytes identical to the other role's sealed rows")
        if artifact.get("producer_role") in {"shared", "external"}:
            frozen = frozen_inputs.get(artifact_id)
            if frozen is None:
                dependency.append(f"{role}: shared or external dependency is absent from frozen inputs")
            elif frozen.get("sha256") != artifact.get("sha256"):
                dependency.append(f"{role}: shared or external dependency hash differs from frozen inputs")
    adjacency: dict[str, list[str]] = {artifact_id: [] for artifact_id in artifacts}
    for item in edges_value:
        edge = _as_object(item)
        if edge is None:
            continue
        parent = edge.get("parent_artifact_id")
        child = edge.get("child_artifact_id")
        if not isinstance(parent, str) or not isinstance(child, str):
            dependency.append(f"{role}: edge endpoint is not an artifact identifier")
            continue
        if parent not in artifacts or child not in artifacts:
            dependency.append(f"{role}: edge endpoint outside declared artifact closure")
            continue
        if artifacts[parent].get("sha256") != edge.get("parent_sha256"):
            dependency.append(f"{role}: parent hash does not match artifact declaration")
        if artifacts[child].get("sha256") != edge.get("child_sha256"):
            dependency.append(f"{role}: child hash does not match artifact declaration")
        adjacency[parent].append(child)
        if isinstance(edge.get("edge_type"), str) and cast(str, edge["edge_type"]) in forbidden_edge_types:
            contamination.append(f"{role}: forbidden edge type {edge['edge_type']}")
        if edge.get("custody_lane_id") != production_lane_id:
            dependency.append(f"{role}: dependency edge custody lane does not match production lane")
    color: dict[str, int] = {}
    cycle = False
    # Iterative depth-first traversal: hostile dependency depth must consume governed
    # memory linearly, never the Python call stack. The iterator form preserves the same
    # white/grey/black cycle semantics as recursive DFS without a recursion ceiling.
    for artifact_id in artifacts:
        if color.get(artifact_id, 0) != 0:
            continue
        color[artifact_id] = 1
        traversal: list[tuple[str, Iterator[str]]] = [
            (artifact_id, iter(adjacency.get(artifact_id, [])))
        ]
        while traversal:
            node, child_iterator = traversal[-1]
            descended = False
            for child in child_iterator:
                child_color = color.get(child, 0)
                if child_color == 1:
                    cycle = True
                elif child_color == 0:
                    color[child] = 1
                    traversal.append((child, iter(adjacency.get(child, []))))
                    descended = True
                    break
            if not descended:
                color[node] = 2
                traversal.pop()
    if cycle:
        dependency.append(f"{role}: dependency graph contains a cycle")

    terminals = [
        artifact_id for artifact_id, artifact in artifacts.items()
        if artifact.get("kind") == "label_rows" and artifact.get("producer_role") == role
    ]
    if len(terminals) != 1:
        dependency.append(f"{role}: dependency closure does not have exactly one own label_rows terminal")
        return dependency, contamination
    terminal = terminals[0]
    if artifacts[terminal].get("sha256") != rows_sha256:
        dependency.append(f"{role}: terminal label_rows artifact hash is not the sealed rows hash")

    ancestors: set[str] = set()
    reverse: dict[str, list[str]] = {artifact_id: [] for artifact_id in artifacts}
    for parent, children in adjacency.items():
        for child in children:
            reverse[child].append(parent)
    stack = [terminal]
    while stack:
        node = stack.pop()
        for parent in reverse.get(node, []):
            if parent not in ancestors:
                ancestors.add(parent)
                stack.append(parent)
    for artifact_id in artifacts:
        if artifact_id != terminal and artifact_id not in ancestors:
            dependency.append(f"{role}: artifact does not reach the production output closure")
    for artifact_id in frozen_inputs:
        if artifact_id not in ancestors:
            dependency.append(f"{role}: frozen input does not reach the production output closure")
    for artifact_id in sorted(ancestors):
        artifact = artifacts[artifact_id]
        artifact_digest = _opaque_identifier_digest(artifact_id)
        if not reverse.get(artifact_id):
            frozen = frozen_inputs.get(artifact_id)
            if frozen is None:
                dependency.append(
                    f"{role}: production source artifact digest {artifact_digest} is absent from frozen inputs")
            elif frozen.get("sha256") != artifact.get("sha256"):
                dependency.append(
                    f"{role}: production source artifact digest {artifact_digest} hash differs from frozen inputs")
        if artifact.get("producer_role") == other_role and artifact.get("output_derived") is True:
            contamination.append(
                f"{role}: transitive dependency path reaches output-derived artifact "
                f"produced by {other_role}"
            )
    return dependency, contamination


def verdict_overclaim_defects(value: JsonValue) -> list[str]:
    """Detect attempts to launder policy conformance into science, independence, or arm selection."""
    defects: list[str] = []
    # Iterative traversal keeps hostile nesting a validation cost rather than a Python
    # recursion crash. Ordering is deterministic because children are pushed in reverse.
    stack: list[tuple[JsonValue, str]] = [(value, "verdict")]
    while stack:
        item, path = stack.pop()
        if isinstance(item, str):
            normalized = re.sub(r"[^A-Z0-9]+", "_", item.upper())
            for token in sorted(OVERCLAIM_TOKENS):
                if token in normalized:
                    defects.append(f"{path}: forbidden overclaim token {token}")
        elif isinstance(item, list):
            for index in range(len(item) - 1, -1, -1):
                stack.append((item[index], f"{path}[{index}]"))
        elif isinstance(item, dict):
            entries = list(item.items())
            for key, child in reversed(entries):
                stack.append((child, f"{path}.{key}"))
                stack.append((key, f"{path}.<key>"))

    obj = _as_object(value)
    if obj is not None:
        if obj.get("proof_class") != PROOF_CLASS:
            defects.append("verdict: proof_class is not policy_conformance_not_independence")
        if obj.get("scientific_effect") != "none":
            defects.append("verdict: scientific_effect is not none")
        if obj.get("arm_selection_effect") != "none":
            defects.append("verdict: arm_selection_effect is not none")
        if obj.get("owner_decision_required") is not True:
            defects.append("verdict: owner_decision_required is not true")
    return defects


def validate_verdict_object(obj: JsonObject) -> list[str]:
    """Validate the exact public verdict shape and its anti-overclaiming invariants."""
    schema_errors: list[str] = []
    order_errors: list[str] = []
    _check_keys(obj, VERDICT_KEYS, "verdict", schema_errors, order_errors)
    if obj.get("object_type") != "PairwiseAdmissibilityVerdict":
        schema_errors.append("verdict: object_type mismatch")
    if obj.get("schema_rev") != SCHEMA_REV:
        schema_errors.append("verdict: schema_rev mismatch")
    if not _closed_string_member(obj.get("status"), STATUSES):
        schema_errors.append("verdict: status outside closed fail-closed enum")
    if not _nonempty_string(obj.get("verdict_id")):
        schema_errors.append("verdict: verdict_id invalid")
    reason_codes = obj.get("reason_codes")
    if not isinstance(reason_codes, list) or not all(_closed_string_member(item, REASON_CODES) for item in reason_codes):
        schema_errors.append("verdict: reason_codes contain a value outside the closed enum")
    if not _string_list(obj.get("reason_details"), nonempty=False):
        schema_errors.append("verdict: reason_details invalid")
    if not _is_hash(obj.get("policy_id_sha256")) or not _is_hash(obj.get("policy_sha256")):
        schema_errors.append("verdict: policy binding invalid")
    for role in ROLES:
        role_obj = _as_object(obj.get(role))
        if role_obj is None:
            schema_errors.append(f"verdict: {role} summary is not an object")
        else:
            _check_keys(role_obj, VERDICT_ROLE_KEYS, f"verdict:{role}", schema_errors, order_errors)
            if role_obj.get("role_id") != role:
                schema_errors.append(f"verdict:{role}: role_id mismatch")
            if not _is_hash(role_obj.get("source_instance_id_sha256")):
                schema_errors.append(f"verdict:{role}: source_instance_id_sha256 invalid")
            if any(
                not _is_hash(role_obj.get(key))
                for key in (
                    "role_declaration_sha256",
                    "frozen_input_manifest_sha256",
                    "production_run_manifest_sha256",
                    "label_rows_sha256",
                    "label_batch_manifest_sha256",
                    "dependency_ledger_sha256",
                )
            ):
                schema_errors.append(f"verdict:{role}: evidence hash invalid")
            if not _hash_list(role_obj.get("custody_attestation_sha256s")):
                schema_errors.append(f"verdict:{role}: custody hashes invalid")
            classes = role_obj.get("attestation_classes")
            if not isinstance(classes, list) or not all(_closed_string_member(item, ATTESTATION_CLASSES) for item in classes):
                schema_errors.append(f"verdict:{role}: attestation classes invalid")
    counts = _as_object(obj.get("object_validation_counts"))
    if counts is None:
        schema_errors.append("verdict: object_validation_counts is not an object")
    else:
        _check_keys(counts, VERDICT_COUNT_KEYS, "verdict counts", schema_errors, order_errors)
        for key in VERDICT_COUNT_KEYS:
            if not _plain_int(counts.get(key)):
                schema_errors.append(f"verdict counts: {key} is not a strict non-negative integer")
    if obj.get("proof_class") != PROOF_CLASS:
        schema_errors.append("verdict: proof_class overclaims independence")
    if obj.get("scientific_effect") != "none" or obj.get("arm_selection_effect") != "none":
        schema_errors.append("verdict: scientific or arm-selection effect is not none")
    if obj.get("owner_decision_required") is not True:
        schema_errors.append("verdict: owner_decision_required is not true")
    if obj.get("limitation") != NO_INDEPENDENCE_LIMITATION:
        schema_errors.append("verdict: required no-independence limitation is absent or weakened")
    if not _is_timestamp(obj.get("created_utc")):
        schema_errors.append("verdict: created_utc invalid")
    schema_errors.extend(verdict_overclaim_defects(obj))
    if _contains_identifier(obj):
        schema_errors.append("verdict: identifier-shaped string present")
    return order_errors + schema_errors


def evaluate_bundle_dir(bundle_dir: Path, *, created_utc: str) -> JsonObject:
    """Evaluate one synthetic evidence bundle and return the pairwise admissibility verdict.

    The evaluation is deterministic for fixed input bytes and ``created_utc``. It consumes
    only declared synthetic evidence files. It does not inspect or produce corpus labels and
    cannot be used as input to ``compare_label_sources.py``.
    """
    if not _is_timestamp(created_utc):
        raise ValueError("created_utc must be an exact RFC3339 UTC timestamp ending in Z")
    bundle_dir = bundle_dir.resolve()
    try:
        bundle_file = _load_object_file(
            _evidence_path(bundle_dir, "bundle.json", "bundle"), "LsaEvidenceBundle", "bundle")
        bundle = bundle_file.value
        if list(bundle) != list(BUNDLE_KEYS):
            if set(bundle) == set(BUNDLE_KEYS):
                raise BundleError("INADMISSIBLE_ORDER", ["bundle: object member order invalid"])
            raise BundleError("INADMISSIBLE_SCHEMA", ["bundle: exact field set invalid"])
        if bundle.get("schema_rev") != SCHEMA_REV or bundle.get("status_scope") != STATUS_SCOPE:
            raise BundleError("INADMISSIBLE_SCHEMA", ["bundle: schema revision or status scope invalid"])
        for key in ("bundle_id", "policy", "sample_plan"):
            if not isinstance(bundle.get(key), str) or cast(str, bundle[key]) == "":
                raise BundleError("INADMISSIBLE_SCHEMA", [f"bundle: {key} invalid"])
        if not _is_timestamp(bundle.get("created_utc")):
            raise BundleError("INADMISSIBLE_SCHEMA", ["bundle: created_utc invalid"])
        policy_path = _evidence_path(bundle_dir, cast(str, bundle["policy"]), "bundle:policy")
        sample_plan_path = _evidence_path(
            bundle_dir, cast(str, bundle["sample_plan"]), "bundle:sample_plan")
        missing_references = [
            label for label, path in (("policy", policy_path), ("sample_plan", sample_plan_path))
            if not path.exists()
        ]
        if missing_references:
            raise BundleError(
                "INCOMPLETE_EVIDENCE",
                [f"missing evidence slot: {label}" for label in missing_references],
            )
        policy = _load_object_file(policy_path, "AdmissibilityPolicy", "policy")
        sample_plan_file = _load_object_file(sample_plan_path, "FrozenSamplePlan", "sample_plan")
        reference_spec = _as_object(bundle.get("reference"))
        candidate_spec = _as_object(bundle.get("candidate"))
        if reference_spec is None or candidate_spec is None:
            raise BundleError("INADMISSIBLE_SCHEMA", ["bundle: role evidence entries are not objects"])
        roles = {
            "reference": _load_role(bundle_dir, reference_spec, "reference"),
            "candidate": _load_role(bundle_dir, candidate_spec, "candidate"),
        }
    except StrictJsonError as error:
        status = "INADMISSIBLE_DUPLICATE_KEY" if error.duplicate_key else "INADMISSIBLE_SCHEMA"
        return _failure_verdict(status, [str(error)], created_utc)
    except BundleError as error:
        return _failure_verdict(error.status, error.reasons, created_utc)
    except OSError as error:
        return _failure_verdict(
            "INCOMPLETE_EVIDENCE",
            [f"evidence file could not be read ({type(error).__name__})"], created_utc)

    schema_errors: list[str] = []
    order_errors: list[str] = []
    coverage_errors: list[str] = []
    hash_errors: list[str] = []
    custody_errors: list[str] = []
    dependency_errors: list[str] = []
    contamination_errors: list[str] = []

    policy_schema_errors: list[str] = []
    policy_order_errors: list[str] = []
    _validate_policy(policy.value, policy_schema_errors, policy_order_errors)
    policy_canonical_error = _validate_canonical_bytes(policy)
    if policy_canonical_error is not None:
        policy_schema_errors.append(f"policy: {policy_canonical_error}")
    if policy_schema_errors or policy_order_errors:
        return _failure_verdict(
            "POLICY_INVALID", policy_order_errors + policy_schema_errors, created_utc)

    _validate_sample_plan(sample_plan_file.value, schema_errors, order_errors)
    for label, file in (("sample plan", sample_plan_file), ("bundle", bundle_file)):
        canonical_error = _validate_canonical_bytes(file)
        if canonical_error is not None:
            schema_errors.append(f"{label}: {canonical_error}")

    for file in (policy, sample_plan_file, bundle_file):
        if _contains_identifier(file.value):
            schema_errors.append(f"{file.label}: identifier-shaped string present in synthetic-only evidence")
    for role, evidence in roles.items():
        for file in (
            evidence.declaration, evidence.frozen, evidence.ledger, *evidence.custody,
            evidence.production, evidence.batch,
        ):
            if _contains_identifier(file.value):
                schema_errors.append(f"{file.label}: identifier-shaped string present in synthetic-only evidence")
        if any(_contains_identifier(row) for row in evidence.rows):
            schema_errors.append(f"{role}: identifier-shaped string present in synthetic-only rows")
        _validate_role(evidence.declaration.value, schema_errors, order_errors)
        _validate_frozen(evidence.frozen.value, schema_errors, order_errors)
        _validate_ledger(evidence.ledger.value, schema_errors, order_errors)
        for custody in evidence.custody:
            _validate_custody(custody.value, schema_errors, order_errors)
        _validate_production(evidence.production.value, schema_errors, order_errors)
        _validate_batch(evidence.batch.value, schema_errors, order_errors)
        for file in (
            evidence.declaration, evidence.frozen, evidence.ledger, *evidence.custody,
            evidence.production, evidence.batch,
        ):
            canonical_error = _validate_canonical_bytes(file)
            if canonical_error is not None:
                schema_errors.append(f"{role}: {canonical_error}")

    if schema_errors:
        return _failure_verdict("INADMISSIBLE_SCHEMA", schema_errors, created_utc)
    if order_errors:
        return _failure_verdict("INADMISSIBLE_ORDER", order_errors, created_utc)

    samples_value = sample_plan_file.value.get("samples")
    samples = [cast(JsonObject, item) for item in cast(list[JsonValue], samples_value)]
    for role, evidence in roles.items():
        row_schema, row_order, row_coverage = _validate_rows(evidence.rows, samples, role)
        schema_errors.extend(row_schema)
        order_errors.extend(row_order)
        coverage_errors.extend(row_coverage)
        expected_rows = b"".join(canonical_json_bytes(row) for row in evidence.rows)
        if evidence.rows_data != expected_rows:
            order_errors.append(f"{role}: rows are not canonical JSONL bytes in schema order")
    if schema_errors:
        return _failure_verdict("INADMISSIBLE_SCHEMA", schema_errors, created_utc)
    if order_errors:
        return _failure_verdict("INADMISSIBLE_ORDER", order_errors, created_utc)
    if coverage_errors:
        return _failure_verdict("INADMISSIBLE_COVERAGE", coverage_errors, created_utc)

    first_key = _canonical_key_hash(cast(str, samples[0]["clip_id"]), cast(int, samples[0]["sample_index"]))
    last_key = _canonical_key_hash(cast(str, samples[-1]["clip_id"]), cast(int, samples[-1]["sample_index"]))
    sample_order_sha = sha256_bytes(canonical_json_bytes(cast(JsonValue, samples)))

    object_ids: dict[str, str] = {}
    all_files: list[EvidenceFile] = [bundle_file, policy, sample_plan_file]
    for evidence in roles.values():
        all_files.extend([
            evidence.declaration, evidence.frozen, evidence.ledger, *evidence.custody,
            evidence.production, evidence.batch,
        ])
    primary_identity_keys = {
        "LsaEvidenceBundle": "bundle_id",
        "AdmissibilityPolicy": "policy_id",
        "FrozenSamplePlan": "sample_plan_id",
        "FrozenInputManifest": "manifest_id",
        "SourceRoleDeclaration": "source_instance_id",
        "DependencyLedger": "ledger_id",
        "CustodyAttestation": "attestation_id",
        "ProductionRunManifest": "run_id",
        "LabelBatchManifest": "batch_id",
    }
    for file in all_files:
        object_type = cast(str, file.value["object_type"])
        identity_key = primary_identity_keys[object_type]
        value = file.value.get(identity_key)
        if isinstance(value, str):
            previous = object_ids.get(value)
            if previous is not None:
                identity_digest = _opaque_identifier_digest(value)
                schema_errors.append(
                    f"duplicate object identity digest {identity_digest} across {previous} and {object_type}")
            object_ids[value] = object_type
    if schema_errors:
        return _failure_verdict("INADMISSIBLE_SCHEMA", schema_errors, created_utc)

    forbidden = set(cast(list[JsonValue], policy.value["forbidden_edge_types"]))
    for role, evidence in roles.items():
        other = "candidate" if role == "reference" else "reference"
        declaration = evidence.declaration.value
        frozen = evidence.frozen.value
        production = evidence.production.value
        batch = evidence.batch.value
        ledger = evidence.ledger.value

        if declaration.get("role_id") != role or ledger.get("role_id") != role:
            schema_errors.append(f"{role}: role identity inconsistent across evidence objects")
        if production.get("role_id") != role or batch.get("role_id") != role:
            schema_errors.append(f"{role}: production or batch role identity mismatch")
        if declaration.get("dependency_ledger_id") != ledger.get("ledger_id"):
            hash_errors.append(f"{role}: role declaration does not bind the dependency ledger identity")
        if declaration.get("output_manifest_id") != batch.get("batch_id"):
            hash_errors.append(f"{role}: role declaration does not bind the output batch identity")
        declared_custody = declaration.get("custody_attestation_ids")
        actual_custody = [item.value.get("attestation_id") for item in evidence.custody]
        if declared_custody != actual_custody:
            hash_errors.append(f"{role}: custody attestation identity list does not match declaration")
        if frozen.get("sample_plan_sha256") != sample_plan_file.sha256:
            hash_errors.append(f"{role}: frozen input manifest does not hash-bind the sample plan")
        if frozen.get("sample_plan_id") != sample_plan_file.value.get("sample_plan_id"):
            hash_errors.append(f"{role}: frozen input manifest does not bind the sample-plan identity")
        frozen_inputs = cast(list[JsonValue], frozen["input_artifacts"])
        frozen_by_id = {
            cast(str, cast(JsonObject, artifact)["artifact_id"]): cast(JsonObject, artifact)
            for artifact in frozen_inputs
        }
        shared_ids = cast(list[JsonValue], frozen["shared_input_artifact_ids"])
        if any(item not in frozen_by_id for item in shared_ids):
            dependency_errors.append(f"{role}: shared input reference is outside the frozen input manifest")
        ledger_artifacts = cast(list[JsonValue], evidence.ledger.value["artifacts"])
        shared_id_values = [item for item in shared_ids if isinstance(item, str)]
        shared_id_set = set(shared_id_values)
        if len(shared_id_set) != len(shared_id_values):
            dependency_errors.append(f"{role}: shared input artifact identifiers contain duplicates")
        shared_ledger_ids = {
            artifact_id
            for artifact in ledger_artifacts
            if isinstance(artifact, dict)
            for artifact_id in [artifact.get("artifact_id")]
            if isinstance(artifact_id, str) and artifact.get("producer_role") == "shared"
        }
        if shared_ledger_ids != shared_id_set:
            dependency_errors.append(
                f"{role}: shared dependency disclosure does not exactly match frozen shared input set")
        bindable_artifact_hashes = {
            cast(str, artifact.get("sha256")) for artifact in frozen_by_id.values()
        }
        bindable_artifact_hashes.update(
            cast(str, cast(JsonObject, artifact).get("sha256")) for artifact in ledger_artifacts
        )
        for identity_key in ("model_identity", "prompt_identity", "training_identity"):
            digest = _identity_digest(declaration.get(identity_key))
            if digest is not None and digest not in bindable_artifact_hashes:
                hash_errors.append(
                    f"{role}: {identity_key} digest is not bound to frozen input or dependency closure")
        sample_artifacts = [
            artifact for artifact in frozen_by_id.values() if artifact.get("kind") == "sample_plan"]
        preprocessing_artifacts = [
            artifact for artifact in frozen_by_id.values()
            if artifact.get("kind") == "preprocessing_config"]
        if len(sample_artifacts) != 1 or sample_artifacts[0].get("sha256") != sample_plan_file.sha256:
            hash_errors.append(f"{role}: frozen inputs do not contain exactly the sealed sample-plan artifact")
        if len(preprocessing_artifacts) != 1 or preprocessing_artifacts[0].get("sha256") != frozen.get("preprocessing_sha256"):
            hash_errors.append(f"{role}: preprocessing hash is not bound to exactly one frozen artifact")
        if frozen.get("sample_order_sha256") != sample_order_sha:
            hash_errors.append(f"{role}: frozen input manifest does not hash-bind exact sample order")
        if frozen.get("manifest_id") != production.get("input_manifest_id"):
            hash_errors.append(f"{role}: production does not cite the frozen input manifest identity")
        if production.get("input_manifest_sha256") != evidence.frozen.sha256:
            hash_errors.append(f"{role}: production does not hash-bind the frozen input manifest")
        if production.get("output_batch_manifest_id") != batch.get("batch_id"):
            hash_errors.append(f"{role}: production does not cite the batch manifest identity")
        if production.get("output_batch_manifest_sha256") != evidence.batch.sha256:
            hash_errors.append(f"{role}: production does not hash-bind the batch manifest")
        if production.get("output_rows_sha256") != evidence.rows_sha256:
            hash_errors.append(f"{role}: production does not hash-bind sealed rows")
        if batch.get("rows_sha256") != evidence.rows_sha256:
            hash_errors.append(f"{role}: batch manifest rows hash differs from sealed rows")
        if batch.get("sample_plan_sha256") != sample_plan_file.sha256:
            hash_errors.append(f"{role}: batch manifest sample-plan hash mismatch")
        if batch.get("first_row_key_sha256") != first_key or batch.get("last_row_key_sha256") != last_key:
            hash_errors.append(f"{role}: batch first/last row-order hashes mismatch")
        if batch.get("row_count") != len(evidence.rows):
            coverage_errors.append(f"{role}: batch row count mismatch")
        other_rows_sha256 = roles["candidate" if role == "reference" else "reference"].rows_sha256
        dep, contamination = _graph_defects(
            ledger, role, other, evidence.rows_sha256, other_rows_sha256, cast(set[str], forbidden),
            cast(str, evidence.declaration.value["production_lane_id"]), frozen_by_id)
        dependency_errors.extend(dep)
        contamination_errors.extend(contamination)

    if schema_errors:
        return _failure_verdict("INADMISSIBLE_SCHEMA", schema_errors, created_utc)
    if hash_errors:
        return _failure_verdict("INADMISSIBLE_HASH_MISMATCH", hash_errors, created_utc)
    if coverage_errors:
        return _failure_verdict("INADMISSIBLE_COVERAGE", coverage_errors, created_utc)

    ref = roles["reference"]
    cand = roles["candidate"]
    shared_maps: dict[str, dict[str, str]] = {}
    frozen_maps: dict[str, dict[str, str]] = {}
    dependency_maps: dict[str, dict[str, str]] = {}
    for role, evidence in roles.items():
        frozen = evidence.frozen.value
        frozen_inputs = cast(list[JsonValue], frozen["input_artifacts"])
        frozen_by_id = {
            cast(str, cast(JsonObject, artifact)["artifact_id"]): cast(JsonObject, artifact)
            for artifact in frozen_inputs
        }
        shared_ids = cast(list[JsonValue], frozen["shared_input_artifact_ids"])
        shared_maps[role] = {
            artifact_id: cast(str, frozen_by_id[artifact_id].get("sha256"))
            for artifact_id in shared_ids
            if isinstance(artifact_id, str) and artifact_id in frozen_by_id
        }
        frozen_maps[role] = {
            artifact_id: artifact_sha
            for artifact_id, artifact in frozen_by_id.items()
            for artifact_sha in [artifact.get("sha256")]
            if isinstance(artifact_sha, str)
        }
        ledger_artifacts = cast(list[JsonValue], evidence.ledger.value["artifacts"])
        dependency_maps[role] = {
            artifact_id: artifact_sha
            for artifact in ledger_artifacts
            if isinstance(artifact, dict)
            for artifact_id in [artifact.get("artifact_id")]
            for artifact_sha in [artifact.get("sha256")]
            if (
                isinstance(artifact_id, str)
                and isinstance(artifact_sha, str)
                and artifact.get("producer_role") in {"shared", "external"}
            )
        }
    if shared_maps["reference"] != shared_maps["candidate"]:
        dependency_errors.append(
            "reference/candidate shared input artifact identity/hash maps differ")
    common_frozen_ids = frozen_maps["reference"].keys() & frozen_maps["candidate"].keys()
    for artifact_id in sorted(common_frozen_ids):
        artifact_digest = _opaque_identifier_digest(artifact_id)
        if frozen_maps["reference"][artifact_id] != frozen_maps["candidate"][artifact_id]:
            dependency_errors.append(
                f"frozen input artifact digest {artifact_digest} has different bytes across roles")
        if artifact_id not in shared_maps["reference"] or artifact_id not in shared_maps["candidate"]:
            dependency_errors.append(
                f"frozen input artifact digest {artifact_digest} is common to both roles but not disclosed as shared")
    reference_ids_by_hash: dict[str, set[str]] = {}
    candidate_ids_by_hash: dict[str, set[str]] = {}
    for artifact_id, artifact_sha in frozen_maps["reference"].items():
        reference_ids_by_hash.setdefault(artifact_sha, set()).add(artifact_id)
    for artifact_id, artifact_sha in frozen_maps["candidate"].items():
        candidate_ids_by_hash.setdefault(artifact_sha, set()).add(artifact_id)
    for artifact_sha in sorted(reference_ids_by_hash.keys() & candidate_ids_by_hash.keys()):
        identity_pair = (
            reference_ids_by_hash[artifact_sha], candidate_ids_by_hash[artifact_sha])
        if len(identity_pair[0]) != 1 or len(identity_pair[1]) != 1 or identity_pair[0] != identity_pair[1]:
            dependency_errors.append(
                "byte-identical frozen inputs have divergent artifact identities across roles")
            continue
        artifact_id = next(iter(identity_pair[0]))
        artifact_digest = _opaque_identifier_digest(artifact_id)
        if artifact_id not in shared_maps["reference"] or artifact_id not in shared_maps["candidate"]:
            dependency_errors.append(
                f"byte-identical frozen input artifact digest {artifact_digest} is not disclosed as shared")
    common_dependency_ids = dependency_maps["reference"].keys() & dependency_maps["candidate"].keys()
    for artifact_id in sorted(common_dependency_ids):
        if dependency_maps["reference"][artifact_id] != dependency_maps["candidate"][artifact_id]:
            artifact_digest = _opaque_identifier_digest(artifact_id)
            dependency_errors.append(
                f"shared/external artifact digest {artifact_digest} has different hashes across roles")

    if ref.declaration.value.get("production_lane_id") == cand.declaration.value.get("production_lane_id"):
        custody_errors.append("roles were produced in the same lane")
    if ref.declaration.value.get("source_instance_id") == cand.declaration.value.get("source_instance_id"):
        custody_errors.append("roles share one source instance identity")
    ref_custodians = {str(item.value.get("custodian_id")) for item in ref.custody}
    cand_custodians = {str(item.value.get("custodian_id")) for item in cand.custody}
    if ref_custodians & cand_custodians:
        custody_errors.append("roles share a custodian identity")
    for role, evidence in roles.items():
        other_evidence = roles["candidate" if role == "reference" else "reference"]
        other_rows_hash = other_evidence.rows_sha256
        production = evidence.production.value
        if production.get("lane_id") != evidence.declaration.value.get("production_lane_id"):
            custody_errors.append(f"{role}: production lane does not match declared production lane")
        if production.get("cross_lane_reads") != []:
            custody_errors.append(f"{role}: production declares cross-lane reads")
        if production.get("agreement_metrics_read") is not False:
            custody_errors.append(f"{role}: agreement metrics were read before sealing")
        if production.get("other_role_output_read") is not False:
            custody_errors.append(f"{role}: other-role output was read before sealing")
        if production.get("selection_or_threshold_updated_after_output_seen") is not False:
            custody_errors.append(f"{role}: selection or threshold changed after output exposure")
        if cast(str, production.get("start_utc")) > cast(str, production.get("end_utc")):
            custody_errors.append(f"{role}: production end precedes start")
        if cast(str, evidence.frozen.value.get("sealed_utc")) > cast(str, production.get("start_utc")):
            custody_errors.append(f"{role}: production starts before frozen inputs are sealed")
        if cast(str, production.get("end_utc")) > cast(str, evidence.batch.value.get("sealed_utc")):
            custody_errors.append(f"{role}: label batch is sealed before production ends")
        input_artifacts = cast(list[JsonValue], evidence.frozen.value["input_artifacts"])
        frozen_input_hashes = {
            cast(str, cast(JsonObject, artifact)["sha256"]) for artifact in input_artifacts
        }
        for custody in evidence.custody:
            value = custody.value
            if value.get("lane_id") != evidence.declaration.value.get("production_lane_id"):
                custody_errors.append(f"{role}: custody lane does not match declared production lane")
            if cast(str, value.get("lane_created_before_utc")) > cast(str, production.get("start_utc")):
                custody_errors.append(f"{role}: custody lane was created after production started")
            if cast(str, value.get("lane_sealed_after_utc")) < cast(str, evidence.batch.value.get("sealed_utc")):
                custody_errors.append(f"{role}: custody lane sealed before the label batch")
            read_hashes = set(cast(list[JsonValue], value.get("read_set_hashes")))
            if not frozen_input_hashes <= read_hashes:
                custody_errors.append(f"{role}: custody read set omits a declared frozen input hash")
            if evidence.rows_sha256 not in cast(list[JsonValue], value.get("write_set_hashes")):
                custody_errors.append(f"{role}: custody write set does not include sealed rows hash")
            if other_rows_hash in cast(list[JsonValue], value.get("read_set_hashes")):
                custody_errors.append(f"{role}: custody read set includes other-role rows")
            declarations = cast(JsonObject, value["forbidden_read_declaration"])
            if any(declarations[key] is not False for key in FORBIDDEN_READ_KEYS):
                custody_errors.append(f"{role}: forbidden read declaration is affirmative")
            if value.get("shared_mutable_cache_used") is not False:
                custody_errors.append(f"{role}: shared mutable cache was used")

    if dependency_errors:
        return _failure_verdict("INADMISSIBLE_DEPENDENCY", dependency_errors, created_utc)
    if contamination_errors:
        return _failure_verdict(
            "INADMISSIBLE_CONTAMINATED_LINEAGE", contamination_errors, created_utc)
    if custody_errors:
        return _failure_verdict("INADMISSIBLE_CUSTODY", custody_errors, created_utc)

    verdict = _make_verdict(
        STATUS_POSITIVE,
        [],
        policy,
        roles,
        created_utc,
        dependency_edges=sum(len(cast(list[JsonValue], evidence.ledger.value["edges"])) for evidence in roles.values()),
        custody_count=sum(len(evidence.custody) for evidence in roles.values()),
    )
    defects = validate_verdict_object(verdict)
    if defects:
        raise AssertionError("internal verdict constructor produced an invalid verdict: " + "; ".join(defects))
    return verdict


def _role_summary(role: str, evidence: RoleEvidence) -> JsonObject:
    return {
        "role_id": role,
        "source_instance_id_sha256": _opaque_identifier_digest(
            cast(str, evidence.declaration.value["source_instance_id"])),
        "role_declaration_sha256": evidence.declaration.sha256,
        "frozen_input_manifest_sha256": evidence.frozen.sha256,
        "production_run_manifest_sha256": evidence.production.sha256,
        "label_rows_sha256": evidence.rows_sha256,
        "label_batch_manifest_sha256": evidence.batch.sha256,
        "dependency_ledger_sha256": evidence.ledger.sha256,
        "custody_attestation_sha256s": [item.sha256 for item in evidence.custody],
        "attestation_classes": [cast(str, item.value["attestation_class"]) for item in evidence.custody],
    }


def _make_verdict(
    status: str,
    reasons: list[str],
    policy: EvidenceFile,
    roles: dict[str, RoleEvidence],
    created_utc: str,
    *,
    dependency_edges: int,
    custody_count: int,
) -> JsonObject:
    evidence_count = 3 + sum(5 + len(evidence.custody) for evidence in roles.values())
    seed = canonical_json_bytes({
        "status": status,
        "policy": policy.sha256,
        "reference_rows": roles["reference"].rows_sha256,
        "candidate_rows": roles["candidate"].rows_sha256,
    })
    verdict: JsonObject = {
        "object_type": "PairwiseAdmissibilityVerdict",
        "schema_rev": SCHEMA_REV,
        "verdict_id": "lsa-verdict-" + sha256_bytes(seed)[:16],
        "status": status,
        "reason_codes": cast(JsonValue, list(reasons)),
        "reason_details": cast(JsonValue, list(reasons)),
        "policy_id_sha256": _opaque_identifier_digest(cast(str, policy.value["policy_id"])),
        "policy_sha256": policy.sha256,
        "reference": _role_summary("reference", roles["reference"]),
        "candidate": _role_summary("candidate", roles["candidate"]),
        "object_validation_counts": {
            "evidence_objects": evidence_count,
            "reference_rows": len(roles["reference"].rows),
            "candidate_rows": len(roles["candidate"].rows),
            "dependency_edges": dependency_edges,
            "custody_attestations": custody_count,
        },
        "proof_class": PROOF_CLASS,
        "scientific_effect": "none",
        "arm_selection_effect": "none",
        "owner_decision_required": True,
        "limitation": NO_INDEPENDENCE_LIMITATION,
        "created_utc": created_utc,
    }
    return verdict


def _safe_reason_details(reasons: list[str]) -> list[str]:
    """Keep failure review detail useful without letting hostile evidence write claims."""
    safe: list[str] = []
    for reason in reasons:
        normalized = re.sub(r"[^A-Z0-9]+", "_", reason.upper())
        if (any(token in normalized for token in OVERCLAIM_TOKENS)
                or IDENTIFIER_RE.search(reason)):
            safe.append("detail suppressed because hostile evidence text hit the anti-overclaim or identifier screen")
        else:
            safe.append(reason)
    return safe


def _failure_verdict(status: str, reasons: list[str], created_utc: str) -> JsonObject:
    """Failure shape used before enough trusted evidence exists to bind role summaries.

    The object still has the same public keys, but evidence-specific hashes are zero digests
    and counts are zero; this is explicit absence, not an estimate or partial measurement.
    """
    zero = "0" * 64
    safe_reasons = _safe_reason_details(reasons)
    def empty_role(role: str) -> JsonObject:
        return {
            "role_id": role,
            "source_instance_id_sha256": zero,
            "role_declaration_sha256": zero,
            "frozen_input_manifest_sha256": zero,
            "production_run_manifest_sha256": zero,
            "label_rows_sha256": zero,
            "label_batch_manifest_sha256": zero,
            "dependency_ledger_sha256": zero,
            "custody_attestation_sha256s": [],
            "attestation_classes": [],
        }

    failure_seed = canonical_json_bytes({
        "status": status,
        "reason_details": cast(JsonValue, list(safe_reasons)),
    })
    verdict: JsonObject = {
        "object_type": "PairwiseAdmissibilityVerdict",
        "schema_rev": SCHEMA_REV,
        "verdict_id": "lsa-verdict-" + sha256_bytes(failure_seed)[:16],
        "status": status,
        "reason_codes": [REASON_CODE_BY_STATUS.get(status, "schema_invalid")],
        "reason_details": cast(JsonValue, list(safe_reasons)),
        "policy_id_sha256": zero,
        "policy_sha256": zero,
        "reference": empty_role("reference"),
        "candidate": empty_role("candidate"),
        "object_validation_counts": {
            "evidence_objects": 0,
            "reference_rows": 0,
            "candidate_rows": 0,
            "dependency_edges": 0,
            "custody_attestations": 0,
        },
        "proof_class": PROOF_CLASS,
        "scientific_effect": "none",
        "arm_selection_effect": "none",
        "owner_decision_required": True,
        "limitation": NO_INDEPENDENCE_LIMITATION,
        "created_utc": created_utc,
    }
    defects = validate_verdict_object(verdict)
    if defects:
        raise AssertionError("failure verdict constructor produced an invalid verdict: " + "; ".join(defects))
    return verdict
