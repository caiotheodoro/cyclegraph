"""The registered path from a draw to the card, on a synthetic corpus (`docs/DECISIONS.md`
D088).

Until D088 a paid draw could not have moved H3, H4 or H5 off `UNTESTED`: nothing drew the
sample and nothing wrote their verdict files. These tests run the path end to end at Arm B's
size and read the result off a card built in a scratch directory.

**Everything here is synthetic.** The HAL values come from invented labels and invented
speeds, and no assertion is about what the corpus would show.
"""

from __future__ import annotations

import json
import math
import random
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import draw_sample  # noqa: E402
import estimate_frequency  # noqa: E402
import measure_h1a_null  # noqa: E402
import refresh_card  # noqa: E402
import score_hal  # noqa: E402

from cyclegraph.card.build import build_card  # noqa: E402
from cyclegraph.corpus.manifest import MetadataRow, clip_id  # noqa: E402
from cyclegraph.corpus.sampling import sample_times  # noqa: E402
from cyclegraph.estimation.aggregate import VarianceComponents  # noqa: E402
from cyclegraph.estimation.verdicts import h3_record, h4_record, h5_record  # noqa: E402
from cyclegraph.models import IDENTIFIER  # noqa: E402

REV = "synthetic-dry-run"
SHAPE = {"n_clips": 40_000, "n_workers": 2_000, "n_factories": 80}


# --- the three rules --------------------------------------------------------------------


def _h3(median: float, nc_dc: str = "HOLDS", nc_f: str = "UNTESTED") -> dict[str, object]:
    return h3_record(median_hal=median, nc_dc_status=nc_dc, nc_f_status=nc_f, arm="A",
                     corpus_rev=REV, **SHAPE)


@pytest.mark.parametrize(("median", "status"), [
    (2.4, "HOLDS"), (6.2, "HOLDS"), (4.3, "HOLDS"), (2.3, "FAILED"), (6.3, "FAILED"),
])
def test_h3_is_the_registered_window_inclusive_at_both_ends(median: float, status: str) -> None:
    assert _h3(median)["status"] == status


def test_h3_is_not_reported_before_the_negative_control_has_run() -> None:
    """ "This control runs before H3 is reported." A median inside the window is not a verdict
    until the control has one."""
    assert _h3(4.3, nc_dc="UNTESTED")["status"] == "UNTESTED"
    # A failed control has run. H3 is then reported, with the control's status beside it.
    record = _h3(4.3, nc_dc="FAILED")
    assert record["status"] == "HOLDS" and record["nc_dc_status"] == "FAILED"


def test_a_failed_frequency_control_leaves_h3_untested() -> None:
    """The switch to spectral-primary "makes the frequency control FAILED and H3 UNTESTED"."""
    assert _h3(4.3, nc_f="FAILED")["status"] == "UNTESTED"
    assert _h3(4.3, nc_f="HOLDS")["status"] == "HOLDS"


def _components(between: float, within: float, two: int = 80) -> VarianceComponents:
    return VarianceComponents(between_factory=between, between_worker_within_factory=within,
                              n_factories=80, n_workers=2_000, n_factories_with_two_workers=two)


def test_h4_and_h5_are_untested_under_arm_b_whatever_the_numbers_say() -> None:
    h4 = h4_record(_components(9.0, 1.0), arm="B", n_clips=200, corpus_rev=REV)
    h5 = h5_record(design_effect=3.0, arm="B", corpus_rev=REV, **SHAPE)
    assert h4["status"] == h5["status"] == "UNTESTED_ARM_B"
    assert h4["note"] == h5["note"] == "untested under Arm B"


def test_h4_under_arm_a_is_the_ratio_against_one_and_unevaluable_is_not_a_pass() -> None:
    def status(c: VarianceComponents) -> object:
        return h4_record(c, arm="A", n_clips=40_000, corpus_rev=REV)["status"]
    assert status(_components(2.0, 1.0)) == "HOLDS"
    assert status(_components(1.0, 1.0)) == "FAILED"       # at 1 is falsified
    assert status(_components(0.5, 1.0)) == "FAILED"
    assert status(_components(2.0, 0.0)) == "UNTESTED"      # a zero denominator confirms nothing
    assert status(_components(2.0, 1.0, two=0)) == "UNTESTED"


def test_h5_under_arm_a_is_the_registered_floor() -> None:
    def status(effect: float) -> object:
        return h5_record(design_effect=effect, arm="A", corpus_rev=REV, **SHAPE)["status"]
    assert status(1.2) == "HOLDS" and status(1.19) == "FAILED"


def test_every_verdict_carries_its_allocation_and_no_hal_value() -> None:
    """H4 and H5 move with workers per factory and clips per worker, so a verdict without them
    cannot be compared across allocations. The values themselves live in the aggregate."""
    for record in (_h3(4.3), h4_record(_components(2.0, 1.0), arm="A", n_clips=40_000,
                                       corpus_rev=REV),
                   h5_record(design_effect=1.5, arm="A", corpus_rev=REV, **SHAPE)):
        assert record["workers_per_factory"] == 25.0 and record["clips_per_worker"] == 20.0
        assert not {"median", "median_hal", "design_effect", "ratio", "interval"} & set(record)


