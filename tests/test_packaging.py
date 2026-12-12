"""The measured flow runtime is declared and locked rather than machine-local."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_the_flow_extra_names_the_measured_torch_pins() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    flow = pyproject["project"]["optional-dependencies"]["flow"]
    assert flow == ["torch==2.15.0", "torchvision==0.29.2"]


def test_the_lock_contains_cpu_flow_wheels_and_no_cuda_runtime() -> None:
    lock = (ROOT / "constraints.txt").read_text()
    assert re.search(r"^torch==2\.15\.0\+cpu ; sys_platform != 'darwin'$", lock, re.M)
    assert re.search(r"^torchvision==0\.29\.2\+cpu ; sys_platform != 'darwin'$", lock, re.M)
    assert not re.search(r"^nvidia[^=]*==", lock, re.M)


def test_requirements_flow_is_a_pointer_not_a_second_version_source() -> None:
    text = (ROOT / "requirements-flow.txt").read_text()
    active = [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    assert active == []
    assert "pyproject.toml" in text
    assert "torch==2.15.0" in text
    assert "torchvision==0.29.2" in text
    assert "The RAFT arm's runtime is declared as the `flow` extra" in text
    assert "not a second requirements source" in text


def test_flow_packaging_comments_do_not_restate_the_superseded_one_to_one_rule() -> None:
    """D112 keeps model runtimes outside src while declaring the measured script runtime."""
    pyproject = (ROOT / "pyproject.toml").read_text()
    header = pyproject.split("[project.optional-dependencies]", 1)[0]
    assert "Extras map 1:1" not in header
    assert "Two non-module extras are" in header and "deliberate rather than drift" in header
    assert "script-only measured RAFT runtime (D112)" in header
    assert "no model runtime is" in header and "imported by `src/cyclegraph/`" in header

    architecture = (ROOT / "docs" / "ARCHITECTURE.md").read_text()
    assert "## Packaging boundary for measured script runtimes" in architecture
    assert "The `flow` packaging extra" in architecture
    assert "no module\nunder `src/` may import it" in architecture


def test_no_src_module_imports_the_flow_model_runtime() -> None:
    """The `flow` extra is packaging for scripts; it is not an architectural dependency."""
    offenders = []
    for path in (ROOT / "src" / "cyclegraph").rglob("*.py"):
        for lineno, line in enumerate(path.read_text().splitlines(), 1):
            if re.match(r"^\s*(?:import|from)\s+torch(?:vision)?\b", line):
                offenders.append(f"{path.relative_to(ROOT)}:{lineno}")
    assert offenders == []
