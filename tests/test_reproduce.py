"""`make reproduce` either reruns the RAFT-inclusive headline or refuses loudly."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import reproduce  # noqa: E402

PROVENANCE_KEYS = ("torch_version", "weights_sha256")
BASE_ARTIFACT = "1fc395505dd07627c05c08a5fe8f6eb01dd558a6:results/flow_gain_seeds.json"


def _without_raft_provenance(payload: dict[str, object]) -> dict[str, object]:
    stripped = copy.deepcopy(payload)
    raft = stripped["raft"]
    assert isinstance(raft, dict)
    for key in PROVENANCE_KEYS:
        raft.pop(key, None)
    return stripped


def _base_flow_gain_seeds() -> dict[str, object]:
    raw = subprocess.check_output(["git", "show", BASE_ARTIFACT], cwd=ROOT, text=True)
    result = json.loads(raw)
    assert isinstance(result, dict)
    return result


def test_provenance_edit_changed_no_number() -> None:
    """The provenance edit adds exactly two keys and leaves every pre-existing value alone."""
    current = json.loads((ROOT / "results" / "flow_gain_seeds.json").read_text())
    raft = current["raft"]
    assert isinstance(raft, dict)
    for key in PROVENANCE_KEYS:
        assert isinstance(raft.get(key), str) and raft[key]
    assert _without_raft_provenance(current) == _base_flow_gain_seeds()


def test_provenance_comparison_negative_control_detects_numeric_drift() -> None:
    """The no-drift comparison is not vacuous: one changed measured gain fails it."""
    current = json.loads((ROOT / "results" / "flow_gain_seeds.json").read_text())
    stripped = _without_raft_provenance(current)
    raft = stripped["raft"]
    assert isinstance(raft, dict)
    by_width = raft["by_width"]
    assert isinstance(by_width, dict)
    width = by_width["960"]
    assert isinstance(width, dict)
    rows = width["by_displacement"]
    assert isinstance(rows, list)
    row = rows[0]
    assert isinstance(row, dict)
    assert isinstance(row["mean"], float)
    row["mean"] = row["mean"] + 0.0001
    assert stripped != _base_flow_gain_seeds()


def test_reproduce_uses_the_full_raft_arm_and_never_the_carry_over_path() -> None:
    source = (ROOT / "scripts" / "reproduce.py").read_text()
    assert '"--seeds", "20", "--raft-seeds", "10"' in source
    assert "--raft-seeds\", \"0" not in source
    assert "import torch" in source
    assert "git\", \"diff\", \"--exit-code" in source


def test_reproduce_refuses_a_dirty_protected_artifact(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *paths: False)
    assert reproduce.main() == 2
    assert "dirty before reproduction" in capsys.readouterr().err


def test_reproduce_refuses_when_torch_is_absent(
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *paths: True)
    monkeypatch.delitem(sys.modules, "torch", raising=False)

    real_import = __import__

    def no_torch(name: str, *args: object, **kwargs: object) -> object:
        if name == "torch":
            raise ImportError("no torch in this test")
        return real_import(name, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("builtins.__import__", no_torch)
    assert reproduce.main() == 2
    assert "torch is not importable" in capsys.readouterr().err


def test_reproduce_command_order_and_exact_diff(
        monkeypatch: pytest.MonkeyPatch) -> None:
    commands: list[list[str]] = []
    diffs: list[list[str]] = []
    monkeypatch.setattr(reproduce, "git_diff_quiet", lambda *paths: True)
    monkeypatch.setitem(sys.modules, "torch", object())
    monkeypatch.setattr(reproduce, "run", lambda argv: commands.append(argv))

    def fake_run(argv: list[str], *, cwd: Path, check: bool) -> subprocess.CompletedProcess[str]:
        assert cwd == ROOT
        assert check is False
        diffs.append(argv)
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert reproduce.main() == 0
    rendered = [" ".join(command) for command in commands]
    assert rendered[0].endswith(
        "scripts/measure_flow_gain_seeds.py --seeds 20 --raft-seeds 10")
    assert any(command.endswith("scripts/export_paper_tables.py --check")
               for command in rendered)
    assert diffs[-1][:4] == ["git", "diff", "--exit-code", "--"]
