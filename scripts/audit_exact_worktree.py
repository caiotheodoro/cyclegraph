#!/usr/bin/env python3
"""Fail closed unless a harness worktree is exactly the regular files at HEAD.

This script is deliberately stdlib-only and is executed as a main program before the
comparator harness is mounted. It imports no repository module, so ignored bytecode or
extension payloads in the source checkout cannot influence the audit.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import stat
import subprocess
import sys


def git_environment() -> dict[str, str]:
    env = {key: os.environ[key] for key in ("PATH", "HOME", "TMPDIR", "TEMP", "TMP")
           if key in os.environ}
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["GIT_NO_REPLACE_OBJECTS"] = "1"
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = "/dev/null"
    return env


def git_command(*args: str) -> list[str]:
    return ["git", "--no-replace-objects", "-c", "core.fsmonitor=false", *args]


def git_bytes(root: Path, *args: str) -> bytes:
    result = subprocess.run(git_command(*args), cwd=root, capture_output=True,
                            check=False, env=git_environment())
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(f"git {' '.join(args)} failed: {detail or 'git error'}")
    return result.stdout


def git_text(root: Path, *args: str) -> str:
    return git_bytes(root, *args).decode("ascii", "strict").strip()


def valid_object_id(value: str, object_format: str) -> bool:
    expected = 40 if object_format == "sha1" else 64
    return len(value) == expected and all(char in "0123456789abcdef" for char in value)


def blob_object_id(payload: bytes, object_format: str) -> str:
    digest = hashlib.new(object_format)
    digest.update(f"blob {len(payload)}\0".encode("ascii") + payload)
    return digest.hexdigest()


def committed_entries(root: Path, commit: str, object_format: str) -> dict[str, tuple[str, str]]:
    tree = git_text(root, "rev-parse", "--verify", f"{commit}^{{tree}}")
    if not valid_object_id(tree, object_format):
        raise RuntimeError("malformed HEAD tree object id")
    listing = git_bytes(root, "ls-tree", "-r", "-z", "--full-tree", tree)
    entries: dict[str, tuple[str, str]] = {}
    for record in listing.split(b"\0"):
        if not record:
            continue
        try:
            meta, raw_name = record.split(b"\t", 1)
            mode_raw, type_raw, object_raw = meta.split(b" ", 2)
            mode = mode_raw.decode("ascii", "strict")
            entry_type = type_raw.decode("ascii", "strict")
            object_id = object_raw.decode("ascii", "strict")
            name = raw_name.decode("utf-8", "strict")
        except (ValueError, UnicodeDecodeError) as exc:
            raise RuntimeError("malformed or non-UTF-8 committed tree entry") from exc
        path = Path(name)
        if (not name or name.startswith(("/", "\\")) or path.is_absolute()
                or ".." in path.parts or "\\" in name):
            raise RuntimeError(f"unsafe committed path: {name!r}")
        if entry_type != "blob" or mode not in ("100644", "100755"):
            raise RuntimeError(f"committed non-regular file is outside harness custody: {name!r}")
        if not valid_object_id(object_id, object_format):
            raise RuntimeError(f"malformed committed blob object id: {name!r}")
        if name in entries:
            raise RuntimeError(f"duplicate committed tree path: {name!r}")
        entries[name] = (mode, object_id)
    if not entries:
        raise RuntimeError("committed tree has no regular files")
    return entries


def raise_walk_error(error: OSError) -> None:
    raise RuntimeError(f"harness directory cannot be enumerated: {error}") from error


def worktree_files(root: Path) -> dict[str, Path]:
    files: dict[str, Path] = {}
    for directory, dirnames, filenames in os.walk(
            root, followlinks=False, onerror=raise_walk_error):
        current = Path(directory)
        for dirname in list(dirnames):
            candidate = current / dirname
            relative = candidate.relative_to(root).as_posix()
            if relative == ".git":
                dirnames.remove(dirname)
                continue
            if candidate.is_symlink():
                raise RuntimeError(f"symlinked directory payload in harness: {relative!r}")
            if dirname == ".git":
                raise RuntimeError(f"nested git metadata payload in harness: {relative!r}")
        for filename in filenames:
            candidate = current / filename
            relative = candidate.relative_to(root).as_posix()
            if relative in files:
                raise RuntimeError(f"duplicate harness path: {relative!r}")
            files[relative] = candidate
    return files


def audit(root: Path, expected_commit: str) -> int:
    object_format = git_text(root, "rev-parse", "--show-object-format")
    if object_format not in ("sha1", "sha256"):
        raise RuntimeError(f"unsupported git object format: {object_format!r}")
    head = git_text(root, "rev-parse", "--verify", "HEAD^{commit}")
    if head != expected_commit or not valid_object_id(head, object_format):
        raise RuntimeError("harness HEAD does not equal the launcher-resolved commit")
    entries = committed_entries(root, head, object_format)
    files = worktree_files(root)
    missing = sorted(set(entries) - set(files))
    extra = sorted(set(files) - set(entries))
    if missing or extra:
        raise RuntimeError(
            f"harness file set differs from committed tree; missing={missing[:4]} extra={extra[:4]}")
    for relative, (git_mode, object_id) in sorted(entries.items()):
        path = files[relative]
        try:
            metadata = path.stat()
        except OSError as exc:
            raise RuntimeError(f"committed harness file cannot be read: {relative!r}") from exc
        if path.is_symlink() or not stat.S_ISREG(metadata.st_mode):
            raise RuntimeError(f"committed harness path is not a regular file: {relative!r}")
        payload = path.read_bytes()
        actual = blob_object_id(payload, object_format)
        if actual != object_id:
            raise RuntimeError(f"harness bytes do not verify as committed blob for {relative!r}")
        executable = bool(metadata.st_mode & 0o111)
        expected_executable = git_mode == "100755"
        if executable != expected_executable:
            raise RuntimeError(f"harness executable mode mismatch for {relative!r}")
    print(f"exact harness worktree audit passed: {len(entries)} files at {head}")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: audit_exact_worktree.py WORKTREE EXPECTED_HEAD_COMMIT", file=sys.stderr)
        return 2
    try:
        return audit(Path(argv[1]).resolve(), argv[2])
    except (OSError, RuntimeError, UnicodeError, ValueError) as error:
        print(f"REFUSING: exact harness worktree audit failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
