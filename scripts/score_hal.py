#!/usr/bin/env python3
"""HAL per clip, and the corpus aggregate. `docs/METHOD.md` E4, E6 and E8.

Reads the per-clip records earlier stages wrote, computes a duty cycle, maps it to HAL by the
published equations, and -- with `--aggregate` -- assembles the publishable rows plus the
row-indexed bootstrap replicates that make its interval reproducible without a grouping key.

Refuses without the inputs. There is no default labeller and no fallback detector: a HAL
computed from a substituted input would look exactly like one computed from a real one.

**Pilot output is pass/fail.** The pilot factory is nameable, so its HAL distribution is a
per-factory number and stays in `results/` (D018). The aggregate path prints corpus-level
counts, which are not.

Usage:
    python3 scripts/score_hal.py --labels results/pilot/labels.jsonl
    python3 scripts/score_hal.py --labels results/pilot/labels.jsonl --aggregate \
        --frame-manifest results/clips_all.jsonl
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from cyclegraph.card.build import ClaimSource, read_claim  # noqa: E402
from cyclegraph.corpus.draw import DRAW_SEED, REGISTERED_N  # noqa: E402
from cyclegraph.corpus.manifest import MetadataRow, clip_refs  # noqa: E402
from cyclegraph.corpus.sampling import ANALYSIS_HZ, sample_times  # noqa: E402
from cyclegraph.estimation.aggregate import (  # noqa: E402
    TERCILE_ORDER,
    ClipObservation,
    StratumOutcome,
    build_aggregate,
    build_size_tercile_outcomes,
    variance_components,
)
from cyclegraph.estimation.verdicts import h3_record, h4_record, h5_record  # noqa: E402
from cyclegraph.exposure.duty import duty_cycle_estimate  # noqa: E402
from cyclegraph.exposure.score import score_speed_path  # noqa: E402
from cyclegraph.models import (  # noqa: E402
    COVERAGE_FLOOR,
    FLOW_NULL_CEILING,
    HandSpeedEstimate,
)
from cyclegraph.signal.stores import JsonlLabelStore  # noqa: E402

from artifact_io import atomic_output, atomic_write_text  # noqa: E402

PILOT_REV = "3e5f87c88c54ce8343865d8e2a8c171f18385a05"

ARM_LABEL_SOURCE = {"A": "probe", "B": "judge"}
"""`docs/PRE-REGISTRATION.md`: Arm A is "probe labels" and Arm B is "judge labels only"."""

ARM_H1A = {"A": "HOLDS", "B": "FAILED"}
"""The arm is "chosen by H1a on the pilot and by nothing else": A if H1a holds, B if it fails."""


def _pilot_status(claim_id: str, results_dir: Path) -> str:
    """A pilot gate's pass or fail, read where the card reads it: the withheld file under
    `results/pilot/` when it is there, the tracked ledger when it is not (D085)."""
    source = ClaimSource(claim_id, "pilot gate", f"results/pilot/{claim_id.lower()}.json")
    return str(read_claim(source, results_dir).status)


def _draw_provenance(manifest: Path, record_path: Path) -> tuple[dict[str, object] | None, str]:
    """The draw this manifest came from, or None and why it cannot be shown to be registered.

    `draw_sample.py` writes `draw_<label>.json` beside `clips_<label>.jsonl` with the seed
    and two hashes. Until D092 nothing downstream read it: a manifest drawn under any seed,
    or edited after the draw, aggregated as the corpus if it had a registered size, and no
    verdict said which draw it was.
    """
    if not record_path.exists():
        return None, (f"no draw record at {record_path.name} beside the manifest; a manifest "
                      "with no record of its seed is not shown to be the registered draw")
    record = json.loads(record_path.read_text())
    if record.get("seed") != DRAW_SEED:
        return None, (f"the draw record's seed is not the registered seed {DRAW_SEED}; a draw "
                      "under another seed is a different sample")
    digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
    if record.get("draw_sha256") != digest:
        return None, ("the manifest's sha256 is not the one its draw record carries; it was "
                      "edited after the draw or belongs to another draw")
    return {"draw_seed": DRAW_SEED, "draw_sha256": digest,
            "manifest_sha256": record.get("manifest_sha256"),
            "factory_allocation": record.get("factory_allocation"),
            "worker_allocation": record.get("worker_allocation")}, ""


def _frame_worker_counts(path: Path) -> dict[str, int]:
    """Distinct workers per factory in the whole pinned-release clip manifest.

    This is the sampling-frame size measure named in D019 as amended by D098. It is internal
    only: the counts are used to partition factories and are never emitted per factory.
    """
    rows = [MetadataRow(**json.loads(line))
            for line in path.read_text().splitlines() if line.strip()]
    workers: dict[str, set[str]] = {}
    for row in rows:
        workers.setdefault(row.factory_id, set()).add(row.worker_id)
    return {factory: len(ids) for factory, ids in workers.items()}


def _replicate_json(outcome: StratumOutcome) -> dict[str, object]:
    """Replicate vectors for one row, with an explicit absence when no row is published."""
    if outcome.suppressed or outcome.aggregate is None:
        return {"status": "unevaluable" if outcome.unevaluable else "suppressed",
                "reason": outcome.unevaluable_reason or outcome.suppressed_reason,
                "cluster": None, "iid_contrast": None, "factory_sensitivity": None}
    reps = outcome.replicate_means
    assert reps is not None
    return {
        "status": "published",
        "cluster": {"method": "cluster-bootstrap", "means": list(reps.cluster)},
        "iid_contrast": (None if reps.iid is None else
                         {"method": "iid", "means": list(reps.iid)}),
        "factory_sensitivity": {"method": "factory-bootstrap", "means": list(reps.factory)},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default="results/pilot/clips_factory_001.jsonl")
    parser.add_argument("--labels", required=True)
    parser.add_argument("--speeds", default="results/pilot/hand_speed.jsonl")
    parser.add_argument("--out-dir", default="results/pilot")
    parser.add_argument("--corpus-rev", default=PILOT_REV)
    parser.add_argument("--aggregate", action="store_true")
    parser.add_argument("--draw-record", default=None,
                        help="the draw_<label>.json draw_sample.py wrote; default: beside the "
                             "manifest, from its name")
    parser.add_argument("--frame-manifest", default=None,
                        help="the whole pinned-release clip manifest the draw was made from; "
                             "required for --aggregate. Factory-size strata are derived from "
                             "this frame, never from workers observed in the draw")
    parser.add_argument("--results-dir", default="results",
                        help="where the aggregate and the H3, H4 and H5 verdicts are written, "
                             "and where the negative-control verdicts are read from")
    args = parser.parse_args(argv)

    labels_path, speeds_path = ROOT / args.labels, ROOT / args.speeds
    missing = [str(p) for p in (labels_path, speeds_path) if not p.exists()]
    if missing:
        print("REFUSING: this stage consumes records earlier stages wrote.", file=sys.stderr)
        for path in missing:
            print(f"  missing: {path}", file=sys.stderr)
        print(
            "\nDuty cycle needs a manipulation series and the speed path needs a\n"
            "HandSpeedEstimate with a real detector behind it. A HAL computed from a\n"
            "substituted input looks exactly like one computed from a real one, which is why\n"
            "there is no fallback here (docs/HANDOFF.md).",
            file=sys.stderr,
        )
        return 2

    store = JsonlLabelStore.from_path(labels_path)
    speeds = {
        s.clip_id: s for s in (
            HandSpeedEstimate.model_validate_json(line)
            for line in speeds_path.read_text().splitlines() if line.strip()
        )
    }
    rows = [MetadataRow(**json.loads(line))
            for line in (ROOT / args.manifest).read_text().splitlines() if line.strip()]
    refs = clip_refs(rows, corpus_rev=args.corpus_rev)

    out_dir = ROOT / args.out_dir
    results_dir = ROOT / args.results_dir
    # This stage writes its own `h2c.json` into `--out-dir`. On a main draw that directory
    # must not be the pilot's: the file would replace the pilot gate that selects H3's path
    # with one computed on the draw, before the aggregate reads it (D089).
    if (args.aggregate and len(refs) in REGISTERED_N
            and out_dir.resolve() == (results_dir / "pilot").resolve()):
        print("REFUSING: a registered draw's stage records do not go in the pilot's "
              "directory; say --out-dir.", file=sys.stderr)
        return 2
    out_dir.mkdir(parents=True, exist_ok=True)
    observations: list[ClipObservation] = []
    duty_cycles: list[float] = []
    unlabelled = 0
    scored = 0

    # A complete-run JSONL artifact: rows stream to a temporary sibling and the final name
    # appears only after every clip in the manifest has been scored or explicitly skipped.
    with atomic_output(out_dir / "hal.jsonl") as handle:
        for clip in refs:
            times = sample_times(clip.duration_s)
            series = [store.label(clip.clip_id, t).manipulation for t in times]
            # A row that says "unreadable" is a label. An instant with no row at all is one
            # the labeller never reached (D092, N1).
            if not all(store.has_row(clip.clip_id, t) for t in times):
                unlabelled += 1
            duty = duty_cycle_estimate(clip, series,
                                       label_source=store.provenance.label_source)
            speed = speeds.get(clip.clip_id)
            if speed is None:
                continue
            hal = score_speed_path(duty, speed)
            handle.write(hal.model_dump_json() + "\n")
            scored += 1
            if hal.status == "ok" and hal.hal is not None:
                observations.append(ClipObservation(clip.factory_id, clip.worker_id, hal.hal))
                assert duty.duty_cycle is not None
                duty_cycles.append(duty.duty_cycle)

    # H2c over every speed record, whatever wrote them. `build_signal` reports the same gate
    # for the clips one invocation happened to see; sharding the pilot across processes gives
    # each of those a partial denominator, and a gate computed on part of the pilot is not the
    # pre-registered gate. This one reads the whole file.
    # Only the clips this manifest names. The aggregate summed every record in the file while
    # completeness became a subset test, so a speeds file holding foreign clips passed as
    # complete *and* contributed those clips' samples to a gate pre-registered on this pilot
    # (`docs/DECISIONS.md` D066).
    wanted_ids = {c.clip_id for c in refs}
    relevant = [e for cid, e in speeds.items() if cid in wanted_ids]
    total_samples = sum(e.n_samples for e in relevant)
    boxed = sum(e.n_with_box for e in relevant)
    nulls = sum(e.n_flow_null for e in relevant)
    coverage = boxed / total_samples if total_samples else 0.0
    # A rate over no boxed samples is 0.0, which would print PASS on no data at all. An
    # unevaluable gate is not a satisfied one; it reports FAIL and says which it is.
    null_rate = nulls / boxed if boxed else 0.0
    null_evaluable = boxed > 0

    print(f"pilot gates (values stay in {args.out_dir}, D018):")
    print(f"  {'PASS' if scored else 'FAIL'}  every clip with a speed record produced a HAL")
    print(f"  {'PASS' if observations else 'FAIL'}  at least one clip scored on the speed path")
    print(f"  {'PASS' if coverage >= COVERAGE_FLOOR else 'FAIL'}  "
          f"H2c: hand-box coverage clears the pre-registered {COVERAGE_FLOOR:.0%} floor")
    print(f"  {'PASS' if null_evaluable and null_rate <= FLOW_NULL_CEILING else 'FAIL'}  "
          f"H2c: flow-null rate within the pre-registered {FLOW_NULL_CEILING:.0%} ceiling"
          f"{'' if null_evaluable else ' (no boxed sample: not evaluable, not satisfied)'}")

    # The card reads a verdict per claim from `results/` and treats a missing file as UNTESTED.
    # H2c was measured and then reported as untested, because the gate printed and persisted
    # nothing (`docs/DECISIONS.md` D062). Both halves must hold: coverage is a floor and the
    # null rate a ceiling, and a run with no boxed sample satisfies neither.
    # H2c is pre-registered "on the pilot", so a verdict from a partial set is not the gate.
    # A run over 91 of 97 clips wrote HOLDS with nothing to stop it; that the six missing were
    # noticed (D060) was operator discipline and not a check. The card reads this file, so an
    # incomplete run must say UNTESTED rather than a verdict it is not entitled to (D064).
    complete = wanted_ids <= set(speeds)
    # `all`, not `any`. A stage that never ran cannot falsify a hypothesis, and with `any` a
    # single real record re-armed exactly that: pool one measured shard with a
    # `--record-not-attempted` file and the placeholders' zero coverage drags the aggregate
    # under the floor, publishing H2c FAILED from clips where no detector ran. That is D065's
    # own opening paragraph surviving inside its fix (D066).
    measured = bool(relevant) and all(e.status != "no_detector" for e in relevant)
    h2c_holds = bool(coverage >= COVERAGE_FLOOR and null_evaluable
                     and null_rate <= FLOW_NULL_CEILING)
    if not measured:
        status = "UNTESTED"
        print("  NOT EVALUABLE  H2c: every speed record says no detector ran, so there is "
              "nothing to judge; a stage that did not run cannot falsify a hypothesis")
    elif not complete:
        status = "UNTESTED"
        # No count: on the pilot these are one factory's clips, and D018 allows a pilot
        # gate pass or fail on stdout and nothing else (D089). `h2c.json` keeps both counts
        # in the gitignored stage directory.
        print("  NOT EVALUABLE  H2c: the speed records do not cover every clip in the "
              "manifest; the gate is pre-registered on the pilot and is not computed from "
              "part of it")
    else:
        status = "HOLDS" if h2c_holds else "FAILED"
    atomic_write_text(out_dir / "h2c.json", json.dumps({
        "claim": "H2c", "status": status,
        "clips_scored": len(speeds), "clips_in_manifest": len(refs),
        "corpus_rev": args.corpus_rev,
        "note": ("detector hand-box coverage against its floor and the flow-null rate against "
                 "its ceiling, aggregated over every speed record rather than per shard"),
    }, indent=2) + "\n")

    if not args.aggregate:
        return 0 if scored else 1

    if len(observations) < 2:
        print("\nREFUSING to aggregate: nothing to aggregate.", file=sys.stderr)
        return 1

    outcome = build_aggregate(
        observations, stratum="corpus", stratum_definition="docs/DECISIONS.md#d019",
        mapping="akkas-2015-speed-dc", label_source=store.provenance.label_source,
        corpus_rev=args.corpus_rev, generated=datetime.now(timezone.utc),
    )
    if outcome.aggregate is None:
        state = "UNEVALUABLE" if outcome.unevaluable else "SUPPRESSED"
        reason = outcome.unevaluable_reason or outcome.suppressed_reason
        print(f"\ncorpus: {state} -- {reason}")
        print("A stratum below the D019 floor is printed as suppressed, never omitted; an "
              "unevaluable stratum is printed as unevaluable.")
        return 1 if outcome.unevaluable else 0

    # Only the two registered draw sizes are the corpus. A manifest of any other size that
    # happens to clear the floor is a pilot or a partial draw, and writing it under the
    # stratum name `corpus` would publish it as the registered measurement and hand the card
    # three verdicts from a sample the registration never named (`docs/DECISIONS.md` D088).
    arm = REGISTERED_N.get(len(refs))
    if arm is None:
        sizes = " or ".join(f"{n:,}" for n in sorted(REGISTERED_N))
        print(f"\nREFUSING to aggregate: the manifest is not a registered draw ({sizes} "
              f"clips). Nothing was written as the corpus.", file=sys.stderr)
        return 2

    # A registered manifest is not a registered measurement until every clip in it was
    # measured. D088's guard above counts the manifest, so a 200-clip draw with speed records
    # for part of it was written as the corpus with a terminal H3 verdict: "the analysis stops
    # at the pre-registered N", and that run had stopped short of it. This is the defect D064
    # fixed for H2c, one stage later (D089). A `no_detector` record is a stage that did not
    # run, which is the same thing as no record (D065, D066).
    #
    # A clip the speed stage ran on and could not score (`low_coverage`, `flow_failed`,
    # `too_short`), or one the HAL stage marks other than `ok`, was attempted. It counts
    # toward N, is absent from the aggregate rather than imputed, and both counts are written
    # on every verdict record below.
    if not complete or any(e.status == "no_detector" for e in relevant):
        print("\nREFUSING to aggregate: the speed stage has not run on every clip of the "
              "draw. The analysis stops at the registered N and not before it; nothing was "
              "written as the corpus.", file=sys.stderr)
        return 2

    # The same rule one stage earlier. The guard above reads speed records only, so a draw
    # the labeller had finished part of was written as the corpus from the labelled part:
    # every clip with no label row scored `no_labels`, dropped out of the aggregate, and the
    # run exited 0 (D092, N1). A clip whose rows say "unreadable" was attempted and counts
    # toward N; a clip with an instant no row was written for was not reached.
    if unlabelled:
        print("\nREFUSING to aggregate: the labeller has not written a row for every sampled "
              "instant of every clip of the draw. The analysis stops at the registered N and "
              "not before it; nothing was written as the corpus.", file=sys.stderr)
        return 2

    # Which draw this is. A registered size is not a registered draw: the seed is registered
    # too, and a manifest edited after the draw has the size and not the sample (D092, K2).
    manifest_path = ROOT / args.manifest
    record_path = (ROOT / args.draw_record if args.draw_record else manifest_path.with_name(
        manifest_path.name.replace("clips_", "draw_", 1)).with_suffix(".json"))
    provenance, why = _draw_provenance(manifest_path, record_path)
    if provenance is None:
        print(f"\nREFUSING to aggregate: {why}. Nothing was written as the corpus.",
              file=sys.stderr)
        return 2

    # Size terciles are a property of the pinned-release sampling frame, not of which workers
    # the seeded draw happened to represent. The draw record carries the frame manifest hash;
    # requiring that exact file here makes a mismatch fail closed instead of silently turning
    # observed sampled-worker counts into factory sizes (D098).
    if args.frame_manifest is None:
        print("\nREFUSING to aggregate: --frame-manifest is required. Factory-size strata "
              "come from the whole pinned-release sampling frame, not the measured draw; "
              "nothing was written as the corpus.", file=sys.stderr)
        return 2
    frame_path = ROOT / args.frame_manifest
    if not frame_path.exists():
        print(f"\nREFUSING to aggregate: no frame manifest at {frame_path}. Nothing was "
              "written as the corpus.", file=sys.stderr)
        return 2
    frame_digest = hashlib.sha256(frame_path.read_bytes()).hexdigest()
    if frame_digest != provenance.get("manifest_sha256"):
        print("\nREFUSING to aggregate: --frame-manifest is not byte-identical to the "
              "manifest the registered draw record names. Factory-size strata cannot be "
              "shown to come from the pinned-release frame; nothing was written as the corpus.",
              file=sys.stderr)
        return 2
    factory_worker_counts = _frame_worker_counts(frame_path)
    provenance["frame_manifest_sha256"] = frame_digest

    # "Chosen by H1a on the pilot and by nothing else." Until D089 the arm was inferred from
    # the clip count alone, so probe labels on 200 clips were aggregated as Arm B and a
    # 40,000-clip run would have written H4 and H5 with H1a untested.
    pilot_h1a = _pilot_status("H1a", results_dir)
    pilot_h2c = _pilot_status("H2c", results_dir)
    if pilot_h1a != ARM_H1A[arm]:
        print(f"\nREFUSING to aggregate: this manifest is Arm {arm}'s size, and Arm {arm} "
              f"runs when H1a is {ARM_H1A[arm]} on the pilot. H1a there is {pilot_h1a}. The "
              "arm is chosen by H1a and by nothing else; nothing was written as the corpus.",
              file=sys.stderr)
        return 2
    if store.provenance.label_source != ARM_LABEL_SOURCE[arm]:
        print(f"\nREFUSING to aggregate: Arm {arm} is registered on "
              f"{ARM_LABEL_SOURCE[arm]} labels and these are "
              f"{store.provenance.label_source} labels. Nothing was written as the corpus.",
              file=sys.stderr)
        return 2

    aggregate = outcome.aggregate
    assert aggregate is not None
    assert aggregate.design_effect is not None  # the corpus row is clip-weighted
    results_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_text(results_dir / "exposure_aggregate.json",
                      aggregate.model_dump_json(indent=2) + "\n")
    # D019's only stratified rows. They are built after every refusal above, so a partial
    # draw cannot emit them; the producer itself worker-weights the rows and applies
    # complementary suppression before anything is written (D097).
    tercile_outcomes = build_size_tercile_outcomes(
        observations, factory_worker_counts=factory_worker_counts,
        stratum_definition="docs/DECISIONS.md#d019",
        mapping="akkas-2015-speed-dc", label_source=store.provenance.label_source,
        corpus_rev=args.corpus_rev, generated=datetime.now(timezone.utc))
    tercile_rows: list[dict[str, object]] = []
    for stratum in TERCILE_ORDER:
        tercile = tercile_outcomes[stratum]
        row: dict[str, object] = {
            "stratum": stratum,
            "status": ("published" if tercile.aggregate is not None else
                       "unevaluable" if tercile.unevaluable else "suppressed"),
        }
        if tercile.unevaluable:
            row["unevaluable_reason"] = tercile.unevaluable_reason
        elif tercile.suppressed:
            row["suppressed_reason"] = tercile.suppressed_reason
        else:
            assert tercile.aggregate is not None
            row["aggregate"] = json.loads(tercile.aggregate.model_dump_json())
            if tercile.factory_resampling95_sensitivity is not None:
                row["factory_resampling95_sensitivity"] = list(tercile.factory_resampling95_sensitivity)
        tercile_rows.append(row)
    atomic_write_text(results_dir / "size_tercile_aggregates.json", json.dumps({
        "estimand": "measured_draw",
        "estimand_definition": "docs/PRE-REGISTRATION.md",
        "size_frame": "whole pinned-release clip manifest; distinct frame workers per factory",
        "rows": tercile_rows,
    }, indent=2) + "\n")
    replicate_rows: dict[str, object] = {"corpus": _replicate_json(outcome)}
    for stratum in TERCILE_ORDER:
        replicate_rows[stratum] = _replicate_json(tercile_outcomes[stratum])
    atomic_write_text(results_dir / "bootstrap_replicates.json", json.dumps({
        "seed": aggregate.seed, "b": aggregate.bootstrap_b,
        "estimand": "measured_draw",
        "note": ("the exact replicate-mean vectors behind every published interval; null is "
                 "schema-bound absence, including the degenerate worker-collapsed iid contrast"),
        "rows": replicate_rows,
    }) + "\n")
    # The factory side of both negative controls, for `judge_negative_control.py`. Corpus
    # level, from a registered draw and from nothing else (every refusal above returns
    # before this line). The median duty cycle is over the clips the aggregate holds.
    atomic_write_text(results_dir / "factory_side.json", json.dumps({
        "corpus": "builddotai/Egocentric-10K", "registered": True, "arm": arm,
        "mapping": aggregate.mapping, "label_source": aggregate.label_source,
        "n_clips": aggregate.n_clips, "median_hal": aggregate.hal_quantiles["p50"],
        "median_duty_cycle": statistics.median(duty_cycles),
        "corpus_rev": args.corpus_rev, **provenance}, indent=2) + "\n")
    components = variance_components(observations)
    print(f"\ncorpus: {aggregate.n_clips} clips, {aggregate.n_workers} workers, "
          f"{aggregate.n_factories} factories")
    if arm == "A":
        # Under Arm B both are "untested, in those words", and a HOLDS or a design effect
        # printed two lines above that sentence is not those words (D089). The verdict lines
        # below carry H4's and H5's status under either arm.
        print(f"  H5 design effect:  {aggregate.design_effect:.3f} "
              f"(width ratio {aggregate.design_effect_width_ratio:.3f})")

    # The card reads one file per claim and calls a missing one UNTESTED. These three were
    # printed above, or computed nowhere, and persisted by nothing (D088; D062 is the same
    # defect on H2). The rules are the registered ones and live in `estimation/verdicts.py`.
    def _control(name: str) -> str:
        path = results_dir / name
        return str(json.loads(path.read_text()).get("status", "UNTESTED")) if path.exists() \
            else "UNTESTED"

    shape = {"n_clips": aggregate.n_clips, "n_workers": aggregate.n_workers,
             "n_factories": aggregate.n_factories}
    records = {
        "h3_plausibility.json": h3_record(
            median_hal=aggregate.hal_quantiles["p50"],
            nc_dc_status=_control("nc_duty_cycle.json"),
            nc_f_status=_control("nc_frequency.json"), h2c_status=pilot_h2c,
            arm=arm, corpus_rev=args.corpus_rev, **shape),
        "h4_variance.json": h4_record(
            components, arm=arm, n_clips=aggregate.n_clips, corpus_rev=args.corpus_rev),
        "h5_design_effect.json": h5_record(
            design_effect=aggregate.design_effect, arm=arm, corpus_rev=args.corpus_rev,
            **shape),
    }
    for name, record in records.items():
        # N is the draw. What the aggregate holds is the part of it that scored `ok`.
        record["clips_drawn"] = len(refs)
        record["clips_aggregated"] = aggregate.n_clips
        record["estimand"] = "measured_draw"
        record.update(provenance)
        atomic_write_text(results_dir / name, json.dumps(record, indent=2) + "\n")
        print(f"  {record['claim']}: {record['status']}  ({record['note']})")
    if outcome.factory_resampling95_sensitivity is not None:
        lo, hi = outcome.factory_resampling95_sensitivity
        print(f"  factory-level within-draw contrast, post hoc sensitivity (D083, D098): "
              f"[{lo:.3f}, {hi:.3f}] beside the registered "
              f"[{aggregate.hal_ci95[0]:.3f}, {aggregate.hal_ci95[1]:.3f}]")
        # Under D098 this is a descriptive heterogeneity contrast with the row's own clip or
        # worker contribution weights, not a finite-release or superpopulation interval.
        print(f"    over {aggregate.n_factories} factories; not a confidence interval for "
              "unmeasured clips, workers or factories")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
