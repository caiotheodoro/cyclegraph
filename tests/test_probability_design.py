"""Synthetic validation of the pre-corpus probability design correction."""

from __future__ import annotations

import json
import random
import subprocess
import sys
from pathlib import Path

import pytest

from cyclegraph.corpus.manifest import MetadataRow
from cyclegraph.corpus.probability import (
    InfeasibleProbabilityDesign,
    arm_a_allocation,
    arm_b_design_status,
    iterative_capped_largest_remainder,
    normalized_weights,
    sample_arm_a,
    weighted_quantile,
)
from cyclegraph.models import IDENTIFIER

ROOT = Path(__file__).resolve().parent.parent


def rows_for(clips: list[int]) -> list[MetadataRow]:
    return [
        MetadataRow(
            factory_id=f"sf{w // 3}", worker_id=f"sw{w}", clip_index=c,
            shard="synthetic.tar", byte_start=1, byte_end=2, duration_s=90.0,
            fps=30.0, width=1920, height=1080, codec="h265")
        for w, n in enumerate(clips) for c in range(n)
    ]


def test_every_eligible_worker_and_clip_has_positive_exact_inclusion_probability() -> None:
    rows = rows_for([1, 2, 3, 10, 30, 2])
    allocation, draw = sample_arm_a(rows, total_clips=12, seed=777)
    assert sum(w.allocated_clips for w in allocation.workers) == 12
    assert all(1 <= w.allocated_clips <= w.frame_clips for w in allocation.workers)
    assert len(draw) == 12
    assert all(0.0 < r.inclusion_probability <= 1.0 for r in draw)
    assert all(abs(r.inclusion_probability * r.design_weight - 1.0) < 1e-12 for r in draw)
    assert allocation.audit(arm="A", corpus_rev="synthetic")["zero_inclusion_probability_units"] == 0


def test_the_allocation_is_byte_reproducible_regardless_of_input_order() -> None:
    rows = rows_for([1, 2, 4, 9, 12, 30])
    shuffled = list(rows)
    random.Random(4).shuffle(shuffled)
    first, draw_one = sample_arm_a(rows, total_clips=14, seed=777)
    second, draw_two = sample_arm_a(shuffled, total_clips=14, seed=777)
    assert first.allocation_sha256 == second.allocation_sha256
    assert [(r.row.factory_id, r.row.worker_id, r.row.clip_index) for r in draw_one] == [
        (r.row.factory_id, r.row.worker_id, r.row.clip_index) for r in draw_two]


def test_capped_largest_remainder_redistributes_exactly_after_caps_bind() -> None:
    got = iterative_capped_largest_remainder(10, {"a": 10, "b": 1, "c": 1}, seed=777)
    assert sum(got.values()) == 10
    assert got == {"a": 8, "b": 1, "c": 1}


def test_remainder_seats_are_awarded_one_per_stratum_before_recursion() -> None:
    got = iterative_capped_largest_remainder(10, {x: 100 for x in "abcd"}, seed=777)
    assert sum(got.values()) == 10
    assert sorted(got.values()) == [2, 2, 3, 3]


def test_positive_worker_coverage_shortfall_is_terminal_infeasible() -> None:
    rows = rows_for([2, 2, 2, 2])
    with pytest.raises(InfeasibleProbabilityDesign, match="positive inclusion"):
        arm_a_allocation(rows, total_clips=7)


def test_the_public_audit_has_no_identifier_or_per_worker_allocation() -> None:
    rows = rows_for([3, 8, 20, 2, 4, 9])
    allocation, _draw = sample_arm_a(rows, total_clips=15, seed=777)
    audit = json.dumps(allocation.audit(arm="A", corpus_rev="synthetic"), sort_keys=True)
    assert not IDENTIFIER.search(audit)
    assert "sf" not in audit and "sw" not in audit
    assert "allocations" not in audit


def test_arm_b_is_not_upgraded_to_probability_inference() -> None:
    status = arm_b_design_status()
    assert status["status"] == "MEASURED_DRAW_ONLY"
    assert status["finite_release_inverse_probability_inference"] is False
    assert status["h4_h5_status"] == "UNTESTED_ARM_B"


def test_weighted_quantile_uses_weights_not_row_counts() -> None:
    assert weighted_quantile([1.0, 2.0, 9.0], [8.0, 1.0, 1.0], 0.5) == 1.0
    assert weighted_quantile([1.0, 2.0, 9.0], [1.0, 1.0, 8.0], 0.5) == 9.0


def test_normalized_weights_sum_to_one() -> None:
    rows = rows_for([2, 3, 5])
    _allocation, draw = sample_arm_a(rows, total_clips=7, seed=777)
    assert abs(sum(normalized_weights(draw)) - 1.0) < 1e-12


def test_the_validation_script_writes_an_aggregate_only_passing_audit(tmp_path: Path) -> None:
    out = tmp_path / "audit.json"
    proc = subprocess.run(
        [sys.executable, "scripts/validate_probability_design.py", "--out", str(out)],
        cwd=ROOT, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
    record_text = out.read_text()
    record = json.loads(record_text)
    assert record["status"] == "PASS"
    assert record["probabilities_computable"] is True
    assert record["exact_probability_product_identity"] is True
    assert record["provenance"]["corpus_exposure_values_read"] == 0
    assert not IDENTIFIER.search(record_text)
