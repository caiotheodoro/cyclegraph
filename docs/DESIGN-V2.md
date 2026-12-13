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

## Registered held-out comparator measurement — exact-output preparation draft (D129)

**Status: corrected registered design prepared for maintainer review, not permission to run.**
This section supersedes the D109-D111 preparation before freeze and is bounded by D129,
still before freeze. No seed 1000--1019 has been rendered or measured, no external
comparator has been run, no external weight has been downloaded in this lane, and
`results/flow_gain_prior_methods.json` deliberately does not exist.

The comparator-local CMP-H1/CMP-H2/CMP-H3 tokens are namespaced measurement-machine decisions;
they are not the registered pilot/corpus H1, H2, H2a, H2b, H2c or H3 family. The CMP namespace
is used from the start of this redesign line.

The measurement may start
only after this corrected registration is merged by the maintainer and the owner creates the
annotated Git tag object at exactly `refs/tags/heldout-seeds-v1`, directly targeting the
maintainer-approved registration commit, plus the GitHub release, before the first run. The
runner binds that target commit exactly to its own HEAD rather than accepting a merely
ancestral registration. CoTracker3's CC-BY-NC-4.0 terms, required
attribution/no-redistribution boundary, and the absence of an explicit licence grant for the
separately hosted GMFlow checkpoint bytes remain unresolved owner/legal blockers. This design
does not decide them.

**Seeds.** 1000--1019 inclusive. They are disjoint from every integer in a seed-like field in
tracked result JSON at the preparation base as a tripwire, not proof of non-contamination.
Strings, floats, booleans, compressed payloads, values under nonseed key names, deleted files,
notebooks, logs and operator memory escape this tripwire. The scan's file-selection ontology is
exact: every tracked blob under `results/` is enumerated and recorded with its object identity
and content hash, so no tracked file is invisible to the scan; strict duplicate-rejecting JSON
parsing is attempted on every blob rather than on a filename-selected subset, so case variants
such as `upper.JSON` and JSON bytes under extensionless or other filenames are still scanned. A
parse failure is malformed and fails closed whenever the bytes are JSON-shaped — the lowercase
path ends `.json` or the bytes open with `{` or `[` — while empty or binary blobs that make no
JSON claim are recorded as non-JSON without seed scanning. The recursive scan ontology is exact: a JSON object key is seed-like when its lowercase ASCII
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

