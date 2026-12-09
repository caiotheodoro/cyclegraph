"""Every lint exception names the exact rule it excepts."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BARE_NOQA = re.compile(r"#\s*noqa\s*(?::\s*)?(?:$|[^A-Z0-9])")


def test_every_noqa_names_a_rule() -> None:
    offenders: list[str] = []
    for directory in ("src", "scripts", "tests"):
        for path in (ROOT / directory).rglob("*.py"):
            if path.name == "test_lint_policy.py":
                continue  # this policy test necessarily contains the lint marker in its patterns
            for lineno, line in enumerate(path.read_text().splitlines(), 1):
                if "noqa" in line and not re.search(r"#\s*noqa:\s*[A-Z]+\d+", line):
                    offenders.append(f"{path.relative_to(ROOT)}:{lineno}")
    assert offenders == []


def test_the_lint_gate_is_the_documented_deterministic_set() -> None:
    makefile = (ROOT / "Makefile").read_text()
    assert "ruff check --select E4,E7,E9,F src scripts tests" in makefile
