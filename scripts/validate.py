#!/usr/bin/env python3
"""Repository gates. Run by `make check-claims`, and by CI through `make validate`.

The gates are the deliverable at W0: they must pass with `src/` empty, which is what makes
the documentation-before-code ordering checkable rather than merely asserted.

Each gate returns a list of failure strings. An empty list is a pass. Nothing here imports
from `src/`; these run on a clone with no dependencies installed beyond the standard library.
"""

from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import unicodedata
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parent.parent
PREREG = "docs/PRE-REGISTRATION.md"
PREREG_SHA = "docs/PRE-REGISTRATION.sha256"
DECISIONS = "docs/DECISIONS.md"

# The spine. A missing entry is a failure, not a warning: these files are gates, and a gate
# that is absent is a gate that passes for the wrong reason.
SPINE: tuple[str, ...] = (
    "README.md",
    "AGENTS.md",
    "CONTRACTS.md",
    "llms.txt",
    "LICENSE",
    "Makefile",
    "pyproject.toml",
    PREREG,
    PREREG_SHA,
    DECISIONS,
    "docs/RED-TEAM.md",
    "docs/COVERAGE.md",
    "docs/REPRODUCTION.md",
    "docs/METHOD.md",
    "docs/ARCHITECTURE.md",
    "docs/LINEAGE.md",
    "docs/HANDOFF.md",
    "docs/BENCHMARK.md",
    "docs/RUBRIC.md",
    "docs/SURVEY.md",
    "docs/WAVES.md",
    "docs/ETHICS.md",
    "docs/RETRACTIONS.md",
    "docs/methodology.md",
    "docs/DATASET_CARD.md",
    "docs/MODEL_CARD.md",
    "docs/EVALS_CARD.md",
)

PLACEHOLDERS = re.compile(r"\b(TBD|TODO|FIXME|XXX)\b")

# A backticked span is treated as a repository path only if it is rooted somewhere this
# repository actually has: a known top-level directory, or a relative escape to a sibling
# repo. Everything else that happens to contain a slash is prose -- a Hugging Face dataset
# id (`builddotai/Egocentric-10K`), a schema revision (`contracts/v1`), a format template
# (`factory_id/worker_id/clip_index`). Matching those would make the gate fire on things
# that were never claimed to be files, and a gate that cries wolf gets switched off.
PATH_SPAN = re.compile(r"`([^`\s]+)`")
REPO_ROOTS = ("docs/", "src/", "tests/", "scripts/", "results/", "hf/", ".github/")

# An identifier that must never reach a published number. Matches the corpus's own naming,
# including shard file names (`factory001_worker001_part00.tar`) and any capitalisation.
IDENTIFIER = re.compile(r"(factory|worker)[_-]?\d{2,}", re.I)

VERSION_LINE = re.compile(r"^\*\*Version:\*\*\s+(\d+)\.(\d+)\.(\d+)\s*$", re.M)
AMENDMENT_HEADING = re.compile(
    r"^### v(\d+)\.(\d+)\.(\d+) — (.+?) · prior hash ([0-9a-f]{64})\s*$", re.M
)
DECISION_REF = re.compile(r"\bD(\d{3})\b")
PRIOR_QUOTE = re.compile(r'Prior[^:"\n]*:\s+"(.+?)"\s+Now:', re.S)
DECISION_HEADING = re.compile(r"^## (D\d{3}) — ", re.M)


def _git_environment() -> dict[str, str]:
    """Git environment with ambient repository-selection and config injection removed."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["GIT_NO_REPLACE_OBJECTS"] = "1"
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = "/dev/null"
    return env


def _git_completed(args: Sequence[str], *, text: bool = False) -> subprocess.CompletedProcess[Any]:
    return subprocess.run(
        ["git", "--no-replace-objects", "-c", "core.fsmonitor=false", *args],
        cwd=ROOT, capture_output=True, text=text, check=False, env=_git_environment())


def _git(*args: str) -> str:
    proc = _git_completed(args, text=True)
    return cast(str, proc.stdout)


def _git_ok(*args: str) -> bool:
    proc = _git_completed(args)
    return proc.returncode == 0


def _tracked_files() -> tuple[list[str], list[str]]:
    """NUL-delimited tracked paths, with enumeration/decoding failures closed."""
    proc = _git_completed(["ls-files", "-z"])
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", errors="replace").strip()[:240]
        return [], [f"tracked-tree enumeration failed; refusing to treat unscanned files as clear ({detail})"]
    names: list[str] = []
    for raw in proc.stdout.split(b"\0"):
        if not raw:
            continue
        try:
            names.append(raw.decode("utf-8"))
        except UnicodeDecodeError:
            return [], ["tracked-tree enumeration produced a non-UTF8 path; refusing to treat "
                        "the tree as scanned"]
    return names, []


def _tracked_regular_bytes(rel: str) -> tuple[bytes | None, str | None]:
    """Bytes of a tracked regular file, refusing symlinks/missing/nonregular inputs."""
    path = ROOT / rel
    try:
        # Every parent component must be a real directory inside the repository: a symlinked
        # parent makes the read resolve mutable bytes outside the committed tree even when
        # the final component lstats as a regular file.
        parent = path.parent
        while parent != ROOT and parent != parent.parent:
            try:
                parent_mode = parent.lstat().st_mode
            except OSError as exc:
                return None, f"tracked file parent cannot be inspected: {exc}"
            if stat.S_ISLNK(parent_mode):
                return None, ("tracked input parent is a symlink; validation will not "
                              "depend on mutable target state")
            if not stat.S_ISDIR(parent_mode):
                return None, "tracked input parent is not a real directory"
            parent = parent.parent
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return None, "tracked file is missing from the worktree"
    except OSError as exc:
        return None, f"tracked file cannot be inspected: {exc}"
    if stat.S_ISLNK(mode):
        return None, "tracked input is a symlink; validation will not depend on mutable target state"
    if not stat.S_ISREG(mode):
        return None, "tracked input is not a regular file"
    try:
        return path.read_bytes(), None
    except OSError as exc:
        return None, f"tracked file cannot be read: {exc}"


def _manifest(name: str) -> set[str]:
    """Declared paths from a manifest file: non-empty, non-comment lines."""
    p = ROOT / name
    if not p.exists():
        return set()
    out: set[str] = set()
    for line in p.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.add(line.rstrip("/"))
    return out


def _tracked_markdown() -> list[Path]:
    files = [ROOT / f for f in ("README.md", "AGENTS.md", "CONTRACTS.md", "llms.txt")]
    files.extend(sorted((ROOT / "docs").glob("*.md")))
    return [f for f in files if f.exists()]


def _squash(s: str) -> str:
    return " ".join(s.split())


def gate_spine() -> list[str]:
    return [f"spine: missing {name}" for name in SPINE if not (ROOT / name).exists()]


def gate_privacy() -> list[str]:
    """docs/private/ must not be stageable. It never shapes a finding and never ships."""
    if "docs/private" in _git("add", "-A", "--dry-run"):
        return ["privacy: docs/private/ is stageable -- fix .gitignore before committing"]
    return []


def gate_no_placeholders() -> list[str]:
    """Unknowns are named open questions with a resolving trigger, never placeholders."""
    failures: list[str] = []
    for f in _tracked_markdown():
        for i, line in enumerate(f.read_text().splitlines(), 1):
            if PLACEHOLDERS.search(line):
                failures.append(f"placeholder: {f.relative_to(ROOT)}:{i}")
    return failures


def gate_cited_paths() -> list[str]:
    """Every path the docs cite resolves, or is declared in a manifest.

    titer added the manifests because its equivalent gate had been passing locally for the
    wrong reason: the files existed on the machine that wrote the docs.
    """
    declared = _manifest("PLANNED-PATHS.txt") | _manifest("GITIGNORED-PATHS.txt")
    external = _manifest("EXTERNAL-PATHS.txt")
    failures: list[str] = []
    for f in _tracked_markdown():
        for i, line in enumerate(f.read_text().splitlines(), 1):
            for span in PATH_SPAN.findall(line):
                if "/" not in span:
                    continue
                if not (span.startswith("../") or span.startswith(REPO_ROOTS)):
                    continue
                bare = span.split("#", 1)[0].rstrip("/")
                if bare in declared or bare in external:
                    continue
                if (ROOT / bare).exists():
                    continue
                failures.append(f"cited path: {f.relative_to(ROOT)}:{i} -> {span}")
    return failures


def gate_prereg_frozen() -> list[str]:
    """The pre-registration matches its committed hash. Freezing is the whole argument."""
    doc = ROOT / PREREG
    sig = ROOT / PREREG_SHA
    if not doc.exists() or not sig.exists():
        return ["prereg: document or hash missing"]
    expected = sig.read_text().split()[0]
    actual = hashlib.sha256(doc.read_bytes()).hexdigest()
    if expected != actual:
        return [
            "prereg: PRE-REGISTRATION.md does not match its hash. "
            "A change after the freeze is a DECISIONS entry plus an Amendments entry, "
            "then a re-hash -- never a silent edit."
        ]
    return []


def _historical_versions() -> dict[str, str]:
    """sha256 -> commit for every committed version of the pre-registration."""
    out: dict[str, str] = {}
    for commit in _git("log", "--format=%H", "--", PREREG).split():
        blob = _git("show", f"{commit}:{PREREG}")
        if blob:
            out[hashlib.sha256(blob.encode()).hexdigest()] = commit
    return out


_SENTENCE = re.compile(r"(?<=[.!?])\s+")
# What a removed quote or a list marker leaves at the front of a sentence: `**Label.**`,
# `- `, `> `. Stripped so a bold section label or a bullet is not itself treated as a change.
_LEADING_RESIDUE = re.compile(r"^(?:(?:[-*>]\s+)|(?:\*\*[^*]+\*\*\s*))+")

# The version banner. These are *lines*, not paragraphs: an earlier version skipped whole
# paragraphs beginning with these markers, and the `**Amended:**` paragraph runs on into
# substantive prose about the amendment discipline, so everything after the marker on that
# paragraph was unchecked. Strip the marker lines and check the rest.
_BANNER_LINE = re.compile(r"^(?:\*\*(?:Version|Frozen|Amended):\*\*.*|# Pre-registration)$", re.M)

# A floor exists because sentence splitting leaves fragments -- a stray `-`, a table pipe, a
# heading remnant -- and a gate that fires on those gets switched off. It is 10 and not 25
# because a real, load-bearing pre-registered sentence can be short: "Bootstrap B = 10,000."
# is 21 characters and "Nothing else." -- the closure that stops any reporting unit below the
# floor -- is 13. Both were silently editable while this was 25.
_SENTENCE_MIN_CHARS = 10

# The additions half of the chain check was added on 2026-09-06 (`docs/DECISIONS.md` D041)
# after a review showed that inserting a sentence into the frozen body passed every gate.
# Versions up to and including this one were written under the weaker rule and their blocks
# paraphrase new text in `Now:` rather than quoting it, so they cannot satisfy the check.
# They are exempt -- and the exemption is **pinned**: the exact number of unquoted additions
# in that history is recorded below, and if it changes at all the gate fails. History is
# therefore frozen rather than merely excused, and a new amendment carries its own additions.
_ADDITIONS_RULE_FROM = (1, 5, 0)
_GRANDFATHERED_ADDITIONS = 45


_AMENDMENTS_HEADING = re.compile(r"^## Amendments\s*$", re.M)


def _body(text: str) -> str:
    """The frozen part: everything before the `## Amendments` heading (the banner mentions
    the heading in prose, so this splits on the heading line, not the first mention)."""
    return _AMENDMENTS_HEADING.split(text, maxsplit=1)[0]


def _body_sentences(body: str, quotes: Sequence[str] = ()) -> list[str]:
    """Every checkable sentence of a frozen body, with any quoted spans removed first."""
    out: list[str] = []
    for para in re.split(r"\n\s*\n", _BANNER_LINE.sub("", body)):
        squashed = _squash(para)
        if not squashed:
            continue
        for q in quotes:
            squashed = squashed.replace(_squash(q), " ")
        for sent in _SENTENCE.split(_squash(squashed)):
            sent = _LEADING_RESIDUE.sub("", sent).strip()
            if len(sent) >= _SENTENCE_MIN_CHARS and not sent.startswith("|"):
                out.append(sent)
    return out


def _prior_sentences(prior_body: str, quotes: list[str]) -> list[str]:
    """Sentences of a prior version that the amendment block does not claim to have replaced."""
    return _body_sentences(prior_body, quotes)


def gate_prereg_version() -> list[str]:
    """Every amendment is a decision with a reversal clause, quoting a real prior version, and
    nothing in the frozen body changed that the amendment block does not account for.

    A re-hash on its own would let the frozen-hash gate pass for the wrong reason. This
    gate ties each amendment block to (a) a decision entry that exists and carries
    `**Reverses if:**`, (b) a prior version whose sha256 is in git history, (c) quoted prior
    sentences that really were in that version, and (d) the chain: every sentence of that
    prior version that is not quoted as replaced must still be present in the next version
    (the following block's prior, or the working file for the newest block). It also refuses
    any commit that touched the pre-registration without touching its hash and the
    decisions log.
    """
    doc = ROOT / PREREG
    dec = ROOT / DECISIONS
    if not doc.exists() or not dec.exists():
        return ["prereg-version: document or decisions missing"]
    text = doc.read_text()
    m = VERSION_LINE.search(text)
    if not m:
        return ["prereg-version: no **Version:** line"]
    minor = int(m.group(2))
    blocks = list(AMENDMENT_HEADING.finditer(text))
    failures: list[str] = []
    if len(blocks) != minor:
        failures.append(
            f"prereg-version: {len(blocks)} amendment block(s) but version minor is {minor}"
        )
    decisions_text = dec.read_text()
    entries: dict[str, str] = {}
    heads = list(DECISION_HEADING.finditer(decisions_text))
    for j, h in enumerate(heads):
        end = heads[j + 1].start() if j + 1 < len(heads) else len(decisions_text)
        entries[h.group(1)] = decisions_text[h.start() : end]
    history = _historical_versions()
    chain: list[tuple[str, str, list[str]]] = []  # (label, prior text, quotes)
    blocks_text: list[str] = []
    for j, b in enumerate(blocks):
        end = blocks[j + 1].start() if j + 1 < len(blocks) else len(text)
        body = text[b.start() : end]
        label = f"v{b.group(1)}.{b.group(2)}.{b.group(3)}"
        for ref in sorted(set(DECISION_REF.findall(b.group(4)) + DECISION_REF.findall(body))):
            key = f"D{ref}"
            entry = entries.get(key)
            if entry is None:
                failures.append(f"prereg-version: {label} cites {key}, not in DECISIONS.md")
            elif "**Reverses if:**" not in entry:
                failures.append(f"prereg-version: {key} has no reversal clause")
        prior_commit = history.get(b.group(5))
        if prior_commit is None:
            failures.append(
                f"prereg-version: {label} prior hash {b.group(5)[:12]} matches no committed version"
            )
            continue
        prior = _git("show", f"{prior_commit}:{PREREG}")
        quotes = PRIOR_QUOTE.findall(body)
        for q in quotes:
            if _squash(q) not in _squash(prior):
                failures.append(f"prereg-version: {label} quotes text not in its prior: {q[:60]!r}")
        chain.append((label, prior, quotes))
        blocks_text.append(body)
    # (d) the chain, in both directions. A gate that only checked survival could be walked
    # straight past by *adding* a sentence: nothing was removed, so nothing was missed. The
    # frozen body is a closed set, and an insertion changes what was pre-registered exactly as
    # much as a deletion does.
    versions = [c[1] for c in chain] + [text]
    grandfathered = 0
    for i, (label, prior, quotes) in enumerate(chain):
        prior_body, next_body = _body(prior), _body(versions[i + 1])
        nxt = _squash(next_body)
        for sent in _prior_sentences(prior_body, quotes):
            if sent not in nxt:
                failures.append(
                    f"prereg-version: {label} changed or dropped a sentence its amendment "
                    f"block does not quote: {sent[:70]!r}"
                )
        # Additions: every sentence the next version has and the prior did not must appear
        # somewhere in the amendment block that introduced it. Paraphrase in the `Now:` clause
        # is not enough -- the block has to carry the words that entered the protocol.
        block = _squash(blocks_text[i])
        previous = _squash(prior_body)
        version = tuple(int(v) for v in label.lstrip("v").split("."))
        unquoted = [s for s in _body_sentences(next_body)
                    if s not in previous and s not in block]
        if version >= _ADDITIONS_RULE_FROM:
            for sent in unquoted:
                failures.append(
                    f"prereg-version: {label} added a sentence its amendment block does not "
                    f"carry: {sent[:70]!r}"
                )
        else:
            grandfathered += len(unquoted)
    if grandfathered != _GRANDFATHERED_ADDITIONS:
        failures.append(
            f"prereg-version: the pre-D041 history has {grandfathered} unquoted additions, "
            f"pinned at {_GRANDFATHERED_ADDITIONS}. That history is exempt from the additions "
            f"rule but frozen: any change to it, in either direction, is a change to what was "
            f"pre-registered and is not covered by the exemption."
        )

    commits = _git("log", "--format=%H", "--", PREREG).split()
    if commits:
        for commit in commits[:-1]:  # everything after the add commit
            touched = set(_git("show", "--name-only", "--format=", commit).split())
            missing = {PREREG_SHA, DECISIONS} - touched
            if missing:
                failures.append(
                    f"prereg-version: commit {commit[:10]} changed {PREREG} "
                    f"without {', '.join(sorted(missing))}"
                )
    return failures


def gate_docs_before_code() -> list[str]:
    """No source file may predate the documentation. Ancestry, not timestamps.

    Timestamps are rewritten by rebase and squash. The check is that the commit adding the
    pre-registration is an ancestor of the commit adding every `src/**/*.py`, and is not the
    same commit.
    """
    src_files = [p for p in _git("ls-files", "src").split() if p.endswith(".py")]
    if not src_files:
        return []
    prereg_adds = _git("log", "--diff-filter=A", "--format=%H", "--", PREREG).split()
    if not prereg_adds:
        return ["ordering: PRE-REGISTRATION.md has no add commit; cannot prove ordering"]
    prereg_add = prereg_adds[-1]
    failures: list[str] = []
    for path in src_files:
        adds = _git("log", "--diff-filter=A", "--format=%H", "--", path).split()
        if not adds:
            failures.append(f"ordering: {path} is tracked but has no add commit (uncommitted?)")
            continue
        src_add = adds[-1]
        if src_add == prereg_add:
            failures.append(f"ordering: {path} was added in the same commit as {PREREG}")
        elif not _git_ok("merge-base", "--is-ancestor", prereg_add, src_add):
            failures.append(f"ordering: {PREREG}'s add commit is not an ancestor of {path}'s")
    return failures


def gate_no_identifier_in_results() -> list[str]:
    """No factory or worker identifier in anything that could be published."""
    tracked = _git("ls-files", "results", "MEASUREMENT_CARD.json").split()
    failures: list[str] = []
    for rel in tracked:
        p = ROOT / rel
        if not p.is_file() or p.suffix not in {".json", ".csv", ".md", ".txt", ".yaml"}:
            continue
        for i, line in enumerate(p.read_text(errors="replace").splitlines(), 1):
            if IDENTIFIER.search(line):
                failures.append(f"identifier: {rel}:{i}")
                break
    return failures


# --- pilot values in the tracked tree (`docs/DECISIONS.md` D084) ----------------------------
#
# `tests/test_release_leakage.py` holds the two *release* trees to "no pilot value". Nothing
# held the repository itself to it, and the repository is public: a scan of `git ls-files` at
# 7eccde8 found the same fields and figures that test forbids, in files tracked since before
# the rule was applied. They cannot be unpublished by deleting them from HEAD, so they are
# listed, each against the decision that accounts for it, and the gate's job is the future:
# **no new pilot value in any tracked file.**
#
# A pilot value carries no identifier and cannot be recognised by shape, so it is caught by
# name. The two tuples mirror the test's; `tests/test_pilot_value_gate.py` fails if they drift.
PILOT_FIELDS: tuple[str, ...] = (
    "pairs_per_s", "pairs_per_s_unbatched", "pairs_per_s_batched_8",
    "flow_null_rate", "clips_probed", "open_failure_rate", "truncation")
# In a data file, a pilot field is a leak when it is a key (or a column) holding a value. The
# field's name in a schema, a docstring or a test is not. The match is on the field name
# anywhere inside the key, so `n_clips_probed` is caught as `clips_probed` is; the release
# test's is a substring match too. Each format in `_DATA_SUFFIXES` has its own reader below,
# because a suffix on this list with no reader behind it is a claim the gate does not keep
# (`docs/DECISIONS.md` D087: `.csv`, `.yaml` and `.yml` were listed and read as JSON, which
# never matched).
_PILOT_NAME = r"\w*(?:%s)\w*" % "|".join(PILOT_FIELDS)
_PILOT_NAME_RE = re.compile(_PILOT_NAME)
# JSON and JSON Lines: a double-quoted key followed by a colon. In JSON a key always has a
# value, and a quoted number or a `null` is as much a published cell as a bare number.
_PILOT_JSON_KEY = re.compile(r'"(%s)"\s*:' % _PILOT_NAME)
# YAML: a key at the start of a line (after indentation or a `- ` item marker) or inside a
# flow mapping, optionally quoted.
_PILOT_YAML_KEY = re.compile(
    r"""(?:^[ \t]*(?:-[ \t]+)*|[{,][ \t]*)["']?(%s)["']?[ \t]*:""" % _PILOT_NAME,
    re.MULTILINE)
# YAML explicit keys put the key after a `?` line and the value after a following `:` line.
# Anchors/tags may precede an ordinary key. These are still lexical over-approximations, not
# a YAML parser; matching them is safer than treating standard spellings as invisible.
_PILOT_YAML_EXPLICIT_KEY = re.compile(
    r"""^[ \t]*\?[ \t]+(?:[&!]\S+[ \t]+)*["']?(%s)["']?[ \t]*(?:\#[^\r\n]*)?\r?\n[ \t]*:""" % _PILOT_NAME,
    re.MULTILINE)
_PILOT_YAML_EXPLICIT_MULTILINE_KEY = re.compile(
    r"""^[ \t]*(?:-[ \t]+)*\?[ \t]*(?:\#[^\r\n]*)?\r?\n"""
    r"""(?:[ \t]*\#[^\r\n]*\r?\n)*[ \t]+(?:-[ \t]+)*"""
    r"""(?:[&!]\S+[ \t]+)*["']?(%s)["']?[ \t]*(?:\#[^\r\n]*)?(?:\r?\n[ \t]*:)?""" % _PILOT_NAME,
    re.MULTILINE)
_PILOT_YAML_BLOCK_SCALAR_EXPLICIT_KEY = re.compile(
    r"""^[ \t]*(?:-[ \t]+)*\?[ \t]+[|>][+-]?\d?[ \t]*(?:\#[^\r\n]*)?\r?\n"""
    r"""(?:[ \t]+[^\r\n]*\r?\n){0,20}?[ \t]+["']?(%s)["']?[ \t]*(?:\r?\n|$)""" % _PILOT_NAME,
    re.MULTILINE)
_PILOT_YAML_INLINE_SEQUENCE_EXPLICIT_KEY = re.compile(
    r"""^[ \t]*(?:-[ \t]+)*\?[ \t]+\[[^\]]{0,200}?["']?(%s)["']?""" % _PILOT_NAME,
    re.MULTILINE)
_PILOT_YAML_BLOCK_SEQUENCE_EXPLICIT_KEY = re.compile(
    r"""^[ \t]*(?:-[ \t]+)*\?[ \t]*(?:\#[^\r\n]*)?\r?\n"""
    r"""(?:[ \t]*\#[^\r\n]*\r?\n)*[ \t]+(?:-[ \t]+)*\[[^\]]{0,200}?"""
    r"""["']?(%s)["']?""" % _PILOT_NAME,
    re.MULTILINE)
_PILOT_YAML_FLOW_SEQUENCE_EXPLICIT_KEY = re.compile(
    r"""[{,](?:[ \t]|\r?\n|\#[^\r\n]*(?:\r?\n|$))*\?"""
    r"""(?:[ \t]|\r?\n|\#[^\r\n]*(?:\r?\n|$))*\[[^\]]{0,200}?"""
    r"""["']?(%s)["']?""" % _PILOT_NAME)

_PILOT_YAML_FLOW_EXPLICIT_KEY = re.compile(
    r"""[{,](?:[ \t]|\r?\n|\#[^\r\n]*(?:\r?\n|$))*\?(?:[ \t]|\r?\n|\#[^\r\n]*(?:\r?\n|$))*"""
    r"""(?:[&!]\S+[ \t\r\n]+)*["']?(%s)["']?(?:[ \t]|\r?\n|\#[^\r\n]*(?:\r?\n|$))*:""" % _PILOT_NAME)
# A bare explicit YAML key is still a key; its value is null. Treat null as a cell rather
# than permitting a schema-shaped spelling to bypass a gate whose own contract counts nulls.
_PILOT_YAML_EXPLICIT_NULL_KEY = re.compile(
    r"""^[ \t]*(?:-[ \t]+)*\?[ \t]+(?:[&!]\S+[ \t]+)*["']?(%s)["']?[ \t]*(?:\#[^\r\n]*)?\r?$""" % _PILOT_NAME,
    re.MULTILINE)
_PILOT_YAML_FLOW_EXPLICIT_NULL_KEY = re.compile(
    r"""[{,](?:[ \t]|\r?\n|\#[^\r\n]*(?:\r?\n|$))*\?(?:[ \t]|\r?\n|\#[^\r\n]*(?:\r?\n|$))*"""
    r"""(?:[&!]\S+[ \t\r\n]+)*["']?(%s)["']?(?:[ \t]|\r?\n|\#[^\r\n]*(?:\r?\n|$))*(?=[,}])""" % _PILOT_NAME)
_PILOT_YAML_ANCHORED_KEY = re.compile(
    r"""(?:^[ \t]*(?:-[ \t]+)*|[{,][ \t]*)(?:[&!][^\s,{}\[\]]+[ \t]+)+"""
    r"""["']?(%s)["']?[ \t]*:""" % _PILOT_NAME,
    re.MULTILINE)
# "676" alone is the release test's figure; across a whole repository it matches unrelated
# numbers, so here it is anchored to its unit.
PILOT_FIGURES: tuple[str, ...] = ("7.568", "21.494", "676 px", "120 pilot")
# The same figures as they are written elsewhere: the unit closed up, and the two throughputs
# rounded for prose. Anchored to a unit for the reason above. A rounding nobody has listed
# still passes.
_PILOT_FIGURE_VARIANTS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("676px", re.compile(r"\b676px\b")),
    ("7.57 pairs/s", re.compile(r"\b7\.57\s*pairs\s*/\s*s\b")),
    ("21.5 pairs/s", re.compile(r"\b21\.5\s*pairs\s*/\s*s\b")),
)
_JSON_SUFFIXES = frozenset({".json", ".jsonl"})
_DELIMITED_SUFFIXES = {".csv": ",", ".tsv": "\t"}
_YAML_SUFFIXES = frozenset({".yaml", ".yml"})
_DATA_SUFFIXES = _JSON_SUFFIXES | frozenset(_DELIMITED_SUFFIXES) | _YAML_SUFFIXES
# A fitted model is a derivative of whatever it was fitted on. One is tracked; a second would
# need its own line.
_MODEL_SUFFIXES = frozenset({".joblib", ".pkl", ".pickle", ".pt", ".pth", ".ckpt",
                             ".safetensors", ".onnx", ".npz", ".npy"})
# Binary artifacts outside the pilot-gate text/data domain are not silently decoded; every
# other unreadable/non-UTF8 tracked file is a fail-closed inspection failure.
_PILOT_KNOWN_BINARY_SUFFIXES = frozenset({
    ".pdf", ".woff", ".woff2", ".png", ".jpg", ".jpeg", ".gif", ".webp",
    ".bmp", ".tif", ".tiff", ".mp4", ".mov", ".avi",
})
PILOT_ALLOWLIST = "PILOT-VALUE-ALLOWLIST.txt"
_ALLOW_LINE = re.compile(r"^(\S+)\s+(D\d{3})\s+([0-9a-f]{64})\s+\S.*$")


def pilot_allowlist() -> tuple[dict[str, tuple[str, str]], list[str]]:
    """`path -> (decision id, sha256)`, and every malformed line.

    A line is `path  Dnnn  sha256  reason`. The digest binds the allowance to the exact bytes
    already accounted for; otherwise a path-wide exception could accrete a new pilot value
    without any gate-visible change.
    """
    allowed: dict[str, tuple[str, str]] = {}
    failures: list[str] = []
    data, error = _tracked_regular_bytes(PILOT_ALLOWLIST)
    if error is not None or data is None:
        return allowed, [f"pilot-values: {PILOT_ALLOWLIST}: {error}"]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        return allowed, [f"pilot-values: {PILOT_ALLOWLIST}: control input is not UTF-8 ({exc})"]
    for i, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = _ALLOW_LINE.match(line)
        if not m:
            failures.append(f"pilot-values: {PILOT_ALLOWLIST}:{i} is not `path  Dnnn  sha256  reason`")
            continue
        if m.group(1) in allowed:
            failures.append(f"pilot-values: {PILOT_ALLOWLIST}:{i} duplicates {m.group(1)}")
            continue
        allowed[m.group(1)] = (m.group(2), m.group(3))
    return allowed, failures


def _delimited_pilot_fields(text: str, delimiter: str) -> set[str]:
    """Pilot fields a CSV or TSV gives a value to.

    Wide: a header cell names the field and some row has a non-empty cell under it. Long: a
    row's first cell names the field and another cell in that row is non-empty. A header with
    no rows under it is a schema, not a value.
    """
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=delimiter) if r]
    if not rows:
        return set()
    found: set[str] = set()
    for col, cell in enumerate(rows[0]):
        m = _PILOT_NAME_RE.fullmatch(cell.strip().strip("\"'"))
        if m and any(len(r) > col and r[col].strip() for r in rows[1:]):
            found.add(m.group(0))
    for r in rows[1:]:
        m = _PILOT_NAME_RE.fullmatch(r[0].strip().strip("\"'"))
        if m and any(c.strip() for c in r[1:]):
            found.add(m.group(0))
    return found




