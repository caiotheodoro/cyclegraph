# Contracts

`contracts/v1.5`. v1.0–v1.4 were frozen 2026-09-05, before any clip was decoded. **v1.5 was
not**: it was written 2026-09-06, after the pilot's labels and detections existed and while the
signal stage ran, and it says so rather than inheriting the earlier sentence's claim
(`docs/DECISIONS.md` D054, D064). Schemas are the seam between the
modules described in `docs/ARCHITECTURE.md`; changing one is a decision and belongs in
`docs/DECISIONS.md`. The changelog at the end records what v1.1 changed and why.

Three rules apply to all of them.

1. **Every record carries its provenance.** `corpus_rev` on every record; `label_source` on
   every estimate that depends on a label, up to and including the aggregate. A number whose
   origin cannot be reconstructed is not publishable, and two records that differ in either
   field are never pooled.
2. **Absence is explicit.** A clip that failed to decode, a spectrum with no resolvable
   peak, a frame with no detected hand, a TLV input that cannot be observed — each is
   recorded as such, with its reason, and excluded from the denominator. Silently dropping
   it biases the distribution, and in this project the bias would run toward *understating*
   exposure.
3. **Identifiers exist in records and never in aggregates.** `factory_id` and `worker_id`
   are load-bearing on every per-clip record because clustering requires them.
   `ExposureAggregate` has no field that can carry one, and its validator rejects any string
   value or key anywhere in the record matching `(factory|worker)[_-]?\d{2,}`, case-
   insensitive — the corpus's own naming, including shard file names. A pilot-gated claim
   cannot carry a value. This is a schema-level guarantee, not a convention — see
   `docs/ETHICS.md` and the seam in `docs/ARCHITECTURE.md`.

## Notation

| Written | Means |
|---|---|
| `CI95` | two-element array `[lo, hi]` |
| `datetime` | ISO 8601 UTC, `Z`-suffixed |
| `Literal[a,b]` | closed enum; anything else is a contract violation, not a warning |
| `null` | explicitly absent, with a sibling `*_reason` field naming why |

## `ClipRef` — one clip in the raw corpus

```json
{ "clip_id": "factory_001/worker_001/000123", "factory_id": "factory_001",
  "worker_id": "worker_001", "clip_index": 123, "shard": "factory_001/worker_001/shard-00007.tar",
  "byte_start": 512, "byte_end": 8419328, "duration_s": 187.4, "fps": 30.0,
  "width": 1920, "height": 1080, "codec": "h265", "corpus_rev": "3e5f87c8" }
```

- `clip_id` is `factory_id/worker_id/clip_index`, zero-padded. It is the join key everywhere.
- `worker_id` is numbered **within** factory; `worker_001` exists in every factory. The
  cluster key is always the pair, never the bare `worker_id` (`docs/DECISIONS.md` D015).
- `corpus_rev` is the pinned dataset revision. Two records with different `corpus_rev` are
  never pooled.
- Sourced from the per-clip metadata the release ships (factory, worker, video index,
  duration, resolution, frame rate, codec), not inferred from the media. The metadata
  carries no sector or task field.

## `FrameSignal` — the per-frame series for one clip

```json
{ "clip_id": "...", "corpus_rev": "3e5f87c8", "fps_sampled": 4.0, "n_frames": 4,
  "manipulation": [true, true, false, null], "hands_visible": [2, 2, 1, null],
  "hand_box_width_px": [212.0, 208.5, null, null],
  "hand_mask_source": "100doh", "flow_method": "farneback",
  "label_source": "judge", "label_rev": "qwen3vl@...", "prompt_variant": "P0b",
  "status": "ok", "n_unreadable": 1 }
```

`status` ∈ {`ok`, `too_short`, `no_labels`, `decode_failed`, `not_attempted`}.

- `manipulation[i] = null` means that frame could not be labelled. `n_unreadable` counts
  them and they are excluded from every denominator downstream. More than 10% unreadable is
  `status: "no_labels"` (`docs/RUBRIC.md`). `manipulation[i] = true` requires
  `hands_visible[i] ≥ 1`, and a box width requires a visible hand.
