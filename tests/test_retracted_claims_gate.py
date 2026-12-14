"""The retracted-claims gate (`scripts/validate.py`, `docs/DECISIONS.md` D095).

A gate that cannot fail is the failure shape `docs/HANDOFF.md` names first, so most of this
file is the gate failing on text it should fail on.
"""

from __future__ import annotations

import subprocess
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


def test_future_or_scheduled_withdrawal_is_not_completed() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for prefix in (
            "This correction is to withdraw R5. ",
            "This correction is scheduled to withdraw R5. "):
        assert validate.retracted_hits(prefix + claim, PATTERNS)


def test_rescinded_or_continued_valid_withdrawal_does_not_excuse_a_hit() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for prefix in (
            "R5 is withdrawn. The withdrawal of R5 is rescinded. ",
            "R5 is withdrawn. R5 remains accurate. ",
            "R5 is withdrawn. R5 continues to be correct. ",
            "R5 is withdrawn. This correction does not withdraw R5. "):
        assert validate.retracted_hits(prefix + claim, PATTERNS)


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


def test_pilot_gate_handles_binary_suffix_input_by_decodability_boundary() -> None:
    assert validate.pilot_hits("notes.txt", b"\xff\xfe")
    # Opaque non-UTF8 image/media bytes are the documented residual limitation: they are not
    # treated as hostile evidence merely because the bytes do not decode as text.
    assert validate.pilot_hits("figure.png", b"\xff\xfe") == []
    pilot_figure = next(figure for figure in validate.PILOT_FIGURES
                        if figure.endswith("px")).encode("utf-8")
    assert validate.pilot_hits("figure.png", b"pilot_effects:\n  - " + pilot_figure + b"\n")
    assert validate.pilot_hits("paper/cyclegraph.pdf", b"\xff\xfe") == []


