import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_decision_index_is_current_complete_and_links_decisions() -> None:
    subprocess.run([sys.executable, "scripts/decision_index.py", "--check"], cwd=ROOT, check=True)
    decisions = (ROOT / "docs" / "DECISIONS.md").read_text()
    index = (ROOT / "docs" / "DECISIONS-INDEX.md").read_text()
    ids = re.findall(r"^## (D\d+)", decisions, re.M)
    rows = re.findall(r"^\| \[(D\d+)\]", index, re.M)
    assert rows == ids
    assert len(rows) == len(set(rows))
    assert "](DECISIONS.md#d001--documentation-before-code)" in index
    assert "docs/DECISIONS.md" not in index.splitlines()[8]


def test_decision_index_check_rejects_drift(tmp_path: Path) -> None:
    original = (ROOT / "docs" / "DECISIONS-INDEX.md").read_text()
    try:
        (ROOT / "docs" / "DECISIONS-INDEX.md").write_text(original + "drift\n")
        proc = subprocess.run([sys.executable, "scripts/decision_index.py", "--check"],
                              cwd=ROOT, capture_output=True, text=True)
        assert proc.returncode == 1
        assert "stale or missing" in proc.stderr
    finally:
        (ROOT / "docs" / "DECISIONS-INDEX.md").write_text(original)


def test_comparator_cmp_namespace_does_not_map_to_registered_pilot_h_family() -> None:
    import sys

    sys.path.insert(0, str(ROOT / "scripts"))
    import decision_index

    rows = {item["id"]: item for item in decision_index.entries(
        (ROOT / "docs" / "DECISIONS.md").read_text())}
    assert {"CMP-H1", "CMP-H2", "CMP-H3"}.issubset(rows["D129"]["claims"])
    assert not {"H1", "H2", "H2a", "H2b", "H2c", "H3"} & set(rows["D129"]["claims"])


def test_newest_decision_entry_carries_a_conventional_date_line() -> None:
    """The index derives dates from bare `YYYY-MM-DD.` body lines; the git-log fallback is
    chicken-and-egg for an entry committed together with its index row, so the newest entry
    must never depend on it."""
    import re
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import validate

    text = (ROOT / "docs" / "DECISIONS.md").read_text()
    heads = list(validate.DECISION_HEADING.finditer(text))
    assert heads
    newest = heads[-1]
    body = text[newest.end():]
    assert re.search(r"^\d{4}-\d{2}-\d{2}\.", body, re.M), (
        f"{newest.group(1)} has no bare date line; the index would depend on the git fallback")