def _combine_utf16_surrogate_pairs(text: str) -> str:
    """Combine adjacent UTF-16 surrogate scalar spellings for conservative Unicode scanning."""
    combined: list[str] = []
    index = 0
    while index < len(text):
        codepoint = ord(text[index])
        if (0xD800 <= codepoint <= 0xDBFF and index + 1 < len(text)
                and 0xDC00 <= ord(text[index + 1]) <= 0xDFFF):
            low = ord(text[index + 1])
            combined.append(chr(0x10000 + ((codepoint - 0xD800) << 10) + low - 0xDC00))
            index += 2
        else:
            combined.append(text[index])
            index += 1
    return "".join(combined)


def _yaml_escape_expanded(text: str) -> str:
    """A conservative scan variant with YAML-style Unicode escape spelling decoded.

    This is not a YAML parser. It deliberately over-approximates escape decoding even inside
    YAML constructs where a backslash would be literal: a false tripwire is safe, while a
    byte-level spelling difference must not hide a semantically exact pilot key.
    """
    def decoded_escape(match: re.Match[str]) -> str:
        try:
            character = chr(int(match.group(1), 16))
        except (ValueError, OverflowError):
            return match.group(0)
        if unicodedata.category(character) in {"Cc", "Zl", "Zp"}:
            return ""
        return character

    def short(match: re.Match[str]) -> str:
        return decoded_escape(match)

    def long(match: re.Match[str]) -> str:
        return decoded_escape(match)

    single_escapes = {
        "0": "\x00", "a": "\x07", "b": "\x08", "t": "", "n": "",
        "v": "\x0b", "f": "\x0c", "r": "", "e": "\x1b",
        "_": "\xa0", "N": "\x85", "L": "\u2028", "P": "\u2029",
    }
    text = re.sub(r"\\([0abtnvfre_NLP])",
                  lambda match: single_escapes[match.group(1)], text)
    text = re.sub(r"\\x([0-9a-fA-F]{2})", short, text)
    text = re.sub(r"\\u([0-9a-fA-F]{4})", short, text)
    text = re.sub(r"\\U([0-9a-fA-F]{8})", long, text)
    return unicodedata.normalize("NFKC", _combine_utf16_surrogate_pairs(text))


def _yaml_continuation_expanded(text: str) -> str:
    """A scan variant joining YAML double-quoted backslash-newline continuations."""
    return re.sub(r"\\[ \t]*\r?\n[ \t]*", "", text)


class PilotScanBoundaryError(ValueError):
    """A YAML lexical-scan work boundary was reached; the input is not clear."""


_YAML_EXPLICIT_KEY_SLICE_LIMIT = 4096
_YAML_EXPLICIT_KEY_TOTAL_SCAN_LIMIT = 262144


def _yaml_explicit_key_slice(text: str, question_index: int) -> str:
    """The conservative lexical slice after a YAML explicit-key marker.

    Flow collections may contain comments, quoted scalars and nested brackets, so a character-
    class regex ending at the first `]` is not a safe boundary. Track quote/comment/bracket
    state and stop at the first explicit-value colon outside those constructs. The returned
    text is deliberately raw: a pilot spelling inside a quoted key item is real key content,
    while one inside a comment is a safe conservative false tripwire.
    """
    depth = 0
    quote: str | None = None
    comment = False
    index = question_index + 1
    while index < len(text):
        character = text[index]
        if comment:
            if character in "\r\n":
                comment = False
            index += 1
            continue
        if quote is not None:
            if quote == '"' and character == "\\":
                index += 2
                continue
            if character == quote:
                quote = None
            index += 1
            continue
        if character == "#" and (index == 0 or text[index - 1] in " \t\r\n"):
            comment = True
            index += 1
            continue
        if character in "'\"":
            quote = character
            index += 1
            continue
        if character in "[{":
            depth += 1
            index += 1
            continue
        if character in "]}":
            if depth == 0:
                break
            depth -= 1
            index += 1
            continue
        if character == ":" and depth == 0:
            following = text[index + 1] if index + 1 < len(text) else ""
            if not following or following.isspace() or following in "[{]},":
                break
        index += 1
        if index - (question_index + 1) >= _YAML_EXPLICIT_KEY_SLICE_LIMIT:
            raise PilotScanBoundaryError("one YAML explicit-key scan exceeded its bounded slice")
    return text[question_index + 1:index]


_YAML_EXPLICIT_KEY_WINDOW = 512


def _yaml_explicit_key_fields_lexically(text: str) -> set[str]:
    """Scan explicit-key slices whether they are block-style or embedded in flow YAML.

    Every `?` is conservatively treated as a potential explicit-key opener and a bounded
    window after it is scanned. Overlapping windows are merged first, so total scanning
    work is linear in the input size rather than quadratic in the number of openers.
    Windows over-cover plain content following a question mark, which over-detects rather
    than silently clearing hostile input.
    """
    if len(text) > _YAML_EXPLICIT_KEY_TOTAL_SCAN_LIMIT:
        raise PilotScanBoundaryError("YAML input exceeds the scanner's total work bound")
    intervals: list[tuple[int, int]] = []
    for match in re.finditer(r"\?", text):
        start = match.end()
        # Windows run to end of input: merged disjoint intervals sum to at most the input
        # length, so scanning stays linear while no valid explicit key, however long, can
        # place a pilot field beyond the scan.
        end = len(text)
        if intervals and start <= intervals[-1][1]:
            intervals[-1] = (intervals[-1][0], max(intervals[-1][1], end))
        else:
            intervals.append((start, end))
    fields: set[str] = set()
    for start, end in intervals:
        for found in _PILOT_NAME_RE.finditer(text[start:end]):
            fields.add(found.group(0))
    return fields


def _yaml_explicit_block_key_fields(text: str) -> set[str]:
    """Conservatively scan the indented subtree of a block-style YAML explicit key.

    YAML explicit keys may be scalars, anchored/tagged values, block scalars, or collections.
    The pilot gate is deliberately lexical, so rather than enumerating every collection
    spelling with a regex, scan the same-line remainder and following more-indented lines up
    to the value indicator. Indentless block sequences at the `?` indentation are included.
    Pure comment lines do not themselves count as key content, but they do not terminate the
    explicit-key subtree.
    """
    fields: set[str] = set()
    lines = text.splitlines()
    scanned = 0
    furthest_line = 0
    starter = re.compile(r"^([ \t]*)(?:-[ \t]+)*\?(?:[ \t]+(.*))?$")
    for index, line in enumerate(lines):
        match = starter.match(line)
        if match is None:
            continue
        base_indent = len(match.group(1))
        if index < furthest_line:
            # A nested opener's indented subtree is contained in the already-walked outer
            # subtree: any line shallow enough to end the outer walk ends the inner one
            # first, so rescanning is duplicated quadratic work with no new detections.
            continue
        regions = [match.group(2) or ""]
        last_line = index
        for offset in range(1, len(lines) - index):
            following = lines[index + offset]
            stripped = following.lstrip(" ")
            indent = len(following) - len(stripped)
            if not stripped:
                regions.append(following)
                last_line = index + offset
                continue
            if stripped.startswith("#"):
                continue
            if stripped.startswith(":"):
                break
            if indent <= base_indent:
                if indent == base_indent and stripped.startswith("-"):
                    regions.append(following)
                    last_line = index + offset
                    continue
                break
            regions.append(following)
            last_line = index + offset
        if last_line < furthest_line:
            # The whole subtree lies inside a region already scanned from an earlier
            # opener; rescanning it is duplicated quadratic work with no new detections.
            continue
        furthest_line = max(furthest_line, last_line)
        scanned += sum(len(region) + 1 for region in regions)
        if scanned > _YAML_EXPLICIT_KEY_TOTAL_SCAN_LIMIT:
            raise PilotScanBoundaryError("YAML explicit-key block scanning exceeded its total work bound")
        for region in regions:
            found = _PILOT_NAME_RE.search(region)
            if found is not None:
                fields.add(found.group(0))
    return fields


