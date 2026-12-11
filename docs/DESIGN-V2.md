# Design: v2 real-video validation and corpus measurement

Status: **design, not a registration.** Written 2026-11-23 alongside the paper v2 revision.
Nothing here is frozen, nothing has been run, no paid call has been made, and every choice
marked **owner** is open. Any corpus-scale measurement remains governed by the frozen
`docs/PRE-REGISTRATION.md` as amended (see its `## Amendments`) and its k-anonymity and
pilot-withholding rules (`docs/ETHICS.md`, D018, D019).

## Why

The synthetic instrument check (v1 plus the D078 post-hoc suite in `results/flow_gain_v2.json`)
establishes the background-capture mechanism across four estimators and controlled sweeps of
depth ratio, box size, motion blur, and sensor noise, and cleanly separates ego-motion capture
from static-camera breakdown. Four questions remain open because they require real egocentric
footage, a richer renderer, or paid compute:

1. **Real inter-frame displacement distributions.** Synthetic scenes establish *where* each
   estimator crosses half gain in pixels, not *how often* real factory or kitchen hand motions
   reach 23–40 px per frame pair at 30 fps. No publishable real egocentric video clips are on
   disk locally, and pilot-factory values are withheld under D018.
2. **Realistic occlusion, disocclusion, rolling shutter, and 3D hand articulation.** The two-plane
   backward warp isolates the depth discontinuity cleanly without occlusion, foreground/background
   texture contrast, rolling shutter, or illumination change.
3. **Sparse tracking, global-matching transformers, and depth-aware alternatives.** The v2 suite
   tests four dense estimators (Farneback, DIS, RAFT-small, RAFT-large). Sparse keypoint/box
   tracking, global-matching flow (GMFlow), and monocular depth-conditioned or motion-segmented
   flow remain untested on the same harness.
   *Added 2026-12-01 (D086, post hoc):* a first sparse arm now exists.
   `results/flow_gain_sparse.json` runs four KLT configurations and a template match on the
   v1 renderer. None holds gain through 68.0 px and none abstains; the fixed-window renderer
   is a stated handicap for it, which makes workstream B the precondition for reading it.
4. **Corpus-scale exposure measurement and negative controls.** Blocked on budget (`docs/BLOCKED.md`)
   and dataset access (Ego4D licence acceptance; the factory corpus is gated. EPIC-KITCHENS-100
   needs neither: it is served with no login, `results/access_probe.json`. This line said
   "institutional email" until 2026-12-04).

## What stays

- The nominal Kannala--Brandt corpus lens (`CORPUS_CAMERA`, D025) and exact analytic ground truth.
- The privacy and ethics boundaries (`docs/ETHICS.md`, D018, D019): no per-worker, per-factory,
  sub-floor, or pilot-factory value ever leaves `results/`.
- The frozen pre-registration as amended (`docs/PRE-REGISTRATION.md`; see its `## Amendments`)
  for any corpus-level HAL claim.

## Planned workstreams

### A. Real-clip displacement distribution check (no pilot leakage)

- **Source corpora (public, non-pilot):** Ego4D (after licence acceptance, `docs/BLOCKED.md`) and
  EPIC-KITCHENS-100 (served with no login; D090 and D091 ran this check on eight videos), or a multi-factory corpus draw clearing
  D019's k-anonymity floor (≥5 factories, ≥50 workers, max factory share ≤40%).
- **Measurement:** Sample consecutive frame pairs at native frame rate (30 fps), run hand
  detection plus sparse keypoint tracking (e.g. KLT / CoTracker) inside the hand mask to obtain a
  dense-flow-independent displacement reference, and report the empirical CDF of per-pair hand
  displacement (in px and in fractions of box width) alongside the background ego-motion
  distribution.
- **Outcome:** Directly answers what fraction of real working frames fall below, inside, and
  above each estimator's transition band (23–40+ px at 960×540).
- **Caution added 2026-12-01 (D086):** KLT inside the box is proposed above as a
  "dense-flow-independent displacement reference". On the synthetic it is not independent
  of the failure: in `results/flow_gain_sparse.json` it lands on the background's motion
  past the knee and passes a forward-backward check while doing so. Before it is used as a
  reference on real clips it needs its own check on the workstream B renderer, or the
  reference inherits the bias it is meant to expose.