# --- the path, end to end ---------------------------------------------------------------


def _corpus(factories: int = 12, workers: int = 9, clips: int = 6) -> list[MetadataRow]:
    rng = random.Random(5)
    return [MetadataRow(
        factory_id=f"factory_{f:03d}", worker_id=f"worker_{w:03d}", clip_index=c,
        shard="synthetic.tar", byte_start=1, byte_end=2, duration_s=rng.uniform(60.5, 75.0),
        fps=30.0, width=1920, height=1080, codec="h265")
        for f in range(1, factories + 1) for w in range(1, workers + 1) for c in range(clips)]


def _synthesise(drawn: Path, out: Path) -> tuple[Path, Path]:
    """Invented labels and speeds for a drawn manifest: a square wave per clip, and a speed
    with a factory effect larger than the worker effect."""
    rng = random.Random(11)
    factory_effect: dict[str, float] = {}
    worker_effect: dict[tuple[str, str], float] = {}
    labels, speeds = out / "labels.jsonl", out / "hand_speed.jsonl"
    with labels.open("w") as lab, speeds.open("w") as spd:
        for line in drawn.read_text().splitlines():
            row = MetadataRow(**json.loads(line))
            cid = clip_id(row.factory_id, row.worker_id, row.clip_index)
            f = factory_effect.setdefault(row.factory_id, rng.gauss(0.0, 0.5))
            w = worker_effect.setdefault((row.factory_id, row.worker_id), rng.gauss(0.0, 0.15))
            times = sample_times(row.duration_s)
            period, duty = rng.uniform(2.0, 6.0), rng.uniform(0.5, 0.9)
            for t in times:
                on = (t % period) < duty * period
                lab.write(json.dumps({
                    "clip_id": cid, "t_s": t, "label_source": "judge", "label_rev": "synthetic@1",
                    "prompt_variant": "none", "manipulation": on, "hands_visible": 2}) + "\n")
            spd.write(json.dumps({
                "clip_id": cid, "corpus_rev": REV,
                "rms_speed_mm_s": 120.0 * math.exp(f + w + rng.gauss(0.0, 0.1)),
                "n_samples": len(times), "n_with_box": len(times), "n_flow_null": 0,
                "coverage": 1.0, "flow_null_rate": 0.0, "hand_breadth_mm": 85.0,
                "median_box_width_px": 190.0, "mask_source": "egohos",
                "flow_method": "synthetic", "ego_motion": "mask_complement_median",
                "status": "ok", "status_reason": None}) + "\n")
    return labels, speeds


def _run_path(tmp: Path, *, arm_sizes: dict[int, str] | None = None, size: list[str],
              monkeypatch: pytest.MonkeyPatch, controls: dict[str, str] | None = None,
              ) -> tuple[int, Path]:
    manifest = tmp / "manifest.jsonl"
    manifest.write_text("".join(json.dumps(asdict(r)) + "\n" for r in _corpus()))
    draw_dir, results = tmp / "draw", tmp / "results"
    assert draw_sample.main(["--manifest", str(manifest), *size, "--factory-allocation",
                             "equal", "--worker-allocation", "equal",
                             "--out-dir", str(draw_dir)]) == 0
    drawn = next(draw_dir.glob("clips_*.jsonl"))
    labels, speeds = _synthesise(drawn, tmp)
    results.mkdir()
    for name, status in (controls or {}).items():
        (results / name).write_text(json.dumps({"status": status}))
    if arm_sizes is not None:
        # The only seam: which sizes count as registered. Arm A's 40,000 clips need a
        # bootstrap this suite cannot afford, so its wiring is exercised at a small size.
        monkeypatch.setattr(score_hal, "REGISTERED_N", arm_sizes)
    code = score_hal.main([
        "--manifest", str(drawn), "--labels", str(labels), "--speeds", str(speeds),
        "--out-dir", str(tmp / "stage"), "--results-dir", str(results),
        "--corpus-rev", REV, "--aggregate"])
    return code, results


def _card_statuses(results: Path) -> dict[str, str]:
    card = build_card(refresh_card.CLAIMS, results_root=results,
                      coverage_md=ROOT / "docs" / "COVERAGE.md", corpus_rev=REV,
                      generated=datetime(2026, 12, 2, tzinfo=timezone.utc), arm=None)
    return {c.id: c.status for c in card.claims}


def test_an_arm_b_draw_reaches_the_card(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                        capsys: pytest.CaptureFixture[str]) -> None:
    """Draw 200, score, aggregate, build the card. With the duty-cycle control recorded, H3
    leaves UNTESTED; H4 and H5 say "untested under Arm B" in the status the schema has for it."""
    code, results = _run_path(tmp_path, size=["--arm", "B"], monkeypatch=monkeypatch,
                              controls={"nc_duty_cycle.json": "HOLDS"})
    assert code == 0
    statuses = _card_statuses(results)
    assert statuses["H3"] in ("HOLDS", "FAILED")
    assert statuses["H4"] == statuses["H5"] == "UNTESTED_ARM_B"
    aggregate = json.loads((results / "exposure_aggregate.json").read_text())
    assert aggregate["stratum"] == "corpus" and aggregate["n_clips"] == 200
    # H3's file agrees with the aggregate's own median, which is where the value lives.
    inside = 2.4 <= aggregate["hal_quantiles"]["p50"] <= 6.2
    assert statuses["H3"] == ("HOLDS" if inside else "FAILED")
    # Nothing on stdout or in a results file names a factory or a worker.
    assert not IDENTIFIER.search(capsys.readouterr().out)
    for path in results.iterdir():
        assert not IDENTIFIER.search(path.read_text()), path.name