- `hand_box_width_px[i]` is the width of the largest detected hand box at sample `i`, in
  pixels; `null` when no box was detected or the frame was unreadable. It is the
  hand-breadth scale for the speed path.
- `hand_mask_source` ∈ {`100doh`, `egohos`, `none`}. `none` means no detector ran; every
  `hand_box_width_px` is then `null` and the speed path cannot produce a value.
- `flow_method` names the optical-flow estimator used for the speed samples.
- `label_source` ∈ {`judge`, `probe`, `human`}. Never pooled across sources in one estimate.
- `status: "not_attempted"` means the signal stage has not been run for this clip: the
  manifest knows the clip exists and how many instants it plans, and nothing has scored them.
  Every series entry is `null`, `n_unreadable` equals `n_frames`, `hand_mask_source` and
  `flow_method` are `"none"`, and **`label_source`, `label_rev` and `prompt_variant` are
  `null`** — they are null exactly when the status is `not_attempted` and non-null otherwise.
  That is not a relaxation of the rule that provenance is carried and never defaulted: a
  record claiming any label still carries full provenance, and this is the one shape that
  claims none. Without it, an un-run stage could only be recorded by asserting that labelling
  ran and failed (`no_labels`), or that decoding failed (`decode_failed`), both of which are
  false. `docs/DECISIONS.md` D031.
- `fps_sampled` is the analysis rate, not the clip's native `fps`. It bounds the highest
  exertion frequency recoverable on the spectral path — see `docs/RUBRIC.md` on the Nyquist
  limit, which is a real constraint on H2 and is stated in `docs/PRE-REGISTRATION.md`
  rather than discovered.

## `ExertionSegment` — one bounded exertion

```json
{ "clip_id": "...", "corpus_rev": "3e5f87c8", "start_s": 12.5, "end_s": 14.0,
  "method": "transitions", "min_duration_s": 0.5, "label_source": "judge" }
```

- `method` ∈ {`transitions`, `segmenter`}. Produced only by the cross-check path; the
  primary frequency estimate never segments. See `docs/DECISIONS.md` D005.
- `min_duration_s` is the debounce threshold applied, recorded because the segment count is
  a function of it. It is the pre-registered 0.5 s and nothing else, and no segment shorter
  than it exists.

## `DutyCycleEstimate` — one clip

```json
{ "clip_id": "...", "corpus_rev": "3e5f87c8", "duty_cycle": 0.68, "n_frames_scored": 749,
  "n_frames_exerting": 509, "n_frames_excluded": 1, "label_source": "judge", "status": "ok" }
```

- `duty_cycle = n_frames_exerting / n_frames_scored`. `n_frames_scored` excludes unreadable
  frames; the exclusion count travels with the estimate so a reader can bound its effect.
- `status` ∈ {`ok`, `too_short`, `no_labels`, `decode_failed`}. Anything but `ok` carries
  `duty_cycle: null`. More than 10% excluded is `no_labels`, not `ok`.

## `FrequencyEstimate` — manipulation-bout frequency, one clip, spectral path

```json
{ "clip_id": "...", "corpus_rev": "3e5f87c8", "label_source": "judge",
  "hz": 0.42, "method": "spectral", "peak_power_ratio": 12.9, "resolvability_floor": 12.78,
  "resolvable": true, "hz_ci95": [0.38, 0.47], "nyquist_hz": 2.0, "status": "ok" }
```

- `method` ∈ {`spectral`, `transitions`}. Both are computed on every clip; `spectral` is
  primary *within this path* and `transitions` is the cross-check that H2a tests.
- **What `hz` is:** the dominant frequency of the manipulation on/off series — the rate of
  manipulation *bouts*. It is a lower bound on the TLV's exertion frequency, because a hand
  stays "manipulating" across consecutive exertions (`docs/DECISIONS.md` D014;
  `docs/RED-TEAM.md` A10). Every consumer labels it so.