- **Owner:** accept the Ego4D licence (~$8 estimated GPU/CPU cost per `docs/BLOCKED.md`) or fund
  a k-anonymous multi-factory sample.

### B. 3D / occlusion-aware synthetic renderer

- Replace the static-box first-order backward warp with a forward-rendered or ray-cast two-layer
  scene where the hand patch physically moves across the background, creating true occlusion and
  disocclusion strips, distinct foreground/background texture statistics, rolling-shutter scanline
  delay, and illumination shift.
- Re-run the four-estimator suite on both renderers to measure how much occlusion and distinct
  foreground texture shift the half-crossing displacement and background-capture fraction.

### C. Estimator and mitigation comparison

- Evaluate a global-matching transformer (GMFlow; Xu et al. 2022), a sparse point tracker inside
  the hand mask, and a parametric (homography or rotational) ego-motion model for the fisheye
  lens (which removes the 76× scalar-median rotation residual of `results/a14_translation_floor.json`).
- The sparse tracker's first measurement is in (`scripts/measure_flow_gain_sparse.py`, D086):
  label "mixed" under a rule fixed before the run, no configuration a candidate. What remains
  for this workstream is the same sweep on an occluding renderer, a learned point tracker,
  and GMFlow.
- Any replacement of the ego-motion rule or speed estimator for the corpus study requires a formal
  amendment to `docs/RUBRIC.md` and `docs/PRE-REGISTRATION.md` before corpus decoding begins.

### D. Corpus HAL measurement and negative controls

- Follow the locked wave order in `docs/WAVES.md` and cost ledger in `docs/BLOCKED.md`:
  1. Ego4D negative control (NC-dc; ~$8 after licence acceptance).
  2. H1a cross-labeller agreement on ~30 stratified clips (~$5–$9, or self-hosted VLM).
  3. Main draw selected by H1a outcome (Arm A: 40,000 clips; Arm B: 200 clips; both priced in `docs/BLOCKED.md`, as a draft under D089).
  4. Aggregate-only reporting with k-anonymity enforcement (`MEASUREMENT_CARD.json`).

## What the owner decides before starting

1. Whether to unblock Ego4D first for workstream A (~$8) independently of the corpus draw.
2. Whether to amend `docs/RUBRIC.md` to replace scalar-median ego-motion subtraction and dense
   Farneback flow with parametric rotation compensation + sparse/global-matching tracking before
   running the main corpus draw.
3. Funding allocation for H1a and Arm A vs Arm B (`docs/BLOCKED.md`).

## Registered held-out comparator measurement — corrected preparation draft (D124)

**Status: corrected registered design prepared for maintainer review, not permission to run.**
This section supersedes the D109-D111 preparation before freeze. No seed 1000--1019 has been
rendered or measured, no external comparator has been run, no external weight has been
downloaded in this lane, and `results/flow_gain_prior_methods.json` deliberately does not
exist. The measurement may start only after this corrected registration is merged by the
maintainer and the owner creates the annotated Git tag object at exactly
`refs/tags/heldout-seeds-v1`, directly targeting the maintainer-approved registration commit,
plus the GitHub release, before the first run. CoTracker3's CC-BY-NC-4.0 terms, required
attribution/no-redistribution boundary, and the absence of an explicit licence grant for the
separately hosted GMFlow checkpoint bytes remain unresolved owner/legal blockers. This design
does not decide them.

**Seeds.** 1000--1019 inclusive. They are disjoint from every integer in a seed-like field in
tracked result JSON at the preparation base as a tripwire, not proof of non-contamination.
The recursive scan ontology is exact: a JSON object key is seed-like when its lowercase ASCII
form contains the substring `seed`; integer scalar values and integer items in lists under such
a key are scanned recursively through JSON objects and lists. This includes `seed_values` and
`seed_indices`. Development smoke tests, if any, may use seeds 0--19 only and are never written as results.
If any held-out seed is found in a prior outcome-bearing artifact, that seed is permanently
spent and the seed range/registration must be replaced rather than narrowed post hoc.