def _yaml_pilot_fields(text: str) -> set[str]:
    """Pilot fields that are keys in a YAML file. A key with an inline value, a key with a
    block under it and a key with nothing after it (YAML's null) are all counted, as JSON's
    are. No YAML parser is imported: this file runs before any dependency is installed, and a
    pattern is enough for a key and a colon."""
    patterns = (_PILOT_YAML_KEY, _PILOT_YAML_EXPLICIT_KEY,
                _PILOT_YAML_EXPLICIT_MULTILINE_KEY, _PILOT_YAML_FLOW_EXPLICIT_KEY,
                _PILOT_YAML_EXPLICIT_NULL_KEY, _PILOT_YAML_FLOW_EXPLICIT_NULL_KEY,
                _PILOT_YAML_BLOCK_SCALAR_EXPLICIT_KEY,
                _PILOT_YAML_INLINE_SEQUENCE_EXPLICIT_KEY,
                _PILOT_YAML_BLOCK_SEQUENCE_EXPLICIT_KEY,
                _PILOT_YAML_FLOW_SEQUENCE_EXPLICIT_KEY, _PILOT_YAML_ANCHORED_KEY)
    escaped = _yaml_escape_expanded(text)
    continued = _yaml_continuation_expanded(text)
    escaped_continued = _yaml_escape_expanded(continued)
    fields = {m.group(1) for variant in (text, escaped, continued, escaped_continued)
              for pattern in patterns for m in pattern.finditer(variant)}
    for variant in (text, escaped, continued, escaped_continued):
        fields.update(_yaml_explicit_block_key_fields(variant))
        fields.update(_yaml_explicit_key_fields_lexically(variant))
    return fields


def _json_keys(value: object) -> set[str]:
    """All object keys in one decoded JSON value, recursively."""
    if isinstance(value, dict):
        object_keys = {_scan_key_spelling(key) for key in value if isinstance(key, str)}
        for child in value.values():
            object_keys.update(_json_keys(child))
        return object_keys
    if isinstance(value, list):
        list_keys: set[str] = set()
        for child in value:
            list_keys.update(_json_keys(child))
        return list_keys
    return set()


def _json_pilot_fields(text: str) -> set[str]:
    """Pilot fields in JSON/JSONL, including keys written with JSON Unicode escapes.

    The lexical reader remains as a fallback for malformed JSON because a malformed file is
    still text that can publish a value. When the input is syntactically valid, semantic
    decoding catches keys such as `\u0070airs_per_s` that are byte-different but semantically
    exact.
    """
    fields = {m.group(1) for variant in (text, _json_escape_expanded(text))
              for m in _PILOT_JSON_KEY.finditer(variant)}
    decoded: list[object] = []
    try:
        decoded.append(json.loads(text))
    except json.JSONDecodeError:
        for line in text.splitlines():
            if not line.strip():
                continue
            try:
                decoded.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    for value in decoded:
        for key in _json_keys(value):
            if _PILOT_NAME_RE.fullmatch(key):
                fields.add(key)
    return fields


def _json_escape_expanded(text: str) -> str:
    r"""A conservative scan variant with JSON `\uXXXX` spellings decoded.

    Like the YAML expansion, this deliberately over-approximates decoding in malformed JSON:
    a false tripwire is safe, while an escape spelling must not hide a semantically exact key.
    """
    def decode(match: re.Match[str]) -> str:
        try:
            character = chr(int(match.group(1), 16))
        except (ValueError, OverflowError):
            return match.group(0)
        if unicodedata.category(character) in {"Cc", "Zl", "Zp"}:
            return ""
        return character

    single_escapes = {
        "b": "\x08", "f": "\x0c", "n": "", "r": "", "t": "",
    }
    text = re.sub(r"\\([bfnrt])", lambda match: single_escapes[match.group(1)], text)
    return unicodedata.normalize(
        "NFKC", _combine_utf16_surrogate_pairs(re.sub(r"\\u([0-9a-fA-F]{4})", decode, text)))


def _scan_invisible_character(character: str, *, strip_controls: bool = True) -> bool:
    """Unicode marks/control-use characters that do not add visible base text."""
    if character in " \t\r\n":
        return False
    category = unicodedata.category(character)
    if category.startswith("M"):
        return True
    if category == "Cc":
        return strip_controls
    return category in {"Cf", "Cs", "Co", "Cn"}


def _scan_invisible_key_character(character: str) -> bool:
    """Control-use characters stripped for machine-key spellings.

    Structured-data keys are machine identifiers rather than rendered prose: even whitespace
    control characters are a byte-level split, not legitimate spacing inside the registered
    field spelling. Ordinary spaces are category Zs and remain visible text.
    """
    category = unicodedata.category(character)
    return category.startswith("M") or category.startswith("C") or category in {"Zl", "Zp"}


def _scan_key_spelling(key: str) -> str:
    """The conservative NFKC/control-stripped spelling used for decoded object keys."""
    return "".join(character for character in unicodedata.normalize("NFKC", key)
                   if not _scan_invisible_key_character(character))


_HTML_TAG_NAME = re.compile(r"</?([A-Za-z][\w:-]*)")
_MARKDOWN_SCAN_SLICE_LIMIT = 4096
_MARKDOWN_REFERENCE_DEFINITION = re.compile(r"^[ \t]{0,3}\[")


def _html_tag_at(text: str, index: int) -> tuple[str, str, int] | None:
    """Lex one simple HTML tag at `index`, respecting quoted `>` attribute bytes."""
    name = _HTML_TAG_NAME.match(text, index)
    if name is None:
        return None
    quote: str | None = None
    position = name.end()
    # A tag with no `>` inside a bounded lookahead is pathological; treating the `<` as
    # literal text over-scans rather than erasing visible prose, and keeps one unclosed
    # opener from forcing an unbounded scan at every later position. The lookahead is
    # deliberately shorter than the Markdown scan slice so hostile repeated openers stay
    # near-linear in aggregate.
    limit = min(len(text), index + 1024)
    while position < limit:
        character = text[position]
        if quote is not None:
            if character == quote:
                quote = None
        elif character in "'\"":
            quote = character
        elif character == ">":
            end = position + 1
            return name.group(1), text[index:end], end
        position += 1
    return None


def _markdown_bracket_end(text: str, start: int) -> int:
    """Closing bracket for balanced/escaped bracket text within a bounded scan slice."""
    depth = 0
    index = start + 1
    limit = min(len(text), start + _MARKDOWN_SCAN_SLICE_LIMIT)
    while index < limit:
        character = text[index]
        if character == "\\":
            index += 2
            continue
        if character == "[":
            depth += 1
        elif character == "]":
            if depth == 0:
                return index
            depth -= 1
        index += 1
    return -1


def _markdown_normalized_label(label: str) -> str:
    return re.sub(r"\s+", " ", label.strip()).casefold()


def _markdown_reference_labels(text: str) -> set[str]:
    """Simple reference-definition labels visible anywhere in the Markdown input."""
    labels: set[str] = set()
    for line in text.splitlines():
        if _MARKDOWN_REFERENCE_DEFINITION.match(line) is None:
            continue
        open_at = line.find("[")
        close = _markdown_bracket_end(line, open_at)
        if close >= 0 and line[close + 1:close + 2] == ":":
            labels.add(_markdown_normalized_label(line[open_at + 1:close]))
    return labels


def _markdown_skip_space(text: str, index: int, limit: int) -> int:
    while index < limit and text[index] in " \t\r\n":
        index += 1
    return index


def _markdown_inline_link_end(text: str, open_paren: int) -> int:
    """End of a simple valid inline link destination/title, or -1 when malformed.

    Handles angle destinations, balanced parentheses in bare destinations, and quoted titles
    inside the bounded lexical slice. It intentionally does not implement the complete
    CommonMark delimiter algorithm.
    """
    limit = min(len(text), open_paren + _MARKDOWN_SCAN_SLICE_LIMIT)
    index = _markdown_skip_space(text, open_paren + 1, limit)
    if index >= limit:
        return -1
    if text[index] == ")":
        return index + 1
    if text[index] == "<":
        end = text.find(">", index + 1, limit)
        newline = text.find("\n", index + 1, limit)
        if end < 0 or (newline >= 0 and newline < end):
            return -1
        index = end + 1
    else:
        destination_start = index
        depth = 0
        while index < limit:
            character = text[index]
            if character == "\\":
                index += 2
                continue
            if character in " \t\r\n":
                break
            if character == "(":
                depth += 1
            elif character == ")":
                if depth == 0:
                    break
                depth -= 1
            index += 1
        if index == destination_start or index >= limit or depth != 0:
            return -1
    index = _markdown_skip_space(text, index, limit)
    if index < limit and text[index] == ")":
        return index + 1
    if index < limit and (text[index] in "'\"" or text[index] == "("):
        quote = text[index]
        index += 1
        while index < limit:
            if text[index] == "\\":
                index += 2
                continue
            if text[index] == (")" if quote == "(" else quote):
                index += 1
                break
            index += 1
        else:
            return -1
        index = _markdown_skip_space(text, index, limit)
        if index < limit and text[index] == ")":
            return index + 1
    return -1


def _markdown_link_at(text: str, index: int, references: set[str]) -> tuple[str, int] | None:
    """Visible label text and end for a simple inline/reference Markdown link."""
    close = _markdown_bracket_end(text, index)
    if close < 0:
        return None
    label = text[index + 1:close]
    after = close + 1
    if after < len(text) and text[after] == "(":
        end = _markdown_inline_link_end(text, after)
        if end >= 0:
            return label, end
    reference_label: str | None = None
    end = after
    if after < len(text) and text[after] == "[":
        reference_close = _markdown_bracket_end(text, after)
        if reference_close < 0:
            return None
        reference_label = text[after + 1:reference_close] or label
        end = reference_close + 1
    else:
        reference_label = label
    if _markdown_normalized_label(reference_label) in references:
        return label, end
    return None

def _strip_markdown_backslash_escapes(text: str) -> str:
    """Remove backslashes before ASCII punctuation: Markdown renders the punctuation literally."""
    return re.sub(r'\\([!"#$%&\'()*+,\-./:;<=>?@\[\]^`{|}~_])', r'\1', text)


def _strip_emphasis_underscores(text: str) -> str:
    """Remove underscore emphasis delimiters in flank-valid positions only.

    Intra-word underscores (alphanumeric on both sides) are literal prose characters in
    CommonMark, not emphasis, so snake_case spellings survive; delimiters in emphasis-valid
    flanking positions are formatting rather than prose. This is a lexical approximation of
    the delimiter rules, not a complete emphasis parser.
    """
    text = re.sub(r"(?<![A-Za-z0-9])_+(?=[A-Za-z0-9])", "", text)
    return re.sub(r"(?<=[A-Za-z0-9])_+(?![A-Za-z0-9])", "", text)


_NONRENDERED_HTML_ELEMENTS = {"script", "style", "template"}
def _html_tag_attributes(tag_text: str) -> list[tuple[str, str | None]]:
    """Lex attribute name/value pairs from one tag, respecting quoted whitespace."""
    name_end = re.match(r"</?[A-Za-z][\w:-]*", tag_text)
    if name_end is None:
        return []
    attributes: list[tuple[str, str | None]] = []
    position = name_end.end()
    while position < len(tag_text):
        while position < len(tag_text) and tag_text[position] in " \t\r\n\f/":
            position += 1
        if position >= len(tag_text) or tag_text[position] == ">":
            break
        name_match = re.match(r"[^\s/>=\"'`]+", tag_text[position:])
        if name_match is None:
            break
        attribute_name = name_match.group(0).lower()
        position += len(name_match.group(0))
        value: str | None = None
        save = position
        while position < len(tag_text) and tag_text[position] in " \t\r\n\f":
            position += 1
        if position < len(tag_text) and tag_text[position] == "=":
            position += 1
            while position < len(tag_text) and tag_text[position] in " \t\r\n\f":
                position += 1
            if position < len(tag_text) and tag_text[position] in "'\"":
                quote = tag_text[position]
                close = tag_text.find(quote, position + 1)
                if close < 0:
                    value = tag_text[position + 1:]
                    position = len(tag_text)
                else:
                    value = tag_text[position + 1:close]
                    position = close + 1
            else:
                unquoted = re.match(r"[^\s>]+", tag_text[position:])
                if unquoted is not None:
                    value = unquoted.group(0)
                    position += len(value)
        else:
            position = save
        attributes.append((attribute_name, value))
    # HTML attribute parsing keeps only the first occurrence of a duplicate attribute
    # name; later duplicates are ignored by the parser rather than overriding.
    first: dict[str, str | None] = {}
    for attribute_name, value in attributes:
        if attribute_name not in first:
            first[attribute_name] = value
    return [(name, value) for name, value in first.items()]


def _css_declarations(style: str) -> list[tuple[str, str]]:
    """Split one inline style into declarations, respecting quoted strings.

    A `;` inside a quoted CSS string is string content, not a declaration separator, so
    `content:';display:none;'` is not a hiding declaration. CSS cascade order within one
    style attribute is last-declaration-wins per property; callers must evaluate the final
    value of each property rather than any matching declaration.
    """
    # One tokenization pass handles comments and quoted strings together: `/*` inside a
    # quoted string is string content, not a comment opener, and an unclosed comment
    # extends to end-of-input as browsers tokenize it. Only `;` outside both constructs
    # separates declarations.
    declarations: list[str] = []
    current: list[str] = []
    quote: str | None = None
    escaped = False
    in_comment = False
    index = 0
    while index < len(style):
        character = style[index]
        if in_comment:
            if character == "*" and index + 1 < len(style) and style[index + 1] == "/":
                in_comment = False
                # CSS comments produce no token of their own, which means they split
                # identifiers rather than joining them: `n/**/one` tokenizes as two
                # separate idents in a browser, not `none`. Emitting a token separator
                # reproduces that behavior for the keyword grammars validated here, so
                # comment-split hiding declarations fail the value whitelist and the
                # content stays scanned as visible exactly as the browser renders it.
                current.append(" ")
                index += 2
            else:
                index += 1
            continue
        if quote is not None:
            if escaped:
                # A backslash-newline pair is a CSS line continuation inside a string,
                # not a bad-string terminator.
                escaped = False
            elif character in "\n\r\f":
                # Browsers terminate a string token at an unescaped newline as a bad
                # string; the enclosing declaration is dropped at parse time, and the
                # following `;` still ends it so later declarations apply. The NUL
                # sentinel cannot occur in any valid keyword value, so the declaration
                # fails the value whitelist and is dropped like the browser's parse error.
                quote = None
                current.append("\x00")
                index += 1
                continue
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
            current.append(character)
            index += 1
            continue
        if character == "/" and index + 1 < len(style) and style[index + 1] == "*":
            in_comment = True
            index += 2
            continue
        if character in "'\"":
            quote = character
            current.append(character)
            index += 1
            continue
        if character == ";":
            declarations.append("".join(current))
            current = []
            index += 1
            continue
        current.append(character)
        index += 1
    declarations.append("".join(current))
    parsed: list[tuple[str, str]] = []
    for declaration in declarations:
        # Re-split respecting quotes: a `:` inside a quoted string is not the separator.
        quote = None
        separator = -1
        escaped = False
        for index, character in enumerate(declaration):
            if quote is not None:
                if escaped:
                    escaped = False
                elif character == "\\":
                    escaped = True
                elif character == quote:
                    quote = None
                continue
            if character in "'\"":
                quote = character
                continue
            if character == ":":
                separator = index
                break
        if separator < 0:
            continue
        prop = _css_scan_decoded(declaration[:separator]).strip().lower()
        value = _css_scan_decoded(declaration[separator + 1:]).strip().lower()
        important = bool(re.search(r"!\s*important\s*$", value))
        value = re.sub(r"!\s*important\s*$", "", value).strip()
        if prop:
            parsed.append((prop, value + (" !" if important else "")))
    return parsed


_CSS_DISPLAY_VALUES = frozenset((
    "none", "block", "inline", "inline-block", "flex", "inline-flex", "grid",
    "inline-grid", "flow", "flow-root", "table", "table-row", "table-cell",
    "table-caption", "table-row-group", "table-header-group", "table-footer-group",
    "table-column", "table-column-group", "list-item", "contents", "run-in",
    "inline-table", "ruby", "ruby-base", "ruby-text", "ruby-base-container",
    "ruby-text-container",
    "inherit", "initial", "unset", "revert", "revert-layer",
))
_CSS_VISIBILITY_VALUES = frozenset((
    "visible", "hidden", "collapse", "inherit", "initial", "unset", "revert",
    "revert-layer",
))


def _css_declaration_value_valid(prop: str, value: str) -> bool:
    """Whether one cascaded display/visibility value is a keyword CSS would accept.

    Browsers drop syntactically invalid declarations at parse time, so an invalid later
    declaration cannot override a valid earlier one. Multi-keyword display spellings such
    as `inline flow` are valid CSS; every keyword must be recognized.
    """
    vocabulary = {"display": _CSS_DISPLAY_VALUES,
                  "visibility": _CSS_VISIBILITY_VALUES}.get(prop)
    if vocabulary is None:
        return True
    keywords = value.split()
    if not keywords or not all(keyword in vocabulary for keyword in keywords):
        return False
    if prop != "display" or len(keywords) == 1:
        return True
    # Multi-keyword display values are not a free keyword set: CSS display grammar admits
    # at most one outside keyword (block/inline/run-in), at most one inside keyword
    # (flow/flow-root/table/flex/grid/ruby), and list-item, without duplicates. Browser
    # parse errors such as `block inline` or duplicated keywords drop the declaration.
    if len(set(keywords)) != len(keywords):
        return False
    outside = {"block", "inline", "run-in"}
    inside = {"flow", "flow-root", "table", "flex", "grid", "ruby"}
    special = {"none", "contents", "inline-block", "inline-flex", "inline-grid",
               "inline-table", "table-row", "table-cell", "table-caption",
               "table-row-group", "table-header-group", "table-footer-group",
               "table-column", "table-column-group", "inherit", "initial", "unset",
               "revert", "revert-layer"}
    if any(keyword in special for keyword in keywords):
        return False
    outside_count = sum(keyword in outside for keyword in keywords)
    inside_count = sum(keyword in inside for keyword in keywords)
    list_count = sum(keyword == "list-item" for keyword in keywords)
    if outside_count > 1 or inside_count > 1 or list_count > 1:
        return False
    return outside_count + inside_count + list_count == len(keywords)


def _css_final_properties(style: str) -> dict[str, str]:
    """The cascaded final value of each property in one inline style.

    Important declarations outrank normal ones regardless of order; among declarations of
    the same importance the last wins. Declarations whose display/visibility values are not
    valid CSS keywords are dropped like browser parse errors rather than cascading.
    """
    final: dict[str, str] = {}
    final_important: dict[str, bool] = {}
    for prop, raw_value in _css_declarations(style):
        important = raw_value.endswith(" !")
        value = raw_value[:-2] if important else raw_value
        if not _css_declaration_value_valid(prop, value):
            continue
        if prop not in final or important or not final_important[prop]:
            final[prop] = value
            final_important[prop] = important
    return final


def _css_declaration_hidden(style: str) -> bool:
    """Whether one inline style value carries real display:none/visibility:hidden."""
    final = _css_final_properties(style)
    return ((final.get("display") == "none") or (final.get("visibility") == "hidden"))