- `resolvability_floor` and `peak_power_ratio` are **present together or absent together** on
  a spectral estimate: the floor is what a ratio was judged against, so a floor without a ratio
  judged nothing. `transitions` never carries either. A clip whose series was never transformed
  — too short, or too few scored samples to form two frequency bins — carries both `null`. The
  earlier rule, "null iff `transitions`", left no way to say that and made the code invent a
  floor of `1.0`, which is below the smallest value the formula can produce (5.30, at the
  two-bin minimum) and so could not have been any clip's floor (`docs/DECISIONS.md` D054).
- `resolvable` is false when no peak clears the pre-registered `peak_power_ratio` floor of
  **6×** — a clip with no dominant cycle. `hz` is then `null` with `status: "no_peak"`, and
  such clips are counted, reported, and excluded rather than assigned a frequency of zero. A
  spectral record with `status: "ok"` must carry a `peak_power_ratio` at or above the floor.
- `nyquist_hz = fps_sampled / 2`. An estimate at or above it is `status: "aliased"` with
  `hz: null`; the aliased value is discarded, not recorded, because a number that is known
  to be wrong is not a value with a reason.

## `HandSpeedEstimate` — RMS hand speed, one clip, speed path

```json
{ "clip_id": "...", "corpus_rev": "3e5f87c8", "rms_speed_mm_s": 612.4, "n_samples": 749, "n_with_box": 688,
  "n_flow_null": 9, "coverage": 0.918, "flow_null_rate": 0.013,
  "hand_breadth_mm": 85.0, "median_box_width_px": 209.0,
  "mask_source": "100doh", "flow_method": "farneback", "ego_motion": "mask_complement_median",
  "status": "ok", "status_reason": null }
```

- `rms_speed_mm_s` is the RMS over samples that have a box and a valid flow, of the residual
  flow magnitude inside the hand box after subtracting the ego-motion estimate from the
  mask complement, scaled by `hand_breadth_mm / median_box_width_px`.
- `coverage = n_with_box / n_samples`; `flow_null_rate = n_flow_null / n_with_box`.
- `status` ∈ {`ok`, `low_coverage`, `no_detector`, `flow_failed`, `too_short`}.
  `low_coverage` fires below 0.60; `flow_failed` fires above a 0.10 null rate. Anything but
  `ok` carries `rms_speed_mm_s: null` and a non-null `status_reason`.
- `mask_source` is never `region`; a region prior is not a hand mask and this record cannot
  be built from one (`docs/DECISIONS.md` D014). It is `null` exactly when
  `status: "no_detector"`.
- `rms_speed_mm_s` is strictly positive when present. Zero is a failed flow
  (`docs/RED-TEAM.md` A15), never a speed.

## `HALScore` — the Hand Activity Level axis, one clip

```json
{ "clip_id": "...", "corpus_rev": "3e5f87c8", "label_source": "judge",
  "hal": 4.8, "mapping": "akkas-2015-speed-dc",
  "scale_rev": "acgih-2001-table/akkas-2015-fit", "duty_cycle": 0.68,
  "hz": null, "rms_speed_mm_s": 612.4, "out_of_range": false, "force_axis": null,
  "force_axis_reason": "peak force is not observable from video (docs/COVERAGE.md)",
  "tlv_evaluable": false, "status": "ok" }
```

- `flow_null_rate` is `null` exactly when `n_with_box` is 0: it is `n_flow_null / n_with_box`
  and that ratio does not exist with an empty denominator. `0.0` there would read as "flow was
  attempted and never failed" (`docs/DECISIONS.md` D054).
- `duty_cycle` is `null` exactly when `status` is `no_input` — the duty cycle could not be
  computed. It is `0.0` only under `zero_duty_cycle`, which means it *was* computed and the
  hands never engaged. Those are different facts and the field carried `0.0` for both until
  `docs/DECISIONS.md` D054; the two statuses exist to keep them apart, and a fabricated zero
  put them back together in the one field a reader averages.
- `hal` is on the published 0–10 Hand Activity Level scale, to one decimal, per Radwin
  2015's recommendation. **It is recomputed from `mapping` and its inputs on construction**
  and must agree within one-decimal rounding, so a transcribed value cannot drift from the
  equation (the example above is `akkas-2015-speed-dc` of 612.4 mm/s and 68%).
