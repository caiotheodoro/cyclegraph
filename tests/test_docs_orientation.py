"""Orientation files point a stranger at the decision index and the reproduction lanes.

Issue #19's end state requires the generated decision index to be linked from
`README.md`'s map, `AGENTS.md`'s map, and `llms.txt`. It also requires that the
orientation is factually current: `llms.txt` predates `src/` and once claimed no
code and no measurement card existed.
"""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text()
AGENTS = (ROOT / "AGENTS.md").read_text()
LLMS = (ROOT / "llms.txt").read_text()


def _section(text: str, heading: str) -> str:
    marker = f"## {heading}"
    start = text.index(marker)
    rest = text[start + len(marker) :]
    end = rest.find("\n## ")
    return rest if end == -1 else rest[:end]


def _table_lines(section: str) -> list[str]:
    return [line for line in section.splitlines() if line.startswith("|")]


def _require_table_order(text: str) -> None:
    rows = _table_lines(_section(text, "Map"))
    decisions = next(i for i, row in enumerate(rows) if "`docs/DECISIONS.md`" in row)
    index = next(i for i, row in enumerate(rows) if "`docs/DECISIONS-INDEX.md`" in row)
    handoff = next(i for i, row in enumerate(rows) if "`docs/HANDOFF.md`" in row)
    assert index == decisions + 1
    assert handoff == index + 1
    assert "generated index" in rows[index]
    assert "never edited by hand" in rows[index]


def test_readme_map_links_the_generated_decision_index_in_the_decision_sequence() -> None:
    _require_table_order(README)


def test_agents_map_links_the_generated_decision_index_in_the_decision_sequence() -> None:
    _require_table_order(AGENTS)


def test_llms_core_links_the_generated_decision_index_after_the_decision_log() -> None:
    blocks = [f"- {block}" for block in _section(LLMS, "Core").split("\n- ") if block.strip()]
    decisions = next(i for i, block in enumerate(blocks) if block.startswith("- `docs/DECISIONS.md`"))
    index = next(i for i, block in enumerate(blocks) if block.startswith("- `docs/DECISIONS-INDEX.md`"))
    assert index == decisions + 1
    assert "generated index" in blocks[index]
    assert "never edited by hand" in blocks[index]
    assert "scripts/decision_index.py" in blocks[index]
    assert "make validate" in blocks[index]


def test_decision_index_file_exists_and_all_orientation_surfaces_name_it() -> None:
    assert (ROOT / "docs" / "DECISIONS-INDEX.md").exists()
    for text in (README, AGENTS, LLMS):
        assert "docs/DECISIONS-INDEX.md" in text


def test_llms_txt_carries_no_stale_pre_code_orientation() -> None:
    # These sentences were true at W0 and are false now: src/ exists, the pilot ran,
    # and MEASUREMENT_CARD.json is tracked with verdict NOT_VERIFIED.
    assert "documentation frozen, no code" not in LLMS
    assert "MEASUREMENT_CARD.json` does not exist" not in LLMS
    assert "Headline: none yet" not in LLMS
    assert "NOT_VERIFIED" in LLMS
    flat = " ".join(LLMS.split()).lower()
    assert "no registered claim has been tested on the corpus" in flat


def test_llms_pilot_boundary_preserves_the_d084_release_tree_distinction() -> None:
    flat = " ".join(LLMS.split())
    forbidden = (
        r"only\s+(?:its|the)\s+verdicts\s+are\s+(?:published|public|tracked)",
        r"verdicts\s+are\s+the\s+only\s+(?:published|public|tracked)",
    )
    for pattern in forbidden:
        assert re.search(pattern, flat, flags=re.IGNORECASE) is None
    assert "`MEASUREMENT_CARD.json`" in LLMS
    assert "D018" in LLMS
    assert "D084" in LLMS
    assert "pilot-derived operational figures" in flat
    assert "one fitted probe" in flat
    assert "tracked in git" in flat
    assert "withheld only from the release trees" in flat


def test_llms_txt_contracts_pointer_is_not_stale() -> None:
    contracts = (ROOT / "CONTRACTS.md").read_text()
    assert "contracts/v1.6" in contracts
    assert "frozen at `contracts/v1`" not in LLMS
    assert "contracts/v1.6" in LLMS


def test_reproduction_lanes_are_not_conflated_in_orientation() -> None:
    # D119: arbitrary heterogeneous-host byte equality is falsified and not claimed;
    # the semantic lane and the machine-class byte-provenance lane are distinct.
    for text in (AGENTS, LLMS):
        assert "make replicate-semantic" in text
        assert "make reproduce" in text
        assert "machine-class-scoped byte-provenance lane" in text
    assert "independent semantic numerical-replication lane" in AGENTS
    assert "falsified and not claimed" in AGENTS
    assert "never byte reproduction" in LLMS


def test_reproduction_docs_bind_the_flow_install_and_ci_scope_without_overclaiming() -> None:
    install = ('pip install -c constraints.txt --extra-index-url '
               'https://download.pytorch.org/whl/cpu -e ".[flow]"')
    reproduction = (ROOT / "docs" / "REPRODUCTION.md").read_text()
    assert install in README
    assert install in reproduction
    assert "not a reproduction claim by itself" in README
    assert "not the reproduction lane" in reproduction
    assert "ubuntu-latest" in reproduction and "macos-latest" in reproduction
    assert "TZ=UTC" in reproduction and "TZ=Asia/Tokyo" in reproduction
    assert "no hosted macOS byte-reproduce job" in reproduction
