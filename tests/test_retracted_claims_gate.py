"""The retracted-claims gate (`scripts/validate.py`, `docs/DECISIONS.md` D095).

A gate that cannot fail is the failure shape `docs/HANDOFF.md` names first, so most of this
file is the gate failing on text it should fail on.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import validate  # noqa: E402

PATTERNS = validate.retracted_patterns((ROOT / "RETRACTED-PHRASES.txt").read_text())


def test_the_tracked_tree_states_no_withdrawn_claim() -> None:
    assert validate.gate_retracted_claims() == []


def test_the_list_covers_every_retraction() -> None:
    labels = {label.split()[0] for label, _ in PATTERNS}
    assert {"R1", "R2", "R3", "R4", "R5", "R6"} <= labels


def test_each_published_wording_is_caught() -> None:
    published = [
        "above 900 mm/s the gain falls off a cliff",
        "960 is a measured optimum, not a compromise",
        "RAFT-small holds full gain to 4x",
        "prefer sparse keypoint tracking over box-median dense flow",
        "the knee is governed by the velocity discontinuity at the box edge",
        "the estimator smooths across the hand/background depth discontinuity",
        "The knee is unchanged either way.",
        "The knee is unaffected; the floor's value is not.",
    ]
    for sentence in published:
        assert validate.retracted_hits(sentence, PATTERNS), sentence


def test_the_refuted_static_camera_wording_is_not_in_the_corrected_sources() -> None:
    essay = (ROOT / "writing" / "flow-is-not-hand-speed.md").read_text().lower()
    harness = (ROOT / "src" / "cyclegraph" / "signal" / "gain.py").read_text().lower()
    for withdrawn in ("the knee is unchanged either way",
                      "the knee is unaffected; the floor's value is not"):
        assert withdrawn not in essay
        assert withdrawn not in harness
    assert "r6" in essay[:2500]
    assert "every estimator crosses earlier" in essay
    assert "half-crossing shifted earlier" in harness


def test_a_wording_wrapped_across_lines_is_caught() -> None:
    assert validate.retracted_hits("the knee is governed by the\nvelocity\n  jump", PATTERNS)


def test_an_erratum_may_quote_what_it_withdraws() -> None:
    erratum = ("The deposited version said the knee is governed by the velocity "
               "discontinuity. That is withdrawn (R5).")
    assert validate.retracted_hits(erratum, PATTERNS) == []


def test_a_withdrawal_far_from_the_wording_does_not_excuse_it() -> None:
    far = "This was withdrawn. " + "x " * 400 + "960 is a measured optimum, not a compromise."
    assert validate.retracted_hits(far, PATTERNS)


def test_an_as_published_file_must_name_the_retraction_at_its_top() -> None:
    body = "Body. " * 600 + "The gain falls off a cliff."
    assert validate.as_published_hits("Correction: see R2.\n" + body, PATTERNS)
    assert validate.as_published_hits("Correction: R1 is withdrawn.\n" + body, PATTERNS) == []


def test_a_line_with_no_expression_is_refused() -> None:
    try:
        validate.retracted_patterns("R9 nothing |")
    except ValueError:
        return
    raise AssertionError("an empty expression was accepted")


def test_the_as_published_list_names_files_that_exist() -> None:
    names = validate.as_published_files((ROOT / "RETRACTED-PHRASES.txt").read_text())
    assert names and all((ROOT / name).exists() for name in names)


def test_generic_correction_without_the_exact_label_does_not_excuse_a_hit() -> None:
    text = ("This correction revises the interpretation. The knee is governed by the "
            "velocity discontinuity.")
    assert validate.retracted_hits(text, PATTERNS)


def test_the_wrong_retraction_label_does_not_excuse_a_hit() -> None:
    text = ("This is withdrawn (R4). The knee is governed by the velocity discontinuity.")
    assert validate.retracted_hits(text, PATTERNS)


def test_the_exact_label_without_withdrawal_language_does_not_excuse_a_hit() -> None:
    text = "See R5. The knee is governed by the velocity discontinuity."
    assert validate.retracted_hits(text, PATTERNS)


def test_as_published_correction_requires_exact_label_and_withdrawal_language() -> None:
    body = "Body. " * 600 + "The gain falls off a cliff."
    assert validate.as_published_hits("Correction: see R2.\n" + body, PATTERNS)
    assert validate.as_published_hits("Correction: R1 is withdrawn.\n" + body, PATTERNS) == []


def test_pilot_gate_fails_closed_for_non_utf8_scanned_input() -> None:
    assert validate.pilot_hits("notes.txt", b"\xff\xfe")
    assert validate.pilot_hits("figure.png", b"\xff\xfe")
    assert validate.pilot_hits("paper/cyclegraph.pdf", b"\xff\xfe") == []


def _isolated_retraction_root(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    phrases = tmp_path / "RETRACTED-PHRASES.txt"
    phrases.write_text("R5 mechanism | governed by the velocity discontinuity\n")
    monkeypatch.setattr(validate, "RETRACTED_PHRASES", phrases)
    monkeypatch.setattr(validate, "_git", lambda *args: "bad.txt\n")
    (tmp_path / "bad.txt").write_bytes(b"\xff\xfe")
    paper = tmp_path / "paper"
    paper.mkdir()
    (paper / "cyclegraph.pdf").write_bytes(b"%PDF-1.4\n")


def test_retracted_gate_fails_closed_for_non_utf8_tracked_scan_input(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _isolated_retraction_root(monkeypatch, tmp_path)
    monkeypatch.setattr("validate.shutil.which", lambda name: None)
    failures = validate.gate_retracted_claims()
    assert any("bad.txt" in failure and "not UTF-8" in failure for failure in failures)
    assert any("pdftotext is absent" in failure for failure in failures)


def test_retracted_gate_fails_closed_for_empty_pdf_text_layer(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _isolated_retraction_root(monkeypatch, tmp_path)
    monkeypatch.setattr("validate.shutil.which", lambda name: "/bin/true")
    failures = validate.gate_retracted_claims()
    assert any("empty text layer" in failure for failure in failures)


def test_unnumbered_negative_wording_is_never_excused_by_nearby_withdrawal_language() -> None:
    patterns = validate.retracted_patterns("unsupported proof | proving pixel-level\n")
    text = "Correction: the unsupported proof is withdrawn. This is proving pixel-level agreement."
    assert validate.retracted_hits(text, patterns)
