"""Regression gates for the diagnostic numerical-mechanism matrix."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import probe_numeric_mechanisms as mechanisms  # noqa: E402


def test_mechanism_worker_smoke_executes_digest_path_without_torch() -> None:
    """The worker is compiled as a whole, then exercises its digest namespace cheaply.

    torch is deliberately absent from the dependency-light validation environment, so the
    worker exits before the torch import in this smoke mode. The full numerical matrix is
    container evidence; this gate exists so a missing worker import cannot again make the
    matrix impossible while the portable suite stays green.
    """
    env = os.environ.copy()
    env["CYCLEGRAPH_MECHANISM_SMOKE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-c", mechanisms.WORKER],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout.strip().splitlines()[-1])
    assert isinstance(payload.get("digest_smoke"), str)
    assert len(payload["digest_smoke"]) == 64


def test_mechanism_worker_has_no_statically_undefined_names(tmp_path: Path) -> None:
    """Lint the extracted worker for F821; a string worker is invisible to the repo lint gate."""
    worker_path = tmp_path / "mechanism_worker.py"
    worker_path.write_text(mechanisms.WORKER)
    proc = subprocess.run(
        [sys.executable, "-m", "ruff", "check", "--select", "F821", str(worker_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_mechanism_matrix_declares_each_negative_control_and_fails_on_worker_error() -> None:
    for variant in (
            "wrong_onednn_isa",
            "mkl_control_removed",
            "mkl_control_wrong",
            "aten_capability_wrong",
            "opencv_dispatch_uncontrolled"):
        assert variant in mechanisms.VARIANTS
    source = (ROOT / "scripts" / "probe_numeric_mechanisms.py").read_text()
    assert '"fail" if any("error" in row for row in rows.values()) else "pass"' in source
