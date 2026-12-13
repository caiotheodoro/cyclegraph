"""Pinned RAFT-small checkpoint admission.

The checkpoint is numerical input bytes, not a mutable cache detail. Acquisition is a
preflight act: bytes are admitted only when their exact length and sha256 match the registered
pin. Measurement then reads those verified local bytes before model construction and never
uses torchvision's constructor-triggered cache/download path.
"""

from __future__ import annotations

import hashlib
import os
import stat
import sys
import tempfile
import urllib.request
from pathlib import Path

RAFT_CHECKPOINT_NAME = "raft_small_C_T_V2-01064c6d.pth"
RAFT_CHECKPOINT_URL = "https://download.pytorch.org/models/raft_small_C_T_V2-01064c6d.pth"
RAFT_CHECKPOINT_SHA256 = "01064c6dba73b0fc9fc8edf772248560a00a3acfd62ac6677e9eeebad9680e27"
RAFT_CHECKPOINT_BYTES = 4006189


def checkpoint_path(torch_home: Path | None = None) -> Path:
    """The pinned checkpoint's torch-hub cache location."""
    root = torch_home
    if root is None:
        root = Path(os.environ.get("TORCH_HOME", str(Path.home() / ".cache" / "torch")))
    return root / "hub" / "checkpoints" / RAFT_CHECKPOINT_NAME


def _inspect_checkpoint_once(path: Path) -> tuple[list[str], dict[str, object], bytes | None]:
    """Inspect and read a candidate once, returning the exact bytes that were verified."""
    record: dict[str, object] = {
        "checkpoint_name": RAFT_CHECKPOINT_NAME,
        "registered_sha256": RAFT_CHECKPOINT_SHA256,
        "registered_bytes": RAFT_CHECKPOINT_BYTES,
    }
    refusals: list[str] = []
    try:
        initial = path.lstat()
    except FileNotFoundError:
        record["status"] = "absent"
        return ["RAFT checkpoint is absent before model construction"], record, None
    except OSError as exc:
        record["status"] = "unreadable"
        return [f"RAFT checkpoint cannot be inspected before model construction: {exc}"], record, None
    if stat.S_ISLNK(initial.st_mode) or not stat.S_ISREG(initial.st_mode):
        record["status"] = "not-regular-file"
        return ["RAFT checkpoint is not a regular non-symlink file before model construction"], record, None
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        record["status"] = "unreadable"
        return [f"RAFT checkpoint cannot be opened as a regular non-symlink file: {exc}"], record, None
    try:
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode):
            record["status"] = "not-regular-file"
            return ["RAFT checkpoint did not open as a regular file"], record, None
        with os.fdopen(fd, "rb", closefd=False) as handle:
            data = handle.read()
    except OSError as exc:
        record["status"] = "unreadable"
        return [f"RAFT checkpoint cannot be read before model construction: {exc}"], record, None
    finally:
        os.close(fd)
    sha256 = hashlib.sha256(data).hexdigest()
    verified = sha256 == RAFT_CHECKPOINT_SHA256 and len(data) == RAFT_CHECKPOINT_BYTES
    record.update({
        "status": "pass" if verified else "mismatch",
        "actual_sha256": sha256,
        "actual_bytes": len(data),
        "verified_before_model_construction": verified,
    })
    if len(data) != RAFT_CHECKPOINT_BYTES:
        refusals.append(
            f"RAFT checkpoint length is {len(data)}, not registered {RAFT_CHECKPOINT_BYTES}")
    if sha256 != RAFT_CHECKPOINT_SHA256:
        refusals.append(
            f"RAFT checkpoint sha256 is {sha256}, not registered {RAFT_CHECKPOINT_SHA256}")
    return refusals, record, data


def inspect_checkpoint(path: Path) -> tuple[list[str], dict[str, object]]:
    """Verify exact checkpoint bytes at `path` without executing them."""
    refusals, record, _data = _inspect_checkpoint_once(path)
    return refusals, record


def verified_checkpoint_bytes(torch_home: Path | None = None) -> tuple[bytes, dict[str, object]]:
    """Read exact verified checkpoint bytes or raise before any model construction.

    The returned bytes are the same bytes whose length/hash were checked; there is no
    verify-then-re-read substitution window inside this admission boundary.
    """
    path = checkpoint_path(torch_home)
    refusals, record, data = _inspect_checkpoint_once(path)
    if refusals or data is None:
        raise RuntimeError("; ".join(refusals))
    return data, record


def _write_once(path: Path, data: bytes) -> bool:
    """Write cache bytes only when absent; false means another writer won the race."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = -1
    temporary_name = ""
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
            temporary.write(data)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary_name = temporary.name
        os.link(temporary_name, path)
        directory_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        return True
    except FileExistsError:
        return False
    finally:
        if temporary_name:
            try:
                os.unlink(temporary_name)
            except OSError:
                pass
        if fd >= 0:
            os.close(fd)


def ensure_checkpoint(cache_root: Path) -> tuple[list[str], dict[str, object]]:
    """Acquire or verify the pinned checkpoint in `cache_root` as a preflight act."""
    path = checkpoint_path(cache_root)
    refusals, record = inspect_checkpoint(path)
    if not refusals:
        record["acquisition"] = "already-present-verified"
        return [], record
    if path.exists():
        record["acquisition"] = "refused-existing-mismatch"
        return refusals, record

    try:
        with urllib.request.urlopen(RAFT_CHECKPOINT_URL, timeout=30) as response:
            data = response.read(RAFT_CHECKPOINT_BYTES + 1)
    except (OSError, urllib.error.URLError) as exc:
        record["acquisition"] = "download-failed"
        return [f"RAFT checkpoint preflight download failed: {exc}"], record
    sha256 = hashlib.sha256(data).hexdigest()
    record.update({
        "actual_sha256": sha256,
        "actual_bytes": len(data),
        "download_url": RAFT_CHECKPOINT_URL,
    })
    if len(data) != RAFT_CHECKPOINT_BYTES or sha256 != RAFT_CHECKPOINT_SHA256:
        record["acquisition"] = "download-mismatch-not-admitted"
        return ["downloaded RAFT checkpoint bytes do not match the registered length/hash"], record
    if _write_once(path, data):
        record["acquisition"] = "downloaded-verified-admitted"
    else:
        # A concurrent preflight may have won the race. Admission is still only the exact pin.
        race_refusals, race_record = inspect_checkpoint(path)
        record.update(race_record)
        if race_refusals:
            record["acquisition"] = "race-existing-mismatch"
            return race_refusals, record
        record["acquisition"] = "concurrently-present-verified"
    record["status"] = "pass"
    record["verified_before_model_construction"] = True
    return [], record


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print("usage: raft_checkpoint.py TORCH_CACHE_ROOT", file=sys.stderr)
        return 2
    refusals, record = ensure_checkpoint(Path(args[0]))
    if refusals:
        print("REFUSING: " + "; ".join(refusals), file=sys.stderr)
        return 2
    print(
        "RAFT checkpoint admitted before measurement: "
        f"sha256={record.get('actual_sha256', RAFT_CHECKPOINT_SHA256)} "
        f"bytes={record.get('actual_bytes', RAFT_CHECKPOINT_BYTES)} "
        f"acquisition={record.get('acquisition')}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
