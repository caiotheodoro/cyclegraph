"""Write complete pipeline artifacts without exposing a partial file.

The measurement scripts produce two kinds of files. Complete artifacts -- verdict JSON,
aggregate JSON, and whole-output JSONL -- are written through here: a temporary sibling is
flushed, fsynced, closed, renamed over the target, and the parent directory is fsynced. A
failure before the rename leaves the prior target byte-for-byte intact and removes the
temporary file. Registered one-shot outcomes instead use `atomic_write_text_once`, whose
admission is no-replace hard-link creation rather than overwrite-capable rename.

Resumable detector/labeller/manifest outputs are deliberately different: they append rows as
work completes and are read back so an interrupted run can resume. Those writers must not use
`atomic_output` for the append itself; their boundary is documented on the writer. They do use
`atomic_write_text` when a resume rewrite replaces the file wholesale.

No schema, ordering, or bytes are changed by these helpers: the caller chooses the exact text
or bytes, and a successful write is exactly that payload.
"""

from __future__ import annotations

import json
import os
import secrets
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, BinaryIO, TextIO


def _open_temporary(target: Path) -> tuple[int, Path]:
    """Open a unique temporary sibling with ordinary create permissions.

    `tempfile` hard-codes mode 0600, while `Path.write_text` creates with mode 0666 masked by
    the process umask. `os.open` preserves that ordinary behaviour. When the target already
    exists its mode is copied, because replacing an artifact should not silently tighten or
    widen the permissions the pipeline operator chose.
    """
    for _ in range(100):
        temporary = target.with_name(
            f".{target.name}.{os.getpid()}.{secrets.token_hex(8)}.tmp")
        try:
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
        except FileExistsError:
            continue
        try:
            if target.exists():
                os.fchmod(fd, stat.S_IMODE(target.stat().st_mode))
        except BaseException:
            os.close(fd)
            temporary.unlink(missing_ok=True)
            raise
        return fd, temporary
    raise FileExistsError(f"could not create a unique temporary file beside {target}")


def _fsync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@contextmanager
def atomic_output(target: Path, *, encoding: str = "utf-8") -> Iterator[TextIO]:
    """A text handle whose contents become visible at `target` only on clean exit.

    The handle is a real streaming writer, so large JSONL artifacts are not materialised in
    memory. The visibility boundary is the whole file: an exception anywhere inside the
    context discards every row written to the temporary sibling and leaves the previous target
    untouched. Like any rename-based protocol, this is a single-file boundary; it cannot make
    two separate files commit as one transaction.
    """
    fd, temporary = _open_temporary(target)
    renamed = False
    try:
        try:
            handle = os.fdopen(fd, "w", encoding=encoding)
        except BaseException:
            os.close(fd)
            raise
        with handle:
            yield handle
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
        renamed = True
        _fsync_directory(target.parent)
    finally:
        if not renamed:
            temporary.unlink(missing_ok=True)


def atomic_write_text(target: Path, text: str, *, encoding: str = "utf-8") -> None:
    """Write exactly `text` to `target` through the single-file atomic protocol."""
    with atomic_output(target, encoding=encoding) as handle:
        handle.write(text)


def atomic_write_text_once(target: Path, text: str, *, encoding: str = "utf-8") -> None:
    """Write `text` through a no-replace single-file admission boundary.

    The complete payload is first serialized and fsynced at a unique temporary sibling. The
    target is then admitted with a hard-link creation, which fails atomically when the target
    already exists instead of replacing it. This is for write-once registered outcomes; the
    ordinary atomic writer deliberately remains available for generated artifacts whose
    regeneration is allowed.
    """
    fd, temporary = _open_temporary(target)
    admitted = False
    try:
        try:
            handle = os.fdopen(fd, "w", encoding=encoding)
        except BaseException:
            os.close(fd)
            raise
        with handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temporary, target)
        except FileExistsError:
            raise FileExistsError(f"write-once artifact already exists: {target}") from None
        admitted = True
        temporary.unlink()
        _fsync_directory(target.parent)
    finally:
        if not admitted:
            temporary.unlink(missing_ok=True)


