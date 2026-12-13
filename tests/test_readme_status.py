import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import readme_status  # noqa: E402


def test_status_table_is_current_and_covers_the_registered_twelve() -> None:
    subprocess.run([sys.executable, "scripts/readme_status.py", "--check"], cwd=ROOT, check=True)
    text = (ROOT / "README.md").read_text()
    table = text.split("<!-- status:start -->", 1)[1].split("<!-- status:end -->", 1)[0]
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())
    assert len(card["claims"]) == 12
    header = "| Claim | In plain words | State | Evidence | Decisions |"
    assert header in table
    assert header.split("|")[-2].strip() == "Decisions"
    for row in card["claims"]:
        assert f"| `{row['id']}` |" in table
        assert f"`{row['source']}`" in table
    assert "**Not tested**" in table
    assert "**Holds in the pilot**" in table
    assert "**Failed in the pilot**" in table


def test_status_prose_is_plain_and_points_operational_state_to_handoff() -> None:
    text = (ROOT / "README.md").read_text()
    prose = text.split("<!-- status:end -->", 1)[1].split("## Reproduce", 1)[0]
    assert "docs/HANDOFF.md" in prose
    assert "docs/DECISIONS-INDEX.md" in prose
    assert "only pass/fail verdicts are public" not in prose
    assert "Pilot-derived operational artifacts" in prose
    for jargon in ("Pre-registration v", "rubric v", "contracts v", "W2 landed", "W3's code",
                   "W9 published"):
        assert jargon not in prose


def test_every_card_claim_has_plain_words() -> None:
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())
    assert set(readme_status.PLAIN) == {row["id"] for row in card["claims"]}
    assert readme_status.plain_coverage_error(card) is None


def test_a_new_card_claim_without_plain_words_fails_closed() -> None:
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())
    card["claims"] = [*card["claims"], {"id": "H6"}]
    error = readme_status.plain_coverage_error(card)
    assert error is not None
    assert "missing=['H6']" in error


def test_plain_wording_registration_references_are_frozen_file_citations() -> None:
    for claim_id, (words, where) in readme_status.PLAIN.items():
        assert words.strip()
        assert where.startswith("docs/PRE-REGISTRATION.md:"), claim_id


def test_every_evidence_path_is_tracked_or_explicitly_declared_absent() -> None:
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())
    declared = set()
    for name in ("PLANNED-PATHS.txt", "GITIGNORED-PATHS.txt"):
        for line in (ROOT / name).read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                declared.add(line)
    for row in card["claims"]:
        source = str(row["source"])
        assert (ROOT / source).exists() or source in declared, source


def _coverage_block() -> str:
    text = (ROOT / "docs" / "COVERAGE.md").read_text()
    return text.split(readme_status.COVERAGE_START, 1)[1].split(
        readme_status.COVERAGE_END, 1)[0]


def test_coverage_status_block_is_exactly_generated_from_the_committed_card() -> None:
    path = ROOT / "docs" / "COVERAGE.md"
    text = path.read_text()
    assert readme_status.splice_coverage(text, readme_status.generate_coverage()) == text
    assert "regenerated from `MEASUREMENT_CARD.json`" in _coverage_block()
    assert "the registered output path, not a claim that the file exists" in _coverage_block()


def test_coverage_status_block_covers_all_twelve_card_claims_with_card_states() -> None:
    block = _coverage_block()
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text())
    assert len(card["claims"]) == 12
    assert "| Claim ID | Plain-language claim | State | Evidence path |" in block
    for row in card["claims"]:
        line = next(line for line in block.splitlines()
                    if line.startswith(f"| `{row['id']}` |"))
        assert f"**{readme_status.STATUS_TEXT[row['status']]}**" in line
        assert f"`{row['source']}`" in line


def test_a_mutated_coverage_status_fails_check(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    stale = (ROOT / "docs" / "COVERAGE.md").read_text().replace(
        "**Not tested**", "**Holds in the pilot**", 1)
    mutated = tmp_path / "COVERAGE.md"
    mutated.write_text(stale)
    monkeypatch.setattr(readme_status, "COVERAGE", mutated)
    assert readme_status.main(["--check"]) == 1


def test_coverage_splice_requires_explicit_markers() -> None:
    with pytest.raises(ValueError, match="coverage-status marker"):
        readme_status.splice_coverage("no generated block markers\n", "")


def test_blocked_h1a_wording_names_terminal_contamination_without_independence() -> None:
    text = (ROOT / "docs" / "BLOCKED.md").read_text()
    assert "The judge is a second, independent label source." not in text
    required = (
        "The judge is a second label source, but the existing probe/judge pair is terminally "
        "contaminated for independent-source reading: D038 records that the manipulation head "
        "was trained on stored judge responses. `docs/LABEL-SOURCE-ADMISSIBILITY.md` leaves "
        "open whether a future cleanly separated pair can satisfy independent-source agreement "
        "or whether H1a should instead use teacher-student substitution semantics; this "
        "paragraph does not decide that question. The probe's weakness is separate:"
    )
    assert required in text


def test_generated_coverage_edit_does_not_change_card_regeneration() -> None:
    proc = subprocess.run([sys.executable, "scripts/refresh_card.py", "--check"], cwd=ROOT,
                          capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