- `mapping` ∈ {`radwin-2015-freq-dc`, `akkas-2015-speed-dc`}. **`radwin` requires `hz`
  non-null; `akkas` requires `rms_speed_mm_s` non-null.** The other input may be present for
  the record and is not used. `scale_rev` must equal the mapping's own
  (`acgih-2001-table/<paper>-fit`); any other string is invalid. `hz` and `rms_speed_mm_s`
  are strictly positive when present.
- `out_of_range` is derived: `true` iff the inputs fall outside the range the mapping was
  fitted on (`docs/RUBRIC.md`). It is checked, not declared.
- `status` ∈ {`ok`, `no_input`, `zero_duty_cycle`}. A duty cycle of 0 cannot be mapped (both
  equations take `ln D`) and is recorded as `zero_duty_cycle` with `hal: null`, counted, and
  reported — not as HAL 0.
- `force_axis` is **always** `null` and `tlv_evaluable` is **always** `false` in v1. They
  exist in the schema so that the absence is a value a reader can see, not an omission they
  have to notice. Rule 4 of `AGENTS.md`.

## `ExposureAggregate` — the published unit

```json
{ "aggregate_id": "corpus-v1", "stratum": "corpus",
  "stratum_definition": "docs/DECISIONS.md#d019",
  "n_clips": 41230, "n_workers": 2144, "n_factories": 85,
  "max_factory_share_workers": 0.04, "max_factory_share_clips": 0.05,
  "mapping": "akkas-2015-speed-dc", "label_source": "probe",
  "hal_mean": 4.11, "hal_ci95": [3.94, 4.28],
  "interval_type": "within_draw_resampling",
  "hal_quantiles": {"p10": 2.1, "p50": 4.0, "p90": 6.7},
  "cluster_unit": "factory_id/worker_id", "weighting": "clip",
  "estimand": "measured_draw",
  "design_effect": 1.44, "design_effect_width_ratio": 1.20, "design_effect_mc_band": 0.05,
  "bootstrap_b": 10000, "seed": 777, "iid_ci95_for_contrast": [3.968, 4.252],
  "aggregation_reason": "corpus-level; docs/ETHICS.md forbids any unit below the floor",
  "corpus_rev": "3e5f87c8", "generated": "2026-09-05T00:00:00Z" }
```

- **There is no `factory_id` and no `worker_id` field, and there will not be one.** Only
  counts. The validator additionally rejects **any** string value or dictionary key in the
  record matching the identifier pattern, so a definition, a reason string or a quantile
  label cannot smuggle one. This is the schema-level enforcement of `AGENTS.md` rule 3.
- `stratum` ∈ {`corpus`, `size_tercile_1`, `size_tercile_2`, `size_tercile_3`}.
  `stratum_definition` must be a path under `docs/` with no `..` segment, optionally with an
  anchor. Free text is rejected.
- `n_factories ≥ 5`, `n_workers ≥ 50`, `max_factory_share_workers ≤ 0.40` **and**
  `max_factory_share_clips ≤ 0.40` are enforced on every record, including `corpus`, where
  they hold trivially (`docs/DECISIONS.md` D019). The two shares are separate fields because
  D019 says "or"; one field could not say which.
- `cluster_unit` is the literal `factory_id/worker_id` and nothing else. `weighting` is
  `worker` for strata and `clip` or `worker` for the corpus, stated. `estimand` is the
  literal `measured_draw`: the row describes the measured registered draw and is not a
  design-based estimate of unmeasured clips or workers in the pinned release
  (`docs/DECISIONS.md` D098). `interval_type` is the literal `within_draw_resampling`:
  despite the historical `ci95` field name, this is a resampling-instability range, not a
  confidence or credible interval. It represents neither unmeasured release units nor
  uncertainty about the fixed measured-draw mean.