**Arms, floors and ceiling.** The issue-arm labels are exact aliases, not extra configurations:
P1 is the RAFT-small learned dense baseline, P2 is the GMFlow global-matching transformer, and
P3 is the CoTracker3 offline sequence tracker. Farneback and the already-registered KLT family
are secondary/baseline arms rather than P1-P3. Farneback runs at the published OpenCV parameters.
P1 is RAFT-small with torchvision's `Raft_Small_Weights.DEFAULT` under the canonical CPU
reproduction runtime, restated here so this registration is self-contained: the pinned canonical
container, Python 3.11.18, numpy 2.4.6, scipy 1.17.1, OpenCV Python module version 5.1.0,
torch 2.15.0+cpu, torchvision 0.29.2+cpu, one torch intraop/interop thread, deterministic torch
algorithms, ATen CPU capability `DEFAULT`, one OpenCV thread, and the committed numerical
probe gates. P2 is GMFlow scale1 Things from UniMatch commit
`943a99006950ab6c84ea72a72beb147fdd03c19a`, checkpoint
`gmflow-scale1-things-e9887eda.pth` with sha256
`e9887eda6165e0813c03f35998d6af86e265aafce2e3349af93d691a59696088`. Its constructor is exactly
feature channels 128, one scale, upsample factor 8, one head, feed-forward expansion 4, six
transformer layers, no regression refinement and task `flow`; inference uses attention type
`swin`, attention split list `[2]`, correlation radius list `[-1]`, propagation radius list
`[-1]`, one regression-refinement input value, upstream UniMatch inference geometry — bilinear
resizing to the nearest stride multiple and inverse rescaling of flow, explicitly resizing
rather than replicate padding — and padding factor 16. P2 input is the harness grey image
replicated to three channels in RGB order, batch shape `[1,3,H,W]`, float32 conversion of the
unrescaled uint8 intensity range with no additional normalization. P3 is CoTracker3 offline
from source commit
`82e02e8029753ad4ef13cf06be7f4fc5facdda4d`, checkpoint `scaled_offline.pth` at Hugging Face
revision `bf55ea50d4390e1820a267f131cd6587240fb2c5` with registered sha256
`2670d4562ed69326dda775a26e54883925cd11b6fc9b24cb7aa9f8078bce7834`, explicit queries forming
a 20×20 regular grid inside the hand box, two-frame sequences in batch shape `[1,2,3,H,W]`,
the same unnormalized float32 uint8 intensity range, offline predictor window length 60 with
the upstream internal resizing/interpolation semantics, the median displacement of points
visible in both frames expanded through `_constant_field`, and abstention when fewer than five
points are visible in both frames. For the registered two-frame input, CoTracker tracks must
have exactly shape `(2, 400, 2)` and visibility exactly `(2, 400)`. Visibility must arrive as
an exact plain numpy array with Boolean dtype exactly; no subclass, nonzero cast, probability
threshold invented by this harness, integer mask, object array or continuous confidence value
is registered. The pinned upstream inspection closed the type/meaning question without changing
this admission algebra: the raw offline model emits a learned sigmoid visibility prediction
(`cotracker3_offline.py` lines 204-216 and 233 at the pinned commit); the public
`CoTrackerPredictor` thresholds it at 0.9 (`cotracker/predictor.py` lines 170-171), then forces
query-frame visibility true (lines 173-185). Registered queries all have `t=0`, so frame-zero
visibility is tautological and the registered two-frame conjunction is operationally the
frame-one thresholded prediction. This is predicted visibility, never independent physical
occlusion truth. The same pinned source uses internal model resolution 384×512, bilinear
interpolation with `align_corners=True`, six refinement iterations, and an implicit zero-frame
6×6 support grid that is stripped before return (exact source/blob references are carried in
`COTRACKER_UPSTREAM_SEMANTICS`). An extra frame, missing frame, wrong query count or malformed
visibility is a comparator failure row represented as `None`; it is never truncated into data
and never coerced to a zero field. The four
already-registered KLT sparse arms are secondary arms; zero-motion and constant-background
floors plus the exact-oracle ceiling are controls. The oracle consumes exact unaltered truth
and validates finiteness only over the scored support. Deliberate invalid-fisheye-ray NaNs
outside that support are never scored and are never repaired into invented flow. `None` means
a counted comparator no-output/failure/abstention and is never coerced to zero. Mismatched
input shapes, external-runtime exceptions during inference, malformed output shapes,
non-finite outputs and insufficient visible CoTracker points all produce `None` with a
recorded reason. The central evaluator, not merely selected adapters, converts every exception
raised while invoking an arm's flow computation into a counted comparator failure row. Before
scoring arithmetic it accepts only the exact registered dense output object contract: the value
must satisfy `type(value) is numpy.ndarray` before any shape, dtype, finiteness or indexing
operation, then have shape `(H,W,2)`, exact float32 dtype and finite values. Masked arrays,
memmaps, matrices, user or hostile ndarray subclasses, foreign objects convertible through
`__array__`, non-arrays, integer/object/structured/float64 or other wrong dtypes, malformed
shapes, NaN and Infinity are failure rows with typed reasons. Rejection of a subclass occurs
before subclass dtype, ufunc or indexing semantics can execute. There is no mask-aware
validation followed by base-data stripping and no post-validation `numpy.asarray` conversion:
the exact object representation validated is the representation scored. The implementation
makes this boundary explicit as an admission value: after exact type, shape and dtype admission
the harness materializes the plain buffer once, validates finiteness on that materialization,
and scores the same materialization rather than the comparator's unvalidated return object.
Missing data are never implicitly zero. Output validation itself is exception-contained.
Scoring uses float64 vector-norm arithmetic. A finite but extreme output may remain successful only when
recovered displacement, gain and endpoint error are all finite publishable values. If any
required derived scoring value is NaN or Infinity, or output-dependent scoring arithmetic
raises, the row is a typed counted comparator failure; it is never admitted as successful with
a nonfinite metric and is never clipped, repaired or imputed. The sole output-contract exception
is the oracle ceiling's already registered truth representation: invalid lens rays outside the
scoring support may remain NaN absence markers, every scored position must be finite float32,
Infinity is invalid everywhere, and those markers are never repaired, scored or serialized as
measured values (D129). No comparator, oracle subclass or non-oracle floor receives that exception. Missing/corrupt
assets or model construction failure abort before inference.
Each arm receives defensive copies of the shared rendered pair. The harness hashes the canonical
case inputs before and after every arm invocation; mutation of those canonical inputs is
input-integrity failure. A harness, renderer, scorer, oracle-construction, input-integrity,
budget or dependency failure outside the comparator inference boundary invalidates the complete
run; it is not pairwise-missing data and no partial outcome exists.