def _html_element_hidden_cause(tag_text: str) -> str | None:
    """Why a tag hides its content: boolean attribute, display, or visibility.

    Attribute names must be exact: `data-hidden`, `aria-hidden`, `class="hidden"` and
    unknown CSS properties such as `xdisplay` are visible content in a browser, and treating
    them as hidden would erase published text from the scan. The cause matters because a
    `visibility:hidden` parent can be overridden by a `visibility:visible` descendant while
    `display:none` and the boolean attribute cannot.
    """
    attributes: dict[str, str | None] = {}
    for attribute_name, value in _html_tag_attributes(tag_text):
        # HTML character references are decoded in attribute values by the tokenizer,
        # so `style="display:&#110;one"` is the hiding declaration `display:none` in a
        # browser; classification must see the decoded value.
        attributes.setdefault(
            attribute_name, html.unescape(value) if value is not None else None)
    final = {}
    style_value = attributes.get("style")
    if style_value is not None:
        final = _css_final_properties(style_value)
    if final.get("display") == "none":
        return "display"
    if final.get("visibility") in ("hidden", "collapse"):
        return "visibility"
    if "hidden" in attributes and "display" not in final:
        # The boolean hidden attribute is implemented through the user-agent style
        # layer as `display:none`, so any valid inline display value overrides it in a
        # browser; only the absence of an inline display declaration leaves the element
        # hidden. An invalid display declaration drops at parse time and does not
        # override, which is exactly what the absence of a final value captures.
        return "attribute"
    return None


def _html_element_hidden(tag_text: str) -> bool:
    """Whether a tag hides its content: the boolean hidden attribute or a real inline style."""
    return _html_element_hidden_cause(tag_text) is not None


def _css_scan_decoded(text: str) -> str:
    """Inline-style scan variant with CSS comments stripped and escapes decoded.

    CSS tokenization discards `/*...*/` comments and decodes backslash-hex escapes before
    declaration matching, so `display:/**/none` and `display:\00006eone` are the hidden
    declaration rather than distinct spellings. This is a conservative lexical variant, not
    a CSS parser.
    """
    text = re.sub(r"/\*.*?(?:\*/|$)", "", text, flags=re.S)

    def escape(match: re.Match[str]) -> str:
        try:
            return chr(int(match.group(1), 16))
        except (ValueError, OverflowError):
            return ""

    decoded = re.sub(r"\\([0-9a-fA-F]{1,6})\s?", escape, text)
    # A backslash followed by a non-hexdigit, non-newline character is a simple escape
    # of that character in CSS tokenization, so `\none` is the identifier `none`.
    return re.sub(r"\\([^0-9a-fA-F\n\r\f])", r"\1", decoded)


def _render_invisible_markup_expanded(text: str, _depth: int = 0) -> str:
    """A conservative scan variant without markup that contributes no rendered text.

    This is not a complete renderer. HTML tags/comments, simple hidden or non-rendered element
    content, inline images, link destinations, empty inline links, and Markdown emphasis/code
    markers are formatting structure rather than prose characters, so they may not split an
    otherwise visible claim or figure from the custody scanner. Link text remains visible.
    Unclosed non-rendered elements are treated as hiding the remainder rather than silently
    clearing them, while an unclosed Markdown comment opener remains literal visible text.
    Markdown collection parsing is deliberately simple: nested
    bracket balancing and complex link destinations remain outside the lexical gate.
    """
    if _depth >= 32:
        return text.replace("*", "").replace("`", "").replace("~~", "")
    # Markdown autolinks render as a link whose visible text is the URI itself, so
    # `<https://host/7.568>` contributes its URI bytes to the scan rather than being
    # consumed as an unknown HTML tag whose attribute-position bytes never render.
    text = re.sub(r"<((?:[A-Za-z][A-Za-z0-9+.\-]{1,31}:[^\s<>]{1,2048}))>", r"\1", text)
    text = re.sub(r"<([A-Za-z0-9.!#$%&'*+/=?^_`{|}~\-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9.\-]{0,251})?)>",
                  r"\1", text)
    output: list[str] = []
    index = 0
    svg_depth = 0
    references = _markdown_reference_labels(text)
    while index < len(text):
        if text.startswith("<!--", index):
            close = text.find("-->", index + 4)
            if close < 0:
                # Markdown renderers expose an unclosed comment opener as literal text. Treating
                # it as hiding the remainder would erase visible prose from the scan.
                output.append(text[index])
                index += 1
                continue
            index = close + 3
            continue
        if text.startswith("![", index):
            close = _markdown_bracket_end(text, index + 1)
            if close >= 0 and close + 1 < len(text) and text[close + 1] == "(":
                end = _markdown_inline_link_end(text, close + 1)
                if end >= 0:
                    # Images are formatting structure rather than prose: the custody
                    # threat is laundering through markup, and treating image syntax as
                    # invisible rejoins the surrounding scan text, so no attacker
                    # arrangement of alt bytes can break a visible claim or figure in
                    # the scan. A successfully rendered image displays no alt text at
                    # all, so this is browser-faithful for the render that matters.
                    index = end
                    continue
        elif text[index] == "[":
            link = _markdown_link_at(text, index, references)
            if link is not None:
                label, end = link
                output.append(_render_invisible_markup_expanded(label, _depth + 1))
                index = end
                continue
        if text[index] == "`":
            # Markdown code spans make their bytes literal visible text: markup inside
            # them is not interpreted by a renderer, so the scan must copy the contents
            # verbatim rather than treating `<...>` as HTML. The closing fence is a
            # backtick run of exactly the same length; an unclosed opener is ordinary
            # text and falls through to normal scanning.
            run_end = index
            while run_end < len(text) and text[run_end] == "`":
                run_end += 1
            tick_count = run_end - index
            close = text.find("`" * tick_count, run_end)
            if close >= 0:
                output.append(text[run_end:close])
                index = close + tick_count
                continue
        if (index == 0 or text[index - 1] == "\n"):
            fence = re.match(r" {0,3}(`{3,}|~{3,})", text[index:])
            if fence is not None:
                fence_char = fence.group(1)[0]
                fence_len = len(fence.group(1))
                fence_close = re.compile(
                    r"\n {0,3}" + re.escape(fence_char) + "{" + str(fence_len) + r",}[ \t]*(?:\n|$)")
                close_match = fence_close.search(text, index + fence.end())
                body_end = close_match.start() + 1 if close_match is not None else len(text)
                line_end = text.find("\n", index)
                first_end = len(text) if line_end < 0 else line_end + 1
                output.append(text[first_end:body_end])
                if close_match is not None:
                    index = close_match.end()
                else:
                    index = len(text)
                continue
            if text.startswith("    ", index) or text.startswith("\t", index):
                # An indented line is literal code text in Markdown, not markup. This is
                # a conservative approximation of the indented-code rule (it cannot in
                # truth interrupt a paragraph), and over-literalness scans more text as
                # visible, which is the fail-closed direction for this tripwire.
                line_end = text.find("\n", index)
                end = len(text) if line_end < 0 else line_end
                output.append(text[index:end])
                index = end
                continue
        if text[index] == "<":
            if text.startswith("<![CDATA[", index) and svg_depth > 0:
                # Inside SVG foreign content a CDATA section is real rendered text, not a
                # bogus comment; its content must stay inside the scan. Outside foreign
                # content the same bytes are a bogus comment handled below.
                cdata_end = text.find("]]>", index + 9)
                if cdata_end >= 0:
                    output.append(text[index + 9:cdata_end])
                    index = cdata_end + 3
                    continue
                output.append(text[index])
                index += 1
                continue
            if (text.startswith("<?", index) or text.startswith("<!", index)
                    or (text.startswith("</", index) and index + 2 < len(text)
                        and not text[index + 2].isalpha())):
                # Processing-instruction/declaration/CDATA-like spellings are bogus comments
                # in HTML rendering: they contribute no visible prose. An unclosed opener is
                # treated as literal text, matching the unclosed-comment rule, so visible
                # prose is never erased from the scan.
                bogus_end = text.find(">", index + 2)
                if bogus_end >= 0:
                    index = bogus_end + 1
                    continue
                output.append(text[index])
                index += 1
                continue
            tag = _html_tag_at(text, index)
            if tag is not None:
                tag_name, tag_text, tag_end = tag
                tag_name = tag_name.lower()
                closing = tag_text.startswith("</")
                self_closing = tag_text.rstrip().endswith("/>")
                if tag_name in ("svg", "math"):
                    if closing:
                        svg_depth = max(0, svg_depth - 1)
                    elif not self_closing:
                        svg_depth += 1
                hidden_cause = _html_element_hidden_cause(tag_text)
                if svg_depth > 0 and hidden_cause == "attribute":
                    # The boolean hidden attribute is defined only for HTML elements.
                    # SVG and MathML foreign content has no such attribute semantics in
                    # a browser — `<svg hidden>` and `<math hidden>` render visible —
                    # while real CSS display/visibility declarations still apply inside
                    # foreign content, so only the attribute cause is excepted.
                    hidden_cause = None
                invisible_element = (
                    tag_name in _NONRENDERED_HTML_ELEMENTS
                    or hidden_cause is not None)
                if not closing and not self_closing and tag_name in (
                        "xmp", "plaintext", "textarea", "title"):
                    # xmp/plaintext are rawtext elements and textarea/title are RCDATA:
                    # their content is literal character data in a browser, never live
                    # markup, so tag-shaped bytes inside render as visible text. Copy the
                    # raw content verbatim rather than recursively interpreting it.
                    # plaintext never ends: everything after it is literal text.
                    if tag_name == "plaintext":
                        output.append(text[tag_end:])
                        index = len(text)
                        continue
                    end_match = re.search(
                        rf"</{tag_name}(?=[\s/>])", text[tag_end:], re.I)
                    end_of_content = (tag_end + end_match.start()
                                      if end_match is not None else len(text))
                    output.append(text[tag_end:end_of_content])
                    index = end_of_content
                    continue
                if closing or self_closing or not invisible_element:
                    index = tag_end
                    continue
                # Hidden/non-rendered content ends at the close tag matching the opener at
                # the same nesting depth. Nested same-name opens count, and tags lexed with
                # their quoted attributes cannot terminate the element early, so neither a
                # nested `<span>...</span>` pair nor `</span>` bytes inside a descendant
                # quoted attribute exposes hidden trailing content as visible.
                depth = 1
                scan = tag_end
                end_index = -1
                inner_open: list[str] = []
                # HTML tree construction auto-closes an open `<p>` before any block-level
                # start tag; a hidden paragraph therefore cannot hide the block content
                # after it. This is a conservative approximation of the real insertion-mode
                # rules, not a complete tree builder.
                p_breakers = {"address", "article", "aside", "blockquote", "details", "div",
                              "dl", "fieldset", "figcaption", "figure", "footer", "form",
                              "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "main",
                              "menu", "nav", "ol", "p", "pre", "section", "table", "ul",
                              "xmp", "plaintext", "listing"}
                while scan < len(text):
                    if text[scan] == "<":
                        if text.startswith("<!--", scan):
                            comment_end = text.find("-->", scan + 4)
                            scan = len(text) if comment_end < 0 else comment_end + 3
                            continue
                        if (text.startswith("<?", scan) or text.startswith("<!", scan))                                 and not text.startswith("<![CDATA[", scan):
                            bogus_end = text.find(">", scan + 2)
                            scan = len(text) if bogus_end < 0 else bogus_end + 1
                            continue
                        if text.startswith("<![CDATA[", scan):
                            cdata_end = text.find("]]>", scan + 9)
                            scan = len(text) if cdata_end < 0 else cdata_end + 3
                            continue
                        inner = _html_tag_at(text, scan)
                        if inner is None and scan + 1 < len(text) and (
                                text[scan + 1].isalpha()
                                or (text[scan + 1] == "/" and scan + 2 < len(text)
                                    and text[scan + 2].isalpha())):
                            # A tag-shaped opener that cannot lex inside its bounded
                            # lookahead is pathological; treating hidden content as ended
                            # scans the remainder as visible rather than dropping bytes
                            # that a browser may render.
                            end_index = scan
                            break
                        if inner is not None:
                            inner_name, inner_text, inner_end = inner
                            if (tag_name == "p" and not inner_text.startswith("</")
                                    and inner_name.lower() in p_breakers):
                                end_index = scan
                                break
                            # HTML tree construction implicitly closes several elements
                            # when a sibling-start tag appears: `<li>` before a new `<li>`,
                            # `<dt>`/`<dd>` before either, `<option>` before `<option>`,
                            # and table cells/rows before table structure. A hidden open
                            # element therefore cannot hide the following sibling's content
                            # unless an intervening non-inline element is still open inside
                            # it; inline formatting elements do not block the implied end.
                            headings = {"h1", "h2", "h3", "h4", "h5", "h6"}
                            implicit_closers = {
                                "li": {"li"},
                                "dt": {"dt", "dd"},
                                "dd": {"dt", "dd"},
                                "option": {"option", "optgroup"},
                                "optgroup": {"optgroup"},
                                "tr": {"tr"},
                                "td": {"td", "th", "tr"},
                                "th": {"td", "th", "tr"},
                                "button": {"button"},
                                "a": {"a"},
                                "nobr": {"nobr"},
                                "select": {"select"},
                                "table": {"table"},
                                "tbody": {"tbody", "thead", "tfoot"},
                                "thead": {"tbody", "thead", "tfoot"},
                                "tfoot": {"tbody", "thead", "tfoot"},
                            }
                            for heading in headings:
                                implicit_closers[heading] = set(headings)

                            def push_inner_open(name: str) -> None:
                                # A start tag implicitly closes an open sibling-level
                                # element of its closure class inside the hidden content
                                # exactly as in the outer tree: the second `<button>`
                                # closes the first, so a stale open element cannot keep
                                # blocking the hidden element's own implicit closure.
                                while (inner_open
                                       and name in implicit_closers.get(inner_open[-1],
                                                                        ())):
                                    inner_open.pop()
                                inner_open.append(name)
                            # The tree-construction scope check scans the open-element
                            # stack top-down: the target closes unless a special element
                            # other than address/div/p intervenes. Inline formatting
                            # elements never block, and neither do address/div/p — which is
                            # why `<li hidden>secret<div><li>` still closes the hidden item
                            # in a browser — while intervening list/table structure does.
                            special_blocking = {
                                "applet", "article", "aside", "blockquote", "body",
                                "button", "caption", "center", "colgroup", "details",
                                "embed", "fieldset", "figcaption", "figure", "footer",
                                "form", "frame", "frameset", "h1", "h2", "h3", "h4", "h5",
                                "h6", "head", "header", "hr", "html", "iframe", "img",
                                "input", "li", "link", "listing", "main", "marquee",
                                "menu", "nav", "object", "ol", "param", "plaintext",
                                "pre", "script", "section", "select", "style", "summary",
                                "table", "tbody", "td", "template", "textarea", "tfoot",
                                "th", "thead", "tr", "ul", "xmp",
                            }
                            if (not inner_text.startswith("</")
                                    and tag_name in implicit_closers
                                    and inner_name.lower() in implicit_closers[tag_name]
                                    and not any(open_name in special_blocking
                                                and open_name != tag_name
                                                for open_name in inner_open)):
                                end_index = scan
                                break
                            void_elements = {
                                "area", "base", "br", "col", "embed", "hr", "img",
                                "input", "link", "meta", "param", "source", "track",
                                "wbr",
                            }
                            inner_lower = inner_name.lower()
                            inner_closing = inner_text.startswith("</")
                            if inner_lower in void_elements and not inner_closing:
                                # Void elements have no contents and no end tag: they
                                # neither nest nor block the implicit closure of an
                                # enclosing element in the tree-construction scope check.
                                scan = inner_end
                                continue
                            if (tag_name in ("script", "style") and inner_closing
                                    and inner_lower == tag_name):
                                # HTML rawtext elements never nest: script/style content is
                                # raw character data and the first matching end tag closes
                                # the element regardless of any tag-shaped bytes inside.
                                end_index = inner_end
                                break
                            if inner_lower == tag_name:
                                if inner_closing:
                                    depth -= 1
                                    if depth == 0:
                                        end_index = inner_end
                                        break
                                elif not inner_text.rstrip().endswith("/>"):
                                    depth += 1
                                    push_inner_open(inner_lower)
                            elif inner_closing:
                                if inner_lower in inner_open:
                                    while inner_open and inner_open[-1] != inner_lower:
                                        inner_open.pop()
                                    if inner_open:
                                        inner_open.pop()
                                else:
                                    # An end tag with no matching open element inside the
                                    # hidden content belongs to an ancestor. HTML tree
                                    # construction pops all intervening inline elements at
                                    # such an end tag, including unclosed descendants, so
                                    # the hidden element cannot hide text after it. This is
                                    # a conservative approximation of the insertion-mode
                                    # rules, and scanning the trailing bytes as visible is
                                    # the fail-closed direction. A genuinely unmatched end
                                    # tag that a browser would ignore (no such ancestor
                                    # open) over-detects visible text instead, which is the
                                    # documented residual of the lexical tripwire.
                                    end_index = scan
                                    break
                            elif not inner_text.rstrip().endswith("/>"):
                                push_inner_open(inner_lower)
                            scan = inner_end
                            continue
                    elif not text[scan].isspace():
                        # HTML tree construction foster-parents character content that
                        # appears directly inside table structure (`table`, `tbody`,
                        # `thead`, `tfoot`, `tr`) rather than inside a cell or caption,
                        # and drops text inside `select` outside `option`/`optgroup` to
                        # outside the element. Either way the bytes render outside the
                        # hidden element, so hidden content cannot extend past them.
                        if tag_name in ("table", "tbody", "thead", "tfoot", "tr"):
                            if not any(open_name in ("td", "th", "caption")
                                       for open_name in inner_open):
                                end_index = scan
                                break
                        if tag_name == "select":
                            if not any(open_name in ("option", "optgroup")
                                       for open_name in inner_open):
                                end_index = scan
                                break
                    scan += 1
                if hidden_cause == "visibility":
                    # A `visibility:hidden` parent is overridden by any
                    # `visibility:visible` descendant in real CSS cascade. The region
                    # probe must be depth-aware: a nested same-name element that closes
                    # early cannot truncate the search before a later visible descendant.
                    region = text[tag_end:end_index if end_index >= 0 else len(text)]
                    if re.search(r"visibility\s*:", _css_scan_decoded(region), re.I):
                        index = tag_end
                        continue
                if end_index < 0:
                    break
                index = end_index
                continue
        output.append(text[index])
        index += 1
    return "".join(output).replace("*", "").replace("`", "").replace("~~", "")


_YAML_ANCHOR_DEFINITION = re.compile(
    r"&([A-Za-z0-9_-]+)(?:[ \t]+(?:!!?[A-Za-z0-9_/:.-]+|!<[^>\s]*>))*"
    r"(?:[ \t]+([^\s,}\]&#*]+)|[ \t]*(?:\#[^\n]*)?\n(?:[ \t]*\#[^\n]*\n|[ \t]*\n)*[ \t]+(?:(?:!!?[A-Za-z0-9_/:.-]+|!<[^>\s]*>)[ \t]+)*([^\s,}\]&#*\n]+))")