- `design_effect` is the variance ratio; `design_effect_width_ratio` is its square root.
  Both are printed because the two readings have been confused before. On a clip-weighted
  row the design effect must equal the squared width ratio of the record's **own** two
  intervals within `design_effect_mc_band`, so the number and the intervals it was computed
  from cannot disagree. On a worker-weighted row all four contrast fields —
  `design_effect`, `design_effect_width_ratio`, `design_effect_mc_band` and
  `iid_ci95_for_contrast` — are explicit `null`: after worker collapsing the cluster and iid
  resamplings are exactly the same operation, so the contrast is not applicable rather than
  a measured 1.0. `bootstrap_b` is the pre-registered 10,000 and nothing else.
- `generated` is UTC; any other offset is rejected.
- `iid_ci95_for_contrast` appears only beside the clustered interval, labelled, to exhibit
  the design effect. It is never published alone, and on worker-weighted rows it is `null`
  for the degeneracy reason above.
- `aggregation_reason` is a required string. A caller that wants an aggregate must state
  why the aggregation is permissible; there is no default, because a silent default is how
  the ethics rule would eventually break.

## `MeasurementCard` — the published artifact

```json
{ "verdict": "NOT_VERIFIED", "generated": "...", "corpus_rev": "...", "arm": "A",
  "claims": [ { "id": "H1", "statement": "...", "status": "UNTESTED",
                "source": "results/pilot/h1.json", "interval": null, "pilot_gate": true },
              { "id": "H3", "statement": "...", "status": "UNTESTED",
                "source": "results/h3_plausibility.json", "interval": null, "pilot_gate": false } ],
  "known_gaps": ["no expert agreement statistic", "peak force unobservable"] }
```

- Generated by `scripts/refresh_card.py`. Never hand-edited.
- `arm` ∈ {`A`, `B`, `null`} names which main-draw arm produced the results.
- `claims[].status` ∈ {`UNTESTED`, `HOLDS`, `FAILED`, `UNTESTED_ARM_B`}. `FAILED` is a value
  the enum must be able to say because the pre-registration says failures are reported in
  those words. `UNTESTED_ARM_B` is H4/H5 under Arm B.
- `verdict` ∈ {`NOT_VERIFIED`, `VERIFIED`}. It is `NOT_VERIFIED` while any claim is
  `UNTESTED` or any entry in `known_gaps` is unclosed, and `make card` exits nonzero unless
  it is `VERIFIED`. The gaps above are open by construction in v1, so v1's card is
  `NOT_VERIFIED` and that is the honest state, not a failure.
- `pilot_gate` is `true` exactly for the claims whose evidence comes from the nameable pilot
  factory (H1, H1a, H1b, H2, H2a, H2b, H2c), and a gated claim's `interval` is always `null`:
  pilot gates publish pass or fail, never a value (`docs/DECISIONS.md` D018). Enforced on
  construction.
- No `source` file may contain a factory or worker identifier
  (`scripts/validate.py` `gate_no_identifier_in_results`, enforced now). That every `source`
  exists and contains the number the claim states is the card generator's job and lands
  with `make card` at W8; until then it is a promise, not a gate.

## Post hoc pre-corpus design-correction artifacts

These records are implementation contracts for the correction machinery in
`docs/PRECORPUS-DESIGNFIX.md` and `docs/DECISIONS.md` D099/D100. They are **not** a widening of
registered H3/H4/H5 and not corpus exposure records. They are public aggregate-only JSON.
Internal rows may carry clustering keys; these records may not.

### `cyclegraph.allocation_audit/v2`

```json
{ "schema": "cyclegraph.allocation_audit/v2", "arm": "A", "corpus_rev": "synthetic",
  "algorithm_version": "cyclegraph.probability_design/v1",
  "canonical_json": "json:utf8:sort-keys:compact-separators",
  "random_generator": "sha256-keyed deterministic clip permutation within worker",
  "seed": 777, "frame_rows_sha256": "64 hex chars", "allocation_sha256": "64 hex chars",
  "n_frame_workers": 0, "n_frame_clips": 0, "n_sampled_clips": 0,
  "min_worker_allocation": 1, "max_worker_allocation": 1,
  "allocation_quantiles": {"p10": 1.0, "p50": 1.0, "p90": 1.0},
  "certainty_worker_share": 0.0, "zero_inclusion_probability_units": 0,
  "probabilities_computable": true, "outcome_dependent_fields_used": false,
  "target": "all eligible clips belonging to eligible workers in the pinned frame",
  "status": "PASS" }
```