def _isolated_retraction_root(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    phrases = tmp_path / "RETRACTED-PHRASES.txt"
    phrases.write_text("R5 mechanism | governed by the velocity discontinuity\n")
    monkeypatch.setattr(validate, "RETRACTED_PHRASES", phrases)
    monkeypatch.setattr(
        validate, "_tracked_files", lambda: (["bad.txt", "paper/cyclegraph.pdf"], []))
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
    monkeypatch.setattr("validate.shutil.which", lambda name: "/fake/pdftotext")

    def empty_pdf_text(
            argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    monkeypatch.setattr("validate.subprocess.run", empty_pdf_text)
    failures = validate.gate_retracted_claims()
    assert any("empty text layer" in failure for failure in failures)


def test_unnumbered_negative_wording_is_never_excused_by_nearby_withdrawal_language() -> None:
    patterns = validate.retracted_patterns("unsupported proof | proving pixel-level\n")
    text = "Correction: the unsupported proof is withdrawn. This is proving pixel-level agreement."
    assert validate.retracted_hits(text, patterns)


def test_a_different_withdrawal_in_the_same_paragraph_does_not_excuse_a_hit() -> None:
    text = ("R4 is withdrawn. Editorial note: R5. The knee is governed by the velocity "
            "discontinuity.")
    assert validate.retracted_hits(text, PATTERNS)


def test_dehyphenation_joins_line_page_and_indentation_splits() -> None:
    extracted = "the knee is governed by the velocity discontinu-\n\n\x0c    ity at the box edge"
    dehyphenated = validate._dehyphenated_pdf_text(extracted)
    assert validate.retracted_hits(dehyphenated, PATTERNS)
    unicode_extracted = "the knee is governed by the velocity discontinu\u2010\n  ity at the box edge"
    assert validate.retracted_hits(validate._dehyphenated_pdf_text(unicode_extracted), PATTERNS)


def test_tracked_input_file_type_failures_are_typed(tmp_path: Path) -> None:
    monkeypatch_root = tmp_path
    import validate as gate
    old_root = gate.ROOT
    try:
        gate.ROOT = monkeypatch_root
        data, error = validate._tracked_regular_bytes("missing.txt")
        assert data is None and error == "tracked file is missing from the worktree"
        (tmp_path / "outside.txt").write_text("outside")
        (tmp_path / "linked.txt").symlink_to(tmp_path / "outside.txt")
        data, error = validate._tracked_regular_bytes("linked.txt")
        assert data is None and error is not None and "symlink" in error
    finally:
        gate.ROOT = old_root


def test_tracked_file_enumeration_failure_is_not_a_clear_tree(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _isolated_retraction_root(monkeypatch, tmp_path)
    monkeypatch.setattr(
        validate, "_tracked_files",
        lambda: ([], ["tracked-tree enumeration failed; refusing to treat unscanned files as clear"]))
    failures = validate.gate_retracted_claims()
    assert failures and "enumeration failed" in failures[0]


def test_missing_and_symlinked_tracked_inputs_fail_closed_in_both_gates(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _isolated_retraction_root(monkeypatch, tmp_path)
    (tmp_path / validate.PILOT_ALLOWLIST).write_text("")
    (tmp_path / "docs").mkdir(exist_ok=True)
    (tmp_path / "docs" / "DECISIONS.md").write_text("## D084 — fixture\n")
    outside = tmp_path / "outside.txt"
    outside.write_text("mutable outside target")
    (tmp_path / "linked.txt").symlink_to(outside)
    monkeypatch.setattr(
        validate, "_tracked_files", lambda: (["missing.txt", "linked.txt"], []))

    retraction_failures = validate.gate_retracted_claims()
    pilot_failures = validate.gate_no_pilot_value_in_tracked_tree()
    assert any("missing.txt" in failure and "missing" in failure for failure in retraction_failures)
    assert any("linked.txt" in failure and "symlink" in failure for failure in retraction_failures)
    assert any("missing.txt" in failure and "missing" in failure for failure in pilot_failures)
    assert any("linked.txt" in failure and "symlink" in failure for failure in pilot_failures)


def test_ambiguous_or_selective_subject_coordination_does_not_excuse_a_hit() -> None:
    for text in (
        "R4 or R5 is withdrawn. The knee is governed by the velocity discontinuity.",
        "R4 rather than R5 is withdrawn. The knee is governed by the velocity discontinuity.",
        "R5 or R4 is withdrawn. The paper recommends sparse tracking.",
        "This withdraws R4 or R5. The paper recommends sparse tracking.",
    ):
        assert validate.retracted_hits(text, PATTERNS), text


def test_preseeded_label_with_a_following_predicate_does_not_excuse_a_hit() -> None:
    text = ("R5 is mentioned before R4 is withdrawn and R5 is merely noted. "
            "The knee is governed by the velocity discontinuity.")
    assert validate.retracted_hits(text, PATTERNS)
    legitimate = ("This withdraws R4 and R5. The knee is governed by the velocity "
                  "discontinuity.")
    assert validate.retracted_hits(legitimate, PATTERNS) == []


def test_retraction_control_input_type_is_validated_before_content(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    outside = tmp_path / "outside-phrases.txt"
    outside.write_text("R5 mechanism | governed by the velocity discontinuity\n")
    (tmp_path / "RETRACTED-PHRASES.txt").symlink_to(outside)
    monkeypatch.setattr(
        validate, "_tracked_files",
        lambda: (["RETRACTED-PHRASES.txt", "README.md"], []))
    (tmp_path / "README.md").write_text(
        "The knee is governed by the velocity discontinuity.")
    failures = validate.gate_retracted_claims()
    assert failures == [
        "RETRACTED-PHRASES.txt: tracked input is a symlink; validation will not depend on "
        "mutable target state"]


def test_retraction_control_directory_and_untracked_input_fail_closed(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    (tmp_path / "RETRACTED-PHRASES.txt").mkdir()
    monkeypatch.setattr(
        validate, "_tracked_files", lambda: (["RETRACTED-PHRASES.txt"], []))
    assert validate.gate_retracted_claims() == [
        "RETRACTED-PHRASES.txt: tracked input is not a regular file"]

    (tmp_path / "RETRACTED-PHRASES.txt").rmdir()
    (tmp_path / "RETRACTED-PHRASES.txt").write_text(
        "R5 mechanism | governed by the velocity discontinuity\n")
    monkeypatch.setattr(validate, "_tracked_files", lambda: ([], []))
    failures = validate.gate_retracted_claims()
    assert "RETRACTED-PHRASES.txt: retraction control input is not tracked" in failures


def test_a_withdrawal_coupled_to_another_label_in_the_same_clause_does_not_excuse_a_hit() -> None:
    text = ("R4 is withdrawn; editorial note: R5. The knee is governed by the velocity "
            "discontinuity.")
    assert validate.retracted_hits(text, PATTERNS)
    coordinated = ("This withdraws R4 and R5. The knee is governed by the velocity "
                   "discontinuity.")
    assert validate.retracted_hits(coordinated, PATTERNS) == []
    parenthesized = ("Withdrawn (R4 and R5). The knee is governed by the velocity "
                     "discontinuity.")
    assert validate.retracted_hits(parenthesized, PATTERNS) == []
    crossed = ("R5 is corrected; R4 is withdrawn. The knee is governed by the velocity "
               "discontinuity.")
    assert validate.retracted_hits(crossed, PATTERNS)
    prose_interposition = ("This withdraws R4 because of geometry and incidentally mentions R5. "
                           "The knee is governed by the velocity discontinuity.")
    assert validate.retracted_hits(prose_interposition, PATTERNS)
    singular_parenthetical = ("R4 is withdrawn; see the record (R4, R5). The knee is governed "
                              "by the velocity discontinuity.")
    assert validate.retracted_hits(singular_parenthetical, PATTERNS)
    plural_parenthetical = ("Two statements are withdrawn; see the record (R4, R5). The knee is "
                            "governed by the velocity discontinuity.")
    assert validate.retracted_hits(plural_parenthetical, PATTERNS) == []


def test_nul_delimited_tracked_enumeration_preserves_newline_paths(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import subprocess

    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    newline_name = "evil\nname.txt"
    (tmp_path / newline_name).write_text("newline path fixture")
    subprocess.run(["git", "add", newline_name], cwd=tmp_path, check=True)
    monkeypatch.setattr(validate, "ROOT", tmp_path)
    tracked, failures = validate._tracked_files()
    assert failures == []
    assert newline_name in tracked


def test_withdrawal_coupling_rejects_nonpredicating_clause_boundaries() -> None:
    for text in (
        "R5 is a label; the correction is withdrawn. The knee is governed by the velocity discontinuity.",
        "R5 is a label, and the correction is withdrawn. The knee is governed by the velocity discontinuity.",
        "R5 appears near the word withdrawn. The knee is governed by the velocity discontinuity.",
        "R5 is noted and R4 is withdrawn, see R5. The knee is governed by the velocity discontinuity.",
    ):
        assert validate.retracted_hits(text, PATTERNS), text


def test_plural_parenthetical_coupling_rejects_denial_and_count_mismatch() -> None:
    for text in (
        "Two statements are withdrawn (R4, R5), but not R5. The knee is governed by the velocity discontinuity.",
        "Two statements are withdrawn (R4, R5), but R5 is not withdrawn. The knee is governed by the velocity discontinuity.",
        "Two statements are withdrawn (R4, R5), while R5 remains valid. The knee is governed by the velocity discontinuity.",
        "Two statements are withdrawn (R4, R5), although R5 continues to hold. The knee is governed by the velocity discontinuity.",
        "Two statements are withdrawn (R4, R5, R6). The knee is governed by the velocity discontinuity.",
        "Two statements are withdrawn (R5, R5). The knee is governed by the velocity discontinuity.",
    ):
        assert validate.retracted_hits(text, PATTERNS), text


def test_modal_or_malformed_coordination_is_not_positive_withdrawal() -> None:
    for text in (
        "This correction hypothetically withdraws R5. The knee is governed by the velocity discontinuity.",
        "This correction conditionally withdraws R5. The knee is governed by the velocity discontinuity.",
        "This correction partially withdraws R5. The knee is governed by the velocity discontinuity.",
        "This correction will withdraw R5. The knee is governed by the velocity discontinuity.",
        "This correction plans to withdraw R5. The knee is governed by the velocity discontinuity.",
        "We are going to withdraw R5. The knee is governed by the velocity discontinuity.",
        "We are about to withdraw R5. The knee is governed by the velocity discontinuity.",
        "We mean to withdraw R5. The knee is governed by the velocity discontinuity.",
        "R5 should be withdrawn. The knee is governed by the velocity discontinuity.",
        "This withdraws R4 R5. The knee is governed by the velocity discontinuity.",
        "This withdraws R4 are R5. The knee is governed by the velocity discontinuity.",
        "This withdraws R4, R5, R5. The knee is governed by the velocity discontinuity.",
        "Three statements R4 and R5 are withdrawn. The knee is governed by the velocity discontinuity.",
    ):
        assert validate.retracted_hits(text, PATTERNS), text


def test_next_sentence_denial_or_continued_validity_does_not_complete_a_withdrawal() -> None:
    pair_patterns = validate.retracted_patterns(
        "R4 synthetic | CLAIM\nR5 synthetic | CLAIM\n")
    r5_only = validate.retracted_patterns("R5 synthetic | CLAIM\n")
    for text, patterns in (
        ("Two statements are withdrawn (R4, R5). R5 remains valid. CLAIM", pair_patterns),
        ("Two statements are withdrawn (R4, R5). However, R5 is not withdrawn. CLAIM", pair_patterns),
        ("R5 is withdrawn. R5 is not withdrawn. CLAIM", r5_only),
        ("R5 is withdrawn. R5 is nevertheless not withdrawn. CLAIM", r5_only),
        ("R5 is withdrawn. R5 is simply not withdrawn. CLAIM", r5_only),
        ("R5 is withdrawn. R5 is nevertheless correct. CLAIM", r5_only),
        ("R5 is withdrawn. Not withdrawn: R5. CLAIM", r5_only),
        ("R5 is withdrawn. It remains valid. CLAIM", r5_only),
    ):
        assert validate.retracted_hits(text, patterns), text

    for text, patterns in (
        ("Two statements are withdrawn (R4, R5). CLAIM", pair_patterns),
        ("R5 is withdrawn. The label is not mentioned again. CLAIM", r5_only),
        ("R5 is withdrawn. The retraction is recorded in R5. CLAIM", r5_only),
        ("R5 is withdrawn. However, this correction is incomplete. CLAIM", r5_only),
        ("This correction withdraws R5. CLAIM", r5_only),
    ):
        assert validate.retracted_hits(text, patterns) == [], text


def test_html_character_references_do_not_hide_retracted_wording() -> None:
    for text in (
        "The knee is governed by the velocity dis&#99;ontinuity.",
        "The knee is governed by the velocity dis&#x63;ontinuity.",
    ):
        assert validate.retracted_hits(text, PATTERNS), text


def test_zero_width_format_characters_do_not_split_a_withdrawn_wording() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for invisible in ("\u200b", "\u200c", "\u200d", "\ufeff", "\ufe00", "\u034f", "\x00"):
        hostile = claim.replace("discontinuity", f"discontinu{invisible}ity")
        assert validate.retracted_hits(hostile, PATTERNS), repr(invisible)
    encoded = claim.replace("discontinuity", "discontinu&#xfe00;ity")
    assert validate.retracted_hits(encoded, PATTERNS)


def test_selective_plural_parenthetical_lists_do_not_excuse_each_label() -> None:
    for prefix in (
        "Two statements are under review; one is withdrawn (R4, R5).",
        "Two statements are listed. Only the first is withdrawn (R4, R5).",
        "Two statements are listed. The second is not withdrawn; the first is withdrawn (R4, R5).",
    ):
        text = prefix + " The knee is governed by the velocity discontinuity."
        assert validate.retracted_hits(text, PATTERNS), prefix


def test_explicit_negated_withdrawal_does_not_excuse_a_hit() -> None:
    for prefix in (
        "R5 is not withdrawn.",
        "R5 is never withdrawn.",
        "R5 is not retracted.",
        "R5 isn't withdrawn.",
    ):
        text = prefix + " The knee is governed by the velocity discontinuity."
        assert validate.retracted_hits(text, PATTERNS), prefix


def test_disjunctive_label_coordination_does_not_withdraw_both_labels() -> None:
    text = ("This withdraws R4 or R5. The knee is governed by the velocity discontinuity.")
    assert validate.retracted_hits(text, PATTERNS)


def test_negation_before_the_withdrawal_verb_does_not_excuse_a_hit() -> None:
    for prefix in (
        "This correction does not withdraw R5.",
        "Not withdrawn: R5.",
        "We never retract R5.",
        "This correction doesn't withdraw R5.",
        "This correction does not, despite the long explanation that follows for context only, withdraw R5.",
    ):
        text = prefix + " The knee is governed by the velocity discontinuity."
        assert validate.retracted_hits(text, PATTERNS), prefix


def test_retracted_gate_fails_closed_for_pdftotext_timeout(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _isolated_retraction_root(monkeypatch, tmp_path)
    monkeypatch.setattr("validate.shutil.which", lambda name: "/fake/pdftotext")

    def timeout_pdf_text(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(argv, 30)

    monkeypatch.setattr("validate.subprocess.run", timeout_pdf_text)
    failures = validate.gate_retracted_claims()
    assert any("scan bound" in failure for failure in failures)


def test_rigid_subject_first_conjunction_is_an_exact_shared_withdrawal() -> None:
    patterns = validate.retracted_patterns(
        "R5 mechanism | governed by the velocity discontinuity\n")
    legitimate = ("R5, R4 and R3 are withdrawn. "
                  "The knee is governed by the velocity discontinuity.")
    assert validate.retracted_hits(legitimate, patterns) == []
    selective = ("R4 or R5 are withdrawn. "
                 "The knee is governed by the velocity discontinuity.")
    assert validate.retracted_hits(selective, patterns)


def test_selective_suffix_after_subject_first_withdrawal_is_not_an_excuse() -> None:
    patterns = validate.retracted_patterns(
        "R5 mechanism | governed by the velocity discontinuity\n")
    selective = ("R5, R4 and R3 are withdrawn only for R4. "
                 "The knee is governed by the velocity discontinuity.")
    assert validate.retracted_hits(selective, patterns)


def test_contradictory_trailing_clause_is_not_an_excuse() -> None:
    patterns = validate.retracted_patterns(
        "R5 mechanism | governed by the velocity discontinuity\n")
    contradictory = ("R5 is withdrawn, but R5 remains valid. "
                     "The knee is governed by the velocity discontinuity.")
    assert validate.retracted_hits(contradictory, patterns)


def test_unicode_dash_punctuation_line_splits_are_joined() -> None:
    for hyphen in ("\u058a", "\u2e17", "\u2e40", "\u2010", "\uff0d", "\u00ad"):
        text = ("the knee is governed by the velocity discontinu" + hyphen +
                "\n  ity at the box edge")
        assert validate.retracted_hits(validate._dehyphenated_pdf_text(text), PATTERNS), repr(hyphen)


def test_later_perfect_contraction_and_label_first_rescission_invalidate_excuses() -> None:
    for denial in (
            "R5 has not been withdrawn.",
            "the R5 withdrawal was rescinded.",
            "This correction doesn't withdraw R5.",
            "This correction has not withdrawn R5.",
            "R5 isn't withdrawn.",
    ):
        text = ("R5 is withdrawn. " + denial +
                " The knee is governed by the velocity discontinuity.")
        assert validate.retracted_hits(text, PATTERNS), denial


def test_long_direct_negated_withdrawal_still_invalidates_excuses() -> None:
    text = ("R5 is withdrawn. R5, despite the lengthy explanation offered in the prior "
            "paragraph and the additional context in this correction, is not withdrawn. "
            "The knee is governed by the velocity discontinuity.")
    assert validate.retracted_hits(text, PATTERNS)


def test_intended_planned_and_future_in_past_withdrawals_are_not_completed_withdrawals() -> None:
    for prefix in (
            "We intended to withdraw R5.",
            "We planned to withdraw R5.",
            "We were to withdraw R5.",
            "We wanted to withdraw R5.",
            "We hoped to retract R5.",
    ):
        text = prefix + " The knee is governed by the velocity discontinuity."
        assert validate.retracted_hits(text, PATTERNS), prefix


def test_bare_count_coordination_must_match_distinct_label_count() -> None:
    inconsistent = ("Both R4, R5 and R6 are withdrawn. "
                    "The knee is governed by the velocity discontinuity.")
    assert validate.retracted_hits(inconsistent, PATTERNS)
    consistent = ("Both R4 and R5 are withdrawn. "
                  "The knee is governed by the velocity discontinuity.")
    assert validate.retracted_hits(consistent, PATTERNS) == []


def test_comma_parenthetical_later_direct_denial_invalidates_excuse() -> None:
    for denial in (
            "This correction does not, in fact, withdraw R5.",
            "This correction does not, after the lengthy parenthetical explanation, withdraw R5.",
            "This correction doesn't, in fact, withdraw R5.",
            "R5 is not, in fact, withdrawn.",
            "R5 isn't, in fact, withdrawn.",
    ):
        text = ("R5 is withdrawn. " + denial +
                " The knee is governed by the velocity discontinuity.")
        assert validate.retracted_hits(text, PATTERNS), denial


def test_subject_verb_number_must_match_coordinated_label_count() -> None:
    for malformed in (
            "R4 and R5 is withdrawn.",
            "Both R4 and R5 is withdrawn.",
            "R5 are withdrawn.",
    ):
        text = malformed + " The knee is governed by the velocity discontinuity."
        assert validate.retracted_hits(text, PATTERNS), malformed
    for legitimate in (
            "R5 is withdrawn.",
            "R4 and R5 are withdrawn.",
            "Both R4 and R5 are withdrawn.",
    ):
        text = legitimate + " The knee is governed by the velocity discontinuity."
        assert validate.retracted_hits(text, PATTERNS) == [], legitimate


def test_split_infinitive_and_matrix_clause_denial_invalidate_excuses() -> None:
    split = ("This correction serves to formally withdraw R5. "
             "The knee is governed by the velocity discontinuity.")
    assert validate.retracted_hits(split, PATTERNS)
    for denial in (
            "It is not the case that R5 is withdrawn.",
            "It is not true that R5 is withdrawn.",
    ):
        text = ("R5 is withdrawn. " + denial +
                " The knee is governed by the velocity discontinuity.")
        assert validate.retracted_hits(text, PATTERNS), denial


def test_nominal_matrix_and_meta_statement_withdrawal_denials_invalidate_excuses() -> None:
    for denial in (
            "It is not the case that the withdrawal of R5 occurred.",
            "The withdrawal of R5 did not occur.",
            "The R5 withdrawal did not occur.",
            "R5 withdrawal never happened.",
            "The R5 retraction is incomplete.",
            "R5's withdrawal did not occur.",
            "The withdrawal for R5 is provisional.",
            "This withdrawal is partial.",
            "That withdrawal is not complete.",
            "The retraction is provisional.",
            "No withdrawal of R5 occurred.",
            "The withdrawal of R5 is invalid.",
            "The withdrawal of R5 is partial.",
            "The withdrawal of R5 is provisional.",
            "The withdrawal of R5 is incomplete.",
            "It is false that the withdrawal of R5 occurred.",
            "It is wrong that R5 is withdrawn.",
            "It is inaccurate that R5 is withdrawn.",
            "It's not the case that the withdrawal of R5 occurred.",
            'The claim "R5 is withdrawn" is false.',
            'The claim that the withdrawal of R5 occurred is not correct.',
    ):
        text = ("R5 is withdrawn. " + denial +
                " The knee is governed by the velocity discontinuity.")
        assert validate.retracted_hits(text, PATTERNS), denial


def test_negated_withdrawal_object_modifiers_and_intervening_words_invalidate_excuses() -> None:
    for denial in (
            "This correction does not withdraw, in fact, R5.",
            "This correction does not withdraw the R5 mechanism.",
            "This correction does not correct or withdraw R5.",
            "This correction does not withdraw or correct R5.",
            "This correction does not withdraw formally R5.",
            "This correction doesn't withdraw, in fact, R5.",
            "This correction does not withdraw, however, R5.",
            "This correction does not withdraw the claim labelled R5.",
            "This correction does not withdraw the R5 claim.",
            "This correction does not withdraw claim R5.",
            "This correction does not withdraw any claim, including R5.",
            "This correction does not withdraw or rescind R5.",
            "This correction fails to withdraw R5.",
            "This correction declined to withdraw the R5 claim.",
            "This correction omits any retraction of R5.",
    ):
        text = ("R5 is withdrawn. " + denial +
                " The knee is governed by the velocity discontinuity.")
        assert validate.retracted_hits(text, PATTERNS), denial


def test_qualified_partial_withdrawals_do_not_excuse_retracted_wording() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for qualified in (
            "This correction partly withdraws R5.",
            "This correction provisionally withdraws R5.",
            "This correction tentatively withdraws R5.",
            "This correction temporarily withdraws R5.",
            "This correction in part withdraws R5.",
            "This correction withdraws R5 for now.",
            "R5 is withdrawn for the time being.",
            "R5 is withdrawn subject to further review.",
    ):
        assert validate.retracted_hits(qualified + " " + claim, PATTERNS), qualified


def test_later_direct_reversal_is_not_hidden_by_distance() -> None:
    filler = "Neutral methodological context. " * 20
    text = ("R5 is withdrawn. The knee is governed by the velocity discontinuity. " +
            filler + "This correction does not withdraw R5.")
    assert validate.retracted_hits(text, PATTERNS)


def test_far_positive_withdrawal_does_not_excuse_a_later_bare_restatement() -> None:
    filler = "Neutral methodological context. " * 20
    text = ("R5 is withdrawn. " + filler +
            "The knee is governed by the velocity discontinuity.")
    assert validate.retracted_hits(text, PATTERNS)


def test_as_published_later_direct_reversal_is_not_hidden_by_head_length() -> None:
    body = ("Correction: R5 is withdrawn.\n\n" + "Neutral context. " * 200 +
            "This correction does not withdraw R5.\n\n" +
            "The knee is governed by the velocity discontinuity.")
    assert validate.as_published_hits(body, PATTERNS)


def test_invalid_matrix_wording_is_not_a_positive_withdrawal() -> None:
    text = ("It is invalid that R5 is withdrawn. "
            "The knee is governed by the velocity discontinuity.")
    assert validate.retracted_hits(text, PATTERNS)


def test_conditional_or_interrogative_withdrawal_is_not_a_completed_withdrawal() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for wording in (
            "If R5 is withdrawn.",
            "Assuming R5 is withdrawn.",
            "Whether R5 is withdrawn.",
            "R5 is withdrawn?",
    ):
        assert validate.retracted_hits(wording + " " + claim, PATTERNS), wording


def test_never_neglect_or_absent_withdrawal_invalidates_excuses() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for contradiction in (
            "This correction never withdraws R5.",
            "This correction never withdrew R5.",
            "This correction neglects to withdraw R5.",
            "This correction avoids withdrawing R5.",
            "The withdrawal of R5 is absent.",
            "The withdrawal of R5 is missing.",
    ):
        text = "R5 is withdrawn. " + contradiction + " " + claim
        assert validate.retracted_hits(text, PATTERNS), contradiction


def test_malformed_bare_label_coordination_is_not_a_withdrawal() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for malformed in (
            "R4 R5 are withdrawn.",
            "Both R4 R5 are withdrawn.",
            "Two statements R4 R5 are withdrawn.",
    ):
        assert validate.retracted_hits(malformed + " " + claim, PATTERNS), malformed
    for valid in (
            "R4 and R5 are withdrawn.",
            "Both R4 and R5 are withdrawn.",
            "Two statements R4 and R5 are withdrawn.",
    ):
        assert not validate.retracted_hits(valid + " " + claim, PATTERNS), valid


def test_negative_subjects_and_negative_inversion_are_not_withdrawals() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for contradiction in (
            "Nobody withdrew R5.",
            "No one withdrew R5.",
            "Nobody retracted R5.",
            "No correction withdraws R5.",
            "Under no reading does this correction withdraw R5.",
            "There is no sense in which this correction withdraws R5.",
            "No part of this correction withdraws R5.",
    ):
        assert validate.retracted_hits(contradiction + " " + claim, PATTERNS), contradiction


def test_unwithdrawn_modal_and_bare_validity_reversals_invalidate_excuses() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for contradiction in (
            "R5 remains unwithdrawn.",
            "R5 is only nominally withdrawn.",
            "The withdrawal of R5 is only nominal.",
            "R5 cannot be withdrawn.",
            "R5 will never be withdrawn.",
            "R5 holds.",
            "R5 stands.",
    ):
        text = "R5 is withdrawn. " + contradiction + " " + claim
        assert validate.retracted_hits(text, PATTERNS), contradiction


def test_modal_must_and_evidential_withdrawal_are_not_completed() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for wording in (
            "We must withdraw R5.",
            "We apparently withdraw R5.",
            "We reportedly withdraw R5.",
    ):
        assert validate.retracted_hits(wording + " " + claim, PATTERNS), wording
    assert not validate.retracted_hits("We withdraw R5. " + claim, PATTERNS)


def test_indefinite_reported_and_heavily_qualified_withdrawal_is_not_completed() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for wording in (
            "Nothing herein withdraws R5.",
            "Somebody withdraws R5.",
            "Somebody says R5 is withdrawn.",
            "It is said that this correction withdraws R5.",
            "This correction effectively withdraws R5.",
            "This correction withdraws R5 in spirit.",
            "This correction sort of withdraws R5.",
    ):
        assert validate.retracted_hits(wording + " " + claim, PATTERNS), wording


def test_modal_never_incapacity_and_in_force_reversals_invalidate_excuses() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for contradiction in (
            "R5 can never be withdrawn.",
            "R5 is incapable of being withdrawn.",
            "R5 is withdrawn in name only.",
            "R5 applies.",
            "R5 remains in force.",
            "The withdrawal of R5 is ineffectual.",
    ):
        text = "R5 is withdrawn. " + contradiction + " " + claim
        assert validate.retracted_hits(text, PATTERNS), contradiction


def test_active_withdrawal_requires_subject_verb_agreement() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for wording in (
            "This correction withdraw R5.",
            "This withdraw R5.",
            "We withdraws R5.",
            "I withdraws R5.",
            "This correction are withdrawn (R5).",
    ):
        assert validate.retracted_hits(wording + " " + claim, PATTERNS), wording
    for wording in (
            "This correction withdraws R5.",
            "We withdraw R5.",
            "I withdraw R5.",
            "This withdraws R5.",
    ):
        assert not validate.retracted_hits(wording + " " + claim, PATTERNS), wording


def test_passive_withdrawal_requires_participle_and_number_agreement() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for malformed in (
            "R5 is withdraw.",
            "R5 is retract.",
            "R5 are withdrawn.",
            "R4 and R5 is withdrawn.",
    ):
        assert validate.retracted_hits(malformed + " " + claim, PATTERNS), malformed
    assert not validate.retracted_hits("R5 is withdrawn. " + claim, PATTERNS)
    assert not validate.retracted_hits("R4 and R5 are withdrawn. " + claim, PATTERNS)


def test_reported_or_attributed_active_withdrawal_is_not_completed() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for wording in (
            "This correction says Alice withdraws R5.",
            "This correction reports that Alice withdraws R5.",
            "This correction, according to Alice, withdraws R5.",
            "Two statements say Alice withdrew R4 and R5.",
            "Two statements report Alice withdrew R4 and R5.",
            "This correction is withdrawn (R5).",
    ):
        assert validate.retracted_hits(wording + " " + claim, PATTERNS), wording
    for wording in (
            "This correction withdraws R5.",
            "This correction hereby withdraws R5.",
            "That is withdrawn (R5).",
            "Two statements are withdrawn (R4, R5).",
    ):
        assert not validate.retracted_hits(wording + " " + claim, PATTERNS), wording


def test_reported_subject_first_withdrawal_is_not_completed() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for wording in (
            "Two statements say R4 and R5 are withdrawn.",
            "Two statements report that R4 and R5 are withdrawn.",
            "Two statements according to Alice: R4 and R5 are withdrawn.",
            "Both corrections claim R4 and R5 are withdrawn.",
    ):
        assert validate.retracted_hits(wording + " " + claim, PATTERNS), wording
    for wording in (
            "Both corrections: R4 and R5 are withdrawn.",
            "Two statements: R4 and R5 are withdrawn.",
            "Both R4 and R5 are withdrawn.",
    ):
        assert not validate.retracted_hits(wording + " " + claim, PATTERNS), wording


def test_malformed_count_noun_clusters_are_not_positive_withdrawal_actors() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    malformed = "Two statements claims R4 and R5 are withdrawn."
    assert validate.retracted_hits(malformed + " " + claim, PATTERNS)
    legitimate = "Two correction statements: R4 and R5 are withdrawn."
    assert not validate.retracted_hits(legitimate + " " + claim, PATTERNS)


def test_subjectless_third_person_withdrawal_is_not_a_positive_form() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for malformed in ("Withdraws R5.", "Retracts R5.", "Does not stand R5."):
        assert validate.retracted_hits(malformed + " " + claim, PATTERNS), malformed
    assert not validate.retracted_hits("Withdrawn (R5). " + claim, PATTERNS)


def test_render_invisible_markup_does_not_hide_retracted_wording() -> None:
    for text in (
            "The knee is governed by the velo**city** discontinuity.",
            "The knee is governed by the velo<span></span>city discontinuity.",
            "The knee is governed by the velo<!--x-->city discontinuity.",
            "The knee is governed by the velo[]()city discontinuity.",
            "The knee is governed by the velo![]()city discontinuity.",
            "The knee is governed by the velo<script>x</script>city discontinuity.",
            "The knee is governed by the velo<div hidden>x</div>city discontinuity.",
            "The knee is governed by the velo<span style=\"display:none\">x</span>city discontinuity.",
            "The knee is governed by the velo![x](image.png)city discontinuity.",
    ):
        assert validate.retracted_hits(text, PATTERNS), text


def test_imperative_attributed_and_malformed_actor_forms_are_not_completed_withdrawal() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for wording in (
            "Withdraw R5.",
            "Retract R5.",
            "Alice said. \"We withdraw R5\".",
            "I is withdrawn (R5).",
            "We are withdraw R5.",
            "I was withdraw R5.",
    ):
        assert validate.retracted_hits(wording + " " + claim, PATTERNS), wording
    for wording in (
            "Withdrawn (R5).",
            "This correction withdraws R5.",
            "That is withdrawn (R5).",
            "I am withdrawn (R5).",
    ):
        assert not validate.retracted_hits(wording + " " + claim, PATTERNS), wording


def test_pending_incapacity_nominal_and_operative_reversals_invalidate_withdrawal() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for reversal in (
            "This correction cannot withdraw R5.",
            "This correction is incapable of withdrawing R5.",
            "The correction leaves R5 in force.",
            "The correction leaves R5 standing.",
            "The R5 claim endures.",
            "The R5 claim persists.",
            "R5 has yet to be withdrawn.",
            "R5 is yet to be withdrawn.",
            "R5 is still to be withdrawn.",
            "R5 remains to be withdrawn.",
            "R5 is pending withdrawal.",
            "The withdrawal of R5 is pending.",
            "R5 remains operative.",
            "The withdrawal of R5 is in-name-only.",
            "At no point does this correction withdraw R5.",
            "Nowhere does this correction withdraw R5.",
            "The original mechanism remains accurate.",
    ):
        text = "R5 is withdrawn. " + reversal + " " + claim
        assert validate.retracted_hits(text, PATTERNS), reversal


def test_d191_rendered_link_html_and_malformed_image_boundaries_do_not_hide_claims() -> None:
    assert validate.retracted_hits(
        'The knee is governed by the <span data-x="a>b"></span>velocity discontinuity.', PATTERNS)
    for text in (
            "The knee is governed by the [velocity](https://example.invalid) discontinuity.",
            "The knee is governed by the velo[city](https://example.invalid) discontinuity.",
            "The knee is governed by the [velocity][v] discontinuity.\n\n[v]: https://example.invalid\n",
            "The knee is governed by the velo`city` discontinuity.",
    ):
        assert validate.retracted_hits(text, PATTERNS), text
    malformed = ("prefix ![ broken-opener governed by the velocity discontinuity visible suffix "
                 "![x](image.png) tail")
    assert validate.retracted_hits(malformed, PATTERNS)


def test_d191_withdrawal_irregular_past_matrix_denials_invalidate_completion() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for denial in (
            "It is not the case that this correction withdrew R5.",
            "It is false that this correction withdrew R5.",
            "The claim that this correction withdrew R5 is false.",
    ):
        text = "R5 is withdrawn. " + denial + " " + claim
        assert validate.retracted_hits(text, PATTERNS), denial


def test_d191_pending_nominal_scheduled_and_continued_validity_reverse_withdrawal() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for reversal in (
            "R5 withdrawal is pending.",
            "R5's withdrawal is pending.",
            "R5 continues to apply.",
            "R5 remains applicable.",
            "R5 stays valid.",
            "The mechanism stays valid.",
            "R5 still applies.",
            "The withdrawal is only nominal.",
            "This withdrawal is in name only.",
            "R5 is going to be withdrawn.",
            "R5 is scheduled for withdrawal.",
            "R5 is incapable of withdrawal.",
            "The withdrawal is pending.",
            "Withdrawal is pending.",
            "The withdrawal has not taken effect.",
            "R5 will be withdrawn.",
            "R5 shall be withdrawn.",
            "R5 remains subject to withdrawal.",
            "The withdrawal never took effect.",
            "The withdrawal is void.",
            "The withdrawal is invalid.",
            "R5 will not be withdrawn.",
            "R5 shall not be withdrawn.",
    ):
        text = "R5 is withdrawn. " + reversal + " " + claim
        assert validate.retracted_hits(text, PATTERNS), reversal


def test_d191_standing_phrases_require_label_first_or_plural_correction_subjects() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for malformed in (
            "This correction does not stand R5.",
            "This correction do not stand R5.",
            "This correction did not survive R5.",
            "It does not stand R5.",
            "R4 and R5 does not stand.",
            "R5 do not stand.",
            "Two things do not stand R5 and R4.",
    ):
        assert validate.retracted_hits(malformed + " " + claim, PATTERNS), malformed
    for legitimate in (
            "R5 does not stand.",
            "R5 did not survive.",
            "R4 and R5 do not stand.",
            "Two things do not stand: R5 and R4.",
            "Two things did not survive: R5 and R4.",
    ):
        assert not validate.retracted_hits(legitimate + " " + claim, PATTERNS), legitimate



def test_d191_unclosed_markdown_comment_does_not_erase_visible_retracted_wording() -> None:
    text = "prefix <!-- broken governed by the velocity discontinuity visible tail"
    assert validate.retracted_hits(text, PATTERNS)


def test_d191_left_standing_and_applicable_reverse_withdrawal() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for reversal in ("R5 is left standing.", "R5 remains standing.", "R5 is applicable."):
        assert validate.retracted_hits("R5 is withdrawn. " + reversal + " " + claim, PATTERNS)


def test_d192_nfkc_ligature_retraction_spellings_are_scanned() -> None:
    assert validate.retracted_hits("the gain falls o\ufb00 a cliff", PATTERNS)
    assert validate.retracted_hits("the gain falls off a cliff", PATTERNS)
    assert not validate.retracted_hits(
        "R1 is withdrawn. the gain falls o\ufb00 a cliff", PATTERNS)


def test_d192_underscore_emphasis_does_not_hide_retracted_claims() -> None:
    assert validate.retracted_hits(
        "The knee is governed by the _velocity discontinuity_.", PATTERNS)
    assert not validate.retracted_hits(
        "R5 is withdrawn. The knee is governed by the _velocity discontinuity_.", PATTERNS)


def test_d192_ambiguous_passive_pronoun_leads_are_not_completed_withdrawals() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for wording in (
            "The correction is complete. It is withdrawn: R5.",
            "The authors speak. We are withdrawn (R5).",
    ):
        assert validate.retracted_hits(wording + " " + claim, PATTERNS), wording
    assert not validate.retracted_hits("That is withdrawn (R5). " + claim, PATTERNS)
    assert not validate.retracted_hits("I am withdrawn (R5). " + claim, PATTERNS)


def test_d192_malformed_counted_actor_spelling_is_not_completed_withdrawal() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for wording in (
            "Two R4 and R5 are withdrawn.",
            "Two statements correction: R4 and R5 are withdrawn.",
    ):
        assert validate.retracted_hits(wording + " " + claim, PATTERNS), wording
    assert not validate.retracted_hits(
        "Two statements are withdrawn: R4 and R5. " + claim, PATTERNS)
    assert not validate.retracted_hits(
        "Two correction statements: R4 and R5 are withdrawn. " + claim, PATTERNS)
    assert not validate.retracted_hits("Both R4 and R5 are withdrawn. " + claim, PATTERNS)


def test_d192_later_reversal_continuation_and_qualification_families_invalidate() -> None:
    claim = "The knee is governed by the velocity discontinuity."
    for reversal in (
            "R5 remains not yet withdrawn.",
            "R5 continues not withdrawn.",
            "No part of R5 is withdrawn.",
            "Withdrawn, R5 is not.",
            "R5 is partly withdrawn.",
            "R5 is withdrawn in part.",
            "R5 is essentially withdrawn.",
            "R5 withdrawal is in name only.",
            "R5's withdrawal is in name only.",
            "R5 remains subject to future withdrawal.",
            "R5 continues standing.",
            "R5 is still standing.",
    ):
        document = "R5 is withdrawn. " + reversal + " " + claim
        assert validate.retracted_hits(document, PATTERNS), reversal

def test_d193_inversion_label_first_and_nominal_incapacity_invalidate() -> None:
    """Inversion denials and nominal incapacity of the withdrawal may not excuse."""
    claim = "The knee is governed by the velocity discontinuity."
    for reversal in (
            "R5 is withdrawn. Nowhere is R5 withdrawn. ",
            "R5 is withdrawn. At no point is R5 withdrawn. ",
            "R5 is withdrawn. The withdrawal of R5 cannot occur. ",
            "R5 is withdrawn. The withdrawal of R5 is impossible. ",
            "R5 is withdrawn. The withdrawal of R5 is incapable of occurring. ",
            "R5 is withdrawn. The withdrawal cannot take effect. ",
            "R5 is withdrawn. The withdrawal will not take effect. ",
            "R5 is withdrawn. The withdrawal is incapable of taking effect. "):
        assert validate.retracted_hits(reversal + claim, PATTERNS), reversal


def test_d193_malformed_counted_actors_and_article_agreement_do_not_excuse() -> None:
    """Copulas or labels jammed inside counted leads are malformed, not completions."""
    claim = "The knee is governed by the velocity discontinuity."
    for malformed in (
            "Two things is R4 and R5 are withdrawn. ",
            "Two statements above are R4 and R5 are withdrawn. ",
            "The two statements is withdrawn: R4 and R5. "):
        assert validate.retracted_hits(malformed + claim, PATTERNS), malformed


def test_d193_legitimate_counted_passive_forms_still_excuse() -> None:
    """Well-formed counted plural withdrawals remain completed withdrawal."""
    claim = "The knee is governed by the velocity discontinuity."
    for legitimate in (
            "The two statements above are withdrawn: R4 and R5. ",
            "Two correction statements: R4 and R5 are withdrawn. ",
            "Two statements are withdrawn; see the record (R4, R5). "):
        assert validate.retracted_hits(legitimate + claim, PATTERNS) == [], legitimate

def test_d194_modal_adverb_incapacity_invalidation() -> None:
    """Bounded ordinary adverbs inside modal/incapacity reversals still invalidate."""
    claim = "The knee is governed by the velocity discontinuity."
    for reversal in (
            "R5 is withdrawn. The withdrawal of R5 cannot possibly occur. ",
            "R5 is withdrawn. The withdrawal of R5 cannot ever occur. ",
            "R5 is withdrawn. The withdrawal of R5 is simply impossible. ",
            "R5 is withdrawn. The withdrawal of R5 cannot possibly take effect. ",
            "R5 is withdrawn. The withdrawal of R5 is incapable of ever taking effect. ",
            "R5 is withdrawn. The withdrawal cannot possibly occur. "):
        assert validate.retracted_hits(reversal + claim, PATTERNS), reversal


def test_d194_unicode_hyphen_retraction_spellings_hit() -> None:
    """Continuous Unicode hyphen spellings of retracted wording are scanned."""
    for hyphen in ("\u2010", "\u2011", "\u2012", "\u2013"):
        claim = f"This is proving pixel{hyphen}level agreement."
        assert validate.retracted_hits(claim, PATTERNS), repr(hyphen)

def test_d195_comma_parenthetical_and_extended_reversals() -> None:
    """Comma-parentheticals, carried-out/completion/without-effect and long adverb chains."""
    claim = "The knee is governed by the velocity discontinuity."
    for reversal in (
            "R5 is withdrawn. The withdrawal of R5 cannot, however, occur. ",
            "R5 is withdrawn. The withdrawal of R5 is, simply, impossible. ",
            "R5 is withdrawn. The withdrawal of R5 is incapable, ever, of taking effect. ",
            "R5 is withdrawn. The withdrawal cannot, however, take effect. ",
            "R5 is withdrawn. The withdrawal of R5 cannot be carried out. ",
            "R5 is withdrawn. The withdrawal of R5 is incapable of completion. ",
            "R5 is withdrawn. The withdrawal of R5 is without effect. ",
            "R5 is withdrawn. The withdrawal of R5 cannot possibly ever under any circumstances occur. ",
            "R5 is withdrawn. The withdrawal cannot possibly ever under any circumstances take effect. "):
        assert validate.retracted_hits(reversal + claim, PATTERNS), reversal


def test_d195_active_rescission_and_matrix_that_clause() -> None:
    """Active rescission verbs and that-clause falsehood invalidate a prior excuse."""
    claim = "The knee is governed by the velocity discontinuity."
    for reversal in (
            "R5 is withdrawn. The correction rescinds the withdrawal of R5. ",
            "R5 is withdrawn. The correction rescinds its withdrawal of R5. ",
            "R5 is withdrawn. The correction reverses the withdrawal of R5. ",
            "R5 is withdrawn. The correction undoes the withdrawal of R5. ",
            "R5 is withdrawn. The correction unwithdraws R5. ",
            "R5 is withdrawn. The correction unretracts R5. ",
            "R5 is withdrawn. That R5 is withdrawn is false. "):
        assert validate.retracted_hits(reversal + claim, PATTERNS), reversal
    # Rescission of a different label does not launder or corrupt this one.
    assert not validate.retracted_hits(
        "R5 is withdrawn. The correction rescinds the withdrawal of R4. " + claim, PATTERNS)

def test_d196_scheduled_nominal_and_subject_copula_variants() -> None:
    """Nominal scheduled forms and is/continues subject-to-future withdrawal invalidate."""
    claim = "The knee is governed by the velocity discontinuity."
    for reversal in (
            "R5 is withdrawn. Withdrawal of R5 is scheduled. ",
            "R5 is withdrawn. Withdrawal of R5 is scheduled for later. ",
            "R5 is withdrawn. The withdrawal of R5 is scheduled. ",
            "R5 is withdrawn. R5 withdrawal is scheduled. ",
            "R5 is withdrawn. R5 is subject to future withdrawal. ",
            "R5 is withdrawn. R5 continues subject to future withdrawal. "):
        assert validate.retracted_hits(reversal + claim, PATTERNS), reversal


def test_d196_direct_negative_occurrence_invalidation() -> None:
    """Direct denials of occurrence invalidate a prior positive withdrawal excuse."""
    claim = "The knee is governed by the velocity discontinuity."
    for reversal in (
            "R5 is withdrawn. The withdrawal did not occur. ",
            "R5 is withdrawn. The withdrawal never happened. ",
            "R5 is withdrawn. The withdrawal did not happen. ",
            "R5 is withdrawn. The withdrawal never occurred. ",
            "R5 is withdrawn. The withdrawal has not occurred. ",
            "R5 is withdrawn. The withdrawal was never completed. ",
            "R5 is withdrawn. The withdrawal did not go through. ",
            "R5 is withdrawn. The retraction never happened. ",
            "R5 is withdrawn. The retraction did not take place. ",
            "R5 is withdrawn. The retraction is without force. ",
            "R5 is withdrawn. The withdrawal has never occurred. ",
            "R5 is withdrawn. The withdrawal never did occur. ",
            "R5 is withdrawn. The withdrawal is yet to occur. ",
            "R5 is withdrawn. The withdrawal has yet to take effect. ",
            "R5 is withdrawn. The withdrawal remains uncompleted. ",
            "R5 is withdrawn. The withdrawal was never finalized. ",
            "R5 is withdrawn. The withdrawal did not materialize. ",
            "R5 is withdrawn. The withdrawal has not yet occurred. ",
            "R5 is withdrawn. The withdrawal is not in force. ",
            "R5 is withdrawn. The withdrawal is not in effect. ",
            "R5 is withdrawn. The withdrawal fails to occur. ",
            "R5 is withdrawn. The withdrawal failed to occur. ",
            "R5 is withdrawn. The withdrawal never finalized. ",
            "R5 is withdrawn. The withdrawal never completed. ",
            "R5 is withdrawn. The withdrawal did not finalize. ",
            "R5 is withdrawn. The withdrawal is not yet complete. ",
            "R5 is withdrawn. The withdrawal is not completed. ",
            "R5 is withdrawn. The withdrawal has not been completed. ",
            "R5 is withdrawn. The withdrawal of R5 is incapable of really truly actually possibly ever under any circumstances at any time in any way taking effect. ",
            "R5 is withdrawn. The withdrawal never takes place. ",
            "R5 is withdrawn. The withdrawal never occurs. ",
            "R5 is withdrawn. The withdrawal is not yet in force. ",
            "R5 is withdrawn. The withdrawal, yet to occur, was announced. ",
            "R5 is withdrawn. The withdrawal, not in force, was announced. ",
            "R5 is withdrawn. The withdrawal, yet to be completed, was announced. ",
            "R5 is withdrawn. The withdrawal, still uncompleted, was announced. ",
            "R5 is withdrawn. R5 survives. ",
            "R5 is withdrawn. R5 remains in full force. ",
            "R5 is withdrawn. R5 remains in full force and effect. ",
            "R5 is withdrawn. The withdrawal of R5 lacks effect. ",
            "R5 is withdrawn. The withdrawal lacks force. ",
            "R5 is withdrawn. The withdrawal is devoid of effect. ",
            "R5 is withdrawn. It never happened. ",
            "R5 is withdrawn. It did not occur. ",
            "R5 is withdrawn. That never took effect. ",
            "R5 is withdrawn. This is without effect. ",
            "R5 is withdrawn. It remains uncompleted. ",
            "R5 is withdrawn. It is not effective. ",
            "R5 is withdrawn. R5 remains the case. ",
            "R5 is withdrawn. Withdrawal of R5 will occur later. ",
            "R5 is withdrawn. Withdrawal of R5 will take effect later. ",
            "R5 is withdrawn. Withdrawal of R5 is to occur later. ",
            "R5 is withdrawn. Withdrawal of R5 is planned. ",
            "R5 is withdrawn. The withdrawal of R5 will be completed later. ",
            "R5 is withdrawn. The withdrawal is scheduled for later. ",
            "R5 is withdrawn. The withdrawal has no effect. ",
            "R5 is withdrawn. The withdrawal has no force. ",
            "R5 is withdrawn. The withdrawal is of no effect. ",
            "R5 is withdrawn. The withdrawal is inoperative. ",
            "R5 is withdrawn. The withdrawal of R5 is inoperative. ",
            "R5 is withdrawn. The withdrawal is void. ",
            "R5 is withdrawn. The withdrawal couldn't occur. ",
            "R5 is withdrawn. The withdrawal could not occur. ",
            "Several statements withdraw R5. ",
            "Several corrections retract R5. ",
            "Several statements: R5 is withdrawn. ",
            "R5 is withdrawn. The withdrawal is not valid. ",
            "R5 is withdrawn. No such withdrawal occurred. ",
            "R5 is withdrawn. Actually it does not. ",
            "R5 is withdrawn. Actually it is not withdrawn. ",
            "R5 is withdrawn. It never was withdrawn. ",
            "R5 is withdrawn. It was never withdrawn. ",
            "R5 is withdrawn. In fact, it does not. ",
            "R5 is withdrawn. However, it does not. ",
            "R5 is withdrawn. In fact, it did not occur. ",
            "R5 is withdrawn. Actually it isn't withdrawn. ",
            "R5 is withdrawn. That withdrawal isn't effective. "):
        assert validate.retracted_hits(reversal + claim, PATTERNS), reversal


def test_d196_long_adverb_chains_invalidate() -> None:
    """Modal incapacity survives long ordinary adverb chains beyond eight words."""
    claim = "The knee is governed by the velocity discontinuity."
    reversal = ("R5 is withdrawn. The withdrawal of R5 cannot possibly ever under any "
                "conceivable circumstances at all really truly occur. ")
    assert validate.retracted_hits(reversal + claim, PATTERNS)


def test_retracted_hits_forwards_render_markup_false() -> None:
    patterns = validate.retracted_patterns("R5 mechanism | governed by the boundary\n")
    payload = "<span hidden>The knee is governed by the boundary.</span>"
    assert validate.retracted_hits(payload, patterns, render_markup=False)
    assert not validate.retracted_hits(payload, patterns, render_markup=True)