def _yaml_alias_expanded(text: str) -> str:
    """Expand simple YAML anchor/alias scalar spellings for the conservative scan.

    `a: &p pairs_per_s` followed by `*p: 1` decodes to a mapping carrying the exact key
    `pairs_per_s`. Lexically substituting the anchored scalar at alias spellings keeps the
    semantically exact key inside the tripwire without a complete YAML parser. Only simple
    short unquoted scalar anchors are expanded; anchored collections, quoted scalars and
    merge keys remain documented residual parser boundaries.
    """
    anchors: dict[str, str] = {}
    for match in re.finditer(r"&([A-Za-z0-9_-]+)", text):
        if len(match.group(1)) > 128:
            raise PilotScanBoundaryError(
                "YAML anchor name exceeds the scanner's bounded spelling; refusing to treat "
                "the input as clear")
    for match in _YAML_ANCHOR_DEFINITION.finditer(text):
        name = match.group(1)
        scalar = match.group(2) or match.group(3) or ""
        if re.fullmatch(r"[>|][+-]?", scalar) or scalar.startswith(("'", '"')):
            # A block-scalar header or quoted opener is not the anchored scalar; the
            # dedicated forms below reconstruct the real scalar content instead.
            scalar = ""
        if len(name) <= 128 and len(scalar) <= 4096 and scalar:
            anchors.setdefault(name, scalar)
    # Block-scalar anchors (`&p >-` or `&p |-` followed by an indented scalar line) decode
    # to the indented scalar text, and double-quoted anchors join backslash-newline
    # continuations. Both are valid spellings of the exact anchored scalar, so the alias
    # expansion must reconstruct them rather than leaving the semantically exact key
    # invisible.
    block_anchor = re.compile(
        r"&([A-Za-z0-9_-]{1,128})[ \t]+(?:(?:!!?[A-Za-z0-9_/:.-]+|!<[^>\s]*>)[ \t]+)*"
        r"[>|][+-]?[ \t]*(?:\#[^\n]*)?\r?\n"
        r"(?:[ \t]*\#[^\n]*\r?\n|[ \t]*\r?\n)*[ \t]+([^\s,}\]&#*\r\n]+)")
    for match in block_anchor.finditer(text):
        if len(match.group(2)) <= 4096:
            anchors.setdefault(match.group(1), match.group(2))
    single_anchor = re.compile(
        r"&([A-Za-z0-9_-]{1,128})[ \t]+(?:(?:!!?[A-Za-z0-9_/:.-]+|!<[^>\s]*>)[ \t]+)*"
        r"'((?:[^'\n]|''){1,4096}?)'")
    for match in single_anchor.finditer(text):
        scalar = match.group(2).replace("''", "'")
        anchors.setdefault(match.group(1), scalar)
    quoted_anchor = re.compile(
        r'&([A-Za-z0-9_-]{1,128})[ \t]+(?:(?:!!?[A-Za-z0-9_/:.-]+|!<[^>\s]*>)[ \t]+)*'
        r'"((?:[^"\\\n]|\\.|\\\r?\n){1,4096}?)"')
    for match in quoted_anchor.finditer(text):
        scalar = re.sub(r"\\\r?\n[ \t]*", "", match.group(2))
        scalar = scalar.replace('\\"', '"').replace("\\\\", "\\")
        anchors.setdefault(match.group(1), scalar)
    if not anchors:
        return text
    return re.sub(r"\*([A-Za-z0-9_-]+)",
                  lambda match: anchors.get(match.group(1), match.group(0)), text)


def _unicode_scan_text(text: str, *, expand_yaml_escapes: bool = True,
                       render_markup: bool = True) -> tuple[str, str]:
    """Conservative Unicode scan variants: invisible/control characters stripped, whitespace unified."""
    aliased = _yaml_alias_expanded(text)
    expanded = _yaml_escape_expanded(aliased) if expand_yaml_escapes else aliased
    # Rendered-markup expansion applies only where markup is actually interpreted by a
    # rendering consumer. JSON/YAML/CSV/TSV bytes are data, not documents a browser
    # renders: a `<span hidden>` spelling inside one string value must never erase the
    # neighboring keys from the scan, so those formats scan raw.
    # Entity decoding follows markup scanning, never precedes it: in a browser
    # `&lt;span hidden&gt;` renders as literal visible text and no tag structure is
    # formed from decoded bytes, so scanning markup after unescaping would let
    # entity-encoded pseudo-tags erase visible content from the scan.
    rendered = (html.unescape(_render_invisible_markup_expanded(expanded))
                if render_markup else expanded)
    unescaped = unicodedata.normalize("NFKC", rendered)
    cfless = "".join(character for character in unescaped
                     if character in " \t\r\n" or not _scan_invisible_key_character(character))
    figure_source = "".join(character for character in unescaped
                            if not _scan_invisible_character(character))
    figure_text = re.sub(r"\s+", " ", _unify_scan_hyphens(
        _strip_emphasis_underscores(_strip_markdown_backslash_escapes(figure_source))))
    return cfless, figure_text


def pilot_hits(rel: str, data: bytes) -> list[str]:
    """What in one tracked file looks like a pilot value. Empty for a clean file."""
    suffix = Path(rel).suffix.lower()
    if suffix in _MODEL_SUFFIXES:
        return ["a fitted-model or array binary"]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        if suffix in _PILOT_KNOWN_BINARY_SUFFIXES:
            return []
        return ["non-UTF8 bytes in a file the pilot-value gate otherwise scans"]
    text = text.removeprefix("\ufeff")
    try:
        # Render expansion applies only where a consumer actually renders markup:
        # Markdown and HTML document suffixes. Every other format — data files, source
        # files, plain text, extensionless files — is scanned raw, because erasing or
        # joining bytes through a render model no consumer applies would hide literal
        # pilot bytes that are physically present in the tracked tree.
        render_markup = suffix in {".md", ".markdown", ".mdown", ".mkd",
                                   ".html", ".htm", ".xhtml"}
        key_text, figure_text = _unicode_scan_text(text, render_markup=render_markup)
        # YAML/CSS-style backslash escape namespaces collide lexically: `\0` is a YAML control
        # escape but the prefix of a CSS hex escape in inline styles. Scanning both the expanded
        # and unexpanded figure variants keeps either reading inside the tripwire.
        _, raw_figure_text = _unicode_scan_text(text, expand_yaml_escapes=False,
                                                render_markup=render_markup)
    except PilotScanBoundaryError as exc:
        return [str(exc)]
    figure_texts = {figure_text, raw_figure_text}
    hits = [f"figure {fig!r}" for fig in PILOT_FIGURES
            if any(fig in variant for variant in figure_texts)]
    if "\x00" in text and (suffix in _DATA_SUFFIXES or suffix in _PILOT_KNOWN_BINARY_SUFFIXES):
        hits.append("raw NUL byte in structured input exceeds the scanner's parser boundary")
    hits += [f"figure {name!r}" for name, pattern in _PILOT_FIGURE_VARIANTS
             if any(pattern.search(variant) for variant in figure_texts)]
    fields: set[str] = set()
    if suffix in _JSON_SUFFIXES:
        try:
            fields = _json_pilot_fields(key_text)
        except (ValueError, RecursionError):
            hits.append("JSON input exceeds the scanner's parser boundary; refusing to treat "
                        "an uninspectable JSON file as clear")
            fields = set()
    elif suffix in _DELIMITED_SUFFIXES:
        try:
            if "\x00" in key_text:
                raise csv.Error("NUL byte in delimited input")
            fields = _delimited_pilot_fields(key_text, _DELIMITED_SUFFIXES[suffix])
        except (csv.Error, ValueError, RecursionError):
            hits.append("delimited input exceeds the scanner's parser boundary; refusing to "
                        "treat an uninspectable CSV/TSV file as clear")
            fields = set()
    elif suffix in _YAML_SUFFIXES:
        try:
            fields = _yaml_pilot_fields(key_text)
        except (ValueError, RecursionError):
            hits.append("YAML input exceeds the scanner's parser boundary; refusing to treat "
                        "an uninspectable YAML file as clear")
            fields = set()
    elif suffix in _PILOT_KNOWN_BINARY_SUFFIXES:
        # A binary-looking suffix does not clear decodable UTF-8 text. There is no reliable
        # format admission signal in such a file, so scan it conservatively as every supported
        # data spelling; parser boundaries fail closed rather than clearing the input.
        try:
            fields = _json_pilot_fields(key_text)
        except (ValueError, RecursionError):
            hits.append("binary-looking UTF-8 input exceeds the scanner's JSON parser boundary")
            fields = set()
        try:
            fields.update(_yaml_pilot_fields(key_text))
        except (ValueError, RecursionError):
            hits.append("binary-looking UTF-8 input exceeds the scanner's YAML parser boundary")
            fields = set()
        for delimiter in (",", "\t"):
            try:
                if "\x00" in key_text:
                    raise csv.Error("NUL byte in delimited input")
                fields.update(_delimited_pilot_fields(key_text, delimiter))
            except (csv.Error, ValueError, RecursionError):
                hits.append("binary-looking UTF-8 input exceeds the scanner's delimited parser boundary")
                break
    return hits + [f"field {name!r} with a value" for name in sorted(fields)]


# --- retracted claims ---------------------------------------------------------------------
#
# `docs/RETRACTIONS.md` R4 and R5 sat for days beside a paper, a README lede, a coverage row
# and a hosted page that still made the withdrawn statements (`docs/DECISIONS.md` D095). A
# retraction that lives only in the retractions file is a footnote. This gate reads
# `RETRACTED-PHRASES.txt` -- one `label | regular expression` per line -- and fails on any
# tracked text file, and on the paper's PDF text, that matches one outside a passage that says
# it is withdrawn. An absent, failed, empty or uninspectable PDF text extraction is itself a
# failure because an unscanned deposit cannot be treated as clear.
#
# What it is and is not. It is a tripwire for the wordings that were published. It cannot see
# a paraphrase, and a new retraction is covered only once its wording is added to the list.

RETRACTED_PHRASES = ROOT / "RETRACTED-PHRASES.txt"
RETRACTION_RECORD = ("docs/RETRACTIONS.md", "docs/DECISIONS.md", "RETRACTED-PHRASES.txt")
WITHDRAWAL_LANGUAGE = re.compile(
    r"withdr[ae]w|retract|corrected|correction|does not stand|do not stand|did not survive"
    r"|used to say|v2\.0 (said|advised)|earlier version", re.I)
# Kept as a compatibility alias for tests/importers; it is deliberately not sufficient on
# its own. A hit is excused only when the window carries both withdrawal language and the
# exact retraction label for that hit.
WITHDRAWAL_MARK = WITHDRAWAL_LANGUAGE
WITHDRAWAL_WINDOW = 400
AS_PUBLISHED_HEAD = 2500
BINARY_SUFFIXES = (".pdf", ".png", ".jpg", ".jpeg", ".gif", ".woff", ".woff2", ".joblib",
                   ".npz", ".npy", ".ico", ".zip", ".gz")


def as_published_files(text: str) -> set[str]:
    return {line.partition("|")[2].strip() for line in text.splitlines()
            if line.strip().startswith("as-published")}


def _plural_parenthetical_label_list_state(
        window: str, strong_at: int, target_at: int, number: str) -> bool | None:
    """Whether a plural withdrawal label list is valid, invalid, or absent."""
    opening = window.rfind("(", strong_at, target_at)
    closing = window.find(")", target_at, min(len(window), target_at + 120))
    if opening == -1 or closing == -1 or ")" in window[opening + 1:target_at]:
        return None
    labels = re.findall(r"\bR\d+\b", window[opening + 1:closing])
    if number not in labels or len(labels) < 2:
        return None
    sentence_start = 0
    for boundary in re.finditer(r"[.!?](?:\s|$)", window[:strong_at]):
        sentence_start = boundary.end()
    sentence_end_match = re.search(r"[.!?](?:\s|$)", window[closing + 1:])
    sentence_end = (closing + 1 + sentence_end_match.start()
                    if sentence_end_match is not None else len(window))
    sentence = window[sentence_start:sentence_end]
    # Sentence punctuation does not launder a direct denial or continued-validity claim.
    # Mere later citation of the retraction label is not itself a reversal: legitimate
    # corrections cite their own retraction records while explaining the replacement claim.
    trailing_after_list = window[closing + 1:]
    if _post_coupling_invalidates(window, closing + 1, number):
        return False
    continued_validity = re.compile(
        r"\b(?:is|are|was|were|remains?|continues?|still)\s+"
        r"(?:to\s+)?(?:still\s+)?(?:valid|correct|accurate|true|supported|holds?|stands?)\b", re.I)
    if continued_validity.search(trailing_after_list):
        return False
    selective = re.compile(
        r"\b(?:not|only|except|but|first|second|third|one|either|neither|listed|"
        r"review(?:ed)?|under|former|latter|while|although|though|yet|however)\b", re.I)
    if selective.search(sentence):
        return False
    plural = re.search(
        r"\b(two|three|four|several|both)\b[\s\S]{0,100}?"
        r"\b(?:are|were)\s+(?:withdrawn|retracted)\b", sentence, re.I)
    if plural is None:
        return None
    expected_counts = {"two": 2, "both": 2, "three": 3, "four": 4}
    expected_count = expected_counts.get(plural.group(1).lower())
    return (expected_count is not None
            and len(labels) == expected_count and len(set(labels)) == len(labels))


def _post_coupling_invalidates(window: str, start: int, number: str,
                               *, include_unlabelled_validity: bool = True) -> bool:
    """Whether later text directly reverses or continues the exact withdrawn label.

    Comma-parenthetical adverbs (`cannot, however, occur`) are ordinary punctuation around
    the same words, so the commaless variant of the trailing text is scanned alongside the
    original. Stripping commas over-detects rather than silently clearing, and the inverted
    comma-denial family is matched against the original variant first.
    """
    if _post_coupling_invalidates_text(
            window, start, number, include_unlabelled_validity=include_unlabelled_validity):
        return True
    if "," in window:
        compressed = window.replace(",", "")
        compressed_start = len(window[:start].replace(",", ""))
        return _post_coupling_invalidates_text(
            compressed, compressed_start, number,
            include_unlabelled_validity=include_unlabelled_validity)
    return False


