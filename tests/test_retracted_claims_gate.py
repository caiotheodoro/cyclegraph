"""The retracted-claims gate (`scripts/validate.py`, `docs/DECISIONS.md` D095).

A gate that cannot fail is the failure shape `docs/HANDOFF.md` names first, so most of this
file is the gate failing on text it should fail on.
"""

from __future__ import annotations

import sys
from pathlib import Path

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
