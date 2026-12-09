# Design: v2 real-video validation and corpus measurement

Status: **design, not a registration.** Written 2026-11-23 alongside the paper v2 revision.
Nothing here is frozen, nothing has been run, no paid call has been made, and every choice
marked **owner** is open. Any corpus-scale measurement remains governed by the frozen
`docs/PRE-REGISTRATION.md` (v1.7.0) and its k-anonymity and pilot-withholding rules
(`docs/ETHICS.md`, D018, D019).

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
- The frozen pre-registration (`docs/PRE-REGISTRATION.md` v1.7.0) for any corpus-level HAL claim.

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

## Registered held-out comparator measurement — preparation draft (D109)

**Status: registered design prepared for maintainer review, not permission to run.** No seed
1000--1019 has been rendered or measured, no external comparator has been run, and
`results/flow_gain_prior_methods.json` deliberately does not exist. The measurement may start
only after this registration is merged by the maintainer and the owner creates the
annotated Git tag object at exactly `refs/tags/heldout-seeds-v1`, directly targeting the
maintainer-approved registration commit, plus the GitHub release, before the first run.

**Seeds.** 1000--1019 inclusive. They are disjoint from every integer in a `seeds` list in the
committed result artifacts at the preparation base. Development smoke tests, if any, may use
seeds 0--19 only and are never written as results.

**Renderer and cases.** The v1 two-plane backward-warped renderer and the v2 occlusion-aware
renderer, both at 960×540 and the corpus lens. In v2 the hand is an opaque physical rectangle
on the near plane ray-cast over the far plane, with distinct band-limited background and
pink-noise foreground texture families; rolling-shutter scanline delay, articulated hand shape and
illumination shift remain outside the renderer. Nine camera translations are the published
sweep's: 0.005, 0.01, 0.02, 0.03, 0.04, 0.06, 0.08, 0.12 and 0.15 m per pair. Pair interval
1/30 s. Device CPU.

**Arms.** Farneback at the published OpenCV parameters; RAFT-small with torchvision's
`Raft_Small_Weights.DEFAULT` under the real D086 CPU reproduction runtime, restated here so
this registration is self-contained: torch 2.15.0 and torchvision 0.29.2 on Python 3.11;
GMFlow scale1 Things from UniMatch commit
`943a99006950ab6c84ea72a72beb147fdd03c19a`, checkpoint
`gmflow-scale1-things-e9887eda.pth` with sha256
`e9887eda6165e0813c03f35998d6af86e265aafce2e3349af93d691a59696088`, padding factor 16, one
scale, upsample factor 8, attention split list `[2]`, correlation radius list `[-1]` and
propagation radius list `[-1]`; CoTracker3 offline through torch hub at commit
`82e02e8029753ad4ef13cf06be7f4fc5facdda4d`, explicit queries forming a 20×20 regular grid
inside the hand box, two-frame sequences, the median displacement of points visible in both
frames expanded through `_constant_field`, and abstention when fewer than five points are
visible in both frames; zero-motion, constant-background and exact-oracle floors. `None` means
failure or abstention and is never coerced to zero.

**Primary metrics.** Gain against hand displacement inside the hand box; half-crossing, knee,
collapse and floor as in the existing harness. Each learned method also carries its own error
metric where upstream defines one: endpoint error against analytic flow for dense methods, and
track endpoint error over visible grid points for CoTracker. Floors score by the same harness.

**Comparison.** Paired by seed and translation. Bootstrap resamples seed indices once per
replicate and applies the same indices to both arms, B=10,000, seed 777, percentile 95%
interval. Abstentions are excluded pairwise and counted, never imputed.

**Exact negative sentences for the README if the outcome is adverse.** If GMFlow does not beat
Farneback's half-crossing: “GMFlow does not move the half-crossing materially on this harness.”
If CoTracker does not beat the sparse baselines: “CoTracker3 does not rescue sparse tracking on
this harness.” If no learned method separates from the constant-background floor: “The learned
methods do not separate from the trivial background floor here.” These sentences are negative
outcomes, not reasons to alter the configuration.

**Freeze rule.** After maintainer-approved registration and the owner-authorized tag/release,
no arm, seed, renderer, grid, bootstrap or metric configuration changes. A change is a new
registered comparison, not an edit of this one. The freeze evidence is exact: the runner accepts
only an annotated tag object at `refs/tags/heldout-seeds-v1` whose direct target is a commit
ancestral to the runner's HEAD; a branch, lightweight tag, non-commit target or non-ancestor
refuses. The outcome artifact records the tag object name and target commit for audit.
