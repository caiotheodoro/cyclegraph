"""Generate the README's claim-status table from `MEASUREMENT_CARD.json`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from artifact_io import atomic_write_text

from decision_index import entries as decision_entries

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
COVERAGE = ROOT / "docs" / "COVERAGE.md"
CARD = ROOT / "MEASUREMENT_CARD.json"
DECISIONS = ROOT / "docs" / "DECISIONS.md"
START = "<!-- status:start -->"
END = "<!-- status:end -->"
COVERAGE_START = "<!-- coverage-status:start -->"
COVERAGE_END = "<!-- coverage-status:end -->"

ORDER = ["H1", "H1a", "H1b", "H2", "H2a", "H2b", "H2c", "H3", "H4", "H5", "NC-dc", "NC-f"]

# Plain words for each registered claim; the second element is where the frozen
# registration states it. The table deliberately uses these words rather than copying the
# card's terser machine-readable statements.
PLAIN: dict[str, tuple[str, str]] = {
    "H1": ("Duty cycle belongs to the clip, not to the labelling tool",
           "docs/PRE-REGISTRATION.md:106"),
    "H1a": ("Independent label sources give the same duty cycle on the same clips",
            "docs/PRE-REGISTRATION.md:108"),
    "H1b": ("Low and high sampling rates give the same duty cycle",
            "docs/PRE-REGISTRATION.md:109"),
    "H2": ("Exertion frequency can be measured without first segmenting exertions",
           "docs/PRE-REGISTRATION.md:117"),
    "H2a": ("Spectral frequency and transition counting agree where both resolve",
            "docs/PRE-REGISTRATION.md:119"),
    "H2b": ("Enough clips have a clear dominant cycle",
            "docs/PRE-REGISTRATION.md:119"),
    "H2c": ("Hands are detected often enough and flow fails rarely enough",
            "docs/PRE-REGISTRATION.md:125"),
    "H3": ("The measured-draw median HAL falls within the comparison cohort's range",
           "docs/PRE-REGISTRATION.md:134"),
    "H4": ("More exposure variation sits between sites than between people within a site",
           "docs/PRE-REGISTRATION.md:145"),
    "H5": ("Clips are clustered enough that treating them as independent would understate spread",
           "docs/PRE-REGISTRATION.md:155"),
    "NC-dc": ("Duty cycle separates factory work from non-factory work",
              "docs/PRE-REGISTRATION.md:173"),
    "NC-f": ("The speed path separates factory work from kitchen work",
             "docs/PRE-REGISTRATION.md:175"),
}
STATUS_TEXT = {
    "UNTESTED": "Not tested",
    "UNTESTED_ARM_B": "Not tested under Arm B",
    "HOLDS": "Holds in the pilot",
    "FAILED": "Failed in the pilot",
}
DECISION_ORDER = {f"D{i:03d}": i for i in range(1, 1000)}


def _decision_map() -> dict[str, list[str]]:
    mapping: dict[str, set[str]] = {}
    for item in decision_entries(DECISIONS.read_text()):
        for claim in item["claims"]:
            # H1 and H2 are families; their subclaims get the family decisions too.
            targets = {claim}
            if claim in {"H1", "H2"}:
                targets.update(c for c in ORDER if c.startswith(claim) and c != claim)
            for target in targets:
                mapping.setdefault(target, set()).add(str(item["id"]))
    return {key: sorted(values, key=lambda d: DECISION_ORDER.get(d, 9999))
            for key, values in mapping.items()}


def plain_coverage_error(card: dict[str, Any]) -> str | None:
    """None exactly when every card claim has plain words and no extra claim is worded."""
    card_ids = {str(row["id"]) for row in card["claims"]}
    if set(PLAIN) == card_ids:
        return None
    missing = sorted(card_ids - set(PLAIN))
    extra = sorted(set(PLAIN) - card_ids)
    return f"plain-wording coverage mismatch: missing={missing} extra={extra}"


def _validated_claims() -> dict[str, Any]:
    """The card's registered twelve rows, with no status inference outside the card."""
    card = json.loads(CARD.read_text())
    coverage_error = plain_coverage_error(card)
    if coverage_error:
        raise ValueError(coverage_error)
    claims = {str(row["id"]): row for row in card["claims"]}
    if sorted(claims) != sorted(ORDER):
        raise ValueError("measurement card claim set is not the registered twelve-claim set")
    return claims