- Allocation-audit `status` ∈ {`PASS`, `FAIL`, `INFEASIBLE`}. `INFEASIBLE` is terminal when positive inclusion
  for every eligible worker cannot fit the requested draw size.
- Exact per-worker `frame_clips`, `allocated_clips`, inclusion probabilities and design
  weights exist only in private processing records. The public record carries hashes,
  aggregate counts and quantiles only. `arm_b` is explicit measured-draw-only metadata when
  present.
- The private sampled-row provenance shape is exact and closed: the manifest row,
  `inclusion_probability = allocated_clips / frame_clips`, `design_weight = 1 /
  inclusion_probability`, `frame_rows_sha256`, `allocation_sha256`, `seed` and
  `algorithm_version`. A row missing any field is not analyzable. The weight-provenance shape
  carries no measurement value, so it can be audited before decode without exposing exposure.

### `cyclegraph.estimator_validation/v3`

```json
{ "schema": "cyclegraph.estimator_validation/v3", "status": "BOUNDED_VALIDATION_FAILED",
  "replicates_per_scenario": 200, "registered_acceptance_replicates": 20000,
  "bounded_not_acceptance": true, "bootstrap_b_per_replicate": 100, "seed": 777,
  "all_observed_floors_met": false,
  "h4m_h5m_main_draw_state": "FAILED_BY_CLEAN_SCENARIO_UNDERCOVERAGE",
  "allocation_representativeness": {"uses_registered_arm_a_size": false,
    "actual_frame_allocation_represented": false},
  "random_generator": "python-random-mt19937 deterministic seeded streams",
  "joint_operating_characteristic": "joint_correct_decision_rate",
  "coverage_nominal": 0.95, "coverage_tolerance": 0.02, "h5m_floor": 1.2,
  "scenarios": [],
  "missingness_interpretation": {"responder_only": "valid-HAL responder model-conditional estimand, never release-wide"},
  "provenance": {"corpus_exposure_values_read": 0, "paid_labels_or_apis_used": 0,
    "private_data_inspected": 0} }
```

- Every scenario is synthetic and carries hierarchical shape, missingness mechanism,
  marginal support rates with Clopper-Pearson Monte Carlo intervals, the exact correct joint
  decision-vector rate, any-positive-support rate, evaluable and undefined coverage counts,
  coverage gate states, whether acceptance floors apply, bootstrap failure/nonfinite counts,
  and replicate counts.
- Coverage of an undefined truth is `null`/not applicable, never zero. Coverage passes only
  when the whole Monte Carlo Clopper-Pearson interval lies within nominal ± tolerance, fails
  when it lies entirely outside, and otherwise remains Monte Carlo indeterminate.
- H4M/H5M are post hoc model-based quantities. `responder_only` is exactly the valid-HAL
  responder population; it is never a release-wide estimand. Inverse-response weighting is
  valid only when every row carries one frozen missingness-model id, version, canonical
  specification hash and provenance string; response weights are inverse conditional response
  probabilities. The bootstrap conditions on the observed responder template and does not
  propagate missingness-selection uncertainty.
- H5M is the constrained covariance contrast using the same zero-truncated variance
  components in `Σ_A` and the total variance defining `Σ_I`. Raw negative moment estimates
  are boundary diagnostics only.
- The artifact must say when it is an imbalanced synthetic microdraw rather than the
  registered 40,000-clip Arm A allocation. A microdraw never licenses an Arm A power claim.

### Human-label validation gates