def _post_coupling_invalidates_text(window: str, start: int, number: str,
                                    *, include_unlabelled_validity: bool = True) -> bool:
    """Whether later text directly reverses or continues the exact withdrawn label.

    Sentence punctuation does not launder a denial: `R5 is withdrawn. R5 remains valid.`
    cannot be used as a completed withdrawal of R5. Mere re-citation of the label is not a
    reversal because legitimate corrections cite their retraction records; the screen is for
    direct negated-withdrawal or continued-validity constructions only.
    """
    trailing = window[start:]
    escaped = re.escape(number)
    negated_withdrawal = re.compile(
        rf"\b{escaped}\b[^.!?]*?\b(?:is|are|was|were|has|have|had|remains?|continues?|stays?)\b"
        rf"[^.!?]*?\b(?:not|never|no\s+longer)\b[^.!?]*?"
        r"\b(?:been\s+)?(?:withdrawn|retracted)\b", re.I)
    if negated_withdrawal.search(trailing):
        return True
    reverse_order_denial = re.compile(
        rf"\b(?:not|never)\s+(?:withdrawn|retracted)\s*:\s*{escaped}\b", re.I)
    if reverse_order_denial.search(trailing):
        return True
    trailing_sentences = re.split(r"(?<=[.!?])\s+", trailing)
    withdrawal_word = re.compile(r"\b(?:withdraw\w*|withdrew|retract\w*)\b", re.I)
    matrix_prefix = re.compile(
        r"\b(?:it|this|that)(?:\s+is|['’]s)\b[^.!?]*?"
        r"\b(?:not|false|incorrect|wrong|untrue|inaccurate|invalid)\b[^.!?]*?\bthat\b", re.I)
    falsehood = re.compile(
        r"\b(?:false|incorrect|wrong|untrue|inaccurate|invalid)\b|\bnot\s+(?:true|correct|accurate)\b", re.I)
    claim_word = re.compile(r"\b(?:claim|statement|assertion|sentence)\b", re.I)
    label_word = re.compile(rf"\b{escaped}\b", re.I)
    nominal_of_label = re.compile(
        rf"(?:\b(?:withdrawal|retraction)\s+(?:of|for)\s+{escaped}\b|"
        rf"\b{escaped}(?:['’]s)?\s+(?:withdrawal|retraction)\b)", re.I)
    nominal_negative = re.compile(
        r"\b(?:not|never|no|false|incorrect|wrong|untrue|invalid|partial|incomplete|"
        r"provisional|tentative|temporary|conditional|omit|omits|omitted|fail|fails|failed|"
        r"decline|declines|declined|refuse|refuses|refused|absent|missing|ineffective|ineffectual|void|nominal)\b|"
        r"\bin\s+name\s+only\b", re.I)
    unlabelled_nominal_qualification = re.compile(
        r"\b(?:this|that|the)\s+(?:withdrawal|retraction)\b[^.!?]*?"
        r"(?:\b(?:partial|incomplete|provisional|tentative|temporary|conditional|"
        r"rescinded|reversed|cancelled|canceled)\b|"
        r"\bnot\s+(?:final|complete|effective)\b|\bnominal\b|\bin\s+name\s+only\b|"
        r"\b(?:void|invalid|null|ineffective|ineffectual)\b)", re.I)
    direct_withdrawal_qualification = re.compile(
        r"\b(?:partial|partially|incomplete|incompletely|provisional|provisionally|"
        r"tentative|tentatively|temporary|temporarily|conditional|nominal|nominally|"
        r"partly|partially\s+or\s+in\s+part|essentially|in\s+part|barely|scarcely|hardly|"
        r"ineffective|ineffectual|rescinded|reversed|cancelled|canceled|apparently|"
        r"reportedly|allegedly|supposedly|seemingly|effectively|virtually|practically)\b|"
        r"\bnot\s+(?:final|finally|complete|completely|fully|effective|effectively)\b", re.I)
    # Structural closure rather than grammar enumeration: any sentence carrying
    # withdrawal vocabulary together with negation, incapacity, pendency or scheduling
    # polarity contradicts a completed-withdrawal excuse regardless of how the English
    # construction is arranged. This deliberately over-detects — `The withdrawal does not
    # affect R4` invalidates too — because the gate is a custody tripwire whose documented
    # safe direction is false positives, and enumerating grammatical reversals has an
    # infinite tail of adjacent forms.
    polarity_catchall = re.compile(
        r"\b(?:never|not|no\s+longer|n['’]t\b|without|yet\s+to|fails?\s+to|failed\s+to|"
        r"incapable|impossible|uncompleted|incomplete|ineffective|ineffectual|cannot|lacks?|devoid|"
        r"inoperative|inoperable|null|"
        r"won['’]t|will\s+not|shall\s+not|pending|scheduled|unfinalized|"
        r"can['’]t|couldn['’]t|could\s+not|wouldn['’]t|would\s+not|"
        r"(?:isn|aren|wasn|weren|hasn|haven|hadn|doesn|don|didn)['’]t)\b", re.I)
    # Occurrence, completion and effectiveness of the withdrawal are a closed semantic
    # field: every reversal construction in it negates one of these few tokens. Requiring
    # the field token beside the polarity closes the grammatical-arrangement tail —
    # copula-less adjectival and comma-parenthetical spellings included — while legitimate
    # negations of anything else (`The withdrawal does not affect R4`) stay excusable.
    occurrence_field = re.compile(
        r"\b(?:occur\w*|happen\w*|takes?\s+(?:place|effect)|took\s+(?:place|effect)|"
        r"taking\s+(?:place|effect)|take\s+(?:place|effect)|go\s+through|went\s+through|"
        r"going\s+through|materializ\w*|(?:un|in)?complet\w*|(?:un)?finaliz\w*|in\s+(?:force|effect)|"
        r"(?:force|effectiv\w*|effect)\b|\bstand(?:s|ing|ood)?\b|\bvalid\b)", re.I)
    # Futurity and scheduling are self-sufficient contradictions of completion: a
    # withdrawal that will occur, is planned or is due has not occurred. Unlike the
    # polarity tier this needs no occurrence-field token, because scheduling vocabulary
    # applies to the withdrawal event itself.
    futurity = re.compile(
        r"\b(?:will|planned|scheduled|pending|due|set\s+to|going\s+to|about\s+to|"
        r"is\s+to|are\s+to|was\s+to|were\s+to|future|upcoming|yet\s+to)\b", re.I)
    for sentence in trailing_sentences:
        if unlabelled_nominal_qualification.search(sentence):
            return True
        if withdrawal_word.search(sentence) and futurity.search(sentence):
            return True
        # Direct nullity adjectives are likewise self-sufficient: a void or inoperative
        # withdrawal has not validly occurred, and no occurrence-field token is needed
        # because the adjective already predicates the withdrawal event itself.
        if (withdrawal_word.search(sentence)
                and re.search(r"\b(?:void|null|inoperative|inoperable)\b", sentence, re.I)):
            return True
        # `no effect`/`no force` couples a negation determiner to the effect/force field
        # in one phrase, so it invalidates without the bare determiner `no` — which is
        # far too noisy across legitimate prose — entering the polarity vocabulary.
        if (withdrawal_word.search(sentence)
                and re.search(r"\b(?:has|have|had|with|of)\s+no\s+(?:effect|force)\b"
                              r"|\bno\s+(?:effect|force)\b", sentence, re.I)):
            return True
        # `No such withdrawal occurred` negates the existence of the withdrawal event
        # itself; the determiner phrase is constrained enough to stand alone.
        if re.search(r"\bno\s+such\s+(?:withdrawal|retraction)\b", sentence, re.I):
            return True
        # A directly negated withdrawal verb (`it is not withdrawn`) denies the
        # withdrawal rather than merely qualifying it.
        contractions = (r"(?:isn|aren|wasn|weren|hasn|haven|hadn|don|doesn|didn|couldn|"
                        r"wouldn|shan|won)['’]t")
        if re.search(r"\b(?:is|are|was|were|has|have|had|do|does|did)\s+"
                     r"(?:not|never)\s+(?:yet\s+)?(?:withdrawn|retracted)\b"
                     r"|\bnever\s+(?:is|are|was|were)\s+(?:withdrawn|retracted)\b"
                     rf"|\b{contractions}\s+(?:yet\s+)?(?:withdrawn|retracted)\b",
                     sentence, re.I):
            return True
        # A bare negative ellipsis whose only content is a pronoun referent and a
        # negated auxiliary (`Actually it does not.`) can only deny the antecedent
        # withdrawal event; anything more specific would carry content words.
        # A leading discourse-adverbial clause (`In fact,`, `However,`) does not change
        # the bareness of the denial: the sentence still carries no content words beyond
        # the pronoun and the negated auxiliary. Any short comma-terminated leading
        # clause is stripped for both this ellipsis and the referent test below; the
        # end-anchored shape and the occurrence-field requirement respectively keep
        # contentful sentences out.
        discourse_stripped = re.sub(r"^\s*[^.!?;]{1,60}?,\s+(?=(?:it|this|that)\b)",
                                    "", sentence, flags=re.I)
        if re.match(r"^\s*(?:actually\s+)?(?:it|this|that)\s+"
                    r"(?:does|did|do|is|was|were|has|had|have|could|would|will|can|shall)"
                    r"\s+(?:not|never)\s*\.?\s*$", discourse_stripped, re.I):
            return True
        verb_follow = (r"(?:is|are|was|were|does|did|do|has|have|had|never|not|"
                       r"remains?|stands?|seems?|appears?|fails?|lacks?|cannot|"
                       r"can['’]t|couldn['’]t|isn['’]t|wasn['’]t)\b")
        pronoun = (r"\s*(?:(?:it|that|these|such)\b|(?:this|that)\b(?=\s+" + verb_follow + "))")
        referent = (withdrawal_word.search(sentence)
                    or re.match(pronoun, sentence, re.I)
                    or re.match(pronoun, discourse_stripped, re.I))
        if (referent and polarity_catchall.search(sentence)
                and occurrence_field.search(sentence)):
            return True
        if not (label_word.search(sentence) and withdrawal_word.search(sentence)):
            continue
        if direct_withdrawal_qualification.search(sentence):
            return True
        if matrix_prefix.search(sentence) and label_word.search(sentence) and withdrawal_word.search(sentence):
            return True
        if nominal_of_label.search(sentence) and nominal_negative.search(sentence):
            return True
        if (claim_word.search(sentence) and label_word.search(sentence)
                and withdrawal_word.search(sentence) and falsehood.search(sentence)):
            return True
    rescission = re.compile(
        rf"\b(?:withdrawal|retraction)\s+of\s+{escaped}\b[^.!?]*?"
        r"\b(?:is|are|was|were)?\s*(?:rescinded|reversed|cancelled|canceled|withdrawn|retracted)\b", re.I)
    label_first_rescission = re.compile(
        rf"\b{escaped}\s+(?:withdrawal|retraction)\b[^.!?]*?"
        r"\b(?:is|are|was|were)\s+(?:\w+\s+){0,2}?(?:rescinded|reversed|cancelled|canceled|withdrawn|retracted)\b", re.I)
    if rescission.search(trailing) or label_first_rescission.search(trailing):
        return True
    direct_verb_negation = re.compile(
        rf"\b(?:does|do|did|has|have|had)\b[^.!?]*?\bnot\b[^.!?]*?"
        rf"\b(?:withdraw|withdrawn|retract|retracted)\w*\b[^.!?]*?\b{escaped}\b", re.I)
    contracted_direct_negation = re.compile(
        rf"\b(?:doesn['’]t|don['’]t|didn['’]t|hasn['’]t|haven['’]t|hadn['’]t)\b"
        rf"[^.!?]*?\b(?:withdraw|withdrawn|retract|retracted)\w*\b[^.!?]*?\b{escaped}\b", re.I)
    contracted_label_negation = re.compile(
        rf"\b{escaped}\b[^.!?]*?\b(?:isn['’]t|aren['’]t|wasn['’]t|weren['’]t|hasn['’]t|haven['’]t|hadn['’]t)\b"
        r"[^.!?]*?\b(?:been\s+)?(?:withdrawn|retracted)\b", re.I)
    failure_to_withdraw = re.compile(
        rf"\b(?:fails?|failed|omits?|omitted|declines?|declined|refuses?|refused|"
        rf"neglects?|neglected|avoids?|avoided)\b"
        rf"[^.!?]*?(?:\bto\b[^.!?]*?)?\b(?:withdraw|retract)\w*\b[^.!?]*?\b{escaped}\b", re.I)
    never_withdraw = re.compile(
        rf"\bnever\b[^.!?]*?\b(?:withdraw|withdrawn|withdrew|retract|retracted)\w*\b"
        rf"[^.!?]*?\b{escaped}\b", re.I)
    negative_subject_withdrawal = re.compile(
        rf"\b(?:nobody|none|no\s+(?:one|correction|part|reading|sense|way))\b"
        rf"[^.!?]*?\b(?:withdraw|withdrawn|withdrew|retract|retracted)\w*\b"
        rf"[^.!?]*?\b{escaped}\b", re.I)
    negative_subject_label_first = re.compile(
        rf"\b(?:nobody|none|no\s+(?:one|correction|part|reading|sense|way))\b"
        rf"[^.!?]*?\b{escaped}\b[^.!?]*?"
        rf"\b(?:is|are|was|were)(?:\s+not)?\s+(?:withdrawn|retracted)\b", re.I)
    negative_inversion = re.compile(
        rf"\b(?:under\s+no\s+\w+|in\s+no\s+(?:sense|way)|no\s+sense\s+in\s+which|at\s+no\s+point|nowhere)\b"
        rf"[^.!?]*?\b(?:withdraw|withdrawn|withdrew|retract|retracted)\w*\b"
        rf"[^.!?]*?\b{escaped}\b", re.I)
    negative_inversion_label_first = re.compile(
        rf"\b(?:under\s+no\s+\w+|in\s+no\s+(?:sense|way)|no\s+sense\s+in\s+which|at\s+no\s+point|nowhere)\b"
        rf"[^.!?]*?\b{escaped}\b[^.!?]*?\b(?:withdrawn|retracted)\b", re.I)
    inverted_comma_denial = re.compile(
        rf"\b(?:withdrawn|retracted)\s*,\s*\b{escaped}\b[^.!?]*?"
        rf"\b(?:is|are|was|were|does|do|did)\s+not\b", re.I)
    modal_negative_withdrawal = re.compile(
        rf"\b{escaped}\b[^.!?]*?"
        rf"\b(?:can(?:not|['’]t)|could\s+not|will\s+not|shall\s+not|will\s+never|shall\s+never|won['’]t|"
        rf"must\s+not|may\s+not|might\s+not|should\s+not|would\s+not|"
        rf"(?:can|could|will|would|shall|should|may|might|must)\s+never)\b"
        rf"[^.!?]*?\b(?:be\s+)?(?:withdrawn|retracted)\b", re.I)
    unwithdrawn_or_nominal = re.compile(
        rf"\b{escaped}\b[^.!?]*?\b(?:is|are|was|were|remains?|continues?)\b"
        rf"[^.!?]*?\b(?:unwithdrawn|unretracted|"
        rf"(?:only\s+)?(?:nominally|technically)\s+(?:withdrawn|retracted)|"
        rf"only\s+formally\s+(?:withdrawn|retracted)|"
        rf"(?:withdrawn|retracted)\s+in\s+name\s+only)\b", re.I)
    incapable_of_withdrawal = re.compile(
        rf"\b{escaped}\b[^.!?]*?\b(?:is|are|was|were|remains?)\b"
        rf"[^.!?]*?\bincapable\s+of\s+being\s+(?:withdrawn|retracted)\b", re.I)
    bare_continued_validity = re.compile(
        rf"\b{escaped}\b\s+(?:holds?|stands?|applies|obtains|endures|persists|survives?)\b|\b{escaped}\b[^.!?]*?\bremains?\s+(?:the\s+case|true|correct|accurate|so)\b", re.I)
    continued_in_force = re.compile(
        rf"\b{escaped}\b[^.!?]*?\b(?:is|are|was|were|remains?|continues?)\s+"
        r"(?:\w+\s+){0,2}?in\s+(?:[\w-]+\s+){0,3}?(?:force|effect)\b", re.I)
    actor_modal_negative = re.compile(
        rf"\b(?:can(?:not|['’]t)|could\s+not|will\s+not|shall\s+not|will\s+never|won['’]t|must\s+not|"
        rf"may\s+not|might\s+not|should\s+not|would\s+not)\b"
        rf"[^.!?]*?\b(?:withdraw|retract)\w*\b[^.!?]*?\b{escaped}\b", re.I)
    actor_incapable = re.compile(
        rf"\bincapable\s+of\s+(?:being\s+)?(?:withdrawing|retracting|withdrawn|retracted)\b"
        rf"[^.!?]*?\b{escaped}\b", re.I)
    leaves_in_force = re.compile(
        rf"\bleaves?\b[^.!?]*?\b{escaped}\b[^.!?]*?"
        r"(?:\bin\s+(?:force|effect)\b|\b(?:standing|operative|valid|correct|accurate)\b)", re.I)
    claim_endures = re.compile(
        rf"\b{escaped}\s+(?:claim|statement|assertion|mechanism)\s+"
        r"(?:endures|persists|remains\s+operative)\b", re.I)
    yet_to_withdraw = re.compile(
        rf"\b{escaped}\b[^.!?]*?\b(?:has|is|remains?|still)\s+"
        rf"(?:yet\s+|still\s+)?to\s+be\s+(?:withdrawn|retracted)\b", re.I)
    pending_withdrawal = re.compile(
        rf"(?:\b{escaped}\b[^.!?]*?\bis\s+pending\s+(?:withdrawal|retraction)\b|"
        rf"\b{escaped}(?:['’]s)?\s+(?:withdrawal|retraction)\b[^.!?]*?\bpending\b|"
        rf"\b(?:withdrawal|retraction)\s+(?:of|for)\s+{escaped}\b[^.!?]*?\bpending\b)", re.I)
    future_or_scheduled_withdrawal = re.compile(
        rf"\b{escaped}\b[^.!?]*?(?:\b(?:is|are|was|were)\s+"
        rf"(?:(?:going|about)\s+to\s+be\s+(?:withdrawn|retracted)\b|"
        rf"(?:scheduled|due|set)\s+(?:to\s+be\s+(?:withdrawn|retracted)\b|"
        rf"for\s+(?:withdrawal|retraction)\b))|"
        rf"\b(?:will|shall)\s+(?:soon\s+)?be\s+(?:withdrawn|retracted)\b)", re.I)
    subject_to_future_withdrawal = re.compile(
        rf"\b{escaped}\b[^.!?]*?\b(?:remains?|is|are|was|were|continues?|stays?)\s+subject\s+to\s+"
        rf"(?:future\s+|pending\s+)?(?:withdrawal|retraction)\b", re.I)
    nominal_scheduled_withdrawal = re.compile(
        rf"(?:\b(?:withdrawal|retraction)\s+(?:of|for)\s+{escaped}\b|"
        rf"\b{escaped}(?:['’]s)?\s+(?:withdrawal|retraction)\b)[^.!?]*?"
        rf"\b(?:is|are|was|were|remains?)\s+(?:[\w-]+\s+){{0,4}}?(?:scheduled|pending|"
        rf"not\s+(?:yet\s+)?(?:effective|final|complete))\b", re.I)
    direct_negative_occurrence = re.compile(
        r"\b(?:(?:this|that|the)\s+)?(?:withdrawal|retraction)\b[^.!?]*?"
        r"(?:\b(?:did|does|do|has|have|had)\s+(?:never\s+|not\s+)(?:yet\s+)?(?:occur(?:red)?|happen(?:ed)?|"
        r"take(?:n)?\s+place|go(?:ne)?\s+through|materialize|complete[ds]?|finaliz(?:e|ed))\b|"
        r"\bfails?\s+to\s+(?:occur|happen|take\s+(?:effect|place))\b|"
        r"\bfailed\s+to\s+(?:occur|happen|take\s+(?:effect|place))\b|"
        r"\b(?:is|are|was|were|remains?)\s+not\s+in\s+(?:force|effect)\b|"
        r"\bnever\s+(?:did\s+)?(?:occur(?:red)?|happened|happen|took\s+place|went\s+through|materialized?)\b|"
        r"\bnever\s+(?:completed|finalized|effective)\b|"
        r"\b(?:was|were|is|are)\s+never\s+(?:completed|effective|finalized)\b|"
        r"\b(?:is|are|was|were|remains?)\s+not\s+(?:yet\s+)?(?:completed?|finaliz(?:e|ed)|effective)\b|\b(?:has|have|had)\s+(?:never\s+|not\s+)(?:yet\s+)?been\s+(?:completed?|finaliz(?:e|ed)|effective)\b|"
        r"\b(?:is|are|was|were|remains?|has|have|had)\s+(?:yet\s+to\s+(?:occur|happen|take\s+(?:effect|place)|be\s+(?:completed|effective))\b|"
        r"(?:still\s+)?(?:uncompleted|incomplete|ineffective))\b|"
        r"\b(?:is|are|was|were|remains?)\s+without\s+(?:force|effect)\b)", re.I)
    unlabelled_pending_or_ineffective = re.compile(
        r"\b(?:(?:this|that|the)\s+)?(?:withdrawal|retraction)\b[^.!?]*?"
        r"(?:\bpending\b|\b(?:has|have|had|did|does|do)\s+not\s+"
        r"(?:(?:take|taken)\s+(?:effect|force)|(?:become|be)\s+effective)\b|"
        r"\bnever\s+(?:took|take|became|become)\s+(?:effect|force)\b|"
        r"\bnot\s+yet\s+effective\b|\bremains?\s+ineffective\b|"
        r"\b(?:can(?:not|['’]t)|could\s+not|will\s+not|shall\s+not|won['’]t)\s+[^.!?]*?"
        r"(?:take\s+effect|occur|happen|be\s+effective|be\s+carried\s+out|succeed)\b|"
        r"\bincapable\s+(?:[\w-]+[\s,]+)*of\s+(?:[\w-]+[\s,]+)*(?:taking\s+effect|occurring|happening|completion)\b|"
        r"\b(?:is|are|was|were|remains?)\s+[^.!?]*?(?:impossible|without\s+effect)\b)", re.I)
    nominal_withdrawal_incapacity = re.compile(
        rf"\b(?:withdrawal|retraction)\s+(?:of|for)\s+{escaped}\b[^.!?]*?"
        rf"(?:\b(?:can(?:not|['’]t)|could\s+not|will\s+not|shall\s+not|won['’]t|"
        rf"(?:can|could|will|would|shall|should)\s+never)\s+[^.!?]*?"
        rf"(?:occur|happen|take\s+effect|be\s+effective|be\s+carried\s+out|succeed)\b|"
        rf"\b(?:is|are|was|were|remains?)\s+[^.!?]*?(?:impossible|ineffective|without\s+effect|"
        rf"incapable\s+(?:[\w-]+[\s,]+){0,6}of\s+(?:[\w-]+[\s,]+){0,12}(?:occurring|taking\s+effect|happening|completion))\b)", re.I)
    incapable_nominal_withdrawal = re.compile(
        rf"\b{escaped}\b[^.!?]*?\bincapable\s+of\s+"
        rf"(?:being\s+)?(?:withdrawn|retracted|withdrawal|retraction)\b", re.I)
    left_or_continued_standing = re.compile(
        rf"\b{escaped}\b[^.!?]*?\b(?:is|are|was|were|remains?|continues?|stays?)\s+"
        rf"(?:left\s+|still\s+)?standing\b", re.I)
    bare_still_standing = re.compile(
        rf"\b{escaped}\s+(?:still\s+)?standing\b", re.I)
    nominal_in_name_only = re.compile(
        rf"\b(?:withdrawal|retraction)\s+(?:of|for)\s+{escaped}\b[^.!?]*?"
        r"(?:\bin[-\s]name[-\s]only\b|\bnominal\b)", re.I)
    active_rescission = re.compile(
        rf"\b(?:rescinds?|reverses?|cancels?|cancels|undoes|unwithdraws?|unretracts?)\b"
        rf"[^.!?]{{0,80}}?\b{escaped}\b|"
        rf"\b{escaped}\b[^.!?]{{0,80}}?\b(?:rescinded|reversed|cancelled|canceled|undone)\b", re.I)
    that_clause_falsehood = re.compile(
        rf"\bthat\s+{escaped}\s+(?:is|are|was|were)\s+"
        rf"(?:withdrawn|retracted)\s+(?:is|are|was|were)\s+"
        r"(?:false|incorrect|wrong|untrue|inaccurate|invalid|not\s+(?:true|correct|accurate))\b", re.I)
    if (active_rescission.search(trailing)
            or that_clause_falsehood.search(trailing)
            or direct_verb_negation.search(trailing)
            or contracted_direct_negation.search(trailing)
            or contracted_label_negation.search(trailing)
            or failure_to_withdraw.search(trailing)
            or never_withdraw.search(trailing)
            or negative_subject_withdrawal.search(trailing)
            or negative_subject_label_first.search(trailing)
            or negative_inversion.search(trailing)
            or negative_inversion_label_first.search(trailing)
            or inverted_comma_denial.search(trailing)
            or modal_negative_withdrawal.search(trailing)
            or unwithdrawn_or_nominal.search(trailing)
            or incapable_of_withdrawal.search(trailing)
            or bare_continued_validity.search(trailing)
            or continued_in_force.search(trailing)
            or actor_modal_negative.search(trailing)
            or actor_incapable.search(trailing)
            or leaves_in_force.search(trailing)
            or claim_endures.search(trailing)
            or yet_to_withdraw.search(trailing)
            or pending_withdrawal.search(trailing)
            or future_or_scheduled_withdrawal.search(trailing)
            or incapable_nominal_withdrawal.search(trailing)
            or nominal_withdrawal_incapacity.search(trailing)
            or left_or_continued_standing.search(trailing)
            or bare_still_standing.search(trailing)
            or subject_to_future_withdrawal.search(trailing)
            or nominal_scheduled_withdrawal.search(trailing)
            or direct_negative_occurrence.search(trailing)
            or unlabelled_pending_or_ineffective.search(trailing)
            or nominal_in_name_only.search(trailing)):
        return True
    labelled_validity = re.compile(
        rf"\b{escaped}\b[^.!?]*?\b(?:is|are|was|were|remains?|continues?|stays?|still)\s+"
        r"(?:\w+\s+){0,3}?(?:to\s+)?(?:still\s+)?(?:valid|correct|accurate|true|supported|operative|applicable|applies|apply|holds?|stands?|endures|persists)\b", re.I)
    if labelled_validity.search(trailing):
        return True
    unlabelled_validity = re.compile(
        r"\b(?:it|this|that|the(?:\s+\w+){0,3}\s+(?:claim|statement|row|mechanism))\b[^.!?]*?"
        r"\b(?:is|are|was|were|remains?|continues?|stays?|still)\s+"
        r"(?:\w+\s+){0,3}?(?:to\s+)?(?:still\s+)?(?:valid|correct|accurate|true|supported|operative|applicable|applies|apply|holds?|stands?|endures|persists)\b", re.I)
    return (include_unlabelled_validity
            and unlabelled_validity.search(trailing) is not None)