**Renderer and cases.** The v1 two-plane backward-warped renderer and the v2 occlusion-aware
ray-cast two-layer renderer, both at 960×540 and the corpus lens. In v2 the camera moves and
the physical hand remains fixed in world coordinates: the hand is an opaque physical rectangle
on the near plane ray-cast over the far plane, with distinct band-limited background and
pink-noise foreground texture families, true occlusion/disocclusion, and exact camera-motion
truth. v2 uses one continuous geometry model for rendering, depth/truth and scoring: a pixel
is a hand pixel exactly when its centre ray intersects the hand plane inside the physical
rectangle. No integer-truncated depth rectangle, dilated box, or separate scoring mask is
substituted; edge-category agreement between the physical support, depth/truth support and
scoring support is exact and tested on development seeds. This v2 arm is **not** a static-camera moving-hand renderer and makes no static-camera
claim; rolling-shutter scanline delay, articulated hand shape, illumination shift, natural
image statistics, and real hand articulation remain outside the renderer. Nine camera
translations are the published sweep's: 0.005, 0.01, 0.02, 0.03, 0.04, 0.06, 0.08, 0.12 and
0.15 m per pair. Pair interval 1/30 s. Device CPU. Each renderer/seed/translation case is
rendered once and shared across every arm, so pairing is exact.

**Arms, floors and ceiling.** Farneback at the published OpenCV parameters; RAFT-small with
torchvision's `Raft_Small_Weights.DEFAULT` under the canonical CPU reproduction runtime,
restated here so this registration is self-contained: the pinned canonical container, Python
3.11, torch 2.15.0, torchvision 0.29.2, one torch intraop/interop thread, deterministic torch
algorithms, ATen CPU capability `DEFAULT`, one OpenCV thread, and the committed numerical
probe gates; GMFlow scale1 Things from UniMatch commit
`943a99006950ab6c84ea72a72beb147fdd03c19a`, checkpoint
`gmflow-scale1-things-e9887eda.pth` with sha256
`e9887eda6165e0813c03f35998d6af86e265aafce2e3349af93d691a59696088`, upstream UniMatch
inference geometry — bilinear resizing to the nearest stride multiple and inverse rescaling
of flow, explicitly resizing rather than replicate padding — padding factor 16, one scale,
upsample factor 8, attention split list `[2]`, correlation radius list `[-1]` and propagation
radius list `[-1]`; CoTracker3 offline from source commit
`82e02e8029753ad4ef13cf06be7f4fc5facdda4d`, checkpoint `scaled_offline.pth` at Hugging Face
revision `bf55ea50d4390e1820a267f131cd6587240fb2c5` with registered sha256
`2670d4562ed69326dda775a26e54883925cd11b6fc9b24cb7aa9f8078bce7834`, explicit queries forming
a 20×20 regular grid inside the hand box, two-frame sequences, offline predictor window
length 60 with the upstream internal resizing/interpolation semantics, the median displacement of
points visible in both frames expanded through `_constant_field`, and scientific abstention
when fewer than five points are visible in both frames. For the registered two-frame input,
CoTracker tracks must have exactly shape `(2, 400, 2)` and visibility exactly `(2, 400)`;
an extra frame, missing frame, wrong query count or malformed visibility is infrastructure
failure and is never truncated into data. The four already-registered KLT sparse
arms as secondary arms; zero-motion and constant-background floors plus the exact-oracle
ceiling. The oracle consumes exact unaltered truth and validates finiteness only over the
scored support. Deliberate invalid-fisheye-ray NaNs outside that support are never scored and
are never repaired into invented flow. `None` means scientific abstention and is never coerced to zero. Missing/corrupt
assets or model construction failure abort before inference. A Python exception, shape bug,
dependency failure, numerical crash or other infrastructure failure after inference begins
invalidates the complete run; it is not pairwise-missing data and no partial outcome exists.