def generate() -> str:
    claims = _validated_claims()
    decisions = _decision_map()
    lines = [
        "The verdicts below are regenerated from `MEASUREMENT_CARD.json`; the card, not this",
        "table, is the machine-readable record. `Not tested` means no registered evidence has been",
        "taken yet. Pilot verdicts are not corpus measurements. The evidence column is the",
        "artifact named by the card; for an untested claim that is the registered output path,",
        "not a claim that the file exists. Private pilot artifacts stay absent from the tracked tree.",
        "",
        "| Claim | In plain words | State | Evidence | Decisions |",
        "|---|---|---|---|---|",
    ]
    for cid in ORDER:
        row = claims[cid]
        wording = PLAIN[cid][0].replace("|", "\\|")
        evidence = str(row["source"]).replace("|", "\\|")
        refs = ", ".join(decisions.get(cid, [])) or "—"
        status = str(row["status"])
        lines.append(f"| `{cid}` | {wording} | **{STATUS_TEXT[status]}** | "
                     f"`{evidence}` | {refs} |")
    return "\n".join(lines) + "\n"


def generate_coverage() -> str:
    """The registered-claim status table in `docs/COVERAGE.md`, card-derived only."""
    claims = _validated_claims()
    lines = [
        "The registered-claim table below is regenerated from `MEASUREMENT_CARD.json`; the card,",
        "not this table, is the machine-readable record. `Not tested` means no registered evidence",
        "has been taken yet. Pilot verdicts are not corpus measurements. For an untested claim the",
        "evidence column is the registered output path, not a claim that the file exists.",
        "",
        "| Claim ID | Plain-language claim | State | Evidence path |",
        "|---|---|---|---|",
    ]
    for cid in ORDER:
        row = claims[cid]
        wording = PLAIN[cid][0].replace("|", "\\|")
        evidence = str(row["source"]).replace("|", "\\|")
        status = str(row["status"])
        lines.append(f"| `{cid}` | {wording} | **{STATUS_TEXT[status]}** | `{evidence}` |")
    return "\n".join(lines) + "\n"


def splice_coverage(text: str, table: str) -> str:
    """Splice only inside explicit coverage markers; never infer a prose location."""
    if COVERAGE_START not in text or COVERAGE_END not in text:
        raise ValueError("docs/COVERAGE.md is missing an explicit coverage-status marker")
    before, rest = text.split(COVERAGE_START, 1)
    if COVERAGE_END not in rest:
        raise ValueError("docs/COVERAGE.md coverage-status end marker precedes the start marker")
    _, after = rest.split(COVERAGE_END, 1)
    return before + COVERAGE_START + "\n" + table + COVERAGE_END + after


def splice(text: str, table: str) -> str:
    if START in text and END in text:
        before, rest = text.split(START, 1)
        _, after = rest.split(END, 1)
    else:
        marker = "## Status\n\n"
        if marker not in text:
            raise ValueError("README.md has no ## Status section")
        before, after = text.split(marker, 1)
        before += marker
        after = "\n" + after
    return before + START + "\n" + table + END + after


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    old = README.read_text()
    new = splice(old, generate())
    coverage_old = COVERAGE.read_text()
    coverage_new = splice_coverage(coverage_old, generate_coverage())
    if args.check:
        stale = []
        if new != old:
            stale.append("stale or missing: README.md generated status table")
        if coverage_new != coverage_old:
            stale.append("stale or missing: docs/COVERAGE.md generated status table")
        if stale:
            for message in stale:
                print(message, file=sys.stderr)
            return 1
        print("readme-status: README.md and docs/COVERAGE.md are current")
        return 0
    atomic_write_text(README, new)
    atomic_write_text(COVERAGE, coverage_new)
    print(f"wrote status tables in {README} and {COVERAGE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
