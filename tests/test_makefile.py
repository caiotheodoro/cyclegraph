"""Makefile invariants that are easy to regress while editing adjacent targets."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_lint_is_part_of_validate_and_scopes_the_source_tree() -> None:
    makefile = (ROOT / "Makefile").read_text()
    validate = next(line for line in makefile.splitlines() if line.startswith("validate:"))
    assert " lint" in validate or validate.endswith(" lint")
    recipe = makefile.split("lint:", 1)[1].split("\n\n", 1)[0]
    assert "--select E4,E7,E9,F" in recipe
    assert "src scripts tests" in recipe
