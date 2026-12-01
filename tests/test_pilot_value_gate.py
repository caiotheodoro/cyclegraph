"""The tracked-tree pilot-value gate (`scripts/validate.py`, `docs/DECISIONS.md` D084).

`tests/test_release_leakage.py` holds the release trees to "no pilot value". This holds the
repository itself: nothing new, and nothing on the allowlist without a decision behind it.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import validate  # noqa: E402

from tests import test_release_leakage as release  # noqa: E402


def test_the_tracked_tree_carries_no_pilot_value_outside_the_allowlist() -> None:
    assert validate.gate_no_pilot_value_in_tracked_tree() == []


def test_the_gate_can_fail() -> None:
    """A gate nobody has seen fail is not evidence."""
    assert validate.pilot_hits("results/new.json", b'{"clips_probed": 12}')
    assert validate.pilot_hits("results/new.json", b'{"arm": {"pairs_per_s": 3.1}}')
    assert validate.pilot_hits("results/new.json", b'{"truncation_missing_rate_per_pair": 0}')
    assert validate.pilot_hits("docs/NEW.md", b"it reached 676 px at 960x540")
    assert validate.pilot_hits("docs/NEW.md", b"measured on 120 pilot frames")
    assert validate.pilot_hits("results/second_probe.joblib", b"\x80\x04")


def test_a_field_name_without_a_value_is_not_a_leak() -> None:
    """The schema, the docs and the tests name these fields. Naming one is not publishing its
    value, and a gate that fired on the name would be switched off."""
    assert not validate.pilot_hits("CONTRACTS.md", b'"flow_null_rate": 0.013 in a schema example')
    assert not validate.pilot_hits("docs/X.md", b"`pairs_per_s` is withheld (D072)")
    assert not validate.pilot_hits("results/x.json", b'{"clears_null_ceiling": true}')
    assert not validate.pilot_hits("results/x.json", b'{"note": "clips_probed is withheld"}')
    assert not validate.pilot_hits("results/x.json", b'{"half_crossing_px": 28.676}')


def test_a_new_tracked_file_with_a_pilot_value_fails_the_gate(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """End to end on a scratch tree: the same gate function, pointed at a repository that has
    one clean file, one allowed file and one new leak."""
    (tmp_path / "docs").mkdir()
    (tmp_path / "results").mkdir()
    (tmp_path / "docs" / "DECISIONS.md").write_text("## D084 — the allowlist\n")
    (tmp_path / "results" / "old.json").write_text('{"clips_probed": 97}')
    (tmp_path / "results" / "clean.json").write_text('{"gain": 0.99}')
    (tmp_path / validate.PILOT_ALLOWLIST).write_text("results/old.json  D084  already public\n")
    tracked = ["docs/DECISIONS.md", "results/old.json", "results/clean.json"]
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    monkeypatch.setattr(validate, "_git", lambda *a: "\n".join(tracked) + "\n")
    assert validate.gate_no_pilot_value_in_tracked_tree() == []

    (tmp_path / "results" / "new.json").write_text('{"clips_probed": 12}')
    tracked.append("results/new.json")
    failures = validate.gate_no_pilot_value_in_tracked_tree()
    assert len(failures) == 1 and "results/new.json" in failures[0]


def test_the_allowlist_cannot_rot(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """An allowance with no decision, for a file that is gone, or for a file that no longer
    trips the gate is a failure: each is a line that would silently cover a future leak."""
    (tmp_path / "docs").mkdir()
    (tmp_path / "results").mkdir()
    (tmp_path / "docs" / "DECISIONS.md").write_text("## D084 — the allowlist\n")
    (tmp_path / "results" / "cleaned.json").write_text('{"gain": 0.99}')
    (tmp_path / "results" / "old.json").write_text('{"clips_probed": 97}')
    (tmp_path / validate.PILOT_ALLOWLIST).write_text(
        "results/old.json      D999  no such decision\n"
        "results/gone.json     D084  file was deleted\n"
        "results/cleaned.json  D084  value was removed\n"
        "a line with no decision id\n")
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    monkeypatch.setattr(
        validate, "_git",
        lambda *a: "docs/DECISIONS.md\nresults/old.json\nresults/cleaned.json\n")
    failures = "\n".join(validate.gate_no_pilot_value_in_tracked_tree())
    assert "D999, which is not an entry" in failures
    assert "results/gone.json, which is not tracked" in failures
    assert "results/cleaned.json is on the allowlist and no longer trips" in failures
    assert "is not `path  Dnnn  reason`" in failures


def test_the_gate_names_the_fields_and_figures_the_release_gate_names() -> None:
    """Two lists of the same thing drift. The tracked-tree figure for 676 is anchored to its
    unit because the bare number matches unrelated values across a whole repository."""
    assert validate.PILOT_FIELDS == release.PILOT_FIELDS
    assert len(validate.PILOT_FIGURES) == len(release.PILOT_FIGURES)
    for ours, theirs in zip(validate.PILOT_FIGURES, release.PILOT_FIGURES, strict=True):
        assert theirs in ours


def test_the_readme_and_model_card_no_longer_deny_what_is_tracked() -> None:
    """The two sentences the gate's scan contradicted. They were false about the tree."""
    readme = " ".join((ROOT / "README.md").read_text().split())
    assert "No corpus frame, worker, factory or pilot value is in this repository" not in readme
    assert "PILOT-VALUE-ALLOWLIST.txt" in readme
    model_card = (ROOT / "docs" / "MODEL_CARD.md").read_text()
    assert "results/probe_manipulation.joblib" in model_card
