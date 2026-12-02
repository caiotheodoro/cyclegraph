"""Assemble `MeasurementCard` from what is on disk. `docs/METHOD.md` E9.

Three rules, all of which exist because a card is the one artifact a reader is likely to take
at face value:

**Generated, never written.** Every claim cites a path under `results/` and this module reads
it; there is no parameter through which a value can be supplied by hand.

**The verdict is a consequence, not a setting.** `VERIFIED` requires that no claim is untested
*and* that `docs/COVERAGE.md` lists no open gap. In v1 the second is false by construction --
the force axis is unobservable -- so the verdict is `NOT_VERIFIED` and `make card` exits
nonzero. **That nonzero exit is the wave succeeding**, and anyone who "fixes" it has broken
the only mechanism preventing the card from claiming more than the project has.

**Pilot-gated claims publish pass or fail and never a value.** The pilot factory is nameable,
so an H1 mean absolute difference or an H2 agreement figure is a per-factory number (D018).
The schema enforces it; this module does not try to work around it.

The known gaps are parsed out of `docs/COVERAGE.md` rather than restated here, so a gap that
closes in the coverage table closes on the card, and one that opens there opens here.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final

from cyclegraph.models import PILOT_GATED_CLAIMS, ClaimStatus, MeasurementCard, MeasurementClaim

_GAP_ROW = re.compile(r"^\|\s*\*\*(?P<name>[^|*]+?)\*\*\s*\|\s*\*\*(?P<status>[^|]*?)\*\*\s*\|")
_UNOBSERVABLE: Final[str] = "Unobservable"


def known_gaps(coverage_md: Path) -> list[str]:
    """Every input `docs/COVERAGE.md` marks unobservable, in the coverage table's own words.

    Parsed rather than restated: a gap that closes in the table closes on the card, and one
    that opens there opens here. A card whose gap list was a literal in this file would drift
    from the document it claims to summarise, which is the transcription problem one level up.
    """
    gaps: list[str] = []
    for line in coverage_md.read_text().splitlines():
        match = _GAP_ROW.match(line)
        if match and _UNOBSERVABLE in match.group("status"):
            gaps.append(match.group("name").strip())
    if not gaps:
        raise ValueError(
            "no unobservable input found in the coverage table; either the table changed "
            "shape or the parse is wrong, and a card with an empty gap list would read as a "
            "project with nothing missing"
        )
    return gaps


PILOT_VERDICT_LEDGER: Final[str] = "pilot_verdicts.json"
_LEDGER_STATUSES: Final[frozenset[str]] = frozenset({"HOLDS", "FAILED"})


def pilot_verdict_ledger(results_root: Path) -> dict[str, ClaimStatus]:
    """The tracked pass/fail ledger for pilot-gated claims (`docs/DECISIONS.md` D085).

    The pilot's result files are gitignored because the pilot factory is nameable (D018), so
    on any clone but the author's every pilot verdict used to regenerate as `UNTESTED` and the
    published card could not be rebuilt. D018 lets a pilot gate publish pass or fail and
    nothing else, so the ledger holds exactly that: a claim id and `HOLDS` or `FAILED`.

    It refuses anything else. An id that is not pilot-gated has a publishable result file and
    must be read from it; a status of `UNTESTED` needs no ledger; and any further key on an
    entry is a place a value could ride along.
    """
    path = results_root / PILOT_VERDICT_LEDGER
    if not path.exists():
        return {}
    verdicts = json.loads(path.read_text()).get("verdicts")
    if not isinstance(verdicts, dict):
        raise ValueError(f"{PILOT_VERDICT_LEDGER} must carry a `verdicts` object")
    out: dict[str, ClaimStatus] = {}
    for claim_id, entry in verdicts.items():
        if claim_id not in PILOT_GATED_CLAIMS:
            raise ValueError(
                f"{PILOT_VERDICT_LEDGER} names {claim_id!r}, which is not a pilot-gated claim; "
                "its verdict is read from its own result file and from nowhere else")
        if not isinstance(entry, dict) or set(entry) != {"status"}:
            raise ValueError(
                f"{PILOT_VERDICT_LEDGER} entry {claim_id!r} must be exactly {{'status': ...}}; "
                "a pilot gate publishes pass or fail only, never a value (D018)")
        if entry["status"] not in _LEDGER_STATUSES:
            raise ValueError(
                f"{PILOT_VERDICT_LEDGER} entry {claim_id!r} has status {entry['status']!r}; "
                "the ledger records HOLDS or FAILED and nothing else")
        out[claim_id] = entry["status"]
    return out


@dataclass(frozen=True, slots=True)
class ClaimSource:
    """A claim and the file that decides it. The value is never passed in."""

    id: str
    statement: str
    source: str


def read_claim(claim: ClaimSource, results_root: Path) -> MeasurementClaim:
    """Read one claim's verdict from its own result file.

    A missing file is `UNTESTED`, which is the truth: nothing has produced that number. It is
    not an error, because most of this card is untested for most of the project's life.

    One exception, and only for pilot-gated claims: when the withheld file is absent, the
    tracked pass/fail ledger answers (`pilot_verdict_ledger`). When the file is present it
    decides, and a ledger that disagrees with it is an error rather than a tie to break,
    because that disagreement is the only tamper evidence the ledger has.
    """
    pilot_gated = claim.id in PILOT_GATED_CLAIMS
    path = results_root / Path(claim.source).relative_to("results")
    status: ClaimStatus = "UNTESTED"
    interval: list[float] | None = None
    if path.exists():
        payload = json.loads(path.read_text())
        raw = str(payload.get("status", "UNTESTED"))
        if raw not in ("UNTESTED", "HOLDS", "FAILED", "UNTESTED_ARM_B"):
            raise ValueError(f"{claim.source} carries an unknown claim status {raw!r}")
        status = raw  # type: ignore[assignment]
        if not pilot_gated and isinstance(payload.get("interval"), list):
            interval = [float(v) for v in payload["interval"]]
    if pilot_gated:
        ledger = pilot_verdict_ledger(results_root).get(claim.id)
        if ledger is not None:
            if path.exists() and ledger != status:
                raise ValueError(
                    f"{claim.source} says {status} and {PILOT_VERDICT_LEDGER} says {ledger} "
                    f"for {claim.id}; regenerate the ledger under a decision entry or find "
                    "out which of the two was edited")
            status = ledger
    return MeasurementClaim(
        id=claim.id, statement=claim.statement, status=status,
        source=claim.source, interval=interval, pilot_gate=pilot_gated,
    )


def build_card(
    claims: Sequence[ClaimSource], *, results_root: Path, coverage_md: Path,
    corpus_rev: str, generated: datetime, arm: str | None = None,
) -> MeasurementCard:
    """The card. The verdict follows from the claims and the gaps; it is not an argument."""
    read = [read_claim(c, results_root) for c in claims]
    gaps = known_gaps(coverage_md)
    untested = [c.id for c in read if c.status in ("UNTESTED", "UNTESTED_ARM_B")]
    return MeasurementCard(
        verdict="VERIFIED" if not untested and not gaps else "NOT_VERIFIED",
        generated=generated,
        corpus_rev=corpus_rev,
        arm=arm,  # type: ignore[arg-type]
        claims=read,
        known_gaps=gaps,
    )