**Primary metrics.** Gain against hand displacement inside the renderer's registered initial
scoring support: the v1 initial hand-box mask for the published backward-warped arm, and the
continuous physical-rectangle support for v2. Half-crossing, knee and collapse as in the existing harness. For crossing comparisons, an observed downward crossing is the
interpolated value. If the first measured gain is already below 0.5, the first tested
displacement is the measurement-resolution `left_boundary` analysis value. If every measured
gain remains at least 0.5, the maximum tested displacement is the `right_censored` analysis
value. Abstention makes the seed missing rather than imputed. Boundary values carry censoring
class indicators and are analysis conventions, not measured crossings. Dense methods carry endpoint error against analytic flow. CoTracker carries
visible query fraction/count, finite-track count, δ accuracy at 1, 2, 4, 8 and 16 px over
visible finite tracks, the same δ accuracy over all finite tracks as a secondary diagnostic,
and median endpoint error over visible finite tracks. Case rows carry the counts; arm-level
aggregation pools counts across all cases and derives pooled δ accuracy from those counts,
never by dropping invisible or non-finite tracks silently. Floors and the oracle ceiling
score by the same harness.

**Decision rules.** All decision rules are fixed before freeze.

- **H1, GMFlow over RAFT-small:** for each renderer, the paired mean half-crossing
  analysis value of GMFlow minus RAFT-small, using the explicit boundary conventions above.
  Positive direction. Pass only if
  all 20 seeds remain paired and the paired 95% bootstrap interval lies wholly above 0 px.
  Farneback is secondary and is never a substitute for RAFT-small.
- **H2, CoTracker retention:** on v2, for each seed CoTracker3 must have non-abstained gain
  at least 0.90 at both nominal hand-displacement levels produced by the 0.04 m and 0.06 m
  translations (approximately 45.549 and 68.063 px under the continuous v2 scoring support).
  Pass only if at least 18 of 20 seeds
  pass both levels. Abstentions count as failures, never missing passes. v1 is secondary.
- **H3, Farneback replication:** retained as equivalence, never as proof of equality. The
  reference is the committed 960-width Farneback per-seed half-crossing distribution in the
  hash-pinned `results/flow_gain_seeds.json`; the contrast is the v1 heldout mean minus the
  published mean. Only observed interpolated crossings enter H3. Left-boundary and
  right-censored analysis values are used by H1/arm comparisons but are never treated as
  observed crossings for H3; a seed without an observed crossing is absent from the H3
  distribution and prevents a pass through the incomplete-distribution rule. The equivalence margin is exactly ±1 px because the issue's power argument
  says 20 seeds resolves roughly a 1 px difference. Bootstrap both independent seed samples
  with B=10,000 and seed 777. Pass only if the whole 95% interval lies inside [-1,+1] px;
  wholly outside is non-equivalent, otherwise indeterminate.
- **Floor separation:** for GMFlow and CoTracker3, compare gain directly against the matched
  constant-background floor at the 0.04 m and 0.06 m cases. At each level the estimand is the
  paired mean gain difference. Pass only if all 20 seeds remain paired and the lower bound of
  each paired 95% bootstrap interval is above 0. `floor_gain` is never the primary separation
  metric because it is missing precisely when an estimator succeeds.

**Comparison and uncertainty.** Paired by seed and translation. For paired arm contrasts the
bootstrap resamples seed indices once per replicate and applies the same indices to both arms,
B=10,000, seed 777, percentile 95% interval. Scientific abstentions are counted and excluded
pairwise for estimation, but a decision rule that requires all 20 seeds cannot pass when a
seed is missing. No abstention is imputed.

**Negative-control and scorer validity requirements.** Before an artifact may be interpreted,
the oracle ceiling must have gain 1 within 0.001 in every case, zero motion must have gain 0
in every case, and background lock must remain within 0.005 of the nominal plane ratio 0.18
in every case. Any violation invalidates the harness/scorer and no arm comparison may be read.
These controls are checked before the single atomic artifact write.

**Run budget and invalidation.** One serial canonical-container process. Hard budget: 12
wall-clock hours, 20 GiB maximum RSS, and 1.5 GiB new disk. The canonical runner enforces
wall-clock with `timeout` and memory with the container memory limit; the measurement also
carries in-process wall-clock/RSS/disk checks. The budget is a stopping rule,
not a timing estimate. If any limit is hit before completion, or any infrastructure failure
occurs after first inference, the registered run is invalid; there is no partial outcome
inspection, no checkpointed outcome rows, no resume, and no selective deletion. The machinery
mechanically refuses to overwrite an existing outcome path and writes only one complete atomic
artifact after completion. It cannot durably prove that a failed local process never began
inference: the post-inference no-retry bar is explicit owner-governance enforcement, not a
machine-enforced tamper-proof guarantee, and the artifact audit must preserve that boundary
rather than overclaim it. Missing
assets/hash mismatch/container mismatch before first inference are precondition failures that
may be corrected without consuming seeds only if no outcome was produced or inspected and no
inference began. Any
post-tag estimator, renderer, query grid, geometry adaptation, metric, bootstrap, dependency,
weight, thread or container change means the run is not this registered measurement.

