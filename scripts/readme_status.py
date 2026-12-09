"""Generate the README's claim-status table from `MEASUREMENT_CARD.json`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from artifact_io import atomic_write_text

from decision_index import entries as decision_entries

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
CARD = ROOT / "MEASUREMENT_CARD.json"
DECISIONS = ROOT / "docs" / "DECISIONS.md"
START = "<!-- status:start -->"
END = "<!-- status:end -->"

ORDER = ["H1", "H1a", "H1b", "H2", "H2a", "H2b", "H2c", "H3", "H4", "H5", "NC-dc", "NC-f"]
STATUS_TEXT = {
    "UNTESTED": "not tested yet",
    "HOLDS": "holds in the pilot",
    "FAILED": "fails in the pilot",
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


def generate() -> str:
    card = json.loads(CARD.read_text())
    claims = {row["id"]: row for row in card["claims"]}
    if sorted(claims) != sorted(ORDER):
        raise ValueError("measurement card claim set is not the registered twelve-claim set")
    decisions = _decision_map()
    lines = [
        "The verdicts below are regenerated from `MEASUREMENT_CARD.json`; the card, not this",
        "table, is the machine-readable record. `UNTESTED` means no registered evidence has been",
        "taken yet. Pilot verdicts are not corpus measurements.",
        "",
        "| Claim | Status | Plain wording | Decision entries |",
        "|---|---|---|---|",
    ]
    for cid in ORDER:
        row = claims[cid]
        statement = str(row["statement"]).replace("|", "\\|")
        refs = ", ".join(decisions.get(cid, [])) or "—"
        status = str(row["status"])
        lines.append(f"| `{cid}` | **{status}** | {statement} — {STATUS_TEXT[status]}. | {refs} |")
    return "\n".join(lines) + "\n"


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
    if args.check:
        if new != old:
            print("stale or missing: README.md generated status table", file=sys.stderr)
            return 1
        print("readme-status: README.md is current")
        return 0
    atomic_write_text(README, new)
    print(f"wrote status table in {README}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
