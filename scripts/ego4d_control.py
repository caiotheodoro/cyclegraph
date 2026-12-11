#!/usr/bin/env python3
"""Offline prefreeze harness for the Ego4D side of NC-dc.

This script is deliberately not the measurement. It validates a candidate Ego4D control
sample manifest, checks the two governance gates that must exist before any licensed frame
bytes are touched, and -- only after those gates pass -- writes a local work order that a
future registered measurement runner can consume. It does not download, decode, label,
score, aggregate, write `results/ego4d_control_side.json`, or write a verdict.

Nothing here registers a sample. The manifest's registration fields are evidence that an
owner decision already happened elsewhere; this harness reads them fail-closed and cannot
create them. Nothing here proves licence acceptance either: the licence file is only the
owner's machine-readable attestation that the external browser acceptance has happened.

Every governance and input path is a required argument. There is no sample seed, sample
size, video choice, media location, licence file, or label source in a default.

Manifest schema `ego4d-control-manifest/v1`::

    {
      "schema": "ego4d-control-manifest/v1",
      "corpus": "ego4d",
      "sample_id": "owner-chosen opaque id",
      "registered": false,
      "registration": {
        "status": "unregistered",
        "decision_id": null,
        "evidence_sha256": null,
        "seed": null
      },
      "source": {"revision": "source revision named by the owner", "licence": "Ego4D"},
      "segments": [
        {
          "segment_id": "owner-manifest id",
          "video_uid": "source video id",
          "media_relpath": "relative/path/in/local/root.mp4",
          "media_sha256": "64 lowercase hex chars",
          "start_s": 0.0,
          "end_s": 1.0,
          "fps": 30.0,
          "width": 1920,
          "height": 1080
        }
      ]
    }

The hash and geometry fields bind an existing local input; they are not a sample design.
`evidence_sha256` is the hash of owner-held registration evidence supplied after governance.
Preflight must be given that local evidence file and binds its bytes to the hash before any
media bytes are read; the harness still cannot prove the external decision's content or
authority. The optional seed field is a pass-through for whatever registered design the owner
separately fixes; the harness neither requires nor chooses one. Synthetic tests use temporary
files only.

The licence gate is a small JSON object, not a credential and not proof of the external legal
act::

    {
      "schema": "ego4d-licence-attestation/v1",
      "corpus": "ego4d",
      "licence_revision": "revision/text the owner attests to",
      "accepted": true,
      "attested_by_role": "owner",
      "attestation_sha256": "64 lowercase hex chars binding owner-held evidence"
    }

Licence evidence is bound the same way: the attestation JSON carries only the hash, and the
preflight command requires the owner-held local evidence file whose bytes produce that hash.
Neither evidence file is a credential, and this harness accepts no credential argument or
environment input. Evidence contents never enter the work order.

The `adapt` command reads only owner-prepared metadata extraction rows in
`ego4d-control-source-rows/v1` (`video_uid`, `clip_uid`, local media path/hash, clip start
and end, fps, width and height) and writes the unregistered candidate above. That command
performs no filtering, sampling, shuffling, cap, or reordering and never opens media bytes.
It is an offline format adapter, not an Ego4D downloader or licence authority.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from artifact_io import atomic_write_text  # noqa: E402
from cyclegraph.estimation.controls import PRIMARY_MAPPING, Side  # noqa: E402

MANIFEST_SCHEMA = "ego4d-control-manifest/v1"
LICENCE_SCHEMA = "ego4d-licence-attestation/v1"
WORK_ORDER_SCHEMA = "ego4d-control-work-order/v1"
SUMMARY_SCHEMA = "ego4d-control-manifest-summary/v1"
SOURCE_ROWS_SCHEMA = "ego4d-control-source-rows/v1"
CORPUS = "ego4d"
DECISION_ID = re.compile(r"^D\d+$")
CHUNK = 1024 * 1024
PROTECTED_RESULT_NAMES = frozenset({
    "ego4d_control_side.json", "factory_side.json", "nc_duty_cycle.json",
    "nc_frequency.json", "measurement_card.json",
})


class HarnessError(ValueError):
    """A malformed input or a governance gate that must stop before media bytes are read."""


@dataclass(frozen=True, slots=True)
class Registration:
    status: Literal["registered", "unregistered"]
    decision_id: str | None
    evidence_sha256: str | None
    seed: int | None


@dataclass(frozen=True, slots=True)
class Segment:
    segment_id: str
    video_uid: str
    media_relpath: str
    media_sha256: str
    start_s: float
    end_s: float
    fps: float
    width: int
    height: int


@dataclass(frozen=True, slots=True)
class ControlManifest:
    sample_id: str
    registered: bool
    registration: Registration
    source_revision: str
    source_licence: str
    segments: tuple[Segment, ...]
    manifest_sha256: str


@dataclass(frozen=True, slots=True)
class LicenceAttestation:
    licence_revision: str
    attestation_sha256: str


@dataclass(frozen=True, slots=True)
class LocalSegment:
    segment: Segment
    byte_size: int


def _json_object(value: object, where: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise HarnessError(f"{where} must be a JSON object")
    return cast(dict[str, object], value)


def _exact_keys(obj: dict[str, object], expected: frozenset[str], where: str) -> None:
    keys = frozenset(obj)
    if keys != expected:
        missing = sorted(expected - keys)
        extra = sorted(keys - expected)
        detail: list[str] = []
        if missing:
            detail.append("missing " + ",".join(missing))
        if extra:
            detail.append("unexpected " + ",".join(extra))
        raise HarnessError(f"{where} has the wrong fields ({'; '.join(detail)})")


def _string(obj: dict[str, object], key: str, where: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise HarnessError(f"{where}.{key} must be a non-empty string")
    return value


def _boolean(obj: dict[str, object], key: str, where: str) -> bool:
    value = obj.get(key)
    if not isinstance(value, bool):
        raise HarnessError(f"{where}.{key} must be true or false, stated")
    return value


def _number(obj: dict[str, object], key: str, where: str, *, minimum: float,
            exclusive: bool) -> float:
    value = obj.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise HarnessError(f"{where}.{key} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise HarnessError(f"{where}.{key} must be finite")
    if (exclusive and number <= minimum) or (not exclusive and number < minimum):
        relation = "greater than" if exclusive else "at least"
        raise HarnessError(f"{where}.{key} must be {relation} {minimum}")
    return number


def _integer(obj: dict[str, object], key: str, where: str) -> int:
    value = obj.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise HarnessError(f"{where}.{key} must be a positive integer")
    return value


def _sha256_text(value: object, where: str) -> str:
    if not isinstance(value, str) or len(value) != 64:
        raise HarnessError(f"{where} must be 64 lowercase hexadecimal characters")
    if any(ch not in "0123456789abcdef" for ch in value):
        raise HarnessError(f"{where} must be lowercase hexadecimal")
    return value


def _nullable_sha256(value: object, where: str) -> str | None:
    return None if value is None else _sha256_text(value, where)


def _relative_media_path(value: object, where: str) -> str:
    if not isinstance(value, str) or not value:
        raise HarnessError(f"{where} must be a non-empty relative path")
    if "://" in value or value.startswith(("\\\\", "//")) or "\\" in value:
        raise HarnessError(f"{where} must be a local relative path, never a URL")
    path = Path(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise HarnessError(f"{where} must stay below the local media root")
    return value


def _load_json_file(path: Path, what: str) -> tuple[dict[str, object], bytes]:
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise HarnessError(f"{what} is not readable: {path}") from error
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HarnessError(f"{what} is not well-formed JSON: {path}") from error
    return _json_object(value, what), raw


def parse_registration(value: object) -> Registration:
    obj = _json_object(value, "manifest.registration")
    _exact_keys(obj, frozenset({"status", "decision_id", "evidence_sha256", "seed"}),
                "manifest.registration")
    status = obj.get("status")
    if status not in ("registered", "unregistered"):
        raise HarnessError("manifest.registration.status must be registered or unregistered")
    decision = obj.get("decision_id")
    if decision is not None:
        if not isinstance(decision, str) or DECISION_ID.fullmatch(decision) is None:
            raise HarnessError("manifest.registration.decision_id must be null or a decision id")
    evidence = _nullable_sha256(
        obj.get("evidence_sha256"), "manifest.registration.evidence_sha256")
    seed_value = obj.get("seed")
    if seed_value is not None and (isinstance(seed_value, bool) or not isinstance(seed_value, int)):
        raise HarnessError("manifest.registration.seed must be null or an integer")
    return Registration(status=status, decision_id=decision, evidence_sha256=evidence,
                        seed=seed_value)


def parse_segment(value: object, index: int) -> Segment:
    where = f"manifest.segments[{index}]"
    obj = _json_object(value, where)
    _exact_keys(obj, frozenset({
        "segment_id", "video_uid", "media_relpath", "media_sha256", "start_s", "end_s",
        "fps", "width", "height"}), where)
    start = _number(obj, "start_s", where, minimum=0.0, exclusive=False)
    end = _number(obj, "end_s", where, minimum=start, exclusive=True)
    return Segment(
        segment_id=_string(obj, "segment_id", where),
        video_uid=_string(obj, "video_uid", where),
        media_relpath=_relative_media_path(obj.get("media_relpath"), f"{where}.media_relpath"),
        media_sha256=_sha256_text(obj.get("media_sha256"), f"{where}.media_sha256"),
        start_s=start,
        end_s=end,
        fps=_number(obj, "fps", where, minimum=0.0, exclusive=True),
        width=_integer(obj, "width", where),
        height=_integer(obj, "height", where),
    )


def parse_source_segment(value: object, index: int) -> Segment:
    """One owner-prepared Ego4D metadata extraction row, mapped without selection or filtering."""
    where = f"source_rows.rows[{index}]"
    obj = _json_object(value, where)
    _exact_keys(obj, frozenset({
        "video_uid", "clip_uid", "media_relpath", "media_sha256", "clip_start_s",
        "clip_end_s", "fps", "width", "height"}), where)
    adapted = {
        "segment_id": obj.get("clip_uid"),
        "video_uid": obj.get("video_uid"),
        "media_relpath": obj.get("media_relpath"),
        "media_sha256": obj.get("media_sha256"),
        "start_s": obj.get("clip_start_s"),
        "end_s": obj.get("clip_end_s"),
        "fps": obj.get("fps"),
        "width": obj.get("width"),
        "height": obj.get("height"),
    }
    return parse_segment(adapted, index)


def load_source_rows(path: Path) -> tuple[Segment, ...]:
    """Read the adapter input. This is metadata only; the command never opens media bytes."""
    obj, _ = _load_json_file(path, "Ego4D source rows")
    _exact_keys(obj, frozenset({"schema", "corpus", "rows"}), "Ego4D source rows")
    if obj.get("schema") != SOURCE_ROWS_SCHEMA:
        raise HarnessError(f"source rows schema must be {SOURCE_ROWS_SCHEMA}")
    if obj.get("corpus") != CORPUS:
        raise HarnessError("source rows corpus must be ego4d")
    rows = obj.get("rows")
    if not isinstance(rows, list) or not rows:
        raise HarnessError("source_rows.rows must be a non-empty array")
    segments = tuple(parse_source_segment(row, k) for k, row in enumerate(rows))
    ids = [segment.segment_id for segment in segments]
    if len(ids) != len(set(ids)):
        raise HarnessError("source row clip_uid values must be unique")
    return segments


def load_manifest(path: Path) -> ControlManifest:
    obj, raw = _load_json_file(path, "Ego4D control manifest")
    _exact_keys(obj, frozenset({
        "schema", "corpus", "sample_id", "registered", "registration", "source", "segments"}),
        "Ego4D control manifest")
    if obj.get("schema") != MANIFEST_SCHEMA:
        raise HarnessError(f"manifest schema must be {MANIFEST_SCHEMA}")
    if obj.get("corpus") != CORPUS:
        raise HarnessError("manifest corpus must be ego4d")
    registered = _boolean(obj, "registered", "manifest")
    registration = parse_registration(obj.get("registration"))
    if registered != (registration.status == "registered"):
        raise HarnessError("manifest.registered and manifest.registration.status disagree")
    if registration.status == "registered":
        if registration.decision_id is None or registration.evidence_sha256 is None:
            raise HarnessError(
                "a registered manifest needs decision_id and registration evidence_sha256")
    elif (registration.decision_id is not None or registration.evidence_sha256 is not None
          or registration.seed is not None):
        raise HarnessError("an unregistered manifest cannot carry registration evidence")

    source = _json_object(obj.get("source"), "manifest.source")
    _exact_keys(source, frozenset({"revision", "licence"}), "manifest.source")
    rows = obj.get("segments")
    if not isinstance(rows, list) or not rows:
        raise HarnessError("manifest.segments must be a non-empty array")
    segments = tuple(parse_segment(row, k) for k, row in enumerate(rows))
    ids = [segment.segment_id for segment in segments]
    if len(ids) != len(set(ids)):
        raise HarnessError("manifest segment_id values must be unique")
    return ControlManifest(
        sample_id=_string(obj, "sample_id", "manifest"), registered=registered,
        registration=registration, source_revision=_string(source, "revision", "manifest.source"),
        source_licence=_string(source, "licence", "manifest.source"), segments=segments,
        manifest_sha256=hashlib.sha256(raw).hexdigest())


def load_licence(path: Path) -> LicenceAttestation:
    obj, _ = _load_json_file(path, "Ego4D licence attestation")
    _exact_keys(obj, frozenset({
        "schema", "corpus", "licence_revision", "accepted", "attested_by_role",
        "attestation_sha256"}), "Ego4D licence attestation")
    if obj.get("schema") != LICENCE_SCHEMA:
        raise HarnessError(f"licence attestation schema must be {LICENCE_SCHEMA}")
    if obj.get("corpus") != CORPUS:
        raise HarnessError("licence attestation corpus must be ego4d")
    if not _boolean(obj, "accepted", "licence attestation"):
        raise HarnessError("the owner attestation does not say the Ego4D licence is accepted")
    if obj.get("attested_by_role") != "owner":
        raise HarnessError("licence attestation must be attested_by_role 'owner'")
    return LicenceAttestation(
        licence_revision=_string(obj, "licence_revision", "licence attestation"),
        attestation_sha256=_sha256_text(obj.get("attestation_sha256"),
                                        "licence attestation.attestation_sha256"))


def manifest_summary(manifest: ControlManifest) -> dict[str, object]:
    """A validation summary. It is schema evidence only, not control evidence."""
    return {
        "schema": SUMMARY_SCHEMA,
        "valid": True,
        "corpus": CORPUS,
        "sample_id": manifest.sample_id,
        "registered": manifest.registered,
        "registration_status": manifest.registration.status,
        "source_revision": manifest.source_revision,
        "n_segments": len(manifest.segments),
        "manifest_sha256": manifest.manifest_sha256,
    }


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def bind_evidence_file(path: Path, expected_sha256: str, what: str) -> None:
    """Bind an owner-held local governance file by hash without copying its content.

    This is a consistency gate, not proof of the external legal or registration act. It is
    intentionally before media verification so a self-asserted marker cannot unlock bytes.
    """
    try:
        resolved = path.resolve(strict=True)
    except OSError as error:
        raise HarnessError(f"{what} is absent locally") from error
    if not resolved.is_file():
        raise HarnessError(f"{what} is not a regular local file")
    if resolved.stat().st_size <= 0:
        raise HarnessError(f"{what} is empty")
    if _sha256_file(resolved) != expected_sha256:
        raise HarnessError(f"{what} does not match its stated sha256")


def _inside_root(root: Path, path: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def verify_media(manifest: ControlManifest, media_root: Path) -> tuple[LocalSegment, ...]:
    """Bind already-local files by hash. This function is never reached before the gates."""
    try:
        root = media_root.resolve(strict=True)
    except OSError as error:
        raise HarnessError("the local media root does not exist; this harness never downloads") from error
    if not root.is_dir():
        raise HarnessError("the local media root is not a directory")
    out: list[LocalSegment] = []
    bound: dict[str, tuple[int, str]] = {}
    for segment in manifest.segments:
        candidate = root / segment.media_relpath
        try:
            resolved = candidate.resolve(strict=True)
        except OSError as error:
            raise HarnessError("a manifest media file is absent locally; this harness never downloads") from error
        if not _inside_root(root, resolved):
            raise HarnessError("a manifest media path escapes the local media root")
        if not resolved.is_file():
            raise HarnessError("a manifest media path is not a regular local file")
        if segment.media_relpath in bound:
            size, digest = bound[segment.media_relpath]
        else:
            size = resolved.stat().st_size
            if size <= 0:
                raise HarnessError("a manifest media file is empty")
            digest = _sha256_file(resolved)
            bound[segment.media_relpath] = (size, digest)
        if digest != segment.media_sha256:
            raise HarnessError("a local media file does not match its registered sha256")
        out.append(LocalSegment(segment=segment, byte_size=size))
    return tuple(out)


def read_factory_side(path: Path, label_source: str) -> None:
    """Check an optional factory side without making it a condition of control-side preparation."""
    obj, _ = _load_json_file(path, "factory side")
    try:
        side = Side.from_payload(obj)
    except (KeyError, TypeError, ValueError) as error:
        raise HarnessError("factory side is malformed") from error
    if not side.registered:
        raise HarnessError("factory side is present but is not a registered draw")
    if side.mapping != PRIMARY_MAPPING:
        raise HarnessError("factory side is not on the primary mapping")
    if side.label_source != label_source:
        raise HarnessError("factory side and requested control run use different label sources")


def refuse_output_path(path: Path) -> None:
    """A preflight work order is scratch evidence of readiness, never a measurement artifact."""
    resolved = path.resolve()
    lexical = path.absolute()
    results = (ROOT / "results").resolve()
    if _inside_root(results, resolved) or _inside_root(results, lexical):
        raise HarnessError("harness outputs may not be written under results/")
    if path.name.lower() in PROTECTED_RESULT_NAMES:
        raise HarnessError(f"{path.name} is a protected measurement-artifact name")
    if path.exists():
        raise HarnessError("refusing to overwrite an existing output path")
    if not path.parent.is_dir():
        raise HarnessError("the output directory does not exist")


def work_order(manifest: ControlManifest, licence: LicenceAttestation,
               media: tuple[LocalSegment, ...], label_source: str,
               *, factory_side_checked: bool) -> dict[str, object]:
    segments: list[dict[str, object]] = []
    for ordinal, item in enumerate(media):
        segment = item.segment
        segments.append({
            "ordinal": ordinal,
            "segment_id": segment.segment_id,
            "video_uid": segment.video_uid,
            "media_relpath": segment.media_relpath,
            "media_sha256": segment.media_sha256,
            "byte_size": item.byte_size,
            "start_s": segment.start_s,
            "end_s": segment.end_s,
            "fps": segment.fps,
            "width": segment.width,
            "height": segment.height,
        })
    return {
        "schema": WORK_ORDER_SCHEMA,
        "what_this_is": (
            "A local preflight work order for a future registered measurement runner. "
            "It is not a control-side measurement, not exposure evidence, and not a verdict."),
        "preflight_status": "inputs-bound",
        "measurement_performed": False,
        "local_only": {
            "contains_source_identifiers": True,
            "do_not_commit_or_publish": True,
            "reason": "execution input names source segments; only pooled registered outputs can be evidence",
        },
        "sample": {
            "corpus": CORPUS,
            "sample_id": manifest.sample_id,
            "registered": manifest.registered,
            "registration_status": manifest.registration.status,
            "decision_id": manifest.registration.decision_id,
            "evidence_sha256": manifest.registration.evidence_sha256,
            "seed": manifest.registration.seed,
            "source_revision": manifest.source_revision,
            "manifest_sha256": manifest.manifest_sha256,
        },
        "licence_attestation": {
            "licence_revision": licence.licence_revision,
            "attestation_sha256": licence.attestation_sha256,
            "note": "owner attestation only; the legal acceptance itself happened outside this program",
        },
        "governance_binding": {
            "registration_evidence_bound": True,
            "licence_evidence_bound": True,
            "evidence_contents_copied": False,
            "accepts_credentials": False,
            "note": "hash binding only; the harness cannot prove the external acts themselves",
        },
        "pipeline_boundary": {
            "mapping": PRIMARY_MAPPING,
            "label_source": label_source,
            "measurement_path": "the registered factory-side functions; no control-specific scoring shortcut",
            "factory_side_checked_against_label_source": factory_side_checked,
        },
        "verdict_boundary": {
            "writes_control_side": False,
            "writes_verdict": False,
            "factory_side_required_for_verdict": True,
            "judge": "scripts/judge_negative_control.py",
            "control_remains": "UNTESTED until both registered sides exist and the judge writes a verdict",
        },
        "segments": segments,
    }


def _required_argument_text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise HarnessError(f"--{name} must be a non-empty string")
    return value


def adapted_candidate_payload(segments: tuple[Segment, ...], *, sample_id: str,
                              source_revision: str) -> dict[str, object]:
    """The canonical unregistered candidate the adapter can write.

    The adapter has no authority to create registration evidence, so every registration
    field is explicitly null/unregistered. It also preserves the input rows as the whole
    owner-supplied sample: there is no filter, shuffle, cap, seed, or reordering.
    """
    rows: list[dict[str, object]] = []
    for segment in segments:
        rows.append({
            "segment_id": segment.segment_id,
            "video_uid": segment.video_uid,
            "media_relpath": segment.media_relpath,
            "media_sha256": segment.media_sha256,
            "start_s": segment.start_s,
            "end_s": segment.end_s,
            "fps": segment.fps,
            "width": segment.width,
            "height": segment.height,
        })
    return {
        "schema": MANIFEST_SCHEMA,
        "corpus": CORPUS,
        "sample_id": sample_id,
        "registered": False,
        "registration": {
            "status": "unregistered",
            "decision_id": None,
            "evidence_sha256": None,
            "seed": None,
        },
        "source": {"revision": source_revision, "licence": "Ego4D licence acceptance required"},
        "segments": rows,
    }


def adapt_command(args: argparse.Namespace) -> int:
    out = Path(cast(str, args.out))
    refuse_output_path(out)
    sample_id = _required_argument_text(args.sample_id, "sample-id")
    source_revision = _required_argument_text(args.source_revision, "source-revision")
    segments = load_source_rows(Path(cast(str, args.source_rows)))
    payload = adapted_candidate_payload(segments, sample_id=sample_id,
                                        source_revision=source_revision)
    atomic_write_text(out, json.dumps(payload, indent=1, sort_keys=True) + "\n")
    print("control-adapter: unregistered candidate manifest written")
    return 0


def validate_manifest_command(args: argparse.Namespace) -> int:
    manifest = load_manifest(Path(cast(str, args.manifest)))
    print(json.dumps(manifest_summary(manifest), indent=1, sort_keys=True))
    return 0


def preflight_command(args: argparse.Namespace) -> int:
    out = Path(cast(str, args.out))
    refuse_output_path(out)
    manifest = load_manifest(Path(cast(str, args.manifest)))
    if not manifest.registered:
        raise HarnessError(
            "the Ego4D sample is unregistered; preflight stops before any media bytes are read")
    licence = load_licence(Path(cast(str, args.licence)))
    registration_evidence_sha256 = manifest.registration.evidence_sha256
    if registration_evidence_sha256 is None:
        raise HarnessError("a registered manifest carries no registration evidence hash")
    bind_evidence_file(Path(cast(str, args.registration_evidence)),
                       registration_evidence_sha256, "registration evidence")
    bind_evidence_file(Path(cast(str, args.licence_evidence)), licence.attestation_sha256,
                       "licence attestation evidence")
    label_source = cast(str, args.label_source)
    if args.factory_side is not None:
        read_factory_side(Path(cast(str, args.factory_side)), label_source)
    media = verify_media(manifest, Path(cast(str, args.media_root)))
    payload = work_order(manifest, licence, media, label_source,
                         factory_side_checked=args.factory_side is not None)
    atomic_write_text(out, json.dumps(payload, indent=1, sort_keys=True) + "\n")
    print("control-preflight: inputs bound; local work order written")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    adapt = sub.add_parser(
        "adapt", help="adapt owner-prepared Ego4D metadata rows to an unregistered candidate")
    adapt.add_argument("--source-rows", required=True)
    adapt.add_argument("--sample-id", required=True)
    adapt.add_argument("--source-revision", required=True)
    adapt.add_argument("--out", required=True)
    adapt.set_defaults(handler=adapt_command)

    validate = sub.add_parser(
        "validate-manifest", help="validate a candidate manifest without touching media")
    validate.add_argument("--manifest", required=True)
    validate.set_defaults(handler=validate_manifest_command)

    preflight = sub.add_parser(
        "preflight", help="fail-closed offline gate that writes only a local work order")
    preflight.add_argument("--manifest", required=True)
    preflight.add_argument("--licence", required=True)
    preflight.add_argument("--registration-evidence", required=True)
    preflight.add_argument("--licence-evidence", required=True)
    preflight.add_argument("--media-root", required=True)
    preflight.add_argument("--label-source", required=True,
                           choices=("judge", "probe", "human"))
    preflight.add_argument("--factory-side")
    preflight.add_argument("--out", required=True)
    preflight.set_defaults(handler=preflight_command)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.handler(args))
    except HarnessError as error:
        print(f"REFUSING: {error}", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"REFUSING: local input/output error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