def _shared_plural_parenthetical_label_list(
        window: str, strong_at: int, target_at: int, number: str) -> bool:
    """Whether a plural withdrawal sentence explicitly couples a parenthesized label list."""
    return _plural_parenthetical_label_list_state(window, strong_at, target_at, number) is True


def _structurally_coordinated_label_gap(gap: str) -> bool:
    """Whether a gap containing other retraction labels is only a coordination list.

    `R1, R2 and R3` or `: R1, R2 and` may couple one withdrawal verb to several exact labels; `or` is ambiguous and may not.
    Ordinary prose, a semicolon clause boundary, or another verb between labels may not.
    """
    if re.fullmatch(r"[\s,:\[\]()]+", gap) is not None:
        return True
    # Every other label in the gap must be separated from the target by an explicit comma
    # or conjunction. Bare whitespace or a second verb (`R4 are R5`) is not coordination.
    return re.fullmatch(
        r"[\s,:\[\]()]*(?:\bR\d+\b(?:\s*,\s*|\s+and\s+))*",
        gap, re.I) is not None


def _subject_coupling_gap(gap: str) -> bool:
    """A label-to-verb gap only when the label is actually the withdrawal subject."""
    return re.fullmatch(
        r"(?:(?:\s*,\s*|\s+and\s+)R\d+\b)*\s+(?:(?:is|are|was|were)\s+)?",
        gap, re.I) is not None


def _object_coupling_gap(gap: str) -> bool:
    """A verb-to-label gap only for a direct object/parenthetical or rigid label list."""
    return (re.fullmatch(r"[\s(:]+", gap) is not None
            or _structurally_coordinated_label_gap(gap))


def _withdrawal_lead_text(prefix: str) -> str:
    """The semantic lead after markup, not LaTeX/Markdown scaffolding."""
    lead = prefix.strip()
    while True:
        stripped = re.sub(
            r"^\\[A-Za-z]+\*?(?:\[[^\]]*\])?(?:\{[^{}]*\})?\s*",
            "", lead)
        if stripped == lead:
            break
        lead = stripped
    return lead.lstrip(" \t\r\n>*_#`\"'()[]{}.,;:")


_NEGATIVE_WITHDRAWAL_LEAD = re.compile(
    r"\b(?:no|none|nobody|nothing|no\s+one|never|not|without|under|neither|nor|hardly|barely|"
    r"scarcely|rarely|seldom)\b", re.I)


def _rigid_subject_withdrawal_prefix(prefix: str, number: str, strong_word: str) -> bool:
    """Whether subject-first labels form one rigid coordinated withdrawal subject.

    The label sequence may have institutional count prose before it, but malformed adjacency
    such as `R4 R5 are withdrawn` may not borrow the well-formed local tail for R5. Standing
    phrases are finite predicates (`R5 does not stand`), not passive auxiliaries.
    """
    if strong_word in ("does not stand", "do not stand", "did not survive"):
        label_subject = re.search(
            r"(R\d+(?:(?:\s*,\s*|\s+and\s+)R\d+)*)\s*$",
            prefix, re.I)
    else:
        label_subject = re.search(
            r"(R\d+(?:(?:\s*,\s*|\s+and\s+)R\d+)*)\s+(?:is|are|was|were)\s*$",
            prefix, re.I)
    if label_subject is None:
        return False
    labels = re.findall(r"\bR\d+\b", label_subject.group(1))
    if number not in labels or len(labels) != len(set(labels)):
        return False
    if strong_word == "does not stand" and len(labels) != 1:
        return False
    if strong_word == "do not stand" and len(labels) < 2:
        return False
    lead = _positive_withdrawal_lead(prefix[:label_subject.start()])
    if re.search(r"\bR\d+\b", lead):
        return False
    if _NEGATIVE_WITHDRAWAL_LEAD.search(lead):
        return False
    if not lead:
        return True
    return _counted_withdrawal_lead_valid(lead)


def _positive_withdrawal_lead(prefix: str) -> str:
    """The normalized semantic actor lead, with correction headings removed."""
    lead = _withdrawal_lead_text(prefix)
    lead = re.sub(r"\r?\n[ \t]*>[ \t]?", " ", lead)
    lead = re.sub(r"\s*>\s*", " ", lead)
    lead = re.sub(r"\s+", " ", lead).strip()
    lead = re.sub(
        r"^(?:correction|corrected)\s*,?\s*\d{4}-\d{2}-\d{2}[\W]*",
        "", lead, flags=re.I).strip()
    lead = re.sub(r"^correction\s*[:;]\s*", "", lead, flags=re.I).strip()
    return lead.rstrip(":").strip()


def _counted_withdrawal_lead_valid(lead: str, *, copula_is_auxiliary: bool = False) -> bool:
    """Whether a count lead is a closed correction subject, not attributed speech."""
    if copula_is_auxiliary:
        # The passive copula immediately before the participle belongs to the verb phrase,
        # not the actor inventory: strip at most one trailing copula so `two statements
        # are` is a count subject. This is only valid when the lead directly precedes the
        # participle; a copula inside rigid subject coupling belongs to that coupling and
        # stripping it would launder malformed leads such as `two things is R4 and R5`.
        lead = re.sub(r"\s+(?:is|are|was|were|am)$", "", lead).strip()
    counted = re.match(r"^(?:the\s+)?(?:two|both|three|four)\b", lead, re.I)
    if counted is None:
        return False
    if re.fullmatch(r"(?:the\s+)?both", lead, re.I):
        return True
    if re.fullmatch(r"(?:the\s+)?(?:two|three|four)", lead, re.I):
        # A bare cardinal count is not a closed noun phrase: `Two R4 and R5 are withdrawn`
        # is malformed rather than a completed withdrawal of either label.
        return False
    if not re.search(
            r"\b(?:things|statements|claims|retractions|corrections|rows|items|entries|paragraphs)\b",
            lead, re.I):
        return False
    allowed_tokens = {
        "two", "both", "three", "four", "several", "the", "a", "an", "of", "in",
        "things", "statements", "claims", "retractions", "corrections", "rows", "items",
        "entries", "paragraphs", "more", "below", "above", "earlier", "here", "this",
        "that", "these", "those", "correction", "document", "deposited", "version", "i",
        "said", "wrote",
    }
    tokens = re.findall(r"[a-z]+(?:\d+(?:\.\d+)*)?|\d+(?:\.\d+)*", lead, re.I)
    lowered = [token.lower() for token in tokens]
    for token in lowered:
        if (token not in allowed_tokens
                and re.fullmatch(r"v\d+(?:\.\d+)*", token) is None):
            return False
    content_nouns = {
        "things", "statements", "claims", "retractions", "corrections", "rows", "items",
        "entries", "paragraphs",
    }
    noun_positions = [index for index, token in enumerate(lowered) if token in content_nouns]
    if any(second - first == 1 for first, second in zip(noun_positions, noun_positions[1:])):
        return False
    if re.search(
            r"\b(?:things|statements|claims|retractions|corrections|rows|items|entries|paragraphs)"
            r"\s+(?:correction|document|version)\b", lead, re.I):
        # `Two statements correction:` inverts the head-noun order of a count noun phrase;
        # `two correction statements` remains the legitimate reading.
        return False
    speech = list(re.finditer(
        r"\b(?:say|says|said|report|reports|reported|claim|claimed|assert|asserts|asserted|"
        r"write|writes|wrote|state|states|stated|declare|declares|declared|mention|mentions|mentioned|"
        r"note|notes|noted|according)\b", lead, re.I))
    if speech:
        if len(speech) != 1 or speech[0].group(0).lower() not in ("said", "wrote"):
            return False
        verb = re.escape(speech[0].group(0).lower())
        if re.search(rf"\bi\s+{verb}(?:\s+(?:is|are|was|were))?$", lead, re.I) is None:
            return False
    return True


def _starts_with_quotation(prefix: str) -> bool:
    """Whether the withdrawal sentence itself begins as quoted/reported speech."""
    return re.match(r"^[\s>*_#`()\[\]{},.;:]*[\"'“‘«]", prefix) is not None


def _positive_active_withdrawal_prefix(prefix: str, strong_word: str) -> bool:
    """Whether a verb-first withdrawal has a closed positive correction voice.

    This is an allowlist of actor shapes, not a negative-word blacklist. Reported or
    attributed speech is outside the completed-withdrawal forms even when it embeds the
    words `correction` or `withdraw` near the start of the sentence.
    """
    if _starts_with_quotation(prefix):
        return False
    if strong_word in ("does not stand", "do not stand", "did not survive"):
        lead = _positive_withdrawal_lead(prefix)
        if (not lead or strong_word == "does not stand"
                or re.fullmatch(r"(?:this|the)\s+correction(?:\s+(?:hereby|explicitly|formally))?", lead, re.I)
                or re.fullmatch(r"(?:this|that|it|we|i)(?:\s+(?:hereby|explicitly|formally))?", lead, re.I)):
            return False
        return _counted_withdrawal_lead_valid(lead)
    lead = _positive_withdrawal_lead(prefix)
    if not lead:
        return strong_word in ("withdrawn", "retracted")
    if _NEGATIVE_WITHDRAWAL_LEAD.search(lead):
        return False
    passive = strong_word in ("withdrawn", "retracted")
    adverb = r"(?:\s+(?:hereby|explicitly|formally))?"
    simple_active = re.fullmatch(
        rf"(?:this|that|it|we|i){adverb}", lead, re.I)
    simple_passive = re.fullmatch(
        rf"(?:this\s+(?:is|was)|that\s+(?:is|was)|i\s+(?:am|was)){adverb}", lead, re.I)
    correction_actor = re.fullmatch(
        rf"(?:this|the)\s+correction{adverb}",
        lead, re.I)
    if passive:
        if simple_passive is not None:
            return True
    elif simple_active is not None or correction_actor is not None:
        return True
    return _counted_withdrawal_lead_valid(lead, copula_is_auxiliary=passive)


def _active_withdrawal_voice_agrees(lead_text: str, strong_word: str) -> bool:
    """Closed subject/verb number agreement for the positive forms the gate excuses."""
    lead = _positive_withdrawal_lead(lead_text).lower()
    plural_lead = re.match(r"^(?:the\s+)?(?:we|two|both|three|four|several)\b", lead, re.I) is not None
    singular_lead = re.match(
        r"^(?:this|that|it|i|correction|this\s+correction|the\s+correction)\b",
        lead, re.I) is not None
    if re.search(r"\b(?:is|was)\s*$", lead) and plural_lead:
        return False
    if re.search(r"\b(?:are|were)\s*$", lead) and singular_lead:
        return False
    first_person_i = re.match(r"^i\b", lead) is not None
    if (re.search(r"\b(?:is|are|was|were|am)\s*$", lead)
            and strong_word not in ("withdrawn", "retracted")):
        return False
    if strong_word in ("withdraw", "retract") and singular_lead and not first_person_i:
        return False
    if (strong_word in ("withdraws", "retracts")
            and (plural_lead or first_person_i)):
        return False
    return True


def _withdrawal_excuses(label: str, window: str,
                        invalidation_window: str | None = None,
                        window_offset: int = 0) -> bool:
    """Whether nearby prose explicitly withdraws this numbered retraction, not merely any one.

    Unnumbered negative wordings (for example `unsupported proof`) have no retraction number
    that can answer them. They therefore fail closed rather than being excused by nearby prose
    that merely repeats the first word of the label.
    """
    match = re.match(r"R\d+\b", label)
    if match is None:
        return False
    number = match.group(0)
    strong = (
        r"withdrawn|withdraws|withdraw|withdrew|retracted|retracts|retract"
        r"|does not stand|do not stand|did not survive"
    )
    # Require explicit coupling in one sentence/clause span. A bare correction label, a wrong
    # retraction's withdrawal, or withdrawal language in one sentence plus a bare label in the
    # next is not evidence that this numbered claim was withdrawn.
    before = rf"\b{re.escape(number)}\b(?:[\s\S]{{0,180}}?)\b(?:{strong})\b"
    after = rf"\b(?:{strong})\b(?:[\s\S]{{0,180}}?)\b{re.escape(number)}\b"
    strong_in_segment = re.compile(rf"\b(?:{strong})\b", re.I)

    def post_coupling_invalidates(local_start: int) -> bool:
        if _post_coupling_invalidates(window, local_start, number):
            return True
        if invalidation_window is None:
            return False
        global_start = min(len(invalidation_window), window_offset + local_start)
        return _post_coupling_invalidates(
            invalidation_window[global_start:], 0, number,
            include_unlabelled_validity=False)

    for pattern in (before, after):
        for coupled in re.finditer(pattern, window, re.I):
            segment = coupled.group(0)
            if re.search(r"[.!?](?:\s|$)", segment):
                continue
            strong_match = strong_in_segment.search(segment)
            if strong_match is None:
                continue
            number_match = re.search(rf"\b{re.escape(number)}\b", segment)
            if number_match is None:
                continue
            if number_match.start() < strong_match.start():
                coupling_gap = segment[number_match.end():strong_match.start()]
            else:
                coupling_gap = segment[strong_match.end():number_match.start()]
            if re.search(r"\bnot\b|\bnever\b|\bno\s+longer\b|n't|n’t",
                         coupling_gap, re.I):
                continue
            gap_labels = re.findall(r"\bR\d+\b", coupling_gap)
            other_gap_labels = [gap_label for gap_label in gap_labels if gap_label != number]
            strong_at = coupled.start() + strong_match.start()
            target_at = coupled.start() + number_match.start()
            plural_state = _plural_parenthetical_label_list_state(
                window, strong_at, target_at, number)
            shared_plural = plural_state is True
            subject_coupled = False
            if number_match.start() < strong_match.start():
                subject_coupled = _subject_coupling_gap(coupling_gap)
                if not subject_coupled:
                    continue
            elif not shared_plural and (
                    plural_state is False or not _object_coupling_gap(coupling_gap)):
                continue
            if (other_gap_labels
                    and not subject_coupled
                    and not _structurally_coordinated_label_gap(coupling_gap)
                    and not shared_plural):
                continue
            if number_match.start() > strong_match.start() and not shared_plural:
                target_end = target_at + len(number)
                tail = window[target_end:]
                sentence_end = re.search(r"[.!?](?:\s|$)", tail)
                trailing_clause = tail[:sentence_end.start()] if sentence_end else tail
                coordinated = re.match(
                    r"(?:\s*,\s*R\d+\b|\s+and\s+R\d+\b)+", trailing_clause, re.I)
                if coordinated is not None:
                    trailing_clause = trailing_clause[coordinated.end():]
                if re.search(r"[A-Za-z0-9]", trailing_clause):
                    continue
                if sentence_end is not None and post_coupling_invalidates(
                    target_end + sentence_end.end()):
                    continue
            if number_match.start() < strong_match.start():
                strong_end = strong_at + len(strong_match.group(0))
                trailing_after_strong = window[strong_end:]
                trailing_end = re.search(r"[.!?](?:\s|$)", trailing_after_strong)
                if trailing_end is not None:
                    trailing_after_strong = trailing_after_strong[:trailing_end.start()]
                trailing_words = trailing_after_strong.strip(" \t\r\n,;:")
                if trailing_words.lower() not in ("", "here", "in this correction", "in this document"):
                    continue
                if trailing_end is not None and post_coupling_invalidates(
                    strong_end + trailing_end.end()):
                    continue
            prefix = window[:strong_at]
            sentence_breaks = list(re.finditer(r"[.!?](?:\s|$)", prefix))
            if sentence_breaks:
                prefix = prefix[sentence_breaks[-1].end():]
            if re.search(r"\bnot\b|\bnever\b|\bno\s+longer\b|n't|n’t|"
                         r"\b(?:false|incorrect|wrong|untrue|inaccurate|invalid)\b", prefix, re.I):
                continue
            after_strong = window[strong_at:]
            strong_sentence_end = re.search(r"[.!?](?:\s|$)", after_strong)
            strong_terminator = ""
            if strong_sentence_end is not None:
                strong_terminator = after_strong[
                    strong_sentence_end.start():strong_sentence_end.start() + 1]
                after_strong = after_strong[:strong_sentence_end.start()]
            sentence_span = prefix + after_strong
            if strong_terminator == "?":
                continue
            if re.search(
                    r"^\s*(?:if|assuming|unless|whether|when|whenever|once|after|before|until|while)\b",
                    prefix, re.I):
                continue
            if re.search(r"\bor\b|\brather\s+than\b|\bonly\b|\bexcept\b|\beither\b|\bneither\b",
                         sentence_span, re.I):
                continue
            if re.search(
                    r"\b(?:hypothetically|conditionally|partially|partly|provisionally|"
                    r"tentatively|temporarily|perhaps|possibly|potentially|would|could|"
                    r"might|may|will|shall|should|can|must|apparently|reportedly|allegedly|"
                    r"ostensibly|supposedly|seemingly|somewhat|incompletely|effectively|"
                    r"virtually|practically|essentially|nearly|almost)\b|\bin\s+part\b|"
                    r"\bin\s+(?:a|some)\s+sense\b|\bin\s+(?:spirit|effect)\b|"
                    r"\bto\s+some\s+extent\b|\bas\s+it\s+were\b|"
                    r"\b(?:sort|kind)\s+of\b|\bit\s+is\s+said\s+that\b|\b(?:rumored|rumoured|purported)\b|"
                    r"\bfor\s+now\b|\bfor\s+the\s+time\s+being\b|\bat\s+this\s+time\b|"
                    r"\bpending\b|\bsubject\s+to\b|"
                    r"\bto\b[^.!?]*?\b(?:withdraw|retract)\b|"
                    r"\b(?:plan|plans|planned|intend|intends|intended|expect|expects|expected|"
                    r"propose|proposes|proposed|mean|means|meant|aim|aims|aimed|hope|hopes|hoped)"
                    r"\s+to\b|"
                    r"\b(?:going|about)\s+to\b|"
                    r"\b(?:is|are|was|were)\s+to\b|\b(?:scheduled|due|set)\s+to\b", sentence_span, re.I):
                continue
            sentence_labels = re.findall(r"\bR\d+\b", sentence_span)
            if len(sentence_labels) != len(set(sentence_labels)):
                continue
            if subject_coupled:
                auxiliary = re.search(r"\b(is|are|was|were)\b", coupling_gap, re.I)
                label_count = len(set(sentence_labels))
                if auxiliary is not None:
                    singular_auxiliary = auxiliary.group(1).lower() in ("is", "was")
                    if singular_auxiliary != (label_count == 1):
                        continue
                    if strong_match.group(0).lower() not in ("withdrawn", "retracted"):
                        continue
            counted = re.search(
                r"\b(two|both|three|four)\s+(?:\w+\s+){0,2}?"
                r"(?:statements|claims|retractions|corrections)\b", sentence_span, re.I)
            if counted is not None:
                expected_counts = {"two": 2, "both": 2, "three": 3, "four": 4}
                expected_count = expected_counts[counted.group(1).lower()]
                if len(sentence_labels) != expected_count:
                    continue
            bare_count = re.search(r"\b(two|both|three|four)\b", sentence_span, re.I)
            if bare_count is not None:
                expected_counts = {"two": 2, "both": 2, "three": 3, "four": 4}
                if len(sentence_labels) != expected_counts[bare_count.group(1).lower()]:
                    continue
            labels_before = re.findall(r"\bR\d+\b", prefix)
            if any(label != number for label in labels_before) and number not in labels_before:
                continue
            if subject_coupled and not _rigid_subject_withdrawal_prefix(
                    prefix, number, strong_match.group(0).lower()):
                continue
            strong_word = strong_match.group(0).lower()
            if (not subject_coupled
                    and strong_word in ("does not stand", "do not stand", "did not survive")
                    and not re.search(r"[:;(]", coupling_gap)):
                continue
            if (not subject_coupled
                    and not _positive_active_withdrawal_prefix(
                        prefix, strong_word)):
                continue
            if (not subject_coupled
                    and not _active_withdrawal_voice_agrees(
                        prefix, strong_match.group(0).lower())):
                continue
            return True
    return False