**Asset governance.** External source and weights stay in gitignored `third_party/`; nothing
is vendored or redistributed. The fetch/manifest path pins UniMatch source commit
`943a99006950ab6c84ea72a72beb147fdd03c19a`, CoTracker source commit
`82e02e8029753ad4ef13cf06be7f4fc5facdda4d`, GMFlow checkpoint sha256
`e9887eda6165e0813c03f35998d6af86e265aafce2e3349af93d691a59696088`, CoTracker Hugging Face
revision `bf55ea50d4390e1820a267f131cd6587240fb2c5`, CoTracker checkpoint sha256
`2670d4562ed69326dda775a26e54883925cd11b6fc9b24cb7aa9f8078bce7834`, and the RAFT-small cached
checkpoint sha256 `01064c6dba73b0fc9fc8edf772248560a00a3acfd62ac6677e9eeebad9680e27`.
The comparator does not download the RAFT bytes; it reuses only canonical torch-cache bytes whose
sha256 matches that pin. Absent files, wrong hashes, mutable branch substitution, symlinks, or unavailable licence/attribution
attestation fail closed. The attestation is gitignored `third_party/licence-attestation.json`,
schema `cyclegraph-comparator-licence-attestation-v1`, with nonempty `decision_id` and
`decision_date` plus true `cotracker_noncommercial_determination`,
`cotracker_attribution_recorded`, and `gmflow_checkpoint_permission_determination` fields. It is
only an owner-decision envelope recorded by hash; it is neither legal advice nor proof of legal
status. The CoTracker CC-BY-NC licence/attribution decision and the GMFlow checkpoint-byte
licence decision are explicit owner/legal inputs and are not resolved here.

**Artifact and publication.** One atomic `results/flow_gain_prior_methods.json` write after
completion. The artifact must record seeds, renderers, geometry, exact asset hashes/revisions,
licence-attestation identifiers without embedding legal advice, package versions, container
marker/digest provenance available to the runner, exact canonical contract/thread/determinism
readbacks, CPU/runtime controls and exact probe schema/hashes,
freeze ref/tag object/target commit/release evidence, recursive tracked-seed scan manifest
and ontology, wall-clock/monotonic and resource readbacks, per-arm scientific abstention counts/reasons,
failure taxonomy, all arms, all renderers, all rows, all abstentions, all negative outcomes,
floor rows, and completion status together. Its checker must bind row-level seed identity,
translation identity/order, required fields, gain/abstention shape, exact negative-control
rows, all renderer comparisons and decisions recomputed from rows, explicit geometry
provenance, and the failed-attempt governance boundary. No selective omission. The exact-negative README
sentences remain: “GMFlow does not move the half-crossing materially on this harness.”,
“CoTracker3 does not rescue sparse tracking on this harness.”, and “The learned methods do
not separate from the trivial background floor here.” These are negative outcomes, not reasons
to alter the configuration.

**Instrument-only nonclaims.** A clean future result is evidence only about these synthetic
renderers and comparator implementations under the corpus lens. It is not exposure evidence;
it uses no Egocentric-10K or other factory corpus, measures no worker, factory, duty cycle,
HAL, exertion frequency or exposure, validates no real hand articulation, illumination, motion
blur, rolling shutter, detector error or natural video statistics, establishes no expert
agreement, and proves no arbitrary-host numerical byte portability.

**Freeze rule.** After maintainer-approved registration and the owner-authorized tag/release,
no arm, seed, renderer, grid, bootstrap, metric, decision-rule, asset, runtime or budget
configuration changes. A change is a new registered comparison, not an edit of this one. The
freeze evidence is exact: the runner accepts only an annotated tag object at
`refs/tags/heldout-seeds-v1` whose direct target is a commit ancestral to the runner's HEAD;
a branch, lightweight tag, non-commit target or non-ancestor refuses. The outcome artifact
records the tag object name and target commit for audit.
