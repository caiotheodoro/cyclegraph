"""The seeded stratified main draw (`docs/DECISIONS.md` D088).

Every manifest here is synthetic. Its shape is the corpus's published one (85 factories,
about 2,140 workers); its clip counts and durations are invented.
"""

from __future__ import annotations

import json
import random
import re
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import draw_sample  # noqa: E402

from cyclegraph.corpus.draw import (  # noqa: E402
    Allocation,
    DRAW_SEED,
    REGISTERED_N,
    allocate,
    stratified_draw,
)
from cyclegraph.corpus.manifest import MetadataRow  # noqa: E402
from cyclegraph.models import IDENTIFIER  # noqa: E402


def synthetic_manifest(*, factories: int = 85, seed: int = 1, clips_scale: float = 1.0,
                       short_every: int = 0) -> list[MetadataRow]:
    """Unbalanced on purpose: 2 to 111 workers per factory, 1 to ~180 clips per worker."""
    rng = random.Random(seed)
    rows: list[MetadataRow] = []
    for f in range(1, factories + 1):
        for w in range(1, rng.choice((2, 5, 12, 25, 40, 111)) + 1):
            for c in range(max(1, int(rng.lognormvariate(4.0, 0.8) * clips_scale))):
                short = short_every and (len(rows) % short_every == 0)
                rows.append(MetadataRow(
                    factory_id=f"factory_{f:03d}", worker_id=f"worker_{w:03d}", clip_index=c,
                    shard=f"factory_{f:03d}/workers/worker_{w:03d}/p.tar",
                    byte_start=1, byte_end=2,
                    duration_s=30.0 if short else rng.uniform(60.0, 400.0),
                    fps=30.0, width=1920, height=1080, codec="h265"))
    return rows


@pytest.fixture(scope="module")
def manifest() -> list[MetadataRow]:
    return synthetic_manifest(clips_scale=0.2)


def _draw(rows: list[MetadataRow], n: int, *, seed: int = DRAW_SEED,
          factory_allocation: Allocation = "equal",
          worker_allocation: Allocation = "equal") -> list[tuple[str, str, int]]:
    draw = stratified_draw(rows, n=n, seed=seed, factory_allocation=factory_allocation,
                           worker_allocation=worker_allocation)
    return [(r.factory_id, r.worker_id, r.clip_index) for r in draw.rows]


def test_the_same_seed_draws_the_same_clips_whatever_order_the_manifest_is_in(
        manifest: list[MetadataRow]) -> None:
    shuffled = list(manifest)
    random.Random(9).shuffle(shuffled)
    assert _draw(manifest, 200) == _draw(shuffled, 200)


def test_a_different_seed_draws_different_clips(manifest: list[MetadataRow]) -> None:
    assert _draw(manifest, 200) != _draw(manifest, 200, seed=DRAW_SEED + 1)


def test_the_draw_is_exactly_n_distinct_eligible_clips(manifest: list[MetadataRow]) -> None:
    rows = synthetic_manifest(clips_scale=0.2, short_every=7)
    draw = stratified_draw(rows, n=200, seed=DRAW_SEED, factory_allocation="equal",
                           worker_allocation="equal")
    assert len(draw.rows) == len({(r.factory_id, r.worker_id, r.clip_index)
                                  for r in draw.rows}) == 200
    assert all(r.duration_s >= 60.0 for r in draw.rows)
    assert draw.summary.n_excluded_too_short == sum(1 for r in rows if r.duration_s < 60.0) > 0
    assert draw.summary.n_eligible + draw.summary.n_excluded_too_short == len(rows)


def test_equal_allocation_spreads_over_every_factory_and_proportional_follows_size(
        manifest: list[MetadataRow]) -> None:
    """The two readings of "stratified over factories" give different draws, which is why the
    rule is an argument."""
    equal = Counter(k[0] for k in _draw(manifest, 200))
    assert len(equal) == 85 and max(equal.values()) - min(equal.values()) <= 1

    size = Counter(r.factory_id for r in manifest)
    proportional = Counter(k[0] for k in _draw(manifest, 200, factory_allocation="proportional"))
    for factory, got in proportional.items():
        assert abs(got - 200 * size[factory] / len(manifest)) < 1.0
    assert proportional != equal


def test_both_registered_sizes_clear_the_floor_from_the_manifest_alone() -> None:
    rows = synthetic_manifest()
    assert len(rows) > 40_000
    for n, arm in REGISTERED_N.items():
        for rule in ("equal", "proportional"):
            summary = stratified_draw(rows, n=n, seed=DRAW_SEED, factory_allocation=rule,
                                      worker_allocation=rule).summary
            assert summary.arm == arm and summary.registered
            assert summary.clears_floor, summary.floor_failures
            assert summary.n_drawn == n
            assert summary.planned_samples > 0 and summary.drawn_duration_s > 60.0 * n


