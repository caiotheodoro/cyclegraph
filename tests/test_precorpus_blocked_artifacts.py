"""Blocked validation artifacts preserve terminal infeasible states and provenance."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from cyclegraph.models import IDENTIFIER

ROOT = Path(__file__).resolve().parent.parent


def test_the_blocked_artifact_writer_creates_only_infeasible_human_label_gates(tmp_path: Path) -> None:
    proc = subprocess.run(
        [sys.executable, "scripts/write_precorpus_blocked_artifacts.py", "--out-dir", str(tmp_path)],
        cwd=ROOT, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
    h1a = json.loads((tmp_path / "h1a_independent_validation.json").read_text())
    construct = json.loads((tmp_path / "construct_validation.json").read_text())
    freeze = json.loads((tmp_path / "precorpus_validation_freeze.json").read_text())
    assert h1a["status"] == "INFEASIBLE"
    assert h1a["statistics"] is None and h1a["private_evidence_commitment"] is None
    assert h1a["registered_h1a_interchangeability_claimed"] is False
    assert construct["status"] == "CONSTRUCT_VALIDATION_INFEASIBLE"
    assert construct["public_kitchen_labels_accepted_as_substitute"] is False
    assert freeze["registered_preregistration_changed"] is False
    assert freeze["posthoc_estimators_only"] == ["H4M", "H5M"]
    for path in tmp_path.glob("*.json"):
        assert not IDENTIFIER.search(path.read_text())


def test_the_committed_blocked_artifacts_do_not_fabricate_validation() -> None:
    h1a = json.loads((ROOT / "results" / "h1a_independent_validation.json").read_text())
    construct = json.loads((ROOT / "results" / "construct_validation.json").read_text())
    assert h1a["status"] == "INFEASIBLE"
    assert construct["status"] == "CONSTRUCT_VALIDATION_INFEASIBLE"
    assert h1a["provenance"]["paid_labels_or_apis_used"] == 0
    assert construct["provenance"]["private_data_inspected"] == 0


def test_validate_exposes_the_designfix_artifact_gate() -> None:
    source = (ROOT / "scripts" / "validate.py").read_text()
    assert "precorpus-designfix-artifacts" in source
    assert "joint_correct_decision_rate" in source
    assert "private-evidence commitment" in source
