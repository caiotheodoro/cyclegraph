"""`results/flow_gain_sparse.json` and the script that writes it (`docs/DECISIONS.md` D086).

The artifact is post hoc. These check that its verdict is the fixed rule applied to its own
rows, that one arm regenerates from the committed code, and that the abstention path exists.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import measure_flow_gain_sparse as sparse  # noqa: E402

DOC: dict[str, Any] = json.loads((ROOT / "results" / "flow_gain_sparse.json").read_text())


def test_the_artifact_is_labelled_post_hoc_and_has_twenty_seeds_per_arm() -> None:
    assert DOC["post_hoc"] is True and DOC["decision"].endswith("D086")
    assert set(DOC["arms"]) == set(sparse.arms())
    for arm in DOC["arms"].values():
        assert [s["seed"] for s in arm["per_seed"]] == list(range(20))
        assert all(len(s["gains"]) == 9 for s in arm["per_seed"])


def test_the_farneback_reference_arm_is_the_published_one() -> None:
    """If the reference differs, the sparse arms ran a different sweep from the paper's. It
    is held to one unit in the last stored digit, because that much was observed between
    machines, and what the artifact says about the difference is recomputed here."""
    published = json.loads((ROOT / "results" / "flow_gain_seeds.json").read_text())
    theirs = {s["seed"]: s["gains"] for s in published["farneback_by_width"]["960"]["per_seed"]}
    differing = 0
    for row in DOC["arms"]["farneback"]["per_seed"]:
        assert row["gains"] == pytest.approx(theirs[row["seed"]],
                                             abs=sparse.REFERENCE_TOLERANCE)
        differing += sum(a != b for a, b in zip(row["gains"], theirs[row["seed"]], strict=True))
    assert DOC["farneback_reference"]["values_compared"] == 180
    assert DOC["farneback_reference"]["values_differing"] == differing
    assert DOC["farneback_reference"]["within_tolerance"] is True


def test_the_reference_check_refuses_a_different_sweep() -> None:
    published = json.loads((ROOT / "results" / "flow_gain_seeds.json").read_text())
    rows = [{"seed": s["seed"], "gains": list(s["gains"])}
            for s in published["farneback_by_width"]["960"]["per_seed"]]
    assert sparse._check_reference(rows)["values_differing"] == 0
    rows[4]["gains"][3] += 0.001
    report = sparse._check_reference(rows)
    assert report["within_tolerance"] is False and report["values_differing"] == 1


def test_the_verdict_is_the_fixed_rule_applied_to_the_rows() -> None:
    assert sparse.verdict(DOC["arms"]) == DOC["verdict"]
    assert DOC["verdict"]["label"] in ("collapses", "candidate", "mixed")


def test_the_summary_columns_recompute_from_the_per_seed_rows() -> None:
    for name, arm in DOC["arms"].items():
        rows = [{**s, "displacements_px": [c["hand_displacement_px"]
                                           for c in arm["by_displacement"]]}
                for s in arm["per_seed"]]
        assert sparse.summarise(rows) == arm["by_displacement"], name


def _rule_payload(gains_by_seed: list[list[float | None]]) -> dict[str, Any]:
    rows = [{"seed": i, "gains": g, "displacements_px": list(range(9))}
            for i, g in enumerate(gains_by_seed)]
    return {"by_displacement": sparse.summarise(rows), "per_seed": rows}


def test_the_rule_reaches_each_of_its_three_labels() -> None:
    """Synthetic rows, so the rule is tested apart from whatever the measurement said."""
    good: list[float | None] = [1.0] * 9
    bad: list[float | None] = [1.0, 1.0, 1.0, 0.3, 0.2, 0.2, 0.2, 0.2, 0.2]
    abstains: list[float | None] = [1.0, 1.0, 1.0, 1.0, None, None, 0.2, 0.2, 0.2]

    def label(rows: list[list[float | None]]) -> str:
        arms = {name: _rule_payload(rows) for name in sparse.KLT_ARMS}
        out: str = sparse.verdict(arms)["label"]
        return out

    assert label([bad] * 20) == "collapses"
    assert label([good] * 20) == "candidate"
    assert label([good] * 18 + [bad] * 2) == "candidate"
    assert label([good] * 12 + [bad] * 8) == "mixed"
    # An arm that abstains everywhere at 45 px has no mean there. That is neither a collapse
    # nor a candidate: abstaining is not tracking.
    assert label([abstains] * 20) == "mixed"


def test_one_seed_of_one_sparse_arm_regenerates() -> None:
    """Seed 3 of the forward-backward arm, re-rendered and re-tracked. Below the dense knee the
    gains are stable to the third decimal; past it they depend on which corners survive, so
    the whole row is held only on the OpenCV build that wrote the artifact."""
    row = sparse.seed_row(sparse.arms()["klt_w21_l4_fb"], 3)
    committed = DOC["arms"]["klt_w21_l4_fb"]["per_seed"][3]["gains"]
    assert row["gains"][:3] == pytest.approx(committed[:3], abs=0.02)
    if cv2.__version__ == DOC["opencv_version"] and np.__version__ == DOC["numpy_version"]:
        assert row["gains"] == committed


def test_a_tracker_with_too_few_points_abstains_rather_than_reporting() -> None:
    """A flat frame has no corners. None is the loud failure; a made-up vector would be the
    silent one."""
    flat = np.full((540, 960), 128, dtype=np.uint8)
    assert sparse.make_klt(21, 4, True)(flat, flat) is None