def test_an_unregistered_size_is_marked_as_one(manifest: list[MetadataRow]) -> None:
    summary = stratified_draw(manifest, n=50, seed=DRAW_SEED, factory_allocation="equal",
                              worker_allocation="equal").summary
    assert summary.arm is None and not summary.registered


def test_a_draw_one_site_dominates_does_not_clear_the_floor() -> None:
    rows = synthetic_manifest(factories=3, clips_scale=0.5)
    summary = stratified_draw(rows, n=200, seed=DRAW_SEED, factory_allocation="equal",
                              worker_allocation="equal").summary
    assert not summary.clears_floor
    # The reasons name the bound and never a count: a failing draw may be one factory's.
    assert not any(ch.isdigit() for reason in summary.floor_failures
                   for ch in reason.replace("5", "").replace("40%", "").replace("0", ""))


def test_the_draw_is_not_padded_or_shortened(manifest: list[MetadataRow]) -> None:
    with pytest.raises(ValueError, match="not padded"):
        stratified_draw(manifest[:100], n=200, seed=DRAW_SEED, factory_allocation="equal",
                        worker_allocation="equal")
    with pytest.raises(ValueError, match="duplicate"):
        stratified_draw(manifest + manifest[:1], n=200, seed=DRAW_SEED,
                        factory_allocation="equal", worker_allocation="equal")


@pytest.mark.parametrize("rule", ["equal", "proportional"])
def test_an_allocation_sums_to_the_total_and_respects_capacity(rule: Allocation) -> None:
    rng = random.Random(3)
    for _ in range(200):
        capacity = {f"s{i}": rng.randint(0, 30) for i in range(rng.randint(1, 12))}
        total = rng.randint(0, sum(capacity.values()))
        got = allocate(total, capacity, rule, random.Random(0))
        assert sum(got.values()) == total
        assert all(0 <= got[name] <= capacity[name] for name in capacity)
    with pytest.raises(ValueError, match="without replacement"):
        allocate(10, {"a": 3}, rule, random.Random(0))


def test_equal_allocation_passes_what_a_small_stratum_cannot_hold_to_the_others() -> None:
    assert allocate(12, {"a": 1, "b": 20, "c": 20}, "equal", random.Random(0)) in (
        {"a": 1, "b": 6, "c": 5}, {"a": 1, "b": 5, "c": 6})


# --- the script -------------------------------------------------------------------------


def _write(path: Path, rows: list[MetadataRow]) -> Path:
    path.write_text("".join(json.dumps(asdict(r)) + "\n" for r in rows))
    return path


def test_the_script_has_no_default_allocation(tmp_path: Path, manifest: list[MetadataRow],
                                              capsys: pytest.CaptureFixture[str]) -> None:
    """The registration does not fix the allocation, so the script must not either."""
    path = _write(tmp_path / "m.jsonl", manifest)
    with pytest.raises(SystemExit) as exit_info:
        draw_sample.main(["--manifest", str(path), "--arm", "B", "--out-dir", str(tmp_path)])
    assert exit_info.value.code == 2
    assert "--factory-allocation" in capsys.readouterr().err


def test_the_script_writes_a_byte_identical_draw_twice(
        tmp_path: Path, manifest: list[MetadataRow],
        capsys: pytest.CaptureFixture[str]) -> None:
    path = _write(tmp_path / "m.jsonl", manifest)
    outs = []
    for name in ("one", "two"):
        out = tmp_path / name
        assert draw_sample.main([
            "--manifest", str(path), "--arm", "B", "--factory-allocation", "equal",
            "--worker-allocation", "proportional", "--out-dir", str(out)]) == 0
        outs.append(((out / "clips_arm_b.jsonl").read_bytes(),
                     (out / "draw_arm_b.json").read_bytes()))
    assert outs[0] == outs[1]

    record = json.loads(outs[0][1])
    assert record["registered"] is True and record["arm"] == "B" and record["seed"] == 777
    assert record["factory_allocation"] == "equal"
    assert record["worker_allocation"] == "proportional"
    assert record["n_drawn"] == 200 and record["decoded_frames"] == 2 * record["planned_samples"]
    # The record and the log carry corpus-level counts and no grouping key.
    assert not IDENTIFIER.search(outs[0][1].decode())
    assert not IDENTIFIER.search(capsys.readouterr().out)
    # The drawn manifest is what the later stages read.
    drawn = [MetadataRow(**json.loads(line)) for line in outs[0][0].decode().splitlines()]
    assert len(drawn) == 200


