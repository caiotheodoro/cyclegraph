"""Protected evidence-output admission and the isolated regeneration capability.

The protected synthetic headline artifacts are immutable reference evidence in the real
repository. Development regeneration remains useful, but an accidental direct invocation must
not overwrite those bytes merely because a script's historical default output names them.
This module is deliberately an accident/contamination boundary, not a security boundary: a
deliberate operator can copy the capability file or set the matching environment value. The
reproduction drivers install a fresh random capability only inside their isolated temporary
tree, so ordinary direct use refuses protected aliases before any expensive measurement.
"""

from __future__ import annotations

import os
import secrets
import stat
from collections.abc import Iterable
from pathlib import Path

PROTECTED = (
    "results/flow_gain_seeds.json",
    "results/flow_gain_seed_intervals.json",
    "docs/assets/fig-flow-gain-light.svg",
    "docs/assets/fig-flow-gain-dark.svg",
)
CAPABILITY_FILE = ".cyclegraph-protected-output-capability"
CAPABILITY_ENV = "CYCLEGRAPH_PROTECTED_OUTPUT_CAPABILITY"
_TOKEN_HEX_LENGTH = 64


class ProtectedOutputError(RuntimeError):
    """An output path would overwrite protected reference evidence."""


def _candidate(root: Path, output: Path) -> Path:
    expanded = output.expanduser()
    return expanded if expanded.is_absolute() else root / expanded


def protected_output_alias(root: Path, output: Path) -> str | None:
    """The protected relative path `output` aliases, or None.

    String equality is not enough: `..` traversal, symlinked existing parents, symlinks at
    the final component where resolvable, and existing hard links all alias the same evidence
    bytes. The check is time-of-use only; a hostile concurrent filesystem swap remains a
    documented residual rather than silently claimed away.
    """
    candidate = _candidate(root, output)
    resolved = candidate.resolve(strict=False)
    for relative in PROTECTED:
        protected = (root / relative).resolve(strict=False)
        if resolved == protected:
            return relative
        try:
            if candidate.exists() and protected.exists() and os.path.samefile(candidate, protected):
                return relative
        except OSError:
            # An unreadable output is not evidence of safety; the later open/write fails closed.
            pass
    return None


def install_isolated_capability(root: Path, env: dict[str, str]) -> None:
    """Install a fresh random protected-output capability in an isolated tree.

    The file is ordinary private regression machinery, never tracked input. Both the file
    and the child environment must agree, making accidental inheritance from an outer shell
    insufficient on its own.
    """
    token = secrets.token_hex(_TOKEN_HEX_LENGTH // 2)
    path = root / CAPABILITY_FILE
    if path.exists() or path.is_symlink():
        raise ProtectedOutputError(f"isolated capability path already exists: {path}")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="ascii") as handle:
            fd = -1
            handle.write(token)
            handle.flush()
            os.fsync(handle.fileno())
    finally:
        if fd >= 0:
            os.close(fd)
    env[CAPABILITY_ENV] = token


def _valid_token(value: str | None) -> bool:
    return (isinstance(value, str) and len(value) == _TOKEN_HEX_LENGTH
            and all(character in "0123456789abcdef" for character in value))


def isolated_capability_matches(root: Path, env: dict[str, str] | None = None) -> bool:
    """True only when file and environment carry the same fresh-token-shaped capability."""
    values = os.environ if env is None else env
    expected = values.get(CAPABILITY_ENV)
    if not _valid_token(expected):
        return False
    path = root / CAPABILITY_FILE
    try:
        st = path.lstat()
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
            return False
        actual = path.read_text(encoding="ascii")
    except (OSError, UnicodeDecodeError):
        return False
    return actual == expected


def tracked_input_alias(root: Path, output: Path, tracked_paths: Iterable[str]) -> str | None:
    """The tracked input path `output` aliases, or None.

    Reports and evidence objects are derived artifacts. Letting an operator-supplied report
    path resolve to source, governance, contracts or measurement inputs would make a custody
    failure look like a successful write. `tracked_paths` is iterable because the caller owns
    the exact committed-tree snapshot being enforced.
    """
    candidate = _candidate(root, output)
    resolved = candidate.resolve(strict=False)
    for relative_raw in tracked_paths:
        relative = str(relative_raw)
        tracked = (root / relative).resolve(strict=False)
        if resolved == tracked:
            return relative
        try:
            if candidate.exists() and tracked.exists() and os.path.samefile(candidate, tracked):
                return relative
        except OSError:
            pass
    return None


def require_output_admission(root: Path, output: Path, env: dict[str, str] | None = None) -> Path:
    """Return the resolved output path, or raise before protected evidence can be overwritten."""
    alias = protected_output_alias(root, output)
    if alias is not None and not isolated_capability_matches(root, env):
        raise ProtectedOutputError(
            f"output aliases protected reference artifact {alias}; direct regeneration must "
            "use a non-protected output path, and only the isolated reproduction drivers may "
            "install the fresh capability that admits protected paths")
    return _candidate(root, output)
