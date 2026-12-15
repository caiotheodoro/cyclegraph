"""`results/flow_gain_seed_intervals.json`: seed-bootstrap intervals, held to their source."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import measure_flow_gain_seeds as seeds_script  # noqa: E402
import canonical_numeric_runtime as canonical_runtime  # noqa: E402
from canonical_numeric_runtime import CANONICAL_CONTAINER, CANONICAL_ENV  # noqa: E402
import summarise_seed_intervals as si  # noqa: E402


def test_the_committed_intervals_are_what_the_seeds_artifact_regenerates() -> None:
    assert si.main(["--check"]) == 0


def test_every_interval_contains_its_mean_and_sits_inside_the_seed_range() -> None:
    doc = json.loads((ROOT / "results" / "flow_gain_seed_intervals.json").read_text())
    source = json.loads((ROOT / si.SOURCE).read_text())
    assert doc["post_hoc"] is True and doc["level"] == 0.95
    assert doc["unit_of_resampling"] == "texture seed"
    for name, arm in doc["arms"].items():
        for q in si.QUANTITIES:
            entry = arm[q]
            assert entry["n"] + entry["n_seeds_without"] == arm["n_seeds"], (name, q)
            if entry["ci"] is None:
                continue
            lo, hi = entry["ci"]
            assert entry["min"] <= lo <= entry["mean"] <= hi <= entry["max"], (name, q)
    # The mean beside each interval is the mean the seeds artifact already publishes.
    fine = source["farneback_fine_960"]["half_crossing_px"]["mean"]
    assert abs(doc["arms"]["farneback_fine_960"]["half_crossing_px"]["mean"] - fine) < 1e-3


def test_skipping_the_raft_arm_keeps_the_one_already_on_disk(tmp_path: Path) -> None:
    """`--raft-seeds 0` is a measurement-script development path. It used to rewrite the file without
    its `raft` key, after which `scripts/export_paper_tables.py --check` died on a KeyError."""
    out = tmp_path / "seeds.json"
    out.write_text(json.dumps({"raft": {"seeds": [0, 1, 11], "by_width": {}}}))
    payload: dict[str, object] = {"farneback_by_width": {}}
    assert seeds_script._carry_over_raft(payload, out) == 3
    assert payload["raft"] == {"seeds": [0, 1, 11], "by_width": {}}

    measured: dict[str, object] = {"raft": {"seeds": [0]}}
    assert seeds_script._carry_over_raft(measured, out) == 0
    assert measured["raft"] == {"seeds": [0]}, "a freshly measured arm is never overwritten"

    assert seeds_script._carry_over_raft({}, tmp_path / "absent.json") == 0
    no_raft = tmp_path / "no_raft.json"
    no_raft.write_text("{}")
    fresh: dict[str, object] = {}
    assert seeds_script._carry_over_raft(fresh, no_raft) == 0 and "raft" not in fresh


def test_the_seeds_script_itself_keeps_the_raft_arm_when_it_is_skipped(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The helper above is tested; this is its wiring. Replacing the `_carry_over_raft` call
    in `main` with `0` used to pass the suite (D087). The estimator sweep is stubbed, so this
    runs `main` end to end in milliseconds and renders nothing."""
    previous = {"estimator": "raft-small", "seeds": [0, 1, 11], "by_width": {"960": {"x": 1}}}
    out = tmp_path / "seeds.json"
    out.write_text(json.dumps({"seeds": [0], "raft": previous}))

    def stub_arm(estimator: object, width: int, translations: tuple[float, ...],
                 seeds: list[int]) -> dict[str, object]:
        return {"stub": True, "width": width, "n_seeds": len(seeds)}

    def no_torch() -> object:
        raise AssertionError("--raft-seeds 0 must not load a RAFT model")

    for name, value in CANONICAL_ENV.items():
        monkeypatch.setenv(name, value)
    marker = tmp_path / "canonical-container.json"
    marker.write_text(json.dumps(CANONICAL_CONTAINER))
    monkeypatch.setattr(canonical_runtime, "CANONICAL_CONTAINER_FILE", marker)
    monkeypatch.setattr(canonical_runtime, "canonical_container_runtime_corroboration",
                         lambda: {"mismatches": []})
    monkeypatch.setattr(seeds_script, "canonical_cpu_mismatches", lambda: [])
    monkeypatch.setattr(seeds_script, "ROOT", tmp_path)
    monkeypatch.setattr(seeds_script, "_arm", stub_arm)
    monkeypatch.setattr(seeds_script, "_load_raft_cpu", no_torch)
    # This test isolates the carry-over wiring. The real probe gate is covered in
    # test_numeric_probes.py and cannot run inside this already-started host Python process:
    # glibc IFUNC selection is a process-start input, so monkeypatching GLIBC_TUNABLES now
    # cannot turn this process into the canonical numerical runtime. Host OpenCV backends
    # may likewise refuse the canonical one-thread readback (observed on macOS); the
    # production readback stays in `measure_flow_gain_seeds` and is asserted textually by
    # the reproduction contract tests.
    monkeypatch.setattr(cv2, "setNumThreads", lambda threads: None)
    monkeypatch.setattr(cv2, "getNumThreads", lambda: 1)
    probe_manifest = {"contract_path": "stub", "contract_sha256": "0" * 64,
                      "schema_version": 1, "probes": {}}
    monkeypatch.setattr(
        seeds_script, "verify_non_torch_probes", lambda root=None: probe_manifest)

    assert seeds_script.main(["--seeds", "2", "--raft-seeds", "0", "--out", "seeds.json"]) == 0
    written = json.loads(out.read_text())
    assert written["raft"] == previous, "a skipped arm is not a deleted arm"
    # The Farneback arms were rewritten by this run, not carried over with the file.
    assert written["seeds"] == [0, 1]
    assert written["farneback_fine_960"] == {"stub": True, "width": 960, "n_seeds": 2}

    # With nothing on disk there is nothing to keep, and the script does not invent an arm.
    assert seeds_script.main(["--seeds", "1", "--raft-seeds", "0", "--out", "fresh.json"]) == 0
    assert "raft" not in json.loads((tmp_path / "fresh.json").read_text())