def test_the_script_writes_nothing_for_a_draw_below_the_floor(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """One factory's clips, the pilot's shape. The refusal must not print a count."""
    rows = synthetic_manifest(factories=1, clips_scale=3.0)
    path = _write(tmp_path / "m.jsonl", rows)
    out = tmp_path / "out"
    assert draw_sample.main([
        "--manifest", str(path), "--arm", "B", "--factory-allocation", "equal",
        "--worker-allocation", "equal", "--out-dir", str(out)]) == 1
    assert not out.exists()
    printed = capsys.readouterr().out
    assert "does not clear the D019 floor" in printed
    assert not IDENTIFIER.search(printed)
    assert str(len(rows)) not in printed


def test_the_script_refuses_to_write_identifiers_into_the_tracked_tree(
        tmp_path: Path, manifest: list[MetadataRow]) -> None:
    path = _write(tmp_path / "m.jsonl", manifest)
    assert draw_sample.main([
        "--manifest", str(path), "--arm", "B", "--factory-allocation", "equal",
        "--worker-allocation", "equal", "--out-dir", "docs/draw"]) == 2
    assert not (ROOT / "docs" / "draw").exists()


def test_an_unregistered_size_must_be_asked_for_by_name(
        tmp_path: Path, manifest: list[MetadataRow],
        capsys: pytest.CaptureFixture[str]) -> None:
    path = _write(tmp_path / "m.jsonl", manifest)
    common = ["--manifest", str(path), "--factory-allocation", "equal",
              "--worker-allocation", "equal", "--out-dir", str(tmp_path / "out")]
    assert draw_sample.main([*common, "--unregistered-n", "200"]) == 2
    assert draw_sample.main([*common, "--unregistered-n", "500"]) == 0
    assert "NOT A REGISTERED DRAW" in capsys.readouterr().out
    record = json.loads((tmp_path / "out" / "draw_unregistered_500.json").read_text())
    assert record["registered"] is False and record["arm"] is None


# --- D089 -------------------------------------------------------------------------------


def _balanced(factories: int, workers: int, clips: int, *, big: int = 0) -> list[MetadataRow]:
    """`factories` equal sites, and factory 1 holding `big` extra clips on its first worker."""
    return [MetadataRow(
        factory_id=f"factory_{f:03d}", worker_id=f"worker_{w:03d}", clip_index=c,
        shard="synthetic.tar", byte_start=1, byte_end=2, duration_s=90.0,
        fps=30.0, width=1920, height=1080, codec="h265")
        for f in range(1, factories + 1) for w in range(1, workers + 1)
        for c in range(clips + (big if (f, w) == (1, 1) else 0))]


def test_a_draw_one_site_supplies_most_of_the_clips_to_does_not_clear_the_floor() -> None:
    """The clip-share bound on its own. Ten factories of ten workers clear the factory, worker
    and worker-share bounds; a proportional draw then takes most of its clips from the one
    site that recorded most. Disabling the clip-share bound left every test green."""
    rows = _balanced(10, 10, 2, big=2_000)
    summary = stratified_draw(rows, n=1_000, seed=DRAW_SEED, factory_allocation="proportional",
                              worker_allocation="equal").summary
    assert summary.n_factories >= 5 and summary.n_workers >= 50
    assert summary.max_factory_share_workers <= 0.40
    assert summary.max_factory_share_clips > 0.40
    assert summary.floor_failures == ("one factory holds more than 40% of clips",)
    assert not summary.clears_floor


def test_a_refused_draw_prints_no_count_of_what_the_manifest_holds(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Verification finding D2. The eligibility check runs before the floor check can, so a
    one-factory manifest with fewer than 200 eligible clips had its eligible count printed."""
    rows = _balanced(1, 9, 13)                                  # 117 clips, one site
    path = tmp_path / "manifest.jsonl"
    path.write_text("".join(json.dumps(asdict(r)) + "\n" for r in rows))
    code = draw_sample.main(["--manifest", str(path), "--arm", "B", "--factory-allocation",
                             "equal", "--worker-allocation", "equal",
                             "--out-dir", str(tmp_path / "out")])
    captured = capsys.readouterr()
    assert code == 2 and not (tmp_path / "out").exists()
    said = (captured.out + captured.err).replace(str(tmp_path), "")
    assert "fewer are eligible" in said
    assert "117" not in said
    # The size that was asked for is the registered one and is the only number there.
    assert re.findall(r"\d+", said) == ["200"]
    with pytest.raises(ValueError) as refused:
        allocate(118, {"a": 100, "b": 17}, "equal", random.Random(0))
    assert not re.search(r"\d", str(refused.value))