_UNICODE_HYPHEN_TRANSLATION = str.maketrans({
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-",
    "\u2014": "-", "\u2015": "-", "\u2212": "-", "\u2043": "-",
})


def _unify_scan_hyphens(text: str) -> str:
    """Dash-category characters that NFKC does not fold are one visible hyphen for scanning."""
    return text.translate(_UNICODE_HYPHEN_TRANSLATION)


def _retraction_scan_text(text: str, *, render_markup: bool = True) -> str:
    """Match text with invisible format characters removed and whitespace flattened.

    Zero-width spaces/joiners do not change the visible published claim, but byte-exact regex
    matching treats them as a different wording. They are stripped before scanning rather
    than allowed to split a retracted phrase. Render expansion applies only where a consumer
    actually renders markup; data/source/plain-text formats scan raw so pseudo-markup bytes
    can never erase literal retracted wording that is physically present.
    """
    rendered = (html.unescape(_render_invisible_markup_expanded(text))
                if render_markup else html.unescape(text))
    visible = "".join(
        ch for ch in unicodedata.normalize("NFKC", rendered)
        if not _scan_invisible_character(ch))
    return re.sub(r"\s+", " ", _unify_scan_hyphens(
        _strip_emphasis_underscores(_strip_markdown_backslash_escapes(visible))))


def as_published_hits(text: str, patterns: list[tuple[str, re.Pattern[str]]], *,
                      render_markup: bool = True) -> list[str]:
    """For a dated publication kept as published: a retracted wording anywhere in it must be
    answered by that retraction's number and withdrawal language in the correction it opens with."""
    flat = _retraction_scan_text(text, render_markup=render_markup)
    head = flat[:AS_PUBLISHED_HEAD]
    hits: list[str] = []
    for label, pattern in patterns:
        number = label.split()[0]
        if pattern.search(flat) and not _withdrawal_excuses(label, head, flat, 0):
            hits.append(f"{label}: carried as published and {number} is not explicitly "
                        "withdrawn in the correction at the top")
    return hits


def retracted_patterns(text: str) -> list[tuple[str, re.Pattern[str]]]:
    patterns: list[tuple[str, re.Pattern[str]]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("as-published"):
            continue
        label, _, expression = line.partition("|")
        if not expression.strip():
            raise ValueError(f"RETRACTED-PHRASES.txt: no expression on line {line!r}")
        patterns.append((label.strip(), re.compile(expression.strip(), re.I)))
    return patterns


def retracted_hits(text: str, patterns: list[tuple[str, re.Pattern[str]]], *,
                   render_markup: bool = True) -> list[str]:
    """Labels of retracted wordings stated in `text` with no withdrawal beside them.

    Whitespace is flattened first, because the published sentences wrap across lines. A match
    is let through only when withdrawal language and that match's exact retraction label are
    coupled near the hit in the same withdrawal sentence. Direct-reversal invalidation then
    scans the full following text rather than a fixed-radius slice, so a later reversal cannot
    become invisible merely by distance.
    """
    flat = _retraction_scan_text(text, render_markup=render_markup)
    hits: list[str] = []
    for label, pattern in patterns:
        for match in pattern.finditer(flat):
            around_start = max(0, match.start() - WITHDRAWAL_WINDOW)
            around = flat[around_start:match.end() + WITHDRAWAL_WINDOW]
            if not _withdrawal_excuses(label, around, flat, around_start):
                hits.append(f"{label}: \"{match.group(0)}\"")
    return hits


def _hyphen_joined_pdf_text(text: str) -> str:
    """PDF scan variant joining line-break hyphens with the hyphen kept.

    `pixel-\\nlevel` in extracted text is the visible word `pixel-level` broken at a line
    boundary, so one scan variant keeps the hyphen while discarding the break whitespace.
    """
    return re.sub(r"([-\u2010\u2011\u2012\u2013\u2014\u2015\u00ad\u2212\u2043])\s+", r"\1", text)


def _dehyphenated_pdf_text(text: str) -> str:
    """PDF scan variant joining words split at line, page or indentation boundaries."""
    joined: list[str] = []
    index = 0
    while index < len(text):
        character = text[index]
        if ((unicodedata.category(character) == "Pd" or character in "\u00ad\u2212\u2043")
                and index + 1 < len(text) and text[index + 1].isspace()):
            index += 1
            while index < len(text) and text[index].isspace():
                index += 1
            continue
        joined.append(character)
        index += 1
    return "".join(joined)


def _pdf_retraction_failures(
        rel: str, patterns: list[tuple[str, re.Pattern[str]]]) -> list[str]:
    """Fail-closed pdftotext scan of one tracked PDF."""
    pdf = ROOT / rel
    pdftotext = shutil.which("pdftotext")
    if pdftotext is None:
        return [f"{rel}: pdftotext is absent; refusing to treat the tracked PDF as clear "
                "without scanning its text"]
    out: subprocess.CompletedProcess[str] | None
    try:
        out = subprocess.run([pdftotext, str(pdf), "-"], capture_output=True, text=True,
                             timeout=30)
    except subprocess.TimeoutExpired:
        return [f"{rel}: pdftotext exceeded its 30-second scan bound; refusing to treat the "
                "PDF as clear"]
    except (OSError, UnicodeDecodeError) as exc:
        return [f"{rel}: pdftotext output cannot be inspected; refusing to treat the PDF as "
                f"clear ({exc})"]
    if out.returncode != 0:
        detail = (out.stderr or out.stdout or "no diagnostic").strip()[:240]
        return [f"{rel}: pdftotext failed; refusing to treat the tracked PDF as clear ({detail})"]
    if not out.stdout.strip():
        return [f"{rel}: pdftotext produced an empty text layer; refusing to treat an "
                "unscanned PDF as clear"]
    hits: list[str] = []
    for variant in {out.stdout, _dehyphenated_pdf_text(out.stdout),
                    _hyphen_joined_pdf_text(out.stdout)}:
        hits.extend(retracted_hits(variant, patterns, render_markup=False))
    return [f"{rel}: {hit}" for hit in sorted(set(hits))]


def gate_retracted_claims() -> list[str]:
    """No tracked file states a withdrawn claim as if it stood."""
    phrase_bytes, phrase_error = _tracked_regular_bytes("RETRACTED-PHRASES.txt")
    if phrase_error is not None or phrase_bytes is None:
        return [f"RETRACTED-PHRASES.txt: {phrase_error}"]
    try:
        phrases_text = phrase_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        return [f"RETRACTED-PHRASES.txt: tracked input is not UTF-8 ({exc}); refusing to "
                "treat the retraction gate as inspectable"]
    try:
        patterns = retracted_patterns(phrases_text)
    except (ValueError, re.error) as exc:
        return [f"RETRACTED-PHRASES.txt: tracked input cannot be parsed ({exc})"]
    if not patterns:
        return ["RETRACTED-PHRASES.txt lists no phrase; a gate over nothing cannot fail"]
    as_published = as_published_files(phrases_text)
    failures: list[str] = []
    for name in sorted(as_published):
        if not (ROOT / name).exists():
            failures.append(f"{name}: listed as-published and not in the tree")
    tracked, enumeration_failures = _tracked_files()
    failures.extend(f"retracted-claims: {failure}" for failure in enumeration_failures)
    if enumeration_failures:
        return failures
    if "RETRACTED-PHRASES.txt" not in tracked:
        failures.append("RETRACTED-PHRASES.txt: retraction control input is not tracked")
    contents: dict[str, bytes] = {}
    for name in sorted(tracked):
        data, error = _tracked_regular_bytes(name)
        if error is not None or data is None:
            if name not in RETRACTION_RECORD and not name.startswith("tests/"):
                failures.append(f"{name}: {error}")
            continue
        contents[name] = data
        if name in RETRACTION_RECORD or name.startswith("tests/"):
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            if not name.lower().endswith(BINARY_SUFFIXES):
                failures.append(f"{name}: tracked text-scan input is not UTF-8 ({exc}); refusing "
                                "to treat an unscanned file as clear")
            continue
        # PDF bytes are container syntax, not rendered prose. Scanning raw ASCII PDF syntax
        # can corrupt sentence boundaries; the extracted text layer below is the PDF scan.
        if not name.lower().endswith(".pdf"):
            scan = as_published_hits if name in as_published else retracted_hits
            render_markup = Path(name).suffix.lower() in {
                ".md", ".markdown", ".mdown", ".mkd", ".html", ".htm", ".xhtml"}
            failures += [f"{name}: {hit}" for hit in scan(
                text, patterns, render_markup=render_markup)]
    for name in sorted(name for name in tracked if name.lower().endswith(".pdf")):
        if name in contents:
            failures.extend(_pdf_retraction_failures(name, patterns))
    return list(dict.fromkeys(failures))

def _pdf_pilot_failures(rel: str) -> list[str]:
    """Fail-closed pdftotext pilot scan of one tracked PDF.

    The pilot gate cannot scan raw PDF container bytes as prose, but the visible text layer
    is published content: it is extracted with the same fail-closed discipline as the
    retraction gate rather than cleared unexamined.
    """
    pdf = ROOT / rel
    pdftotext = shutil.which("pdftotext")
    if pdftotext is None:
        return [f"{rel}: pdftotext is absent; refusing to treat the tracked PDF as clear "
                "without scanning its text"]
    try:
        out = subprocess.run([pdftotext, str(pdf), "-"], capture_output=True, text=True,
                             timeout=30)
    except subprocess.TimeoutExpired:
        return [f"{rel}: pdftotext exceeded its 30-second scan bound; refusing to treat the "
                "PDF as clear"]
    except (OSError, UnicodeDecodeError) as exc:
        return [f"{rel}: pdftotext output cannot be inspected; refusing to treat the PDF as "
                f"clear ({exc})"]
    if out.returncode != 0:
        detail = (out.stderr or out.stdout or "no diagnostic").strip()[:240]
        return [f"{rel}: pdftotext failed; refusing to treat the tracked PDF as clear ({detail})"]
    if not out.stdout.strip():
        return [f"{rel}: pdftotext produced an empty text layer; refusing to treat an "
                "unscanned PDF as clear"]
    hits: list[str] = []
    for variant in {out.stdout, _dehyphenated_pdf_text(out.stdout),
                    _hyphen_joined_pdf_text(out.stdout)}:
        scan_text, figure_text = _unicode_scan_text(variant, render_markup=False)
        hits.extend(f"figure {fig!r} in the extracted PDF text layer"
                    for fig in PILOT_FIGURES if fig in figure_text)
        hits.extend(f"figure {name!r} in the extracted PDF text layer"
                    for name, pattern in _PILOT_FIGURE_VARIANTS
                    if pattern.search(figure_text))
        hits.extend(f"field {field!r} in the extracted PDF text layer"
                    for field in PILOT_FIELDS
                    if re.search(rf"\b{re.escape(field)}\b", scan_text, re.I))
    return sorted(set(hits))


def gate_no_pilot_value_in_tracked_tree() -> list[str]:
    """No pilot value in any tracked file that the allowlist does not account for."""
    allowed, failures = pilot_allowlist()
    decisions = set(DECISION_HEADING.findall((ROOT / DECISIONS).read_text()))
    tracked, enumeration_failures = _tracked_files()
    failures.extend(f"pilot-values: {failure}" for failure in enumeration_failures)
    if enumeration_failures:
        return failures
    if PILOT_ALLOWLIST not in tracked:
        failures.append(f"pilot-values: {PILOT_ALLOWLIST}: control input is not tracked")
    for rel, (decision, expected_sha256) in sorted(allowed.items()):
        if decision not in decisions:
            failures.append(f"pilot-values: {rel} is allowed under {decision}, which is not "
                            f"an entry in {DECISIONS}")
        if rel not in tracked:
            failures.append(f"pilot-values: {PILOT_ALLOWLIST} lists {rel}, which is not "
                            "tracked; remove the line, an allowance outlives its file otherwise")
    for rel in tracked:
        data, error = _tracked_regular_bytes(rel)
        if error is not None or data is None:
            failures.append(f"pilot-values: {rel}: {error}")
            continue
        if rel in allowed:
            actual_sha256 = hashlib.sha256(data).hexdigest()
            if actual_sha256 != allowed[rel][1]:
                failures.append(f"pilot-values: {rel} differs from its allowlisted sha256; "
                                "an allowlisted file cannot accrete or replace pilot bytes silently")
        hits = pilot_hits(rel, data)
        if Path(rel).suffix.lower() == ".pdf":
            hits = hits + _pdf_pilot_failures(rel)
        if hits and rel not in allowed:
            failures.append(f"pilot-values: {rel}: {'; '.join(hits)}")
        if not hits and rel in allowed:
            failures.append(f"pilot-values: {rel} is on the allowlist and no longer trips the "
                            "gate; remove the line")
    return failures

def gate_external_figure_consistency() -> list[str]:
    """Flattened external figures are exact copies of their pinned source metadata."""
    try:
        import external_figure_consistency  # noqa: PLC0415
        path = ROOT / "results" / "external_figures.json"
        if not path.exists():
            return ["external-figures: results/external_figures.json is missing"]
        registry = json.loads(path.read_text())
        return [f"external-figures: {finding}"
                for finding in external_figure_consistency.consistency_findings(registry)]
    except Exception as error:  # a broken gate is a failure, never a pass
        return [f"external-figures: checker failed to run: {error}"]


def gate_readme_numbers() -> list[str]:
    """Every printed README number is pinned and the pin's source agrees."""
    try:
        import check_readme_numbers  # noqa: PLC0415
        return check_readme_numbers.check()
    except Exception as error:  # a broken gate is a failure, never a pass
        return [f"readme-numbers: checker failed to run: {error}"]


def gate_readme_status() -> list[str]:
    """The README status table is what the measurement card and decision log regenerate."""
    try:
        import readme_status  # noqa: PLC0415
        old = (ROOT / "README.md").read_text()
        new = readme_status.splice(old, readme_status.generate())
        return [] if new == old else ["readme-status: generated README status table is stale"]
    except Exception as error:
        return [f"readme-status: checker failed to run: {error}"]


def gate_decision_index() -> list[str]:
    """The generated decision index is current and complete."""
    try:
        import decision_index  # noqa: PLC0415
        path = ROOT / "docs" / "DECISIONS-INDEX.md"
        if not path.exists():
            return ["decision-index: docs/DECISIONS-INDEX.md is missing"]
        return [] if path.read_text() == decision_index.generate() else [
            "decision-index: docs/DECISIONS-INDEX.md is stale"]
    except Exception as error:
        return [f"decision-index: checker failed to run: {error}"]


def gate_stakes() -> list[str]:
    """The committed stakes artifact is exactly what its script regenerates."""
    try:
        import stakes  # noqa: PLC0415
        path = ROOT / "results" / "stakes.json"
        if not path.exists():
            return ["stakes: results/stakes.json is missing"]
        return [] if path.read_text() == stakes.render() else [
            "stakes: results/stakes.json is stale"]
    except Exception as error:
        return [f"stakes: checker failed to run: {error}"]


GATES = (
    ("spine", gate_spine),
    ("privacy", gate_privacy),
    ("placeholders", gate_no_placeholders),
    ("cited-paths", gate_cited_paths),
    ("prereg-frozen", gate_prereg_frozen),
    ("prereg-version", gate_prereg_version),
    ("docs-before-code", gate_docs_before_code),
    ("no-identifier-in-results", gate_no_identifier_in_results),
    ("no-pilot-value-in-tracked-tree", gate_no_pilot_value_in_tracked_tree),
    ("retracted-claims", gate_retracted_claims),
    ("external-figure-consistency", gate_external_figure_consistency),
    ("readme-numbers", gate_readme_numbers),
    ("readme-status", gate_readme_status),
    ("decision-index", gate_decision_index),
    ("stakes", gate_stakes),
)


def main() -> int:
    failed = 0
    for name, fn in GATES:
        failures = fn()
        if failures:
            failed += 1
            print(f"FAIL {name}")
            for f in failures:
                print(f"     {f}")
        else:
            print(f"ok   {name}")
    if failed:
        print(f"\n{failed} gate(s) failed.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
