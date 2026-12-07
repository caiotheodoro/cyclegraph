"""Tests for `src/cyclegraph/card/build.py`.

The card is the artifact a reader is most likely to take at face value, so these test the
three properties that protect it: it is generated, its verdict is a consequence, and a
pilot-gated claim never carries a value.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from cyclegraph.card.build import ClaimSource, build_card, known_gaps, read_claim

ROOT = Path(__file__).resolve().parent.parent
GENERATED = datetime(2026, 9, 5, tzinfo=UTC)

CLAIMS = (
    ClaimSource("H3", "the measured-draw median HAL is plausible", "results/h3_plausibility.json"),
    ClaimSource("H1", "duty cycle is a property of the clip", "results/pilot/h1.json"),
)


def _card(tmp_path: Path, **kw: object):  # type: ignore[no-untyped-def]
    return build_card(CLAIMS, results_root=tmp_path,
                      coverage_md=ROOT / "docs" / "COVERAGE.md",
                      corpus_rev="3e5f87c8", generated=GENERATED, **kw)  # type: ignore[arg-type]


def test_the_gaps_come_from_the_coverage_table_not_from_this_file() -> None:
    """A gap list written as a literal would drift from the document it claims to summarise,
    which is the transcription problem one level up."""
    gaps = known_gaps(ROOT / "docs" / "COVERAGE.md")
    assert "Normalized Peak Force (0–10)" in gaps
    assert len(gaps) >= 4


def test_a_coverage_table_with_no_gaps_raises_rather_than_reading_as_complete(
    tmp_path: Path,
) -> None:
    """An empty gap list would render as a project with nothing missing, which is the one
    thing this card must never say by accident."""
    empty = tmp_path / "COVERAGE.md"
    empty.write_text("# Coverage\n\n| Input | Status | Why |\n|---|---|---|\n")
    with pytest.raises(ValueError, match="nothing missing"):
        known_gaps(empty)


def test_a_missing_result_file_is_untested_and_not_an_error(tmp_path: Path) -> None:
    """Most of this card is untested for most of the project's life, and that is its normal
    state rather than a failure."""
    claim = read_claim(CLAIMS[0], tmp_path)
    assert claim.status == "UNTESTED" and claim.interval is None


def test_the_verdict_is_a_consequence_of_the_gaps_not_a_setting(tmp_path: Path) -> None:
    """Even with every claim holding, an open coverage gap keeps the verdict NOT_VERIFIED."""
    (tmp_path / "pilot").mkdir()
    (tmp_path / "h3_plausibility.json").write_text(json.dumps({"status": "HOLDS"}))
    (tmp_path / "pilot" / "h1.json").write_text(json.dumps({"status": "HOLDS"}))
    card = _card(tmp_path)
    assert all(c.status == "HOLDS" for c in card.claims)
    assert card.known_gaps
    assert card.verdict == "NOT_VERIFIED"


def test_a_pilot_gated_claim_never_carries_an_interval(tmp_path: Path) -> None:
    """D018: the pilot factory is nameable, so an H1 figure is a per-factory number. The
    reader gets the verdict and not the value, even when the file offers one."""
    (tmp_path / "pilot").mkdir()
    (tmp_path / "pilot" / "h1.json").write_text(
        json.dumps({"status": "HOLDS", "interval": [0.03, 0.04]}))
    (tmp_path / "h3_plausibility.json").write_text(
        json.dumps({"status": "HOLDS", "interval": [3.9, 4.4]}))
    card = _card(tmp_path)
    pilot = next(c for c in card.claims if c.id == "H1")
    corpus = next(c for c in card.claims if c.id == "H3")
    assert pilot.pilot_gate and pilot.interval is None
    assert not corpus.pilot_gate and corpus.interval == [3.9, 4.4]


def test_an_unknown_status_in_a_result_file_raises(tmp_path: Path) -> None:
    (tmp_path / "h3_plausibility.json").write_text(json.dumps({"status": "PASSED"}))
    with pytest.raises(ValueError, match="unknown claim status"):
        read_claim(CLAIMS[0], tmp_path)


def test_the_card_carries_no_identifier(tmp_path: Path) -> None:
    card = _card(tmp_path)
    dumped = card.model_dump_json()
    assert "factory_0" not in dumped and "worker_0" not in dumped


def test_the_committed_card_is_not_verified_and_says_why() -> None:
    """The repository's own card. Its verdict is NOT_VERIFIED by construction, and the wave
    that produces it exits nonzero on purpose."""
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())
    assert card["verdict"] == "NOT_VERIFIED"
    assert card["known_gaps"]
    assert all(c["interval"] is None for c in card["claims"] if c["pilot_gate"])


# --- the pilot verdict ledger (`docs/DECISIONS.md` D085) -----------------------------------

PILOT_CLAIM = CLAIMS[1]  # H1, pilot-gated


def _ledger(tmp_path: Path, verdicts: dict[str, object]) -> None:
    (tmp_path / "pilot_verdicts.json").write_text(json.dumps({"verdicts": verdicts}))


def test_a_withheld_pilot_file_falls_back_to_the_ledgers_pass_or_fail(tmp_path: Path) -> None:
    """On any clone but the author's the pilot files are absent. Without the ledger the
    published verdicts regenerate as UNTESTED and the card cannot be rebuilt."""
    assert read_claim(PILOT_CLAIM, tmp_path).status == "UNTESTED"
    _ledger(tmp_path, {"H1": {"status": "FAILED"}})
    claim = read_claim(PILOT_CLAIM, tmp_path)
    assert claim.status == "FAILED" and claim.interval is None and claim.pilot_gate


def test_the_ledger_and_a_present_pilot_file_must_agree(tmp_path: Path) -> None:
    """The disagreement is the only tamper evidence the ledger has, so it is an error and not
    a tie to break."""
    (tmp_path / "pilot").mkdir()
    (tmp_path / "pilot" / "h1.json").write_text(json.dumps({"status": "HOLDS"}))
    _ledger(tmp_path, {"H1": {"status": "HOLDS"}})
    assert read_claim(PILOT_CLAIM, tmp_path).status == "HOLDS"
    _ledger(tmp_path, {"H1": {"status": "FAILED"}})
    with pytest.raises(ValueError, match="which of the two was edited"):
        read_claim(PILOT_CLAIM, tmp_path)


def test_the_ledger_cannot_decide_a_claim_that_is_not_pilot_gated(tmp_path: Path) -> None:
    """Otherwise it is a way to type a corpus verdict in by hand."""
    _ledger(tmp_path, {"H3": {"status": "HOLDS"}})
    with pytest.raises(ValueError, match="not a pilot-gated claim"):
        read_claim(PILOT_CLAIM, tmp_path)
    (tmp_path / "pilot_verdicts.json").unlink()
    assert read_claim(CLAIMS[0], tmp_path).status == "UNTESTED"


@pytest.mark.parametrize("entry", [
    {"status": "HOLDS", "value": 0.03},
    {"status": "HOLDS", "interval": [0.03, 0.04]},
    {"status": "UNTESTED"},
    {"status": "PASSED"},
    "HOLDS",
])
def test_a_ledger_entry_is_a_status_and_nothing_else(tmp_path: Path, entry: object) -> None:
    """D018: pass or fail only. Any other key is a place a pilot value could ride along."""
    _ledger(tmp_path, {"H1": entry})
    with pytest.raises(ValueError):
        read_claim(PILOT_CLAIM, tmp_path)


def test_the_committed_ledger_holds_statuses_only() -> None:
    doc = json.loads((ROOT / "results" / "pilot_verdicts.json").read_text())
    assert doc["verdicts"]
    for claim_id, entry in doc["verdicts"].items():
        assert claim_id.startswith("H")
        assert set(entry) == {"status"} and entry["status"] in ("HOLDS", "FAILED")


def test_the_committed_card_regenerates_from_the_tracked_tree() -> None:
    """`scripts/refresh_card.py --check`: the published card is what a clean clone rebuilds,
    timestamp aside. Before the ledger, five pilot verdicts came back UNTESTED."""
    import subprocess
    import sys

    proc = subprocess.run([sys.executable, "scripts/refresh_card.py", "--check"], cwd=ROOT,
                          capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr


def test_the_card_check_can_fail(tmp_path: Path) -> None:
    """A check nobody has seen fail is not evidence."""
    import subprocess
    import sys

    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())
    flipped = next(c for c in card["claims"] if c["status"] == "FAILED")
    flipped["status"] = "HOLDS"
    forged = tmp_path / "card.json"
    forged.write_text(json.dumps(card))
    proc = subprocess.run([sys.executable, "scripts/refresh_card.py", "--check",
                           "--out", str(forged)], cwd=ROOT, capture_output=True, text=True,
                          check=False)
    assert proc.returncode == 1
    assert flipped["id"] in proc.stderr


# The five pilot statuses as `MEASUREMENT_CARD.json` carried them at 7eccde8, when D085 copied
# them into the ledger. Pinned by D087.
PILOT_STATUSES_AT_D085 = {
    "H1b": "HOLDS", "H2": "FAILED", "H2a": "FAILED", "H2b": "HOLDS", "H2c": "HOLDS"}


def test_the_ledger_and_the_card_still_say_what_they_said_when_the_ledger_was_copied() -> None:
    """`refresh_card.py --check` proves the card and the ledger agree, so flipping one status
    in both passed everything. This makes that edit loud. It is not evidence the statuses are
    right: only the withheld pilot files are, and a real re-derivation that changes one should
    change this dict in the same commit, under a decision entry."""
    ledger = json.loads((ROOT / "results" / "pilot_verdicts.json").read_text())
    assert {k: v["status"] for k, v in ledger["verdicts"].items()} == PILOT_STATUSES_AT_D085
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())
    by_id = {c["id"]: c["status"] for c in card["claims"]}
    assert {k: by_id[k] for k in PILOT_STATUSES_AT_D085} == PILOT_STATUSES_AT_D085


def test_designfix_machinery_does_not_upgrade_the_registered_h4_h5_card_claims() -> None:
    """H4M/H5M are post hoc model-based validation machinery. Their existence cannot turn the
    registered measured-draw H4/H5 claims into tested or verified claims."""
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())
    by_id = {c["id"]: c for c in card["claims"]}
    assert by_id["H4"]["status"] == "UNTESTED"
    assert by_id["H5"]["status"] == "UNTESTED"
    assert card["verdict"] == "NOT_VERIFIED"