def test_without_the_negative_control_h3_stays_untested_on_the_card(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    code, results = _run_path(tmp_path, size=["--arm", "B"], monkeypatch=monkeypatch)
    assert code == 0
    assert _card_statuses(results)["H3"] == "UNTESTED"
    assert json.loads((results / "h3_plausibility.json").read_text())["nc_dc_status"] == "UNTESTED"


def test_an_arm_a_draw_writes_h4_and_h5_verdicts(tmp_path: Path,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """Arm A's wiring at a size the suite can afford. The synthetic speeds carry a factory
    effect larger than the worker effect, so H4 holds here by construction."""
    code, results = _run_path(tmp_path, size=["--unregistered-n", "400"],
                              arm_sizes={400: "A"}, monkeypatch=monkeypatch,
                              controls={"nc_duty_cycle.json": "HOLDS"})
    assert code == 0
    statuses = _card_statuses(results)
    assert statuses["H4"] == "HOLDS"
    assert statuses["H5"] in ("HOLDS", "FAILED")
    for name in ("h4_variance.json", "h5_design_effect.json"):
        record = json.loads((results / name).read_text())
        assert record["arm"] == "A"
        assert record["workers_per_factory"] > 0 and record["clips_per_worker"] > 0


def test_a_floor_clearing_manifest_of_an_unregistered_size_is_not_written_as_the_corpus(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    """A partial draw or a multi-factory pilot clears D019 and is still not the registered
    measurement. Before D088 it was written to `results/exposure_aggregate.json` under the
    stratum name `corpus`."""
    code, results = _run_path(tmp_path, size=["--unregistered-n", "150"],
                              monkeypatch=monkeypatch)
    assert code == 2
    assert "not a registered draw" in capsys.readouterr().err
    assert list(results.iterdir()) == []


# --- stdout -----------------------------------------------------------------------------


def test_the_frequency_stage_prints_no_count(tmp_path: Path,
                                             capsys: pytest.CaptureFixture[str]) -> None:
    """It printed `below/resolved` over the pilot factory's clips: a per-factory number on
    stdout, where D018 allows pass or fail."""
    manifest = tmp_path / "manifest.jsonl"
    rows = _corpus(factories=1, workers=2, clips=3)
    manifest.write_text("".join(json.dumps(asdict(r)) + "\n" for r in rows))
    labels, _ = _synthesise(manifest, tmp_path)
    assert estimate_frequency.main(["--manifest", str(manifest), "--labels", str(labels),
                                    "--out-dir", str(tmp_path / "out"),
                                    "--corpus-rev", REV]) == 0
    printed = capsys.readouterr().out.replace(str(tmp_path), "")
    assert "READ WITH D039" in printed
    import re
    assert not re.search(r"\d+\s*/\s*\d+", printed)
    assert not re.search(r"\b\d+ (of|resolved|clips|peaks)\b", printed)
    assert not IDENTIFIER.search(printed)


# --- the H1a null control ---------------------------------------------------------------


def test_the_h1a_null_control_artifact_is_what_the_script_writes() -> None:
    committed = json.loads((ROOT / "results" / "h1a_null_control.json").read_text())
    assert committed == measure_h1a_null.run()


def test_what_the_h1a_null_control_shows() -> None:
    """The reading D088 gives, held to the artifact. All synthetic."""
    committed = json.loads((ROOT / "results" / "h1a_null_control.json").read_text())
    assert committed["threshold"] == 0.05
    assert committed["draws_checked_against_repository_function"] > 0
    rows = {(r["mean_duty"], r["clip_sd"], r["labeller"]): r for r in committed["rows"]}
    # A labeller with no per-clip information passes when clips differ little ...
    for mean in (0.5, 0.775, 0.9, 0.92):
        assert rows[(mean, 0.03, "clip_blind_base_rate")]["share_min_over_seeds"] > 0.99
    # ... and fails when they differ a lot, where its lack of information shows.
    assert rows[(0.5, 0.12, "clip_blind_base_rate")]["share_max_over_seeds"] < 0.01
    # A labeller that is right at 90% of instants fails at high duty, on bias alone.
    assert rows[(0.9, 0.03, "informative")]["share_max_over_seeds"] < 0.05
    assert rows[(0.5, 0.03, "informative")]["share_min_over_seeds"] > 0.99
    # Saying yes to everything never passes below a duty cycle of 0.95.
    assert all(r["share_max_over_seeds"] < 0.01 for r in committed["rows"]
               if r["labeller"] == "constant_yes")
