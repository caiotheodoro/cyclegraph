import json
import subprocess
import sys
from pathlib import Path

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