**Primary metrics.** Gain against hand displacement inside the renderer's registered initial
scoring support: the v1 initial hand-box mask for the published backward-warped arm, and the
continuous physical-rectangle support for v2. Half-crossing, knee and collapse as in the existing harness. For crossing comparisons, an observed downward crossing is the
interpolated value. If the first measured gain is already below 0.5, the first tested
displacement is the measurement-resolution `left_boundary` analysis value. If every measured
gain remains at least 0.5, the maximum tested displacement is the `right_censored` analysis
value. Abstention makes the seed missing rather than imputed. Boundary values carry censoring
class indicators and are analysis conventions, not measured crossings. Dense methods carry endpoint error against analytic flow. CoTracker auxiliary queries, tracks and visibility must be exact plain numpy arrays at the
central boundary after explicit adapter conversion from the foreign runtime representation;
subclasses and masked representations fail closed rather than being stripped. Nonfinite initial
track coordinates are excluded from truth lookup support directly; they are never clamped or
zero-filled as a proxy measurement. CoTracker carries
visible query fraction/count, coordinate-finite track count, δ accuracy at 1, 2, 4, 8 and 16 px
over the numerically reducible visible finite tracks, the same δ accuracy over all numerically
reducible finite tracks as a secondary diagnostic, and median endpoint error over the visible
reducible finite tracks. Numerically reducible means endpoint subtraction, truth differencing
and error-norm arithmetic all yield finite values; reduction-object count fields make that
support explicit, and count zero is the schema's absence form rather than an invented NaN or
Infinity. Median and mean reductions use overflow-safe arithmetic for finite errors. If
auxiliary track-metric arithmetic raises or cannot produce finite JSON-admissible values, the
output-dependent failure is a typed counted comparator failure/absence consistent with the row
schema. In particular a `nonfinite_reduced_field` failure row that carries track metadata is
finite JSON-admissible. Case rows carry the counts; arm-level aggregation pools raw coordinate
counts, numerically reducible-support counts and δ-within counts across all cases. Pooled δ
accuracy denominators are the pooled numerically reducible-support counts, never the broader
raw coordinate-finite counts, and invisible or non-finite tracks are not dropped silently.
Floors and the oracle ceiling score by the same harness.

**Synthetic output-contract regression matrix.** Before freeze the contract is exercised only
by synthetic fixtures, never by comparator measurement. The matrix covers an ordinary finite
control, maximum finite float32 output, mixed opposite-sign near-overflow magnitudes, NaN and
Infinity dense outputs, object and structured dtypes, malformed shapes, exact-oracle scored
support and noninheritance by subclasses, input-copy isolation, hostile ndarray subclasses
whose dtype/ufunc/indexing behavior must never execute, masked arrays with finite or NaN values
inside and outside scored support, fully and partially masked arrays, memmap and matrix
subclasses, foreign objects with hostile `__array__`, torch-like foreign objects, malformed
track shapes, nonexact/masked query-track-visibility arrays, opposite-extreme float64 tracks,
NaN/Infinity tracks, exact Boolean visibility rejection of probabilities and numeric masks,
finite JSON rows, write-once overwrite/partial-write behavior, and provenance/license/audit
mutations. These are contract regressions: they establish admission, failure typing and
serialization boundaries, not comparator performance.

**Decision rules.** All decision rules are fixed before freeze.

- **CMP-H1, GMFlow over RAFT-small:** for each renderer, the paired mean half-crossing
  analysis value of GMFlow minus RAFT-small, using the explicit boundary conventions above.
  Positive direction. Pass only if
  all 20 seeds remain paired and the paired 95% bootstrap interval lies wholly above 0 px.
  Farneback is secondary and is never a substitute for RAFT-small.
- **CMP-H2, CoTracker retention:** on v2, for each seed CoTracker3 must have non-abstained gain
  at least 0.90 at both nominal hand-displacement levels produced by the 0.04 m and 0.06 m
  translations (approximately 45.549 and 68.063 px under the continuous v2 scoring support).
  Pass only if at least 18 of 20 seeds
  pass both levels. Abstentions count as failures, never missing passes. v1 is secondary.
