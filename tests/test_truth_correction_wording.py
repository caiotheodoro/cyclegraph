"""Regression wording checks for D128's truth correction."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _flat(relative: str) -> str:
    return " ".join((ROOT / relative).read_text().lower().split())


def test_the_flat_duty_cycle_equation_does_not_return() -> None:
    for relative in ("README.md", "AGENTS.md", "llms.txt"):
        text = _flat(relative)
        assert "figure is duty cycle" not in text
        assert "is **duty cycle**" not in text
        assert "hypothesis" in text or "hypothesized" in text
        assert "unvalidated" in text


def test_the_in_tree_space_source_carries_r6() -> None:
    text = (ROOT / "space" / "index.html").read_text()
    assert "Six claims made with this data" in text
    assert "entries R1 to R6" in text
    assert "Five claims made with this data" not in text
    assert "entries R1 to R5" not in text
    assert "static-camera" in text
