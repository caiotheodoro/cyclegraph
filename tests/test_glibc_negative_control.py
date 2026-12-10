"""Container-free fail-closed test for the host-conditional glibc negative control."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_glibc_negative_control_refuses_outside_the_canonical_container() -> None:
    result = subprocess.run(
        [sys.executable, "scripts/check_glibc_negative_control.py"],
        cwd=ROOT, check=False, capture_output=True, text=True)
    assert result.returncode == 2
    payload = json.loads(result.stdout)
    assert payload["status"] == "refused"
    assert payload["reason"] == "not the canonical pinned container/runtime"
    assert payload["mismatches"]
