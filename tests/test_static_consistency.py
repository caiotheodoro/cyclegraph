"""Static consistency regressions for evidence already in the tree.

These gates do not create outcomes. They fail when orientation/provenance prose drifts back
into contradictions that committed artifacts and governance entries already resolve, and the
mutation cases prove each predicate can fail on a copy rather than merely inspecting nothing.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def _read(relative: str) -> str:
    return (ROOT / relative).read_text()


def _contracts_defects(models_text: str, contracts_text: str) -> list[str]:
    defects: list[str] = []
    declared = re.search(r'^CONTRACTS_REV = "([^"]+)"', models_text, re.M)
    if declared is None:
        return ["models.py does not declare CONTRACTS_REV"]
    rows = re.findall(r"^\| `(contracts/v\d+(?:\.\d+)?)` \|", contracts_text, re.M)
    if not rows:
        return ["CONTRACTS.md changelog carries no contracts revision rows"]
    latest = rows[-1]
    header = re.search(r"`(contracts/v\d+(?:\.\d+)?)`", contracts_text)
    if header is None:
        defects.append("CONTRACTS.md header names no contracts revision")
    elif header.group(1) != latest:
        defects.append(
            f"CONTRACTS.md header is {header.group(1)} but the changelog's latest row is {latest}")
    if declared.group(1) != latest:
        defects.append(
            f"CONTRACTS_REV is {declared.group(1)} but the changelog's latest row is {latest}")
    if latest == "contracts/v1.6":
        for needle in (
            'estimand: Literal["measured_draw"]',
            'interval_type: Literal["within_draw_resampling"]',
        ):
            if needle not in models_text:
                defects.append(f"models.py declares {latest} without schema field {needle}")
    return defects


def _handoff_defects(handoff_text: str) -> list[str]:
    if re.search(r"\b\d+(?:,\d{3})* tests\b", handoff_text):
        return ["HANDOFF transcribes a fragile test count"]
    if "no test count is transcribed here" not in handoff_text:
        return ["HANDOFF does not use the dynamic test-suite wording"]
    return []


def _paper_defects(paper_text: str) -> list[str]:
    defects: list[str] = []
    sparse_result_cited = "results/flow\\_gain\\_sparse.json" in paper_text
    stale_limitation = (
        "sparse and global-matching methods untested" in paper_text
        or re.search(r"sparse point trackers[^\n]*\n?[^\n]*untested", paper_text) is not None
    )
    if sparse_result_cited and stale_limitation:
        defects.append("paper calls the measured sparse arm untested while citing its result")
    if "global-matching and depth-aware methods untested" not in paper_text:
        defects.append("paper limitation no longer names the actually untested method families")
    if "not evidence that sparse tracking fails on real video" not in paper_text:
        defects.append("paper overreads the synthetic sparse-arm result")
    return defects


def _readme_paper_defects(readme_text: str, paper_text: str) -> list[str]:
    defects: list[str] = []
    sparse_result_cited = "results/flow\\_gain\\_sparse.json" in paper_text
    conflates_deposit_with_source = re.search(
        r"paper does not cite\s+them and was not rebuilt", readme_text) is not None
    if sparse_result_cited and conflates_deposit_with_source:
        defects.append("README says the paper does not cite the post hoc sparse artifact")
    for needle in (
        "deposited v2.0 paper",
        "The deposited\n  PDF was not rebuilt",
        "in-tree working revision",
        "cites `results/flow_gain_sparse.json`",
    ):
        if needle not in readme_text:
            defects.append(f"README post hoc artifact note lacks {needle!r}")
    return defects


def _stakes_visibility_defects(
        artifact: dict[str, Any], readme_text: str, reproduce_text: str, semantic_text: str) -> list[str]:
    defects: list[str] = []
    if artifact.get("status") != "complete_arithmetic":
        defects.append("stakes artifact is not visibly complete_arithmetic")
    if artifact.get("complete") is not True:
        defects.append("stakes artifact does not carry complete: true")
    if artifact.get("blocking_inputs") != []:
        defects.append("complete stakes artifact still names blocking inputs")
    for needle in (
        "## Who uses this answer, and what a wrong one costs",
        "days away from work",
        "Both hazard ratios' 95% intervals include 1",
        "not priced",
    ):
        if needle not in readme_text:
            defects.append(f"README does not visibly carry the complete stakes section: {needle!r}")
    for needle in (
        "This section is deliberately incomplete while one primary source is blocked",
        "No days-away number is printed",
        "blocked partial artifact rather than the complete issue #17 outcome",
    ):
        if needle in readme_text:
            defects.append(f"README still represents completed stakes as blocked: {needle!r}")
    hook = '"scripts/stakes.py", "--check"'
    if hook not in reproduce_text:
        defects.append("exact reproduction driver lacks the read-only stakes check hook")
    if hook not in semantic_text:
        defects.append("semantic reproduction driver lacks the read-only stakes check hook")
    for name, source in (("reproduce.py", reproduce_text), ("replicate_semantic.py", semantic_text)):
        for line in source.splitlines():
            if "stakes.py" in line and not line.lstrip().startswith("#"):
                if "--check" not in line and "never" not in line and "hook" not in line:
                    defects.append(f"{name} can invoke stakes.py without --check")
    return defects


def test_static_consistency_surfaces_have_no_known_contradiction() -> None:
    defects: list[str] = []
    defects += _contracts_defects(_read("src/cyclegraph/models.py"), _read("CONTRACTS.md"))
    defects += _handoff_defects(_read("docs/HANDOFF.md"))
    paper = _read("paper/cyclegraph.tex")
    readme = _read("README.md")
    defects += _paper_defects(paper)
    defects += _readme_paper_defects(readme, paper)
    artifact = json.loads(_read("results/stakes.json"))
    assert isinstance(artifact, dict)
    defects += _stakes_visibility_defects(
        artifact, readme, _read("scripts/reproduce.py"), _read("scripts/replicate_semantic.py"))
    assert defects == []


def test_mutation_stale_contract_revision_marker_fails_closed() -> None:
    models = _read("src/cyclegraph/models.py").replace(
        'CONTRACTS_REV = "contracts/v1.6"', 'CONTRACTS_REV = "contracts/v1.5"')
    defects = _contracts_defects(models, _read("CONTRACTS.md"))
    assert any("CONTRACTS_REV" in defect for defect in defects)


def test_mutation_stale_contracts_header_fails_closed() -> None:
    contracts = _read("CONTRACTS.md").replace("`contracts/v1.6`.", "`contracts/v1.5`.", 1)
    defects = _contracts_defects(_read("src/cyclegraph/models.py"), contracts)
    assert any("CONTRACTS.md header" in defect for defect in defects)


def test_mutation_stale_handoff_test_count_fails_closed() -> None:
    handoff = _read("docs/HANDOFF.md") + "\n482 tests\n"
    assert _handoff_defects(handoff) == ["HANDOFF transcribes a fragile test count"]


def test_mutation_stale_sparse_untested_claim_fails_closed() -> None:
    paper = _read("paper/cyclegraph.tex").replace(
        "global-matching and depth-aware methods untested",
        "sparse and global-matching methods untested")
    assert any("measured sparse arm untested" in defect for defect in _paper_defects(paper))


def test_mutation_readme_conflation_of_deposited_and_in_tree_paper_fails_closed() -> None:
    readme = _read("README.md") + "\nthe paper does not cite\n  them and was not rebuilt\n"
    defects = _readme_paper_defects(readme, _read("paper/cyclegraph.tex"))
    assert any("does not cite" in defect for defect in defects)


def test_mutation_incomplete_stakes_or_missing_hook_fails_closed() -> None:
    artifact = json.loads(_read("results/stakes.json"))
    assert isinstance(artifact, dict)
    incomplete = dict(artifact)
    incomplete["status"] = "blocked_external_input"
    incomplete["complete"] = False
    incomplete["blocking_inputs"] = ["cts_median_days_away"]
    defects = _stakes_visibility_defects(
        incomplete, _read("README.md"), _read("scripts/reproduce.py"),
        _read("scripts/replicate_semantic.py"))
    assert any("complete_arithmetic" in defect for defect in defects)
    assert any("complete: true" in defect for defect in defects)
    assert any("blocking inputs" in defect for defect in defects)

    without_hook = _read("scripts/reproduce.py").replace(
        '[py, "scripts/stakes.py", "--check"]', "")
    defects = _stakes_visibility_defects(
        artifact, _read("README.md"), without_hook, _read("scripts/replicate_semantic.py"))
    assert any("exact reproduction driver" in defect for defect in defects)