`cyclegraph.h1a_independent_validation/v2` and `cyclegraph.construct_validation/v2` use the
same absence rule: while their required blinded human inputs are unavailable their statuses
are `INFEASIBLE` and `CONSTRUCT_VALIDATION_INFEASIBLE`, all statistics are `null`, and no
private-evidence hash is published. A bare hash of low-entropy private evidence is forbidden;
if private evidence ever exists, provenance must use a non-inverting commitment design or omit
the commitment. `NONINFORMATIVE` is reserved for a validation that actually ran and cannot
distinguish the comparator, never for missing inputs.

## Changelog

| Rev | Date | Change | Decision |
|---|---|---|---|
| `contracts/v1` | 2026-09-05 | Initial freeze, before `src/` exists. | D001 |
| `contracts/v1.1` | 2026-09-05 | `FrameSignal` gains hand-box width, mask source, flow method. New `HandSpeedEstimate`. `FrequencyEstimate.hz` documented as bout frequency. `HALScore` gains `mapping` and `rms_speed_mm_s` with mapping-conditional null rules. `ExposureAggregate` gains `stratum`, k-floor fields, `weighting`, `seed`, width-ratio, identifier-pattern rejection; `cluster_unit` is the composite. `MeasurementCard` gains `arm`, `FAILED`, `UNTESTED_ARM_B`. Still before `src/` exists. | D013–D019 |
| `contracts/v1.2` | 2026-09-05 | After the fresh-context review. `corpus_rev` on every record; `label_source` up to the aggregate. `HALScore` recomputes `hal`, binds `scale_rev`, derives `out_of_range`, adds `zero_duty_cycle`. `ExposureAggregate` drops `k_*`, splits the dominance share, binds the design effect to its own intervals, fixes `bootstrap_b`, requires UTC. `MeasurementClaim.pilot_gate`. Identifier pattern covers shard naming and keys. Rubric thresholds enforced. | D020 |
| `contracts/v1.3` | 2026-09-05 | `FrameSignal` gains `status: "not_attempted"` for a clip whose signal stage has not run, and makes `label_source`, `label_rev` and `prompt_variant` null exactly under that status. Recording an un-run stage previously required asserting that labelling ran and failed, or that decoding failed. | D031 |
| `contracts/v1.4` | 2026-09-05 | `FrequencyEstimate` gains `resolvability_floor`, the noise-derived ratio the peak is judged against, recorded because it varies with clip length. The fixed 6x floor it replaces was cleared by white noise at every clip duration in this corpus. | D033, D034 |
| `contracts/v1.5` | 2026-09-06 | Three fields that could not express absence now can. `HALScore.duty_cycle` is null exactly under `no_input`, where the caller previously wrote `duty.duty_cycle or 0.0` and published "not measured" as "measured, and zero". `FrequencyEstimate.resolvability_floor` pairs with `peak_power_ratio` — present together or absent together — replacing "null iff transitions", which forced a fabricated floor of 1.0 for clips no periodogram was computed for. `HandSpeedEstimate.flow_null_rate` is null when nothing was boxed, since nulls over boxed samples has no value with an empty denominator. **Written after the pilot's labels and detections existed**, unlike every earlier revision. | D054, D064 |
| `contracts/v1.6` | 2026-12-06 | `ExposureAggregate` gains the closed literals `estimand: "measured_draw"` and `interval_type: "within_draw_resampling"`. Its four clip-level design-contrast fields become explicit nulls exactly on worker-weighted rows, because worker collapsing makes the cluster/iid contrast degenerate; they remain required and cross-checked on clip-weighted rows. Written before factory corpus access, any registered draw or any corpus exposure value. | D098 |
| post hoc design-correction artifacts | 2026-12-07 | Allocation-audit, bounded estimator-validation and blocked human-validation JSON shapes added beside the frozen exposure contracts. They do not widen registered H3/H4/H5 and are not a contracts version bump because they produce no exposure record. | D099 |
| post hoc design-correction artifacts, corrective v3 | 2026-12-07 | Estimator validation moves to v3: fail-closed bootstrap replicate accounting, joint correct-decision floors, active coverage gates, null undefined coverage, explicit microdraw/non-Arm-A allocation provenance, frozen missingness-model requirements and the constrained H5M covariance definition. | D100 |