- **CMP-H3, Farneback replication:** retained as equivalence, never as proof of equality. The
  reference is the committed 960-width Farneback per-seed half-crossing distribution in the
  hash-pinned `results/flow_gain_seeds.json`; the contrast is the v1 heldout mean minus the
  published mean. Only observed interpolated crossings enter CMP-H3. Left-boundary and
  right-censored analysis values are used by CMP-H1/arm comparisons but are never treated as
  observed crossings for CMP-H3; a seed without an observed crossing is absent from the CMP-H3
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
artifact after completion. The complete payload must pass the strict artifact audit before
that write-once admission call, and serialization is finite-only JSON: NaN and Infinity are
never admissible numeric values. Execution readbacks are typed finite nonnegative values and
must respect the wall-clock/RSS/new-disk budgets. Repo-verifiable Git provenance (the exact
annotated tag object and its direct target/equality chain) is distinct from self-reported
release, licence-decision and runtime readbacks; shape-only hex fields are not proof and an
offline audit fails closed when it cannot verify the exact tag ref/object relationship. It cannot durably prove that a failed local process never began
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
sha256 matches that pin before model construction, with post-construction readback. Absent files, wrong hashes, mutable branch substitution, symlinks including symlinked parent
directories, or unavailable licence/attribution attestation fail closed. The attestation is gitignored `third_party/licence-attestation.json`,
schema `cyclegraph-comparator-licence-attestation-v2`: strict UTF-8 duplicate-rejecting JSON,
an exact key set, nonempty `decision_id`, valid exact ISO `decision_date`, the registered
outcome and measurement-only scope, affirmative `cotracker_noncommercial_determination`,
`cotracker_attribution_recorded`, and `gmflow_checkpoint_permission_determination` fields,
decision/attribution evidence sha256 bindings, and exact upstream licence-evidence pins. The
governed pins bind the CoTracker source licence blob `e395ca3e2cdebf48a6375a3c1022d10caabba7db`,
UniMatch licence blob `ba8baa58dafba728892f4ab0ffcdd097817b1786`, and pinned Hugging Face model
card bytes by sha256/byte count. Source execution custody rejects skip-worktree/assume-unchanged
state and recomputes every tracked regular file as its exact Git blob object before inference.
Because Git's untracked-file reporting honors ignore rules while the Python import system does
not, custody additionally refuses any untracked or ignored non-directory payload anywhere in the
source tree — including ignored `__pycache__` bytecode caches — and any symlinked entry. The
scan does not silently skip unreadable or execute-only directories: an enumeration failure is a
custody failure. Only the top-level `.git` object-database storage entry is excluded, and empty
directories are inert. The execution boundary is stronger than that point-in-time scan: upstream
imports use a fresh private copy containing only exact tracked regular-file bytes, revalidated
against the pinned commit tree's exact paths, modes and blob objects before write, copied with
their executable/non-executable mode class, and byte-compared after readback. The mutable index
is never measurement authority. Ignored or untracked payloads are never copied, preloaded
same-name Python modules are purged before import, and the
import boundary disables bytecode-cache writes in the private copy. Mutation of that private
copy by the host after readback remains a documented hostile-host residual. Git object/provenance
reads use Git's disabled-replacement object view so a local replace ref cannot make substituted
payload bytes masquerade under the committed object name. The
attestation is only an owner-decision envelope recorded by hash; it is neither legal advice
nor proof of legal status. The CoTracker CC-BY-NC licence/attribution decision and the GMFlow
checkpoint-byte licence decision are explicit owner/legal inputs and are not resolved here.

**Artifact and publication.** One atomic write-once `results/flow_gain_prior_methods.json`
admission after completion. The writer uses a no-replace filesystem admission primitive after
serializing the complete artifact; an existing regular file, symlink or racing admission is
refused without overwrite, and a temporary sibling is never visible as the outcome path. The
artifact must record an exact registration object binding the freeze target commit to the
runner HEAD commit, seeds, renderers, geometry, exact asset hashes/revisions,
licence-attestation identifiers without embedding legal advice, package versions, container
marker/digest provenance available to the runner, exact canonical contract/thread/determinism
readbacks, CPU/runtime controls and exact probe schema/hashes,
freeze ref/tag object/target commit/release evidence, recursive tracked-seed scan manifest
and ontology, wall-clock/monotonic and resource readbacks, per-arm scientific abstention counts/reasons,
failure taxonomy, all arms, all renderers, all rows, all abstentions, all negative outcomes,
floor rows, and completion status together. Its checker must bind row-level seed identity,
translation identity/order, required fields, gain/abstention shape, exact negative-control
rows, all renderer comparisons and decisions recomputed from rows, explicit geometry
provenance, and the failed-attempt governance boundary. The audit recomputes the complete
canonical tracked-result enumeration at the recorded freeze commit and compares exact paths,
blob object IDs, content hashes, malformed entries, counts and manifest hash; it fails closed
when the object database is unavailable or tracked JSON is malformed/duplicate-keyed. Object
enumeration and blob reads are performed with replace-object lookup disabled; a replace ref
therefore cannot cause replacement payload bytes to be hashed under the original committed
object name. Direct object-database mutation, graft/shallow state, and post-check host mutation
remain residuals outside this local proof. No selective omission. The exact-negative README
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
`refs/tags/heldout-seeds-v1` whose direct target is exactly the runner's HEAD commit; a
branch, lightweight tag, non-commit target, non-ancestor, or merely ancestral but non-HEAD
commit refuses. The outcome artifact records the tag object name, target commit, runner HEAD
commit and their equality rule for audit.