@contextmanager
def atomic_output_bytes(target: Path) -> Iterator[BinaryIO]:
    """The `atomic_output` visibility boundary for a binary complete artifact."""
    fd, temporary = _open_temporary(target)
    renamed = False
    try:
        try:
            handle = os.fdopen(fd, "wb")
        except BaseException:
            os.close(fd)
            raise
        with handle:
            yield handle
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
        renamed = True
        _fsync_directory(target.parent)
    finally:
        if not renamed:
            temporary.unlink(missing_ok=True)


def atomic_write_bytes(target: Path, data: bytes) -> None:
    """Write exactly `data` to `target` through the single-file atomic protocol."""
    with atomic_output_bytes(target) as handle:
        handle.write(data)


class StrictJsonError(ValueError):
    """JSON input is not strict UTF-8 or contains a duplicate object key."""


def strict_json_loads_bytes(raw: bytes) -> Any:
    """Parse JSON bytes while rejecting duplicate object keys at every depth.

    Python's default parser silently keeps the last duplicate key. That is an object-binding
    hazard for custody evidence because a parser-visible value can differ from the value an
    auditor believes the bytes carried. This loader is deliberately small and total: decoding
    is strict UTF-8, duplicate keys are rejected recursively by `object_pairs_hook`,
    nonstandard non-finite constants, overflowing finite-float literals and integer literals beyond the canonical representable range are rejected, and
    the caller receives a typed failure instead of a parser-dependent shadowing result.
    """
    def object_hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise StrictJsonError(f"duplicate JSON object key: {key!r}")
            result[key] = value
        return result

    def reject_constant(token: str) -> Any:
        raise StrictJsonError(f"nonstandard JSON numeric constant: {token}")

    def finite_float(token: str) -> float:
        value = float(token)
        import math
        if not math.isfinite(value):
            raise StrictJsonError("JSON numeric literal exceeds the finite range")
        return value

    def strict_int(token: str) -> int:
        digit_count = len(token.lstrip("-"))
        if digit_count > 4300:
            raise StrictJsonError("JSON integer literal exceeds the representable range")
        try:
            return int(token)
        except ValueError as exc:
            raise StrictJsonError("JSON integer literal exceeds the representable range") from exc

    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise StrictJsonError(f"JSON input is not strict UTF-8: {exc}") from exc
    try:
        return json.loads(
            text,
            object_pairs_hook=object_hook,
            parse_constant=reject_constant,
            parse_float=finite_float,
            parse_int=strict_int,
        )
    except json.JSONDecodeError as exc:
        raise StrictJsonError(f"JSON input cannot be parsed: {exc}") from exc
    except RecursionError as exc:
        raise StrictJsonError("JSON input exceeds the parser nesting-depth boundary") from exc


def strict_json_loads_file(path: Path) -> Any:
    """Read and parse `path` with `strict_json_loads_bytes`."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise StrictJsonError(f"JSON input cannot be read: {exc}") from exc
    return strict_json_loads_bytes(raw)


class MalformedJsonlError(ValueError):
    """A nonblank JSONL row that automatic resume cannot attribute to a unit of work."""


def parse_jsonl_row(path: Path, line_number: int, line: str) -> Any:
    """Parse one row or fail with the append-only writer's exact corruption boundary.

    A well-formed partial clip is attributable through its `clip_id`, and a well-formed
    manifest row through its `shard`; either can be dropped or recognised as a unit. A row
    torn inside its JSON cannot be attributed at all. Automatic resume must not guess which
    unit owned it, because guessing wrong deletes finished work. The caller's boundary is
    therefore a refusal: move or repair the file deliberately before invoking the writer
    again.
    """
    try:
        return json.loads(line)
    except json.JSONDecodeError as error:
        raise MalformedJsonlError(
            f"{path}:{line_number}: malformed JSONL row is outside the automatic resume "
            f"boundary ({error.msg}); move or repair the file deliberately before resuming"
        ) from error


def flush_and_fsync(handle: TextIO) -> None:
    """The durability boundary of an intentionally incremental writer.

    Append-only resume outputs are not renamed: their rows are supposed to survive an
    interruption. Flushing alone reaches the kernel, not necessarily the disk. This helper is
    the point at which a detector/labeller clip or a manifest shard is durable enough for the
    writer's documented resume boundary; it does not make a partially written clip or shard
    complete, and the resume logic remains responsible for recognising that case.
    """
    handle.flush()
    os.fsync(handle.fileno())
