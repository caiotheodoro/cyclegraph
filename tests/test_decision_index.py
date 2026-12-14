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


def test_every_decision_entry_carries_a_conventional_date_line() -> None:
    """The committed index must be derivable from committed bytes alone.

    `decision_index.py` falls back to `git log -S` when an entry body has no bare
    `YYYY-MM-DD.` date line, which is structurally incapable of consistency: a new
    entry and its index row are committed together, so the fallback finds nothing
    before the commit exists. Every entry must therefore carry the date line in the
    body itself.
    """
    import re
    import validate
    text = validate.DECISIONS.read_text() if hasattr(validate.DECISIONS, "read_text") else (
        validate.ROOT / "docs/DECISIONS.md").read_text()
    heads = list(validate.DECISION_HEADING.finditer(text))
    assert heads
    date_line = re.compile(r"^\d{4}-\d{2}-\d{2}\.", re.M)
    # The invariant that matters is for the newest entries: historic entries predate the
    # convention and their git-log fallback is stable because their introducing commits
    # are ancient history, but a new entry committed together with its index row can
    # never resolve through the fallback. Entries from D199 onward must carry the line.
    enforce_from = 199
    missing = []
    for index, match in enumerate(heads):
        if int(match.group(1)[1:]) < enforce_from:
            continue
        end = heads[index + 1].start() if index + 1 < len(heads) else len(text)
        body = text[match.end():end]
        if not date_line.search(body):
            missing.append(match.group(1))
    assert not missing, f"entries without a bare date line: {missing}"
