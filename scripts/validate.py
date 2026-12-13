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
import io
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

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


def _git(*args: str) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=False
    )
    return proc.stdout


def _git_ok(*args: str) -> bool:
    proc = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=False)
    return proc.returncode == 0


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
    r"""(?:^[ \t]*(?:-[ \t]+)*|[{,][ \t]*)["']?(%s)["']?[ \t]*:(?=[ \t]|$)""" % _PILOT_NAME,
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
_PILOT_KNOWN_BINARY_SUFFIXES = frozenset({".pdf", ".woff", ".woff2"})
PILOT_ALLOWLIST = "PILOT-VALUE-ALLOWLIST.txt"
_ALLOW_LINE = re.compile(r"^(\S+)\s+(D\d{3})\s+\S.*$")


def pilot_allowlist() -> tuple[dict[str, str], list[str]]:
    """`path -> decision id`, and every malformed line. A line is `path  Dnnn  reason`."""
    allowed: dict[str, str] = {}
    failures: list[str] = []
    p = ROOT / PILOT_ALLOWLIST
    if not p.exists():
        return allowed, [f"pilot-values: {PILOT_ALLOWLIST} is missing"]
    for i, line in enumerate(p.read_text().splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = _ALLOW_LINE.match(line)
        if not m:
            failures.append(f"pilot-values: {PILOT_ALLOWLIST}:{i} is not `path  Dnnn  reason`")
            continue
        allowed[m.group(1)] = m.group(2)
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


def _yaml_pilot_fields(text: str) -> set[str]:
    """Pilot fields that are keys in a YAML file. A key with an inline value, a key with a
    block under it and a key with nothing after it (YAML's null) are all counted, as JSON's
    are. No YAML parser is imported: this file runs before any dependency is installed, and a
    pattern is enough for a key and a colon."""
    return {m.group(1) for m in _PILOT_YAML_KEY.finditer(text)}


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
    hits = [f"figure {fig!r}" for fig in PILOT_FIGURES if fig in text]
    hits += [f"figure {name!r}" for name, pattern in _PILOT_FIGURE_VARIANTS
             if pattern.search(text)]
    fields: set[str] = set()
    if suffix in _JSON_SUFFIXES:
        fields = {m.group(1) for m in _PILOT_JSON_KEY.finditer(text)}
    elif suffix in _DELIMITED_SUFFIXES:
        fields = _delimited_pilot_fields(text, _DELIMITED_SUFFIXES[suffix])
    elif suffix in _YAML_SUFFIXES:
        fields = _yaml_pilot_fields(text)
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


def _withdrawal_excuses(label: str, window: str) -> bool:
    """Whether nearby prose explicitly withdraws this numbered retraction, not merely any one.

    Unnumbered negative wordings (for example `unsupported proof`) have no retraction number
    that can answer them. They therefore fail closed rather than being excused by nearby prose
    that merely repeats the first word of the label.
    """
    match = re.match(r"R\d+\b", label)
    if match is None:
        return False
    number = match.group(0)
    return bool(
        WITHDRAWAL_LANGUAGE.search(window)
        and re.search(rf"\b{re.escape(number)}\b", window)
    )


def as_published_hits(text: str, patterns: list[tuple[str, re.Pattern[str]]]) -> list[str]:
    """For a dated publication kept as published: a retracted wording anywhere in it must be
    answered by that retraction's number and withdrawal language in the correction it opens with."""
    flat = re.sub(r"\s+", " ", text)
    head = flat[:AS_PUBLISHED_HEAD]
    hits: list[str] = []
    for label, pattern in patterns:
        number = label.split()[0]
        if pattern.search(flat) and not _withdrawal_excuses(label, head):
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


def retracted_hits(text: str, patterns: list[tuple[str, re.Pattern[str]]]) -> list[str]:
    """Labels of retracted wordings stated in `text` with no withdrawal beside them.

    Whitespace is flattened first, because the published sentences wrap across lines. A match
    is let through only when withdrawal language and that match's exact retraction label both
    sit within `WITHDRAWAL_WINDOW` characters of it, which is what lets an erratum quote the
    sentence it withdraws without excusing a bare label or the wrong label.
    """
    flat = re.sub(r"\s+", " ", text)
    hits: list[str] = []
    for label, pattern in patterns:
        for match in pattern.finditer(flat):
            around = flat[max(0, match.start() - WITHDRAWAL_WINDOW):
                          match.end() + WITHDRAWAL_WINDOW]
            if not _withdrawal_excuses(label, around):
                hits.append(f"{label}: \"{match.group(0)}\"")
    return hits


def gate_retracted_claims() -> list[str]:
    """No tracked file states a withdrawn claim as if it stood."""
    if not RETRACTED_PHRASES.exists():
        return ["RETRACTED-PHRASES.txt is missing; the gate has nothing to check against"]
    patterns = retracted_patterns(RETRACTED_PHRASES.read_text())
    if not patterns:
        return ["RETRACTED-PHRASES.txt lists no phrase; a gate over nothing cannot fail"]
    as_published = as_published_files(RETRACTED_PHRASES.read_text())
    failures: list[str] = []
    for name in sorted(as_published):
        if not (ROOT / name).exists():
            failures.append(f"{name}: listed as-published and not in the tree")
    for name in (f for f in _git("ls-files").splitlines() if f):
        if name in RETRACTION_RECORD or name.startswith("tests/"):
            continue
        if name.endswith(BINARY_SUFFIXES):
            continue
        try:
            text = (ROOT / name).read_text()
        except FileNotFoundError:
            continue
        except UnicodeDecodeError as exc:
            failures.append(f"{name}: tracked text-scan input is not UTF-8 ({exc}); refusing "
                            "to treat an unscanned file as clear")
            continue
        scan = as_published_hits if name in as_published else retracted_hits
        failures += [f"{name}: {hit}" for hit in scan(text, patterns)]
    pdf = ROOT / "paper" / "cyclegraph.pdf"
    if pdf.exists():
        pdftotext = shutil.which("pdftotext")
        if pdftotext is None:
            failures.append("paper/cyclegraph.pdf: pdftotext is absent; refusing to treat the "
                            "deposited PDF as clear without scanning its text")
        else:
            out: subprocess.CompletedProcess[str] | None
            try:
                out = subprocess.run([pdftotext, str(pdf), "-"], capture_output=True, text=True)
            except (OSError, UnicodeDecodeError) as exc:
                out = None
                failures.append(f"paper/cyclegraph.pdf: pdftotext output cannot be inspected; "
                                f"refusing to treat the PDF as clear ({exc})")
            if out is not None and out.returncode != 0:
                detail = (out.stderr or out.stdout or "no diagnostic").strip()[:240]
                failures.append(f"paper/cyclegraph.pdf: pdftotext failed; refusing to treat "
                                f"the deposited PDF as clear ({detail})")
            elif out is not None and not out.stdout.strip():
                failures.append("paper/cyclegraph.pdf: pdftotext produced an empty text layer; "
                                "refusing to treat an unscanned PDF as clear")
            elif out is not None:
                # Hyphenation at line ends splits words in the PDF's text layer.
                text = re.sub(r"-\n", "", out.stdout)
                failures += [f"paper/cyclegraph.pdf: {hit}"
                             for hit in retracted_hits(text, patterns)]
    return failures


def gate_no_pilot_value_in_tracked_tree() -> list[str]:
    """No pilot value in any tracked file that the allowlist does not account for."""
    allowed, failures = pilot_allowlist()
    decisions = set(DECISION_HEADING.findall((ROOT / DECISIONS).read_text()))
    tracked = [f for f in _git("ls-files").splitlines() if f]
    for rel, decision in sorted(allowed.items()):
        if decision not in decisions:
            failures.append(f"pilot-values: {rel} is allowed under {decision}, which is not "
                            f"an entry in {DECISIONS}")
        if rel not in tracked:
            failures.append(f"pilot-values: {PILOT_ALLOWLIST} lists {rel}, which is not "
                            "tracked; remove the line, an allowance outlives its file otherwise")
    for rel in tracked:
        p = ROOT / rel
        if not p.is_file():
            continue
        hits = pilot_hits(rel, p.read_bytes())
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
